"""POST /api/results/decisions 與 POST /api/activity/phase/publish-result（contracts/http-api.md）。"""

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer
from tests.isolation import build_scenario, play_to


def decide(client, who, number, kind, group=None, **extra):
    body = {"questionNumber": number, "kind": kind, **extra}
    if group is not None:
        body["winnerGroup"] = group
    return client.post("/api/results/decisions", json=body, headers=bearer(who))


def error(response, status, code, message, **extra):
    assert response.status_code == status, response.text
    assert response.json() == {"error": {"code": code, "message": message, **extra}}


@pytest.fixture
def ended(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.ENDED)
    return scenario


# ------------------------------------------------------------ 決定


def test_change_winner_returns_decision_and_changed(client, ended):
    r = decide(client, ended.teacher, "1", "WINNER", "Group2")
    assert r.status_code == 200
    assert r.json() == {
        "decision": {
            "questionNumber": "1",
            "kind": "WINNER",
            "winnerGroup": "Group2",
            "isDefault": False,
        },
        "changed": True,
    }


def test_mark_no_correct(client, ended):
    r = decide(client, ended.teacher, "3", "NO_CORRECT")
    assert r.status_code == 200
    assert r.json() == {
        "decision": {
            "questionNumber": "3",
            "kind": "NO_CORRECT",
            "winnerGroup": None,
            "isDefault": False,
        },
        "changed": True,
    }


def test_same_as_current_is_unchanged(client, ended):
    # 預設判定：題 1 是最早送出的 Group1
    r = decide(client, ended.teacher, "1", "WINNER", "Group1")
    assert r.status_code == 200
    assert r.json()["changed"] is False
    assert r.json()["decision"]["isDefault"] is True


def test_last_request_wins_without_comparing_the_original(client, ended):
    decide(client, ended.teacher, "1", "WINNER", "Group2")
    r = decide(client, ended.teacher, "1", "WINNER", "Group3", originalWinner="Group1")  # 多餘欄位忽略
    assert r.status_code == 200 and r.json()["changed"] is True
    assert r.json()["decision"]["winnerGroup"] == "Group3"


def test_decision_does_not_change_rank(client, state, ended):
    before = [(s.group_code, s.rank, s.received_seq) for s in state.submission_book.all()]
    decide(client, ended.teacher, "1", "WINNER", "Group3")
    decide(client, ended.teacher, "1", "NO_CORRECT")
    assert [(s.group_code, s.rank, s.received_seq) for s in state.submission_book.all()] == before


# ------------------------------------------------------------ 決定的錯誤


@pytest.mark.parametrize("phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.RESULT_PUBLISHED], ids=lambda p: p.name)
def test_decision_outside_ended_is_locked(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    r = decide(client, scenario.teacher, "1", "NO_CORRECT")
    error(
        r, 409, "DECISION_LOCKED", f"目前階段為「{phase.display_name}」，無法變更判定", phase=phase.name
    )


def test_unknown_question(client, ended):
    error(decide(client, ended.teacher, "99", "NO_CORRECT"), 404, "QUESTION_NOT_FOUND", "題號不存在")


def test_group_that_did_not_submit(client, ended):
    r = decide(client, ended.teacher, "1", "WINNER", "Group4")
    error(r, 422, "GROUP_NOT_SUBMITTED", "只能選擇有送出此題答案的組別")


def test_winner_for_a_question_nobody_submitted(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    client.post("/api/activity/phase/open-answering", headers=bearer(scenario.teacher))
    client.post("/api/activity/phase/end-answering", headers=bearer(scenario.teacher))
    r = decide(client, scenario.teacher, "1", "WINNER", "Group1")
    error(r, 422, "GROUP_NOT_SUBMITTED", "只能選擇有送出此題答案的組別")
    ok = decide(client, scenario.teacher, "1", "NO_CORRECT")
    assert ok.status_code == 200 and ok.json()["changed"] is False


def test_student_gets_forbidden(client, ended):
    r = decide(client, ended.students["Group1"], "1", "NO_CORRECT")
    error(r, 403, "FORBIDDEN", "只有老師可以執行此操作")


def test_missing_token_is_unauthenticated(client, ended):
    r = client.post("/api/results/decisions", json={"questionNumber": "1", "kind": "NO_CORRECT"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize(
    "body",
    [
        {"questionNumber": "1", "kind": "MAYBE"},
        {"questionNumber": "1", "kind": "winner"},
        {"questionNumber": "1"},
        {"kind": "NO_CORRECT"},
        {"questionNumber": 1, "kind": "NO_CORRECT"},
        {},
    ],
)
def test_invalid_body_is_validation_error(client, ended, body):
    r = client.post("/api/results/decisions", json=body, headers=bearer(ended.teacher))
    error(r, 422, "VALIDATION_ERROR", "請求內容格式不正確")


# ------------------------------------------------------------ 公布結果


def test_publish_result_from_ended(client, state, ended):
    r = client.post("/api/activity/phase/publish-result", headers=bearer(ended.teacher))
    assert r.status_code == 200
    assert r.json() == {"accepted": True, "phase": "RESULT_PUBLISHED"}
    assert state.activity.phase is ActivityPhase.RESULT_PUBLISHED


@pytest.mark.parametrize("phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.RESULT_PUBLISHED], ids=lambda p: p.name)
def test_publish_result_requires_ended(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    r = client.post("/api/activity/phase/publish-result", headers=bearer(scenario.teacher))
    error(
        r,
        409,
        "INVALID_TRANSITION",
        f"目前階段為「{phase.display_name}」，無法執行此操作",
        phase=phase.name,
    )


def test_second_publish_gets_invalid_transition(client, ended):
    assert client.post("/api/activity/phase/publish-result", headers=bearer(ended.teacher)).status_code == 200
    r = client.post("/api/activity/phase/publish-result", headers=bearer(ended.teacher))
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_TRANSITION"


def test_publish_result_student_forbidden_and_anonymous_unauthenticated(client, ended):
    r = client.post("/api/activity/phase/publish-result", headers=bearer(ended.students["Group1"]))
    error(r, 403, "FORBIDDEN", "只有老師可以執行此操作")
    assert client.post("/api/activity/phase/publish-result").status_code == 401


def test_published_decision_is_the_latest_one(client, ended):
    decide(client, ended.teacher, "1", "WINNER", "Group3")
    client.post("/api/activity/phase/publish-result", headers=bearer(ended.teacher))
    view = client.get("/api/view", headers=bearer(ended.students["Group1"])).json()["view"]
    q1 = next(r for r in view["results"] if r["question"]["number"] == "1")
    assert q1["decision"] == {"kind": "WINNER", "winnerGroup": "Group3"}
    after = decide(client, ended.teacher, "1", "WINNER", "Group2")
    assert after.status_code == 409
