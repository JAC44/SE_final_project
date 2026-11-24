"""送出的並發性質（research R1–R3，SC-003、SC-004）：順位不重複、同組只成功一次、與結束搶答不交錯。"""

import asyncio

import pytest

from app.domain.phase import ActivityPhase
from app.services.submission_service import SubmitRejection
from app.state import AppState
from tests.answering_helpers import import_rows, set_phase

pytestmark = pytest.mark.anyio

REPEAT = 100
GROUP_COUNT = 10


def fresh_state(questions) -> AppState:
    """每次重複都建立全新的 AppState：互不影響。"""
    state = AppState()
    import_rows(state, questions)
    set_phase(state, ActivityPhase.ANSWERING)
    return state


async def test_10_groups_submit_same_question_at_once_100_times():
    for _ in range(REPEAT):
        state = fresh_state([("1", ["a"])])
        students = [state.session_registry.create_student(f"Group{i}") for i in range(1, 11)]

        results = await asyncio.gather(
            *(
                state.submission_service.submit(s, "1", [f"答案 {s.group_code}"])
                for s in students
            )
        )

        assert sorted(r.rank for r in results) == list(range(1, 11))
        assert len({r.rank for r in results}) == GROUP_COUNT
        stored = state.submission_book.submissions_of("1")
        assert [s.rank for s in stored] == list(range(1, 11))
        seqs = [s.received_seq for s in stored]
        assert seqs == sorted(seqs) and len(set(seqs)) == GROUP_COUNT
        assert seqs == list(range(seqs[0], seqs[0] + GROUP_COUNT))  # 嚴格遞增、與 rank 順序一致
        assert {s.group_code for s in stored} == {f"Group{i}" for i in range(1, 11)}


async def test_5_members_of_one_group_submit_same_question_at_once_100_times():
    for _ in range(REPEAT):
        state = fresh_state([("1", ["a"])])
        members = [state.session_registry.create_student("Group1") for _ in range(5)]

        results = await asyncio.gather(
            *(
                state.submission_service.submit(m, "1", [f"成員 {i} 的答案"])
                for i, m in enumerate(members)
            ),
            return_exceptions=True,
        )

        accepted = [r for r in results if not isinstance(r, BaseException)]
        rejected = [r for r in results if isinstance(r, BaseException)]
        assert len(accepted) == 1
        assert len(rejected) == 4
        assert all(
            isinstance(r, SubmitRejection) and r.code == "ALREADY_SUBMITTED" for r in rejected
        )
        stored = state.submission_book.submissions_of("1")
        assert len(stored) == 1
        assert stored[0] is accepted[0]
        assert stored[0].answers[0].text == accepted[0].answers[0].text
        assert stored[0].rank == 1
        assert stored[0].submitted_by in {m.session_id for m in members}


@pytest.mark.parametrize("end_position", [0, 1, 5, 10, 15, 20])
async def test_submissions_interleaved_with_end_answering(end_position):
    """20 筆送出（10 組 × 2 題）與 1 次結束搶答交錯；結束前接受的保有順位，結束後的全部被拒。"""
    state = fresh_state([("1", ["a"]), ("2", ["b"])])
    students = [state.session_registry.create_student(f"Group{i}") for i in range(1, 11)]
    coroutines: list = [
        state.submission_service.submit(s, number, ["答案"])
        for number in ("1", "2")
        for s in students
    ]
    end_coroutine = state.phase_manager.end_answering()
    coroutines.insert(end_position, end_coroutine)
    # 依列表順序建立工作：鎖是先進先出，所以結束搶答正好排在第 end_position 個
    tasks = [asyncio.ensure_future(c) for c in coroutines]
    end = tasks[end_position]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    submit_results = [r for t, r in zip(tasks, results, strict=True) if t is not end]
    accepted = [r for r in submit_results if not isinstance(r, BaseException)]
    rejected = [r for r in submit_results if isinstance(r, BaseException)]
    assert all(
        isinstance(r, SubmitRejection) and r.code == "ANSWERING_CLOSED" for r in rejected
    ), rejected
    assert len(accepted) + len(rejected) == 20
    # 鎖是先進先出：排在結束搶答之前的送出全部被接受，之後的全部被拒
    assert len(accepted) == end_position
    assert state.activity.phase is ActivityPhase.ENDED

    for number in ("1", "2"):
        ranks = [s.rank for s in state.submission_book.submissions_of(number)]
        assert ranks == list(range(1, len(ranks) + 1))  # 連續、無跳號
    assert len(state.submission_book.all()) == len(accepted)  # 結束後沒有新增提交


async def test_late_submission_after_end_does_not_change_the_book():
    state = fresh_state([("1", ["a"])])
    s = state.session_registry.create_student("Group1")
    await state.submission_service.submit(s, "1", ["a"])
    await state.phase_manager.end_answering()
    before = state.submission_book.all()
    other = state.session_registry.create_student("Group2")
    with pytest.raises(SubmitRejection) as info:
        await state.submission_service.submit(other, "1", ["b"])
    assert info.value.code == "ANSWERING_CLOSED"
    assert state.submission_book.all() == before


async def test_service_interface_accepts_no_time_or_rank_parameters():
    import inspect

    state = AppState()
    assert list(inspect.signature(state.submission_service.submit).parameters) == [
        "member",
        "number",
        "texts",
    ]
