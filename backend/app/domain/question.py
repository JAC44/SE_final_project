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


@dataclass(frozen=True)
class AnswerCell:
    sheet_name: str
    cell: str  # A1，合併儲存格取左上角
    sub_index: int  # 題內順序，1 起算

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

    def to_dict(self) -> dict:
        return {
            "sheetName": self.sheet_name,
            "headerRow": self.header_row,
            "numberColumn": self.number_column,
            "answerColumn": self.answer_column,
            "detectedBy": self.detected_by,
        }


@dataclass(frozen=True)
class QuestionSummary:
    number: str
    answer_cells: list[str]  # 工作表!儲存格

    def to_dict(self) -> dict:
        return {"number": self.number, "answerCells": list(self.answer_cells)}


@dataclass(frozen=True)
class ImportSummary:
    """給老師畫面；不含試算表 ID、題目敘述或任何憑證資訊。"""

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
                QuestionSummary(q.number, [a.label for a in q.answer_cells]) for q in self.questions
            ],
            layouts=[
                LayoutSummary(
                    sheet_name=lay.sheet_name,
                    header_row=None if lay.header_row is None else lay.header_row + 1,
                    number_column=column_letter(lay.number_column),
                    answer_column=column_letter(lay.answer_column),
                    detected_by=lay.detected_by,
                )
                for lay in self.layouts
            ],
            imported_at=self.imported_at,
        )
