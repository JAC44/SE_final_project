import time
from contextlib import ExitStack

STUDENTS = 30


def connect(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    ws.receive_json()  # snapshot
    return ws


def test_broadcast_to_all_within_2_seconds(client, state, make_teacher_session, set_question_count):
    set_question_count(3)
    teacher = make_teacher_session()
    students = [state.session_registry.create_student(f"Group{i % 10 + 1}") for i in range(STUDENTS)]
    with ExitStack() as stack:
        tws = connect(client, stack, teacher.session_id)
        sws = [connect(client, stack, s.session_id) for s in students]
        headers = {"Authorization": f"Bearer {teacher.session_id}"}

        start = time.monotonic()
        assert client.post("/api/activity/phase/open-answering", headers=headers).status_code == 200
        for ws in [tws, *sws]:
            msg = ws.receive_json()
            assert msg["type"] == "phase_changed" and msg["phase"] == "ANSWERING"
            # 由 004 修訂：階段變更後多推送 view_updated（research R7），且 view.phase 相同
            nxt = ws.receive_json()
            assert nxt["type"] == "view_updated" and nxt["view"]["phase"] == "ANSWERING"
        assert time.monotonic() - start < 2

        assert client.post("/api/activity/phase/end-answering", headers=headers).status_code == 200
        for ws in [tws, *sws]:
            assert ws.receive_json()["phase"] == "ENDED"
            # 由 004 修訂：同上
            nxt = ws.receive_json()
            assert nxt["type"] == "view_updated" and nxt["view"]["phase"] == "ENDED"


def test_late_joiner_snapshot_is_current_phase(client, make_teacher_session, set_question_count):
    set_question_count(3)
    teacher = make_teacher_session()
    client.post("/api/activity/phase/open-answering", headers={"Authorization": f"Bearer {teacher.session_id}"})
    token = client.post("/api/students/join", json={"groupCode": "Group1"}).json()["sessionToken"]
    with ExitStack() as stack:
        ws = stack.enter_context(client.websocket_connect("/ws"))
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json()["phase"] == "ANSWERING"
