"""寫回前的版面比對（research R4、FR-012）：版面不符 → FAILED ＋ LAYOUT_CHANGED，一個儲存格都不寫入。

匯入後改動假試算表再寫回。只改作答格內容、題目敘述或格式則版面相同，寫回成功。
"""

import pytest

from app.domain.export import WritebackStatus
from app.state import AppState
from tests.writeback_helpers import REF, SHEET, cell, layout_gateway, publish_round

pytestmark = pytest.mark.anyio

LAYOUT_MESSAGE = "試算表版面已改變，未寫入任何儲存格。請恢復版面後再試"
ALL_CELLS = [f"{SHEET}!{a1}" for a1 in ("C2", "C3", "C5", "C7", "C8")]


async def round_with_layout():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway)
    return state, gateway


def mismatches(result) -> list[tuple[str, str]]:
    return [(m.question_number, m.reason) for m in result.mismatches]


async def assert_layout_rejected(state, gateway):
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.FAILED
    assert result.error_code == "LAYOUT_CHANGED"
    assert result.message == LAYOUT_MESSAGE
    assert result.written_cells == []
    assert result.unwritten_cells == ALL_CELLS
    assert gateway.applied_writes() == []  # 沒有任何套用的寫入
    assert gateway.writes_log == []  # 版面比對失敗時根本沒有送出寫入請求
    assert state.export_state.writeback_in_progress is False
    return result


# ------------------------------------------------------------ 每種版面變更都被擋下


async def test_inserting_a_row_above_the_first_question():
    state, gateway = await round_with_layout()
    gateway.insert_rows(SHEET, 1, 1)
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("1", "題號位置改變"), ("2", "題號位置改變"), ("3", "題號位置改變")]


async def test_deleting_the_blank_row_between_questions_shifts_the_later_ones():
    state, gateway = await round_with_layout()
    gateway.delete_rows(SHEET, 3, 1)
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("2", "題號位置改變"), ("3", "題號位置改變")]


async def test_deleting_the_sheet():
    state, gateway = await round_with_layout()
    gateway.delete_sheet(SHEET)
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("1", "工作表不存在"), ("2", "工作表不存在"), ("3", "工作表不存在")]


async def test_moving_a_question_number_to_another_row():
    state, gateway = await round_with_layout()
    gateway.set_cell(SHEET, "A5", "")
    gateway.set_cell(SHEET, "A6", "2")
    result = await assert_layout_rejected(state, gateway)
    # 題 2 的題號格從 A5 搬到 A6；原本的 A5 變成題 1 的延伸列，所以題 1 的作答格數量也跟著改變
    assert ("2", "題號位置改變") in mismatches(result)
    assert ("3", "題號位置改變") not in mismatches(result)  # 題 3 沒動


async def test_an_extra_answer_cell_in_a_question():
    state, gateway = await round_with_layout()
    gateway.insert_rows(SHEET, 2, 1)  # 題 1 的合併範圍 A2:A3 多出一列
    result = await assert_layout_rejected(state, gateway)
    assert ("1", "作答格數量改變") in mismatches(result)
    assert ("2", "題號位置改變") in mismatches(result)


async def test_one_answer_cell_fewer_in_a_question():
    state, gateway = await round_with_layout()
    gateway.delete_rows(SHEET, 2, 1)  # 題 1 的合併範圍少一列
    result = await assert_layout_rejected(state, gateway)
    assert ("1", "作答格數量改變") in mismatches(result)


async def test_changing_the_question_number_text():
    state, gateway = await round_with_layout()
    gateway.set_cell(SHEET, "A5", "9")
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("2", "題號不同")]


async def test_an_extra_question_appears():
    state, gateway = await round_with_layout()
    gateway.set_cell(SHEET, "A10", "4")
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("4", "多出題目")]


async def test_a_question_disappears():
    state, gateway = await round_with_layout()
    gateway.delete_rows(SHEET, 5, 4)  # 刪掉題 3 與它前面的空白列
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [("3", "題目消失")]


async def test_question_numbers_that_can_no_longer_be_recognised():
    state, gateway = await round_with_layout()
    for a1 in ("A2", "A5", "A7"):
        gateway.set_cell(SHEET, a1, "")
    result = await assert_layout_rejected(state, gateway)
    assert mismatches(result) == [
        ("1", "無法辨識題號"),
        ("2", "無法辨識題號"),
        ("3", "無法辨識題號"),
    ]


# ------------------------------------------------------------ 版面相同：寫回成功


async def test_changed_cell_contents_descriptions_or_formatting_do_not_block_the_writeback():
    state, gateway = await round_with_layout()
    gateway.set_cell(SHEET, "C2", "學生在講義上寫的字")  # 作答格內容
    gateway.set_cell(SHEET, "B2", "改過的題目敘述")  # 題目敘述
    gateway.set_cell(SHEET, "B5", "")  # 敘述被清空也不影響位置
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.SUCCEEDED
    assert result.error_code is None and result.mismatches == []
    assert cell(gateway, SHEET, "C2") == "Group1-1-1"
    assert cell(gateway, SHEET, "C3") == "Group1-1-2"
    assert cell(gateway, SHEET, "B2") == "改過的題目敘述"  # 作答格以外不受影響
    assert len(gateway.writes_log) == 1


async def test_layout_is_compared_by_a_fresh_read_not_by_the_import_time_snapshot():
    state, gateway = await round_with_layout()
    snapshot_at_import = gateway.fetch_snapshot(REF)  # 匯入當時的內容
    gateway.insert_rows(SHEET, 1, 1)
    assert gateway.fetch_snapshot(REF).sheets[0].values != snapshot_at_import.sheets[0].values
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.FAILED  # 以寫回當下的重新讀取為準
