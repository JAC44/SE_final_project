"""送出被接受只推送給送出組成員與全部老師；被拒絕不推送（research R7）。"""

import time
from contextlib import ExitStack

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_sample, recv, set_phase
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    assert ws.receive_json()["type"] == "snapshot"
    return ws


def assert_quiet(ws):
    """下一則訊息就是 pong：代表之前沒有任何訊息排隊。"""
    ws.send_json({"type": "ping"})
    assert recv(ws) == {"type": "pong"}


def post_answers(client, student, number, answers):
    return client.post(
        "/api/answers",
        json={"questionNumber": number, "answers": answers},
        headers=bearer(student),
    )


def setup(state):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)  # 直接設定：連線前後都不會有階段推送
    reg = state.session_registry
    return {
        "g1a": reg.create_student("Group1"),
        "g1b": reg.create_student("Group1"),
        "g2": reg.create_student("Group2"),
        "t1": reg.create_teacher(),
        "t2": reg.create_teacher(),
    }


def test_accepted_submission_reaches_own_group_and_all_teachers(client, state):
    s = setup(state)
    with ExitStack() as stack:
        sockets = {name: connect(client, stack, sess) for name, sess in s.items()}

        start = time.monotonic()
        r = post_answers(client, s["g1a"], "1", ["第一格", "第二格"])
        assert r.status_code == 200

        for name in ("g1a", "g1b"):
            msg = recv(sockets[name])
            assert msg["type"] == "view_updated"
            assert msg["view"]["group"] == "Group1"
            assert msg["view"]["ownSubmissions"] == [
                {"questionNumber": "1", "answers": ["第一格", "第二格"]}
            ]
        for name in ("t1", "t2"):
            msg = recv(sockets[name])
            assert msg["type"] == "view_updated"
            assert msg["view"]["role"] == "teacher"
        assert time.monotonic() - start < 2

        # 他組完全收不到：下一則就是 pong
        assert_quiet(sockets["g2"])


def test_other_group_receives_nothing_when_a_group_submits(client, state):
    s = setup(state)
    with ExitStack() as stack:
        g2 = connect(client, stack, s["g2"])
        g1b = connect(client, stack, s["g1b"])
        assert post_answers(client, s["g1a"], "3", ["c"]).status_code == 200
        assert recv(g1b)["type"] == "view_updated"
        assert_quiet(g2)


def test_rejected_submission_pushes_nothing(client, state):
    s = setup(state)
    with ExitStack() as stack:
        sockets = {name: connect(client, stack, sess) for name, sess in s.items()}

        assert post_answers(client, s["g1a"], "1", ["只有一格"]).status_code == 422  # 格數不符
        assert post_answers(client, s["g1a"], "1", ["", ""]).status_code == 422  # 空白
        assert post_answers(client, s["g1a"], "99", ["x"]).status_code == 404  # 題號不存在

        for ws in sockets.values():
            assert_quiet(ws)


def test_duplicate_submission_by_same_group_pushes_nothing_extra(client, state):
    s = setup(state)
    with ExitStack() as stack:
        g1b = connect(client, stack, s["g1b"])
        t1 = connect(client, stack, s["t1"])
        assert post_answers(client, s["g1a"], "3", ["c"]).status_code == 200
        assert recv(g1b)["type"] == "view_updated"
        assert recv(t1)["type"] == "view_updated"

        assert post_answers(client, s["g1b"], "3", ["另一個答案"]).status_code == 409
        assert_quiet(g1b)
        assert_quiet(t1)
