from __future__ import annotations

from typing import TYPE_CHECKING

from app import config
from app.domain.group import Group, GroupSummary

if TYPE_CHECKING:
    from app.state import AppState


class GroupRegistry:
    """組別清單。新增／移除／改名／加入留到 US2、US4。"""

    def __init__(self, state: "AppState"):
        self.state = state
        self._groups: list[Group] = [Group(c) for c in config.DEFAULT_GROUP_CODES]

    def find(self, code: str) -> Group | None:
        text = code.strip()
        for g in self._groups:
            if g.matches(text):
                return g
        return None

    def list_with_member_counts(self) -> list[GroupSummary]:
        reg = self.state.session_registry
        return [GroupSummary(g.code, reg.member_count(g.code)) for g in self._groups]
