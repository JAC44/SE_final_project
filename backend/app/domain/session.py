from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any


class SessionStatus(Enum):
    PENDING = "PENDING"
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"


@dataclass
class ClientSession:
    """分頁身分；session_id 同時是認證 token。"""

    session_id: str
    role: str
    connected_at: datetime
    status: SessionStatus = SessionStatus.PENDING
    status_changed_at: datetime | None = None
    websocket: Any = None


@dataclass
class TeacherSession(ClientSession):
    pass


@dataclass
class StudentMember(ClientSession):
    group_code: str = ""
    joined_at: datetime | None = None


class KickReason(Enum):
    GROUP_REMOVED = "GROUP_REMOVED"
    GROUP_RENAMED = "GROUP_RENAMED"


@dataclass(frozen=True)
class KickNotice:
    reason: KickReason
    new_code: str | None = None

    @property
    def message(self) -> str:
        if self.reason is KickReason.GROUP_RENAMED:
            return f"組別代碼已變更為 {self.new_code}，請以新代碼重新加入"
        return "該組別已被移除"

    def to_message(self) -> dict:
        msg: dict = {"type": "kicked", "reason": self.reason.value}
        if self.reason is KickReason.GROUP_RENAMED:
            msg["newCode"] = self.new_code
        msg["message"] = self.message
        return msg
