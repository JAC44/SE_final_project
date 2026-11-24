from fastapi import APIRouter, Depends

from app.api.schemas import DecisionOut, SetDecisionRequest, SetDecisionResponse
from app.deps import require_teacher
from app.domain.answer import DecisionKind
from app.state import AppState, get_state

router = APIRouter(prefix="/api/results")


@router.post(
    "/decisions", response_model=SetDecisionResponse, dependencies=[Depends(require_teacher)]
)
async def set_decision(body: SetDecisionRequest, state: AppState = Depends(get_state)):
    change = await state.result_service.set_decision(
        body.question_number, DecisionKind(body.kind), body.winner_group
    )
    d = change.decision
    return SetDecisionResponse(
        decision=DecisionOut(
            question_number=d.question_number,
            kind=d.kind.value,
            winner_group=d.winner_group,
            is_default=d.is_default,
        ),
        changed=change.changed,
    )
