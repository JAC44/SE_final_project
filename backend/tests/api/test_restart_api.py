"""POST /api/activity/phase/restart（contracts/http-api.md）。"""

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_sample
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE
from tests.isolation import GROUPS, build_scenario, play_to

RESTART = "/api/activity/phase/restart"


def restart(client, who):
    return client.post(RESTART, headers=bearer(who))


def played(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    return scenario


@pytest.mark.parametrize("phase", [ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED], ids=lambda p: p.name)
def test_restart_returns_accepted_and_preparing(client, state, phase):
    scenario = played(client, state, phase)
    r = restart(client, scenario.teacher)
    assert r.status_code == 200
    assert r.json() == {"accepted": True, "phase": "PREPARING"}
    assert state.activity.phase is ActivityPhase.PREPARING


@pytest.mark.parametrize("phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING], ids=lambda p: p.name)
def test_restart_outside_ended_or_published_is_not_allowed(client, state, phase):
    scenario = played(client, state, phase)
    r = restart(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json() == {
        "error": {
            "code": "RESTART_NOT_ALLOWED",
            "message": "只有搶答結束後才能重新開始",
            "phase": phase.name,
        }
    }
    assert state.activity.phase is phase


def test_restart_blocked_while_writeback_in_progress(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    state.export_state.writeback_in_progress = True
    r = restart(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json() == {"error": {"code": "RESTART_BLOCKED", "message": "匯入或寫回進行中，請稍後再試"}}
    assert state.activity.phase is ActivityPhase.RESULT_PUBLISHED
    assert state.question_bank.current() is not None


def test_restart_blocked_while_import_in_progress(client, state):
    scenario = played(client, state, ActivityPhase.ENDED)
    state.import_service._import_in_progress = True
    r = restart(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "RESTART_BLOCKED"
    assert state.activity.phase is ActivityPhase.ENDED


def test_student_gets_forbidden_and_anonymous_gets_unauthenticated(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    r = restart(client, scenario.students["Group1"])
    assert r.status_code == 403
    assert r.json() == {"error": {"code": "FORBIDDEN", "message": "只有老師可以執行此操作"}}
    anonymous = client.post(RESTART)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHENTICATED"
    assert state.activity.phase is ActivityPhase.RESULT_PUBLISHED


def test_second_restart_is_rejected_because_the_phase_is_already_preparing(client, state):
    scenario = played(client, state, ActivityPhase.ENDED)
    assert restart(client, scenario.teacher).status_code == 200
    r = restart(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json()["error"] == {
        "code": "RESTART_NOT_ALLOWED",
        "message": "只有搶答結束後才能重新開始",
        "phase": "PREPARING",
    }


def test_import_status_current_is_null_after_restart(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    before = client.get("/api/questions/import-status", headers=bearer(scenario.teacher)).json()
    assert before["current"] is not None
    assert restart(client, scenario.teacher).status_code == 200
    after = client.get("/api/questions/import-status", headers=bearer(scenario.teacher))
    assert after.status_code == 200
    assert after.json()["current"] is None
    assert after.json()["importInProgress"] is False


@pytest.mark.parametrize("group", GROUPS)
def test_student_token_still_works_and_the_view_is_the_preparing_structure(client, state, group):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    assert restart(client, scenario.teacher).status_code == 200
    r = client.get("/api/view", headers=bearer(scenario.students[group]))
    assert r.status_code == 200
    assert r.json()["view"] == {"role": "student", "phase": "PREPARING", "group": group}


def test_teacher_token_still_works_and_the_view_is_preparing(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    assert restart(client, scenario.teacher).status_code == 200
    r = client.get("/api/view", headers=bearer(scenario.teacher))
    assert r.status_code == 200
    assert r.json()["view"] == {"role": "teacher", "phase": "PREPARING"}
    assert client.get("/api/groups", headers=bearer(scenario.teacher)).status_code == 200


def test_group_list_is_unchanged_after_restart(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    added = client.post("/api/groups", json={"code": "TeamX"}, headers=bearer(scenario.teacher))
    assert added.status_code == 201
    play_to(client, state, scenario, ActivityPhase.RESULT_PUBLISHED)
    before = client.get("/api/groups", headers=bearer(scenario.teacher)).json()
    assert restart(client, scenario.teacher).status_code == 200
    after = client.get("/api/groups", headers=bearer(scenario.teacher)).json()
    assert after == before  # 組別清單、名稱與各組人數都不變
    assert "TeamX" in [g["code"] for g in after["groups"]]


def test_students_play_the_next_round_without_joining_again(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    assert restart(client, scenario.teacher).status_code == 200

    import_sample(state, GROUP_SAMPLE)  # 第二場：重新匯入題庫
    opened = client.post("/api/activity/phase/open-answering", headers=bearer(scenario.teacher))
    assert opened.status_code == 200
    student = scenario.students["Group2"]  # 原本的 token，沒有重新加入
    r = client.post(
        "/api/answers",
        json={"questionNumber": "3", "answers": ["第二場答案"]},
        headers=bearer(student),
    )
    assert r.status_code == 200
    assert r.json()["view"]["ownSubmissions"] == [{"questionNumber": "3", "answers": ["第二場答案"]}]
    first = state.submission_book.find("3", "Group2")
    assert (first.received_seq, first.rank) == (1, 1)  # 重新開始後序號與順位重新從 1


def test_the_first_round_answers_are_gone_in_the_second_round(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    assert restart(client, scenario.teacher).status_code == 200
    import_sample(state, GROUP_SAMPLE)
    client.post("/api/activity/phase/open-answering", headers=bearer(scenario.teacher))
    view = client.get("/api/view", headers=bearer(scenario.students["Group1"])).json()["view"]
    assert view["phase"] == "ANSWERING"
    assert view["ownSubmissions"] == []  # 第一場 Group1 送出過所有題目，現在都是未送出
    assert "SECRET" not in str(view)
