import time
from contextlib import ExitStack

import pytest
from starlette.websockets import WebSocketDisconnect


def connect(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    assert ws.receive_json()["type"] == "snapshot"
    return ws


def expect_closed_4410(ws):
    with pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_json()
    assert exc.value.code == 4410


def setup(client, stack, state, make_teacher_session, make_student_session):
    teacher = make_teacher_session()
    a1, a2 = make_student_session("Group1"), make_student_session("Group1")
    other = make_student_session("Group2")
    tws = connect(client, stack, teacher.session_id)
    ws_a = [connect(client, stack, s.session_id) for s in (a1, a2)]
    ws_other = connect(client, stack, other.session_id)
    return teacher, (a1, a2), tws, ws_a, ws_other


def test_remove_group_kicks_members(client, state, make_teacher_session, make_student_session):
    with ExitStack() as stack:
        teacher, (a1, _), tws, ws_a, ws_other = setup(
            client, stack, state, make_teacher_session, make_student_session
        )
        start = time.monotonic()
        r = client.delete("/api/groups/Group1", headers={"Authorization": f"Bearer {teacher.session_id}"})
        assert r.status_code == 200
        for ws in ws_a:
            assert ws.receive_json() == {
                "type": "kicked", "reason": "GROUP_REMOVED", "message": "該組別已被移除",
            }
            expect_closed_4410(ws)
        assert time.monotonic() - start < 2  # SC-009

        msg = tws.receive_json()
        assert msg["type"] == "groups_updated"
        assert all(g["code"] != "Group1" for g in msg["groups"])

        ws_other.send_json({"type": "ping"})
        assert ws_other.receive_json() == {"type": "pong"}  # 其他組別沒收到任何訊息

    # 被踢回的 token 重新認證 → 4401
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": a1.session_id})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_rename_group_kicks_with_new_code(client, state, make_teacher_session, make_student_session):
    with ExitStack() as stack:
        teacher, _, tws, ws_a, ws_other = setup(
            client, stack, state, make_teacher_session, make_student_session
        )
        start = time.monotonic()
        r = client.patch(
            "/api/groups/Group1",
            json={"newCode": "TeamC"},
            headers={"Authorization": f"Bearer {teacher.session_id}"},
        )
        assert r.status_code == 200 and r.json()["kickedMembers"] == 2
        for ws in ws_a:
            assert ws.receive_json() == {
                "type": "kicked",
                "reason": "GROUP_RENAMED",
                "newCode": "TeamC",
                "message": "組別代碼已變更為 TeamC，請以新代碼重新加入",
            }
            expect_closed_4410(ws)
        assert time.monotonic() - start < 2

        msg = tws.receive_json()
        assert msg["type"] == "groups_updated"
        assert msg["groups"][0] == {"code": "TeamC", "memberCount": 0}

        ws_other.send_json({"type": "ping"})
        assert ws_other.receive_json() == {"type": "pong"}
