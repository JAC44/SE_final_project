"""子功能 5 寫回測試共用工具：用 FakeSheetsGateway 完成一場活動並公布，再對假試算表寫回。

只使用 FakeSheetsGateway，不連真實 Google；金鑰與路徑都不出現在這裡。
"""

from __future__ import annotations

from openpyxl.utils.cell import coordinate_from_string, column_index_from_string

from app.domain.spreadsheet import SpreadsheetRef
from app.state import AppState
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"
REF = SpreadsheetRef.parse(LINK)
SHEET = "學習單"


def layout_gateway(**options) -> FakeSheetsGateway:
    """可控版面：題號欄 A、敘述欄 B、作答欄 C（表頭在第 1 列）。

    第 2–3 列：題 1（兩格，A2:A3 合併）；第 4 列空白；第 5 列：題 2；第 6 列空白；第 7–8 列：題 3（兩格，A7:A8 合併）。
    作答格：題 1 → C2、C3；題 2 → C5；題 3 → C7、C8。
    """
    rows = [
        ["題號", "題目", "作答"],
        ["1", "題 1 第一格敘述", "原有內容一"],
        ["", "題 1 第二格敘述", ""],
        [],
        ["2", "題 2 敘述", ""],
        [],
        ["3", "題 3 第一格敘述", ""],
        ["", "題 3 第二格敘述", "原有內容八"],
    ]
    return FakeSheetsGateway.from_rows(
        "測試題庫", [(SHEET, rows, ["A2:A3", "A7:A8"])], **options
    )


def cell(gateway: FakeSheetsGateway, sheet: str, a1: str):
    """假試算表目前的原始儲存格值（不經過 normalize）。"""
    col_letters, row = coordinate_from_string(a1)
    r, c = row - 1, column_index_from_string(col_letters) - 1
    grid = next(s for s in gateway.snapshot.sheets if s.name == sheet)
    if r >= len(grid.values) or c >= len(grid.values[r]):
        return None
    return grid.values[r][c]


async def publish_round(
    state: AppState,
    gateway: FakeSheetsGateway,
    groups: tuple[str, ...] = ("Group1", "Group2"),
    *,
    marker: str = "",
    answers: dict[tuple[str, str], list[str]] | None = None,
    publish: bool = True,
) -> None:
    """匯入 → 開啟搶答 → 各組依序送出所有題目（先送出者順位 1，預設勝出）→ 結束 →（公布）。

    answers：可指定 (組別, 題號) 的答案清單；其餘用 f"{marker}{組別}-{題號}-{格序}"。
    """
    state.import_service.gateway = gateway
    await state.import_service.import_from(LINK)
    await state.phase_manager.open_answering()
    questions = state.question_bank.current().questions
    for group in groups:
        member = state.session_registry.create_student(group)
        for q in questions:
            texts = (answers or {}).get(
                (group, q.number),
                [f"{marker}{group}-{q.number}-{i}" for i in range(1, len(q.answer_cells) + 1)],
            )
            await state.submission_service.submit(member, q.number, texts)
    await state.phase_manager.end_answering()
    if publish:
        await state.phase_manager.publish_result()
