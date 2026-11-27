"""題目敘述（子功能 2 補充，003）：解析器取得每個作答格的純文字敘述。

沿用 test_guided_notes_parser.py 的輔助函式；快照一律來自 FakeSheetsGateway，不連網。
解析器函式以 `gnp.xxx` 屬性存取，讓尚未實作時是逐項失敗而不是整檔匯入錯誤。
"""

import openpyxl
import pytest

from app.domain.question import AnswerCell, GuidedNotesImport, SheetLayout
from app.domain.spreadsheet import SheetGrid
from app.services import guided_notes_parser as gnp
from tests.unit.test_guided_notes_parser import (
    GROUP_EXPECTED,
    GROUP_SAMPLE,
    SINGLE_EXPECTED,
    SINGLE_SAMPLE,
    VARIATION_SAMPLE,
    answers_of,
    parse_rows,
    snapshot_of_xlsx,
)

HEADER = ["題號", "題目", "作答"]


def descriptions_of(result):
    return {q.number: [a.description for a in q.answer_cells] for q in result.questions}


def one_description(text, *, rows_extra=()):
    """表頭 題號｜題目｜作答，題號 1 的敘述為 text，回傳該題唯一的作答格。"""
    result = parse_rows([HEADER, ["1", text, "a"], *rows_extra])
    (cell,) = result.questions[0].answer_cells
    return cell


# ---- T002：SheetGrid.text 與資料模型預設值 ----

FULLWIDTH = "，？（）「」：ＡＢＣ１２３"


def test_text_keeps_fullwidth_punctuation_and_letters_while_cell_still_normalizes():
    grid = SheetGrid("S", 0, [[FULLWIDTH]])
    assert grid.text(0, 0) == FULLWIDTH
    assert grid.cell(0, 0) == ",?()「」:ABC123"  # 對照組：cell() 仍做 NFKC


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("a\r\nb", "a\nb"),
        ("a\rb", "a\nb"),
        ("a\r\n\r\nb\rc\n", "a\n\nb\nc\n"),
    ],
)
def test_text_converts_line_endings_to_lf(raw, expected):
    assert SheetGrid("S", 0, [[raw]]).text(0, 0) == expected


def test_text_does_not_strip_whitespace():
    assert SheetGrid("S", 0, [["  前後空白 \n "]]).text(0, 0) == "  前後空白 \n "


def test_text_none_numbers_and_out_of_range():
    grid = SheetGrid("S", 0, [[None, 1.0, 1, 2.5, "x"], []])
    assert [grid.text(0, c) for c in range(5)] == ["", "1", "1", "2.5", "x"]
    assert grid.text(1, 0) == ""  # 空白列
    assert grid.text(0, 9) == ""  # 欄超出
    assert grid.text(9, 0) == ""  # 列超出
    assert grid.text(-1, 0) == "" and grid.text(0, -1) == ""


def test_answer_cell_description_defaults():
    cell = AnswerCell("S", "A1", 1)
    assert cell.description == ""
    assert cell.description_truncated is False


def test_sheet_layout_keeps_positional_compatibility_and_defaults_description_column():
    layout = SheetLayout("S", 0, 1, 2, "HEADER")
    assert layout.description_column is None
    assert SheetLayout("S", None, 0, 1, "FALLBACK").description_column is None


# ---- T005：is_description_header ----


@pytest.mark.parametrize(
    "text",
    ["題目", "題幹", "題目敘述", "題目內容", "問題", "敘 述", "Question", "description", "Prompt", "STEM"],
)
def test_description_header_words_detected(text):
    assert gnp.is_description_header(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Questions",
        "Stems",
        "Prompting",
        "題目編號",  # 題號類
        "Question No",  # 題號類
        "答案",  # 作答類
        "Answer",  # 作答類
        "題號答案",  # 兩類兼具，子功能 2 已拒絕
        "題目敘述說明文字很長很長",  # 超過 10 字
        "",
    ],
)
def test_description_header_words_not_detected(text):
    assert gnp.is_description_header(text) is False


def test_fullwidth_english_header_is_recognized_through_nfkc_of_cell():
    result = parse_rows([["題號", "Ｑｕｅｓｔｉｏｎ", "作答"], ["1", "x", "a"]])
    assert result.layouts[0].description_column == 1


# ---- T006：敘述欄位置 ----


def test_description_column_between_number_and_answer():
    assert parse_rows([HEADER, ["1", "t", "a"]]).layouts[0].description_column == 1


def test_merged_description_header_uses_leftmost_column():
    rows = [["題號", "題目", "", "", "作答"], ["1", "t", "", "", "a"]]
    result = parse_rows(rows, ["B1:D1"])
    assert result.layouts[0].description_column == 1
    assert result.layouts[0].answer_column == 4


def test_two_description_headers_take_the_leftmost():
    rows = [["題號", "題目", "問題", "作答"], ["1", "t1", "t2", "a"]]
    assert parse_rows(rows).layouts[0].description_column == 1


def test_description_header_left_of_number_column_is_ignored():
    result = parse_rows([["題目", "題號", "作答"], ["x", "1", "a"]])
    assert result.layouts[0].detected_by == "HEADER"
    assert result.layouts[0].description_column is None


def test_description_header_right_of_answer_column_is_ignored():
    result = parse_rows([["題號", "作答", "題目"], ["1", "a", "x"]])
    assert result.layouts[0].detected_by == "HEADER"
    assert result.layouts[0].description_column is None


def test_fallback_layout_has_no_description_column():
    result = parse_rows([["1", "題目文字", "(1)"], ["2", "題目文字", "(1)"]])
    assert result.layouts[0].detected_by == "FALLBACK"
    assert result.layouts[0].description_column is None
    assert descriptions_of(result) == {"1": [""], "2": [""]}


def layout_core(result):
    return [(l.header_row, l.number_column, l.answer_column, l.detected_by) for l in result.layouts]


@pytest.mark.parametrize(
    "without, with_description",
    [
        # 子功能 2 的表頭案例：在兩欄之間的空白欄加入敘述表頭，辨識結果必須相同
        ([["題號", "", "作答"], ["1", "t", "x"]], [["題號", "題目", "作答"], ["1", "t", "x"]]),
        ([["No", "", "Ans"], ["1", "t", "x"]], [["No", "Question", "Ans"], ["1", "t", "x"]]),
        ([["編號", "", "答案"], ["1", "t", "x"]], [["編號", "問題", "答案"], ["1", "t", "x"]]),
        (
            [["標題"], ["題號", "", "作答"], ["1", "t", "x"], ["2", "u", "y"]],
            [["標題"], ["題號", "題目敘述", "作答"], ["1", "t", "x"], ["2", "u", "y"]],
        ),
        # 子功能 2 的備援案例：只有敘述表頭、沒有題號與作答表頭
        ([["學習單標題"], ["1", "題目一", "(1)"], ["2", "題目二", "(1)"]],
         [["題目"], ["1", "題目一", "(1)"], ["2", "題目二", "(1)"]]),
        # 「Notes」「答題」不被誤判的案例
        ([["Notes", "Answer"], ["1", "x"]], [["Notes", "Answer"], ["1", "x"]]),
    ],
)
def test_adding_a_description_header_never_changes_existing_recognition(without, with_description):
    a, b = parse_rows(without), parse_rows(with_description)
    assert layout_core(a) == layout_core(b)
    assert answers_of(a) == answers_of(b)
    assert [q.number_cell for q in a.questions] == [q.number_cell for q in b.questions]


# ---- T007：串接規則 ----


def test_single_row_description():
    cell = one_description("第一題的敘述")
    assert (cell.cell, cell.description, cell.description_truncated) == ("C2", "第一題的敘述", False)


def test_answer_cell_merged_vertically_concatenates_each_row_with_newline():
    rows = [HEADER, ["1", "第一行", "a"], ["", "第二行", ""]]
    result = parse_rows(rows, ["C2:C3"])
    (cell,) = result.questions[0].answer_cells
    assert cell.cell == "C2"
    assert cell.description == "第一行\n第二行"


def test_description_merged_vertically_is_shared_by_each_answer_cell():
    rows = [HEADER, ["1", "共同敘述", "x"], ["", "", "y"]]
    result = parse_rows(rows, ["B2:B3"])
    assert [(a.cell, a.description) for a in result.questions[0].answer_cells] == [
        ("C2", "共同敘述"),
        ("C3", "共同敘述"),
    ]


def test_both_answer_and_description_merged_takes_the_source_only_once():
    rows = [HEADER, ["1", "共同敘述", "x"], ["", "", ""]]
    result = parse_rows(rows, ["B2:B3", "C2:C3"])
    (cell,) = result.questions[0].answer_cells
    assert cell.description == "共同敘述"


def test_description_merged_horizontally_reads_the_top_left():
    rows = [["題號", "題目", "", "", "", "作答"], ["1", "橫向敘述", "", "", "", "a"]]
    result = parse_rows(rows, ["B2:E2"])
    (cell,) = result.questions[0].answer_cells
    assert (cell.cell, cell.description) == ("F2", "橫向敘述")


def test_blank_and_whitespace_only_cells_are_skipped():
    rows = [HEADER, ["1", "甲", "a"], ["", "   ", ""], ["", "乙", ""]]
    result = parse_rows(rows, ["C2:C4"])
    assert result.questions[0].answer_cells[0].description == "甲\n乙"


def test_only_rows_covered_by_the_answer_cell_are_read():
    # 敘述 B2:C2 橫跨作答欄，第 2 列不產生作答格；作答格在第 3 列，其敘述欄是空的
    rows = [HEADER, ["1", "敘述在題號列"], ["", "", "x"]]
    result = parse_rows(rows, ["B2:C2"])
    (cell,) = result.questions[0].answer_cells
    assert (cell.cell, cell.description) == ("C3", "")


def test_description_is_not_read_from_the_next_question():
    rows = [HEADER, ["1", "題一", "a"], ["2", "題二", "b"]]
    assert descriptions_of(parse_rows(rows)) == {"1": ["題一"], "2": ["題二"]}


def test_crlf_fullwidth_and_surrounding_whitespace():
    cell = one_description("  " + FULLWIDTH + "\r\n第二行 \r\n\r\n第四行  ")
    assert cell.description == FULLWIDTH + "\n第二行 \n\n第四行"


def test_numbers_in_description_cells_use_the_same_text_rule():
    assert one_description(5.0).description == "5"


def test_description_column_content_that_looks_like_numbers_is_never_a_question_number():
    looks = ["1", "Q2", "（3）", "第4題"]
    plain = ["甲", "乙", "丙", "丁"]

    def build(texts):
        rows = [HEADER] + [[str(i + 1), t, "x"] for i, t in enumerate(texts)]
        return parse_rows(rows)

    a, b = build(looks), build(plain)
    assert [q.number for q in a.questions] == [q.number for q in b.questions] == ["1", "2", "3", "4"]
    assert [q.number_cell for q in a.questions] == [q.number_cell for q in b.questions]
    assert answers_of(a) == answers_of(b)
    assert descriptions_of(a) == {"1": ["1"], "2": ["Q2"], "3": ["（3）"], "4": ["第4題"]}  # 原樣


# ---- T008：三份範本 ----

# 由 005 修訂：作答格由 G5、G6 改為 H5、H6（G 欄是小題標號）；敘述文字不變
GROUP_LITERALS = {
    "H5": "根據文章第一段，小明升級的電腦「大腦」硬體，其英文簡稱是什麼？",
    "H6": "而他安裝的 Windows 負責管理電腦的軟硬體資源，這種系統軟體統稱為什麼？",
}
VARIATION_EXPECTED = {"Q1": ["E3"], "Q2": ["E4", "E5"], "Q3": ["E6"]}


def sheet_values(path, sheet_name, column):
    ws = openpyxl.load_workbook(path)[sheet_name]
    return {row[0].row: row[0].value for row in ws.iter_rows(min_col=column, max_col=column)}


def row_of(cell: AnswerCell) -> int:
    return int("".join(ch for ch in cell.cell if ch.isdigit()))


@pytest.mark.parametrize("numbers", ["string", "number"])
@pytest.mark.parametrize(
    "path, sheet, source_column, description_column, expected_answers",
    [
        (GROUP_SAMPLE, "學習單", 3, 2, GROUP_EXPECTED),
        (SINGLE_SAMPLE, "學習單", 3, 2, SINGLE_EXPECTED),
        (VARIATION_SAMPLE, "練習", 2, 1, VARIATION_EXPECTED),
    ],
    ids=["題組版", "單題版", "格式變化版"],
)
def test_sample_descriptions_match_the_source_cells(
    path, sheet, source_column, description_column, expected_answers, numbers
):
    result = gnp.parse(snapshot_of_xlsx(path, numbers))
    assert answers_of(result) == expected_answers  # 題數、題號與作答格位置與子功能 2 相同
    source = sheet_values(path, sheet, source_column)
    seen = 0
    for q in result.questions:
        for a in q.answer_cells:
            want = source[row_of(a)]
            assert isinstance(want, str) and want.strip()
            assert a.description == want.strip(), a.cell
            assert a.description_truncated is False
            seen += 1
    assert seen == sum(len(v) for v in expected_answers.values())
    layout = next(l for l in result.layouts if l.sheet_name == sheet)
    assert layout.description_column == description_column
    assert all(l.description_column is None for l in result.layouts if l.sheet_name != sheet)


@pytest.mark.parametrize("numbers", ["string", "number"])
def test_group_sample_first_question_literals(numbers):
    result = gnp.parse(snapshot_of_xlsx(GROUP_SAMPLE, numbers))
    first = result.questions[0]
    assert {a.cell: a.description for a in first.answer_cells} == GROUP_LITERALS


# ---- T021：長度上限與原樣保存 ----


def test_exactly_500_characters_is_kept_whole():
    cell = one_description("字" * 500)
    assert (len(cell.description), cell.description_truncated) == (500, False)


def test_501_characters_is_cut_to_the_first_500_and_flagged():
    text = "".join(chr(0x4E00 + i) for i in range(501))
    cell = one_description(text)
    assert cell.description == text[:500]
    assert cell.description_truncated is True


def test_length_counts_characters_not_bytes_and_an_emoji_counts_as_one():
    assert one_description("😀" * 500).description_truncated is False
    cell = one_description("😀" * 501)
    assert (cell.description, cell.description_truncated) == ("😀" * 500, True)


def test_newline_from_concatenating_two_rows_counts_towards_the_limit():
    rows = lambda a, b: [HEADER, ["1", "甲" * a, "x"], ["", "乙" * b, ""]]  # noqa: E731
    exactly = parse_rows(rows(249, 250), ["C2:C3"]).questions[0].answer_cells[0]
    over = parse_rows(rows(250, 250), ["C2:C3"]).questions[0].answer_cells[0]
    assert (len(exactly.description), exactly.description_truncated) == (500, False)
    assert (len(over.description), over.description_truncated) == (500, True)
    assert over.description == ("甲" * 250 + "\n" + "乙" * 249)


def test_surrounding_whitespace_is_stripped_before_counting():
    cell = one_description("   " + "字" * 500 + "  \n ")
    assert (len(cell.description), cell.description_truncated) == (500, False)


UNSAFE = [
    "<script>alert(1)</script>",
    "<b>粗體</b>",
    "**粗體**",
    "# 標題",
    "[連結](https://example.com)",
    "https://example.com",
]


@pytest.mark.parametrize("payload", UNSAFE)
def test_tags_markdown_and_urls_are_stored_verbatim_and_survive_to_dict(payload):
    rows = [HEADER, ["1", payload, "x"]]
    result = parse_rows(rows)
    assert result.questions[0].answer_cells[0].description == payload
    summary = GuidedNotesImport("id", "T", result.questions, result.layouts).to_summary().to_dict()
    detail = summary["questions"][0]["answerCellDetails"][0]
    assert detail["description"] == payload
    assert detail["descriptionTruncated"] is False
