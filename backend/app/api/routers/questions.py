"""題目匯入（子功能 2）。兩個端點都只有老師可用；一律不回傳金鑰內容或 Google 原始錯誤訊息。"""

import logging

from fastapi import APIRouter, Depends

from app.api.schemas import (
    ImportRequest,
    ImportStatusOut,
    ImportSummaryOut,
    ServiceAccountOut,
)
from app.deps import require_teacher
from app.domain.import_error import ImportError
from app.errors import AppError, import_error_to_app_error
from app.state import AppState, get_state

logger = logging.getLogger("app.questions")

router = APIRouter(prefix="/api/questions", dependencies=[Depends(require_teacher)])


@router.get("/import-status", response_model=ImportStatusOut)
async def import_status(state: AppState = Depends(get_state)):
    info = state.import_service.service_account_info()
    summary = state.question_bank.summary()
    return ImportStatusOut(
        service_account=ServiceAccountOut(
            configured=info.configured, email=info.email, setup_hint=info.setup_hint
        ),
        current=ImportSummaryOut(**summary.to_dict()) if summary else None,
        import_in_progress=state.import_service.import_in_progress,
    )


@router.post("/import", response_model=ImportSummaryOut)
async def import_questions(body: ImportRequest, state: AppState = Depends(get_state)):
    try:
        summary = await state.import_service.import_from(body.source)
    except ImportError as err:
        raise import_error_to_app_error(err) from None
    except Exception as exc:  # noqa: BLE001 - 非預期錯誤：只記錄例外類型，不記錄內容
        logger.error("匯入發生非預期的錯誤：%s", type(exc).__name__)
        raise AppError.of("INTERNAL_ERROR") from None
    return ImportSummaryOut(**summary.to_dict())
