"""系統設定。

注意：示範帳密僅供本機示範使用，不得用於實際環境（constitution 原則 VI）。
"""

import os

# 僅供本機示範使用，不得用於實際環境
DEMO_TEACHER_ACCOUNT = "T001"
DEMO_TEACHER_PASSWORD = "T001"

DEFAULT_GROUP_CODES = [f"Group{i}" for i in range(1, 11)]

PENDING_TIMEOUT_SECONDS = 10
DISCONNECT_GRACE_SECONDS = 10
WS_AUTH_TIMEOUT_SECONDS = 5
MAX_GROUP_CODE_LENGTH = 32


def read_dev_question_count(env=None) -> int | None:
    """讀取 VIBE_DEV_QUESTION_COUNT；未設定為 None，非整數時啟動失敗。

    僅供子功能 1 的人工驗證使用，子功能 2 完成後移除。
    """
    env = os.environ if env is None else env
    raw = env.get("VIBE_DEV_QUESTION_COUNT")
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError(
            f"環境變數 VIBE_DEV_QUESTION_COUNT 必須是整數，目前為 {raw!r}"
        ) from None


VIBE_DEV_QUESTION_COUNT = read_dev_question_count()
