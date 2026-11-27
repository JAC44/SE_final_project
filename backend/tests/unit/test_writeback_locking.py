"""寫回的三段持鎖（research R1、R9）：Google 期間不持有 activity_lock、旗標必定清除、同時寫回只成功一次、與重新開始互斥。"""

import asyncio
import threading
import time

import pytest

from app.domain.export import WritebackResult, WritebackStatus
from app.errors import AppError
from app.services.csv_export import build_rows
from app.state import AppState
from tests.writeback_helpers import SHEET, cell, layout_gateway, publish_round

pytestmark = pytest.mark.anyio

ALL_CELLS = [f"{SHEET}!{a1}" for a1 in ("C2", "C3", "C5", "C7", "C8")]
INTERNAL_MESSAGE = "寫回時發生未預期的錯誤，未確認是否已寫入"


class Sock:
    def __init__(self):
        self.messages: list[dict] = []

    async def send_json(self, message):
        self.messages.append(message)

    async def close(self, code=1000):
        pass


async def finished():
    state = AppState()
    gateway = layout_gateway()
    await publish_round(state, gateway)
    return state, gateway


async def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "等待逾時"
        await asyncio.sleep(0.01)


async def start_blocked(state, gateway, on):
    """讓假 gateway 在 on 指定的呼叫停住，啟動寫回並等到它真的停在 Google 呼叫裡。"""
    release = threading.Event()
    gateway.write_started.clear()
    gateway.started.clear()
    gateway.block_until(release, on=on)
    task = asyncio.create_task(state.writeback_service.execute())
    flag = gateway.write_started if on == "write_values" else gateway.started
    await wait_until(flag.is_set)
    return task, release


# ------------------------------------------------------------ 三段持鎖：Google 期間不持鎖


@pytest.mark.parametrize("on", ["write_values", "fetch_snapshot"])
async def test_the_lock_is_not_held_while_talking_to_google(on):
    state, gateway = await finished()
    task, release = await start_blocked(state, gateway, on)

    assert state.activity_lock.locked() is False
    assert state.export_state.writeback_in_progress is True

    # 其他動作在 0.5 秒內完成：匯出 CSV 的快照、組別人數推送；重新開始立即被拒絕（不是等待）
    async def export_snapshot():
        async with state.activity_lock:
            return state.result_service.export_snapshot()

    numbers, submissions, decisions = await asyncio.wait_for(export_snapshot(), 0.5)
    assert build_rows(numbers, submissions, decisions)
    await asyncio.wait_for(state.broadcaster.broadcast_group_counts(), 0.5)
    with pytest.raises(AppError) as info:
        await asyncio.wait_for(state.restart_service.restart(), 0.5)
    assert info.value.code == "RESTART_BLOCKED"

    release.set()
    result = await asyncio.wait_for(task, 3)
    assert result.status is WritebackStatus.SUCCEEDED
    assert state.export_state.writeback_in_progress is False


async def test_the_lock_is_held_only_for_the_short_start_and_finish_pushes():
    state, gateway = await finished()
    held: list[bool] = []
    original = state.answer_broadcaster.push_views

    async def spy(targets):
        held.append(state.activity_lock.locked())
        await original(targets)

    state.answer_broadcaster.push_views = spy
    await state.writeback_service.execute()
    assert held == [True, True]  # 開始與結束各推送一次，都在鎖內
    assert state.activity_lock.locked() is False


# ------------------------------------------------------------ 旗標必定清除


@pytest.mark.parametrize("scenario", ["success", "denied", "layout", "interrupted", "unexpected"])
async def test_the_in_progress_flag_is_always_cleared(scenario):
    state, gateway = await finished()
    if scenario == "denied":
        gateway.deny_edit = True
    elif scenario == "layout":
        gateway.insert_rows(SHEET, 1, 1)
    elif scenario == "interrupted":
        gateway.interrupt_before_apply = True
    elif scenario == "unexpected":
        gateway.unexpected_on_write = True

    if scenario == "unexpected":
        with pytest.raises(AppError) as info:
            await state.writeback_service.execute()
        assert info.value.code == "WRITEBACK_INTERNAL_ERROR"
    else:
        result = await state.writeback_service.execute()
        assert isinstance(result, WritebackResult)

    assert state.export_state.writeback_in_progress is False
    assert state.export_state.last_writeback is not None

    if scenario in ("denied", "interrupted", "unexpected"):  # 之後可再次寫回
        gateway.deny_edit = gateway.interrupt_before_apply = gateway.unexpected_on_write = False
        again = await state.writeback_service.execute()
        assert again.status is WritebackStatus.SUCCEEDED
        assert cell(gateway, SHEET, "C8") == "Group1-3-2"


# ------------------------------------------------------------ 非預期例外（WRITEBACK_INTERNAL_ERROR）


async def test_unexpected_exception_in_the_second_phase_becomes_an_unknown_outcome(monkeypatch):
    state, gateway = await finished()
    teacher = state.session_registry.create_teacher()
    sock = Sock()
    state.session_registry.attach_websocket(teacher.session_id, sock)

    def boom(ref, writes):
        raise RuntimeError("SECRET-EXCEPTION-TEXT /secret/key/path.json")

    monkeypatch.setattr(gateway, "write_values", boom)
    with pytest.raises(AppError) as info:
        await state.writeback_service.execute()

    err = info.value
    assert (err.code, err.status, err.message) == ("WRITEBACK_INTERNAL_ERROR", 500, INTERNAL_MESSAGE)
    assert "SECRET" not in err.message and "SECRET" not in str(err.extra)

    last = state.export_state.last_writeback
    assert last.status is WritebackStatus.INTERRUPTED
    assert last.error_code == "WRITEBACK_INTERNAL_ERROR"
    assert last.written_cells == [] and last.unwritten_cells == ALL_CELLS  # 結果不明，不重讀
    assert last.message == INTERNAL_MESSAGE
    assert "SECRET" not in repr(last.to_dict())
    assert state.export_state.writeback_in_progress is False
    assert state.export_state.last_success_at is None

    views = [m["view"] for m in sock.messages if m["type"] == "view_updated"]
    assert views[0]["export"]["writeback"]["inProgress"] is True  # 開始時推送
    assert views[-1]["export"]["writeback"]["inProgress"] is False  # 結束時推送，顯示這個結果
    assert views[-1]["export"]["writeback"]["last"]["errorCode"] == "WRITEBACK_INTERNAL_ERROR"
    assert "SECRET" not in repr(views[-1])


# ------------------------------------------------------------ 兩個分頁同時寫回只成功一次


async def test_a_second_writeback_while_the_first_is_running_is_rejected():
    state, gateway = await finished()
    task, release = await start_blocked(state, gateway, "write_values")
    with pytest.raises(AppError) as info:
        await asyncio.wait_for(state.writeback_service.execute(), 0.5)
    assert info.value.code == "WRITEBACK_IN_PROGRESS"
    assert info.value.status == 409
    assert info.value.message == "已有寫回正在進行，請稍候"
    release.set()
    assert (await asyncio.wait_for(task, 3)).status is WritebackStatus.SUCCEEDED
    assert len(gateway.writes_log) == 1


async def test_two_simultaneous_writebacks_enter_the_second_phase_only_once_20_times():
    for _ in range(20):
        state, gateway = await finished()
        results = await asyncio.gather(
            state.writeback_service.execute(),
            state.writeback_service.execute(),
            return_exceptions=True,
        )
        ok = [r for r in results if isinstance(r, WritebackResult)]
        bad = [r for r in results if isinstance(r, BaseException)]
        assert len(ok) == 1 and len(bad) == 1
        assert isinstance(bad[0], AppError) and bad[0].code == "WRITEBACK_IN_PROGRESS"
        assert len(gateway.writes_log) == 1  # 恰 1 次進入第二段並寫入
        assert state.export_state.writeback_in_progress is False


# ------------------------------------------------------------ 與重新開始互斥


async def test_restart_is_blocked_during_a_writeback_and_allowed_afterwards():
    state, gateway = await finished()
    task, release = await start_blocked(state, gateway, "write_values")
    with pytest.raises(AppError) as info:
        await state.restart_service.restart()
    assert info.value.code == "RESTART_BLOCKED"
    assert state.question_bank.current() is not None  # 沒有清到進行中的寫回所需的資料
    release.set()
    await asyncio.wait_for(task, 3)

    result = await state.restart_service.restart()  # 寫回結束後可以重新開始
    assert result.phase.name == "PREPARING"
    assert state.export_state.last_writeback is None  # 匯出紀錄一併清除


async def test_a_writeback_arriving_after_a_restart_is_rejected():
    state, gateway = await finished()
    await state.restart_service.restart()
    with pytest.raises(AppError) as info:
        await state.writeback_service.execute()
    assert info.value.code == "RESULT_NOT_PUBLISHED"
    assert info.value.extra == {"phase": "PREPARING"}
    assert gateway.writes_log == []
    assert state.export_state.writeback_in_progress is False
