"""重新開始需要的清除能力與匯出狀態（data-model「既有物件的修改」「ActivityExportState」）。"""

import dataclasses
from datetime import datetime, timezone

import pytest

from app.domain.activity import utcnow
from app.domain.answer import Answer, DecisionKind, ResultDecision, Submission
from app.domain.export import (
    CellWrite,
    ExportRow,
    LayoutMismatch,
    WritebackCell,
    WritebackPlan,
    WritebackResult,
    WritebackStatus,
    WriteOutcomeUnknown,
)
from app.errors import AppError
from app.services.export_state import ActivityExportState
from tests.answering_helpers import import_rows

NOW = datetime(2026, 11, 25, 6, 30, 5, tzinfo=timezone.utc)


def submission(number="1", group="Group1", seq=1, rank=1) -> Submission:
    return Submission(
        question_number=number,
        group_code=group,
        answers=(Answer(1, "答案"),),
        submitted_by="sid",
        received_seq=seq,
        rank=rank,
        received_at=utcnow(),
    )


# ------------------------------------------------------------ QuestionBank.clear


def test_question_bank_clear(state):
    import_rows(state, [("1", ["a"]), ("2", ["b"])])
    assert state.question_bank.get_question_count() == 2
    state.question_bank.clear()
    assert state.question_bank.current() is None
    assert state.question_bank.get_question_count() == 0
    assert state.question_bank.summary() is None


def test_question_bank_clear_on_an_empty_bank_is_harmless(state):
    state.question_bank.clear()
    assert state.question_bank.current() is None


# ------------------------------------------------------------ SubmissionBook.clear


def test_submission_book_clear_removes_everything_and_restarts_the_counters(state):
    book = state.submission_book
    for group in ("Group1", "Group2", "Group3"):
        seq, rank = book.ranking.assign("1")
        book.add(submission("1", group, seq, rank))
    seq, rank = book.ranking.assign("2")
    book.add(submission("2", "Group1", seq, rank))
    assert len(book.all()) == 4
    assert book.ranking.next_seq == 5

    book.clear()

    assert book.all() == []
    assert book.submissions_of("1") == []
    assert book.submissions_of_group("Group1") == []
    assert book.find("1", "Group1") is None
    assert book.ranking.assign("1") == (1, 1)  # 序號與同題順位都重新從 1 開始
    assert book.ranking.next_seq == 2


def test_submission_book_clear_keeps_the_same_ranking_object(state):
    ranking = state.submission_book.ranking
    state.submission_book.clear()
    assert state.submission_book.ranking is ranking


# ------------------------------------------------------------ ResultDecisionBook.clear


def test_decision_book_clear_removes_decisions_and_unlocks(state):
    import_rows(state, [("1", ["a"]), ("2", ["b"])])
    questions = state.question_bank.current().questions
    book = state.decision_book
    book.init_defaults(questions, state.submission_book)
    book.lock()
    with pytest.raises(AppError) as info:
        book.set(ResultDecision("1", DecisionKind.NO_CORRECT, None, False))
    assert info.value.code == "DECISION_LOCKED"

    book.clear()

    assert book.all() == []
    assert book.get("1") is None
    decision = ResultDecision("1", DecisionKind.NO_CORRECT, None, False)
    book.set(decision)  # 已解除鎖定，可再 set
    assert book.get("1") == decision


# ------------------------------------------------------------ ActivityExportState


def test_export_state_initial_values():
    export = ActivityExportState()
    assert export.csv_exported_at is None
    assert export.writeback_in_progress is False
    assert export.last_writeback is None
    assert export.last_success_at is None


def test_export_state_clear_returns_everything_to_initial_values():
    export = ActivityExportState()
    export.csv_exported_at = NOW
    export.writeback_in_progress = True
    export.last_writeback = object()  # type: ignore[assignment]
    export.last_success_at = NOW
    export.clear()
    assert export.csv_exported_at is None
    assert export.writeback_in_progress is False
    assert export.last_writeback is None
    assert export.last_success_at is None


def test_app_state_has_an_export_state(state):
    assert isinstance(state.export_state, ActivityExportState)
    assert state.export_state.writeback_in_progress is False


# ------------------------------------------------------------ domain/export.py


def make_objects():
    row = ExportRow("1", "Group1", 1, "答案", 1, True, "Group1")
    write = CellWrite("學習單", "G5", "答案")
    cell = WritebackCell("1", 1, "學習單", "G5", "答案", None)
    plan = WritebackPlan(
        spreadsheet_title="題庫",
        cells=[cell],
        skipped_questions=[],
        question_count=1,
        cell_count=1,
        overwrite_count=0,
        last_written_at=None,
    )
    mismatch = LayoutMismatch("1", "題號位置改變")
    result = WritebackResult(
        finished_at=NOW,
        status=WritebackStatus.SUCCEEDED,
        question_count=1,
        cell_count=1,
        written_cells=["學習單!G5"],
        unwritten_cells=[],
        error_code=None,
        message="已寫回 1 題、1 個儲存格",
        service_account_email=None,
        mismatches=[],
    )
    return {"row": row, "write": write, "cell": cell, "plan": plan, "mismatch": mismatch, "result": result}


@pytest.mark.parametrize("name", ["row", "write", "cell", "plan", "mismatch", "result"])
def test_export_value_objects_are_frozen_dataclasses(name):
    obj = make_objects()[name]
    assert dataclasses.is_dataclass(obj)
    first_field = dataclasses.fields(obj)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, first_field, "changed")


def test_writeback_status_has_exactly_three_members():
    assert {s.name for s in WritebackStatus} == {"SUCCEEDED", "FAILED", "INTERRUPTED"}


def test_export_row_fields_follow_data_model():
    assert [f.name for f in dataclasses.fields(ExportRow)] == [
        "question_number",
        "group_code",
        "cell_index",
        "answer",
        "rank",
        "is_winner",
        "question_decision",
    ]


def test_export_row_allows_empty_values_for_a_question_nobody_answered():
    row = ExportRow("4", None, None, None, None, False, "無人答對")
    assert (row.group_code, row.cell_index, row.answer, row.rank) == (None, None, None, None)


def test_succeeded_result_cannot_have_unwritten_cells():
    with pytest.raises(ValueError):
        dataclasses.replace(make_objects()["result"], unwritten_cells=["學習單!G6"])


def test_failed_result_cannot_have_written_cells():
    base = make_objects()["result"]
    with pytest.raises(ValueError):
        dataclasses.replace(base, status=WritebackStatus.FAILED, unwritten_cells=["學習單!G5"])
    ok = dataclasses.replace(
        base, status=WritebackStatus.FAILED, written_cells=[], unwritten_cells=["學習單!G5"]
    )
    assert ok.status is WritebackStatus.FAILED


def test_interrupted_result_may_have_both_lists():
    base = make_objects()["result"]
    interrupted = dataclasses.replace(
        base,
        status=WritebackStatus.INTERRUPTED,
        written_cells=["學習單!G5"],
        unwritten_cells=["學習單!G6"],
    )
    assert interrupted.written_cells == ["學習單!G5"]


def test_write_outcome_unknown_is_an_exception():
    assert issubclass(WriteOutcomeUnknown, Exception)
    with pytest.raises(WriteOutcomeUnknown):
        raise WriteOutcomeUnknown()
