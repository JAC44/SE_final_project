from fastapi import Depends, Request

from app.domain.session import ClientSession, TeacherSession
from app.errors import AppError
from app.state import AppState, get_state


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def get_current_session(
    request: Request, state: AppState = Depends(get_state)
) -> ClientSession:
    """只讀 Authorization: Bearer，不讀取 Cookie。"""
    session = state.session_registry.get(_bearer_token(request))
    if session is None:
        raise AppError.of("UNAUTHENTICATED")
    return session


def require_teacher(
    session: ClientSession = Depends(get_current_session), state: AppState = Depends(get_state)
) -> TeacherSession:
    """老師身分的唯一檢查點（時序圖：API → SessionRegistry.isTeacher）。"""
    if not state.session_registry.is_teacher(session.session_id):
        raise AppError.of("FORBIDDEN")
    return session  # type: ignore[return-value]
