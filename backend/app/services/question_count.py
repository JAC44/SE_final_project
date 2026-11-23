"""題目數提供者介面。實作為 QuestionBank（services/question_bank.py）。"""

from typing import Protocol


class QuestionCountProvider(Protocol):
    def get_question_count(self) -> int: ...
