"""一場活動的匯出紀錄（data-model「ActivityExportState」）。只存在記憶體，重新開始時清除。"""

from __future__ import annotations

from datetime import datetime

from app.domain.export import WritebackResult


class ActivityExportState:
    """掛在 AppState.export_state。

    ``writeback_in_progress`` 只在持有 ``activity_lock`` 時設定或清除（research R1）；
    ``clear()`` 只在持鎖的重新開始中呼叫，而寫回進行中時重新開始已被拒絕，所以不會清到進行中的寫回。
    """

    def __init__(self) -> None:
        self.csv_exported_at: datetime | None = None  # 本場最後一次匯出 CSV 的時間
        self.writeback_in_progress: bool = False
        self.last_writeback: WritebackResult | None = None  # 本場最後一次寫回結果
        self.last_success_at: datetime | None = None  # 本場最後一次 SUCCEEDED 的時間

    def clear(self) -> None:
        self.csv_exported_at = None
        self.writeback_in_progress = False
        self.last_writeback = None
        self.last_success_at = None
