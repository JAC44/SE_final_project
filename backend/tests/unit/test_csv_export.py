"""CSV 匯出（contracts/csv-format.md、research R6、R7）：欄位、排序、BOM、引號、防公式注入、檔名。

防注入只屬於 CSV 路徑；寫回路徑另有對照測試（test_writeback_service.py）確認**不**加單引號。
"""

import csv
import io
from datetime import datetime, timezone

import pytest

from app.domain.answer import Answer, DecisionKind, ResultDecision, Submission
from app.domain.export import ExportRow
from app.services.csv_export import (
    build_rows,
    content_disposition,
    filename,
    guard_formula,
    to_csv_bytes,
)

HEADER = ["題號", "組別", "作答格序號", "答案", "搶答順位", "是否勝出", "本題判定"]
NOW = datetime(2026, 11, 25, 14, 30, 5)
STAMP = datetime(2026, 11, 25, 6, 30, 5, tzinfo=timezone.utc)


def sub(number, group, rank, *texts):
    return Submission(
        question_number=number,
        group_code=group,
        answers=tuple(Answer(i, t) for i, t in enumerate(texts, start=1)),
        submitted_by="secret-session-id",
        received_seq=rank,
        rank=rank,
        received_at=STAMP,
    )


def winner(number, group):
    return ResultDecision(number, DecisionKind.WINNER, group, False)


def no_correct(number):
    return ResultDecision(number, DecisionKind.NO_CORRECT, None, False)


QUESTIONS = ["1", "2", "3", "4"]
SUBMISSIONS = {
    "1": [sub("1", "Group2", 1, "中央處理器", "OS"), sub("1", "Group1", 2, "CPU", "作業系統")],
    "2": [sub("2", "Group3", 1, "=SUM(A1:A3)")],
    "3": [sub("3", "Group1", 1, "第一行\n第二行"), sub("3", "Group2", 2, '他說"你好"，然後')],
    "4": [],
}
DECISIONS = {
    "1": winner("1", "Group1"),
    "2": no_correct("2"),
    "3": winner("3", "Group1"),
    "4": no_correct("4"),
}


def rows():
    return build_rows(QUESTIONS, SUBMISSIONS, DECISIONS)


def parse(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


# ------------------------------------------------------------ build_rows


def test_build_rows_orders_by_question_then_rank_then_cell():
    assert [(r.question_number, r.group_code, r.cell_index) for r in rows()] == [
        ("1", "Group2", 1),
        ("1", "Group2", 2),
        ("1", "Group1", 1),
        ("1", "Group1", 2),
        ("2", "Group3", 1),
        ("3", "Group1", 1),
        ("3", "Group2", 1),
        ("4", None, None),
    ]


def test_build_rows_sorts_by_rank_even_if_the_input_is_not_sorted():
    shuffled = {"1": list(reversed(SUBMISSIONS["1"]))}
    result = build_rows(["1"], shuffled, {"1": winner("1", "Group1")})
    assert [r.group_code for r in result] == ["Group2", "Group2", "Group1", "Group1"]
    assert [r.rank for r in result] == [1, 1, 2, 2]


def test_build_rows_takes_rank_from_the_submission_not_from_position():
    odd = {"1": [sub("1", "Group1", 5, "a"), sub("1", "Group2", 9, "b")]}
    result = build_rows(["1"], odd, {"1": winner("1", "Group1")})
    assert [r.rank for r in result] == [5, 9]  # 順位取自伺服器資料，不是 1、2


def test_build_rows_marks_the_winner_group_and_the_decision_column():
    by_key = {(r.question_number, r.group_code, r.cell_index): r for r in rows()}
    assert by_key[("1", "Group1", 1)].is_winner is True
    assert by_key[("1", "Group1", 2)].is_winner is True
    assert by_key[("1", "Group2", 1)].is_winner is False
    assert {r.question_decision for r in rows() if r.question_number == "1"} == {"Group1"}


def test_question_marked_no_correct_has_no_winner_even_if_groups_answered():
    q2 = [r for r in rows() if r.question_number == "2"]
    assert [(r.group_code, r.is_winner, r.question_decision) for r in q2] == [
        ("Group3", False, "無人答對")
    ]


def test_question_nobody_answered_gets_exactly_one_empty_row():
    q4 = [r for r in rows() if r.question_number == "4"]
    assert q4 == [ExportRow("4", None, None, None, None, False, "無人答對")]


def test_build_rows_count_follows_sc_001():
    expected = sum(len(s.answers) for subs in SUBMISSIONS.values() for s in subs) + 1
    assert len(rows()) == expected == 8


def test_build_rows_never_exposes_session_ids_or_sequence_numbers():
    for row in rows():
        assert "secret-session-id" not in repr(row)
        assert not hasattr(row, "received_seq") and not hasattr(row, "submitted_by")


# ------------------------------------------------------------ guard_formula（12 個案例）

# (值, 放在哪一欄, CSV 中的欄位原文)
INJECTION_CASES = [
    pytest.param("=SUM(A1:A3)", "answer", "'=SUM(A1:A3)", id="等號"),
    pytest.param("+1", "answer", "'+1", id="加號"),
    pytest.param("-5", "answer", "'-5", id="減號無數字例外"),
    pytest.param("@cmd", "answer", "'@cmd", id="at"),
    pytest.param("\tx", "answer", "'\tx", id="Tab"),
    pytest.param("\rx", "answer", "\"'\rx\"", id="CR"),
    pytest.param("\nx", "answer", "\"'\nx\"", id="LF"),
    pytest.param('=A1,"x"', "answer", '"\'=A1,""x"""', id="先防注入再引號"),
    pytest.param("＝1", "answer", "＝1", id="全形不處理"),
    pytest.param("a=1", "answer", "a=1", id="只看開頭"),
    pytest.param("-G1", "group", "'-G1", id="組別欄"),
    pytest.param("+1", "number", "'+1", id="題號欄"),
]


@pytest.mark.parametrize(("value", "column", "expected_field"), INJECTION_CASES)
def test_formula_injection_cases_in_the_raw_csv_text(value, column, expected_field):
    row = ExportRow(
        question_number=value if column == "number" else "1",
        group_code=value if column == "group" else "Group1",
        cell_index=1,
        answer=value if column == "answer" else "ok",
        rank=1,
        is_winner=True,
        question_decision="Group1",
    )
    text = to_csv_bytes([row]).decode("utf-8-sig")
    body = text.split("\r\n", 1)[1]
    assert expected_field in body


@pytest.mark.parametrize("char", ["=", "+", "-", "@", "\t", "\r", "\n"])
def test_guard_formula_prefixes_every_dangerous_leading_character(char):
    assert guard_formula(f"{char}x") == f"'{char}x"


@pytest.mark.parametrize("value", ["", "x", "a=1", "1+1", "＝1", "＋1", "'=1", " =1"])
def test_guard_formula_leaves_other_values_alone(value):
    assert guard_formula(value) == value


def test_guard_formula_applies_to_decision_column_too():
    row = ExportRow("1", "G", 1, "a", 1, False, "=cmd")
    assert parse(to_csv_bytes([row]))[1][6] == "'=cmd"


def test_integer_and_fixed_columns_are_not_guarded():
    row = ExportRow("1", "G", 1, "a", 1, True, "G")
    values = parse(to_csv_bytes([row]))[1]
    assert values[2] == "1" and values[4] == "1" and values[5] == "是"


# ------------------------------------------------------------ to_csv_bytes


def test_csv_starts_with_utf8_bom():
    data = to_csv_bytes(rows())
    assert data[:3] == b"\xef\xbb\xbf"
    assert data[3:6] != b"\xef\xbb\xbf"  # 只有一個 BOM


def test_csv_header_and_line_terminator():
    data = to_csv_bytes(rows())
    text = data.decode("utf-8")
    assert text.startswith("﻿題號,組別,作答格序號,答案,搶答順位,是否勝出,本題判定\r\n")
    assert text.endswith("\r\n")
    assert parse(data)[0] == HEADER


def test_csv_quotes_fields_with_comma_quote_and_newline():
    data = to_csv_bytes(rows())
    text = data.decode("utf-8")
    assert '"第一行\n第二行"' in text  # 欄位內換行保留，整欄加雙引號
    assert '"他說""你好""，然後"' in text  # 內部雙引號重複
    assert "'=SUM(A1:A3)" in text and '"\'=SUM(A1:A3)"' not in text  # 沒有逗號就不加引號


def test_csv_reads_back_with_seven_columns_per_row():
    parsed = parse(to_csv_bytes(rows()))
    assert len(parsed) == 1 + 8
    assert all(len(r) == 7 for r in parsed)
    assert parsed[1] == ["1", "Group2", "1", "中央處理器", "1", "否", "Group1"]
    assert parsed[3] == ["1", "Group1", "1", "CPU", "2", "是", "Group1"]
    assert parsed[5] == ["2", "Group3", "1", "'=SUM(A1:A3)", "1", "否", "無人答對"]
    assert parsed[6][3] == "第一行\n第二行"
    assert parsed[7][3] == '他說"你好"，然後'
    assert parsed[8] == ["4", "", "", "", "", "否", "無人答對"]


def test_csv_without_rows_is_just_the_header():
    assert parse(to_csv_bytes([])) == [HEADER]


# ------------------------------------------------------------ 檔名


def test_filename_pair_for_a_fixed_time():
    assert filename(NOW) == ("搶答結果_20261125-143005.csv", "quiz-results_20261125-143005.csv")


def test_content_disposition_is_exactly_the_documented_header():
    assert content_disposition(NOW) == (
        'attachment; filename="quiz-results_20261125-143005.csv"; '
        "filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv"
    )


def test_filename_uses_the_given_time_not_the_current_time():
    other = datetime(2030, 1, 2, 3, 4, 5)
    assert filename(other)[1] == "quiz-results_20300102-030405.csv"
