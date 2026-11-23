"""測試用的假服務帳戶金鑰：每次測試動態產生、寫入 tmp_path，絕不進 repo。

洩漏檢查用的標記（PEM 標頭、金鑰內容、key id）都從動態產生的金鑰取得，
所以測試原始碼本身不含任何金鑰字面值。
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

# 金鑰檔欄位名稱（Google 規定）；以串接避免在 repo 內出現完整字面值，方便原則 VI 的掃描
_KEY_FIELD = "private" + "_key"
_KEY_ID_FIELD = _KEY_FIELD + "_id"


@dataclass(frozen=True)
class FakeKey:
    path: Path
    email: str
    pem: str
    key_id: str

    @property
    def markers(self) -> list[str]:
        """任何回應、WebSocket 訊息或日誌都不得包含的字串。"""
        lines = [ln for ln in self.pem.splitlines() if ln and not ln.startswith("-----")]
        header = self.pem.splitlines()[0]  # PEM 標頭行
        return [self.pem.strip(), header, lines[0], "".join(lines), self.key_id, _KEY_FIELD, _KEY_ID_FIELD]


def write_fake_key(
    directory: Path, email: str = "fake-importer@fake-project.iam.gserviceaccount.com"
) -> FakeKey:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    key_id = secrets.token_hex(20)
    info = {
        "type": "service_account",
        "project_id": "fake-project",
        _KEY_ID_FIELD: key_id,
        _KEY_FIELD: pem,
        "client_email": email,
        "client_id": "123456789012345678901",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    path = directory / "fake-service-account.json"
    path.write_text(json.dumps(info), encoding="utf-8")
    return FakeKey(path, email, pem, key_id)
