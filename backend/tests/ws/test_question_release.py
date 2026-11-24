"""開啟搶答後學生收到題目（US1、SC-001）：2 秒內、搶答中加入或重連立即收到。"""

import time
from contextlib import ExitStack

from tests.answering_helpers import bearer, import_rows, import_sample, recv
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE

STUDENTS = 30


def connect(client, stack, token):
    """連線並回傳 (ws, snapshot)。"""
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    return ws, ws.receive_json()


def open_answering(client, teacher):
    r = client.post("/api/activity/phase/open-answering", headers=bearer(teacher))
    assert r.status_code == 200
    return r


def make_students(state, count):
    return [state.session_registry.create_student(f"Group{i % 10 + 1}") for i in range(count)]


def test_30_students_receive_questions_within_2_seconds(client, state, make_teacher_session):
    import_sample(state, GROUP_SAMPLE)
    teacher = make_teacher_session()
    students = make_students(state, STUDENTS)
    with ExitStack() as stack:
        tws, _ = connect(client, stack, teacher.session_id)
        sws = [connect(client, stack, s.session_id)[0] for s in students]

        start = time.monotonic()
        open_answering(client, teacher)
        received = []
        for ws in sws:
            assert recv(ws)["type"] == "phase_changed"
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            received.append(msg)
        assert time.monotonic() - start < 2

        for msg in received:
            view = msg["view"]
            assert view["role"] == "student"
            assert view["phase"] == "ANSWERING"
            assert [q["number"] for q in view["questions"]] == ["1", "2", "3", "4"]

        # 老師也收到階段通知與自己的 view
        assert recv(tws)["type"] == "phase_changed"
        assert recv(tws)["type"] == "view_updated"


def test_view_updated_group_matches_each_student(client, state, make_teacher_session):
    import_sample(state, GROUP_SAMPLE)
    teacher = make_teacher_session()
    students = [state.session_registry.create_student(code) for code in ("Group1", "Group2")]
    with ExitStack() as stack:
        sws = [connect(client, stack, s.session_id)[0] for s in students]
        open_answering(client, teacher)
        for ws, code in zip(sws, ("Group1", "Group2"), strict=True):
            assert recv(ws)["type"] == "phase_changed"
            assert recv(ws)["view"]["group"] == code


def test_snapshot_of_late_joiner_during_answering_contains_questions(
    client, state, make_teacher_session
):
    import_sample(state, GROUP_SAMPLE)
    open_answering(client, make_teacher_session())
    token = client.post("/api/students/join", json={"groupCode": "Group1"}).json()["sessionToken"]
    with ExitStack() as stack:
        _, snap = connect(client, stack, token)
    assert snap["type"] == "snapshot"
    assert snap["phase"] == "ANSWERING"
    assert [q["number"] for q in snap["view"]["questions"]] == ["1", "2", "3", "4"]
    assert snap["view"]["group"] == "Group1"


def test_reconnect_snapshot_equals_get_view(client, state, make_teacher_session):
    import_sample(state, GROUP_SAMPLE)
    open_answering(client, make_teacher_session())
    token = client.post("/api/students/join", json={"groupCode": "Group2"}).json()["sessionToken"]
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        ws.receive_json()
        ws.close(code=1006)  # 異常斷線：保留身分

    with ExitStack() as stack:
        _, snap = connect(client, stack, token)
        # 連線仍開著時讀取（連線正常關閉會移除身分）
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"})
    assert http.status_code == 200
    assert snap["view"] == http.json()["view"]
    assert snap["view"]["questions"]


def test_200_questions_reach_30_students_within_2_seconds(client, state, make_teacher_session):
    questions = [
        (str(i), ["敘" * 100] if i % 2 else ["敘" * 100, "述" * 100]) for i in range(1, 201)
    ]
    import_rows(state, questions)
    assert state.question_bank.get_question_count() == 200
    teacher = make_teacher_session()
    students = make_students(state, STUDENTS)
    with ExitStack() as stack:
        connect(client, stack, teacher.session_id)
        sws = [connect(client, stack, s.session_id)[0] for s in students]

        start = time.monotonic()
        open_answering(client, teacher)
        for ws in sws:
            assert recv(ws)["type"] == "phase_changed"
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            assert len(msg["view"]["questions"]) == 200
        assert time.monotonic() - start < 2
