"""WritebackService：計畫、RAW 寫入、全有或全無、結果不明的逐格比對、冪等（research R2、R3、R9）。

只使用 FakeSheetsGateway。**寫回路徑不加防注入單引號**：與 CSV 路徑對照（test_csv_export.py）。
"""

import json

import pytest

from app.domain.answer import DecisionKind
from app.domain.export import WritebackStatus
from app.domain.phase import ActivityPhase
from app.errors import AppError
from app.state import AppState
from tests.writeback_helpers import REF, SHEET, cell, layout_gateway, publish_round

pytestmark = pytest.mark.anyio

ALL_CELLS = [f"{SHEET}!{a1}" for a1 in ("C2", "C3", "C5", "C7", "C8")]
CELLS_OF = {"1": ["C2", "C3"], "2": ["C5"], "3": ["C7", "C8"]}

MESSAGES = {
    "KEY_NOT_CONFIGURED": "尚未設定服務帳戶金鑰，未寫入任何儲存格",
    "SPREADSHEET_NOT_FOUND": "找不到此試算表，未寫入任何儲存格",
    "NO_ACCESS": "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限；未寫入任何儲存格",
    "EDIT_PERMISSION_REQUIRED": "需要編輯權限，請將服務帳戶的權限改為「編輯者」；未寫入任何儲存格",
    "SHEETS_UNAVAILABLE": "暫時無法連線到 Google Sheets，未寫入任何儲存格，請稍後再試",
}


async def finished(marker="", **kwargs):
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway, marker=marker, **kwargs)
    return state, gateway


def assert_no_leak(result):
    text = json.dumps(result.to_dict(), ensure_ascii=False)
    assert REF.spreadsheet_id not in text  # 不含試算表 ID
    for needle in ("private_key", "BEGIN PRIVATE", "GOOGLE_APPLICATION_CREDENTIALS", "Traceback"):
        assert needle not in text


# ------------------------------------------------------------ 計畫


async def test_plan_lists_cells_answers_current_text_and_skipped_questions():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway, publish=False)
    await state.result_service.set_decision("2", DecisionKind.NO_CORRECT, None)
    await state.phase_manager.publish_result()

    outcome = await state.writeback_service.prepare_plan()

    plan = outcome.plan
    assert outcome.read_error is None
    assert plan.spreadsheet_title == "測試題庫"
    assert [(c.question_number, c.cell_index, c.sheet_name, c.cell) for c in plan.cells] == [
        ("1", 1, SHEET, "C2"),
        ("1", 2, SHEET, "C3"),
        ("3", 1, SHEET, "C7"),
        ("3", 2, SHEET, "C8"),
    ]
    assert [c.answer for c in plan.cells] == ["Group1-1-1", "Group1-1-2", "Group1-3-1", "Group1-3-2"]
    assert [c.current_text for c in plan.cells] == ["原有內容一", None, None, "原有內容八"]
    assert plan.overwrite_count == 2  # 非空的目前內容計入「將被覆蓋」
    assert plan.skipped_questions == ["2"]
    assert (plan.question_count, plan.cell_count) == (2, 4)
    assert plan.last_written_at is None


async def test_plan_reading_does_not_write_anything():
    state, gateway = await finished()
    await state.writeback_service.prepare_plan()
    assert gateway.writes_log == []
    assert state.export_state.writeback_in_progress is False


async def test_plan_read_failure_still_returns_the_plan_with_a_read_error():
    state, gateway = await finished()
    gateway.unavailable = True
    outcome = await state.writeback_service.prepare_plan()
    assert outcome.read_error is not None
    assert outcome.read_error.code == "SHEETS_UNAVAILABLE"
    assert outcome.read_error.message == MESSAGES["SHEETS_UNAVAILABLE"].replace("，未寫入任何儲存格", "")
    assert all(c.current_text is None for c in outcome.plan.cells)
    assert outcome.plan.cell_count == 5


@pytest.mark.parametrize("phase", ["PREPARING", "ANSWERING", "ENDED"])
async def test_plan_and_execute_require_a_published_result(phase):
    state = AppState()
    gateway = layout_gateway()
    state.import_service.gateway = gateway
    if phase != "PREPARING":
        await publish_round(state, gateway, publish=False)  # 停在已結束
        if phase == "ANSWERING":
            state.activity.phase = ActivityPhase.ANSWERING  # 直接設定，只為了檢查階段
    for call in (state.writeback_service.prepare_plan, state.writeback_service.execute):
        with pytest.raises(AppError) as info:
            await call()
        assert info.value.code == "RESULT_NOT_PUBLISHED"
        assert info.value.status == 409
        assert info.value.extra == {"phase": state.activity.phase.name}
    assert gateway.writes_log == []


async def test_nothing_to_write_when_every_question_is_marked_no_correct():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway, publish=False)
    for number in ("1", "2", "3"):
        await state.result_service.set_decision(number, DecisionKind.NO_CORRECT, None)
    await state.phase_manager.publish_result()
    with pytest.raises(AppError) as info:
        await state.writeback_service.execute()
    assert info.value.code == "NOTHING_TO_WRITE"
    assert info.value.status == 409
    assert info.value.message == "沒有需要寫回的題目（所有題目皆為無人答對）"
    assert state.export_state.writeback_in_progress is False
    assert gateway.writes_log == []


# ------------------------------------------------------------ 成功：RAW、位置、不碰其他格


async def test_success_writes_the_winner_answers_to_the_recorded_cells():
    state, gateway = await finished()
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.SUCCEEDED
    assert result.error_code is None and result.service_account_email is None
    assert result.written_cells == ALL_CELLS and result.unwritten_cells == []
    assert (result.question_count, result.cell_count) == (3, 5)
    assert result.message == "已寫回 3 題、5 個儲存格"
    assert [cell(gateway, SHEET, a1) for a1 in ("C2", "C3", "C5", "C7", "C8")] == [
        "Group1-1-1",
        "Group1-1-2",
        "Group1-2-1",
        "Group1-3-1",
        "Group1-3-2",
    ]
    assert len(gateway.writes_log) == 1  # 一次批次
    assert state.export_state.last_writeback is result
    assert state.export_state.last_success_at == result.finished_at
    assert state.export_state.writeback_in_progress is False
    assert_no_leak(result)


async def test_group_cells_follow_the_in_question_order_and_are_not_swapped():
    state, gateway = await finished(answers={("Group1", "1"): ["第一格答案", "第二格答案"]})
    await state.writeback_service.execute()
    assert cell(gateway, SHEET, "C2") == "第一格答案"
    assert cell(gateway, SHEET, "C3") == "第二格答案"


async def test_winner_is_the_decided_group_not_the_earliest_one():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway, publish=False)
    await state.result_service.set_decision("1", DecisionKind.WINNER, "Group2")
    await state.phase_manager.publish_result()
    await state.writeback_service.execute()
    assert cell(gateway, SHEET, "C2") == "Group2-1-1" and cell(gateway, SHEET, "C3") == "Group2-1-2"
    assert cell(gateway, SHEET, "C5") == "Group1-2-1"  # 其他題仍是預設的順位 1


async def test_cells_outside_the_answer_cells_and_no_correct_questions_are_untouched():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway, publish=False)
    await state.result_service.set_decision("2", DecisionKind.NO_CORRECT, None)
    await state.phase_manager.publish_result()
    before = gateway.fetch_snapshot(REF).sheets[0].values
    await state.writeback_service.execute()
    after = gateway.fetch_snapshot(REF).sheets[0].values
    changed = {
        (r, c)
        for r in range(len(after))
        for c in range(len(after[r]))
        if (before[r][c] if r < len(before) and c < len(before[r]) else None) != after[r][c]
    }
    assert changed == {(1, 2), (2, 2), (6, 2), (7, 2)}  # 只有 C2、C3、C7、C8
    assert cell(gateway, SHEET, "C5") in (None, "")  # 無人答對的題不寫入


@pytest.mark.parametrize("text", ["=SUM(A1:A3)", "001", "1/2", "TRUE", "3.0", "第一行\n第二行"])
async def test_raw_values_are_written_verbatim_without_a_leading_quote(text):
    answers = {("Group1", q): [text] * n for q, n in (("1", 2), ("2", 1), ("3", 2))}
    state, gateway = await finished(answers=answers)
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.SUCCEEDED
    snapshot = gateway.fetch_snapshot(REF)  # 讀回的值完全相同（字串），沒有前置單引號
    for a1 in ("C2", "C3", "C5", "C7", "C8"):
        stored = cell(gateway, SHEET, a1)
        assert stored == text and isinstance(stored, str)
        assert not stored.startswith("'")
    assert snapshot.sheets[0].text(1, 2) == text


@pytest.mark.parametrize("text", ["001", "007", "1/2", "5/5/5", "1-2", "2026-11-26", "3:30", "1e5", "2.5E-3", "12345678901234567890"])
async def test_excel_misread_answers_are_written_verbatim_and_never_get_the_csv_quote(text):
    # 由 005 修訂（新增）：CSV 對這些答案加單引號（test_csv_excel_guard.py），寫回路徑不加
    from app.services.csv_export import to_csv_bytes  # noqa: F401  確認 CSV 路徑存在，兩條路徑各自獨立

    answers = {("Group1", q): [text] * n for q, n in (("1", 2), ("2", 1), ("3", 2))}
    state, gateway = await finished(answers=answers)
    await state.writeback_service.execute()
    for a1 in ("C2", "C3", "C5", "C7", "C8"):
        stored = cell(gateway, SHEET, a1)
        assert stored == text and not stored.startswith("'")


async def test_writeback_values_differ_from_the_csv_values_for_formula_like_answers():
    from app.services.csv_export import guard_formula

    state, gateway = await finished(answers={("Group1", "2"): ["=cmd|calc"]})
    await state.writeback_service.execute()
    assert cell(gateway, SHEET, "C5") == "=cmd|calc"  # 寫回：原文（RAW）
    assert guard_formula("=cmd|calc") == "'=cmd|calc"  # CSV：防注入單引號


# ------------------------------------------------------------ 全有或全無：失敗時一個儲存格都不寫


@pytest.mark.parametrize(
    ("mode", "code", "has_email"),
    [
        ("deny_edit", "EDIT_PERMISSION_REQUIRED", True),
        ("missing", "SPREADSHEET_NOT_FOUND", False),
        ("no_access", "NO_ACCESS", True),
        ("unavailable", "SHEETS_UNAVAILABLE", False),
    ],
)
async def test_google_failures_write_nothing_and_report_the_documented_message(mode, code, has_email):
    state, gateway = await finished()
    setattr(gateway, mode, True)
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.FAILED
    assert result.error_code == code
    assert result.message == MESSAGES[code]
    assert result.written_cells == [] and result.unwritten_cells == ALL_CELLS
    assert result.service_account_email == (gateway.email if has_email else None)
    assert result.mismatches == []
    assert gateway.applied_writes() == []
    assert cell(gateway, SHEET, "C2") == "原有內容一"
    assert state.export_state.last_writeback is result
    assert state.export_state.last_success_at is None
    assert state.export_state.writeback_in_progress is False
    assert_no_leak(result)


async def test_key_not_configured_writes_nothing():
    state, gateway = await finished()
    gateway.email = None  # 金鑰未設定
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.FAILED
    assert result.error_code == "KEY_NOT_CONFIGURED"
    assert result.message == MESSAGES["KEY_NOT_CONFIGURED"]
    assert result.unwritten_cells == ALL_CELLS and result.written_cells == []
    assert result.service_account_email is None
    assert gateway.applied_writes() == []


# ------------------------------------------------------------ 結果不明：重讀逐格比對，不自動還原


def interrupted_message(n, m):
    return f"寫入過程中斷，無法確認全部完成。已確認寫入 {n} 格、未確認 {m} 格，請再按一次寫回"


async def test_interrupt_before_apply_confirms_nothing():
    state, gateway = await finished()
    gateway.interrupt_before_apply = True
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.INTERRUPTED
    assert result.error_code == "WRITE_INTERRUPTED"
    assert result.written_cells == [] and result.unwritten_cells == ALL_CELLS
    assert result.message == interrupted_message(0, 5)
    assert cell(gateway, SHEET, "C2") == "原有內容一"
    assert state.export_state.last_success_at is None
    assert state.export_state.writeback_in_progress is False


async def test_interrupt_after_apply_is_confirmed_by_rereading_every_cell():
    state, gateway = await finished()
    gateway.interrupt_after_apply = True
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.INTERRUPTED
    assert result.error_code == "WRITE_INTERRUPTED"
    assert result.written_cells == ALL_CELLS and result.unwritten_cells == []
    assert result.message == interrupted_message(5, 0)
    assert cell(gateway, SHEET, "C2") == "Group1-1-1"  # 不自動還原
    assert state.export_state.last_success_at is None  # INTERRUPTED 不算成功


async def test_cells_that_already_equal_the_answer_are_classified_as_confirmed():
    state, gateway = await finished()
    gateway.set_cell(SHEET, "C3", "Group1-1-2")  # 事先已等於要寫入的答案
    gateway.interrupt_before_apply = True
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.INTERRUPTED
    assert result.written_cells == [f"{SHEET}!C3"]
    assert result.unwritten_cells == [f"{SHEET}!{a1}" for a1 in ("C2", "C5", "C7", "C8")]
    assert result.message == interrupted_message(1, 4)


async def test_failed_reread_lists_every_cell_as_unconfirmed():
    state, gateway = await finished()
    gateway.interrupt_after_apply = True
    gateway.fail_reread = True
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.INTERRUPTED
    assert result.error_code == "WRITE_INTERRUPTED"
    assert result.written_cells == [] and result.unwritten_cells == ALL_CELLS
    assert result.message == interrupted_message(0, 5)
    assert cell(gateway, SHEET, "C2") == "Group1-1-1"  # 實際上已寫入，但沒有自動還原也沒有自動確認


async def test_writing_again_after_an_interruption_completes_the_job():
    state, gateway = await finished()
    gateway.interrupt_before_apply = True
    first = await state.writeback_service.execute()
    assert first.status is WritebackStatus.INTERRUPTED
    gateway.interrupt_before_apply = False
    second = await state.writeback_service.execute()
    assert second.status is WritebackStatus.SUCCEEDED
    assert cell(gateway, SHEET, "C8") == "Group1-3-2"


# ------------------------------------------------------------ 冪等


async def test_writing_back_twice_leaves_the_same_content_and_updates_the_timestamp():
    state, gateway = await finished()
    first = await state.writeback_service.execute()
    snapshot_after_first = gateway.fetch_snapshot(REF).sheets[0].values
    plan = (await state.writeback_service.prepare_plan()).plan
    assert plan.last_written_at == first.finished_at  # 計畫提示「已寫回過」
    assert plan.overwrite_count == 5  # 這次五格都已有內容

    second = await state.writeback_service.execute()
    assert second.status is WritebackStatus.SUCCEEDED
    assert gateway.fetch_snapshot(REF).sheets[0].values == snapshot_after_first
    assert second.finished_at >= first.finished_at
    assert state.export_state.last_success_at == second.finished_at
    assert state.export_state.last_writeback is second


async def test_all_messages_are_the_documented_fixed_text():
    state, gateway = await finished()
    gateway.unavailable = True
    result = await state.writeback_service.execute()
    assert result.message == MESSAGES["SHEETS_UNAVAILABLE"]
    gateway.unavailable = False
    ok = await state.writeback_service.execute()
    assert ok.message == "已寫回 3 題、5 個儲存格"
