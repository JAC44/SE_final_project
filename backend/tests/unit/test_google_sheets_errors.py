"""GoogleSheetsGateway 的錯誤對應與資料轉換（不連網：以 monkeypatch 替換 service 物件）。"""

import json
import socket

import httplib2
import pytest
from googleapiclient.errors import HttpError

from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import GridRange, SpreadsheetRef
from app.integrations.google_sheets import SPREADSHEET_MIME, GoogleSheetsGateway
from app.integrations.service_account import ServiceAccountConfig

REF = SpreadsheetRef.parse("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc")
EMAIL = "importer@example-project.iam.gserviceaccount.com"
RAW = "GOOGLE-RAW-MESSAGE-SHOULD-NEVER-LEAK"


def http_error(status, google_status=None, reason=None, details_reason=None):
    error = {"code": status, "message": RAW}
    if google_status:
        error["status"] = google_status
    if reason:
        error["errors"] = [{"reason": reason, "message": RAW}]
    if details_reason:
        error["details"] = [{"reason": details_reason}]
    content = json.dumps({"error": error}).encode()
    return HttpError(httplib2.Response({"status": str(status)}), content)


class Request:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def execute(self):
        if self.error is not None:
            raise self.error
        return self.result


class FakeSheetsApi:
    def __init__(self, meta=None, batch=None, error=None):
        self.meta, self.batch, self.error = meta, batch, error
        self.calls = []

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return Request(self.meta, self.error)

    def batchGet(self, **kwargs):
        self.calls.append(("batchGet", kwargs))
        return Request(self.batch)


class FakeDriveApi:
    def __init__(self, info=None, error=None):
        self.info, self.error = info, error
        self.calls = []

    def files(self):
        return self

    def get(self, **kwargs):
        self.calls.append(kwargs)
        return Request(self.info, self.error)


def make_gateway(monkeypatch, sheets=None, drive=None):
    gateway = GoogleSheetsGateway(ServiceAccountConfig(True, email=EMAIL, credentials=object()))
    monkeypatch.setattr(
        gateway, "_build_services", lambda: (sheets or FakeSheetsApi(), drive or FakeDriveApi())
    )
    return gateway


def raised(fn):
    with pytest.raises(ImportError) as exc:
        fn()
    return exc.value


def assert_no_raw_text(err: ImportError):
    assert RAW not in str(err) + repr(err) + json.dumps(err.details, ensure_ascii=False) + json.dumps(
        err.extra, ensure_ascii=False
    )


# ---- 成功：資料轉換 ----


def test_fetch_snapshot_converts_values_and_merges(monkeypatch):
    meta = {
        "spreadsheetId": REF.spreadsheet_id,
        "properties": {"title": "計算機概論基礎 學習單"},
        "sheets": [
            {
                "properties": {"sheetId": 0, "title": "學習單", "index": 0},
                # Sheets API 省略值為 0 的欄位
                "merges": [
                    {"startRowIndex": 4, "endRowIndex": 6, "startColumnIndex": 1, "endColumnIndex": 2},
                    {"endRowIndex": 1, "endColumnIndex": 3},
                ],
            },
            {"properties": {"sheetId": 7, "title": "它的'名稱", "index": 1}},
            {"properties": {"sheetId": 9, "title": "圖表", "index": 2, "sheetType": "OBJECT"}},
        ],
    }
    batch = {"valueRanges": [{"values": [["題號", "作答"], ["1", "（1）"]]}, {}]}
    sheets = FakeSheetsApi(meta, batch)
    snap = make_gateway(monkeypatch, sheets).fetch_snapshot(REF)

    assert snap.spreadsheet_id == REF.spreadsheet_id
    assert snap.title == "計算機概論基礎 學習單"
    assert [(s.name, s.index) for s in snap.sheets] == [("學習單", 0), ("它的'名稱", 1)]
    assert snap.sheets[0].values == [["題號", "作答"], ["1", "（1）"]]
    assert snap.sheets[0].merges == [GridRange(4, 6, 1, 2), GridRange(0, 1, 0, 3)]
    assert snap.sheets[1].values == []  # 空工作表沒有 values 欄位

    (_, get_args), (_, batch_args) = sheets.calls
    assert get_args["spreadsheetId"] == REF.spreadsheet_id
    assert "merges" in get_args["fields"]
    assert batch_args["ranges"] == ["'學習單'", "'它的''名稱'"]  # 單引號包住並跳脫
    assert batch_args["valueRenderOption"] == "FORMATTED_VALUE"
    assert batch_args["majorDimension"] == "ROWS"


def test_ensure_editable_ok(monkeypatch):
    drive = FakeDriveApi({"mimeType": SPREADSHEET_MIME, "capabilities": {"canEdit": True}})
    make_gateway(monkeypatch, drive=drive).ensure_editable(REF)
    assert drive.calls == [
        {
            "fileId": REF.spreadsheet_id,
            "fields": "mimeType,capabilities/canEdit",
            "supportsAllDrives": True,
        }
    ]


def test_unconfigured_gateway_raises_key_not_configured_without_building_services():
    gateway = GoogleSheetsGateway(ServiceAccountConfig(False, problem="未設定環境變數 X"))
    assert gateway.service_account_email() is None
    for call in (gateway.fetch_snapshot, gateway.ensure_editable):
        assert raised(lambda call=call: call(REF)).code is ImportErrorCode.KEY_NOT_CONFIGURED


# ---- Sheets 讀取錯誤 ----

SHEETS_CASES = [
    ("404", http_error(404, "NOT_FOUND"), ImportErrorCode.SPREADSHEET_NOT_FOUND),
    ("403 PERMISSION_DENIED", http_error(403, "PERMISSION_DENIED"), ImportErrorCode.NO_ACCESS),
    (
        "400 FAILED_PRECONDITION",
        http_error(400, "FAILED_PRECONDITION"),
        ImportErrorCode.NOT_A_SPREADSHEET,
    ),
    ("503", http_error(503, "UNAVAILABLE"), ImportErrorCode.SHEETS_UNAVAILABLE),
    ("429", http_error(429, "RESOURCE_EXHAUSTED"), ImportErrorCode.SHEETS_UNAVAILABLE),
    (
        "403 rateLimitExceeded",
        http_error(403, "PERMISSION_DENIED", reason="rateLimitExceeded"),
        ImportErrorCode.SHEETS_UNAVAILABLE,
    ),
    ("401", http_error(401, "UNAUTHENTICATED"), ImportErrorCode.SHEETS_UNAVAILABLE),
    ("socket.timeout", socket.timeout("timed out"), ImportErrorCode.SHEETS_UNAVAILABLE),
    ("TimeoutError", TimeoutError(RAW), ImportErrorCode.SHEETS_UNAVAILABLE),
    (
        "DNS 失敗",
        httplib2.ServerNotFoundError(f"Unable to find {RAW}"),
        ImportErrorCode.SHEETS_UNAVAILABLE,
    ),
    ("連線被拒", ConnectionRefusedError(RAW), ImportErrorCode.SHEETS_UNAVAILABLE),
]


@pytest.mark.parametrize("name, error, code", SHEETS_CASES, ids=[c[0] for c in SHEETS_CASES])
def test_sheets_errors_are_mapped(monkeypatch, name, error, code):
    gateway = make_gateway(monkeypatch, FakeSheetsApi(error=error))
    err = raised(lambda: gateway.fetch_snapshot(REF))
    assert err.code is code
    assert_no_raw_text(err)
    if code is ImportErrorCode.NO_ACCESS:
        assert err.extra == {"serviceAccountEmail": EMAIL}


@pytest.mark.parametrize(
    "error",
    [
        http_error(403, "PERMISSION_DENIED", reason="accessNotConfigured"),
        http_error(403, "PERMISSION_DENIED", details_reason="SERVICE_DISABLED"),
    ],
)
def test_sheets_api_disabled_names_the_api_to_enable(monkeypatch, error):
    err = raised(lambda: make_gateway(monkeypatch, FakeSheetsApi(error=error)).fetch_snapshot(REF))
    assert err.code is ImportErrorCode.SHEETS_UNAVAILABLE
    assert len(err.details) == 1 and "Google Sheets API" in err.details[0]
    assert_no_raw_text(err)


# ---- Drive：編輯權限與檔案類型 ----


def test_drive_cannot_edit(monkeypatch):
    drive = FakeDriveApi({"mimeType": SPREADSHEET_MIME, "capabilities": {"canEdit": False}})
    err = raised(lambda: make_gateway(monkeypatch, drive=drive).ensure_editable(REF))
    assert err.code is ImportErrorCode.EDIT_PERMISSION_REQUIRED
    assert err.extra == {"serviceAccountEmail": EMAIL}


def test_drive_missing_capabilities_is_treated_as_not_editable(monkeypatch):
    drive = FakeDriveApi({"mimeType": SPREADSHEET_MIME})
    err = raised(lambda: make_gateway(monkeypatch, drive=drive).ensure_editable(REF))
    assert err.code is ImportErrorCode.EDIT_PERMISSION_REQUIRED


def test_drive_mime_type_not_a_spreadsheet(monkeypatch):
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    drive = FakeDriveApi({"mimeType": xlsx, "capabilities": {"canEdit": True}})
    err = raised(lambda: make_gateway(monkeypatch, drive=drive).ensure_editable(REF))
    assert err.code is ImportErrorCode.NOT_A_SPREADSHEET


def test_drive_api_disabled_names_drive_api(monkeypatch):
    drive = FakeDriveApi(error=http_error(403, "PERMISSION_DENIED", reason="accessNotConfigured"))
    err = raised(lambda: make_gateway(monkeypatch, drive=drive).ensure_editable(REF))
    assert err.code is ImportErrorCode.SHEETS_UNAVAILABLE
    assert "Google Drive API" in err.details[0]
    assert_no_raw_text(err)


@pytest.mark.parametrize(
    "error",
    [http_error(500), http_error(404, "NOT_FOUND"), http_error(403, "PERMISSION_DENIED"),
     socket.timeout("x"), httplib2.ServerNotFoundError(RAW)],
)
def test_drive_other_failures_are_unavailable(monkeypatch, error):
    err = raised(lambda: make_gateway(monkeypatch, drive=FakeDriveApi(error=error)).ensure_editable(REF))
    assert err.code is ImportErrorCode.SHEETS_UNAVAILABLE
    assert_no_raw_text(err)


def test_unexpected_exceptions_are_not_swallowed(monkeypatch):
    gateway = make_gateway(monkeypatch, FakeSheetsApi(error=RuntimeError("bug")))
    with pytest.raises(RuntimeError):
        gateway.fetch_snapshot(REF)


def test_logs_contain_only_status_and_reason(monkeypatch, caplog):
    caplog.set_level("DEBUG")
    gateway = make_gateway(monkeypatch, FakeSheetsApi(error=http_error(403, "PERMISSION_DENIED")))
    raised(lambda: gateway.fetch_snapshot(REF))
    text = caplog.text
    assert "403" in text
    assert RAW not in text
