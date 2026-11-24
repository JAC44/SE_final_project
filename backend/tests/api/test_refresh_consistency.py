"""重新整理與目前階段一致（US6）：學生重新加入、老師重新登入後的 snapshot.view 與 GET /api/view 相同，
且內容符合 contracts/view-projection.md 該階段的結構。"""

from contextlib import ExitStack

import pytest

from app.domain.phase import ActivityPhase
from tests.isolation import (
    GROUPS,
    assert_student_isolated,
    assert_teacher_view,
    build_scenario,
    marker,
    play_to,
)

PHASES = list(ActivityPhase)


def first_snapshot(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    return snapshot


def played(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    return scenario


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
def test_student_rejoining_sees_the_current_phase_view(client, state, phase):
    scenario = played(client, state, phase)
    joined = client.post("/api/students/join", json={"groupCode": "Group2"}).json()
    token = joined["sessionToken"]
    with ExitStack() as stack:
        snapshot = first_snapshot(client, stack, token)
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"}).json()["view"]
    view = snapshot["view"]
    assert view == http
    assert snapshot["phase"] == view["phase"] == phase.name
    assert_student_isolated(view, phase=phase.name, group="Group2", scenario=scenario)

    if phase is ActivityPhase.PREPARING:
        assert view == {"role": "student", "phase": "PREPARING", "group": "Group2"}
    elif phase is ActivityPhase.ANSWERING:
        assert [q["number"] for q in view["questions"]] == ["1", "2", "3", "4"]
        assert [s["questionNumber"] for s in view["ownSubmissions"]] == ["1", "2", "3", "4"]
        assert all(set(s["answers"]) == {marker("Group2", s["questionNumber"])} for s in view["ownSubmissions"])
    elif phase is ActivityPhase.ENDED:
        assert view == {
            "role": "student",
            "phase": "ENDED",
            "group": "Group2",
            "awaitingConfirmation": True,
        }
    else:
        assert set(view) == {"role", "phase", "group", "results"}
        assert len(view["results"]) == 4


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
def test_teacher_logging_in_again_sees_the_current_phase_view(client, state, phase):
    scenario = played(client, state, phase)
    login = client.post("/api/auth/teacher/login", json={"account": "T001", "password": "T001"})
    assert login.status_code == 200
    token = login.json()["sessionToken"]
    assert login.json()["phase"] == phase.name
    scenario.session_ids.add(token)
    with ExitStack() as stack:
        snapshot = first_snapshot(client, stack, token)
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"}).json()["view"]
    assert snapshot["view"] == http
    assert snapshot["phase"] == phase.name
    assert_teacher_view(http, phase=phase.name, scenario=scenario)

    if phase is ActivityPhase.PREPARING:
        assert http == {"role": "teacher", "phase": "PREPARING"}
    elif phase is ActivityPhase.ANSWERING:
        assert [len(b["submissions"]) for b in http["board"]] == [3, 3, 3, 3]
    elif phase is ActivityPhase.ENDED:
        assert len(http["decisions"]) == 4
    else:
        assert len(http["results"]) == 4


@pytest.mark.parametrize("group", GROUPS)
def test_group_member_refreshing_during_answering_keeps_own_submissions(client, state, group):
    scenario = played(client, state, ActivityPhase.ANSWERING)
    token = scenario.students[group].session_id
    with ExitStack() as stack:
        snapshot = first_snapshot(client, stack, token)
    assert [s["questionNumber"] for s in snapshot["view"]["ownSubmissions"]] == ["1", "2", "3", "4"]
