"""每一類匯入錯誤各有固定的 HTTP 狀態、訊息原文與額外欄位；任何失敗題庫都維持原狀。"""

from contextlib import ExitStack

import pytest

from app.domain.import_error import ImportErrorCode
from tests.fakes.fake_sheets_gateway import (
    DEFAULT_EMAIL,
    GROUP_SAMPLE,
    SINGLE_SAMPLE,
    FakeSheetsGateway,
)

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"

NO_QUESTIONS_SHEET = [("學習單", [["隨便寫寫"]], [])]
MISMATCH_SHEET = [
    ("學習單", [["題號", "題目", "作答"], ["1", "a", "(1)"], ["Q1", "b", "(1)"]], []),
]


def gw(**options):
    return FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, **options)


# 名稱, gateway 工廠, source, HTTP 狀態, 訊息原文, 額外欄位
CASES = [
    (
        "INVALID_LINK",
        lambda: gw(),
        "這不是連結",
        422,
        "連結格式不正確，請貼上 Google 試算表的網址或試算表 ID",
        {"acceptableFormats"},
    ),
    (
        "SPREADSHEET_NOT_FOUND",
        lambda: gw(fail_on_fetch=ImportErrorCode.SPREADSHEET_NOT_FOUND),
        LINK,
        404,
        "找不到此試算表，請確認連結是否正確",
        set(),
    ),
    (
        "NOT_A_SPREADSHEET",
        lambda: gw(fail_on_fetch=ImportErrorCode.NOT_A_SPREADSHEET),
        LINK,
        422,
        "此檔案不是 Google 試算表，請在 Google Sheets 中「檔案 → 另存為 Google 試算表」後，"
        "貼上新試算表的連結",
        set(),
    ),
    (
        "NO_ACCESS",
        lambda: gw(fail_on_fetch=ImportErrorCode.NO_ACCESS),
        LINK,
        403,
        "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限",
        {"serviceAccountEmail"},
    ),
    (
        "EDIT_PERMISSION_REQUIRED(can_edit=False)",
        lambda: gw(can_edit=False),
        LINK,
        403,
        "需要編輯權限，請將服務帳戶的權限改為「編輯者」",
        {"serviceAccountEmail"},
    ),
    (
        "EDIT_PERMISSION_REQUIRED(fail_on_edit_check)",
        lambda: gw(fail_on_edit_check=ImportErrorCode.EDIT_PERMISSION_REQUIRED),
        LINK,
        403,
        "需要編輯權限，請將服務帳戶的權限改為「編輯者」",
        {"serviceAccountEmail"},
    ),
    (
        "NO_QUESTIONS_FOUND",
        lambda: FakeSheetsGateway.from_rows("T", NO_QUESTIONS_SHEET),
        LINK,
        422,
        "找不到題號，請確認表單有「題號」與「作答」表頭，或題號欄有 1、Q1、第1題 這類題號",
        set(),
    ),
    (
        "CONTENT_MISMATCH",
        lambda: FakeSheetsGateway.from_rows("T", MISMATCH_SHEET),
        LINK,
        422,
        "表單內容不符，無法匯入",
        {"details"},
    ),
    (
        "SHEETS_UNAVAILABLE",
        lambda: gw(fail_on_fetch=ImportErrorCode.SHEETS_UNAVAILABLE),
        LINK,
        503,
        "暫時無法連線到 Google Sheets，請稍後再試",
        set(),
    ),
]
CODES = {
    "INVALID_LINK",
    "SPREADSHEET_NOT_FOUND",
    "NOT_A_SPREADSHEET",
    "NO_ACCESS",
    "EDIT_PERMISSION_REQUIRED",
    "NO_QUESTIONS_FOUND",
    "CONTENT_MISMATCH",
    "SHEETS_UNAVAILABLE",
}


@pytest.fixture
def headers(make_teacher_session):
    return {"Authorization": f"Bearer {make_teacher_session().session_id}"}


@pytest.fixture
def imported(client, state, headers):
    """先成功匯入單題版（6 題），之後每個失敗都必須讓題庫維持這個狀態。"""
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(SINGLE_SAMPLE)
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 200 and r.json()["questionCount"] == 6
    return r.json()


@pytest.mark.parametrize("name, build, source, status, message, extras", CASES, ids=[c[0] for c in CASES])
def test_each_error_has_fixed_status_message_and_extras(
    client, state, headers, imported, name, build, source, status, message, extras
):
    state.import_service.gateway = build()
    r = client.post("/api/questions/import", json={"source": source}, headers=headers)
    assert r.status_code == status
    error = r.json()["error"]
    assert error["code"] == name.split("(")[0]
    assert error["message"] == message
    assert set(error) - {"code", "message"} == extras
    if "serviceAccountEmail" in extras:
        assert error["serviceAccountEmail"] == DEFAULT_EMAIL
    if name == "INVALID_LINK":
        assert error["acceptableFormats"] and all(isinstance(s, str) for s in error["acceptableFormats"])
    if name == "CONTENT_MISMATCH":
        assert error["details"] == ["學習單!A3：題號 Q1 重複（另見 學習單!A2）"]


@pytest.mark.parametrize("name, build, source, status, message, extras", CASES, ids=[c[0] for c in CASES])
def test_failure_leaves_question_bank_untouched(
    client, state, headers, imported, name, build, source, status, message, extras
):
    before = state.question_bank.current()
    state.import_service.gateway = build()
    client.post("/api/questions/import", json={"source": source}, headers=headers)
    assert state.question_bank.current() is before
    assert state.question_bank.get_question_count() == 6
    assert client.get("/api/questions/import-status", headers=headers).json()["current"] == imported
    assert not state.import_service.import_in_progress


def test_each_error_code_is_distinguishable(client, state, headers, imported):
    seen: dict[str, tuple[int, str]] = {}
    for name, build, source, *_ in CASES:
        state.import_service.gateway = build()
        r = client.post("/api/questions/import", json={"source": source}, headers=headers)
        seen[r.json()["error"]["code"]] = (r.status_code, r.json()["error"]["message"])
    assert set(seen) == CODES
    assert len({message for _, message in seen.values()}) == len(CODES)


def test_failures_send_no_questions_updated(client, state, headers, imported, make_teacher_session):
    teacher = make_teacher_session()
    with ExitStack() as stack:
        ws = stack.enter_context(client.websocket_connect("/ws"))
        ws.send_json({"type": "auth", "token": teacher.session_id})
        ws.receive_json()  # snapshot
        for _, build, source, *_ in CASES:
            state.import_service.gateway = build()
            client.post("/api/questions/import", json={"source": source}, headers=headers)
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_read_failure_never_calls_ensure_editable(client, state, headers):
    for code in (
        ImportErrorCode.SPREADSHEET_NOT_FOUND,
        ImportErrorCode.NO_ACCESS,
        ImportErrorCode.NOT_A_SPREADSHEET,
        ImportErrorCode.SHEETS_UNAVAILABLE,
    ):
        gateway = gw(fail_on_fetch=code)
        state.import_service.gateway = gateway
        client.post("/api/questions/import", json={"source": LINK}, headers=headers)
        assert [c[0] for c in gateway.calls] == ["fetch_snapshot"]


def test_parse_errors_happen_after_google_calls_and_leave_bank_empty(client, state, headers):
    gateway = FakeSheetsGateway.from_rows("T", MISMATCH_SHEET)
    state.import_service.gateway = gateway
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 422
    assert [c[0] for c in gateway.calls] == ["fetch_snapshot", "ensure_editable"]
    assert state.question_bank.get_question_count() == 0
