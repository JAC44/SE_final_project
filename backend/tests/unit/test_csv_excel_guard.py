"""CSV 答案欄的 Excel 型別防護（contracts/csv-format.md「Excel 型別轉換防護」，由 005 修訂，人工驗證發現）。

Excel 直接開啟 CSV 時會把 `1/2` 轉成日期、`001` 轉成 1。規則只套用在答案欄、只影響 CSV；
寫回路徑（RAW）不加單引號，對照案例在 test_writeback_service.py。
"""

import csv
import io

import pytest

from app.domain.export import ExportRow
from app.services import csv_export
from app.services.csv_export import guard_formula, to_csv_bytes


def answer_field(value: str) -> str:
    """把 value 當答案放進一列 CSV，讀回答案欄。"""
    row = ExportRow("1", "Group1", 1, value, 1, True, "Group1")
    return csv_row(row)[3]


def csv_row(row: ExportRow) -> list[str]:
    data = to_csv_bytes([row]).decode("utf-8-sig")
    return list(csv.reader(io.StringIO(data, newline="")))[1]


# ------------------------------------------------------------ 要加單引號

QUOTED = [
    pytest.param("1/2", id="斜線日期"),
    pytest.param("5/5/5", id="三段斜線"),
    pytest.param("001", id="前導零"),
    pytest.param("007", id="前導零 007"),
    pytest.param("00", id="兩個零"),
    pytest.param("1-2", id="連字號"),
    pytest.param("2026-11-26", id="ISO 日期"),
    pytest.param("3:30", id="時間"),
    pytest.param("12:30:45", id="時分秒"),
    pytest.param("1e5", id="科學記號"),
    pytest.param("2.5E-3", id="科學記號含小數與負指數"),
    pytest.param("1E+10", id="科學記號正指數"),
    pytest.param("12345678901234567890", id="20 位純數字"),
    pytest.param("1234567890123456", id="剛好 16 位"),
]


@pytest.mark.parametrize("value", QUOTED)
def test_excel_misread_answers_get_one_leading_quote(value):
    assert answer_field(value) == "'" + value


@pytest.mark.parametrize("value", ["  001", "001  ", "  001 ", " 1/2 ", "　001"])
def test_whitespace_around_the_value_is_ignored_when_judging_but_kept_in_the_output(value):
    assert answer_field(value) == "'" + value


# ------------------------------------------------------------ 不加單引號

UNTOUCHED = [
    pytest.param("42", id="一般整數"),
    pytest.param("3.14", id="小數"),
    pytest.param("0", id="單獨的 0"),
    pytest.param("10", id="10 不是前導零"),
    pytest.param("0.5", id="0.5"),
    pytest.param("123456789012345", id="剛好 15 位"),
    pytest.param("作業系統", id="中文"),
    pytest.param("1/2 是對的", id="含文字"),
    pytest.param("a1/2", id="前面有字"),
    pytest.param("1/2a", id="後面有字"),
    pytest.param("1//2", id="連續斜線"),
    pytest.param("1/", id="結尾斜線"),
    pytest.param("3:", id="結尾冒號"),
    pytest.param("e5", id="沒有尾數的科學記號"),
    pytest.param("1e", id="沒有指數的科學記號"),
    pytest.param("1.2.3", id="版本號"),
    pytest.param("", id="空字串"),
    pytest.param("１／２", id="全形不處理"),
]


@pytest.mark.parametrize("value", UNTOUCHED)
def test_ordinary_answers_are_left_alone(value):
    assert answer_field(value) == value


# ------------------------------------------------------------ 與防公式注入的關係


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("-5", "'-5"),
        ("+1/2", "'+1/2"),
        ("-1-2", "'-1-2"),
        ("\t001", "'\t001"),
        ("\n1/2", "'\n1/2"),
        ("@3:30", "'@3:30"),
    ],
)
def test_answers_already_guarded_as_formulas_get_exactly_one_quote(value, expected):
    field = answer_field(value)
    assert field == expected
    assert not field.startswith("''")


def test_guard_formula_itself_is_unchanged_by_the_excel_rule():
    for value in ("1/2", "001", "3:30", "1e5"):
        assert guard_formula(value) == value  # 防公式注入只管 = + - @ Tab CR LF
    assert guard_formula("-5") == "'-5"


def test_guard_answer_is_guard_formula_first_then_excel_rule():
    assert csv_export.guard_answer("=cmd") == "'=cmd"
    assert csv_export.guard_answer("\t001") == "'\t001"
    assert csv_export.guard_answer("001") == "'001"
    assert csv_export.guard_answer("42") == "42"


def test_guard_excel_text_only_judges_the_text_and_never_touches_formula_prefixes():
    assert csv_export.guard_excel_text("1/2") == "'1/2"
    assert csv_export.guard_excel_text("42") == "42"
    assert csv_export.guard_excel_text("=1+1") == "=1+1"


# ------------------------------------------------------------ 只套用答案欄


def test_question_number_and_group_columns_are_not_affected():
    row = ExportRow("001", "1/2", 1, "ok", 1, True, "3:30")
    values = csv_row(row)
    assert values[0] == "001"  # 題號
    assert values[1] == "1/2"  # 組別
    assert values[6] == "3:30"  # 本題判定
    assert values[3] == "ok"


def test_integer_columns_are_not_affected():
    row = ExportRow("1", "G", 1, "ok", 1, True, "G")
    values = csv_row(row)
    assert values[2] == "1" and values[4] == "1" and values[5] == "是"


def test_a_row_with_no_answer_stays_empty():
    row = ExportRow("4", None, None, None, None, False, "無人答對")
    assert csv_row(row) == ["4", "", "", "", "", "否", "無人答對"]


# ------------------------------------------------------------ 與 CSV 引號處理的順序


def test_quote_is_added_before_csv_quoting():
    # 單引號加在值前面；含空白、換行的答案仍依 CSV 規則包雙引號
    assert answer_field("001") == "'001"
    text = to_csv_bytes([ExportRow("1", "G", 1, "1/2", 1, True, "G")]).decode("utf-8-sig")
    assert "'1/2," in text and '"\'1/2"' not in text  # 沒有逗號、雙引號、換行，不加雙引號


def test_multiline_answer_that_looks_numeric_on_one_line_is_not_matched():
    assert answer_field("1/2\n3/4") == "1/2\n3/4"
