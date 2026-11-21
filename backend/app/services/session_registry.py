import secrets
from datetime import datetime, timedelta
from typing import Callable

from app import config
from app.domain.activity import utcnow
from app.domain.session import (
    ClientSession,
    SessionStatus,
    StudentMember,
    TeacherSession,
)


class SessionRegistry:
    def __init__(self, clock: Callable[[], datetime] = utcnow):
        self.clock = clock
        self._sessions: dict[str, ClientSession] = {}

    @staticmethod
    def new_session_id() -> str:
        return secrets.token_urlsafe(32)

    # --- 建立與註冊 ---
    def register(self, session: ClientSession) -> ClientSession:
        session.status_changed_at = self.clock()
        self._sessions[session.session_id] = session
        return session

    def create_teacher(self) -> TeacherSession:
        now = self.clock()
        return self.register(TeacherSession(self.new_session_id(), "teacher", now))

    def create_student(self, group_code: str) -> StudentMember:
        now = self.clock()
        return self.register(
            StudentMember(
                session_id=self.new_session_id(),
                role="student",
                connected_at=now,
                group_code=group_code,
                joined_at=now,
            )
        )

    def remove(self, session_id: str) -> ClientSession | None:
        return self._sessions.pop(session_id, None)

    # --- 查詢 ---
    def get(self, session_id: str | None) -> ClientSession | None:
        if not session_id:
            return None
        return self._sessions.get(session_id)

    def is_teacher(self, session_id: str) -> bool:
        return isinstance(self.get(session_id), TeacherSession)

    def all_sessions(self) -> list[ClientSession]:
        return list(self._sessions.values())

    def connected_sessions(self) -> list[ClientSession]:
        return [s for s in self._sessions.values() if s.status is SessionStatus.CONNECTED]

    def teacher_sessions(self) -> list[TeacherSession]:
        return [s for s in self._sessions.values() if isinstance(s, TeacherSession)]

    def member_count(self, group_code: str) -> int:
        """PENDING、CONNECTED、DISCONNECTED 的成員都計入，移除後才扣除。"""
        return sum(
            1
            for s in self._sessions.values()
            if isinstance(s, StudentMember) and s.group_code == group_code
        )

    # --- WebSocket 狀態 ---
    def attach_websocket(self, session_id: str, websocket) -> ClientSession | None:
        s = self.get(session_id)
        if s is None:
            return None
        s.websocket = websocket
        s.status = SessionStatus.CONNECTED
        s.status_changed_at = self.clock()
        return s

    def mark_disconnected(self, session_id: str) -> None:
        s = self.get(session_id)
        if s is None:
            return
        s.websocket = None
        s.status = SessionStatus.DISCONNECTED
        s.status_changed_at = self.clock()

    # --- 清理 ---
    def sweep_expired(self, now: datetime | None = None) -> list[ClientSession]:
        now = now or self.clock()
        removed: list[ClientSession] = []
        for s in list(self._sessions.values()):
            if s.status is SessionStatus.CONNECTED or s.status_changed_at is None:
                continue
            limit = (
                config.PENDING_TIMEOUT_SECONDS
                if s.status is SessionStatus.PENDING
                else config.DISCONNECT_GRACE_SECONDS
            )
            if now - s.status_changed_at > timedelta(seconds=limit):
                self._sessions.pop(s.session_id, None)
                removed.append(s)
        return removed

    def remove_group_members(self, group_code: str) -> list[StudentMember]:
        members = [
            s
            for s in self._sessions.values()
            if isinstance(s, StudentMember) and s.group_code == group_code
        ]
        for m in members:
            self._sessions.pop(m.session_id, None)
        return members
