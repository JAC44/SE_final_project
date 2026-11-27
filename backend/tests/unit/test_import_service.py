"""GuidedNotesImportService 成功路徑：整批取代、鎖、廣播時機。"""

import asyncio
import threading

import anyio

from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, SINGLE_SAMPLE, FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"


async def test_success_replaces_question_bank_and_returns_summary(state):
    summary = await state.import_service.import_from(LINK)
    assert summary.question_count == 4
    assert summary.answer_cell_count == 6
    assert [q.number for q in summary.questions] == ["1", "2", "3", "4"]
    assert state.question_bank.get_question_count() == 4
    assert state.question_bank.summary() == summary
    assert state.question_bank.current().spreadsheet_id == (
        "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc"
    )
    assert [c.cell for c in state.question_bank.answer_cells_of("2")] == ["H8", "H9"]  # 由 005 修訂：原為 G8、G9（標號）


async def test_reimport_replaces_everything(state, fake_gateway):
    await state.import_service.import_from(LINK)
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(SINGLE_SAMPLE)
    summary = await state.import_service.import_from(LINK)
    assert summary.question_count == 6
    assert state.question_bank.get_question_count() == 6
    assert state.question_bank.answer_cells_of("4") != []
    assert [q.number for q in state.question_bank.current().questions] == list("123456")


async def test_replace_happens_while_holding_activity_lock(state):
    seen: list[bool] = []
    original = state.question_bank.replace

    def spy(imp):
        seen.append(state.activity_lock.locked())
        original(imp)

    state.question_bank.replace = spy
    await state.import_service.import_from(LINK)
    assert seen == [True]


async def test_lock_is_not_held_while_reading_spreadsheet(state, fake_gateway):
    fake_gateway.gate = threading.Event()
    task = asyncio.create_task(state.import_service.import_from(LINK))
    # 等到假版 gateway 的讀取真的開始（在執行緒中）
    assert await anyio.to_thread.run_sync(fake_gateway.started.wait, 5)
    assert state.import_service.import_in_progress
    assert not state.activity_lock.locked()
    # 讀取期間事件迴圈沒有被阻塞：可以正常取得、釋放鎖
    async with state.activity_lock:
        pass
    fake_gateway.gate.set()
    summary = await task
    assert summary.question_count == 4


async def test_broadcast_happens_after_lock_is_released(state):
    seen: list[bool] = []

    async def spy(summary):
        seen.append(state.activity_lock.locked())

    state.broadcaster.broadcast_questions_updated = spy
    await state.import_service.import_from(LINK)
    assert seen == [False]
