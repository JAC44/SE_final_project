from fastapi import APIRouter, Depends

from app.api.schemas import TeacherLoginRequest, TeacherLoginResponse, to_group_summary_out
from app.state import AppState, get_state

router = APIRouter(prefix="/api/auth")


@router.post("/teacher/login", response_model=TeacherLoginResponse)
async def teacher_login(body: TeacherLoginRequest, state: AppState = Depends(get_state)):
    session = state.teacher_auth.login(body.account, body.password)
    return TeacherLoginResponse(
        session_token=session.session_id,
        role="teacher",
        phase=state.phase_manager.current_phase().name,
        groups=[to_group_summary_out(g) for g in state.group_registry.list_with_member_counts()],
    )
