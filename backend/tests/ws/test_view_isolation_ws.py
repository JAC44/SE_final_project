"""WebSocket 通道的資訊隔離：他組送出時本組完全收不到訊息；各階段推送不含他組資訊（SC-005）。"""

from contextlib import ExitStack

from tests.answering_helpers import bearer, import_sample, recv
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE
from tests.isolation import GROUPS, Scenario, assert_student_isolated, marker


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    return ws, snapshot


def assert_quiet(ws):
    ws.send_json({"type": "ping"})
    assert recv(ws) == {"type": "pong"}


def make_scenario(state) -> Scenario:
    """準備中的三組學生與一位老師（階段由測試以 HTTP 轉換，才會有真實的推送）。"""
    import_sample(state, GROUP_SAMPLE)
    students = {g: state.session_registry.create_student(g) for g in GROUPS}
    teacher = state.session_registry.create_teacher()
    ids = {s.session_id for s in students.values()} | {teacher.session_id}
    return Scenario(students, teacher, ids)


def post_answer(client, student, number, answers):
    return client.post(
        "/api/answers",
        json={"questionNumber": number, "answers": answers},
        headers=bearer(student),
    )


def test_group2_submission_is_invisible_to_group1_and_group3(client, state):
    scenario = make_scenario(state)
    with ExitStack() as stack:
        sockets = {g: connect(client, stack, s)[0] for g, s in scenario.students.items()}
        teacher_ws, _ = connect(client, stack, scenario.teacher)

        assert (
            client.post("/api/activity/phase/open-answering", headers=bearer(scenario.teacher)).status_code
            == 200
        )
        for ws in (*sockets.values(), teacher_ws):
            assert recv(ws)["type"] == "phase_changed"
            assert recv(ws)["type"] == "view_updated"

        assert post_answer(client, scenario.students["Group2"], "1", [marker("Group2", "1")] * 2).status_code == 200
        assert recv(sockets["Group2"])["type"] == "view_updated"
        assert recv(teacher_ws)["type"] == "view_updated"
        assert_quiet(sockets["Group1"])  # 完全收不到任何訊息
        assert_quiet(sockets["Group3"])


def test_every_message_a_student_receives_is_isolated_across_phases(client, state):
    scenario = make_scenario(state)
    received: dict[str, list[tuple[str, dict]]] = {g: [] for g in GROUPS}  # (階段, 訊息)
    with ExitStack() as stack:
        sockets = {g: connect(client, stack, s)[0] for g, s in scenario.students.items()}

        def drain(expected_phase: str):
            for group, ws in sockets.items():
                assert recv(ws)["type"] == "phase_changed"
                msg = recv(ws)
                assert msg["type"] == "view_updated"
                assert msg["view"]["phase"] == expected_phase
                received[group].append((expected_phase, msg))

        headers = bearer(scenario.teacher)
        client.post("/api/activity/phase/open-answering", headers=headers)
        drain("ANSWERING")

        for group, student in scenario.students.items():
            for number, cells in (("1", 2), ("2", 2), ("3", 1), ("4", 1)):
                assert post_answer(client, student, number, [marker(group, number)] * cells).status_code == 200
                msg = recv(sockets[group])  # 只有本組成員收到自己組的更新
                assert msg["type"] == "view_updated"
                received[group].append(("ANSWERING", msg))
        for ws in sockets.values():
            assert_quiet(ws)

        client.post("/api/activity/phase/end-answering", headers=headers)
        drain("ENDED")

    for group, items in received.items():
        assert items
        for phase, msg in items:
            assert_student_isolated(msg, phase=phase, group=group, scenario=scenario)


def test_ended_view_updated_contains_no_answers(client, state):
    scenario = make_scenario(state)
    headers = bearer(scenario.teacher)
    with ExitStack() as stack:
        sockets = {g: connect(client, stack, s)[0] for g, s in scenario.students.items()}
        client.post("/api/activity/phase/open-answering", headers=headers)
        for g, ws in sockets.items():
            recv(ws), recv(ws)
        for g, student in scenario.students.items():
            post_answer(client, student, "3", [marker(g, "3")])
            recv(sockets[g])
        client.post("/api/activity/phase/end-answering", headers=headers)
        for g, ws in sockets.items():
            assert recv(ws)["type"] == "phase_changed"
            msg = recv(ws)
            assert msg["view"] == {
                "role": "student",
                "phase": "ENDED",
                "group": g,
                "awaitingConfirmation": True,
            }
