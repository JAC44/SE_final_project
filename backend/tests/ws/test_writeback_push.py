"""寫回的推送（contracts/websocket.md）：開始與結束都推送給所有老師分頁；學生收不到任何訊息、view 沒有 export。"""

import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, recv
from tests.isolation import all_keys, build_scenario, play_to


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    return ws, snapshot


def assert_quiet(ws):
    ws.send_json({"type": "ping"})
    assert recv(ws) == {"type": "pong"}


def published(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.RESULT_PUBLISHED)
    return scenario


def test_start_and_finish_reach_every_teacher_tab_and_a_refresh_sees_the_running_state(
    client, state, fake_gateway
):
    scenario = published(client, state)
    teacher2 = state.session_registry.create_teacher()
    teacher3 = state.session_registry.create_teacher()
    release = threading.Event()
    fake_gateway.write_started.clear()
    fake_gateway.block_until(release, on="write_values")

    with ExitStack() as stack, ThreadPoolExecutor(max_workers=1) as pool:
        t1, _ = connect(client, stack, scenario.teacher)
        t2, _ = connect(client, stack, teacher2)
        students = [connect(client, stack, s)[0] for s in scenario.students.values()]

        future = pool.submit(client.post, "/api/writeback", headers=bearer(scenario.teacher))
        assert fake_gateway.write_started.wait(5)  # 寫回停在第二段

        for ws in (t1, t2):  # 寫回開始：所有老師分頁收到「寫回中」
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            writeback = msg["view"]["export"]["writeback"]
            assert writeback["inProgress"] is True and writeback["last"] is None

        # 老師重新整理（重新 auth）：第一則 snapshot 就顯示寫回進行中
        t3, snapshot = connect(client, stack, teacher3)
        assert snapshot["view"]["export"]["writeback"]["inProgress"] is True
        assert snapshot["view"]["export"]["writeback"]["last"] is None

        release.set()
        response = future.result(timeout=10)
        assert response.status_code == 200 and response.json()["status"] == "SUCCEEDED"

        for ws in (t1, t2, t3):  # 寫回結束：三個分頁都收到 last
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            writeback = msg["view"]["export"]["writeback"]
            assert writeback["inProgress"] is False
            assert writeback["last"]["status"] == "SUCCEEDED"
            assert writeback["last"] == response.json()

        for ws in students:  # 學生在整個過程收不到任何訊息
            assert_quiet(ws)


def test_failed_and_interrupted_results_are_pushed_to_the_teacher_tabs_too(client, state, fake_gateway):
    scenario = published(client, state)
    teacher2 = state.session_registry.create_teacher()
    with ExitStack() as stack:
        t1, _ = connect(client, stack, scenario.teacher)
        t2, _ = connect(client, stack, teacher2)

        fake_gateway.deny_edit = True
        client.post("/api/writeback", headers=bearer(scenario.teacher))
        for ws in (t1, t2):
            start, finish = recv(ws), recv(ws)
            assert start["view"]["export"]["writeback"]["inProgress"] is True
            last = finish["view"]["export"]["writeback"]["last"]
            assert finish["view"]["export"]["writeback"]["inProgress"] is False
            assert (last["status"], last["errorCode"]) == ("FAILED", "EDIT_PERMISSION_REQUIRED")

        fake_gateway.deny_edit = False
        fake_gateway.interrupt_before_apply = True
        client.post("/api/writeback", headers=bearer(scenario.teacher))
        for ws in (t1, t2):
            recv(ws)
            last = recv(ws)["view"]["export"]["writeback"]["last"]
            assert (last["status"], last["errorCode"]) == ("INTERRUPTED", "WRITE_INTERRUPTED")


def test_a_rejected_writeback_pushes_nothing(client, state, fake_gateway):
    scenario = published(client, state)
    state.export_state.writeback_in_progress = True
    with ExitStack() as stack:
        t1, _ = connect(client, stack, scenario.teacher)
        assert client.post("/api/writeback", headers=bearer(scenario.teacher)).status_code == 409
        assert_quiet(t1)


@pytest.mark.parametrize("phase", list(ActivityPhase), ids=lambda p: p.name)
def test_students_never_get_the_export_block_through_websocket_or_reconnect(
    client, state, fake_gateway, phase
):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    with ExitStack() as stack:
        sockets = {}
        for group, student in scenario.students.items():
            ws, snapshot = connect(client, stack, student)
            assert "export" not in all_keys(snapshot)
            sockets[group] = ws
        if phase is ActivityPhase.RESULT_PUBLISHED:
            assert client.get("/api/results/export.csv", headers=bearer(scenario.teacher)).status_code == 200
            assert client.post("/api/writeback", headers=bearer(scenario.teacher)).status_code == 200
            teacher_view = client.get("/api/view", headers=bearer(scenario.teacher)).json()["view"]
            assert "export" in teacher_view  # 老師端確實有
            for ws in sockets.values():
                assert_quiet(ws)  # 學生沒有收到任何推送
        # 重新連線（同一個 token 重新 auth）的 snapshot 也沒有 export
        for student in scenario.students.values():
            ws, snapshot = connect(client, stack, student)
            assert "export" not in all_keys(snapshot)
