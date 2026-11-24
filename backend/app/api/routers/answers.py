from fastapi import APIRouter, Depends

from app.api.schemas import SubmitAnswersRequest, SubmitAnswersResponse
from app.deps import require_student
from app.domain.session import StudentMember
from app.errors import AppError
from app.services.submission_service import SubmitRejection
from app.state import AppState, get_state

router = APIRouter(prefix="/api")


def _cells(numbers: list[int]) -> str:
    return "、".join(str(n) for n in numbers)


def to_app_error(rejection: SubmitRejection) -> AppError:
    """SubmitRejection → contracts/http-api.md 的錯誤格式（訊息原文來自 ERROR_TABLE）。"""
    code = rejection.code
    if code in ("ANSWERING_NOT_OPEN", "ANSWERING_CLOSED"):
        return AppError.of(code, extra={"phase": rejection.phase})
    if code == "CELL_COUNT_MISMATCH":
        return AppError.of(code, extra={"expected": rejection.expected})
    if code == "INCOMPLETE_ANSWER":
        return AppError.of(
            code,
            extra={"emptyCells": rejection.empty_cells, "tooLongCells": rejection.too_long_cells},
            格號=_cells(rejection.empty_cells),
        )
    if code == "ANSWER_TOO_LONG":
        return AppError.of(
            code, extra={"tooLongCells": rejection.too_long_cells}, 格號=_cells(rejection.too_long_cells)
        )
    return AppError.of(code)  # QUESTION_NOT_FOUND、ALREADY_SUBMITTED


@router.post("/answers", response_model=SubmitAnswersResponse)
async def submit_answers(
    body: SubmitAnswersRequest,
    student: StudentMember = Depends(require_student),
    state: AppState = Depends(get_state),
):
    try:
        await state.submission_service.submit(student, body.question_number, body.answers)
    except SubmitRejection as rejection:
        raise to_app_error(rejection) from None
    return SubmitAnswersResponse(accepted=True, view=state.view_projector.project(student))
