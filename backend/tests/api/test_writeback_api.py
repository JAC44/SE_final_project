"""GET /api/writeback/plan、POST /api/writeback、GET /api/writeback/status（contracts/http-api.md）。

只使用 FakeSheetsGateway（conftest 的 fake_gateway：題組版範本）。第二場另換一份假試算表。
"""

import json

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, rows_gateway
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway
from tests.fakes.service_account_key import write_fake_key
from tests.isolation import all_keys, build_scenario, play_to
from tests.writeback_helpers import LINK

SHEET = "學習單"
# 由 005 修訂：題 1、2 的作答格由 G 欄（小題標號）改為 H 欄
SAMPLE_CELLS = [f"{SHEET}!{a1}" for a1 in ("H5", "H6", "H8", "H9", "G11", "G13")]


def published(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.RESULT_PUBLISHED)
    return scenario


def post_writeback(client, who):
    return client.post("/api/writeback", headers=bearer(who))


def cell_text(gateway, a1):
    from tests.writeback_helpers import cell

    return cell(gateway, SHEET, a1)


# ------------------------------------------------------------ 身分


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/api/writeback/plan"), ("post", "/api/writeback"), ("get", "/api/writeback/status")],
)
def test_student_forbidden_and_anonymous_unauthenticated(client, state, method, path):
    scenario = published(client, state)
    r = getattr(client, method)(path, headers=bearer(scenario.students["Group1"]))
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
    r = getattr(client, method)(path)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert state.export_state.last_writeback is None


# ------------------------------------------------------------ 計畫


def test_plan_shape(client, state, fake_gateway):
    scenario = published(client, state)
    r = client.get("/api/writeback/plan", headers=bearer(scenario.teacher))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {
        "spreadsheetTitle",
        "questionCount",
        "cellCount",
        "overwriteCount",
        "lastWrittenAt",
        "cells",
        "skippedQuestions",
        "readError",
    }
    assert (body["questionCount"], body["cellCount"]) == (4, 6)
    assert body["lastWrittenAt"] is None and body["readError"] is None
    assert body["skippedQuestions"] == []
    assert [c["location"] for c in body["cells"]] == SAMPLE_CELLS
    assert set(body["cells"][0]) == {"questionNumber", "cellIndex", "location", "answer", "currentText"}
    assert body["cells"][0]["answer"] == "SECRET-Group1-Q1"
    assert [c["questionNumber"] for c in body["cells"]] == ["1", "1", "2", "2", "3", "4"]
    assert [c["cellIndex"] for c in body["cells"]] == [1, 2, 1, 2, 1, 1]
    assert fake_gateway.writes_log == []  # 讀取計畫不寫入


def test_plan_read_failure_is_200_with_a_read_error(client, state, fake_gateway):
    scenario = published(client, state)
    fake_gateway.unavailable = True
    r = client.get("/api/writeback/plan", headers=bearer(scenario.teacher))
    assert r.status_code == 200
    body = r.json()
    assert body["readError"] == {"code": "SHEETS_UNAVAILABLE", "message": "暫時無法連線到 Google Sheets，請稍後再試"}
    assert all(c["currentText"] is None for c in body["cells"])
    assert body["cellCount"] == 6  # 仍可顯示計畫


@pytest.mark.parametrize(
    "phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.ENDED], ids=lambda p: p.name
)
def test_plan_and_writeback_before_publish_are_rejected(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    expected = {"error": {"code": "RESULT_NOT_PUBLISHED", "message": "結果公布後才能匯出或寫回", "phase": phase.name}}
    for r in (
        client.get("/api/writeback/plan", headers=bearer(scenario.teacher)),
        post_writeback(client, scenario.teacher),
    ):
        assert r.status_code == 409 and r.json() == expected


# ------------------------------------------------------------ 寫回：開始前被拒絕


def test_writeback_already_in_progress_is_rejected(client, state, fake_gateway):
    scenario = published(client, state)
    state.export_state.writeback_in_progress = True
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json() == {"error": {"code": "WRITEBACK_IN_PROGRESS", "message": "已有寫回正在進行，請稍候"}}
    assert fake_gateway.writes_log == []


def test_nothing_to_write_when_every_question_is_no_correct(client, state, fake_gateway):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.ENDED)
    for number in ("1", "2", "3", "4"):
        r = client.post(
            "/api/results/decisions",
            json={"questionNumber": number, "kind": "NO_CORRECT"},
            headers=bearer(scenario.teacher),
        )
        assert r.status_code == 200
    client.post("/api/activity/phase/publish-result", headers=bearer(scenario.teacher))
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 409
    assert r.json() == {
        "error": {"code": "NOTHING_TO_WRITE", "message": "沒有需要寫回的題目（所有題目皆為無人答對）"}
    }
    assert fake_gateway.writes_log == []


# ------------------------------------------------------------ 寫回：開始後一律 200 ＋ WritebackResult


def test_success_result_and_the_sheet_content(client, state, fake_gateway):
    scenario = published(client, state)
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {
        "finishedAt",
        "status",
        "questionCount",
        "cellCount",
        "writtenCells",
        "unwrittenCells",
        "errorCode",
        "message",
        "serviceAccountEmail",
        "mismatches",
    }
    assert body["status"] == "SUCCEEDED" and body["errorCode"] is None
    assert (body["questionCount"], body["cellCount"]) == (4, 6)
    assert body["writtenCells"] == SAMPLE_CELLS and body["unwrittenCells"] == []
    assert body["message"] == "已寫回 4 題、6 個儲存格"
    assert body["serviceAccountEmail"] is None and body["mismatches"] == []
    assert body["finishedAt"].endswith("Z")
    assert cell_text(fake_gateway, "H5") == "SECRET-Group1-Q1"  # 由 005 修訂：原為 G5
    assert cell_text(fake_gateway, "G13") == "SECRET-Group1-Q4"


def test_failure_results_are_200_and_carry_the_email_only_when_documented(client, state, fake_gateway):
    scenario = published(client, state)
    fake_gateway.deny_edit = True
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "FAILED" and body["errorCode"] == "EDIT_PERMISSION_REQUIRED"
    assert body["serviceAccountEmail"] == fake_gateway.email
    assert body["writtenCells"] == [] and body["unwrittenCells"] == SAMPLE_CELLS
    fake_gateway.deny_edit = False
    fake_gateway.unavailable = True
    body = post_writeback(client, scenario.teacher).json()
    assert body["errorCode"] == "SHEETS_UNAVAILABLE" and body["serviceAccountEmail"] is None
    assert fake_gateway.applied_writes() == []


def test_layout_changed_result_lists_the_mismatches(client, state, fake_gateway):
    scenario = published(client, state)
    fake_gateway.insert_rows(SHEET, 0, 1)  # 在最上面插入一列：所有題目的位置都改變
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "FAILED" and body["errorCode"] == "LAYOUT_CHANGED"
    assert body["message"] == "試算表版面已改變，未寫入任何儲存格。請恢復版面後再試"
    assert {m["questionNumber"] for m in body["mismatches"]} == {"1", "2", "3", "4"}
    assert all(set(m) == {"questionNumber", "reason"} for m in body["mismatches"])
    assert fake_gateway.applied_writes() == []


def test_interrupted_result(client, state, fake_gateway):
    scenario = published(client, state)
    fake_gateway.interrupt_after_apply = True
    body = post_writeback(client, scenario.teacher).json()
    assert body["status"] == "INTERRUPTED" and body["errorCode"] == "WRITE_INTERRUPTED"
    assert body["writtenCells"] == SAMPLE_CELLS and body["unwrittenCells"] == []
    assert body["message"] == "寫入過程中斷，無法確認全部完成。已確認寫入 6 格、未確認 0 格，請再按一次寫回"


def test_unexpected_exception_is_a_500_that_is_also_recorded(client, state, fake_gateway, monkeypatch):
    scenario = published(client, state)

    def boom(ref, writes):
        raise RuntimeError("SECRET-EXCEPTION-TEXT")

    monkeypatch.setattr(fake_gateway, "write_values", boom)
    r = post_writeback(client, scenario.teacher)
    assert r.status_code == 500
    assert r.json() == {
        "error": {"code": "WRITEBACK_INTERNAL_ERROR", "message": "寫回時發生未預期的錯誤，未確認是否已寫入"}
    }
    assert "SECRET" not in r.text
    status = client.get("/api/writeback/status", headers=bearer(scenario.teacher)).json()
    assert status["inProgress"] is False
    assert status["last"]["status"] == "INTERRUPTED"
    assert status["last"]["errorCode"] == "WRITEBACK_INTERNAL_ERROR"
    assert status["last"]["writtenCells"] == [] and status["last"]["unwrittenCells"] == SAMPLE_CELLS


# ------------------------------------------------------------ 狀態


def test_status_before_and_after(client, state, fake_gateway):
    scenario = published(client, state)
    url, h = "/api/writeback/status", bearer(scenario.teacher)
    assert client.get(url, headers=h).json() == {"inProgress": False, "last": None, "csvExportedAt": None}
    written = post_writeback(client, scenario.teacher).json()
    exported = client.get("/api/results/export.csv", headers=h)
    assert exported.status_code == 200
    status = client.get(url, headers=h).json()
    assert status["inProgress"] is False
    assert status["last"] == written
    assert status["csvExportedAt"] is not None and status["csvExportedAt"].endswith("Z")


@pytest.mark.parametrize("phase", list(ActivityPhase), ids=lambda p: p.name)
def test_status_can_be_queried_in_any_phase(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    r = client.get("/api/writeback/status", headers=bearer(scenario.teacher))
    assert r.status_code == 200
    assert r.json() == {"inProgress": False, "last": None, "csvExportedAt": None}


# ------------------------------------------------------------ 第二場寫回不含第一場資料（SC-008）


def test_second_round_writeback_contains_nothing_from_the_first_round(client, state, fake_gateway):
    scenario = published(client, state)  # 第一場：Group1、Group2、Group3 送出帶 SECRET- 標記的答案
    assert post_writeback(client, scenario.teacher).json()["status"] == "SUCCEEDED"
    assert len(fake_gateway.writes_log) == 1
    plan_before = client.get("/api/writeback/plan", headers=bearer(scenario.teacher)).json()
    assert plan_before["lastWrittenAt"] is not None

    assert client.post("/api/activity/phase/restart", headers=bearer(scenario.teacher)).status_code == 200

    # 第二場：另一份試算表（題號、作答格位置都不同），只有 Group3 送出
    second = rows_gateway([("11", ["第二場一"]), ("12", ["第二場二", "第二場二乙"])])
    state.import_service.gateway = second
    imported = client.post("/api/questions/import", json={"source": LINK}, headers=bearer(scenario.teacher))
    assert imported.status_code == 200
    assert client.post("/api/activity/phase/open-answering", headers=bearer(scenario.teacher)).status_code == 200
    group3 = scenario.students["Group3"]
    for number, cells in (("11", 1), ("12", 2)):
        r = client.post(
            "/api/answers",
            json={"questionNumber": number, "answers": [f"ROUND2-{number}-{i}" for i in range(cells)]},
            headers=bearer(group3),
        )
        assert r.status_code == 200
    client.post("/api/activity/phase/end-answering", headers=bearer(scenario.teacher))
    client.post("/api/activity/phase/publish-result", headers=bearer(scenario.teacher))

    plan = client.get("/api/writeback/plan", headers=bearer(scenario.teacher)).json()
    assert plan["lastWrittenAt"] is None  # 匯出紀錄已清除
    assert [c["location"] for c in plan["cells"]] == [f"{SHEET}!C2", f"{SHEET}!C3", f"{SHEET}!C4"]

    result = post_writeback(client, scenario.teacher).json()
    assert result["status"] == "SUCCEEDED" and result["questionCount"] == 2 and result["cellCount"] == 3
    targets = [(w.sheet_name, w.cell) for w in second.applied_writes()]
    assert targets == [(SHEET, "C2"), (SHEET, "C3"), (SHEET, "C4")]  # 只有第二場題庫的作答格
    assert all(w.text.startswith("ROUND2-") for w in second.applied_writes())
    assert "SECRET" not in json.dumps([w.text for w in second.applied_writes()])
    assert len(fake_gateway.writes_log) == 1  # 第一份試算表沒有再被寫入


def test_second_round_with_the_same_question_numbers_writes_only_second_round_answers(client, state):
    """第二場沿用相同題號與位置：若重新開始漏清第一場的提交，預設勝出組會是第一場的組別，寫回就會寫入第一場的答案。"""
    teacher = state.session_registry.create_teacher()
    students = {g: state.session_registry.create_student(g) for g in ("Group1", "Group2", "Group3")}

    def play(gateway, groups, marker):
        state.import_service.gateway = gateway
        r = client.post("/api/questions/import", json={"source": LINK}, headers=bearer(teacher))
        assert r.status_code == 200, r.text
        assert client.post("/api/activity/phase/open-answering", headers=bearer(teacher)).status_code == 200
        for group in groups:
            for number in ("1", "2"):
                r = client.post(
                    "/api/answers",
                    json={"questionNumber": number, "answers": [f"{marker}{group}-{number}"]},
                    headers=bearer(students[group]),
                )
                assert r.status_code == 200, r.text
        client.post("/api/activity/phase/end-answering", headers=bearer(teacher))
        client.post("/api/activity/phase/publish-result", headers=bearer(teacher))

    first = rows_gateway([("1", ["一"]), ("2", ["二"])])
    play(first, ["Group1", "Group2"], "ROUND1-")
    assert post_writeback(client, teacher).json()["status"] == "SUCCEEDED"
    assert client.post("/api/activity/phase/restart", headers=bearer(teacher)).status_code == 200

    second = rows_gateway([("1", ["第二場一"]), ("2", ["第二場二"])])
    play(second, ["Group3"], "ROUND2-")
    result = post_writeback(client, teacher).json()
    assert result["status"] == "SUCCEEDED"
    assert [(w.cell, w.text) for w in second.applied_writes()] == [
        ("C2", "ROUND2-Group3-1"),
        ("C3", "ROUND2-Group3-2"),
    ]
    assert "ROUND1" not in json.dumps([w.text for w in second.applied_writes()])
    assert len(first.writes_log) == 1  # 第一份試算表只在第一場被寫過


# ------------------------------------------------------------ 不外洩


def test_responses_never_contain_key_material_paths_or_the_spreadsheet_id(client, state, fake_gateway, tmp_path):
    fake_key = write_fake_key(tmp_path)
    scenario = published(client, state)
    h = bearer(scenario.teacher)
    texts = []
    texts.append(client.get("/api/writeback/plan", headers=h).text)
    fake_gateway.no_access = True
    texts.append(post_writeback(client, scenario.teacher).text)
    fake_gateway.no_access = False
    fake_gateway.deny_edit = True
    texts.append(post_writeback(client, scenario.teacher).text)
    fake_gateway.deny_edit = False
    fake_gateway.interrupt_before_apply = True
    texts.append(post_writeback(client, scenario.teacher).text)
    fake_gateway.interrupt_before_apply = False
    texts.append(post_writeback(client, scenario.teacher).text)
    texts.append(client.get("/api/writeback/status", headers=h).text)
    texts.append(client.get("/api/view", headers=h).text)
    for text in texts:
        for marker in fake_key.markers:
            assert marker not in text
        assert str(fake_key.path) not in text
        assert "fake-spreadsheet-id" not in text


# ------------------------------------------------------------ 學生永遠拿不到 export（四個階段 × HTTP 通道）


@pytest.mark.parametrize("phase", list(ActivityPhase), ids=lambda p: p.name)
def test_student_http_views_never_contain_the_export_block(client, state, fake_gateway, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    if phase is ActivityPhase.RESULT_PUBLISHED:  # 讓老師端的 export 區塊確實存在
        assert client.get("/api/results/export.csv", headers=bearer(scenario.teacher)).status_code == 200
        assert post_writeback(client, scenario.teacher).status_code == 200
        teacher_view = client.get("/api/view", headers=bearer(scenario.teacher)).json()["view"]
        assert "export" in teacher_view
    for student in scenario.students.values():
        view = client.get("/api/view", headers=bearer(student)).json()["view"]
        assert "export" not in all_keys(view)
        assert "csvExportedAt" not in json.dumps(view) and "writeback" not in json.dumps(view)
