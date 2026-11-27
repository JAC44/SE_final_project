"""RestartService.restart：已結束或結果已公布時，一次持鎖清除一場活動的資料並回到準備中（research R8）。"""

import asyncio

import pytest

from app.domain.phase import ActivityPhase
from app.errors import AppError
from app.state import AppState
from tests.answering_helpers import import_rows

pytestmark = pytest.mark.anyio

ROUND1 = [("1", ["敘述一", "敘述二"]), ("2", ["敘述三"])]
ROUND2 = [("11", ["第二場一"]), ("12", ["第二場二"]), ("13", ["第二場三"])]  # 題號與作答格都不同


class Sock:
    """假的 WebSocket：記錄收到的訊息與是否被關閉。"""

    def __init__(self):
        self.messages: list[dict] = []
        self.closed = False

    async def send_json(self, message):
        self.messages.append(message)

    async def close(self, code=1000):
        self.closed = True

    def types(self):
        return [m["type"] for m in self.messages]


def connect(state, session) -> Sock:
    sock = Sock()
    state.session_registry.attach_websocket(session.session_id, sock)
    return sock


async def play_round(state, groups=("Group1", "Group2"), marker="ROUND1-", *, publish=True, bank=ROUND1):
    """用既有服務完成一場：匯入題庫 → 開啟搶答 → 各組送出 → 結束 → （公布）。"""
    import_rows(state, bank)
    await state.phase_manager.open_answering()
    questions = state.question_bank.current().questions
    for group in groups:
        member = state.session_registry.create_student(group)
        for q in questions:
            await state.submission_service.submit(
                member, q.number, [f"{marker}{group}-{q.number}-{i}" for i in range(len(q.answer_cells))]
            )
    await state.phase_manager.end_answering()
    if publish:
        await state.phase_manager.publish_result()


def snapshot_of(state):
    """會被重新開始清除的資料與階段，用來比較「被拒絕時完全不變」。"""
    return (
        state.activity.phase,
        state.question_bank.current(),
        state.submission_book.all(),
        state.submission_book.ranking.next_seq,
        state.decision_book.all(),
        state.export_state.csv_exported_at,
    )


# ------------------------------------------------------------ 階段限制


@pytest.mark.parametrize("phase", ["PREPARING", "ANSWERING"])
async def test_restart_outside_ended_or_published_is_not_allowed_and_changes_nothing(phase):
    state = AppState()
    import_rows(state, ROUND1)
    if phase == "ANSWERING":
        await state.phase_manager.open_answering()
        member = state.session_registry.create_student("Group1")
        await state.submission_service.submit(member, "1", ["甲", "乙"])
    before = snapshot_of(state)

    with pytest.raises(AppError) as info:
        await state.restart_service.restart()

    err = info.value
    assert err.code == "RESTART_NOT_ALLOWED"
    assert err.status == 409
    assert err.message == "只有搶答結束後才能重新開始"
    assert err.extra == {"phase": phase}
    assert snapshot_of(state) == before
    assert before[1] is not None  # 題庫仍在


@pytest.mark.parametrize("publish", [False, True], ids=["ENDED", "RESULT_PUBLISHED"])
async def test_restart_from_ended_or_published_returns_to_preparing(publish):
    state = AppState()
    await play_round(state, publish=publish)
    assert state.activity.phase is (ActivityPhase.RESULT_PUBLISHED if publish else ActivityPhase.ENDED)

    result = await state.restart_service.restart()

    assert result.accepted is True
    assert result.phase is ActivityPhase.PREPARING
    assert state.activity.phase is ActivityPhase.PREPARING


async def test_the_check_order_puts_the_phase_before_the_in_progress_flags():
    state = AppState()
    import_rows(state, ROUND1)  # 準備中
    state.export_state.writeback_in_progress = True
    state.import_service._import_in_progress = True
    with pytest.raises(AppError) as info:
        await state.restart_service.restart()
    assert info.value.code == "RESTART_NOT_ALLOWED"


# ------------------------------------------------------------ 清除


async def test_restart_clears_every_kind_of_round_data():
    state = AppState()
    await play_round(state)
    state.export_state.csv_exported_at = state.activity.phase_changed_at
    state.export_state.last_success_at = state.activity.phase_changed_at
    assert state.question_bank.current() is not None
    assert state.submission_book.all()
    assert state.decision_book.all()

    await state.restart_service.restart()

    assert state.question_bank.current() is None  # 題目、試算表 ID、版面
    assert state.question_bank.get_question_count() == 0
    assert state.submission_book.all() == []
    assert state.submission_book.ranking.next_seq == 1
    assert state.decision_book.all() == []
    assert state.export_state.csv_exported_at is None
    assert state.export_state.last_writeback is None
    assert state.export_state.last_success_at is None
    assert state.export_state.writeback_in_progress is False
    assert state.result_service.confirmed_results() == []


async def test_restart_also_clears_decisions_the_teacher_changed_or_marked():
    from app.domain.answer import DecisionKind

    state = AppState()
    await play_round(state, publish=False)
    await state.result_service.set_decision("1", DecisionKind.WINNER, "Group2")
    await state.result_service.set_decision("2", DecisionKind.NO_CORRECT, None)
    assert any(not d.is_default for d in state.decision_book.all())
    await state.restart_service.restart()
    assert state.decision_book.all() == []


async def test_a_second_round_starts_with_rank_and_sequence_from_one_and_unlocked_decisions():
    from app.domain.answer import DecisionKind

    state = AppState()
    await play_round(state)  # 第一場，已公布（判定已鎖定）
    await state.restart_service.restart()

    import_rows(state, ROUND2)
    await state.phase_manager.open_answering()
    g3 = state.session_registry.create_student("Group3")
    g4 = state.session_registry.create_student("Group4")
    first = await state.submission_service.submit(g3, "11", ["第二場答案"])
    second = await state.submission_service.submit(g4, "11", ["另一組"])
    third = await state.submission_service.submit(g3, "12", ["12 題"])
    assert (first.received_seq, first.rank) == (1, 1)  # 序號與順位都重新從 1 開始
    assert (second.received_seq, second.rank) == (2, 2)
    assert (third.received_seq, third.rank) == (3, 1)

    await state.phase_manager.end_answering()
    assert [d.question_number for d in state.decision_book.all()] == ["11", "12", "13"]
    change = await state.result_service.set_decision("11", DecisionKind.WINNER, "Group4")
    assert change.changed is True  # 判定已解除鎖定，可重新建立與改選
    await state.phase_manager.publish_result()
    assert state.activity.phase is ActivityPhase.RESULT_PUBLISHED
    assert {r.question_number for r in state.result_service.confirmed_results()} == {"11", "12", "13"}


# ------------------------------------------------------------ 保留：組別與身分


async def test_restart_keeps_groups_and_every_session():
    state = AppState()
    # 準備中先調整組別：新增、改名、移除
    await state.group_registry.add_group("TeamX")
    await state.group_registry.rename_group("Group2", "Beta")
    await state.group_registry.remove_group("Group3")
    teacher = state.session_registry.create_teacher()
    students = [state.session_registry.create_student(code) for code in ("Group1", "Beta", "TeamX")]
    socks = {s.session_id: connect(state, s) for s in [teacher, *students]}
    groups_before = [(g.code, g) for g in state.group_registry.list_with_member_counts()]
    identity_before = {
        s.session_id: (s, s.session_id, getattr(s, "group_code", None), s.websocket)
        for s in [teacher, *students]
    }

    import_rows(state, ROUND1)
    await state.phase_manager.open_answering()
    for member, number in zip(students, ("1", "2", "1")):
        cells = 2 if number == "1" else 1
        await state.submission_service.submit(member, number, ["x"] * cells)
    await state.phase_manager.end_answering()
    await state.phase_manager.publish_result()

    await state.restart_service.restart()

    # 組別清單與名稱完全相同
    assert [(g.code, g) for g in state.group_registry.list_with_member_counts()] == groups_before
    assert [g.code for g in state.group_registry.list_with_member_counts()][:2] == ["Group1", "Beta"]
    assert "Group3" not in [g.code for g in state.group_registry.list_with_member_counts()]
    # 身分物件、token、所屬組別、WebSocket 參考都不變
    for session_id, (obj, token, group, ws) in identity_before.items():
        current = state.session_registry.get(session_id)
        assert current is obj
        assert current.session_id == token
        assert getattr(current, "group_code", None) == group
        assert current.websocket is ws
        assert socks[session_id].closed is False
    assert len(state.session_registry.all_sessions()) == 4


async def test_restart_pushes_phase_then_questions_cleared_then_views_and_never_kicks():
    state = AppState()
    teacher = state.session_registry.create_teacher()
    student = state.session_registry.create_student("Group1")
    t_sock, s_sock = connect(state, teacher), connect(state, student)
    await play_round(state, groups=("Group1",))
    t_sock.messages.clear()
    s_sock.messages.clear()

    await state.restart_service.restart()

    assert t_sock.types() == ["phase_changed", "questions_updated", "view_updated"]
    assert t_sock.messages[0]["phase"] == "PREPARING"
    assert t_sock.messages[1] == {"type": "questions_updated", "summary": None}
    assert t_sock.messages[2]["view"] == {"role": "teacher", "phase": "PREPARING"}
    assert s_sock.types() == ["phase_changed", "view_updated"]  # 沒有 kicked、沒有 questions_updated
    assert s_sock.messages[1]["view"] == {"role": "student", "phase": "PREPARING", "group": "Group1"}
    assert not s_sock.closed and not t_sock.closed


# ------------------------------------------------------------ 互斥


async def test_restart_is_blocked_while_an_import_is_in_progress():
    state = AppState()
    await play_round(state)
    state.import_service._import_in_progress = True  # 匯入進行中的旗標（鎖外讀取 Google 時為 True）
    before = snapshot_of(state)
    with pytest.raises(AppError) as info:
        await state.restart_service.restart()
    assert info.value.code == "RESTART_BLOCKED"
    assert info.value.status == 409
    assert info.value.message == "匯入或寫回進行中，請稍後再試"
    assert snapshot_of(state) == before


async def test_restart_is_blocked_while_a_writeback_is_in_progress():
    state = AppState()
    await play_round(state)
    state.export_state.writeback_in_progress = True
    before = snapshot_of(state)
    with pytest.raises(AppError) as info:
        await state.restart_service.restart()
    assert info.value.code == "RESTART_BLOCKED"
    assert snapshot_of(state) == before
    assert state.export_state.writeback_in_progress is True  # 不會清到進行中的寫回


async def test_restart_succeeds_again_once_the_flags_are_cleared():
    state = AppState()
    await play_round(state)
    state.export_state.writeback_in_progress = True
    with pytest.raises(AppError):
        await state.restart_service.restart()
    state.export_state.writeback_in_progress = False
    result = await state.restart_service.restart()
    assert result.phase is ActivityPhase.PREPARING


# ------------------------------------------------------------ 兩個分頁同時重新開始


async def test_two_simultaneous_restarts_succeed_only_once_50_times():
    for _ in range(50):
        state = AppState()
        await play_round(state, bank=[("1", ["a"])], groups=("Group1",))
        phase_changes: list = []
        original = state.broadcaster.broadcast

        async def counting(notice, _orig=original, _log=phase_changes):
            _log.append(notice.phase)
            await _orig(notice)

        state.broadcaster.broadcast = counting

        results = await asyncio.gather(
            state.restart_service.restart(), state.restart_service.restart(), return_exceptions=True
        )

        ok = [r for r in results if not isinstance(r, BaseException)]
        bad = [r for r in results if isinstance(r, BaseException)]
        assert len(ok) == 1 and len(bad) == 1
        assert isinstance(bad[0], AppError)
        assert bad[0].code == "RESTART_NOT_ALLOWED"
        assert bad[0].extra == {"phase": "PREPARING"}
        assert phase_changes == [ActivityPhase.PREPARING]  # 只廣播一次


# ------------------------------------------------------------ 原子性


async def test_everything_is_cleared_and_transitioned_before_the_first_push():
    state = AppState()
    await play_round(state)
    seen: list[dict] = []

    def observe(label):
        seen.append(
            {
                "label": label,
                "phase": state.activity.phase,
                "bank": state.question_bank.current(),
                "submissions": state.submission_book.all(),
                "next_seq": state.submission_book.ranking.next_seq,
                "decisions": state.decision_book.all(),
                "csv": state.export_state.csv_exported_at,
            }
        )

    original_broadcast = state.broadcaster.broadcast
    original_cleared = state.broadcaster.broadcast_questions_cleared
    original_push = state.answer_broadcaster.push_views

    async def broadcast(notice):
        observe("phase_changed")
        await original_broadcast(notice)

    async def cleared():
        observe("questions_cleared")
        await original_cleared()

    async def push(targets):
        observe("push_views")
        await original_push(targets)

    state.broadcaster.broadcast = broadcast
    state.broadcaster.broadcast_questions_cleared = cleared
    state.answer_broadcaster.push_views = push

    await state.restart_service.restart()

    assert [s["label"] for s in seen] == ["phase_changed", "questions_cleared", "push_views"]
    for s in seen:  # 每一次推送時都已經完全清除並轉換完成，不會看到半清空狀態
        assert s["phase"] is ActivityPhase.PREPARING
        assert s["bank"] is None
        assert s["submissions"] == []
        assert s["next_seq"] == 1
        assert s["decisions"] == []
        assert s["csv"] is None


async def test_the_lock_is_held_during_the_pushes_and_released_afterwards():
    state = AppState()
    await play_round(state)
    held: list[bool] = []
    original_push = state.answer_broadcaster.push_views

    async def push(targets):
        held.append(state.activity_lock.locked())
        await original_push(targets)

    state.answer_broadcaster.push_views = push
    await state.restart_service.restart()
    assert held == [True]
    assert state.activity_lock.locked() is False
