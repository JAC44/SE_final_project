import asyncio

from fastapi import Request

from app.domain.activity import Activity
from app.services.broadcaster import PhaseBroadcaster
from app.services.group_registry import GroupRegistry
from app.services.phase_manager import ActivityPhaseManager
from app.services.teacher_auth import TeacherAuthService
from app.services.question_count import QuestionCountProvider, ZeroQuestionCountProvider
from app.services.session_registry import SessionRegistry


class AppState:
    """活動狀態儲存（後端記憶體）。每次 create_app() 建立全新實例。

    activity_lock 是唯一的鎖：階段切換與組別新增／移除／改名共用。
    """

    def __init__(self, question_count_provider: QuestionCountProvider | None = None):
        self.activity = Activity()
        self.session_registry = SessionRegistry()
        self.group_registry = GroupRegistry(self)
        self.broadcaster = PhaseBroadcaster(self)
        self.question_count_provider: QuestionCountProvider = (
            question_count_provider or ZeroQuestionCountProvider()
        )
        self.activity_lock = asyncio.Lock()
        self.phase_manager = ActivityPhaseManager(self)
        self.teacher_auth = TeacherAuthService(self)


def get_state(request: Request) -> AppState:
    return request.app.state.app_state
