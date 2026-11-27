"""重新開始的推送（contracts/websocket.md）：全部在 2 秒內；學生不被踢、連線不關閉、token 持續有效。"""

import time
from contextlib import ExitStack

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, recv
from tests.isolation import GROUPS, build_scenario, play_to

RESTART = "/api/activity/phase/restart"


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    assert ws.receive_json()["type"] == "snapshot"
    return ws


def assert_quiet(ws):
    """下一則訊息就是 pong：之前沒有任何訊息排隊，連線也沒有被關閉。"""
    ws.send_json({"type": "ping"})
    assert recv(ws) == {"type": "pong"}


def finished_round(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)  # 連線之前先完成一場，之後的訊息才容易讀
    return scenario, state.session_registry.create_teacher()


@pytest.mark.parametrize("phase", [ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED], ids=lambda p: p.name)
def test_restart_pushes_in_order_within_2_seconds(client, state, phase):
    scenario, teacher2 = finished_round(client, state, phase)
    with ExitStack() as stack:
        t1 = connect(client, stack, scenario.teacher)
        t2 = connect(client, stack, teacher2)
        students = {g: connect(client, stack, s) for g, s in scenario.students.items()}

        start = time.monotonic()
        r = client.post(RESTART, headers=bearer(scenario.teacher))
        assert r.status_code == 200

        for ws in (t1, t2):  # 老師：phase_changed → questions_updated(null) → view_updated
            first = recv(ws)
            assert first["type"] == "phase_changed" and first["phase"] == "PREPARING"
            assert recv(ws) == {"type": "questions_updated", "summary": None}
            third = recv(ws)
            assert third["type"] == "view_updated"
            assert third["view"] == {"role": "teacher", "phase": "PREPARING"}
        for group, ws in students.items():  # 學生：phase_changed → view_updated
            first = recv(ws)
            assert first["type"] == "phase_changed" and first["phase"] == "PREPARING"
            second = recv(ws)
            assert second == {
                "type": "view_updated",
                "view": {"role": "student", "phase": "PREPARING", "group": group},
            }
        assert time.monotonic() - start < 2

        # 學生沒有 kicked、沒有 questions_updated，連線沒有被關閉
        for ws in students.values():
            assert_quiet(ws)
        for ws in (t1, t2):
            assert_quiet(ws)


def test_students_keep_their_connection_and_token_after_restart(client, state):
    scenario, _ = finished_round(client, state, ActivityPhase.RESULT_PUBLISHED)
    with ExitStack() as stack:
        sockets = {g: connect(client, stack, s) for g, s in scenario.students.items()}
        client.post(RESTART, headers=bearer(scenario.teacher))
        for ws in sockets.values():
            recv(ws), recv(ws)
        # 同一個 token 重新 auth 的第一則 snapshot 也是準備中結構，且 GET /api/view 相同
        for group, student in scenario.students.items():
            http = client.get("/api/view", headers=bearer(student)).json()["view"]
            assert http == {"role": "student", "phase": "PREPARING", "group": group}
        # 身分仍在登錄表，沒有被移除
        for student in scenario.students.values():
            assert state.session_registry.get(student.session_id) is student


def test_reconnect_after_restart_gets_the_preparing_snapshot(client, state):
    scenario, _ = finished_round(client, state, ActivityPhase.RESULT_PUBLISHED)
    client.post(RESTART, headers=bearer(scenario.teacher))
    student = scenario.students["Group1"]
    with ExitStack() as stack:
        ws = stack.enter_context(client.websocket_connect("/ws"))
        ws.send_json({"type": "auth", "token": student.session_id})
        snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    assert snapshot["phase"] == "PREPARING"
    assert snapshot["view"] == {"role": "student", "phase": "PREPARING", "group": "Group1"}


@pytest.mark.parametrize("phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING], ids=lambda p: p.name)
def test_rejected_restart_pushes_nothing(client, state, phase):
    scenario, teacher2 = finished_round(client, state, phase)
    with ExitStack() as stack:
        sockets = [connect(client, stack, scenario.teacher), connect(client, stack, teacher2)]
        sockets += [connect(client, stack, s) for s in scenario.students.values()]
        r = client.post(RESTART, headers=bearer(scenario.teacher))
        assert r.status_code == 409
        for ws in sockets:
            assert_quiet(ws)


def test_blocked_restart_pushes_nothing(client, state):
    scenario, teacher2 = finished_round(client, state, ActivityPhase.RESULT_PUBLISHED)
    state.export_state.writeback_in_progress = True
    with ExitStack() as stack:
        sockets = [connect(client, stack, scenario.teacher), connect(client, stack, teacher2)]
        sockets += [connect(client, stack, s) for s in scenario.students.values()]
        r = client.post(RESTART, headers=bearer(scenario.teacher))
        assert r.status_code == 409 and r.json()["error"]["code"] == "RESTART_BLOCKED"
        for ws in sockets:
            assert_quiet(ws)
