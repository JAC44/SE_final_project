"""題目數提供者。

子功能 2 完成後改由題庫提供，並移除 VIBE_DEV_QUESTION_COUNT 環境變數與 Fixed 替身。
"""

from typing import Protocol


class QuestionCountProvider(Protocol):
    def get_question_count(self) -> int: ...


class ZeroQuestionCountProvider:
    def get_question_count(self) -> int:
        return 0


class FixedQuestionCountProvider:
    def __init__(self, n: int):
        self.n = n

    def get_question_count(self) -> int:
        return self.n


def build_question_count_provider(config) -> QuestionCountProvider:
    n = getattr(config, "VIBE_DEV_QUESTION_COUNT", None)
    if n is not None:
        return FixedQuestionCountProvider(n)
    return ZeroQuestionCountProvider()
