"""GuidedNotesParser 單元測試（純函式；快照一律來自 FakeSheetsGateway.fetch_snapshot()）。"""

import ast
from pathlib import Path

import pytest

from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import SpreadsheetRef, normalize_cell
from app.services import guided_notes_parser
from app.services.guided_notes_parser import parse
from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

SAMPLES = Path(__file__).resolve().parents[3] / "specs" / "002-guided-notes-import" / "samples"
GROUP_SAMPLE = SAMPLES / "軟工期末專案_題組_範例.xlsx"
SINGLE_SAMPLE = SAMPLES / "軟工期末專案_單題_範例.xlsx"
VARIATION_SAMPLE = SAMPLES / "軟工期末專案_格式變化_測試.xlsx"
REF = SpreadsheetRef.parse("1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc")


def snapshot_of_xlsx(path, numbers="string"):
    return FakeSheetsGateway.from_xlsx(path, numbers=numbers).fetch_snapshot(REF)


def snapshot_of_rows(*sheets, title="T"):
    """sheets: (名稱, 列, 合併範圍)。"""
    return FakeSheetsGateway.from_rows(title, list(sheets)).fetch_snapshot(REF)


def parse_rows(rows, merges=(), name="S"):
    return parse(snapshot_of_rows((name, rows, list(merges))))


def answers_of(result):
    return {q.number: [a.cell for a in q.answer_cells] for q in result.questions}


def details_of(rows, merges=(), name="S"):
    with pytest.raises(ImportError) as exc:
        parse_rows(rows, merges, name)
    assert exc.value.code is ImportErrorCode.CONTENT_MISMATCH
    return exc.value.details


# ---- 兩份範本 × 題號為字串／數字 ----

# 由 005 修訂：題 1、2 的 G 欄是小題標號（（1）、（2）），作答格是右邊的 H 欄（contracts/changes-to-002.md）
GROUP_EXPECTED = {"1": ["H5", "H6"], "2": ["H8", "H9"], "3": ["G11"], "4": ["G13"]}
SINGLE_EXPECTED = {"1": ["G5"], "2": ["G7"], "3": ["G9"], "4": ["G11"], "5": ["G13"], "6": ["G15"]}


@pytest.mark.parametrize("numbers", ["string", "number"])
@pytest.mark.parametrize(
    "path, expected", [(GROUP_SAMPLE, GROUP_EXPECTED), (SINGLE_SAMPLE, SINGLE_EXPECTED)]
)
def test_samples_questions_and_answer_cells(path, expected, numbers):
    result = parse(snapshot_of_xlsx(path, numbers))
    assert answers_of(result) == expected
    assert [q.order for q in result.questions] == list(range(1, len(expected) + 1))
    assert all(q.sheet_name == "學習單" for q in result.questions)
    assert all(a.sheet_name == "學習單" for q in result.questions for a in q.answer_cells)
    for q in result.questions:
        assert [a.sub_index for a in q.answer_cells] == list(range(1, len(q.answer_cells) + 1))


@pytest.mark.parametrize("numbers", ["string", "number"])
@pytest.mark.parametrize("path", [GROUP_SAMPLE, SINGLE_SAMPLE])
def test_samples_layout_is_header_row_4_number_b_answer_g(path, numbers):
    result = parse(snapshot_of_xlsx(path, numbers))
    assert len(result.layouts) == 1
    layout = result.layouts[0]
    assert layout.sheet_name == "學習單"
    assert layout.header_row == 3  # 0 起算，即第 4 列
    assert layout.number_column == 1  # B
    assert layout.answer_column == 6  # G
    assert layout.detected_by == "HEADER"


def test_group_sample_number_cells():
    result = parse(snapshot_of_xlsx(GROUP_SAMPLE))
    assert [q.number_cell for q in result.questions] == ["B5", "B8", "B11", "B13"]


# ---- 格式變化範本（T003） ----


@pytest.mark.parametrize("numbers", ["string", "number"])
def test_variation_sample(numbers):
    result = parse(snapshot_of_xlsx(VARIATION_SAMPLE, numbers))
    assert answers_of(result) == {"Q1": ["E3"], "Q2": ["E4", "E5"], "Q3": ["E6"]}
    assert [q.number_value for q in result.questions] == [1, 2, 3]
    assert all(q.sheet_name == "練習" for q in result.questions)
    # 「說明」工作表沒有題號，被忽略；只有「練習」一個版面
    assert [lay.sheet_name for lay in result.layouts] == ["練習"]
    layout = result.layouts[0]
    assert (layout.header_row, layout.number_column, layout.answer_column) == (1, 0, 4)
    assert layout.detected_by == "HEADER"


# ---- from_rows 版面 ----


def test_group_without_blank_rows():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        ["", "b", "(2)"],
        ["2", "c", "(1)"],
        ["", "d", "(2)"],
    ]
    result = parse_rows(rows, ["A2:A3", "A4:A5"])
    assert answers_of(result) == {"1": ["C2", "C3"], "2": ["C4", "C5"]}


def test_answer_column_in_other_position_with_other_header_words():
    rows = [
        ["標題"],
        ["題次", "題目", "", "", "答案"],
        ["1", "甲", "", "", "x"],
        ["2", "乙", "", "", ""],
    ]
    result = parse_rows(rows, ["B3:D3", "B4:D4"])
    assert answers_of(result) == {"1": ["E3"], "2": ["E4"]}
    layout = result.layouts[0]
    assert (layout.header_row, layout.number_column, layout.answer_column) == (1, 0, 4)


def test_fallback_without_header_uses_rightmost_answer_column_and_leftmost_merge_cell():
    rows = [
        ["學習單標題"],
        ["1", "題目一", "", "(1)"],
        [],
        ["2", "題目二", "", "(1)"],
    ]
    merges = ["B2:C2", "D2:E2", "B4:C4", "D4:E4"]
    result = parse_rows(rows, merges)
    assert answers_of(result) == {"1": ["D2"], "2": ["D4"]}
    layout = result.layouts[0]
    assert layout.header_row is None
    assert (layout.number_column, layout.answer_column) == (0, 3)
    assert layout.detected_by == "FALLBACK"


def test_blank_row_between_questions_is_not_an_answer_cell():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        [],
        ["2", "b", "(1)"],
        [],
        [],
        ["3", "c", "(1)"],
    ]
    assert answers_of(parse_rows(rows)) == {"1": ["C2"], "2": ["C4"], "3": ["C7"]}


def test_separator_row_is_not_an_answer_cell():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        [],  # 分隔列：橫向合併覆蓋題號欄
        ["2", "b", "(1)"],
    ]
    assert answers_of(parse_rows(rows, ["A3:C3"])) == {"1": ["C2"], "2": ["C4"]}


def test_vertical_merged_answer_cell_counts_once_at_top_left():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        ["", "b", ""],
        ["2", "c", "(1)"],
    ]
    result = parse_rows(rows, ["A2:A3", "C2:C3"])
    assert answers_of(result) == {"1": ["C2"], "2": ["C4"]}


def test_rows_inside_a_vertical_number_merge_belong_to_that_question_even_if_blank():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        [],
        ["", "", "(3)"],
        ["2", "c", "(1)"],
    ]
    # 題號 1 縱向合併 A2:A4：第 3 列雖然空白，仍屬於題號 1
    assert answers_of(parse_rows(rows, ["A2:A4"])) == {"1": ["C2", "C3", "C4"], "2": ["C5"]}


def test_answer_placeholders_in_answer_column_are_not_question_numbers():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "（1）"],
        ["", "b", "（2）"],
    ]
    result = parse_rows(rows, ["A2:A3"])
    assert [q.number for q in result.questions] == ["1"]
    assert answers_of(result) == {"1": ["C2", "C3"]}


def test_placeholders_do_not_become_the_number_column_in_fallback():
    rows = [["1", "題", "（1）"], ["2", "題", "（1）"]]
    result = parse_rows(rows)
    assert [q.number for q in result.questions] == ["1", "2"]
    assert result.layouts[0].number_column == 0


def test_multiple_sheets_keep_sheet_order_and_global_numbering_order():
    first = ("乙", [["題號", "作答"], ["1", "x"], ["2", "x"]], [])
    second = ("甲", [["題號", "作答"], ["3", "x"], ["4", "x"]], [])
    result = parse(snapshot_of_rows(first, second))
    assert [(q.number, q.sheet_name, q.order) for q in result.questions] == [
        ("1", "乙", 1),
        ("2", "乙", 2),
        ("3", "甲", 3),
        ("4", "甲", 4),
    ]
    assert [lay.sheet_name for lay in result.layouts] == ["乙", "甲"]


def test_sheet_without_questions_is_ignored_when_other_sheets_have_some():
    notes = ("說明", [["本頁沒有題目"]], [])
    real = ("學習單", [["題號", "作答"], ["1", ""]], [])
    result = parse(snapshot_of_rows(notes, real))
    assert answers_of(result) == {"1": ["B2"]}
    assert [lay.sheet_name for lay in result.layouts] == ["學習單"]


# ---- 題號格式全清單 ----

NUMBER_FORMATS = [
    ("1", 1),
    ("1.", 1),
    ("1、", 1),
    ("1)", 1),
    ("(1)", 1),
    ("（1）", 1),
    ("Q.1", 1),
    ("Q 1", 1),
    ("Q1", 1),
    ("第 1 題", 1),
    ("第1題", 1),
    ("１", 1),
    ("一", 1),
    ("（一）", 1),
    ("一、", 1),
    ("第一題", 1),
    ("二十三", 23),
    ("十", 10),
    ("十二", 12),
    ("二十", 20),
    ("九十九", 99),
    ("12", 12),
]


@pytest.mark.parametrize("text, value", NUMBER_FORMATS)
def test_question_number_formats(text, value):
    result = parse_rows([["題號", "作答"], [text, ""]])
    assert len(result.questions) == 1
    question = result.questions[0]
    assert question.number_value == value
    assert question.number == normalize_cell(text)


def test_number_value_is_used_for_uniqueness_not_text():
    # `1` 與 `Q1` 與 `第一題` 數值相同；`1` 與 `2` 不同
    rows = [["題號", "作答"], ["1", ""], ["2", ""], ["第三題", ""]]
    assert [q.number_value for q in parse_rows(rows).questions] == [1, 2, 3]


# ---- 表頭比對規則 ----


@pytest.mark.parametrize(
    "number_header, answer_header",
    [
        ("題號", "作答"),
        ("編號", "答案"),
        ("題次", "回答"),
        ("序號", "解答"),
        ("題號", "填答"),
        ("No", "Ans"),
        ("No.", "Answer"),
        ("Question No", "Response"),
        ("Q No", "填答"),
        ("#", "答"),
        ("Q", "作答區"),
        ("題 號", "作 答"),
    ],
)
def test_header_words_detected(number_header, answer_header):
    result = parse_rows([[number_header, answer_header], ["1", "x"]])
    layout = result.layouts[0]
    assert layout.detected_by == "HEADER"
    assert (layout.header_row, layout.number_column, layout.answer_column) == (0, 0, 1)
    assert answers_of(result) == {"1": ["B2"]}


@pytest.mark.parametrize(
    "number_header, answer_header",
    [
        ("Notes", "Answer"),  # Notes 不是 No
        ("題號", "Answering"),  # Answering 不是 Answer／Ans
        ("Number", "作答"),  # 不在關鍵字清單
        ("題號超過十個字的長長長長標題欄位", "作答"),  # 表頭格超過 10 字
        ("題號", "作答區域說明文字很長很長很長"),
        ("QQ", "答案"),  # 單字元關鍵字須整格相等
        ("題號", "答題"),  # 單字元「答」須整格相等；答題不在清單
    ],
)
def test_header_words_not_detected(number_header, answer_header):
    # 沒有合格表頭 → 走備援規則（作答欄 = 題號區域最右欄）
    result = parse_rows([[number_header, answer_header], ["1", "x"]])
    layout = result.layouts[0]
    assert layout.detected_by == "FALLBACK"
    assert layout.header_row is None
    assert answers_of(result) == {"1": ["B2"]}


def test_cell_with_both_number_and_answer_keywords_is_not_a_header():
    rows = [["請依題號作答"], ["1", "x"]]
    result = parse_rows(rows)
    assert result.layouts[0].detected_by == "FALLBACK"


def test_both_keyword_cell_is_not_used_even_next_to_a_real_answer_header():
    # 「請依題號作答」同時含題號與作答關鍵字：若被當成題號表頭，會與右邊的「作答」湊成表頭
    rows = [["請依題號作答", "作答"], ["1", "x"]]
    result = parse_rows(rows)
    assert result.layouts[0].detected_by == "FALLBACK"
    assert result.layouts[0].header_row is None
    # 同理：同時含兩類的格子在右邊，也不能當成作答表頭
    result = parse_rows([["題號", "題號答案"], ["1", "x"]])
    assert result.layouts[0].detected_by == "FALLBACK"


def test_answer_column_must_be_right_of_number_column():
    # 作答在左、題號在右的「表頭」不採用；備援也找不到右側作答欄 → 沒有題目
    with pytest.raises(ImportError) as exc:
        parse_rows([["作答", "題號"], ["", "1"]])
    assert exc.value.code is ImportErrorCode.NO_QUESTIONS_FOUND


# ---- 錯誤案例（T024） ----


def test_no_question_numbers_anywhere():
    snap = snapshot_of_rows(("A", [["隨便寫寫"]], []), ("B", [], []))
    with pytest.raises(ImportError) as exc:
        parse(snap)
    assert exc.value.code is ImportErrorCode.NO_QUESTIONS_FOUND


def test_empty_spreadsheet_has_no_questions():
    with pytest.raises(ImportError) as exc:
        parse(snapshot_of_rows(("A", [], [])))
    assert exc.value.code is ImportErrorCode.NO_QUESTIONS_FOUND


def test_question_without_answer_cell_when_description_merge_covers_answer_column():
    rows = [["題號", "題目", "作答"], ["1", "很長的題目敘述", ""], ["2", "乙", ""]]
    assert details_of(rows, ["B2:C2"]) == ["S!A2：題號 1 沒有作答格"]


def test_duplicate_number_value_with_different_spelling():
    rows = [["題號", "作答"], ["1", ""], ["2", ""], ["Q1", ""]]
    assert details_of(rows) == ["S!A4：題號 Q1 重複（另見 S!A2）"]


def test_duplicate_across_sheets():
    first = ("甲", [["題號", "作答"], ["1", ""]], [])
    second = ("乙", [["題號", "作答"], ["第一題", ""]], [])
    with pytest.raises(ImportError) as exc:
        parse(snapshot_of_rows(first, second))
    assert exc.value.details == ["乙!A2：題號 第一題 重複（另見 甲!A2）"]


def test_unrecognized_content_in_number_column():
    rows = [["題號", "作答"], ["1", ""], ["補充說明", ""], ["2", ""]]
    assert details_of(rows) == ["S!A3：題號欄有無法辨識的內容「補充說明」"]


def test_answer_cell_crossing_two_questions():
    rows = [["題號", "題目", "作答"], ["1", "a", "(1)"], ["2", "b", ""]]
    details = details_of(rows, ["C2:C3"])
    assert "S!C2：作答格跨越題號 1 與 2" in details


def test_more_than_200_questions():
    rows = [["題號", "作答"]] + [[str(i), ""] for i in range(1, 202)]
    details = details_of(rows)
    assert details == ["S!A202：題數 201 超過上限 200"]


def test_exactly_200_questions_is_allowed():
    rows = [["題號", "作答"]] + [[str(i), ""] for i in range(1, 201)]
    assert len(parse_rows(rows).questions) == 200


def test_all_problems_are_listed_at_once_in_sheet_order():
    rows = [
        ["題號", "題目", "作答"],
        ["1", "a", "(1)"],
        ["亂寫", "x", ""],
        ["Q1", "b", "(1)"],
        ["3", "很長的敘述", ""],
    ]
    details = details_of(rows, ["B5:C5"])
    assert "S!A3：題號欄有無法辨識的內容「亂寫」" in details
    assert "S!A4：題號 Q1 重複（另見 S!A2）" in details
    assert "S!A5：題號 3 沒有作答格" in details
    assert len(details) == 3


def test_failure_never_returns_partial_result():
    rows = [["題號", "作答"], ["1", ""], ["亂寫", ""]]
    with pytest.raises(ImportError):
        parse_rows(rows)


# ---- 純函式限制 ----


def test_parser_module_does_not_import_integrations_or_io():
    tree = ast.parse(Path(guided_notes_parser.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = ("integrations", "googleapiclient", "google", "httplib2", "requests", "httpx",
                 "socket", "openpyxl", "anyio", "asyncio", "os", "pathlib", "subprocess")
    for name in imported:
        assert not any(name == f or name.startswith(f + ".") or f in name.split(".")
                       for f in forbidden), name


def test_parser_does_not_hardcode_sheet_name_or_cells():
    # 同一份內容改成不同工作表名稱與位置，結果等價（原則 IV）
    rows = [["題號", "題目", "作答"], ["1", "a", "(1)"], ["2", "b", "(1)"]]
    shifted = [[], [], ["", "題號", "題目", "作答"], ["", "1", "a", "(1)"], ["", "2", "b", "(1)"]]
    plain = parse_rows(rows, name="任意名稱")
    moved = parse_rows(shifted, name="Sheet9")
    assert answers_of(plain) == {"1": ["C2"], "2": ["C3"]}
    assert answers_of(moved) == {"1": ["D4"], "2": ["D5"]}
