"""作答欄範圍與小題標號（子功能 5 對子功能 2 的修訂，tasks T050；contracts/changes-to-002.md）。

規則：作答欄範圍＝表頭合併範圍（沒合併＝單欄）；每列目標格：(a) 範圍最左格屬於合併 → 左上角；
(b) 最左格是小題標號且右側還有格 → 標號右邊緊鄰的格（標號保留）；(c) 其他 → 最左格。只看最左格，不看右格內容。
"""

from pathlib import Path

import pytest

from app.domain.spreadsheet import SpreadsheetRef
from app.services.guided_notes_parser import parse
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

SAMPLES = Path(__file__).resolve().parents[3] / "specs" / "002-guided-notes-import" / "samples"
REF = SpreadsheetRef.parse("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc")


def parse_rows(rows, merges=()):
    snapshot = FakeSheetsGateway.from_rows("T", [("S", rows, list(merges))]).fetch_snapshot(REF)
    return parse(snapshot)


def answers_of(result):
    return {q.number: [a.cell for a in q.answer_cells] for q in result.questions}


def two_column_rows(left, right=""):
    """題號欄 A、敘述欄 B、作答欄範圍 C:D（表頭 C1:D1 合併）；題 1 兩列（A2:A3 合併），左格為 left。"""
    return [
        ["題號", "題目", "作答", ""],
        ["1", "a", left, right],
        ["", "b", left, right],
    ]


HEADER_MERGE = ["C1:D1", "A2:A3"]


# ---- 標號加空白格 ----


def test_label_with_blank_cell_targets_the_cell_right_of_the_label():
    result = parse_rows(two_column_rows("（1）"), HEADER_MERGE)
    assert answers_of(result) == {"1": ["D2", "D3"]}
    assert [a.sub_index for a in result.questions[0].answer_cells] == [1, 2]


def test_layout_keeps_leftmost_answer_column_and_records_the_range_end():
    result = parse_rows(two_column_rows("（1）"), HEADER_MERGE)
    layout = result.layouts[0]
    assert layout.answer_column == 2  # C：對外的 answerColumn 不變
    assert layout.answer_end_column == 4  # 範圍 C:D，結束欄（不含）是 E


def test_unmerged_header_means_single_column_and_layout_has_no_range_end():
    rows = [["題號", "題目", "作答"], ["1", "a", ""]]
    layout = parse_rows(rows).layouts[0]
    assert (layout.answer_column, layout.answer_end_column) == (2, 3)


def test_merged_answer_cell_takes_the_top_left():
    rows = [["題號", "題目", "作答", ""], ["1", "a", "", ""]]
    assert answers_of(parse_rows(rows, ["C1:D1", "C2:D2"])) == {"1": ["C2"]}


def test_label_row_and_merged_row_in_one_sheet():
    rows = [
        ["題號", "題目", "作答", ""],
        ["1", "a", "（1）", ""],
        ["", "b", "（2）", ""],
        ["2", "c", "", ""],
    ]
    result = parse_rows(rows, ["C1:D1", "A2:A3", "C4:D4"])
    assert answers_of(result) == {"1": ["D2", "D3"], "2": ["C4"]}


def test_merged_cell_that_starts_on_the_label_column_is_not_treated_as_label():
    # 最左格屬於合併 → 規則 (a)，即使內容長得像標號也取左上角
    rows = [["題號", "題目", "作答", ""], ["1", "a", "（1）", ""]]
    assert answers_of(parse_rows(rows, ["C1:D1", "C2:D2"])) == {"1": ["C2"]}


# ---- 單欄與表頭沒合併 ----


def test_single_column_range_writes_the_only_cell_even_if_it_looks_like_a_label():
    rows = [["題號", "題目", "作答"], ["1", "a", "(1)"], ["", "b", "(2)"]]
    assert answers_of(parse_rows(rows, ["A2:A3"])) == {"1": ["C2", "C3"]}


def test_unmerged_header_with_two_data_columns_stays_single_column():
    rows = [["題號", "題目", "作答", ""], ["1", "a", "（1）", ""], ["", "b", "（2）", ""]]
    assert answers_of(parse_rows(rows, ["A2:A3"])) == {"1": ["C2", "C3"]}


# ---- 範圍超過兩欄 ----


def test_range_wider_than_two_columns_targets_the_cell_right_next_to_the_label():
    rows = [["題號", "題目", "作答", "", ""], ["1", "a", "（1）", "", ""], ["", "b", "（2）", "", ""]]
    assert answers_of(parse_rows(rows, ["C1:E1", "A2:A3"])) == {"1": ["D2", "D3"]}


def test_range_wider_than_two_columns_requires_the_label_in_the_leftmost_cell():
    # 標號在第二欄不算；最左格不是標號 → 最左格
    rows = [["題號", "題目", "作答", "", ""], ["1", "a", "", "（1）", ""]]
    assert answers_of(parse_rows(rows, ["C1:E1"])) == {"1": ["C2"]}


# ---- 標號格式 ----


@pytest.mark.parametrize("label", ["（1）", "(1)", "（a）", "(a)", "（A）", "（一）", "(十)", "（12）", "( 2 )"])
def test_these_formats_are_sub_question_labels(label):
    assert answers_of(parse_rows(two_column_rows(label), HEADER_MERGE)) == {"1": ["D2", "D3"]}


@pytest.mark.parametrize("text", ["1", "1.", "1、", "1)", "(1", "1）", "答案", "CPU", "（）", "(abc 123)", "第1題"])
def test_these_are_not_labels_so_the_leftmost_cell_is_the_answer_cell(text):
    assert answers_of(parse_rows(two_column_rows(text), HEADER_MERGE)) == {"1": ["C2", "C3"]}


def test_blank_leftmost_cell_is_not_a_label():
    assert answers_of(parse_rows(two_column_rows(""), HEADER_MERGE)) == {"1": ["C2", "C3"]}


# ---- 只看最左格，不看右格內容（寫回後重新解析仍穩定） ----


@pytest.mark.parametrize("right", ["", "CPU", "（1）", "=SUM(A1:A3)", "001", "1/2"])
def test_target_does_not_depend_on_the_content_of_the_right_cell(right):
    assert answers_of(parse_rows(two_column_rows("（1）", right), HEADER_MERGE)) == {"1": ["D2", "D3"]}


def test_descriptions_follow_the_target_cell():
    rows = [["題號", "題目", "作答", ""], ["1", "第一小題", "（1）", ""], ["", "第二小題", "（2）", ""]]
    result = parse_rows(rows, ["C1:D1", "A2:A3"])
    cells = result.questions[0].answer_cells
    assert [(a.cell, a.description) for a in cells] == [("D2", "第一小題"), ("D3", "第二小題")]


def test_vertical_merge_in_the_target_column_counts_once():
    rows = [["題號", "題目", "作答", ""], ["1", "a", "（1）", ""], ["", "b", "（2）", ""]]
    result = parse_rows(rows, ["C1:D1", "A2:A3", "D2:D3"])
    assert answers_of(result) == {"1": ["D2"]}  # D3 是 D2:D3 縱向合併的延續列


# ---- 三份範本 ----


def from_sample(name, numbers="string"):
    return parse(FakeSheetsGateway.from_xlsx(SAMPLES / name, numbers=numbers).fetch_snapshot(REF))


@pytest.mark.parametrize("numbers", ["string", "number"])
def test_group_sample_uses_the_blank_cells_next_to_the_labels(numbers):
    result = from_sample("軟工期末專案_題組_範例.xlsx", numbers)
    assert answers_of(result) == {"1": ["H5", "H6"], "2": ["H8", "H9"], "3": ["G11"], "4": ["G13"]}
    layout = result.layouts[0]
    assert (layout.answer_column, layout.answer_end_column) == (6, 8)  # G、結束欄 I（G:H 兩欄）
    assert result.questions[0].answer_cells[0].description.startswith("根據文章第一段")


def test_single_sample_is_unchanged():
    result = from_sample("軟工期末專案_單題_範例.xlsx")
    assert answers_of(result) == {
        "1": ["G5"], "2": ["G7"], "3": ["G9"], "4": ["G11"], "5": ["G13"], "6": ["G15"],
    }  # fmt: skip


def test_variation_sample_is_unchanged_and_still_overwrites_the_label_in_its_single_column():
    result = from_sample("軟工期末專案_格式變化_測試.xlsx")
    assert answers_of(result) == {"Q1": ["E3"], "Q2": ["E4", "E5"], "Q3": ["E6"]}
    assert result.layouts[0].answer_end_column == 5  # 單欄 E，結束欄 F
