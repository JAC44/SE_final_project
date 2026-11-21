from app.domain.phase import TRANSITIONS, ActivityPhase as P


def test_only_three_transitions():
    assert set(TRANSITIONS) == {"open_answering", "end_answering", "publish_result"}
    pairs = {(t.source, t.target) for t in TRANSITIONS.values()}
    assert pairs == {
        (P.PREPARING, P.ANSWERING),
        (P.ANSWERING, P.ENDED),
        (P.ENDED, P.RESULT_PUBLISHED),
    }


def test_open_answering_requires_questions_guard():
    assert TRANSITIONS["open_answering"].guards == ("has_questions",)


def test_result_published_is_terminal():
    assert not any(P.RESULT_PUBLISHED.can_transition_to(p) for p in P)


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
