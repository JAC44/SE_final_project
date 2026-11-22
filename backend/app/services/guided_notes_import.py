"""GuidedNotesImportService：匯入流程、鎖與「匯入進行中」旗標（research R10）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio.to_thread

from app.domain.activity import utcnow
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.phase import ActivityPhase
from app.domain.question import GuidedNotesImport, ImportSummary
from app.domain.spreadsheet import SpreadsheetRef
from app.integrations.service_account import PROBLEM_NOT_SET
from app.integrations.sheets_gateway import SheetsGateway
from app.services.guided_notes_parser import parse

if TYPE_CHECKING:
    from app.state import AppState

CONFIGURED_HINT = "請將試算表分享給此 email，並給予「編輯者」權限"


def not_configured_hint(problem: str | None) -> str:
    return (
        "尚未設定服務帳戶金鑰，無法匯入。請將金鑰檔放在 repo 以外的位置，"
        "設定環境變數 GOOGLE_APPLICATION_CREDENTIALS 為其路徑後重新啟動後端。"
        f"（原因：{problem or PROBLEM_NOT_SET}）"
    )


@dataclass(frozen=True)
class ServiceAccountInfo:
    configured: bool
    email: str | None
    setup_hint: str


class GuidedNotesImportService:
    def __init__(self, state: "AppState", gateway: SheetsGateway, key_problem: str | None = None):
        self.state = state
        self.gateway = gateway
        self.key_problem = key_problem
        self._import_in_progress = False

    @property
    def import_in_progress(self) -> bool:
        return self._import_in_progress

    def service_account_info(self) -> ServiceAccountInfo:
        email = self.gateway.service_account_email()
        if email is None:
            return ServiceAccountInfo(False, None, not_configured_hint(self.key_problem))
        return ServiceAccountInfo(True, email, CONFIGURED_HINT)

    def _require_preparing(self) -> None:
        phase = self.state.phase_manager.current_phase()
        if phase is not ActivityPhase.PREPARING:
            raise ImportError(ImportErrorCode.PHASE_LOCKED, extra={"phase": phase.name})

    async def import_from(self, source: str) -> ImportSummary:
        # 旗標必須在第一個 await 之前設定；單一事件迴圈中不會被插隊
        if self._import_in_progress:
            raise ImportError(ImportErrorCode.IMPORT_IN_PROGRESS)
        self._import_in_progress = True
        try:
            self._require_preparing()
            info = self.service_account_info()
            if not info.configured:
                raise ImportError(
                    ImportErrorCode.KEY_NOT_CONFIGURED, extra={"setupHint": info.setup_hint}
                )
            ref = SpreadsheetRef.parse(source)
            # Google 用戶端是同步程式庫：在執行緒中呼叫，且讀取期間不持有 activity_lock
            snapshot = await anyio.to_thread.run_sync(self.gateway.fetch_snapshot, ref)
            await anyio.to_thread.run_sync(self.gateway.ensure_editable, ref)
            result = parse(snapshot)
            imported = GuidedNotesImport(
                spreadsheet_id=ref.spreadsheet_id,
                title=snapshot.title,
                questions=result.questions,
                layouts=result.layouts,
                imported_at=utcnow(),
            )
            async with self.state.activity_lock:
                self._require_preparing()  # 與開啟搶答互斥：取得鎖後再確認一次
                self.state.question_bank.replace(imported)
            summary = imported.to_summary()
            await self.state.broadcaster.broadcast_questions_updated(summary)
            return summary
        finally:
            self._import_in_progress = False
