"""WritebackService：把確認結果的勝出答案寫回原 Google 試算表（research R1–R4、R9）。

寫回分三段：
  A（持鎖，短暫）階段、旗標、「沒有要寫的」檢查 → 建立不可變的計畫 → 設「寫回進行中」旗標 → 推送老師；
  B（**不持鎖**）ensure_editable → fetch_snapshot → 版面比對 → 一次批次 write_values；
  C（持鎖，``finally``）記錄結果、清旗標、推送老師。第二段任何例外都會進入第三段，旗標一定被清除。

寫入值以 RAW 原文寫入，**不**經過 CSV 的防注入處理（csv_export.guard_formula）；兩條路徑各自獨立。
所有位置都取自匯入時的辨識結果，不寫死任何儲存格或工作表名稱。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import anyio.to_thread
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

from app.domain.activity import utcnow
from app.domain.export import (
    CellWrite,
    LayoutMismatch,
    WritebackCell,
    WritebackPlan,
    WritebackResult,
    WritebackStatus,
    WriteOutcomeUnknown,
)
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.phase import ActivityPhase
from app.domain.question import GuidedNotesImport
from app.domain.spreadsheet import SpreadsheetRef, SpreadsheetSnapshot
from app.errors import IMPORT_ERROR_TABLE, AppError
from app.services.guided_notes_parser import parse

if TYPE_CHECKING:
    from app.state import AppState

logger = logging.getLogger("app.writeback")

# FAILED 的固定訊息（contracts/http-api.md）；不含金鑰、路徑、試算表 ID 或 Google 原始錯誤
FAILED_MESSAGES: dict[str, str] = {
    "KEY_NOT_CONFIGURED": "尚未設定服務帳戶金鑰，未寫入任何儲存格",
    "SPREADSHEET_NOT_FOUND": "找不到此試算表，未寫入任何儲存格",
    "NO_ACCESS": "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限；未寫入任何儲存格",
    "EDIT_PERMISSION_REQUIRED": "需要編輯權限，請將服務帳戶的權限改為「編輯者」；未寫入任何儲存格",
    "LAYOUT_CHANGED": "試算表版面已改變，未寫入任何儲存格。請恢復版面後再試",
    "SHEETS_UNAVAILABLE": "暫時無法連線到 Google Sheets，未寫入任何儲存格，請稍後再試",
}
INTERNAL_ERROR_MESSAGE = "寫回時發生未預期的錯誤，未確認是否已寫入"
# 計畫讀取失敗（readError）用的訊息：沿用匯入的固定文字，金鑰未設定另寫
READ_ERROR_MESSAGES: dict[str, str] = {
    code.value: message for code, (_, message) in IMPORT_ERROR_TABLE.items()
} | {"KEY_NOT_CONFIGURED": "尚未設定服務帳戶金鑰，無法讀取試算表"}

_EMAIL_CODES = {ImportErrorCode.NO_ACCESS, ImportErrorCode.EDIT_PERMISSION_REQUIRED}


@dataclass(frozen=True)
class ReadError:
    code: str
    message: str


@dataclass(frozen=True)
class PlanOutcome:
    plan: WritebackPlan
    read_error: ReadError | None


@dataclass(frozen=True)
class _Prepared:
    """第一段（持鎖）建立的不可變計畫；第二段只讀它，所以不受之後任何資料變動影響。"""

    ref: SpreadsheetRef
    imported: GuidedNotesImport
    title: str
    cells: tuple[WritebackCell, ...]
    skipped: tuple[str, ...]
    question_count: int

    @property
    def labels(self) -> list[str]:
        return [f"{c.sheet_name}!{c.cell}" for c in self.cells]

    @property
    def writes(self) -> list[CellWrite]:
        # RAW 原文：不加防注入單引號，不經過 guard_formula
        return [CellWrite(c.sheet_name, c.cell, c.answer) for c in self.cells]


def _a1_to_rc(a1: str) -> tuple[int, int]:
    letters, row = coordinate_from_string(a1)
    return row - 1, column_index_from_string(letters) - 1


def _text_at(snapshot: SpreadsheetSnapshot, sheet_name: str, a1: str) -> str | None:
    """目前的顯示文字；工作表不存在回 None，空儲存格回空字串。"""
    for grid in snapshot.sheets:
        if grid.name == sheet_name:
            r, c = _a1_to_rc(a1)
            return grid.text(r, c)
    return None


def verify_layout(imported: GuidedNotesImport, snapshot: SpreadsheetSnapshot) -> list[LayoutMismatch]:
    """以重新讀取的快照重新辨識，與匯入時的題庫逐題比對（research R4）。

    比對：工作表存在、題數與依序的題號文字、題號格位置、作答格數量、每個作答格的位置與題內順序。
    不比對：作答格內容、題目敘述、格式、沒有產生題目的工作表。每題只回報第一個不符的原因。
    """
    names = {grid.name for grid in snapshot.sheets}
    original = imported.questions
    try:
        current = parse(snapshot).questions
    except ImportError:  # 找不到題號等解析失敗：視為全部題目不符
        return [
            LayoutMismatch(q.number, "工作表不存在" if q.sheet_name not in names else "無法辨識題號")
            for q in original
        ]

    reasons: dict[str, str] = {
        q.number: "工作表不存在" for q in original if q.sheet_name not in names
    }
    present = [q for q in original if q.sheet_name in names]
    for index, orig in enumerate(present):
        cur = current[index] if index < len(current) else None
        if cur is None:
            reasons[orig.number] = "題目消失"
        elif orig.number != cur.number:
            reasons[orig.number] = "題號不同"
        elif (orig.sheet_name, orig.number_cell) != (cur.sheet_name, cur.number_cell):
            reasons[orig.number] = "題號位置改變"
        elif len(orig.answer_cells) != len(cur.answer_cells):
            reasons[orig.number] = "作答格數量改變"
        elif [(a.sheet_name, a.cell, a.sub_index) for a in orig.answer_cells] != [
            (a.sheet_name, a.cell, a.sub_index) for a in cur.answer_cells
        ]:
            reasons[orig.number] = "作答格位置改變"

    mismatches = [LayoutMismatch(q.number, reasons[q.number]) for q in original if q.number in reasons]
    mismatches += [LayoutMismatch(cur.number, "多出題目") for cur in current[len(present) :]]
    return mismatches


class WritebackService:
    def __init__(self, state: "AppState"):
        self.state = state

    # ---- 計畫 ----

    def _prepare_locked(self) -> _Prepared:
        """必須在持有 activity_lock 時呼叫：階段檢查，並由確認結果與題庫建立不可變的計畫。"""
        state = self.state
        phase = state.activity.phase
        imported = state.question_bank.current()
        if phase is not ActivityPhase.RESULT_PUBLISHED or imported is None:
            raise AppError.of("RESULT_NOT_PUBLISHED", extra={"phase": phase.name})
        by_number = {q.number: q for q in imported.questions}
        cells: list[WritebackCell] = []
        skipped: list[str] = []
        question_count = 0
        for result in state.result_service.confirmed_results():
            if result.winner_answers is None:  # 無人答對：不寫入
                skipped.append(result.question_number)
                continue
            question = by_number[result.question_number]
            by_sub = {c.sub_index: c for c in question.answer_cells}  # 題內順序對應作答格，不互換
            question_count += 1
            for answer in result.winner_answers:
                target = by_sub[answer.sub_index]
                cells.append(
                    WritebackCell(
                        question_number=result.question_number,
                        cell_index=answer.sub_index,
                        sheet_name=target.sheet_name,
                        cell=target.cell,
                        answer=answer.text,
                        current_text=None,
                    )
                )
        return _Prepared(
            ref=SpreadsheetRef(imported.spreadsheet_id),
            imported=imported,
            title=imported.title,
            cells=tuple(cells),
            skipped=tuple(skipped),
            question_count=question_count,
        )

    async def prepare_plan(self) -> PlanOutcome:
        """短暫持鎖取得計畫，鎖外讀取試算表的目前內容；讀取失敗仍回計畫並附 read_error。"""
        state = self.state
        async with state.activity_lock:
            prepared = self._prepare_locked()
            last_written_at = state.export_state.last_success_at
        read_error: ReadError | None = None
        snapshot: SpreadsheetSnapshot | None = None
        try:
            snapshot = await anyio.to_thread.run_sync(state.import_service.gateway.fetch_snapshot, prepared.ref)
        except ImportError as err:
            read_error = ReadError(err.code.value, READ_ERROR_MESSAGES.get(err.code.value, READ_ERROR_MESSAGES["SHEETS_UNAVAILABLE"]))
        except Exception as exc:  # noqa: BLE001 - 讀取失敗不擋計畫；日誌只記例外類型
            logger.warning("讀取試算表目前內容失敗：%s", type(exc).__name__)
            read_error = ReadError("SHEETS_UNAVAILABLE", READ_ERROR_MESSAGES["SHEETS_UNAVAILABLE"])

        cells = []
        for cell in prepared.cells:
            current = _text_at(snapshot, cell.sheet_name, cell.cell) if snapshot is not None else None
            cells.append(replace(cell, current_text=current or None))  # 空儲存格視為沒有內容
        plan = WritebackPlan(
            spreadsheet_title=prepared.title,
            cells=cells,
            skipped_questions=list(prepared.skipped),
            question_count=prepared.question_count,
            cell_count=len(cells),
            overwrite_count=sum(1 for c in cells if c.current_text),
            last_written_at=last_written_at,
        )
        return PlanOutcome(plan, read_error)

    # ---- 執行（三段）----

    async def execute(self) -> WritebackResult:
        state = self.state
        broadcaster = state.answer_broadcaster

        # A（持鎖）：階段 → 旗標 → 沒有要寫的 → 建立計畫 → 設旗標 → 推送
        async with state.activity_lock:
            prepared = self._prepare_locked()
            if state.export_state.writeback_in_progress:
                raise AppError.of("WRITEBACK_IN_PROGRESS")
            if not prepared.cells:
                raise AppError.of("NOTHING_TO_WRITE")
            state.export_state.writeback_in_progress = True
            await broadcaster.push_views(broadcaster.teachers())

        result: WritebackResult | None = None
        unexpected = False
        try:
            # B（不持鎖）：與 Google 連線
            result = await self._talk_to_google(prepared)
        except Exception as exc:  # noqa: BLE001 - 非預期例外：結果不明，不重讀；日誌只記例外類型
            logger.error("寫回發生未預期的錯誤：%s", type(exc).__name__)
            result = self._internal_error_result(prepared)
            unexpected = True
        finally:
            # C（持鎖）：記錄結果、清旗標、推送。被取消時 result 仍是 None，也一樣清除旗標
            async with state.activity_lock:
                if result is None:
                    result = self._internal_error_result(prepared)
                state.export_state.last_writeback = result
                if result.status is WritebackStatus.SUCCEEDED:
                    state.export_state.last_success_at = result.finished_at
                state.export_state.writeback_in_progress = False
                await broadcaster.push_views(broadcaster.teachers())

        if unexpected:
            raise AppError.of("WRITEBACK_INTERNAL_ERROR")
        return result

    async def _talk_to_google(self, prepared: _Prepared) -> WritebackResult:
        gateway = self.state.import_service.gateway
        ref = prepared.ref
        try:
            await anyio.to_thread.run_sync(gateway.ensure_editable, ref)
            snapshot = await anyio.to_thread.run_sync(gateway.fetch_snapshot, ref)
            mismatches = verify_layout(prepared.imported, snapshot)
            if mismatches:
                return self._failed(prepared, "LAYOUT_CHANGED", mismatches=mismatches)
            # 一次批次寫入全部儲存格（不逐題、不逐格）
            await anyio.to_thread.run_sync(gateway.write_values, ref, prepared.writes)
        except ImportError as err:
            return self._failed_from_import_error(prepared, err)
        except WriteOutcomeUnknown:
            return await self._interrupted(prepared, ref)
        return WritebackResult(
            finished_at=utcnow(),
            status=WritebackStatus.SUCCEEDED,
            question_count=prepared.question_count,
            cell_count=len(prepared.cells),
            written_cells=prepared.labels,
            unwritten_cells=[],
            message=f"已寫回 {prepared.question_count} 題、{len(prepared.cells)} 個儲存格",
        )

    def _failed(
        self,
        prepared: _Prepared,
        code: str,
        *,
        email: str | None = None,
        mismatches: list[LayoutMismatch] | None = None,
    ) -> WritebackResult:
        return WritebackResult(
            finished_at=utcnow(),
            status=WritebackStatus.FAILED,
            question_count=prepared.question_count,
            cell_count=len(prepared.cells),
            written_cells=[],
            unwritten_cells=prepared.labels,
            error_code=code,
            message=FAILED_MESSAGES[code],
            service_account_email=email,
            mismatches=mismatches or [],
        )

    def _failed_from_import_error(self, prepared: _Prepared, err: ImportError) -> WritebackResult:
        code = err.code.value if err.code.value in FAILED_MESSAGES else "SHEETS_UNAVAILABLE"
        email = None
        if err.code in _EMAIL_CODES:
            email = err.extra.get("serviceAccountEmail") or self.state.import_service.gateway.service_account_email()
        return self._failed(prepared, code, email=email)

    async def _interrupted(self, prepared: _Prepared, ref: SpreadsheetRef) -> WritebackResult:
        """結果不明：嘗試重讀一次，逐格比對（目前顯示文字等於答案 → 已確認寫入）；重讀失敗則全部未確認。不自動還原。"""
        gateway = self.state.import_service.gateway
        confirmed: list[str] = []
        try:
            snapshot = await anyio.to_thread.run_sync(gateway.fetch_snapshot, ref)
        except Exception as exc:  # noqa: BLE001 - 重讀失敗：全部列為未確認
            logger.warning("寫入結果不明且重新讀取失敗：%s", type(exc).__name__)
        else:
            confirmed = [
                f"{c.sheet_name}!{c.cell}"
                for c in prepared.cells
                if _text_at(snapshot, c.sheet_name, c.cell) == c.answer
            ]
        unconfirmed = [label for label in prepared.labels if label not in confirmed]
        return WritebackResult(
            finished_at=utcnow(),
            status=WritebackStatus.INTERRUPTED,
            question_count=prepared.question_count,
            cell_count=len(prepared.cells),
            written_cells=confirmed,
            unwritten_cells=unconfirmed,
            error_code="WRITE_INTERRUPTED",
            message=(
                f"寫入過程中斷，無法確認全部完成。已確認寫入 {len(confirmed)} 格、"
                f"未確認 {len(unconfirmed)} 格，請再按一次寫回"
            ),
        )

    def _internal_error_result(self, prepared: _Prepared) -> WritebackResult:
        return WritebackResult(
            finished_at=utcnow(),
            status=WritebackStatus.INTERRUPTED,
            question_count=prepared.question_count,
            cell_count=len(prepared.cells),
            written_cells=[],
            unwritten_cells=prepared.labels,
            error_code="WRITEBACK_INTERNAL_ERROR",
            message=INTERNAL_ERROR_MESSAGE,
        )
