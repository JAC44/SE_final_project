from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from app.domain.activity import PhaseChangeNotice
from app.domain.question import ImportSummary
from app.domain.session import ClientSession, KickNotice, SessionStatus, StudentMember

if TYPE_CHECKING:
    from app.state import AppState


def groups_message(summaries) -> dict:
    return {
        "type": "groups_updated",
        "groups": [{"code": g.code, "memberCount": g.member_count} for g in summaries],
    }


class PhaseBroadcaster:
    """只負責推送。"""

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

    async def broadcast_questions_updated(self, summary: ImportSummary) -> None:
        """匯入成功後只送老師連線（FR-020）；學生不會收到。"""
        message = {"type": "questions_updated", "summary": summary.to_dict()}
        targets = [
            s for s in self.state.session_registry.teacher_sessions() if s.websocket is not None
        ]
        await asyncio.gather(*(self._send(s, message) for s in targets))

    async def broadcast_questions_cleared(self) -> None:
        """重新開始後只送老師：題庫已清空，匯入畫面清除上一場的題號清單（contracts/websocket.md）。"""
        message = {"type": "questions_updated", "summary": None}
        targets = [
            s for s in self.state.session_registry.teacher_sessions() if s.websocket is not None
        ]
        await asyncio.gather(*(self._send(s, message) for s in targets))

    async def notify_kicked(self, members: list[StudentMember], notice: KickNotice) -> None:
        """只對 CONNECTED 的成員送出 kicked，接著以 4410 關閉連線。"""
        message = notice.to_message()

        async def one(m: StudentMember) -> None:
            ws = m.websocket
            if ws is None or m.status is not SessionStatus.CONNECTED:
                return
            try:
                await ws.send_json(message)
                await ws.close(code=4410)
            except Exception:
                pass

        await asyncio.gather(*(one(m) for m in members))


class AnswerBroadcaster:
    """推送 ``view_updated``（research R7、R10）。

    每個對象各自 ``project()`` 後送出完整 view（不是增量）。只推送給受影響的連線：
    階段變更 → 全部；送出被接受 → 送出組成員＋全部老師；判定變更 → 全部老師。
    必須在持有 activity_lock 時呼叫，推送順序才會與狀態變更順序一致。
    """

    def __init__(self, state: "AppState"):
        self.state = state

    def all_sessions(self) -> list[ClientSession]:
        return self.state.session_registry.connected_sessions()

    def teachers(self) -> list[ClientSession]:
        return [
            s for s in self.state.session_registry.teacher_sessions() if s.websocket is not None
        ]

    def group_members_and_teachers(self, group: str) -> list[ClientSession]:
        members = [
            s
            for s in self.state.session_registry.connected_sessions()
            if isinstance(s, StudentMember) and s.group_code == group
        ]
        return [*members, *self.teachers()]

    async def push_views(self, targets: list[ClientSession]) -> None:
        async def one(session: ClientSession) -> None:
            message = {"type": "view_updated", "view": self.state.view_projector.project(session)}
            await self.state.broadcaster._send(session, message)

        await asyncio.gather(*(one(s) for s in targets))
