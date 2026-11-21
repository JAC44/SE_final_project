from __future__ import annotations

from typing import TYPE_CHECKING

from app import config
from app.domain.group import Group, GroupSummary
from app.domain.phase import ActivityPhase
from app.domain.session import KickNotice, KickReason, StudentMember
from app.errors import AppError

if TYPE_CHECKING:
    from app.state import AppState


class GroupRegistry:
    """組別清單：加入、新增、移除、改名。

新增／移除／改名在 AppState.activity_lock 內由本類別檢查「準備中」（router 不檢查階段）。
"""

    def __init__(self, state: "AppState"):
        self.state = state
        self._groups: list[Group] = [Group(c) for c in config.DEFAULT_GROUP_CODES]

    def find(self, code: str) -> Group | None:
        text = code.strip()
        for g in self._groups:
            if g.matches(text):
                return g
        return None

    async def join(self, code: str) -> StudentMember:
        text = (code or "").strip()
        if not text:
            raise AppError.of("EMPTY_GROUP_CODE")
        group = self.find(text)
        if group is None:
            raise AppError.of("GROUP_NOT_FOUND")
        member = self.state.session_registry.create_student(group.code)
        await self.state.broadcaster.broadcast_group_counts()
        return member

    def list_with_member_counts(self) -> list[GroupSummary]:
        reg = self.state.session_registry
        return [GroupSummary(g.code, reg.member_count(g.code)) for g in self._groups]

    # --- 組別管理（US4）---
    def _require_preparing(self) -> None:
        """必須在 activity_lock 內呼叫。"""
        if self.state.phase_manager.current_phase() is not ActivityPhase.PREPARING:
            raise AppError.of("PHASE_LOCKED")

    @staticmethod
    def _validate_code(code: str) -> str:
        text = (code or "").strip()
        if not text or len(text) > config.MAX_GROUP_CODE_LENGTH:
            raise AppError.of("INVALID_GROUP_CODE")
        return text

    async def add_group(self, code: str) -> None:
        async with self.state.activity_lock:
            self._require_preparing()
            text = self._validate_code(code)
            if self.find(text) is not None:
                raise AppError.of("DUPLICATE_GROUP_CODE")
            self._groups.append(Group(text))
            await self.state.broadcaster.broadcast_group_counts()

    async def remove_group(self, code: str) -> list[StudentMember]:
        async with self.state.activity_lock:
            self._require_preparing()
            group = self.find(code)
            if group is None:
                raise AppError.of("GROUP_NOT_FOUND")
            # 通知前先同步完成：更新清單 → 移除該組成員
            self._groups.remove(group)
            members = self.state.session_registry.remove_group_members(group.code)
            await self.state.broadcaster.notify_kicked(members, KickNotice(KickReason.GROUP_REMOVED))
            await self.state.broadcaster.broadcast_group_counts()
            return members

    async def rename_group(self, code: str, new_code: str) -> list[StudentMember]:
        async with self.state.activity_lock:
            self._require_preparing()
            group = self.find(code)
            if group is None:
                raise AppError.of("GROUP_NOT_FOUND")
            text = self._validate_code(new_code)
            existing = self.find(text)
            if existing is not None and existing is not group:
                raise AppError.of("DUPLICATE_GROUP_CODE")
            old_code = group.code
            group.code = text
            members = self.state.session_registry.remove_group_members(old_code)
            await self.state.broadcaster.notify_kicked(
                members, KickNotice(KickReason.GROUP_RENAMED, new_code=text)
            )
            await self.state.broadcaster.broadcast_group_counts()
            return members
