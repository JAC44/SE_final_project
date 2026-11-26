"""寫回與小題標號（tasks T050）：標號保留、答案進標號右邊的格；寫回後重新解析與第二次寫回都穩定。"""

from pathlib import Path

import pytest

from app.domain.export import WritebackStatus
from app.services.writeback import verify_layout
from app.state import AppState
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway
from tests.writeback_helpers import REF, SHEET, cell, publish_round

pytestmark = pytest.mark.anyio

SAMPLES = Path(__file__).resolve().parents[3] / "specs" / "002-guided-notes-import" / "samples"


def label_gateway() -> FakeSheetsGateway:
    """題號欄 A、敘述欄 B、作答欄範圍 C:D（表頭 C1:D1 合併）。題 1：C2＝（1）、C3＝（2），D 欄空白；題 2：C5:D5 合併。"""
    rows = [
        ["題號", "題目", "作答", ""],
        ["1", "第一小題", "（1）", ""],
        ["", "第二小題", "（2）", ""],
        [],
        ["2", "題 2", "", ""],
    ]
    return FakeSheetsGateway.from_rows(
        "測試題庫", [(SHEET, rows, ["C1:D1", "A2:A3", "C5:D5"])]
    )


async def test_writeback_fills_the_cell_right_of_each_label_and_keeps_the_labels():
    state = AppState()
    gateway = label_gateway()
    await publish_round(state, gateway, marker="")
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.SUCCEEDED
    assert result.written_cells == [f"{SHEET}!D2", f"{SHEET}!D3", f"{SHEET}!C5"]
    assert [cell(gateway, SHEET, a1) for a1 in ("D2", "D3", "C5")] == [
        "Group1-1-1",
        "Group1-1-2",
        "Group1-2-1",
    ]
    # 標號保留
    assert cell(gateway, SHEET, "C2") == "（1）"
    assert cell(gateway, SHEET, "C3") == "（2）"


async def test_plan_lists_only_the_answer_cells_and_nothing_to_overwrite():
    state = AppState()
    gateway = label_gateway()
    await publish_round(state, gateway)
    outcome = await state.writeback_service.prepare_plan()
    plan = outcome.plan
    assert [c.cell for c in plan.cells] == ["D2", "D3", "C5"]
    assert plan.overwrite_count == 0  # 標號不是作答格，不會出現在被覆蓋清單


async def test_reparse_after_writeback_gives_the_same_layout():
    state = AppState()
    gateway = label_gateway()
    await publish_round(state, gateway)
    imported = state.question_bank.current()
    assert (await state.writeback_service.execute()).status is WritebackStatus.SUCCEEDED
    snapshot = gateway.fetch_snapshot(REF)
    assert verify_layout(imported, snapshot) == []


async def test_second_writeback_also_succeeds_and_writes_the_same_cells():
    state = AppState()
    gateway = label_gateway()
    await publish_round(state, gateway)
    first = await state.writeback_service.execute()
    second = await state.writeback_service.execute()
    assert first.status is WritebackStatus.SUCCEEDED
    assert second.status is WritebackStatus.SUCCEEDED
    assert second.written_cells == first.written_cells
    assert cell(gateway, SHEET, "C2") == "（1）"
    assert cell(gateway, SHEET, "D2") == "Group1-1-1"


async def test_group_sample_writeback_goes_to_h_column_and_keeps_g_labels():
    state = AppState()
    gateway = FakeSheetsGateway.from_xlsx(SAMPLES / "軟工期末專案_題組_範例.xlsx")
    await publish_round(state, gateway)
    first = await state.writeback_service.execute()
    assert first.status is WritebackStatus.SUCCEEDED
    assert first.written_cells == [f"學習單!{a1}" for a1 in ("H5", "H6", "H8", "H9", "G11", "G13")]
    assert [cell(gateway, "學習單", a1) for a1 in ("G5", "G6", "G8", "G9")] == ["（1）", "（2）", "（1）", "（2）"]
    assert cell(gateway, "學習單", "H5") == "Group1-1-1"
    assert cell(gateway, "學習單", "H9") == "Group1-2-2"
    second = await state.writeback_service.execute()
    assert second.status is WritebackStatus.SUCCEEDED
    assert second.written_cells == first.written_cells


async def test_variation_sample_writeback_still_overwrites_its_single_column_labels():
    state = AppState()
    gateway = FakeSheetsGateway.from_xlsx(SAMPLES / "軟工期末專案_格式變化_測試.xlsx")
    await publish_round(state, gateway)
    result = await state.writeback_service.execute()
    assert result.status is WritebackStatus.SUCCEEDED
    assert result.written_cells == [f"練習!{a1}" for a1 in ("E3", "E4", "E5", "E6")]
    assert cell(gateway, "練習", "E4") == "Group1-Q2-1"  # 已知限制：單欄時 (1) 被覆蓋
    assert (await state.writeback_service.execute()).status is WritebackStatus.SUCCEEDED
