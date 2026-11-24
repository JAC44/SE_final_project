"""SubmissionService.submit：階段 → 題號 → 本組已送出 → 格數 → 每格驗證 → 序號與順位 → 單一寫入（research R2）。"""

import dataclasses
import json
from pathlib import Path

import pytest

from app.domain.answer import Submission
from app.domain.phase import ActivityPhase
from app.services.submission_service import SubmitRejection
from tests.answering_helpers import import_rows, import_sample, set_phase
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE

pytestmark = pytest.mark.anyio

CASES = {
    c["name"]: c
    for c in json.loads(
        (Path(__file__).resolve().parents[1] / "fixtures" / "grapheme_cases.json").read_text(
            encoding="utf-8"
        )
    )
}


def repeated(case_name: str) -> str:
    return "".join(p["text"] * p["count"] for p in CASES[case_name]["repeat"])


@pytest.fixture
def answering(state):
    """題組版範本（題 1、2 各 2 格，題 3、4 各 1 格），搶答中。"""
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)
    return state


def book_state(state):
    """SubmissionBook 的完整可比較內容：所有提交、下一個序號、每組已送出的題目。"""
    book = state.submission_book
    return (
        book.all(),
        book.ranking.next_seq,
        {g: book.submissions_of_group(g) for g in ("Group1", "Group2", "Group3")},
    )


async def submit(state, student, number, texts):
    return await state.submission_service.submit(student, number, texts)


async def rejection_of(state, student, number, texts) -> SubmitRejection:
    with pytest.raises(SubmitRejection) as info:
        await submit(state, student, number, texts)
    return info.value


# ------------------------------------------------------------ 階段檢查


@pytest.mark.parametrize(
    ("phase", "code"),
    [
        (ActivityPhase.PREPARING, "ANSWERING_NOT_OPEN"),
        (ActivityPhase.ENDED, "ANSWERING_CLOSED"),
        (ActivityPhase.RESULT_PUBLISHED, "ANSWERING_CLOSED"),
    ],
)
async def test_submit_outside_answering_is_rejected_with_phase(
    answering, make_student_session, phase, code
):
    set_phase(answering, phase)
    rejection = await rejection_of(answering, make_student_session("Group1"), "1", ["a", "b"])
    assert rejection.code == code
    assert rejection.phase == phase.name
    assert answering.submission_book.all() == []


# ------------------------------------------------------------ 檢查順序（research R2）


async def test_phase_error_wins_over_blank_content(answering, make_student_session):
    set_phase(answering, ActivityPhase.ENDED)
    rejection = await rejection_of(answering, make_student_session("Group1"), "1", ["", ""])
    assert rejection.code == "ANSWERING_CLOSED"


async def test_unknown_question_number(answering, make_student_session):
    rejection = await rejection_of(answering, make_student_session("Group1"), "99", ["a"])
    assert rejection.code == "QUESTION_NOT_FOUND"


async def test_unknown_question_wins_over_blank_content(answering, make_student_session):
    rejection = await rejection_of(answering, make_student_session("Group1"), "99", [""])
    assert rejection.code == "QUESTION_NOT_FOUND"


async def test_already_submitted_wins_over_blank_content(answering, make_student_session):
    s1, s2 = make_student_session("Group1"), make_student_session("Group1")
    await submit(answering, s1, "1", ["a", "b"])
    rejection = await rejection_of(answering, s2, "1", ["", ""])
    assert rejection.code == "ALREADY_SUBMITTED"


async def test_already_submitted_wins_over_cell_count_mismatch(answering, make_student_session):
    s1, s2 = make_student_session("Group1"), make_student_session("Group1")
    await submit(answering, s1, "1", ["a", "b"])
    rejection = await rejection_of(answering, s2, "1", ["only one"])
    assert rejection.code == "ALREADY_SUBMITTED"


@pytest.mark.parametrize("texts", [["only one"], ["a", "b", "c"], []])
async def test_cell_count_mismatch_reports_expected(answering, make_student_session, texts):
    rejection = await rejection_of(answering, make_student_session("Group1"), "1", texts)
    assert rejection.code == "CELL_COUNT_MISMATCH"
    assert rejection.expected == 2


async def test_cell_count_mismatch_wins_over_blank_content(answering, make_student_session):
    rejection = await rejection_of(answering, make_student_session("Group1"), "1", [""])
    assert rejection.code == "CELL_COUNT_MISMATCH"


# ------------------------------------------------------------ 整題拒絕、不留部分資料

REJECT_CASES = [
    pytest.param(["第一格有填", "  　\n"], "INCOMPLETE_ANSWER", [2], [], id="第2格只有空白"),
    pytest.param(["", ""], "INCOMPLETE_ANSWER", [1, 2], [], id="兩格皆空"),
    pytest.param(
        [repeated("201_cjk_is_201"), "第二格有填"], "ANSWER_TOO_LONG", [], [1], id="第1格201字"
    ),
    pytest.param(
        ["", repeated("201_cjk_is_201")], "INCOMPLETE_ANSWER", [1], [2], id="一格空一格過長"
    ),
    pytest.param(
        [repeated("201_cjk_is_201"), repeated("201_cjk_is_201")],
        "ANSWER_TOO_LONG",
        [],
        [1, 2],
        id="兩格皆過長",
    ),
]


@pytest.mark.parametrize(("texts", "code", "empty", "too_long"), REJECT_CASES)
async def test_invalid_content_rejects_whole_question_and_changes_nothing(
    answering, make_student_session, texts, code, empty, too_long
):
    # 先有他組與本組其他題的提交，確認「完全相同」不是因為本來就是空的
    await submit(answering, make_student_session("Group2"), "1", ["x", "y"])
    await submit(answering, make_student_session("Group1"), "3", ["z"])
    before = book_state(answering)

    rejection = await rejection_of(answering, make_student_session("Group1"), "1", texts)

    assert rejection.code == code
    assert rejection.empty_cells == empty
    assert rejection.too_long_cells == too_long
    assert book_state(answering) == before
    assert answering.submission_book.find("1", "Group1") is None


# ------------------------------------------------------------ 可接受的邊界與正規化


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(repeated("200_family_emoji_is_exactly_200"), id="200個家庭表情"),
        pytest.param(repeated("199_cjk_plus_skin_tone_emoji_is_exactly_200"), id="199中加膚色表情"),
        pytest.param("中" * 200, id="200個中"),
    ],
)
async def test_exactly_200_graphemes_is_accepted(answering, make_student_session, text):
    submission = await submit(answering, make_student_session("Group1"), "3", [text])
    assert submission.answers[0].text == text


async def test_surrounding_whitespace_is_not_counted_and_not_saved(answering, make_student_session):
    padded = "  " + "中" * 200 + "　"
    submission = await submit(answering, make_student_session("Group1"), "3", [padded])
    assert submission.answers[0].text == "中" * 200


async def test_saved_answers_are_normalized_and_keep_inner_whitespace(
    answering, make_student_session
):
    submission = await submit(
        answering, make_student_session("Group1"), "1", ["\n 第一行\r\n第二行 \t", "ＡＢ，"]
    )
    assert [a.text for a in submission.answers] == ["第一行\n第二行", "ＡＢ，"]
    assert [a.sub_index for a in submission.answers] == [1, 2]


async def test_201_graphemes_after_strip_is_rejected(answering, make_student_session):
    rejection = await rejection_of(
        answering, make_student_session("Group1"), "3", ["中" * 201 + "  "]
    )
    assert rejection.code == "ANSWER_TOO_LONG"
    assert rejection.too_long_cells == [1]


# ------------------------------------------------------------ 接受後：不可變、序號與順位


async def test_accepted_submission_is_immutable_and_records_the_submitter(
    answering, make_student_session
):
    student = make_student_session("Group2")
    submission = await submit(answering, student, "1", ["a", "b"])
    assert isinstance(submission, Submission)
    assert submission.question_number == "1"
    assert submission.group_code == "Group2"
    assert submission.submitted_by == student.session_id
    assert answering.submission_book.find("1", "Group2") is submission
    with pytest.raises(dataclasses.FrozenInstanceError):
        submission.rank = 99  # type: ignore[misc]


async def test_received_seq_is_global_and_rank_is_per_question(answering, make_student_session):
    g1, g2, g3 = (make_student_session(g) for g in ("Group1", "Group2", "Group3"))
    a = await submit(answering, g1, "1", ["a", "b"])
    b = await submit(answering, g2, "1", ["a", "b"])
    c = await submit(answering, g1, "2", ["a", "b"])
    d = await submit(answering, g3, "1", ["a", "b"])
    e = await submit(answering, g2, "2", ["a", "b"])

    assert [s.received_seq for s in (a, b, c, d, e)] == [1, 2, 3, 4, 5]
    assert [s.rank for s in (a, b, d)] == [1, 2, 3]  # 題 1
    assert [s.rank for s in (c, e)] == [1, 2]  # 題 2
    assert [s.group_code for s in answering.submission_book.submissions_of("1")] == [
        "Group1",
        "Group2",
        "Group3",
    ]
    assert answering.submission_book.ranking.next_seq == 6


async def test_submissions_of_group_follow_question_order(answering, make_student_session):
    g1 = make_student_session("Group1")
    await submit(answering, g1, "3", ["c"])
    await submit(answering, g1, "1", ["a", "b"])
    assert [s.question_number for s in answering.submission_book.submissions_of_group("Group1")] == [
        "1",
        "3",
    ]


async def test_same_group_can_submit_each_question_once(answering, make_student_session):
    g1a, g1b = make_student_session("Group1"), make_student_session("Group1")
    await submit(answering, g1a, "1", ["a", "b"])
    await submit(answering, g1b, "2", ["a", "b"])  # 另一題可由同組另一人送出
    rejection = await rejection_of(answering, g1b, "1", ["x", "y"])
    assert rejection.code == "ALREADY_SUBMITTED"


async def test_client_supplied_time_or_rank_cannot_be_passed(answering, make_student_session):
    # 服務介面只有 (member, number, texts)：沒有任何時間或順位參數
    import inspect

    params = list(inspect.signature(answering.submission_service.submit).parameters)
    assert params == ["member", "number", "texts"]


async def test_rejection_does_not_consume_a_sequence_number(answering, make_student_session):
    g1 = make_student_session("Group1")
    await rejection_of(answering, g1, "1", ["", ""])
    first = await submit(answering, g1, "1", ["a", "b"])
    assert first.received_seq == 1
    assert first.rank == 1
