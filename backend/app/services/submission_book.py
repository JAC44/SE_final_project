"""提交紀錄與順位指派（research R3）。

``SubmissionBook.add`` 與 ``RankingService.assign`` 只能在持有 ``AppState.activity_lock`` 時呼叫：
鎖保證各送出依序進入臨界區，同一題的 rank 才會是 1、2、3…，不重複、不跳號。
"""

from __future__ import annotations

from typing import Callable

from app.domain.answer import Submission


class RankingService:
    """全域序號與同題順位。順位只由伺服器在鎖內決定，不讀用戶端的任何時間或順序。"""

    def __init__(self, book: "SubmissionBook"):
        self._book = book
        self.next_seq = 1  # 下一個 received_seq，全域單調遞增，從 1 起

    def assign(self, number: str) -> tuple[int, int]:
        """回傳 (received_seq, rank)。只能在持有 activity_lock 時呼叫。"""
        seq = self.next_seq
        self.next_seq += 1
        rank = len(self._book.submissions_of(number)) + 1
        return seq, rank


class SubmissionBook:
    def __init__(self, question_order: Callable[[], list[str]] | None = None) -> None:
        # question_order：目前題庫的題號顯示寫法，依題目順序；沒有提供時依送出順序
        self._question_order = question_order
        self._by_question: dict[str, list[Submission]] = {}
        self.ranking = RankingService(self)

    def clear(self) -> None:
        """清除所有提交，序號與同題順位都回到 1。只能在持有 activity_lock 時呼叫。"""
        self._by_question = {}
        self.ranking.next_seq = 1

    def find(self, number: str, group: str) -> Submission | None:
        for submission in self._by_question.get(number, ()):
            if submission.group_code == group:
                return submission
        return None

    def submissions_of(self, number: str) -> list[Submission]:
        """該題所有提交，依 rank 排列（新清單，不可用來修改紀錄）。"""
        return list(self._by_question.get(number, ()))

    def submissions_of_group(self, group: str) -> list[Submission]:
        """本組所有提交；依題目順序（題庫順序）排列，題庫沒有的題號排在最後並依送出順序。"""
        found = [s for subs in self._by_question.values() for s in subs if s.group_code == group]
        order = {n: i for i, n in enumerate(self._question_order())} if self._question_order else {}
        return sorted(found, key=lambda s: (order.get(s.question_number, len(order)), s.received_seq))

    def all(self) -> list[Submission]:
        """全部提交，依 received_seq 排列。"""
        return sorted(
            (s for subs in self._by_question.values() for s in subs), key=lambda s: s.received_seq
        )

    def add(self, submission: Submission) -> None:
        """單一指派加入。只能在持有 activity_lock 時呼叫。"""
        self._by_question.setdefault(submission.question_number, []).append(submission)
