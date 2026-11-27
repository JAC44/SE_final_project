"""匯出與寫回的 HTTP 端點（contracts/http-api.md）。全部只限老師。"""

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.deps import require_teacher
from app.domain.export import iso_utc
from app.domain.phase import ActivityPhase
from app.errors import AppError
from app.services.csv_export import build_rows, content_disposition, to_csv_bytes
from app.state import AppState, get_state

router = APIRouter(prefix="/api", dependencies=[Depends(require_teacher)])


@router.get("/results/export.csv")
async def export_csv(state: AppState = Depends(get_state)):
    """結果公布後匯出長格式 CSV。可與其他匯出、寫回同時進行（只讀資料）。"""
    async with state.activity_lock:
        phase = state.activity.phase
        if phase is not ActivityPhase.RESULT_PUBLISHED:
            raise AppError.of("RESULT_NOT_PUBLISHED", extra={"phase": phase.name})
        # 鎖內只取確認結果的快照並記錄匯出時間；組檔在鎖外
        numbers, submissions, decisions = state.result_service.export_snapshot()
        now = state.export_clock()
        state.export_state.csv_exported_at = now
    data = to_csv_bytes(build_rows(numbers, submissions, decisions))
    await state.answer_broadcaster.push_views(state.answer_broadcaster.teachers())
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": content_disposition(now), "Cache-Control": "no-store"},
    )


@router.get("/writeback/plan")
async def writeback_plan(state: AppState = Depends(get_state)):
    """寫回計畫：將寫入的格與答案、將被覆蓋的格與目前內容、不寫入的題號。讀取失敗仍回 200 並附 readError。"""
    outcome = await state.writeback_service.prepare_plan()
    body = outcome.plan.to_dict()
    err = outcome.read_error
    body["readError"] = {"code": err.code, "message": err.message} if err is not None else None
    return body


@router.post("/writeback")
async def writeback(state: AppState = Depends(get_state)):
    """開始前被拒絕回 409；開始後一律 200 ＋ WritebackResult（成功、失敗或中斷）；非預期例外回 500。"""
    result = await state.writeback_service.execute()
    return result.to_dict()


@router.get("/writeback/status")
async def writeback_status(state: AppState = Depends(get_state)):
    """任何階段都可查詢；重新開始後為初始值。"""
    export = state.export_state
    last = export.last_writeback
    return {
        "inProgress": export.writeback_in_progress,
        "last": last.to_dict() if last is not None else None,
        "csvExportedAt": iso_utc(export.csv_exported_at),
    }
