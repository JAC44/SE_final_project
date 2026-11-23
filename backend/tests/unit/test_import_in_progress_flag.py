"""「匯入進行中」旗標：任何結束情況都必須解除，且同時只允許一個匯入。"""

import asyncio
import threading

import anyio
import httpx
import pytest

from app.domain.import_error import ImportError, ImportErrorCode
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, SINGLE_SAMPLE, FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"

def gateway_for(kind):
    return {
        "success": lambda: FakeSheetsGateway.from_xlsx(GROUP_SAMPLE),
        "expected_error": lambda: FakeSheetsGateway.from_rows("T", [("S", [["沒有題號"]], [])]),
        "unexpected_error": lambda: FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, raise_unexpected=True),
    }[kind]()


@pytest.mark.parametrize("kind", ["success", "expected_error", "unexpected_error"])
async def test_flag_is_cleared_after_every_kind_of_ending(state, kind):
    service = state.import_service
    service.gateway = gateway_for(kind)
    outcome = {"success": None, "expected_error": ImportError, "unexpected_error": RuntimeError}[kind]
    if outcome is None:
        await service.import_from(LINK)
    else:
        with pytest.raises(outcome) as exc:
            await service.import_from(LINK)
        if kind == "expected_error":
            assert exc.value.code is ImportErrorCode.NO_QUESTIONS_FOUND
    assert service.import_in_progress is False

    # 立刻再匯入一次：不得得到 IMPORT_IN_PROGRESS
    service.gateway = FakeSheetsGateway.from_xlsx(SINGLE_SAMPLE)
    summary = await service.import_from(LINK)
    assert summary.question_count == 6


async def test_flag_is_cleared_when_the_import_is_cancelled(state, fake_gateway):
    fake_gateway.gate = threading.Event()
    task = asyncio.create_task(state.import_service.import_from(LINK))
    assert await anyio.to_thread.run_sync(fake_gateway.started.wait, 5)
    assert state.import_service.import_in_progress
    task.cancel()
    fake_gateway.gate.set()  # 放行執行緒中的讀取，取消才能完成
    with pytest.raises(asyncio.CancelledError):
        await task
    assert state.import_service.import_in_progress is False
    assert state.question_bank.get_question_count() == 0
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    assert (await state.import_service.import_from(LINK)).question_count == 4


async def test_second_import_is_rejected_immediately_while_first_is_reading(state, fake_gateway):
    fake_gateway.gate = threading.Event()
    first = asyncio.create_task(state.import_service.import_from(LINK))
    assert await anyio.to_thread.run_sync(fake_gateway.started.wait, 5)

    with pytest.raises(ImportError) as exc:
        await asyncio.wait_for(state.import_service.import_from(LINK), timeout=1)
    assert exc.value.code is ImportErrorCode.IMPORT_IN_PROGRESS
    # 被拒絕的匯入沒有碰 gateway，也沒有解除第一個匯入的旗標
    assert [c[0] for c in fake_gateway.calls] == ["fetch_snapshot"]
    assert state.import_service.import_in_progress is True

    fake_gateway.gate.set()
    summary = await first
    assert summary.question_count == 4
    assert state.question_bank.summary() == summary  # 題庫只反映第一次的結果
    assert state.import_service.import_in_progress is False


async def test_second_teacher_tab_via_api_gets_409_while_first_is_reading(
    app, state, fake_gateway, make_teacher_session
):
    fake_gateway.gate = threading.Event()
    t1, t2 = make_teacher_session(), make_teacher_session()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:

        def post(teacher):
            return http.post(
                "/api/questions/import",
                json={"source": LINK},
                headers={"Authorization": f"Bearer {teacher.session_id}"},
            )

        first = asyncio.create_task(post(t1))
        assert await anyio.to_thread.run_sync(fake_gateway.started.wait, 5)

        second = await asyncio.wait_for(post(t2), timeout=2)
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "IMPORT_IN_PROGRESS"
        assert second.json()["error"]["message"] == "已有匯入正在進行，請稍候"

        status = await http.get(
            "/api/questions/import-status", headers={"Authorization": f"Bearer {t2.session_id}"}
        )
        assert status.json()["importInProgress"] is True

        fake_gateway.gate.set()
        done = await first
        assert done.status_code == 200 and done.json()["questionCount"] == 4
        assert state.question_bank.get_question_count() == 4
        assert len(fake_gateway.calls) == 2  # fetch_snapshot + ensure_editable，全部來自第一次

        # 之後 T2 再匯入可正常執行
        fake_gateway.gate = None
        again = await post(t2)
        assert again.status_code == 200


def test_unexpected_error_via_api_is_500_and_flag_is_cleared(client, state, make_teacher_session):
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, raise_unexpected=True)
    headers = {"Authorization": f"Bearer {make_teacher_session().session_id}"}
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 500
    assert r.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "匯入時發生未預期的錯誤，請稍後再試"}
    }
    assert state.import_service.import_in_progress is False
    assert client.get("/api/questions/import-status", headers=headers).json()["importInProgress"] is False

    state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    assert client.post("/api/questions/import", json={"source": LINK}, headers=headers).status_code == 200
