import pytest
from starlette.websockets import WebSocketDisconnect

from app import config


def _auth(ws, token):
    ws.send_json({"type": "auth", "token": token})


def test_unauthenticated_timeout_closes_4401(client, monkeypatch):
    monkeypatch.setattr(config, "WS_AUTH_TIMEOUT_SECONDS", 0.2)
    with client.websocket_connect("/ws") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_invalid_token_closes_4401(client):
    with client.websocket_connect("/ws") as ws:
        _auth(ws, "nope")
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_ping_pong_and_snapshot(client, make_student_session):
    s = make_student_session("Group2")
    with client.websocket_connect("/ws") as ws:
        _auth(ws, s.session_id)
        snap = ws.receive_json()
        # 由 004 修訂：snapshot 新增 view（contracts/websocket.md）；仍為完全相等比對
        assert snap == {
            "type": "snapshot", "role": "student", "phase": "PREPARING", "group": "Group2",
            "view": {"role": "student", "phase": "PREPARING", "group": "Group2"},
        }
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_second_connection_replaces_first_with_4409(client, make_teacher_session):
    t = make_teacher_session()
    with client.websocket_connect("/ws") as ws1:
        _auth(ws1, t.session_id)
        assert ws1.receive_json()["type"] == "snapshot"
        with client.websocket_connect("/ws") as ws2:
            _auth(ws2, t.session_id)
            assert ws2.receive_json()["type"] == "snapshot"
            with pytest.raises(WebSocketDisconnect) as exc:
                ws1.receive_json()
            assert exc.value.code == 4409
            ws2.send_json({"type": "ping"})
            assert ws2.receive_json() == {"type": "pong"}


def test_normal_close_removes_session(client, state, make_student_session):
    s = make_student_session("Group1")
    with client.websocket_connect("/ws") as ws:
        _auth(ws, s.session_id)
        ws.receive_json()
    # 離開 with 區塊以 1000 關閉
    assert state.session_registry.get(s.session_id) is None
