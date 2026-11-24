"""重連與新加入：第一則 snapshot.view 與 GET /api/view 相同，且通過隔離掃描（FR-002、FR-017）。"""

from contextlib import ExitStack

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer
from tests.isolation import (
    GROUPS,
    assert_student_isolated,
    assert_teacher_view,
    build_scenario,
    submit_marked_answers,
)

PHASES = [
    ActivityPhase.PREPARING,
    ActivityPhase.ANSWERING,
    ActivityPhase.ENDED,
    ActivityPhase.RESULT_PUBLISHED,  # T038 擴充
]


def prepare(client, state, phase: ActivityPhase):
    """PREPARING：尚無提交；其餘階段：三組都已送出帶標記的答案，老師以 HTTP 依序結束、公布。"""
    scenario = build_scenario(state, phase=ActivityPhase.ANSWERING)
    submit_marked_answers(client, state, scenario)
    if phase in (ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED):
        r = client.post("/api/activity/phase/end-answering", headers=bearer(scenario.teacher))
        assert r.status_code == 200
    if phase is ActivityPhase.RESULT_PUBLISHED:
        r = client.post("/api/activity/phase/publish-result", headers=bearer(scenario.teacher))
        assert r.status_code == 200
    return scenario


def fresh_preparing(state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    return scenario


def first_snapshot(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    return ws, snapshot


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_reconnect_with_same_token_gets_isolated_snapshot_equal_to_get_view(
    client, state, phase, group
):
    scenario = fresh_preparing(state) if phase is ActivityPhase.PREPARING else prepare(client, state, phase)
    student = scenario.students[group]
    token = student.session_id

    with client.websocket_connect("/ws") as ws:  # 第一次連線後異常斷線（保留身分）
        ws.send_json({"type": "auth", "token": token})
        ws.receive_json()
        ws.close(code=1006)

    with ExitStack() as stack:
        _, snapshot = first_snapshot(client, stack, token)
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"})
    assert http.status_code == 200
    assert snapshot["phase"] == phase.name
    assert snapshot["view"] == http.json()["view"]
    assert_student_isolated(snapshot, phase=phase.name, group=group, scenario=scenario)


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_new_member_joining_by_group_code_gets_isolated_snapshot(client, state, phase, group):
    scenario = fresh_preparing(state) if phase is ActivityPhase.PREPARING else prepare(client, state, phase)
    joined = client.post("/api/students/join", json={"groupCode": group})
    assert joined.status_code == 200
    token = joined.json()["sessionToken"]

    with ExitStack() as stack:
        _, snapshot = first_snapshot(client, stack, token)
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"})
    assert snapshot["view"] == http.json()["view"]
    assert snapshot["view"]["group"] == group
    # 新成員屬於該組：搶答中看得到本組已送出的答案（只有本組）
    if phase is ActivityPhase.ANSWERING:
        assert [s["questionNumber"] for s in snapshot["view"]["ownSubmissions"]] == ["1", "2", "3", "4"]
    scenario.session_ids.add(token)
    assert_student_isolated(snapshot, phase=phase.name, group=group, scenario=scenario)


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.name)
def test_teacher_reauth_snapshot_equals_get_view_and_matches_the_phase_structure(
    client, state, phase
):
    scenario = fresh_preparing(state) if phase is ActivityPhase.PREPARING else prepare(client, state, phase)
    token = scenario.teacher.session_id
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        ws.receive_json()
        ws.close(code=1006)

    with ExitStack() as stack:
        _, snapshot = first_snapshot(client, stack, token)
        http = client.get("/api/view", headers={"Authorization": f"Bearer {token}"})
    assert snapshot["phase"] == phase.name
    assert snapshot["view"] == http.json()["view"]
    assert_teacher_view(snapshot, phase=phase.name, scenario=scenario)
