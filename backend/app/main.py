import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import ws
from app.api.routers import (
    activity,
    answers,
    auth,
    export,
    groups,
    questions,
    results,
    students,
    view,
)
from app.errors import register_error_handlers
from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import ServiceAccountConfig
from app.state import AppState

logger = logging.getLogger("app.main")

SWEEP_INTERVAL_SECONDS = 1


async def _sweeper(state: AppState) -> None:
    while True:
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
        removed = state.session_registry.sweep_expired()
        if removed:
            await state.broadcaster.broadcast_group_counts()


def create_app() -> FastAPI:
    account = ServiceAccountConfig.from_env()
    if not account.configured:
        # 只記錄原因類別，不含路徑內容或金鑰內容；系統照常啟動，匯入回 KEY_NOT_CONFIGURED
        logger.warning("服務帳戶金鑰未設定，題目匯入停用：%s", account.problem)
    state = AppState(GoogleSheetsGateway(account), account.problem)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(_sweeper(state))
        try:
            yield
        finally:
            task.cancel()

    app = FastAPI(title="Vibe Coding 課堂搶答系統", lifespan=lifespan)
    app.state.app_state = state
    register_error_handlers(app)
    app.include_router(ws.router)
    app.include_router(auth.router)
    app.include_router(students.router)
    app.include_router(activity.router)
    app.include_router(groups.router)
    app.include_router(questions.router)
    app.include_router(view.router)
    app.include_router(answers.router)
    app.include_router(results.router)
    app.include_router(export.router)
    return app


app = create_app()
