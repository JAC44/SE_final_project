"""效能（SC-008）：100 題含敘述的表單，讀取快照＋解析＋摘要 < 2 秒（其餘預算留給真實 Google 與網路）。"""

import time

from app.domain.question import GuidedNotesImport
from app.domain.spreadsheet import SpreadsheetRef
from app.services.guided_notes_parser import parse
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

REF = SpreadsheetRef.parse("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc")
BUDGET_SECONDS = 2.0


def build_rows():
    """100 題；每題 1 個作答格、敘述約 100 字；其中 10 題作答格縱向合併兩列、兩列都有敘述。"""
    rows = [["題號", "題目", "作答"]]
    merges = []
    for n in range(1, 101):
        text = f"第 {n} 題的敘述：" + "這是一段用來測試效能的題目敘述文字，" * 5
        rows.append([str(n), text[:100], "(1)"])
        if n <= 10:
            merges.append(f"C{len(rows)}:C{len(rows) + 1}")
            rows.append(["", f"第 {n} 題的第二列敘述" + "補充" * 40, ""])
    return rows, merges


def test_100_questions_with_descriptions_parse_and_summarize_within_budget():
    rows, merges = build_rows()
    gateway = FakeSheetsGateway.from_rows("效能", [("學習單", rows, merges)])

    start = time.perf_counter()
    snapshot = gateway.fetch_snapshot(REF)
    result = parse(snapshot)
    data = GuidedNotesImport("id", "效能", result.questions, result.layouts).to_summary().to_dict()
    elapsed = time.perf_counter() - start

    assert elapsed < BUDGET_SECONDS, f"{elapsed:.3f} 秒"
    assert data["questionCount"] == 100
    assert data["answerCellCount"] == 100
    details = [d for q in data["questions"] for d in q["answerCellDetails"]]
    assert len(details) == 100
    assert all(d["description"] for d in details)
    # 縱向合併的兩列敘述以換行串接
    assert all("\n" in q["answerCellDetails"][0]["description"] for q in data["questions"][:10])
    assert all("\n" not in q["answerCellDetails"][0]["description"] for q in data["questions"][10:])
