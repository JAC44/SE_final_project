"""/ws 即時通知通道（contracts/websocket.md）。只推送，不接受操作。"""

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app import config
from app.api.schemas import to_group_summary_out
from app.domain.session import StudentMember, TeacherSession

router = APIRouter()

CLOSE_UNAUTHENTICATED = 4401
CLOSE_REPLACED = 4409


async def _close(ws: WebSocket, code: int) -> None:
    try:
        await ws.close(code=code)
    except Exception:
        pass


def _snapshot(state, session) -> dict:
    phase = state.phase_manager.current_phase().name
    if isinstance(session, TeacherSession):
        groups = [
            to_group_summary_out(g).model_dump(by_alias=True)
            for g in state.group_registry.list_with_member_counts()
        ]
        return {
            "type": "snapshot",
            "role": "teacher",
            "phase": phase,
            "groups": groups,
            "view": state.view_projector.project(session),
        }
    assert isinstance(session, StudentMember)
    return {
        "type": "snapshot",
        "role": "student",
        "phase": phase,
        "group": session.group_code,
        "view": state.view_projector.project(session),
    }


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket) -> None:
    state = websocket.app.state.app_state
    registry = state.session_registry
    await websocket.accept()

    # 1. 認證：config 在呼叫時才讀取，測試可 monkeypatch 縮短逾時
    try:
        msg = await asyncio.wait_for(
            websocket.receive_json(), timeout=config.WS_AUTH_TIMEOUT_SECONDS
        )
    except WebSocketDisconnect:
        return
    except Exception:  # 逾時或非 JSON
        await _close(websocket, CLOSE_UNAUTHENTICATED)
        return

    token = msg.get("token") if isinstance(msg, dict) and msg.get("type") == "auth" else None
    session = registry.get(token) if isinstance(token, str) else None
    if session is None:
        await _close(websocket, CLOSE_UNAUTHENTICATED)
        return

    # 同一 token 已有連線：舊連線以 4409 關閉，新連線生效
    old = session.websocket
    registry.attach_websocket(session.session_id, websocket)
    if old is not None and old is not websocket:
        await _close(old, CLOSE_REPLACED)

    await websocket.send_json(_snapshot(state, session))

    # 2. 訊息迴圈
    try:
        while True:
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect as e:
        if session.websocket is not websocket or registry.get(session.session_id) is not session:
            return  # 已被新連線取代，或已被伺服器移除（例如被踢回）
        if e.code in (1000, 1001):
            registry.remove(session.session_id)
            await state.broadcaster.broadcast_group_counts()
        else:
            registry.mark_disconnected(session.session_id)
    except Exception:
        if session.websocket is websocket:
            registry.mark_disconnected(session.session_id)
