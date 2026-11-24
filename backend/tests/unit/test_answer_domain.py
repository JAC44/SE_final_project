"""答案領域物件（data-model「值物件」、research R5）。"""

import dataclasses
from datetime import datetime, timezone

import pytest

from app.domain.answer import (
    MAX_ANSWER_LENGTH,
    Answer,
    ConfirmedResult,
    DecisionKind,
    ResultDecision,
    Submission,
    normalize_answer,
)


def test_max_answer_length_is_200():
    assert MAX_ANSWER_LENGTH == 200


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("答案", "答案"),
        ("  答案  ", "答案"),
        ("　　答案　", "答案"),  # 全形空白
        ("\t答案\t", "答案"),
        ("\n\n答案\n", "答案"),
        ("a\r\nb", "a\nb"),  # CRLF → LF
        ("a\rb", "a\nb"),  # 單獨 CR → LF
        ("  第一行\r\n第二行  ", "第一行\n第二行"),
        ("a  b", "a  b"),  # 中間空白保留
        ("a\n\nb", "a\n\nb"),  # 中間換行保留
        ("a　b", "a　b"),  # 中間全形空白保留
        ("", ""),
        ("   　\n\t ", ""),  # 全空白 → 空字串
    ],
)
def test_normalize_answer(raw, expected):
    assert normalize_answer(raw) == expected


def test_normalize_answer_does_not_apply_nfkc():
    assert normalize_answer("ＡＢＣ，") == "ＡＢＣ，"  # Ａ Ｂ Ｃ ，
    assert normalize_answer("é") == "é"
    assert normalize_answer("é") == "é"  # 組合重音不被合併


def test_answer_is_frozen():
    answer = Answer(1, "x")
    with pytest.raises(dataclasses.FrozenInstanceError):
        answer.text = "y"  # type: ignore[misc]


def test_submission_is_frozen():
    sub = Submission(
        question_number="1",
        group_code="Group1",
        answers=(Answer(1, "x"),),
        submitted_by="sid",
        received_seq=1,
        rank=1,
        received_at=datetime(2026, 11, 24, tzinfo=timezone.utc),
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        sub.rank = 2  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        sub.answers = ()  # type: ignore[misc]


def test_result_decision_is_frozen():
    decision = ResultDecision("1", DecisionKind.WINNER, "Group1", True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        decision.winner_group = "Group2"  # type: ignore[misc]


def test_confirmed_result_is_frozen():
    decision = ResultDecision("1", DecisionKind.NO_CORRECT, None, True)
    result = ConfirmedResult("1", decision, None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.winner_answers = ()  # type: ignore[misc]


def test_decision_kind_has_exactly_winner_and_no_correct():
    assert {k.name for k in DecisionKind} == {"WINNER", "NO_CORRECT"}


def test_submission_fields_follow_data_model():
    assert [f.name for f in dataclasses.fields(Submission)] == [
        "question_number",
        "group_code",
        "answers",
        "submitted_by",
        "received_seq",
        "rank",
        "received_at",
    ]
