"""服務帳戶憑證載入（research R5、原則 VI）。

金鑰檔路徑來自環境變數 GOOGLE_APPLICATION_CREDENTIALS。任何失敗只記錄「原因類別」，
絕不把檔案內容、路徑內容或底層例外訊息帶進 problem、repr 或日誌。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

ENV_NAME = "GOOGLE_APPLICATION_CREDENTIALS"
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]

PROBLEM_NOT_SET = f"未設定環境變數 {ENV_NAME}"
PROBLEM_FILE_MISSING = "金鑰檔不存在"
PROBLEM_INVALID_KEY = "不是有效的服務帳戶金鑰"


class ServiceAccountConfig:
    def __init__(
        self,
        configured: bool,
        email: str | None = None,
        problem: str | None = None,
        credentials: Any = None,
    ):
        self.configured = configured
        self.email = email
        self.problem = problem
        self._credentials = credentials  # 私有：不序列化、不記錄、不出現在任何回應

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ServiceAccountConfig":
        env = os.environ if env is None else env
        path = (env.get(ENV_NAME) or "").strip()
        if not path:
            return cls(False, problem=PROBLEM_NOT_SET)
        if not os.path.isfile(path):
            return cls(False, problem=PROBLEM_FILE_MISSING)
        try:
            from google.oauth2 import service_account

            credentials = service_account.Credentials.from_service_account_file(path, scopes=SCOPES)
            email = credentials.service_account_email
        except Exception:  # noqa: BLE001 - 任何例外都不得把檔案內容帶進訊息
            return cls(False, problem=PROBLEM_INVALID_KEY)
        if not email:
            return cls(False, problem=PROBLEM_INVALID_KEY)
        return cls(True, email=email, credentials=credentials)

    def get_credentials(self) -> Any:
        """只給 GoogleSheetsGateway 使用；未設定時為 None。"""
        return self._credentials

    def __repr__(self) -> str:
        return f"ServiceAccountConfig(configured={self.configured!r}, email={self.email!r})"
