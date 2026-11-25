"""GoogleSheetsGateway.write_values（contracts/sheets-gateway-write.md）：不連網，以假的 service 物件攔截呼叫。"""

import json
import logging
import socket

import google.auth.exceptions
import httplib2
import pytest
from googleapiclient.errors import HttpError

from app.domain.export import CellWrite, WriteOutcomeUnknown
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import SpreadsheetRef
from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import ServiceAccountConfig

REF = SpreadsheetRef.parse("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc")
EMAIL = "importer@example-project.iam.gserviceaccount.com"
RAW = "GOOGLE-RAW-MESSAGE-SHOULD-NEVER-LEAK"
SECRET_TEXT = "SECRET-ANSWER-TEXT-SHOULD-NEVER-BE-LOGGED"


def http_error(status, google_status=None, reason=None):
    error = {"code": status, "message": RAW}
    if google_status:
        error["status"] = google_status
    if reason:
        error["errors"] = [{"reason": reason, "message": RAW}]
    content = json.dumps({"error": error}).encode()
    return HttpError(httplib2.Response({"status": str(status)}), content)


class Request:
    def __init__(self, error=None):
        self.error = error

    def execute(self):
        if self.error is not None:
            raise self.error
        return {"totalUpdatedCells": 0}


class FakeSheetsApi:
    """記錄 spreadsheets().values().batchUpdate(...) 的每一次呼叫。"""

    def __init__(self, error=None):
        self.error = error
        self.batch_updates: list[dict] = []
        self.other_calls: list[str] = []

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def batchUpdate(self, **kwargs):
        self.batch_updates.append(kwargs)
        return Request(self.error)

    def update(self, **kwargs):  # 不應該被呼叫：逐格寫入
        self.other_calls.append("update")
        return Request(self.error)

    def get(self, **kwargs):
        self.other_calls.append("get")
        return Request()


def make_gateway(monkeypatch, sheets=None, configured=True):
    config = ServiceAccountConfig(True, email=EMAIL, credentials=object()) if configured else ServiceAccountConfig(False, problem="x")
    gateway = GoogleSheetsGateway(config)
    api = sheets or FakeSheetsApi()
    monkeypatch.setattr(gateway, "_build_services", lambda: (api, object()))
    return gateway, api


WRITES = [CellWrite("學習單", "G5", "CPU"), CellWrite("學習單", "G6", "作業系統"), CellWrite("練習", "E3", "x")]


# ------------------------------------------------------------ 請求內容


def test_all_cells_go_in_one_batch_update_with_raw_input(monkeypatch):
    gateway, api = make_gateway(monkeypatch)
    gateway.write_values(REF, WRITES)

    assert len(api.batch_updates) == 1  # 一次請求，不逐格
    assert api.other_calls == []
    call = api.batch_updates[0]
    assert call["spreadsheetId"] == REF.spreadsheet_id
    body = call["body"]
    assert body["valueInputOption"] == "RAW"
    assert body["data"] == [
        {"range": "'學習單'!G5", "values": [["CPU"]]},
        {"range": "'學習單'!G6", "values": [["作業系統"]]},
        {"range": "'練習'!E3", "values": [["x"]]},
    ]


def test_single_quotes_in_the_sheet_name_are_doubled(monkeypatch):
    gateway, api = make_gateway(monkeypatch)
    gateway.write_values(REF, [CellWrite("it's a sheet", "A1", "x")])
    assert api.batch_updates[0]["body"]["data"][0]["range"] == "'it''s a sheet'!A1"


@pytest.mark.parametrize("text", ["=SUM(A1:A3)", "001", "1/2", "TRUE", "3.0", "第一行\n第二行", "'已經有單引號"])
def test_values_are_sent_verbatim_without_any_quote_handling(monkeypatch, text):
    gateway, api = make_gateway(monkeypatch)
    gateway.write_values(REF, [CellWrite("學習單", "G5", text)])
    assert api.batch_updates[0]["body"]["data"][0]["values"] == [[text]]  # 不加防注入單引號


# ------------------------------------------------------------ HTTP 錯誤回應 → 未寫入任何儲存格


def raises_code(monkeypatch, error):
    gateway, api = make_gateway(monkeypatch, FakeSheetsApi(error))
    with pytest.raises(ImportError) as info:
        gateway.write_values(REF, WRITES)
    assert RAW not in str(info.value) and RAW not in repr(info.value)  # 不轉傳 Google 原始訊息
    return info.value


def test_404_is_spreadsheet_not_found(monkeypatch):
    assert raises_code(monkeypatch, http_error(404)).code is ImportErrorCode.SPREADSHEET_NOT_FOUND


def test_403_permission_denied_while_the_file_was_readable_means_edit_permission_required(monkeypatch):
    err = raises_code(monkeypatch, http_error(403, google_status="PERMISSION_DENIED"))
    assert err.code is ImportErrorCode.EDIT_PERMISSION_REQUIRED
    assert err.extra == {"serviceAccountEmail": EMAIL}


def test_other_403_means_no_access(monkeypatch):
    err = raises_code(monkeypatch, http_error(403))
    assert err.code is ImportErrorCode.NO_ACCESS
    assert err.extra == {"serviceAccountEmail": EMAIL}


@pytest.mark.parametrize(
    "error",
    [
        http_error(429),
        http_error(403, reason="rateLimitExceeded"),
        http_error(500),
        http_error(503),
        http_error(400),
        http_error(403, google_status="PERMISSION_DENIED", reason="accessNotConfigured"),
    ],
)
def test_rate_limit_server_and_other_errors_are_unavailable(monkeypatch, error):
    assert raises_code(monkeypatch, error).code is ImportErrorCode.SHEETS_UNAVAILABLE


# ------------------------------------------------------------ 連線類例外 → 結果不明


@pytest.mark.parametrize(
    "error",
    [
        socket.timeout("timed out"),
        TimeoutError("timed out"),
        ConnectionResetError("reset"),
        OSError("network down"),
        httplib2.ServerNotFoundError("dns"),
        google.auth.exceptions.TransportError("token refresh failed"),
    ],
)
def test_connection_level_errors_become_write_outcome_unknown(monkeypatch, error):
    gateway, api = make_gateway(monkeypatch, FakeSheetsApi(error))
    with pytest.raises(WriteOutcomeUnknown):
        gateway.write_values(REF, WRITES)
    assert len(api.batch_updates) == 1  # 請求已送出（可能已送達），不自動重試


# ------------------------------------------------------------ 金鑰未設定、日誌


def test_key_not_configured_sends_no_request(monkeypatch):
    gateway, api = make_gateway(monkeypatch, configured=False)
    with pytest.raises(ImportError) as info:
        gateway.write_values(REF, WRITES)
    assert info.value.code is ImportErrorCode.KEY_NOT_CONFIGURED
    assert api.batch_updates == []


def test_logs_contain_status_and_reason_but_never_the_written_content(monkeypatch, caplog):
    gateway, api = make_gateway(monkeypatch, FakeSheetsApi(http_error(403, google_status="PERMISSION_DENIED")))
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(ImportError):
            gateway.write_values(REF, [CellWrite("學習單", "G5", SECRET_TEXT)])
    assert "403" in caplog.text  # 只記 HTTP 狀態與 reason
    for forbidden in (SECRET_TEXT, RAW, EMAIL, "private_key", REF.spreadsheet_id):
        assert forbidden not in caplog.text


def test_unavailable_log_for_connection_errors_has_only_the_exception_type(monkeypatch, caplog):
    gateway, api = make_gateway(monkeypatch, FakeSheetsApi(OSError(SECRET_TEXT)))
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(WriteOutcomeUnknown):
            gateway.write_values(REF, [CellWrite("學習單", "G5", SECRET_TEXT)])
    assert SECRET_TEXT not in caplog.text
    assert "OSError" in caplog.text
