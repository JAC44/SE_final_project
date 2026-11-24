"""結果確認：預設判定、改選／標記、後到者生效、公布時採用最新判定、公布後鎖定（research R8、R9）。"""

import asyncio

import pytest

from app.domain.answer import ConfirmedResult, DecisionKind, ResultDecision
from app.domain.phase import ActivityPhase
from app.errors import AppError
from app.state import AppState
from tests.answering_helpers import import_rows

pytestmark = pytest.mark.anyio

QUESTIONS = [("1", ["甲"]), ("2", ["乙"]), ("3", ["丙", "丁"]), ("4", ["戊"])]


def new_state() -> AppState:
    state = AppState()
    import_rows(state, QUESTIONS)
    return state


def student(state, group):
    return state.session_registry.create_student(group)


async def submit(state, group, number, texts):
    return await state.submission_service.submit(student(state, group), number, texts)


async def answering_state() -> AppState:
    state = new_state()
    await state.phase_manager.open_answering()
    return state


async def ended_state() -> AppState:
    """題 1：Group1(1)、Group2(2)、Group3(3) 送出；題 3：只有 Group2 送出；題 2、4 沒有提交。"""
    state = await answering_state()
    for group in ("Group1", "Group2", "Group3"):
        await submit(state, group, "1", [f"{group}-答案"])
    await submit(state, "Group2", "3", ["二-丙", "二-丁"])
    await state.phase_manager.end_answering()
    return state


async def published_state() -> AppState:
    state = await ended_state()
    await state.phase_manager.publish_result()
    return state


def decision_tuple(d: ResultDecision):
    return (d.question_number, d.kind, d.winner_group, d.is_default)


def snapshot(state):
    return [decision_tuple(d) for d in state.decision_book.all()]


class PushCounter:
    """計算 answer_broadcaster.push_views 被呼叫幾次、對象各有幾個。"""

    def __init__(self, state):
        self.calls: list[int] = []
        original = state.answer_broadcaster.push_views

        async def counting(targets):
            self.calls.append(len(targets))
            await original(targets)

        state.answer_broadcaster.push_views = counting


# ------------------------------------------------------------ 預設判定


async def test_defaults_are_rank_one_group_or_no_correct():
    state = await ended_state()
    assert snapshot(state) == [
        ("1", DecisionKind.WINNER, "Group1", True),
        ("2", DecisionKind.NO_CORRECT, None, True),
        ("3", DecisionKind.WINNER, "Group2", True),
        ("4", DecisionKind.NO_CORRECT, None, True),
    ]


async def test_no_decisions_exist_before_the_answering_ends():
    state = await answering_state()
    assert state.decision_book.all() == []


# ------------------------------------------------------------ 階段限制


@pytest.mark.parametrize("phase", ["PREPARING", "ANSWERING", "RESULT_PUBLISHED"])
async def test_set_decision_outside_ended_is_locked(phase):
    state = {
        "PREPARING": new_state,
        "ANSWERING": answering_state,
        "RESULT_PUBLISHED": published_state,
    }[phase]()
    state = await state if asyncio.iscoroutine(state) else state
    before = snapshot(state)
    with pytest.raises(AppError) as info:
        await state.result_service.set_decision("1", DecisionKind.NO_CORRECT, None)
    err = info.value
    assert err.code == "DECISION_LOCKED"
    assert err.status == 409
    assert err.extra == {"phase": phase}
    assert err.message == f"目前階段為「{ActivityPhase[phase].display_name}」，無法變更判定"
    assert snapshot(state) == before


# ------------------------------------------------------------ 內容檢查


async def test_group_that_did_not_submit_is_rejected():
    state = await ended_state()
    before = snapshot(state)
    for number, group in [("1", "Group4"), ("2", "Group1"), ("3", "Group1")]:
        with pytest.raises(AppError) as info:
            await state.result_service.set_decision(number, DecisionKind.WINNER, group)
        assert info.value.code == "GROUP_NOT_SUBMITTED"
        assert info.value.status == 422
    assert snapshot(state) == before


async def test_winner_without_a_group_is_rejected():
    state = await ended_state()
    with pytest.raises(AppError) as info:
        await state.result_service.set_decision("1", DecisionKind.WINNER, None)
    assert info.value.code == "GROUP_NOT_SUBMITTED"


async def test_no_correct_on_a_question_without_submissions_is_allowed_but_unchanged():
    state = await ended_state()
    counter = PushCounter(state)
    result = await state.result_service.set_decision("2", DecisionKind.NO_CORRECT, None)
    assert result.changed is False
    assert result.decision.is_default is True  # 沒有變更：仍是預設
    assert counter.calls == []


async def test_unknown_question_number():
    state = await ended_state()
    with pytest.raises(AppError) as info:
        await state.result_service.set_decision("99", DecisionKind.NO_CORRECT, None)
    assert info.value.code == "QUESTION_NOT_FOUND"
    assert info.value.status == 404


async def test_same_as_current_is_unchanged_and_pushes_nothing():
    state = await ended_state()
    counter = PushCounter(state)
    result = await state.result_service.set_decision("1", DecisionKind.WINNER, "Group1")
    assert result.changed is False
    assert decision_tuple(result.decision) == ("1", DecisionKind.WINNER, "Group1", True)
    assert counter.calls == []


async def test_change_and_mark_no_correct_push_only_to_teachers():
    state = await ended_state()
    teachers = [state.session_registry.create_teacher() for _ in range(2)]
    seen: list[list] = []
    original = state.answer_broadcaster.push_views

    async def spy(targets):
        seen.append(list(targets))
        await original(targets)

    state.answer_broadcaster.push_views = spy
    # 沒有 WebSocket 的老師不在 teachers() 內：補上假連線再比對對象
    class Sock:
        async def send_json(self, message):
            pass

    for t in teachers:
        t.websocket = Sock()
    result = await state.result_service.set_decision("1", DecisionKind.WINNER, "Group3")
    assert result.changed is True
    assert decision_tuple(result.decision) == ("1", DecisionKind.WINNER, "Group3", False)
    await state.result_service.set_decision("1", DecisionKind.NO_CORRECT, None)
    assert snapshot(state)[0] == ("1", DecisionKind.NO_CORRECT, None, False)
    assert len(seen) == 2
    for targets in seen:
        assert {t.session_id for t in targets} == {t.session_id for t in teachers}


# ------------------------------------------------------------ 順位不受判定影響（FR-016）


async def test_changing_decisions_never_touches_rank_or_sequence():
    state = await ended_state()

    def ranks():
        return [(s.group_code, s.rank, s.received_seq) for s in state.submission_book.submissions_of("1")]

    before = ranks()
    assert [r[1] for r in before] == [1, 2, 3]
    all_before = state.submission_book.all()
    for kind, group in [
        (DecisionKind.WINNER, "Group2"),
        (DecisionKind.WINNER, "Group3"),
        (DecisionKind.NO_CORRECT, None),
        (DecisionKind.WINNER, "Group1"),
    ]:
        await state.result_service.set_decision("1", kind, group)
        assert ranks() == before
        assert state.submission_book.all() == all_before
    assert state.submission_book.ranking.next_seq == len(all_before) + 1


# ------------------------------------------------------------ 兩個老師分頁：後到者生效


async def test_last_applied_request_wins_100_times():
    for i in range(100):
        state = new_state()
        await state.phase_manager.open_answering()
        for group in ("Group1", "Group2", "Group3"):
            await submit(state, group, "1", ["x"])
        await state.phase_manager.end_answering()
        counter = PushCounter(state)

        first, second = ("Group2", "Group3") if i % 2 == 0 else ("Group3", "Group2")
        tasks = [
            asyncio.ensure_future(state.result_service.set_decision("1", DecisionKind.WINNER, g))
            for g in (first, second)
        ]
        await asyncio.gather(*tasks)

        # 鎖是先進先出：後建立的請求後取得鎖，最終值永遠是它；兩次都套用並各推送一次
        assert state.decision_book.get("1").winner_group == second
        assert state.decision_book.get("1").is_default is False
        assert len(counter.calls) == 2


# ------------------------------------------------------------ 公布：採用最新判定、之後鎖定


async def test_publish_uses_the_latest_decision():
    state = await ended_state()
    await state.result_service.set_decision("1", DecisionKind.WINNER, "Group3")
    assert state.result_service.confirmed_results() == []  # 公布前沒有確認結果
    await state.result_service.publish()

    by_number = {r.question_number: r for r in state.result_service.confirmed_results()}
    assert by_number["1"].decision.winner_group == "Group3"
    assert [a.text for a in by_number["1"].winner_answers] == ["Group3-答案"]

    group_view = state.view_projector.project(student(state, "Group1"))
    first = next(r for r in group_view["results"] if r["question"]["number"] == "1")
    assert first["decision"] == {"kind": "WINNER", "winnerGroup": "Group3"}


async def test_decisions_interleaved_with_publish_are_split_at_the_publish():
    state = await ended_state()
    tasks = [
        asyncio.ensure_future(c)
        for c in (
            state.result_service.set_decision("1", DecisionKind.WINNER, "Group2"),
            state.result_service.publish(),
            state.result_service.set_decision("1", DecisionKind.WINNER, "Group3"),
        )
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert results[0].changed is True  # 公布前套用的改選被納入
    assert isinstance(results[2], AppError) and results[2].code == "DECISION_LOCKED"  # 公布後的被拒
    assert state.activity.phase is ActivityPhase.RESULT_PUBLISHED
    by_number = {r.question_number: r for r in state.result_service.confirmed_results()}
    assert by_number["1"].decision.winner_group == "Group2"


async def test_decision_book_itself_refuses_changes_after_publish():
    state = await published_state()
    before = snapshot(state)
    with pytest.raises(AppError) as info:
        state.decision_book.set(ResultDecision("1", DecisionKind.NO_CORRECT, None, False))
    assert info.value.code == "DECISION_LOCKED"
    assert snapshot(state) == before


async def test_two_simultaneous_publishes_transition_once():
    state = await ended_state()
    phase_broadcasts = []
    original = state.broadcaster.broadcast

    async def counting(notice):
        phase_broadcasts.append(notice.phase)
        await original(notice)

    state.broadcaster.broadcast = counting
    counter = PushCounter(state)

    results = await asyncio.gather(
        state.result_service.publish(), state.result_service.publish(), return_exceptions=True
    )
    ok = [r for r in results if not isinstance(r, BaseException)]
    bad = [r for r in results if isinstance(r, BaseException)]
    assert len(ok) == 1 and len(bad) == 1
    assert isinstance(bad[0], AppError)
    assert bad[0].code == "INVALID_TRANSITION"
    assert bad[0].extra == {"phase": "RESULT_PUBLISHED"}
    assert phase_broadcasts == [ActivityPhase.RESULT_PUBLISHED]  # 只廣播一次
    assert len(counter.calls) == 1  # 只推送一次 view_updated


async def test_publish_outside_ended_is_invalid_transition():
    state = await answering_state()
    with pytest.raises(AppError) as info:
        await state.result_service.publish()
    assert info.value.code == "INVALID_TRANSITION"
    assert info.value.extra == {"phase": "ANSWERING"}


# ------------------------------------------------------------ confirmed_results（交接給子功能 5）


async def test_confirmed_results_after_publish_have_decision_and_winner_answers():
    state = await ended_state()
    await state.result_service.set_decision("3", DecisionKind.NO_CORRECT, None)
    assert state.result_service.confirmed_results() == []
    await state.result_service.publish()

    results = state.result_service.confirmed_results()
    assert all(isinstance(r, ConfirmedResult) for r in results)
    assert [r.question_number for r in results] == ["1", "2", "3", "4"]
    q1, q2, q3, q4 = results
    assert q1.decision.kind is DecisionKind.WINNER and q1.decision.winner_group == "Group1"
    assert [(a.sub_index, a.text) for a in q1.winner_answers] == [(1, "Group1-答案")]
    assert q2.winner_answers is None and q2.decision.kind is DecisionKind.NO_CORRECT
    assert q3.winner_answers is None  # 改標記無人答對
    assert q4.winner_answers is None
