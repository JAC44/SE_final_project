from app.domain.phase import TRANSITIONS, ActivityPhase as P


# 由 005 修訂：新增重新開始轉換（specs/005 FR-021）。原本改名前是 test_only_three_transitions
# （轉換表恰為 3 條）；現在恰為 5 條，仍是 == 完全相等的比對
def test_transition_table():
    assert set(TRANSITIONS) == {
        "open_answering",
        "end_answering",
        "publish_result",
        "restart_from_ended",
        "restart_from_published",
    }
    assert len(TRANSITIONS) == 5
    pairs = {(t.source, t.target) for t in TRANSITIONS.values()}
    assert pairs == {
        (P.PREPARING, P.ANSWERING),
        (P.ANSWERING, P.ENDED),
        (P.ENDED, P.RESULT_PUBLISHED),
        (P.ENDED, P.PREPARING),
        (P.RESULT_PUBLISHED, P.PREPARING),
    }


def test_open_answering_requires_questions_guard():
    assert TRANSITIONS["open_answering"].guards == ("has_questions",)


# 由 005 修訂：「結果已公布」不再是終止階段（原本改名前是 test_result_published_is_terminal：沒有任何出邊）。
# 現在唯一的出邊是回到準備中；準備中與搶答中不能直接回到準備中
def test_result_published_only_restarts_to_preparing():
    assert {p for p in P if P.RESULT_PUBLISHED.can_transition_to(p)} == {P.PREPARING}
    assert not P.PREPARING.can_transition_to(P.PREPARING)
    assert not P.ANSWERING.can_transition_to(P.PREPARING)


def test_preparing_cannot_jump_to_ended():
    assert not P.PREPARING.can_transition_to(P.ENDED)


def test_ended_cannot_return_to_answering():
    assert not P.ENDED.can_transition_to(P.ANSWERING)


def test_valid_transitions_allowed():
    assert P.PREPARING.can_transition_to(P.ANSWERING)
    assert P.ANSWERING.can_transition_to(P.ENDED)
    assert P.ENDED.can_transition_to(P.RESULT_PUBLISHED)


def test_display_names():
    assert [p.display_name for p in P] == ["準備中", "搶答中", "已結束", "結果已公布"]
