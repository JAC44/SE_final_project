"""未設定金鑰：匯入明確失敗，其他功能完全不受影響（FR-024）。"""

import pytest
from fastapi.testclient import TestClient

from app.integrations.google_sheets import GoogleSheetsGateway
from app.integrations.service_account import (
    ENV_NAME,
    PROBLEM_FILE_MISSING,
    PROBLEM_INVALID_KEY,
    PROBLEM_NOT_SET,
    ServiceAccountConfig,
)
from app.main import create_app

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"
MESSAGE = "尚未設定服務帳戶金鑰，無法匯入"


def unconfigured_app(monkeypatch, tmp_path, kind):
    if kind == "not_set":
        monkeypatch.delenv(ENV_NAME, raising=False)
        problem = PROBLEM_NOT_SET
    elif kind == "missing":
        monkeypatch.setenv(ENV_NAME, str(tmp_path / "nope.json"))
        problem = PROBLEM_FILE_MISSING
    else:
        bad = tmp_path / "bad.json"
        bad.write_text("not a key", encoding="utf-8")
        monkeypatch.setenv(ENV_NAME, str(bad))
        problem = PROBLEM_INVALID_KEY
    return create_app(), problem  # create_app 以環境變數建立真實 gateway（未設定狀態）


@pytest.fixture(params=["not_set", "missing", "invalid"])
def setup(request, monkeypatch, tmp_path):
    app, problem = unconfigured_app(monkeypatch, tmp_path, request.param)
    with TestClient(app) as client:
        state = app.state.app_state
        teacher = state.session_registry.create_teacher()
        yield client, state, {"Authorization": f"Bearer {teacher.session_id}"}, problem


def test_app_uses_real_gateway_in_unconfigured_state(setup):
    _, state, _, _ = setup
    assert isinstance(state.import_service.gateway, GoogleSheetsGateway)
    assert state.import_service.gateway.service_account_email() is None


def test_import_status_is_200_with_setup_hint_and_reason(setup):
    client, _, headers, problem = setup
    r = client.get("/api/questions/import-status", headers=headers)
    assert r.status_code == 200
    account = r.json()["serviceAccount"]
    assert account["configured"] is False
    assert account["email"] is None
    assert MESSAGE in account["setupHint"]
    assert ENV_NAME in account["setupHint"]
    assert problem in account["setupHint"]
    assert r.json()["current"] is None


def test_import_returns_503_with_setup_hint(setup):
    client, state, headers, problem = setup
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 503
    error = r.json()["error"]
    assert error["code"] == "KEY_NOT_CONFIGURED"
    assert error["message"] == MESSAGE
    assert problem in error["setupHint"]
    assert state.question_bank.get_question_count() == 0
    assert not state.import_service.import_in_progress


def test_key_check_comes_after_phase_check_and_before_link_parsing(setup):
    client, state, headers, _ = setup
    # 連結格式錯誤，但金鑰未設定 → 先回 KEY_NOT_CONFIGURED（檢查順序：金鑰 → 連結）
    r = client.post("/api/questions/import", json={"source": "壞連結"}, headers=headers)
    assert r.json()["error"]["code"] == "KEY_NOT_CONFIGURED"
    # 非準備中 → 先回 PHASE_LOCKED（檢查順序：前置確認準備中 → 金鑰）
    from app.domain.phase import ActivityPhase

    state.activity.phase = ActivityPhase.ANSWERING
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.json()["error"]["code"] == "PHASE_LOCKED"


def test_everything_else_still_works(setup):
    client, state, headers, _ = setup
    login = client.post("/api/auth/teacher/login", json={"account": "T001", "password": "T001"})
    assert login.status_code == 200
    join = client.post("/api/students/join", json={"groupCode": "Group1"})
    assert join.status_code == 200
    assert client.get("/api/groups", headers=headers).status_code == 200
    assert client.post("/api/groups", json={"code": "TeamA"}, headers=headers).status_code == 201
    r = client.post("/api/activity/phase/open-answering", headers=headers)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "NO_QUESTIONS")


def test_startup_logs_only_the_problem_category(monkeypatch, tmp_path, caplog):
    bad = tmp_path / "bad.json"
    bad.write_text("SENTINEL-CONTENT", encoding="utf-8")
    monkeypatch.setenv(ENV_NAME, str(bad))
    caplog.set_level("DEBUG")
    create_app()
    assert PROBLEM_INVALID_KEY in caplog.text
    assert "SENTINEL-CONTENT" not in caplog.text
    assert str(bad) not in caplog.text


def test_configured_startup_logs_no_warning(monkeypatch, tmp_path, caplog):
    from tests.fakes.service_account_key import write_fake_key

    key = write_fake_key(tmp_path)
    monkeypatch.setenv(ENV_NAME, str(key.path))
    caplog.set_level("DEBUG")
    create_app()
    assert "未設定" not in caplog.text
    for marker in key.markers:
        assert marker not in caplog.text


def test_config_object_for_unset_env_has_the_reason():
    assert ServiceAccountConfig.from_env({}).problem == PROBLEM_NOT_SET
