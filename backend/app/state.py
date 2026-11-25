import asyncio
from collections.abc import Callable
from datetime import datetime

from fastapi import Request

from app.domain.activity import Activity
from app.services.broadcaster import AnswerBroadcaster, PhaseBroadcaster
from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import PROBLEM_NOT_SET, ServiceAccountConfig
from app.integrations.sheets_gateway import SheetsGateway
from app.services.export_state import ActivityExportState
from app.services.group_registry import GroupRegistry
from app.services.guided_notes_import import GuidedNotesImportService
from app.services.phase_manager import ActivityPhaseManager
from app.services.teacher_auth import TeacherAuthService
from app.services.question_bank import QuestionBank
from app.services.question_count import QuestionCountProvider
from app.services.session_registry import SessionRegistry
from app.services.restart import RestartService
from app.services.result_confirmation import ResultConfirmationService, ResultDecisionBook
from app.services.submission_book import SubmissionBook
from app.services.submission_service import SubmissionService
from app.services.view_projector import ViewProjector
from app.services.writeback import WritebackService


class AppState:
    """活動狀態儲存（後端記憶體）。每次 create_app() 建立全新實例。

    activity_lock 是唯一的鎖：階段切換與組別新增／移除／改名共用。
    """

    def __init__(self, gateway: SheetsGateway | None = None, key_problem: str | None = None):
        self.activity = Activity()
        self.session_registry = SessionRegistry()
        self.group_registry = GroupRegistry(self)
        self.broadcaster = PhaseBroadcaster(self)
        self.view_projector = ViewProjector(self)
        self.answer_broadcaster = AnswerBroadcaster(self)
        self.submission_book = SubmissionBook(self._question_numbers)
        self.submission_service = SubmissionService(self)
        self.decision_book = ResultDecisionBook()
        self.export_state = ActivityExportState()
        # 匯出檔名與匯出時間用的時鐘（伺服器本機時間，含時區）；測試可替換成固定時間
        self.export_clock: Callable[[], datetime] = lambda: datetime.now().astimezone()
        self.restart_service = RestartService(self)
        self.writeback_service = WritebackService(self)
        self.result_service = ResultConfirmationService(self)
        self.question_bank = QuestionBank()
        self.question_count_provider: QuestionCountProvider = self.question_bank
        self.activity_lock = asyncio.Lock()
        self.phase_manager = ActivityPhaseManager(self)
        self.teacher_auth = TeacherAuthService(self)
        if gateway is None:  # 沒有注入時視為未設定金鑰；create_app() 會注入真實版
            gateway = GoogleSheetsGateway(ServiceAccountConfig(False, problem=PROBLEM_NOT_SET))
            key_problem = key_problem or PROBLEM_NOT_SET
        self.import_service = GuidedNotesImportService(self, gateway, key_problem)


    def _question_numbers(self) -> list[str]:
        """目前題庫的題號（顯示寫法），依題目順序；沒有題庫為空清單。"""
        imported = self.question_bank.current()
        return [q.number for q in imported.questions] if imported is not None else []


def get_state(request: Request) -> AppState:
    return request.app.state.app_state
