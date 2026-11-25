"""RestartService：重新開始一場活動（research R8）。

一次 ``async with activity_lock`` 內依序：階段檢查 → 匯入或寫回進行中檢查 → 清除題庫、提交、判定、匯出紀錄
→ 轉為準備中 → 推送。清除與轉換之間沒有 ``await``，其他協程不會看到半清空的狀態。
**不動** ``group_registry``（組別清單與名稱）與 ``session_registry``（老師與學生身分、token、所屬組別、連線）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.domain.activity import PhaseChangeResult
from app.errors import AppError

if TYPE_CHECKING:
    from app.state import AppState


class RestartService:
    def __init__(self, state: "AppState"):
        self.state = state

    async def restart(self) -> PhaseChangeResult:
        state = self.state
        async with state.activity_lock:
            # 1. 階段：只有「已結束」「結果已公布」可以重新開始（兩個分頁同時呼叫時，第二個進來已是準備中）
            state.phase_manager.require_restartable()

            # 2. 匯入或寫回進行中（兩者都是鎖外與 Google 連線的流程，以旗標表示）→ 拒絕
            if state.import_service.import_in_progress or state.export_state.writeback_in_progress:
                raise AppError.of("RESTART_BLOCKED")

            # 3. 清除一場活動的資料（之間不 await）
            state.question_bank.clear()  # 題目與匯入來源：試算表 ID、版面
            state.submission_book.clear()  # 提交與順位，序號歸零
            state.decision_book.clear()  # 判定與標記，解除鎖定
            state.export_state.clear()  # 匯出紀錄

            # 4. 轉為準備中（不另外取鎖）
            notice = state.phase_manager.restart_transition()

            # 5. 推送：phase_changed（全部）→ questions_updated（summary: null，只送老師）→ view_updated（全部）
            await state.broadcaster.broadcast(notice)
            await state.broadcaster.broadcast_questions_cleared()
            await state.answer_broadcaster.push_views(state.answer_broadcaster.all_sessions())
        return PhaseChangeResult(True, notice.phase)
