"""假版 SheetsGateway（contracts/sheets-gateway.md）：不連網、不需要金鑰。

模擬 Sheets API 的 4 項特性：
1. 每列尾端空白省略；中間空白列為 []；尾端空白列整列省略。
2. 數字可為字串或數字（numbers="string" | "number"）。
3. 合併只放在 merges，0 起算、結束不含；合併內只有左上角有值。
4. 所有工作表（含隱藏）依順序列出。
"""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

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
        return replace(self.snapshot, spreadsheet_id=ref.spreadsheet_id)

    def ensure_editable(self, ref: SpreadsheetRef) -> None:
        self.calls.append(("ensure_editable", ref.spreadsheet_id))
        self._require_key()
        if self.fail_on_edit_check is not None:
            raise ImportError(
                self.fail_on_edit_check, extra=self._extra_for(self.fail_on_edit_check)
            )
        if not self.can_edit:
            code = ImportErrorCode.EDIT_PERMISSION_REQUIRED
            raise ImportError(code, extra=self._extra_for(code))
