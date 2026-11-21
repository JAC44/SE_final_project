import asyncio

import pytest

from app.domain.phase import ActivityPhase as P
from app.errors import AppError

pytestmark = pytest.mark.anyio


class CountingLock(asyncio.Lock):
    def __init__(self):
        super().__init__()
        self.acquired = 0

    async def acquire(self):
        await super().acquire()
        self.acquired += 1
        return True


async def settle():
    for _ in range(5):
        await asyncio.sleep(0.01)


async def test_rename_in_progress_blocks_open_answering(state, set_question_count):
    set_question_count(3)
    log = []
    entered, release = asyncio.Event(), asyncio.Event()
    orig_kick, orig_broadcast = state.broadcaster.notify_kicked, state.broadcaster.broadcast

    async def paused_kick(members, notice):
        entered.set()
        await release.wait()
        await orig_kick(members, notice)
        log.append("rename_done")

    async def spy_broadcast(notice):
        log.append(f"phase_{notice.phase.name}")
        await orig_broadcast(notice)

    state.broadcaster.notify_kicked = paused_kick
    state.broadcaster.broadcast = spy_broadcast

    rename = asyncio.create_task(state.group_registry.rename_group("Group1", "TeamC"))
    await entered.wait()
    assert state.activity_lock.locked()
    opening = asyncio.create_task(state.phase_manager.open_answering())
    await settle()
    assert not opening.done()  # 改名釋放鎖前不會完成
    assert state.activity.phase is P.PREPARING

    release.set()
    await rename
    result = await opening
    assert result.phase is P.ANSWERING
    assert log == ["rename_done", "phase_ANSWERING"]
    assert state.group_registry.find("TeamC") is not None


async def test_open_answering_in_progress_blocks_rename(state, set_question_count):
    set_question_count(3)
    entered, release = asyncio.Event(), asyncio.Event()
    orig_broadcast = state.broadcaster.broadcast

    async def paused_broadcast(notice):
        entered.set()
        await release.wait()
        await orig_broadcast(notice)

    state.broadcaster.broadcast = paused_broadcast
    opening = asyncio.create_task(state.phase_manager.open_answering())
    await entered.wait()
    renaming = asyncio.create_task(state.group_registry.rename_group("Group1", "TeamC"))
    await settle()
    assert not renaming.done()

    release.set()
    await opening
    with pytest.raises(AppError) as exc:
        await renaming
    assert exc.value.code == "PHASE_LOCKED"
    assert state.group_registry.find("TeamC") is None
    assert state.group_registry.find("Group1") is not None


async def test_both_services_use_the_same_activity_lock(state, set_question_count):
    set_question_count(1)
    lock = CountingLock()
    state.activity_lock = lock
    await state.group_registry.add_group("TeamA")
    assert lock.acquired == 1
    await state.phase_manager.open_answering()
    assert lock.acquired == 2
    assert state.activity_lock is lock
