from fastapi import APIRouter, Depends

from app.api.schemas import JoinRequest, JoinResponse
from app.state import AppState, get_state

router = APIRouter(prefix="/api/students")


@router.post("/join", response_model=JoinResponse)
async def join(body: JoinRequest, state: AppState = Depends(get_state)):
    member = await state.group_registry.join(body.group_code)
    return JoinResponse(
        session_token=member.session_id,
        role="student",
        group=member.group_code,
        phase=state.phase_manager.current_phase().name,
    )
