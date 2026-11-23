import asyncio

from fastapi import Request

from app.domain.activity import Activity
from app.services.broadcaster import PhaseBroadcaster
from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import PROBLEM_NOT_SET, ServiceAccountConfig
from app.integrations.sheets_gateway import SheetsGateway
from app.services.group_registry import GroupRegistry
from app.services.guided_notes_import import GuidedNotesImportService
from app.services.phase_manager import ActivityPhaseManager
from app.services.teacher_auth import TeacherAuthService
from app.services.question_bank import QuestionBank
from app.services.question_count import QuestionCountProvider
from app.services.session_registry import SessionRegistry


class AppState:
    """活動狀態儲存（後端記憶體）。每次 create_app() 建立全新實例。

    activity_lock 是唯一的鎖：階段切換與組別新增／移除／改名共用。
    """

    def __init__(self, gateway: SheetsGateway | None = None, key_problem: str | None = None):
        self.activity = Activity()
        self.session_registry = SessionRegistry()
        self.group_registry = GroupRegistry(self)
        self.broadcaster = PhaseBroadcaster(self)
        self.question_bank = QuestionBank()
        self.question_count_provider: QuestionCountProvider = self.question_bank
        self.activity_lock = asyncio.Lock()
        self.phase_manager = ActivityPhaseManager(self)
        self.teacher_auth = TeacherAuthService(self)
        if gateway is None:  # 沒有注入時視為未設定金鑰；create_app() 會注入真實版
            gateway = GoogleSheetsGateway(ServiceAccountConfig(False, problem=PROBLEM_NOT_SET))
            key_problem = key_problem or PROBLEM_NOT_SET
        self.import_service = GuidedNotesImportService(self, gateway, key_problem)


def get_state(request: Request) -> AppState:
    return request.app.state.app_state
