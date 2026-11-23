from pathlib import Path

import pytest

from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import (
    GridRange,
    SheetGrid,
    SpreadsheetRef,
    column_letter,
    normalize_cell,
    to_a1,
)
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

SAMPLES = Path(__file__).resolve().parents[3] / "specs" / "002-guided-notes-import" / "samples"
GROUP_SAMPLE = SAMPLES / "軟工期末專案_題組_範例.xlsx"
SINGLE_SAMPLE = SAMPLES / "軟工期末專案_單題_範例.xlsx"

ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc"


# ---- SpreadsheetRef.parse ----


@pytest.mark.parametrize(
    "source",
    [
        f"https://docs.google.com/spreadsheets/d/{ID}/edit",
        f"https://docs.google.com/spreadsheets/d/{ID}/edit#gid=0",
        f"https://docs.google.com/spreadsheets/d/{ID}/edit?usp=sharing",
        f"https://docs.google.com/spreadsheets/d/{ID}",
        f"https://docs.google.com/spreadsheets/u/0/d/{ID}/edit",
        f"https://drive.google.com/open?id={ID}",
        f"https://drive.google.com/open?usp=sharing&id={ID}",
        f"https://drive.google.com/file/d/{ID}/view",
        f"  https://docs.google.com/spreadsheets/d/{ID}/edit  ",
        ID,
        f"  {ID}\n",
    ],
)
def test_parse_valid_sources(source):
    assert SpreadsheetRef.parse(source).spreadsheet_id == ID


@pytest.mark.parametrize(
    "source",
    [
        "",
        "   ",
        "hello",
        "short-id",
        "https://example.com/spreadsheets/d/" + ID,
        "https://docs.google.com/document/d/" + ID + "/edit",
        "https://docs.google.com/spreadsheets/",
        "https://drive.google.com/open?name=x",
        "ftp://docs.google.com/spreadsheets/d/" + ID,
        "https://docs.google.com/spreadsheets/d/short/edit",
        ID + " " + ID,
    ],
)
def test_parse_invalid_sources(source):
    with pytest.raises(ImportError) as exc:
        SpreadsheetRef.parse(source)
    assert exc.value.code is ImportErrorCode.INVALID_LINK
    assert exc.value.extra["acceptableFormats"]


# ---- normalize_cell / to_a1 ----


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, ""),
        ("", ""),
        ("  題號 ", "題號"),
        (1, "1"),
        (1.0, "1"),
        (12.0, "12"),
        (1.5, "1.5"),
        ("１", "1"),  # 全形數字 → 半形
        ("（１）", "(1)"),
        ("Ｑ１", "Q1"),
        ("第 1 題", "第 1 題"),  # 內部空白不動
    ],
)
def test_normalize_cell(raw, expected):
    assert normalize_cell(raw) == expected


@pytest.mark.parametrize(
    "r, c, expected",
    [(0, 0, "A1"), (4, 6, "G5"), (0, 25, "Z1"), (0, 26, "AA1"), (9, 27, "AB10"), (0, 701, "ZZ1")],
)
def test_to_a1(r, c, expected):
    assert to_a1(r, c) == expected


def test_column_letter_rejects_negative():
    with pytest.raises(ValueError):
        column_letter(-1)


# ---- SheetGrid ----


def test_cell_out_of_range_is_empty_string():
    grid = SheetGrid("S", 0, [["a", "b"], [], ["c"]], [])
    assert grid.cell(0, 1) == "b"
    assert grid.cell(1, 0) == ""  # 空白列
    assert grid.cell(2, 5) == ""  # 欄超出
    assert grid.cell(9, 0) == ""  # 列超出
    assert grid.cell(-1, 0) == ""


def test_cell_normalizes_numbers_and_text():
    grid = SheetGrid("S", 0, [[1.0, " x ", 2]], [])
    assert [grid.cell(0, c) for c in range(3)] == ["1", "x", "2"]


def test_merge_at():
    merge = GridRange(4, 6, 1, 2)
    grid = SheetGrid("S", 0, [], [merge])
    assert grid.merge_at(4, 1) == merge
    assert grid.merge_at(5, 1) == merge
    assert grid.merge_at(6, 1) is None  # 結束不含
    assert grid.merge_at(4, 2) is None


def test_last_row_includes_merges():
    grid = SheetGrid("S", 0, [["a"], ["b"]], [GridRange(1, 5, 0, 1)])
    assert grid.last_row == 5
    assert SheetGrid("S", 0, [["a"]] * 3, []).last_row == 3
    assert SheetGrid("S", 0, [], []).last_row == 0


# ---- FakeSheetsGateway 的 4 項 Sheets API 特性 ----


def _snapshot(path, **kw):
    gateway = FakeSheetsGateway.from_xlsx(path, **kw)
    return gateway.fetch_snapshot(SpreadsheetRef.parse(ID))


def test_fake_trailing_blank_cells_and_rows_omitted_middle_blank_row_empty():
    sheet = _snapshot(SINGLE_SAMPLE).sheets[0]
    # 第 6 列（index 5）為合併的分隔列，沒有值 → []
    assert sheet.values[5] == []
    # 第 1 列為空白列（範本從 B2 開始）→ []
    assert sheet.values[0] == []
    # 第 16 列（index 15）沒有值：尾端空白列整列省略
    assert len(sheet.values) == 15
    # 每列尾端空白儲存格省略：第 5 列最後一個值是 G5（題號題目後作答格空白 → 到 C 欄為止）
    assert sheet.values[4][-1] != ""
    assert all(row == [] or row[-1] != "" for row in sheet.values)


def test_fake_number_cells_as_strings_by_default():
    sheet = _snapshot(GROUP_SAMPLE).sheets[0]
    assert sheet.values[4][1] == "1"  # B5
    assert isinstance(sheet.values[4][1], str)


def test_fake_number_cells_as_numbers_option():
    sheet = _snapshot(GROUP_SAMPLE, numbers="number").sheets[0]
    value = sheet.values[4][1]  # B5
    assert isinstance(value, (int, float)) and not isinstance(value, bool)
    assert value == 1
    # 解析層仍可統一
    assert sheet.cell(4, 1) == "1"


def test_fake_merges_zero_based_end_exclusive_and_only_top_left_has_value():
    sheet = _snapshot(GROUP_SAMPLE).sheets[0]
    # B5:B6 → rows 4..6、cols 1..2
    assert GridRange(4, 6, 1, 2) in sheet.merges
    assert sheet.merge_at(5, 1) == GridRange(4, 6, 1, 2)
    assert sheet.cell(4, 1) == "1"  # 左上角有值
    assert sheet.cell(5, 1) == ""  # 合併內其他格沒有值
    # G4:H4（表頭「作答」橫向合併）
    assert GridRange(3, 4, 6, 8) in sheet.merges


def test_fake_lists_all_sheets_in_order():
    gateway = FakeSheetsGateway.from_rows(
        "T", [("第一", [["a"]], []), ("第二", [], []), ("第三", [["c"]], ["A1:B2"])]
    )
    snapshot = gateway.fetch_snapshot(SpreadsheetRef.parse(ID))
    assert [(s.name, s.index) for s in snapshot.sheets] == [("第一", 0), ("第二", 1), ("第三", 2)]
    assert snapshot.sheets[2].merges == [GridRange(0, 2, 0, 2)]


def test_fake_from_rows_trims_like_sheets_api():
    gateway = FakeSheetsGateway.from_rows(
        "T", [("S", [["a", "", None], [], ["", "b", ""], ["", ""], []], [])]
    )
    sheet = gateway.fetch_snapshot(SpreadsheetRef.parse(ID)).sheets[0]
    assert sheet.values == [["a"], [], ["", "b"]]


def test_fake_snapshot_uses_requested_id_and_records_calls():
    gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    ref = SpreadsheetRef.parse(ID)
    snapshot = gateway.fetch_snapshot(ref)
    gateway.ensure_editable(ref)
    assert snapshot.spreadsheet_id == ID
    assert [c[0] for c in gateway.calls] == ["fetch_snapshot", "ensure_editable"]


def test_fake_failure_options():
    ref = SpreadsheetRef.parse(ID)
    gateway = FakeSheetsGateway.from_rows("T", [("S", [], [])], fail_on_fetch=ImportErrorCode.NO_ACCESS)
    with pytest.raises(ImportError) as exc:
        gateway.fetch_snapshot(ref)
    assert exc.value.code is ImportErrorCode.NO_ACCESS
    assert exc.value.extra["serviceAccountEmail"]

    gateway = FakeSheetsGateway.from_rows("T", [("S", [], [])], can_edit=False)
    with pytest.raises(ImportError) as exc:
        gateway.ensure_editable(ref)
    assert exc.value.code is ImportErrorCode.EDIT_PERMISSION_REQUIRED

    gateway = FakeSheetsGateway.from_rows("T", [("S", [], [])], raise_unexpected=True)
    with pytest.raises(RuntimeError):
        gateway.fetch_snapshot(ref)

    gateway = FakeSheetsGateway.from_rows("T", [("S", [], [])], email=None)
    assert gateway.service_account_email() is None
    with pytest.raises(ImportError) as exc:
        gateway.fetch_snapshot(ref)
    assert exc.value.code is ImportErrorCode.KEY_NOT_CONFIGURED
