from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from app.domain.activity import PhaseChangeNotice
from app.domain.session import ClientSession

if TYPE_CHECKING:
    from app.state import AppState


def groups_message(summaries) -> dict:
    return {
        "type": "groups_updated",
        "groups": [{"code": g.code, "memberCount": g.member_count} for g in summaries],
    }


class PhaseBroadcaster:
    """只負責推送；notify_kicked 留到 US4。"""

    def __init__(self, state: "AppState"):
        self.state = state

    async def _send(self, session: ClientSession, message: dict) -> None:
        ws = session.websocket
        if ws is None:
            return
        try:
            await ws.send_json(message)
        except Exception:
            # 單一連線失敗不影響其他連線
            self.state.session_registry.mark_disconnected(session.session_id)

    async def broadcast(self, notice: PhaseChangeNotice) -> None:
        message = {
            "type": "phase_changed",
            "phase": notice.phase.name,
            "changedAt": notice.changed_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        targets = self.state.session_registry.connected_sessions()
        await asyncio.gather(*(self._send(s, message) for s in targets))

    async def broadcast_group_counts(self) -> None:
        message = groups_message(self.state.group_registry.list_with_member_counts())
        targets = [
            s for s in self.state.session_registry.teacher_sessions() if s.websocket is not None
        ]
        await asyncio.gather(*(self._send(s, message) for s in targets))
