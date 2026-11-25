"""FakeSheetsGateway 的寫入擴充（contracts/sheets-gateway-write.md）：測試替身本身也要有測試。"""

import threading

import pytest

from app.domain.export import CellWrite, WriteOutcomeUnknown
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import GridRange
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, FakeSheetsGateway
from tests.writeback_helpers import REF, SHEET, cell, layout_gateway


def codes(exc_info) -> ImportErrorCode:
    return exc_info.value.code


# ------------------------------------------------------------ 預設行為不變


def test_new_options_default_to_the_old_behaviour():
    gateway = layout_gateway()
    gateway.ensure_editable(REF)
    snapshot = gateway.fetch_snapshot(REF)
    assert snapshot.title == "測試題庫"
    assert gateway.writes_log == []
    assert gateway.service_account_email() == "fake-importer@test.invalid"


def test_xlsx_and_rows_constructors_still_take_the_old_options():
    gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, numbers="number", can_edit=False)
    with pytest.raises(ImportError) as exc:
        gateway.ensure_editable(REF)
    assert codes(exc) is ImportErrorCode.EDIT_PERMISSION_REQUIRED


def test_fetch_snapshot_returns_a_copy_so_later_edits_do_not_change_it():
    gateway = layout_gateway()
    before = gateway.fetch_snapshot(REF)
    gateway.set_cell(SHEET, "C2", "之後才改")
    assert before.sheets[0].values[1][2] == "原有內容一"
    assert gateway.fetch_snapshot(REF).sheets[0].values[1][2] == "之後才改"


# ------------------------------------------------------------ write_values：批次原子性、字串、紀錄


def test_write_values_applies_every_cell_and_logs_the_request():
    gateway = layout_gateway()
    writes = [CellWrite(SHEET, "C2", "甲"), CellWrite(SHEET, "C3", "乙")]
    gateway.write_values(REF, writes)
    assert cell(gateway, SHEET, "C2") == "甲" and cell(gateway, SHEET, "C3") == "乙"
    assert len(gateway.writes_log) == 1
    entry = gateway.writes_log[0]
    assert entry.writes == writes and entry.applied is True
    assert gateway.applied_writes() == writes


def test_batch_is_atomic_when_any_target_sheet_is_missing():
    gateway = layout_gateway()
    writes = [CellWrite(SHEET, "C2", "甲"), CellWrite("不存在的工作表", "A1", "x")]
    with pytest.raises(ImportError):
        gateway.write_values(REF, writes)
    assert cell(gateway, SHEET, "C2") == "原有內容一"  # 一格都沒套用
    assert gateway.writes_log[0].applied is False
    assert gateway.applied_writes() == []


@pytest.mark.parametrize("text", ["001", "=SUM(A1)", "1/2", "TRUE", "3.0", "第一行\n第二行", "  前後空白  "])
def test_values_are_stored_as_strings_exactly(text):
    gateway = layout_gateway()
    gateway.write_values(REF, [CellWrite(SHEET, "C5", text)])
    stored = cell(gateway, SHEET, "C5")
    assert stored == text and isinstance(stored, str)


def test_writing_beyond_the_current_rows_extends_the_sheet():
    gateway = layout_gateway()
    gateway.write_values(REF, [CellWrite(SHEET, "E12", "遠處")])
    assert cell(gateway, SHEET, "E12") == "遠處"


# ------------------------------------------------------------ 失敗模式


def test_deny_edit_fails_the_edit_check_and_the_write_with_the_email():
    gateway = layout_gateway(deny_edit=True)
    with pytest.raises(ImportError) as exc:
        gateway.ensure_editable(REF)
    assert codes(exc) is ImportErrorCode.EDIT_PERMISSION_REQUIRED
    assert exc.value.extra == {"serviceAccountEmail": gateway.email}
    with pytest.raises(ImportError) as exc2:
        gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])
    assert codes(exc2) is ImportErrorCode.EDIT_PERMISSION_REQUIRED
    assert gateway.applied_writes() == []


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("missing", ImportErrorCode.SPREADSHEET_NOT_FOUND),
        ("no_access", ImportErrorCode.NO_ACCESS),
        ("unavailable", ImportErrorCode.SHEETS_UNAVAILABLE),
    ],
)
def test_read_and_write_failure_modes(mode, code):
    gateway = layout_gateway(**{mode: True})
    for call in (
        lambda: gateway.ensure_editable(REF),
        lambda: gateway.fetch_snapshot(REF),
        lambda: gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")]),
    ):
        with pytest.raises(ImportError) as exc:
            call()
        assert codes(exc) is code
    assert gateway.applied_writes() == []
    assert cell(gateway, SHEET, "C2") == "原有內容一"


def test_no_access_carries_the_service_account_email():
    gateway = layout_gateway(no_access=True)
    with pytest.raises(ImportError) as exc:
        gateway.fetch_snapshot(REF)
    assert exc.value.extra == {"serviceAccountEmail": gateway.email}


def test_interrupt_before_apply_raises_unknown_and_applies_nothing():
    gateway = layout_gateway(interrupt_before_apply=True)
    with pytest.raises(WriteOutcomeUnknown):
        gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])
    assert cell(gateway, SHEET, "C2") == "原有內容一"
    assert gateway.writes_log[0].applied is False
    assert gateway.writes_log[0].outcome == "interrupted_before_apply"


def test_interrupt_after_apply_raises_unknown_but_the_write_is_applied():
    gateway = layout_gateway(interrupt_after_apply=True)
    with pytest.raises(WriteOutcomeUnknown):
        gateway.write_values(REF, [CellWrite(SHEET, "C2", "x"), CellWrite(SHEET, "C3", "y")])
    assert cell(gateway, SHEET, "C2") == "x" and cell(gateway, SHEET, "C3") == "y"
    assert gateway.writes_log[0].applied is True
    assert gateway.writes_log[0].outcome == "interrupted_after_apply"


def test_fail_reread_only_affects_reads_after_a_write_attempt():
    gateway = layout_gateway(fail_reread=True)
    gateway.fetch_snapshot(REF)  # 還沒有寫入嘗試：讀取正常
    gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])
    with pytest.raises(ImportError) as exc:
        gateway.fetch_snapshot(REF)  # 寫入之後的重讀失敗
    assert codes(exc) is ImportErrorCode.SHEETS_UNAVAILABLE


def test_unexpected_on_write_raises_a_plain_runtime_error():
    gateway = layout_gateway(unexpected_on_write=True)
    with pytest.raises(RuntimeError):
        gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])
    assert gateway.applied_writes() == []


def test_failure_modes_can_be_switched_off_again():
    gateway = layout_gateway(interrupt_after_apply=True)
    with pytest.raises(WriteOutcomeUnknown):
        gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])
    gateway.interrupt_after_apply = False
    gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")])  # 冪等：同樣內容再寫一次
    assert len(gateway.writes_log) == 2


# ------------------------------------------------------------ 版面輔助：反映在下一次 fetch_snapshot


def test_set_cell_changes_the_next_snapshot():
    gateway = layout_gateway()
    gateway.set_cell(SHEET, "B2", "改過的敘述")
    assert gateway.fetch_snapshot(REF).sheets[0].values[1][1] == "改過的敘述"


def test_insert_rows_shifts_values_and_merges():
    gateway = layout_gateway()
    gateway.insert_rows(SHEET, 1, 2)  # 在第 2 列之前插入 2 列
    grid = gateway.fetch_snapshot(REF).sheets[0]
    assert grid.values[1] == [] and grid.values[2] == []
    assert grid.values[3][0] == "1"  # 原本第 2 列的題 1 往下移 2 列
    assert GridRange(3, 5, 0, 1) in grid.merges  # A2:A3 → A4:A5
    assert GridRange(8, 10, 0, 1) in grid.merges  # A7:A8 → A9:A10


def test_insert_rows_inside_a_merge_expands_it():
    gateway = layout_gateway()
    gateway.insert_rows(SHEET, 2, 1)  # 在合併範圍 A2:A3 中間插入
    grid = gateway.fetch_snapshot(REF).sheets[0]
    assert GridRange(1, 4, 0, 1) in grid.merges  # A2:A4


def test_delete_rows_shifts_up_and_shrinks_merges():
    gateway = layout_gateway()
    gateway.delete_rows(SHEET, 3, 1)  # 刪掉第 4 列（題 1、題 2 之間的空白列）
    grid = gateway.fetch_snapshot(REF).sheets[0]
    assert grid.values[3][0] == "2"  # 題 2 上移到第 4 列
    assert GridRange(5, 7, 0, 1) in grid.merges  # A7:A8 → A6:A7（0 起算 5–7）


def test_delete_rows_inside_a_merge_shrinks_it():
    gateway = layout_gateway()
    gateway.delete_rows(SHEET, 2, 1)  # 刪掉合併範圍 A2:A3 的第二列
    grid = gateway.fetch_snapshot(REF).sheets[0]
    assert GridRange(1, 2, 0, 1) in grid.merges


def test_delete_sheet_removes_it_from_the_next_snapshot():
    gateway = layout_gateway()
    gateway.delete_sheet(SHEET)
    assert gateway.fetch_snapshot(REF).sheets == []


# ------------------------------------------------------------ block_until：在執行緒中等待，用來證明不持鎖


def run_in_thread(fn):
    box: dict = {}

    def target():
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread, box


def test_block_until_holds_a_write_until_the_event_is_set():
    gateway = layout_gateway()
    release = threading.Event()
    gateway.block_until(release, on="write_values")
    thread, box = run_in_thread(lambda: gateway.write_values(REF, [CellWrite(SHEET, "C2", "x")]))
    assert gateway.write_started.wait(2)
    assert thread.is_alive()  # 還停在寫入呼叫裡
    assert cell(gateway, SHEET, "C2") == "原有內容一"  # 尚未套用
    release.set()
    thread.join(2)
    assert not thread.is_alive() and "error" not in box
    assert cell(gateway, SHEET, "C2") == "x"


def test_block_until_can_hold_a_read_instead():
    gateway = layout_gateway()
    release = threading.Event()
    gateway.block_until(release, on="fetch_snapshot")
    thread, box = run_in_thread(lambda: gateway.fetch_snapshot(REF))
    assert gateway.started.wait(2)
    assert thread.is_alive()
    release.set()
    thread.join(2)
    assert not thread.is_alive() and box["result"].title == "測試題庫"
