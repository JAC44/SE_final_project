"""假版 SheetsGateway（contracts/sheets-gateway.md）：不連網、不需要金鑰。

模擬 Sheets API 的 4 項特性：
1. 每列尾端空白省略；中間空白列為 []；尾端空白列整列省略。
2. 數字可為字串或數字（numbers="string" | "number"）。
3. 合併只放在 merges，0 起算、結束不含；合併內只有左上角有值。
4. 所有工作表（含隱藏）依順序列出。
"""

from __future__ import annotations

import copy
import threading
from dataclasses import dataclass, replace
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

from app.domain.export import CellWrite, WriteOutcomeUnknown
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import (
    CellValue,
    GridRange,
    SheetGrid,
    SpreadsheetRef,
    SpreadsheetSnapshot,
)

DEFAULT_EMAIL = "fake-importer@test.invalid"

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "specs" / "002-guided-notes-import" / "samples"
GROUP_SAMPLE = SAMPLES_DIR / "軟工期末專案_題組_範例.xlsx"
SINGLE_SAMPLE = SAMPLES_DIR / "軟工期末專案_單題_範例.xlsx"
VARIATION_SAMPLE = SAMPLES_DIR / "軟工期末專案_格式變化_測試.xlsx"


def _is_blank(v: CellValue) -> bool:
    return v is None or v == ""


def _trim_rows(rows: list[list[CellValue]]) -> list[list[CellValue]]:
    """尾端空白儲存格省略、尾端空白列整列省略、中間空白列為 []。"""
    trimmed: list[list[CellValue]] = []
    for row in rows:
        row = list(row)
        while row and _is_blank(row[-1]):
            row.pop()
        trimmed.append(row)
    while trimmed and not trimmed[-1]:
        trimmed.pop()
    return trimmed


def _a1_to_range(a1: str) -> GridRange:
    min_col, min_row, max_col, max_row = range_boundaries(a1)
    return GridRange(min_row - 1, max_row, min_col - 1, max_col)


def _convert_number(v: CellValue, numbers: str) -> CellValue:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return v
    if numbers == "number":
        return v
    return str(int(v)) if float(v).is_integer() else str(v)


@dataclass
class WriteLogEntry:
    """一次 write_values 請求的紀錄（未套用的也記錄）。outcome：applied、rejected、interrupted_before_apply、interrupted_after_apply。"""

    writes: list[CellWrite]
    applied: bool
    outcome: str


def _a1_to_rc(a1: str) -> tuple[int, int]:
    letters, row = coordinate_from_string(a1)
    return row - 1, column_index_from_string(letters) - 1


class FakeSheetsGateway:
    def __init__(
        self,
        snapshot: SpreadsheetSnapshot,
        *,
        email: str | None = DEFAULT_EMAIL,
        fail_on_fetch: ImportErrorCode | None = None,
        fail_on_edit_check: ImportErrorCode | None = None,
        can_edit: bool = True,
        raise_unexpected: bool = False,
        gate: threading.Event | None = None,
        # ---- 子功能 5 新增（皆有預設值，預設行為等同擴充之前）----
        deny_edit: bool = False,  # 編輯檢查與寫入都回 EDIT_PERMISSION_REQUIRED
        missing: bool = False,  # 讀取、編輯檢查、寫入都回 SPREADSHEET_NOT_FOUND
        no_access: bool = False,  # NO_ACCESS（附服務帳戶 email）
        unavailable: bool = False,  # SHEETS_UNAVAILABLE
        interrupt_before_apply: bool = False,  # 寫入：未套用，拋 WriteOutcomeUnknown
        interrupt_after_apply: bool = False,  # 寫入：先套用，再拋 WriteOutcomeUnknown
        fail_reread: bool = False,  # 發生過寫入嘗試之後的讀取失敗（SHEETS_UNAVAILABLE）
        unexpected_on_write: bool = False,  # 寫入拋出非預期的 RuntimeError
    ):
        self.snapshot = snapshot
        self.email = email
        self.fail_on_fetch = fail_on_fetch
        self.fail_on_edit_check = fail_on_edit_check
        self.can_edit = can_edit
        self.raise_unexpected = raise_unexpected
        self.gate = gate
        # fetch_snapshot 開始（尚未回傳）時設定，讓測試知道讀取已停在途中
        self.started = threading.Event()
        self.calls: list[tuple] = []
        # 失敗模式都是屬性，測試可以隨時開關（持續生效，直到被關掉）
        self.deny_edit = deny_edit
        self.missing = missing
        self.no_access = no_access
        self.unavailable = unavailable
        self.interrupt_before_apply = interrupt_before_apply
        self.interrupt_after_apply = interrupt_after_apply
        self.fail_reread = fail_reread
        self.unexpected_on_write = unexpected_on_write
        # write_values 開始（尚未套用）時設定，讓測試知道寫入已停在途中
        self.write_started = threading.Event()
        self.writes_log: list[WriteLogEntry] = []
        self._write_lock = threading.Lock()
        self._write_attempted = False
        self._blocks: dict[str, threading.Event] = {}

    # ---- 建構 ----

    @classmethod
    def from_xlsx(cls, path: str | Path, numbers: str = "string", **options) -> "FakeSheetsGateway":
        path = Path(path)
        wb = load_workbook(path)  # 公式不求值；範本沒有公式
        sheets: list[SheetGrid] = []
        for index, ws in enumerate(wb.worksheets):
            rows: list[list[CellValue]] = []
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
                rows.append([_convert_number(c.value, numbers) for c in row])
            merges = [
                GridRange(r.min_row - 1, r.max_row, r.min_col - 1, r.max_col)
                for r in ws.merged_cells.ranges
            ]
            merges.sort(key=lambda m: (m.start_row, m.start_col, m.end_row, m.end_col))
            sheets.append(SheetGrid(ws.title, index, _trim_rows(rows), merges))
        title = wb.properties.title or path.stem
        return cls(SpreadsheetSnapshot("fake-spreadsheet-id", title, sheets), **options)

    @classmethod
    def from_rows(
        cls,
        title: str,
        sheets: list[tuple[str, list[list[CellValue]], list[str]]],
        **options,
    ) -> "FakeSheetsGateway":
        """sheets = [(工作表名稱, 列, 合併範圍 A1 字串，例如 "B5:B6")]。"""
        grids = [
            SheetGrid(name, index, _trim_rows(rows), [_a1_to_range(m) for m in merges])
            for index, (name, rows, merges) in enumerate(sheets)
        ]
        return cls(SpreadsheetSnapshot("fake-spreadsheet-id", title, grids), **options)

    # ---- SheetsGateway ----

    def service_account_email(self) -> str | None:
        return self.email

    def _require_key(self) -> None:
        if self.email is None:
            raise ImportError(ImportErrorCode.KEY_NOT_CONFIGURED)

    def _extra_for(self, code: ImportErrorCode) -> dict:
        if code in (ImportErrorCode.NO_ACCESS, ImportErrorCode.EDIT_PERMISSION_REQUIRED):
            return {"serviceAccountEmail": self.email}
        return {}

    def fetch_snapshot(self, ref: SpreadsheetRef) -> SpreadsheetSnapshot:
        self.calls.append(("fetch_snapshot", ref.spreadsheet_id))
        self.started.set()
        if self.gate is not None:
            # 假版在執行緒中被呼叫，故以執行緒事件暫停；逾時避免測試卡死
            self.gate.wait(timeout=10)
        self._require_key()
        if self.raise_unexpected:
            raise RuntimeError("fake unexpected failure")
        if self.fail_on_fetch is not None:
            raise ImportError(self.fail_on_fetch, extra=self._extra_for(self.fail_on_fetch))
        self._raise_mode_errors()
        if self.fail_reread and self._write_attempted:  # 寫入嘗試之後的重讀失敗
            raise ImportError(ImportErrorCode.SHEETS_UNAVAILABLE)
        # 回傳深拷貝：之後的寫入或版面變更不會改到已經回傳的快照
        return replace(copy.deepcopy(self.snapshot), spreadsheet_id=ref.spreadsheet_id)

    def _raise_mode_errors(self) -> None:
        for flag, code in (
            (self.missing, ImportErrorCode.SPREADSHEET_NOT_FOUND),
            (self.no_access, ImportErrorCode.NO_ACCESS),
            (self.unavailable, ImportErrorCode.SHEETS_UNAVAILABLE),
        ):
            if flag:
                raise ImportError(code, extra=self._extra_for(code))

    def ensure_editable(self, ref: SpreadsheetRef) -> None:
        self.calls.append(("ensure_editable", ref.spreadsheet_id))
        self._require_key()
        self._raise_mode_errors()
        if self.deny_edit:
            code = ImportErrorCode.EDIT_PERMISSION_REQUIRED
            raise ImportError(code, extra=self._extra_for(code))
        if self.fail_on_edit_check is not None:
            raise ImportError(
                self.fail_on_edit_check, extra=self._extra_for(self.fail_on_edit_check)
            )
        if not self.can_edit:
            code = ImportErrorCode.EDIT_PERMISSION_REQUIRED
            raise ImportError(code, extra=self._extra_for(code))

    # ---- 寫入（contracts/sheets-gateway-write.md）----

    def write_values(self, ref: SpreadsheetRef, writes: list[CellWrite]) -> None:
        """批次寫入：同一把 threading.Lock 內先驗證全部目標工作表存在，再一次套用；值一律存成字串（RAW）。"""
        self.calls.append(("write_values", ref.spreadsheet_id))
        self.write_started.set()
        block = self._blocks.get("write_values")
        if block is not None:
            block.wait(timeout=10)  # 在執行緒中等待；逾時避免測試卡死
        self._require_key()
        if self.unexpected_on_write:
            raise RuntimeError("fake unexpected failure on write")
        self._raise_mode_errors()
        if self.deny_edit:
            code = ImportErrorCode.EDIT_PERMISSION_REQUIRED
            raise ImportError(code, extra=self._extra_for(code))
        with self._write_lock:
            self._write_attempted = True
            entry = WriteLogEntry(list(writes), False, "rejected")
            self.writes_log.append(entry)
            names = {sheet.name for sheet in self.snapshot.sheets}
            if any(w.sheet_name not in names for w in writes):
                raise ImportError(ImportErrorCode.SHEETS_UNAVAILABLE)  # 全部不套用
            if self.interrupt_before_apply:
                entry.outcome = "interrupted_before_apply"
                raise WriteOutcomeUnknown()
            for w in writes:
                self._apply(w)
            entry.applied = True
            entry.outcome = "applied"
            if self.interrupt_after_apply:
                entry.outcome = "interrupted_after_apply"
                raise WriteOutcomeUnknown()

    def _apply(self, write: CellWrite) -> None:
        grid = self._grid(write.sheet_name)
        r, c = _a1_to_rc(write.cell)
        while len(grid.values) <= r:
            grid.values.append([])
        row = grid.values[r]
        while len(row) <= c:
            row.append(None)
        row[c] = str(write.text)

    def applied_writes(self) -> list[CellWrite]:
        """所有真的被套用的寫入（依序攤平）。"""
        return [w for entry in self.writes_log if entry.applied for w in entry.writes]

    def block_until(self, event: threading.Event, on: str = "write_values") -> None:
        """讓 on 指定的呼叫（write_values 或 fetch_snapshot）在執行緒中等待 event，用來證明服務不持鎖。"""
        if on == "fetch_snapshot":
            self.gate = event
        else:
            self._blocks[on] = event

    # ---- 版面變更輔助：反映在下一次 fetch_snapshot ----

    def _grid(self, name: str) -> SheetGrid:
        for sheet in self.snapshot.sheets:
            if sheet.name == name:
                return sheet
        raise KeyError(name)

    def set_cell(self, sheet: str, a1: str, value: CellValue) -> None:
        """直接設定儲存格的原始值（不轉成字串）。"""
        grid = self._grid(sheet)
        r, c = _a1_to_rc(a1)
        while len(grid.values) <= r:
            grid.values.append([])
        row = grid.values[r]
        while len(row) <= c:
            row.append(None)
        row[c] = value

    def insert_rows(self, sheet: str, at: int, n: int) -> None:
        """在 0 起算的列 at 之前插入 n 個空白列；合併範圍隨之位移，跨過 at 的合併範圍往下擴張。"""
        grid = self._grid(sheet)
        for _ in range(n):
            grid.values.insert(min(at, len(grid.values)), [])
        merges = []
        for m in grid.merges:
            if m.start_row >= at:
                merges.append(GridRange(m.start_row + n, m.end_row + n, m.start_col, m.end_col))
            elif m.end_row > at:
                merges.append(GridRange(m.start_row, m.end_row + n, m.start_col, m.end_col))
            else:
                merges.append(m)
        grid.merges = merges

    def delete_rows(self, sheet: str, at: int, n: int) -> None:
        """刪除 0 起算的列 [at, at + n)；合併範圍隨之位移或縮小，被整個刪掉的合併範圍消失。"""
        grid = self._grid(sheet)
        del grid.values[at : at + n]
        merges = []
        for m in grid.merges:
            removed_before = max(0, min(n, m.start_row - at))
            overlap = max(0, min(m.end_row, at + n) - max(m.start_row, at))
            length = (m.end_row - m.start_row) - overlap
            if length <= 0:
                continue
            start = m.start_row - removed_before
            merges.append(GridRange(start, start + length, m.start_col, m.end_col))
        grid.merges = merges

    def delete_sheet(self, name: str) -> None:
        self.snapshot.sheets = [s for s in self.snapshot.sheets if s.name != name]
        for index, grid in enumerate(self.snapshot.sheets):
            grid.index = index
