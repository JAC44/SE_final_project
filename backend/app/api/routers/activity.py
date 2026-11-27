from fastapi import APIRouter, Depends

from app.api.schemas import PhaseChangeResponse, PhaseResponse
from app.deps import get_current_session, require_teacher
from app.state import AppState, get_state

router = APIRouter(prefix="/api/activity")


@router.get("/phase", response_model=PhaseResponse, dependencies=[Depends(get_current_session)])
async def get_phase(state: AppState = Depends(get_state)):
    a = state.activity
    return PhaseResponse(
        phase=a.phase.name, changed_at=a.phase_changed_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    )


@router.post(
    "/phase/open-answering",
    response_model=PhaseChangeResponse,
    dependencies=[Depends(require_teacher)],
)
async def open_answering(state: AppState = Depends(get_state)):
    result = await state.phase_manager.open_answering()
    return PhaseChangeResponse(accepted=result.accepted, phase=result.phase.name)


@router.post(
    "/phase/end-answering",
    response_model=PhaseChangeResponse,
    dependencies=[Depends(require_teacher)],
)
async def end_answering(state: AppState = Depends(get_state)):
    result = await state.phase_manager.end_answering()
    return PhaseChangeResponse(accepted=result.accepted, phase=result.phase.name)


@router.post(
    "/phase/publish-result",
    response_model=PhaseChangeResponse,
    dependencies=[Depends(require_teacher)],
)
async def publish_result(state: AppState = Depends(get_state)):
    result = await state.result_service.publish()
    return PhaseChangeResponse(accepted=result.accepted, phase=result.phase.name)


@router.post(
    "/phase/restart",
    response_model=PhaseChangeResponse,
    dependencies=[Depends(require_teacher)],
)
async def restart(state: AppState = Depends(get_state)):
    """已結束或結果已公布時重新開始：清除題庫與本場資料並回到準備中；組別與所有身分不變。"""
    result = await state.restart_service.restart()
    return PhaseChangeResponse(accepted=result.accepted, phase=result.phase.name)
