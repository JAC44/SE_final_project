"""老師即時檢視作答狀況（US4、SC-007）：兩個老師分頁在每次送出後 2 秒內收到相同的 view_updated。"""

import time
from contextlib import ExitStack

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_sample, recv, set_phase
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    return ws, snapshot


def setup(state):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)
    reg = state.session_registry
    students = {g: reg.create_student(g) for g in ("Group1", "Group2", "Group3")}
    return students, reg.create_teacher(), reg.create_teacher()


def post_answer(client, student, number, answers):
    r = client.post(
        "/api/answers",
        json={"questionNumber": number, "answers": answers},
        headers=bearer(student),
    )
    assert r.status_code == 200, r.text


def test_two_teacher_tabs_receive_identical_boards_after_each_submission(client, state):
    students, t1, t2 = setup(state)
    with ExitStack() as stack:
        w1, _ = connect(client, stack, t1)
        w2, _ = connect(client, stack, t2)

        order = [("Group3", "1"), ("Group1", "1"), ("Group2", "1"), ("Group2", "3")]
        for group, number in order:
            start = time.monotonic()
            cells = 2 if number == "1" else 1
            post_answer(client, students[group], number, [f"{group}-{number}"] * cells)
            m1, m2 = recv(w1), recv(w2)
            assert time.monotonic() - start < 2
            assert m1["type"] == m2["type"] == "view_updated"
            assert m1["view"] == m2["view"]
            board = {b["question"]["number"]: b["submissions"] for b in m1["view"]["board"]}
            assert board[number][-1]["group"] == group  # 剛送出的排在該題最後

        final = recv_final_board(client, t1)
        q1 = final["board"][0]["submissions"]
        assert [(s["group"], s["rank"]) for s in q1] == [("Group3", 1), ("Group1", 2), ("Group2", 3)]
        assert final["board"][2]["submissions"] == [
            {"group": "Group2", "rank": 1, "answers": ["Group2-3"]}
        ]


def recv_final_board(client, teacher):
    return client.get("/api/view", headers=bearer(teacher)).json()["view"]


def test_teacher_reauth_snapshot_equals_get_view(client, state):
    students, t1, _ = setup(state)
    post_answer(client, students["Group1"], "3", ["c"])
    post_answer(client, students["Group2"], "3", ["d"])
    with ExitStack() as stack:
        _, snapshot = connect(client, stack, t1)
        http = client.get("/api/view", headers=bearer(t1)).json()["view"]
    assert snapshot["view"] == http
    assert snapshot["view"]["phase"] == "ANSWERING"
    assert [s["group"] for s in snapshot["view"]["board"][2]["submissions"]] == ["Group1", "Group2"]


def test_teacher_snapshot_keeps_member_counts_next_to_the_view(client, state):
    _, t1, _ = setup(state)
    with ExitStack() as stack:
        _, snapshot = connect(client, stack, t1)
    assert {"type", "role", "phase", "groups", "view"} == set(snapshot)
    assert snapshot["groups"][0] == {"code": "Group1", "memberCount": 1}
