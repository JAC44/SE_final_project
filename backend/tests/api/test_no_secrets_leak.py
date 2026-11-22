"""金鑰內容不得出現在任何 HTTP 回應、WebSocket 訊息或日誌（原則 VI、FR-023～FR-025）。

金鑰在測試中動態產生（tests/fakes/service_account_key.py），標記也從該金鑰取得。
"""

import json
import logging
import os
from contextlib import ExitStack

import httplib2
import pytest
from fastapi.testclient import TestClient
from googleapiclient.errors import HttpError

from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import ENV_NAME, ServiceAccountConfig
from app.main import create_app
from tests.api.test_import_errors import CASES, LINK
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, FakeSheetsGateway
from tests.fakes.service_account_key import write_fake_key


@pytest.fixture
def key(tmp_path, monkeypatch):
    fake = write_fake_key(tmp_path)
    monkeypatch.setenv(ENV_NAME, str(fake.path))
    return fake


def assert_clean(key, *texts: str):
    combined = "\n".join(texts)
    for marker in key.markers:
        assert marker not in combined, f"外洩：{marker[:12]}…"


def test_app_with_real_key_never_leaks_through_any_channel(key, caplog):
    caplog.set_level(logging.DEBUG)
    app = create_app()  # 讀取動態假金鑰，建立真實的 GoogleSheetsGateway
    state = app.state.app_state
    assert state.import_service.service_account_info().email == key.email

    seen: list[str] = []
    with TestClient(app) as client:
        teacher = state.session_registry.create_teacher()
        headers = {"Authorization": f"Bearer {teacher.session_id}"}
        with ExitStack() as stack:
            ws = stack.enter_context(client.websocket_connect("/ws"))
            ws.send_json({"type": "auth", "token": teacher.session_id})
            seen.append(json.dumps(ws.receive_json()))

            def post(source=LINK):
                r = client.post("/api/questions/import", json={"source": source}, headers=headers)
                seen.append(f"{r.status_code} {r.text} {dict(r.headers)}")
                return r

            status = client.get("/api/questions/import-status", headers=headers)
            seen.append(status.text)
            assert status.json()["serviceAccount"]["email"] == key.email

            # 真實 gateway 遇到各類 Google 錯誤
            real = state.import_service.gateway
            assert isinstance(real, GoogleSheetsGateway)
            for error in (
                HttpError(httplib2.Response({"status": "403"}), b'{"error": {"status": "PERMISSION_DENIED"}}'),
                HttpError(httplib2.Response({"status": "404"}), b"{}"),
                TimeoutError("timed out"),
            ):
                real._build_services = lambda e=error: (_raiser(e), _raiser(e))
                post()

            # 最壞情況：底層程式庫的例外訊息裡帶著金鑰內容
            real._build_services = lambda: (_raiser(RuntimeError("boom " + key.pem)),) * 2
            r = post()
            assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"

            # 假版 gateway：成功、每一類匯入錯誤、非預期例外
            state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, email=key.email)
            assert post().status_code == 200
            seen.append(json.dumps(ws.receive_json()))  # questions_updated
            for _, build, source, *_ in CASES:
                state.import_service.gateway = build()
                post(source)
            state.import_service.gateway = FakeSheetsGateway.from_xlsx(
                GROUP_SAMPLE, email=key.email, raise_unexpected=True
            )
            assert post().status_code == 500

    assert_clean(key, *seen, caplog.text)


class _raiser:
    """假 service：任何 API 呼叫的 execute() 都拋出指定例外。"""

    def __init__(self, error):
        self._error = error

    def __getattr__(self, _name):
        return lambda *a, **k: self

    def execute(self):
        raise self._error


def test_unexpected_error_logs_only_the_exception_type(key, caplog, state, make_teacher_session, client):
    caplog.set_level(logging.DEBUG)
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE, raise_unexpected=True)
    headers = {"Authorization": f"Bearer {make_teacher_session().session_id}"}
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 500
    assert "RuntimeError" in caplog.text
    assert "fake unexpected failure" not in caplog.text
    assert_clean(key, r.text, caplog.text)


def test_default_test_environment_never_sees_a_real_key():
    # 預設 fixture 會在建立 app 前移除環境變數：測試不可能讀到開發機上的真實金鑰
    assert ENV_NAME not in os.environ
    assert ServiceAccountConfig.from_env().configured is False
    fresh = create_app().state.app_state
    info = fresh.import_service.service_account_info()
    assert info.configured is False and info.email is None
