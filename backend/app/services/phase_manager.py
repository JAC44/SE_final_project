from __future__ import annotations

from typing import TYPE_CHECKING

from app.domain.activity import PhaseChangeNotice, PhaseChangeResult
from app.domain.phase import TRANSITIONS, ActivityPhase
from app.errors import AppError

if TYPE_CHECKING:
    from app.state import AppState


class ActivityPhaseManager:
    """階段切換。不檢查老師身分（由 API 層 require_teacher 負責）。

    每次轉換都在 AppState.activity_lock 內：查轉換表 → 檢查 guard → 轉換 → 廣播。
    """

    def __init__(self, state: "AppState"):
        self.state = state

    def current_phase(self) -> ActivityPhase:
        return self.state.activity.phase

    async def open_answering(self) -> PhaseChangeResult:
        return await self._transition("open_answering")

    async def end_answering(self) -> PhaseChangeResult:
        return await self._transition("end_answering")

    async def publish_result(self) -> PhaseChangeResult:
        return await self._transition("publish_result")

    @staticmethod
    def _restart_transition_from(phase: ActivityPhase):
        """目前階段對應的重新開始轉換；準備中、搶答中沒有（回傳 None）。"""
        for name, transition in TRANSITIONS.items():
            if name.startswith("restart_") and transition.source is phase:
                return transition
        return None

    def require_restartable(self) -> None:
        """目前階段沒有重新開始轉換 → RESTART_NOT_ALLOWED（附 phase）。必須在持有鎖時呼叫（不另外取鎖）。"""
        phase = self.state.activity.phase
        if self._restart_transition_from(phase) is None:
            raise AppError.of("RESTART_NOT_ALLOWED", extra={"phase": phase.name})

    def restart_transition(self) -> PhaseChangeNotice:
        """在**已持有** activity_lock 時呼叫：依目前階段選擇重新開始轉換並轉為準備中；不另外取鎖、不廣播。

        由 RestartService 在清除資料之後呼叫（research R8）；無對應轉換 → RESTART_NOT_ALLOWED。
        """
        self.require_restartable()
        transition = self._restart_transition_from(self.state.activity.phase)
        assert transition is not None
        return self.state.activity.transition_to(transition.target)

    def _after_transition(self, target: ActivityPhase) -> None:
        """轉換後掛鉤（同一把鎖內）：進入已結束 → 建立預設判定；進入結果已公布 → 鎖定判定。"""
        state = self.state
        if target is ActivityPhase.ENDED:
            imported = state.question_bank.current()
            questions = imported.questions if imported is not None else []
            state.decision_book.init_defaults(questions, state.submission_book)
        elif target is ActivityPhase.RESULT_PUBLISHED:
            state.decision_book.lock()

    async def _transition(self, action: str) -> PhaseChangeResult:
        state = self.state
        transition = TRANSITIONS[action]
        async with state.activity_lock:
            phase = state.activity.phase
            if phase is not transition.source:
                raise AppError.of(
                    "INVALID_TRANSITION", extra={"phase": phase.name}, 階段=phase.display_name
                )
            if (
                "has_questions" in transition.guards
                and state.question_count_provider.get_question_count() <= 0
            ):
                raise AppError.of("NO_QUESTIONS")
            notice = state.activity.transition_to(transition.target)
            self._after_transition(transition.target)  # 鎖內、轉換之後、廣播之前（research R9）
            await state.broadcaster.broadcast(notice)
            # 先送既有的 phase_changed，再送各自的 view_updated（research R7、R10；仍在鎖內）
            await state.answer_broadcaster.push_views(state.answer_broadcaster.all_sessions())
        return PhaseChangeResult(True, transition.target)
