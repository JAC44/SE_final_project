"""產生「格式變化」測試範本（無個資，純示範資料）。

用法（在 backend 目錄）：  uv run python scripts/make_variation_sample.py

輸出：specs/002-guided-notes-import/samples/軟工期末專案_格式變化_測試.xlsx

設計目的：驗證解析器不依賴固定位置（constitution 原則 IV）。
- 工作表「練習」：標題在第 1 列（A1:D1 合併）；表頭在第 2 列：A2「題次」、B2:D2 合併「題目」、E2「答案」；
  題號為 Q1、Q2（縱向合併 A4:A5）、Q3；作答格在 E 欄；沒有空白列。
  預期：3 題，Q1→練習!E3、Q2→練習!E4／練習!E5、Q3→練習!E6。
- 工作表「說明」：只有 A1「請依題號作答」。這一格同時含「題號」與「作答」兩類關鍵字，用來測試
  「同一格兩類都符合時不採用為表頭」；該工作表也沒有題號格，因此應被忽略（沒有題目）。
"""

from pathlib import Path

from openpyxl import Workbook

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT = (
    REPO_ROOT
    / "specs"
    / "002-guided-notes-import"
    / "samples"
    / "軟工期末專案_格式變化_測試.xlsx"
)


def build() -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "練習"

    ws["A1"] = "格式變化測試"
    ws.merge_cells("A1:D1")

    ws["A2"] = "題次"
    ws["B2"] = "題目"
    ws.merge_cells("B2:D2")
    ws["E2"] = "答案"

    ws["A3"] = "Q1"
    ws["B3"] = "HTML 的全名是什麼？"

    ws["A4"] = "Q2"
    ws.merge_cells("A4:A5")
    ws["B4"] = "CSS 的用途是什麼？（兩個空格）"
    ws["E4"] = "(1)"
    ws["B5"] = "JavaScript 在網頁中負責什麼？"
    ws["E5"] = "(2)"

    ws["A6"] = "Q3"
    ws["B6"] = "HTTP 預設使用哪一個連接埠？"

    notes = wb.create_sheet("說明")
    notes["A1"] = "請依題號作答"
    return wb


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    build().save(OUTPUT)
    print(f"已產生 {OUTPUT}")


if __name__ == "__main__":
    main()
