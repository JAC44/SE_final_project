from fastapi import APIRouter, Depends

from app.deps import get_current_session
from app.domain.session import ClientSession
from app.state import AppState, get_state

router = APIRouter(prefix="/api")


@router.get("/view")
async def get_view(
    session: ClientSession = Depends(get_current_session), state: AppState = Depends(get_state)
):
    """任何有效身分取得自己目前的 view（唯一來源：ViewProjector.project）。"""
    # project() 是同步函式：事件迴圈上不會被其他請求插隊，所以不需要鎖，也與 ws snapshot 同路徑
    return {"view": state.view_projector.project(session)}
