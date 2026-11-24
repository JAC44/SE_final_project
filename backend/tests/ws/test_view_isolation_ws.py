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


def test_full_flow_scans_every_student_and_teacher_message_through_publish(client, state):
    """T038：開啟 → 送出 → 結束 → 改選 → 公布；學生與老師收到的每則 view_updated 都通過各自的掃描。"""
    from tests.isolation import assert_teacher_view

    scenario = make_scenario(state)
    headers = bearer(scenario.teacher)
    student_msgs: dict[str, list[tuple[str, dict]]] = {g: [] for g in GROUPS}
    teacher_msgs: list[tuple[str, dict]] = []

    with ExitStack() as stack:
        sockets = {g: connect(client, stack, s)[0] for g, s in scenario.students.items()}
        teacher_ws, _ = connect(client, stack, scenario.teacher)

        def read_phase_change(expected_phase: str):
            for g, ws in sockets.items():
                assert recv(ws)["type"] == "phase_changed"
                msg = recv(ws)
                assert msg["type"] == "view_updated"
                student_msgs[g].append((expected_phase, msg))
            assert recv(teacher_ws)["type"] == "phase_changed"
            teacher_msgs.append((expected_phase, recv(teacher_ws)))

        client.post("/api/activity/phase/open-answering", headers=headers)
        read_phase_change("ANSWERING")
        for g, student in scenario.students.items():
            for number, cells in (("1", 2), ("2", 2), ("3", 1), ("4", 1)):
                assert post_answer(client, student, number, [marker(g, number)] * cells).status_code == 200
                student_msgs[g].append(("ANSWERING", recv(sockets[g])))
                teacher_msgs.append(("ANSWERING", recv(teacher_ws)))
        client.post("/api/activity/phase/end-answering", headers=headers)
        read_phase_change("ENDED")

        r = client.post(
            "/api/results/decisions",
            json={"questionNumber": "2", "kind": "WINNER", "winnerGroup": "Group3"},
            headers=headers,
        )
        assert r.status_code == 200
        teacher_msgs.append(("ENDED", recv(teacher_ws)))
        for ws in sockets.values():
            assert_quiet(ws)  # 判定變更學生收不到

        client.post("/api/activity/phase/publish-result", headers=headers)
        read_phase_change("RESULT_PUBLISHED")

        # 公布後：每個連線最後一則 view_updated、GET /api/view、重新 auth 的 snapshot.view 三者相同
        for g, student in scenario.students.items():
            last = student_msgs[g][-1][1]["view"]
            http = client.get("/api/view", headers=bearer(student)).json()["view"]
            assert last == http
            assert_student_isolated(http, phase="RESULT_PUBLISHED", group=g, scenario=scenario)
        last_teacher = teacher_msgs[-1][1]["view"]
        assert last_teacher == client.get("/api/view", headers=headers).json()["view"]

    for g, items in student_msgs.items():
        assert items
        for phase, msg in items:
            assert_student_isolated(msg, phase=phase, group=g, scenario=scenario)
    for phase, msg in teacher_msgs:
        assert_teacher_view(msg, phase=phase, scenario=scenario)

    # 公布後才加入的新成員：第一則 snapshot.view 與 GET /api/view 相同，且通過掃描
    for g in GROUPS:
        token = client.post("/api/students/join", json={"groupCode": g}).json()["sessionToken"]
        with ExitStack() as stack2:
            ws = stack2.enter_context(client.websocket_connect("/ws"))
            ws.send_json({"type": "auth", "token": token})
            snap = ws.receive_json()
            http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"}).json()["view"]
        assert snap["view"] == http
        assert_student_isolated(snap, phase="RESULT_PUBLISHED", group=g, scenario=scenario)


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
