"""Google 授權範圍（FR-020、原則 VI）：寫回需要試算表的讀寫範圍，不能是唯讀。

檢查一律以「清單元素」判斷，不用子字串：唯讀範圍 ``…/spreadsheets.readonly`` 也包含 ``…/spreadsheets`` 這段字串。
測試中不出現真實金鑰或真實路徑：假金鑰由 tests/fakes/service_account_key.py 在 tmp_path 動態產生。
"""

from types import SimpleNamespace

import pytest
from google.oauth2 import service_account as google_service_account

from app.integrations import service_account
from app.integrations.service_account import ENV_NAME, ServiceAccountConfig
from tests.fakes.service_account_key import write_fake_key

WRITE_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.metadata.readonly"
READONLY_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    DRIVE_SCOPE,
]


def assert_has_write_scope(scopes) -> None:
    """scopes 必須是清單，含試算表讀寫範圍（元素完全相等），且沒有任何試算表的唯讀範圍。"""
    assert isinstance(scopes, list)
    assert WRITE_SCOPE in scopes  # 清單元素比對（不先 join 成字串）
    assert not any(s.endswith(".readonly") for s in scopes if "spreadsheets" in s)


# ------------------------------------------------------------ 模組常數 SCOPES


def test_scopes_list_has_the_read_write_spreadsheet_scope_as_an_element():
    assert_has_write_scope(service_account.SCOPES)


def test_scopes_are_exactly_the_documented_two():
    assert service_account.SCOPES == [WRITE_SCOPE, DRIVE_SCOPE]


def test_readonly_scope_contains_the_write_scope_as_a_substring_but_not_as_an_element():
    # 這就是不能用子字串比對的原因
    assert WRITE_SCOPE in "".join(READONLY_SCOPES)
    assert WRITE_SCOPE not in READONLY_SCOPES


# ------------------------------------------------------------ 實際傳給 Google 憑證載入的參數值


@pytest.fixture
def captured_scopes(monkeypatch, tmp_path):
    """攔截 Credentials.from_service_account_file，記錄呼叫時傳入的 scopes 參數值。"""
    fake = write_fake_key(tmp_path)
    monkeypatch.setenv(ENV_NAME, str(fake.path))
    calls: list[dict] = []

    def intercept(path, **kwargs):
        calls.append({"path": path, **kwargs})
        return SimpleNamespace(service_account_email=fake.email)

    monkeypatch.setattr(
        google_service_account.Credentials, "from_service_account_file", staticmethod(intercept)
    )
    return calls


def test_from_env_passes_the_write_scope_value_to_the_credentials_loader(captured_scopes):
    config = ServiceAccountConfig.from_env()
    assert config.configured is True
    assert len(captured_scopes) == 1
    assert_has_write_scope(captured_scopes[0]["scopes"])


def test_from_env_passes_the_scope_values_not_just_the_same_object(captured_scopes):
    ServiceAccountConfig.from_env()
    passed = captured_scopes[0]["scopes"]
    assert passed == [WRITE_SCOPE, DRIVE_SCOPE]  # 值相等，不依賴與 SCOPES 是同一個物件
    assert WRITE_SCOPE in passed


# ------------------------------------------------------------ 反向測試：證明測得到


def test_reverse_check_function_rejects_readonly_scopes():
    with pytest.raises(AssertionError):
        assert_has_write_scope(READONLY_SCOPES)


def test_reverse_check_function_rejects_a_mix_with_a_readonly_spreadsheet_scope():
    with pytest.raises(AssertionError):
        assert_has_write_scope([WRITE_SCOPE, "https://www.googleapis.com/auth/spreadsheets.readonly"])


def test_reverse_module_constant_swapped_to_readonly_is_detected(monkeypatch):
    monkeypatch.setattr(service_account, "SCOPES", list(READONLY_SCOPES))
    with pytest.raises(AssertionError):
        assert_has_write_scope(service_account.SCOPES)


def test_reverse_passed_value_swapped_to_readonly_is_detected(monkeypatch, captured_scopes):
    monkeypatch.setattr(service_account, "SCOPES", list(READONLY_SCOPES))
    ServiceAccountConfig.from_env()
    with pytest.raises(AssertionError):
        assert_has_write_scope(captured_scopes[0]["scopes"])
