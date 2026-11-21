from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.question_count import FixedQuestionCountProvider


class FakeClock:
    def __init__(self):
        self.current = datetime(2026, 11, 21, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def state(app):
    return app.state.app_state


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def set_question_count(state):
    def _set(n: int) -> None:
        state.question_count_provider = FixedQuestionCountProvider(n)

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
