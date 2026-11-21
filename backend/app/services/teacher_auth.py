import secrets
from dataclasses import dataclass

from app import config
from app.domain.session import TeacherSession
from app.errors import AppError


@dataclass(frozen=True)
class TeacherAccount:
    """示範帳密僅供本機示範使用。"""

    account: str
    password: str

    def verify(self, account: str, password: str) -> bool:
        # 兩欄都比對（不短路），並以 bytes 比對以支援非 ASCII 輸入
        ok_account = secrets.compare_digest(account.encode(), self.account.encode())
        ok_password = secrets.compare_digest(password.encode(), self.password.encode())
        return bool(account) and bool(password) and ok_account and ok_password


class TeacherAuthService:
    def __init__(self, state):
        self.state = state
        self.teacher = TeacherAccount(config.DEMO_TEACHER_ACCOUNT, config.DEMO_TEACHER_PASSWORD)

    def login(self, account: str, password: str) -> TeacherSession:
        if not self.teacher.verify(account, password):
            raise AppError.of("INVALID_CREDENTIALS")
        return self.state.session_registry.create_teacher()
