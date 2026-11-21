import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import config
from app.api import ws
from app.api.routers import activity, auth, groups, students
from app.errors import register_error_handlers
from app.services.question_count import build_question_count_provider
from app.state import AppState

SWEEP_INTERVAL_SECONDS = 1


async def _sweeper(state: AppState) -> None:
    while True:
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
        removed = state.session_registry.sweep_expired()
        if removed:
            await state.broadcaster.broadcast_group_counts()


def create_app() -> FastAPI:
    state = AppState(build_question_count_provider(config))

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
    return app


app = create_app()
