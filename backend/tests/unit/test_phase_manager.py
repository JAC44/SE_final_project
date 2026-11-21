import asyncio

import pytest

from app.domain.phase import ActivityPhase as P
from app.errors import AppError

pytestmark = pytest.mark.anyio


async def test_open_answering_without_questions(state):
    with pytest.raises(AppError) as exc:
        await state.phase_manager.open_answering()
    assert exc.value.code == "NO_QUESTIONS"
    assert state.activity.phase is P.PREPARING


async def test_open_answering_with_questions_broadcasts(state, set_question_count):
    set_question_count(3)
    sent = []
    original = state.broadcaster.broadcast

    async def spy(notice):
        sent.append(notice)
        await original(notice)

    state.broadcaster.broadcast = spy
    result = await state.phase_manager.open_answering()
    assert result.accepted and result.phase is P.ANSWERING
    assert [n.phase for n in sent] == [P.ANSWERING]


async def test_end_answering_only_from_answering(state, set_question_count):
    with pytest.raises(AppError) as exc:
        await state.phase_manager.end_answering()
    assert exc.value.code == "INVALID_TRANSITION"
    assert exc.value.extra == {"phase": "PREPARING"}
    assert exc.value.message == "目前階段為「準備中」，無法執行此操作"
    set_question_count(1)
    await state.phase_manager.open_answering()
    result = await state.phase_manager.end_answering()
    assert result.phase is P.ENDED


async def test_publish_result_only_from_ended_then_terminal(state, set_question_count):
    with pytest.raises(AppError):
        await state.phase_manager.publish_result()
    set_question_count(1)
    await state.phase_manager.open_answering()
    await state.phase_manager.end_answering()
    result = await state.phase_manager.publish_result()
    assert result.phase is P.RESULT_PUBLISHED
    for action in (
        state.phase_manager.open_answering,
        state.phase_manager.end_answering,
        state.phase_manager.publish_result,
    ):
        with pytest.raises(AppError) as exc:
            await action()
        assert exc.value.code == "INVALID_TRANSITION"


async def test_concurrent_open_only_one_accepted(state, set_question_count):
    set_question_count(3)
    results = await asyncio.gather(
        state.phase_manager.open_answering(),
        state.phase_manager.open_answering(),
        return_exceptions=True,
    )
    accepted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, AppError)]
    assert len(accepted) == 1 and len(rejected) == 1
    assert rejected[0].code == "INVALID_TRANSITION"


async def test_lock_held_during_transition(state, set_question_count):
    set_question_count(3)
    observed = []
    original = state.broadcaster.broadcast

    async def spy(notice):
        observed.append(state.activity_lock.locked())
        await original(notice)

    state.broadcaster.broadcast = spy
    await state.phase_manager.open_answering()
    assert observed == [True]
    assert not state.activity_lock.locked()
