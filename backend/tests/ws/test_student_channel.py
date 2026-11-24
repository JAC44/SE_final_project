import pytest
from starlette.websockets import WebSocketDisconnect

from app.domain.phase import ActivityPhase


def auth(ws, token):
    ws.send_json({"type": "auth", "token": token})


def join(client, code="Group1"):
    return client.post("/api/students/join", json={"groupCode": code}).json()["sessionToken"]


def test_student_snapshot_has_no_other_groups(client):
    token = join(client, "Group4")
    with client.websocket_connect("/ws") as ws:
        auth(ws, token)
        # 由 004 修訂：snapshot 新增 view（contracts/websocket.md）；仍為完全相等比對
        assert ws.receive_json() == {
            "type": "snapshot", "role": "student", "phase": "PREPARING", "group": "Group4",
            "view": {"role": "student", "phase": "PREPARING", "group": "Group4"},
        }


def test_student_does_not_receive_groups_updated_but_teacher_does(client, make_teacher_session):
    teacher = make_teacher_session()
    s1 = join(client, "Group1")
    with client.websocket_connect("/ws") as tws, client.websocket_connect("/ws") as sws:
        auth(tws, teacher.session_id)
        assert tws.receive_json()["type"] == "snapshot"
        auth(sws, s1)
        assert sws.receive_json()["type"] == "snapshot"

        join(client, "Group1")  # 另一位學生加入
        msg = tws.receive_json()
        assert msg["type"] == "groups_updated"
        assert msg["groups"][0] == {"code": "Group1", "memberCount": 2}

        sws.send_json({"type": "ping"})
        assert sws.receive_json() == {"type": "pong"}  # 沒有夾帶 groups_updated


def test_leaving_decrements_count_for_teacher(client, make_teacher_session):
    teacher = make_teacher_session()
    s1 = join(client, "Group1")
    with client.websocket_connect("/ws") as tws:
        auth(tws, teacher.session_id)
        tws.receive_json()
        with client.websocket_connect("/ws") as sws:
            auth(sws, s1)
            sws.receive_json()
            sws.close(code=1001)
        msg = tws.receive_json()
        assert msg["type"] == "groups_updated"
        assert msg["groups"][0]["memberCount"] == 0


def test_reconnect_within_grace_gets_current_snapshot(client, state):
    token = join(client, "Group1")
    with client.websocket_connect("/ws") as ws:
        auth(ws, token)
        ws.receive_json()
        ws.close(code=1006)
    state.activity.phase = ActivityPhase.ANSWERING
    with client.websocket_connect("/ws") as ws:
        auth(ws, token)
        snap = ws.receive_json()
        assert snap["type"] == "snapshot"
        assert snap["phase"] == "ANSWERING"


def test_reconnect_after_grace_is_4401(client, state, clock):
    token = join(client, "Group1")
    with client.websocket_connect("/ws") as ws:
        auth(ws, token)
        ws.receive_json()
        ws.close(code=1006)
    clock.advance(11)
    assert state.session_registry.sweep_expired()
    with client.websocket_connect("/ws") as ws:
        auth(ws, token)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401
