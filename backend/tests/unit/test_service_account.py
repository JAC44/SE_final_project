"""ServiceAccountConfig.from_env：四種情況與不外洩（原則 VI）。"""

import pytest

from app.integrations.service_account import (
    ENV_NAME,
    PROBLEM_FILE_MISSING,
    PROBLEM_INVALID_KEY,
    PROBLEM_NOT_SET,
    SCOPES,
    ServiceAccountConfig,
)
from tests.fakes.service_account_key import write_fake_key

SENTINEL = "SENTINEL-FILE-CONTENT-DO-NOT-LEAK"


def test_env_not_set():
    config = ServiceAccountConfig.from_env({})
    assert (config.configured, config.email, config.problem) == (False, None, PROBLEM_NOT_SET)
    assert ENV_NAME in config.problem
    assert config.get_credentials() is None


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_env_counts_as_not_set(value):
    assert ServiceAccountConfig.from_env({ENV_NAME: value}).problem == PROBLEM_NOT_SET


def test_file_does_not_exist(tmp_path):
    config = ServiceAccountConfig.from_env({ENV_NAME: str(tmp_path / "missing.json")})
    assert (config.configured, config.email, config.problem) == (False, None, PROBLEM_FILE_MISSING)


def test_path_is_a_directory(tmp_path):
    assert ServiceAccountConfig.from_env({ENV_NAME: str(tmp_path)}).problem == PROBLEM_FILE_MISSING


@pytest.mark.parametrize(
    "content",
    [
        SENTINEL,  # 不是 JSON
        "",  # 空檔
        '{"type": "service_account", "note": "' + SENTINEL + '"}',  # 缺少必要欄位
        '["' + SENTINEL + '"]',  # JSON 但不是物件
    ],
)
def test_invalid_key_file_never_leaks_content(tmp_path, content):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    config = ServiceAccountConfig.from_env({ENV_NAME: str(path)})
    assert (config.configured, config.email, config.problem) == (False, None, PROBLEM_INVALID_KEY)
    assert SENTINEL not in repr(config) + str(config) + (config.problem or "")


def test_valid_key_file_with_garbled_key_body_is_invalid(tmp_path):
    good = write_fake_key(tmp_path)
    path = tmp_path / "garbled.json"
    path.write_text(good.path.read_text(encoding="utf-8").replace(good.pem.splitlines()[1][:8], "XXXXXXXX"))
    config = ServiceAccountConfig.from_env({ENV_NAME: str(path)})
    assert config.configured is False
    assert config.problem == PROBLEM_INVALID_KEY


def test_valid_key_is_configured(tmp_path):
    key = write_fake_key(tmp_path)
    config = ServiceAccountConfig.from_env({ENV_NAME: str(key.path)})
    assert config.configured is True
    assert config.email == key.email
    assert config.problem is None
    credentials = config.get_credentials()
    assert credentials is not None
    assert list(credentials.scopes) == SCOPES


def test_repr_and_str_only_show_configured_and_email(tmp_path):
    key = write_fake_key(tmp_path)
    config = ServiceAccountConfig.from_env({ENV_NAME: str(key.path)})
    expected = f"ServiceAccountConfig(configured=True, email='{key.email}')"
    assert repr(config) == str(config) == f"{config}" == expected
    for text in (repr(config), str(config), f"{config}", f"{[config]}", repr(vars(config)["configured"])):
        for marker in key.markers:
            assert marker not in text


def test_reads_the_process_environment_by_default(tmp_path, monkeypatch):
    key = write_fake_key(tmp_path)
    monkeypatch.setenv(ENV_NAME, str(key.path))
    assert ServiceAccountConfig.from_env().email == key.email
    monkeypatch.delenv(ENV_NAME)
    assert ServiceAccountConfig.from_env().configured is False
