"""活動階段與轉換表（狀態機）。"""

from dataclasses import dataclass
from enum import Enum


class ActivityPhase(Enum):
    PREPARING = "準備中"
    ANSWERING = "搶答中"
    ENDED = "已結束"
    RESULT_PUBLISHED = "結果已公布"

    @property
    def display_name(self) -> str:
        return self.value

    def can_transition_to(self, nxt: "ActivityPhase") -> bool:
        return any(t.source is self and t.target is nxt for t in TRANSITIONS.values())


@dataclass(frozen=True)
class PhaseTransition:
    action: str
    source: ActivityPhase
    target: ActivityPhase
    guards: tuple[str, ...] = ()


# 由 005 修訂：「結果已公布」不再是終止階段，可以重新開始回到準備中（specs/005 FR-021）。
# 準備中、搶答中沒有重新開始的轉換，一律拒絕。
TRANSITIONS: dict[str, PhaseTransition] = {
    "open_answering": PhaseTransition(
        "open_answering", ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ("has_questions",)
    ),
    "end_answering": PhaseTransition(
        "end_answering", ActivityPhase.ANSWERING, ActivityPhase.ENDED
    ),
    "publish_result": PhaseTransition(
        "publish_result", ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED
    ),
    "restart_from_ended": PhaseTransition(
        "restart_from_ended", ActivityPhase.ENDED, ActivityPhase.PREPARING
    ),
    "restart_from_published": PhaseTransition(
        "restart_from_published", ActivityPhase.RESULT_PUBLISHED, ActivityPhase.PREPARING
    ),
}
