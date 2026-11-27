"""結果確認：每題一筆判定、後到者生效、公布時以最新判定為準並鎖定（research R8、R9）。"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from app.domain.answer import ConfirmedResult, DecisionKind, ResultDecision, Submission
from app.domain.phase import ActivityPhase
from app.domain.question import Question
from app.errors import AppError

if TYPE_CHECKING:
    from app.services.submission_book import SubmissionBook
    from app.state import AppState


class DecisionChange(NamedTuple):
    decision: ResultDecision
    changed: bool  # 與目前判定相同時為 False（不變更、不推送）


class ResultDecisionBook:
    """每題恰一筆 ResultDecision（題組也只有一筆）。

    ``init_defaults``、``set``、``lock`` 只能在持有 ``activity_lock`` 時呼叫。
    ``_locked`` 是第二道保護：進入「結果已公布」後 ``set()`` 一律拒絕，即使階段檢查被繞過。
    """

    def __init__(self) -> None:
        self._by_question: dict[str, ResultDecision] = {}  # 依題目順序插入；set() 取代時位置不變
        self._locked = False

    def init_defaults(self, questions: list[Question], submissions: "SubmissionBook") -> None:
        """結束搶答時建立預設判定：有提交 → rank 1 的組；沒有提交 → 無人答對。"""
        self._by_question = {}
        for question in questions:
            first = submissions.submissions_of(question.number)[:1]
            if first:
                decision = ResultDecision(question.number, DecisionKind.WINNER, first[0].group_code, True)
            else:
                decision = ResultDecision(question.number, DecisionKind.NO_CORRECT, None, True)
            self._by_question[question.number] = decision

    def get(self, number: str) -> ResultDecision | None:
        return self._by_question.get(number)

    def all(self) -> list[ResultDecision]:
        """依題目順序。"""
        return list(self._by_question.values())

    def set(self, decision: ResultDecision) -> None:
        if self._locked:
            raise AppError.of(
                "DECISION_LOCKED",
                extra={"phase": ActivityPhase.RESULT_PUBLISHED.name},
                階段=ActivityPhase.RESULT_PUBLISHED.display_name,
            )
        self._by_question[decision.question_number] = decision

    def lock(self) -> None:
        self._locked = True

    def clear(self) -> None:
        """清除所有判定並解除鎖定（重新開始時呼叫；只能在持有 activity_lock 時呼叫）。"""
        self._by_question = {}
        self._locked = False


class ResultConfirmationService:
    def __init__(self, state: "AppState"):
        self.state = state

    async def set_decision(
        self, number: str, kind: DecisionKind, winner_group: str | None
    ) -> DecisionChange:
        """老師改選勝出組或標記無人答對；依伺服器收到順序套用，後到者生效（clarify Q3）。"""
        state = self.state
        async with state.activity_lock:
            phase = state.activity.phase
            if phase is not ActivityPhase.ENDED:
                raise AppError.of(
                    "DECISION_LOCKED", extra={"phase": phase.name}, 階段=phase.display_name
                )
            imported = state.question_bank.current()
            if imported is None or all(q.number != number for q in imported.questions):
                raise AppError.of("QUESTION_NOT_FOUND")
            if kind is DecisionKind.WINNER:
                if winner_group is None or state.submission_book.find(number, winner_group) is None:
                    raise AppError.of("GROUP_NOT_SUBMITTED")
            else:
                winner_group = None

            current = state.decision_book.get(number)
            if current is not None and (current.kind, current.winner_group) == (kind, winner_group):
                return DecisionChange(current, False)

            decision = ResultDecision(number, kind, winner_group, False)
            state.decision_book.set(decision)
            # 判定變更只推送給老師（學生看不到）；仍在鎖內，順序與判定順序一致
            await state.answer_broadcaster.push_views(state.answer_broadcaster.teachers())
            return DecisionChange(decision, True)

    async def publish(self):
        """公布：轉換在鎖內進行，讀的是當下最新判定；轉換後鎖定（見 ActivityPhaseManager 的掛鉤）。"""
        return await self.state.phase_manager.publish_result()

    def export_snapshot(
        self,
    ) -> tuple[list[str], dict[str, list[Submission]], dict[str, ResultDecision]]:
        """CSV 匯出用的快照：題號（依題目順序）、每題提交（依 rank）、每題判定。

        回傳的是新建的清單與字典（Submission、ResultDecision 本身不可變），所以呼叫端離開 activity_lock 後
        仍可安心組檔。只能在持有 activity_lock 時呼叫；階段檢查由呼叫端負責。
        """
        state = self.state
        imported = state.question_bank.current()
        numbers = [q.number for q in imported.questions] if imported is not None else []
        submissions = {n: state.submission_book.submissions_of(n) for n in numbers}
        decisions = {d.question_number: d for d in state.decision_book.all()}
        return numbers, submissions, decisions

    def confirmed_results(self) -> list[ConfirmedResult]:
        """只在「結果已公布」回傳；交接給子功能 5（research R13）。"""
        state = self.state
        if state.activity.phase is not ActivityPhase.RESULT_PUBLISHED:
            return []
        results: list[ConfirmedResult] = []
        for decision in state.decision_book.all():
            answers = None
            if decision.kind is DecisionKind.WINNER:
                winner = state.submission_book.find(decision.question_number, decision.winner_group)
                answers = winner.answers if winner is not None else None
            results.append(ConfirmedResult(decision.question_number, decision, answers))
        return results
