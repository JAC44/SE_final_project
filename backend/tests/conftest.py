from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, FakeSheetsGateway
from app.domain.question import AnswerCell, GuidedNotesImport, Question, SheetLayout


class FakeClock:
    def __init__(self):
        self.current = datetime(2026, 11, 21, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


@pytest.fixture(autouse=True)
def _no_real_credentials(monkeypatch):
    """每個測試建立 app 之前移除金鑰環境變數：測試絕不讀取開發機上的真實金鑰。"""
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)


@pytest.fixture
def app(_no_real_credentials):
    return create_app()


@pytest.fixture
def state(app):
    return app.state.app_state


@pytest.fixture(autouse=True)
def fake_gateway(state):
    """預設所有測試都用假版 gateway（題組範本），不連網、不需金鑰。"""
    gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    state.import_service.gateway = gateway
    return gateway


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def make_fake_import(n: int) -> GuidedNotesImport:
    """n 題、每題 1 個作答格的假題庫（只用於測試）。"""
    questions = [
        Question(
            number=str(i),
            number_value=i,
            order=i,
            sheet_name="學習單",
            number_cell=f"B{3 + i}",
            answer_cells=[AnswerCell("學習單", f"G{3 + i}", 1)],
        )
        for i in range(1, n + 1)
    ]
    layout = SheetLayout("學習單", 3, 1, 6, "HEADER")
    return GuidedNotesImport("fake-spreadsheet-id", "測試用學習單", questions, [layout])


@pytest.fixture
def set_question_count(state):
    def _set(n: int) -> None:
        state.question_bank.replace(make_fake_import(n))

    return _set


@pytest.fixture
def make_teacher_session(state):
    def _make():
        return state.session_registry.create_teacher()

    return _make


@pytest.fixture
def make_student_session(state):
    def _make(group: str = "Group1"):
        return state.session_registry.create_student(group)

    return _make


@pytest.fixture
def clock(state):
    c = FakeClock()
    state.session_registry.clock = c
    return c
