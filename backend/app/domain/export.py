"""結果匯出與寫回的值物件（data-model「CSV 匯出」「寫回」）。全部不可變。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


@dataclass(frozen=True)
class ExportRow:
    """CSV 的一列（欄位順序與欄名見 data-model.md「ExportRow」）。無人送出的題目：組別、序號、答案、順位為 None。"""

    question_number: str
    group_code: str | None
    cell_index: int | None  # 從 1 起
    answer: str | None  # 送出的原文（已正規化）；這裡還不做防公式注入
    rank: int | None
    is_winner: bool
    question_decision: str  # 勝出組代碼或「無人答對」


@dataclass(frozen=True)
class CellWrite:
    """寫回的一格。text 是勝出答案原文，**不加**防注入單引號；以 RAW 寫入。"""

    sheet_name: str
    cell: str  # 匯入時記錄的作答格（合併為左上角），A1 表示法
    text: str


@dataclass(frozen=True)
class WritebackCell:
    """寫回計畫的一格。current_text 非空即「將被覆蓋」。"""

    question_number: str
    cell_index: int  # 從 1 起
    sheet_name: str
    cell: str
    answer: str
    current_text: str | None


@dataclass(frozen=True)
class WritebackPlan:
    spreadsheet_title: str
    cells: list[WritebackCell]  # 依題目順序、題內順序
    skipped_questions: list[str]  # 判定為「無人答對」的題號
    question_count: int
    cell_count: int
    overwrite_count: int
    last_written_at: datetime | None = None  # 本場上一次成功寫回的時間


@dataclass(frozen=True)
class LayoutMismatch:
    question_number: str
    reason: str


class WritebackStatus(Enum):
    SUCCEEDED = "SUCCEEDED"  # 全部寫入
    FAILED = "FAILED"  # 未寫入任何儲存格
    INTERRUPTED = "INTERRUPTED"  # 結果不明，附清單


@dataclass(frozen=True)
class WritebackResult:
    """一次寫回的結果。不變式：SUCCEEDED ⇒ unwritten_cells 為空；FAILED ⇒ written_cells 為空。"""

    finished_at: datetime
    status: WritebackStatus
    question_count: int
    cell_count: int
    written_cells: list[str]  # 工作表!儲存格
    unwritten_cells: list[str]
    error_code: str | None = None
    message: str | None = None  # 固定訊息原文，不含金鑰、路徑或 Google 原始錯誤
    service_account_email: str | None = None  # 只在 EDIT_PERMISSION_REQUIRED、NO_ACCESS 時提供
    mismatches: list[LayoutMismatch] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status is WritebackStatus.SUCCEEDED and self.unwritten_cells:
            raise ValueError("SUCCEEDED 的寫回結果不可有未寫入的儲存格")
        if self.status is WritebackStatus.FAILED and self.written_cells:
            raise ValueError("FAILED 的寫回結果不可有已寫入的儲存格")


class WriteOutcomeUnknown(Exception):
    """write_values 遇到連線類例外（請求可能已送達）時拋出；服務據此重讀並產生 INTERRUPTED（research R3）。"""
