"""子功能 3＋4 測試共用的小工具：建立題庫、取得老師／學生連線、快速轉換階段。

題庫一律經由真實解析器（parse）產生，不手寫領域物件，因此與匯入後的題庫相同。
"""

from __future__ import annotations

import threading
from pathlib import Path

from app.domain.activity import utcnow
from app.domain.phase import ActivityPhase
from app.domain.question import GuidedNotesImport
from app.services.guided_notes_parser import parse
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

# 題庫格式：[(題號顯示寫法, [每個作答格的敘述, ...]), ...]
QuestionSpec = list[tuple[str, list[str]]]


def import_from_gateway(state, gateway: FakeSheetsGateway) -> GuidedNotesImport:
    """與匯入服務相同：解析快照後整批取代題庫（測試不經 HTTP，不推送）。"""
    result = parse(gateway.snapshot)
    imported = GuidedNotesImport(
        spreadsheet_id="fake-spreadsheet-id",
        title=gateway.snapshot.title,
        questions=result.questions,
        layouts=result.layouts,
        imported_at=utcnow(),
    )
    state.question_bank.replace(imported)
    return imported


def import_sample(state, path: Path) -> GuidedNotesImport:
    return import_from_gateway(state, FakeSheetsGateway.from_xlsx(path))


def rows_gateway(questions: QuestionSpec) -> FakeSheetsGateway:
    """題號欄 A、敘述欄 B、作答欄 C；每個作答格佔一列，多格題的題號儲存格縱向合併。"""
    rows: list[list] = [["題號", "題目", "作答"]]
    merges: list[str] = []
    for number, descriptions in questions:
        first = len(rows) + 1  # A1 列號
        for index, description in enumerate(descriptions):
            rows.append([number if index == 0 else "", description, ""])
        if len(descriptions) > 1:
            merges.append(f"A{first}:A{first + len(descriptions) - 1}")
    return FakeSheetsGateway.from_rows("測試題庫", [("學習單", rows, merges)])


def import_rows(state, questions: QuestionSpec) -> GuidedNotesImport:
    return import_from_gateway(state, rows_gateway(questions))


def numbered_questions(count: int, description: str = "") -> QuestionSpec:
    """count 題，題號 "1".."count"，每題 1 格。"""
    return [(str(i), [description or f"第 {i} 題的敘述"]) for i in range(1, count + 1)]


def set_phase(state, phase: ActivityPhase) -> None:
    """直接設定階段（單元測試用）；需要預設判定等轉換掛鉤時改用 phase_manager。"""
    state.activity.phase = phase


def bearer(session) -> dict[str, str]:
    return {"Authorization": f"Bearer {session.session_id}"}


def recv(ws, timeout: float = 3.0) -> dict:
    """WebSocketTestSession.receive_json 沒有逾時：訊息沒到就永遠卡住。

    這裡改在執行緒中等待，逾時時以斷言失敗，讓「尚未實作」的紅燈是明確的失敗而不是卡死。
    """
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = ws.receive_json()
        except BaseException as exc:  # noqa: BLE001 - 原樣轉交給測試執行緒
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise AssertionError(f"{timeout} 秒內沒有收到 WebSocket 訊息")
    if "error" in box:
        raise box["error"]
    return box["value"]
