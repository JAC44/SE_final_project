"""系統設定。

注意：示範帳密僅供本機示範使用，不得用於實際環境（constitution 原則 VI）。
"""

# 僅供本機示範使用，不得用於實際環境
DEMO_TEACHER_ACCOUNT = "T001"
DEMO_TEACHER_PASSWORD = "T001"

DEFAULT_GROUP_CODES = [f"Group{i}" for i in range(1, 11)]

PENDING_TIMEOUT_SECONDS = 10
DISCONNECT_GRACE_SECONDS = 10
WS_AUTH_TIMEOUT_SECONDS = 5
MAX_GROUP_CODE_LENGTH = 32
