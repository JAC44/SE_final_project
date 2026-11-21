from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.domain.phase import ActivityPhase


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Activity:
    phase: ActivityPhase = ActivityPhase.PREPARING
    phase_changed_at: datetime = field(default_factory=utcnow)

    def transition_to(self, nxt: ActivityPhase) -> "PhaseChangeNotice":
        self.phase = nxt
        self.phase_changed_at = utcnow()
        return PhaseChangeNotice(self.phase, self.phase_changed_at)


@dataclass(frozen=True)
class PhaseChangeResult:
    accepted: bool
    phase: ActivityPhase
    reason: str | None = None


@dataclass(frozen=True)
class PhaseChangeNotice:
    phase: ActivityPhase
    changed_at: datetime
