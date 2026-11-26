"""匯入與開啟搶答共用 activity_lock，不會交錯；非準備中一律拒絕匯入。"""

import asyncio
import threading

import anyio
import pytest

from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.phase import ActivityPhase
from app.errors import AppError, import_error_to_app_error
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, SINGLE_SAMPLE, FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"
LOCKED_MESSAGE = "只有在「準備中」才能匯入題目"


async def started(gateway):
    assert await anyio.to_thread.run_sync(gateway.started.wait, 5)


async def test_open_answering_is_not_blocked_by_a_slow_read_and_import_then_fails(
    state, fake_gateway, set_question_count
):
    set_question_count(3)  # 舊題庫已有題目
    old = state.question_bank.current()
    fake_gateway.gate = threading.Event()
    importing = asyncio.create_task(state.import_service.import_from(LINK))
    await started(fake_gateway)

    # 匯入卡在網路讀取：不持鎖，所以開啟搶答立刻完成
    result = await asyncio.wait_for(state.phase_manager.open_answering(), timeout=2)
    assert result.accepted and state.activity.phase is ActivityPhase.ANSWERING

    fake_gateway.gate.set()
    with pytest.raises(ImportError) as exc:
        await importing
    assert exc.value.code is ImportErrorCode.PHASE_LOCKED
    assert state.question_bank.current() is old  # 題庫不變
    assert state.question_bank.get_question_count() == 3
    assert state.import_service.import_in_progress is False


async def test_phase_changes_while_waiting_for_the_lock_blocks_the_replace(state, fake_gateway):
    old_count = state.question_bank.get_question_count()
    await state.activity_lock.acquire()  # 模擬開啟搶答正在持鎖
    try:
        importing = asyncio.create_task(state.import_service.import_from(LINK))
        for _ in range(100):  # 等讀取、編輯權限、解析都完成，卡在取得鎖
            if [c[0] for c in fake_gateway.calls] == ["fetch_snapshot", "ensure_editable"]:
                break
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.1)
        assert not importing.done()  # 與階段切換共用同一把鎖：被擋住
        state.activity.phase = ActivityPhase.ANSWERING  # 持鎖者完成了開啟搶答
    finally:
        state.activity_lock.release()
    with pytest.raises(ImportError) as exc:
        await importing
    assert exc.value.code is ImportErrorCode.PHASE_LOCKED
    assert state.question_bank.get_question_count() == old_count  # 沒有交錯：題庫不變


async def test_import_waits_for_a_held_lock_then_replaces(state):
    await state.activity_lock.acquire()
    importing = asyncio.create_task(state.import_service.import_from(LINK))
    await asyncio.sleep(0.3)
    assert not importing.done()
    assert state.question_bank.get_question_count() == 0
    state.activity_lock.release()
    assert (await asyncio.wait_for(importing, 2)).question_count == 4


async def test_open_answering_uses_the_imported_question_count(state):
    with pytest.raises(AppError) as exc:
        await state.phase_manager.open_answering()
    assert exc.value.code == "NO_QUESTIONS"
    assert state.activity.phase is ActivityPhase.PREPARING

    await state.import_service.import_from(LINK)
    result = await state.phase_manager.open_answering()
    assert result.accepted and result.phase is ActivityPhase.ANSWERING


@pytest.mark.parametrize(
    "phase", [ActivityPhase.ANSWERING, ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED]
)
async def test_import_is_rejected_outside_preparing(state, fake_gateway, phase):
    state.activity.phase = phase
    with pytest.raises(ImportError) as exc:
        await state.import_service.import_from(LINK)
    assert exc.value.code is ImportErrorCode.PHASE_LOCKED
    assert exc.value.extra == {"phase": phase.name}
    app_error = import_error_to_app_error(exc.value)
    assert (app_error.status, app_error.message) == (409, LOCKED_MESSAGE)
    assert fake_gateway.calls == []  # 前置檢查：連 Google 都不會呼叫
    assert state.question_bank.get_question_count() == 0
    assert state.import_service.import_in_progress is False


def test_phase_locked_message_differs_by_context():
    assert AppError.of("PHASE_LOCKED").message == "只有在「準備中」才能修改組別代碼"
    err = import_error_to_app_error(ImportError(ImportErrorCode.PHASE_LOCKED, extra={"phase": "ENDED"}))
    assert err.code == "PHASE_LOCKED" and err.message == LOCKED_MESSAGE


async def test_reimport_replaces_everything_without_leftovers(state):
    first = await state.import_service.import_from(LINK)
    assert [len(q.answer_cells) for q in first.questions] == [2, 2, 1, 1]

    state.import_service.gateway = FakeSheetsGateway.from_xlsx(SINGLE_SAMPLE)
    second = await state.import_service.import_from(LINK)
    expected = {"1": "G5", "2": "G7", "3": "G9", "4": "G11", "5": "G13", "6": "G15"}
    assert state.question_bank.get_question_count() == 6
    assert {q.number: [a.label for a in q.answer_cells] for q in state.question_bank.current().questions} == {
        n: [f"學習單!{c}"] for n, c in expected.items()
    }
    assert second.answer_cell_count == 6
    # 題組版獨有的第二個作答格（題號 1 的 G6、題號 2 的 G9 組合）不殘留
    assert [a.cell for a in state.question_bank.answer_cells_of("1")] == ["G5"]
    assert state.question_bank.summary() == second

    # 反向：單題版 → 題組版
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    await state.import_service.import_from(LINK)
    assert state.question_bank.get_question_count() == 4
    assert state.question_bank.answer_cells_of("5") == []
    assert [a.cell for a in state.question_bank.answer_cells_of("2")] == ["H8", "H9"]  # 由 005 修訂：原為 G8、G9（標號）


async def test_import_service_and_phase_manager_share_the_same_lock(state):
    assert state.import_service.state is state
    assert state.phase_manager.state is state
    assert state.group_registry.state is state
    # 行為驗證：持有 state.activity_lock 時，三者都會被擋住
    async with state.activity_lock:
        blocked = [
            asyncio.create_task(state.import_service.import_from(LINK)),
            asyncio.create_task(state.group_registry.add_group("TeamZ")),
        ]
        await asyncio.sleep(0.3)
        assert [t.done() for t in blocked] == [False, False]
    await asyncio.gather(*blocked)
