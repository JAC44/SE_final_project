"""題庫：保存目前匯入的題目，並實作 QuestionCountProvider（研究 R11）。"""

from __future__ import annotations

from app.domain.question import AnswerCell, GuidedNotesImport, ImportSummary


class QuestionBank:
    def __init__(self) -> None:
        self._current: GuidedNotesImport | None = None

    def get_question_count(self) -> int:
        """題號數（不是作答格數）；未匯入為 0。"""
        return len(self._current.questions) if self._current is not None else 0

    def replace(self, imp: GuidedNotesImport) -> None:
        """整批替換（單一指派，無部分狀態）。只能在持有 AppState.activity_lock 時呼叫。"""
        self._current = imp

    def clear(self) -> None:
        """清除目前匯入（題目、試算表 ID、版面）。只能在持有 AppState.activity_lock 時呼叫。"""
        self._current = None

    def current(self) -> GuidedNotesImport | None:
        return self._current

    def summary(self) -> ImportSummary | None:
        return self._current.to_summary() if self._current is not None else None

    def answer_cells_of(self, number: str) -> list[AnswerCell]:
        """依題號顯示寫法取得作答格（子功能 3、5 使用）；找不到回空清單。"""
        if self._current is None:
            return []
        for q in self._current.questions:
            if q.number == number:
                return list(q.answer_cells)
        return []
