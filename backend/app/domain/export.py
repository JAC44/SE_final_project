"""結果匯出與寫回的值物件（data-model「CSV 匯出」「寫回」）。全部不可變。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def iso_utc(moment: datetime | None) -> str | None:
    """JSON 用的 UTC 時間字串（2026-11-25T06:30:05Z）；None 保持 None。"""
    if moment is None:
        return None
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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

    def to_dict(self) -> dict:
        """GET /api/writeback/plan 的本體（readError 由呼叫端補上）。"""
        return {
            "spreadsheetTitle": self.spreadsheet_title,
            "questionCount": self.question_count,
            "cellCount": self.cell_count,
            "overwriteCount": self.overwrite_count,
            "lastWrittenAt": iso_utc(self.last_written_at),
            "cells": [
                {
                    "questionNumber": c.question_number,
                    "cellIndex": c.cell_index,
                    "location": f"{c.sheet_name}!{c.cell}",
                    "answer": c.answer,
                    "currentText": c.current_text,
                }
                for c in self.cells
            ],
            "skippedQuestions": list(self.skipped_questions),
        }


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

    def to_dict(self) -> dict:
        """HTTP 回應與老師 view 共用的 camelCase 表示（contracts/http-api.md）。"""
        return {
            "finishedAt": iso_utc(self.finished_at),
            "status": self.status.value,
            "questionCount": self.question_count,
            "cellCount": self.cell_count,
            "writtenCells": list(self.written_cells),
            "unwrittenCells": list(self.unwritten_cells),
            "errorCode": self.error_code,
            "message": self.message,
            "serviceAccountEmail": self.service_account_email,
            "mismatches": [
                {"questionNumber": m.question_number, "reason": m.reason} for m in self.mismatches
            ],
        }


class WriteOutcomeUnknown(Exception):
    """write_values 遇到連線類例外（請求可能已送達）時拋出；服務據此重讀並產生 INTERRUPTED（research R3）。"""
