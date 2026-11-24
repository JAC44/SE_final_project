"""HTTP 通道的資訊隔離：GET /api/view 與 POST /api/answers 的回應（constitution 原則 II）。"""

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, set_phase
from tests.isolation import (
    GROUPS,
    assert_student_isolated,
    build_scenario,
    marker,
    submit_marked_answers,
)

PHASES = [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.ENDED]


@pytest.fixture
def marked(client, state):
    scenario = build_scenario(state)
    submit_marked_answers(client, state, scenario)
    return scenario


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_get_view_is_isolated_in_every_phase(client, state, marked, phase, group):
    set_phase(state, phase)
    r = client.get("/api/view", headers=bearer(marked.students[group]))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"view"}
    assert body["view"]["phase"] == phase.name
    assert_student_isolated(body, phase=phase.name, group=group, scenario=marked)


# ------------------------------- T038：擴充到「結果已公布」與老師端四個階段（真實的階段轉換）

from tests.isolation import assert_teacher_view, play_to  # noqa: E402

ALL_PHASES = list(ActivityPhase)


@pytest.mark.parametrize("phase", ALL_PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_get_view_student_matrix_covers_every_phase(client, state, phase, group):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    r = client.get("/api/view", headers=bearer(scenario.students[group]))
    assert r.status_code == 200
    assert r.json()["view"]["phase"] == phase.name
    assert_student_isolated(r.json(), phase=phase.name, group=group, scenario=scenario)


@pytest.mark.parametrize("phase", ALL_PHASES, ids=lambda p: p.name)
def test_get_view_teacher_matrix_covers_every_phase(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    r = client.get("/api/view", headers=bearer(scenario.teacher))
    assert r.status_code == 200
    assert_teacher_view(r.json(), phase=phase.name, scenario=scenario)


def test_responses_of_result_endpoints_are_isolated_for_the_teacher(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.ENDED)
    r = client.post(
        "/api/results/decisions",
        json={"questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group2"},
        headers=bearer(scenario.teacher),
    )
    assert r.status_code == 200
    text = str(r.json())
    for forbidden in ("submittedBy", "receivedSeq", "SECRET", "sessionToken"):
        assert forbidden not in text


def test_get_view_requires_a_valid_token(client):
    assert client.get("/api/view").status_code == 401
    assert client.get("/api/view", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_successful_submit_response_is_isolated(client, state):
    scenario = build_scenario(state)
    # 先讓 Group1、Group3 送出，再看 Group2 送出的回應
    for group in ("Group1", "Group3"):
        r = client.post(
            "/api/answers",
            json={"questionNumber": "3", "answers": [marker(group, "3")]},
            headers=bearer(scenario.students[group]),
        )
        assert r.status_code == 200
        assert_student_isolated(r.json(), phase="ANSWERING", group=group, scenario=scenario)

    r = client.post(
        "/api/answers",
        json={"questionNumber": "3", "answers": [marker("Group2", "3")]},
        headers=bearer(scenario.students["Group2"]),
    )
    assert r.status_code == 200
    assert_student_isolated(r.json(), phase="ANSWERING", group="Group2", scenario=scenario)
    assert r.json()["view"]["ownSubmissions"] == [
        {"questionNumber": "3", "answers": [marker("Group2", "3")]}
    ]


def test_failed_submit_responses_are_isolated(client, state):
    scenario = build_scenario(state)
    submit_marked_answers(client, state, scenario)
    student = scenario.students["Group2"]
    attempts = [
        ("1", [marker("Group2", "1")] * 2),  # ALREADY_SUBMITTED
        ("99", ["x"]),  # QUESTION_NOT_FOUND
        ("1", ["only one"]),  # CELL_COUNT_MISMATCH
    ]
    for number, answers in attempts:
        r = client.post(
            "/api/answers",
            json={"questionNumber": number, "answers": answers},
            headers=bearer(student),
        )
        assert r.status_code >= 400
        assert_student_isolated(r.json(), phase="ANSWERING", group="Group2", scenario=scenario)

    set_phase(state, ActivityPhase.ENDED)
    r = client.post(
        "/api/answers",
        json={"questionNumber": "1", "answers": ["a", "b"]},
        headers=bearer(student),
    )
    assert r.status_code == 409
    assert_student_isolated(r.json(), phase="ENDED", group="Group2", scenario=scenario)


def test_student_cannot_set_decisions(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.ENDED)
    r = client.post(
        "/api/results/decisions",
        json={"questionNumber": "1", "kind": "NO_CORRECT"},
        headers=bearer(scenario.students["Group1"]),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_student_cannot_publish_results(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.ENDED)
    r = client.post(
        "/api/activity/phase/publish-result", headers=bearer(scenario.students["Group1"])
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"
