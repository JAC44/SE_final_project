"""題庫的資料模型（data-model「辨識結果」「題庫與服務」）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

from app.domain.spreadsheet import column_letter

DetectedBy = Literal["HEADER", "FALLBACK"]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class SheetLayout:
    sheet_name: str
    header_row: int | None  # 0 起算；備援時為 None
    number_column: int  # 0 起算
    answer_column: int  # 0 起算，必須在題號欄右側
    detected_by: DetectedBy
    # 敘述欄（0 起算）：只在依表頭辨識時可能有值，且位於題號欄與作答欄之間（003）
    description_column: int | None = None
    # 作答欄範圍的結束欄（0 起算、不含；由 005 修訂）：表頭合併 G4:H4 → 8；單欄 → answer_column + 1。
    # None 視為單欄（解析器一律填入）。只在內部使用，對外的 answerColumn 仍是範圍最左欄。
    answer_end_column: int | None = None


@dataclass(frozen=True)
class AnswerCell:
    sheet_name: str
    cell: str  # A1，合併儲存格取左上角
    sub_index: int  # 題內順序，1 起算
    # 題目敘述（003）：純文字，去除前後空白、保留中間換行，長度 ≤ 500
    description: str = ""
    # 原文超過 500 字被截斷時為 True（此時 len(description) == 500）
    description_truncated: bool = False

    @property
    def label(self) -> str:
        """畫面與摘要用的「工作表!儲存格」。"""
        return f"{self.sheet_name}!{self.cell}"


@dataclass(frozen=True)
class Question:
    number: str  # 題號的顯示寫法
    number_value: int  # 題號數值，用於唯一性檢查
    order: int  # 整份試算表中的出現順序，1 起算
    sheet_name: str
    number_cell: str  # A1，合併取左上角
    answer_cells: list[AnswerCell] = field(default_factory=list)


@dataclass(frozen=True)
class LayoutSummary:
    sheet_name: str
    header_row: int | None  # 1 起算；備援時為 None
    number_column: str  # 字母
    answer_column: str  # 字母
    detected_by: DetectedBy
    description_column: str | None = None  # 字母；沒有敘述欄（含備援辨識）為 None

    def to_dict(self) -> dict:
        return {
            "sheetName": self.sheet_name,
            "headerRow": self.header_row,
            "numberColumn": self.number_column,
            "answerColumn": self.answer_column,
            "descriptionColumn": self.description_column,
            "detectedBy": self.detected_by,
        }


@dataclass(frozen=True)
class AnswerCellSummary:
    cell: str  # 工作表!儲存格，與 QuestionSummary.answer_cells 同位置的值相同
    description: str  # 純文字，可為 ""
    description_truncated: bool

    def to_dict(self) -> dict:
        return {
            "cell": self.cell,
            "description": self.description,
            "descriptionTruncated": self.description_truncated,
        }


@dataclass(frozen=True)
class QuestionSummary:
    number: str
    answer_cells: list[str]  # 工作表!儲存格（保留，相容既有使用方式）
    answer_cell_details: list[AnswerCellSummary] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "answerCells": list(self.answer_cells),
            "answerCellDetails": [d.to_dict() for d in self.answer_cell_details],
        }


@dataclass(frozen=True)
class ImportSummary:
    """給老師畫面；不含試算表 ID 或任何憑證資訊；含各作答格的題目敘述（純文字，只給老師）。"""

    title: str
    question_count: int
    answer_cell_count: int
    questions: list[QuestionSummary]
    layouts: list[LayoutSummary]
    imported_at: datetime

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "questionCount": self.question_count,
            "answerCellCount": self.answer_cell_count,
            "questions": [q.to_dict() for q in self.questions],
            "layouts": [lay.to_dict() for lay in self.layouts],
            "importedAt": self.imported_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }


@dataclass(frozen=True)
class GuidedNotesImport:
    spreadsheet_id: str
    title: str
    questions: list[Question]
    layouts: list[SheetLayout]
    imported_at: datetime = field(default_factory=_utcnow)

    def to_summary(self) -> ImportSummary:
        return ImportSummary(
            title=self.title,
            question_count=len(self.questions),
            answer_cell_count=sum(len(q.answer_cells) for q in self.questions),
            questions=[
                QuestionSummary(
                    q.number,
                    [a.label for a in q.answer_cells],
                    [
                        AnswerCellSummary(a.label, a.description, a.description_truncated)
                        for a in q.answer_cells
                    ],
                )
                for q in self.questions
            ],
            layouts=[
                LayoutSummary(
                    sheet_name=lay.sheet_name,
                    header_row=None if lay.header_row is None else lay.header_row + 1,
                    number_column=column_letter(lay.number_column),
                    answer_column=column_letter(lay.answer_column),
                    detected_by=lay.detected_by,
                    description_column=(
                        None if lay.description_column is None else column_letter(lay.description_column)
                    ),
                )
                for lay in self.layouts
            ],
            imported_at=self.imported_at,
        )
