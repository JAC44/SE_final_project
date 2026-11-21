from app.domain.session import SessionStatus


def test_tokens_unique_and_long(state):
    reg = state.session_registry
    tokens = {reg.create_student("Group1").session_id for _ in range(50)}
    assert len(tokens) == 50
    assert all(len(t) >= 32 for t in tokens)


def test_pending_expires_after_10_seconds(state, clock):
    reg = state.session_registry
    s = reg.create_student("Group1")
    clock.advance(9)
    assert reg.sweep_expired(clock()) == []
    clock.advance(2)
    assert reg.sweep_expired(clock()) == [s]
    assert reg.get(s.session_id) is None


def test_disconnected_expires_after_10_seconds(state, clock):
    reg = state.session_registry
    s = reg.create_student("Group1")
    reg.attach_websocket(s.session_id, object())
    clock.advance(100)
    assert reg.sweep_expired(clock()) == []  # CONNECTED 不逾時
    reg.mark_disconnected(s.session_id)
    clock.advance(11)
    assert reg.sweep_expired(clock()) == [s]


def test_reattach_within_grace_restores(state, clock):
    reg = state.session_registry
    s = reg.create_student("Group1")
    reg.attach_websocket(s.session_id, object())
    reg.mark_disconnected(s.session_id)
    assert s.status is SessionStatus.DISCONNECTED
    clock.advance(5)
    reg.attach_websocket(s.session_id, object())
    assert s.status is SessionStatus.CONNECTED
    clock.advance(30)
    assert reg.sweep_expired(clock()) == []


def test_remove_group_members_only_that_group(state):
    reg = state.session_registry
    a = reg.create_student("Group1")
    b = reg.create_student("Group1")
    c = reg.create_student("Group2")
    t = reg.create_teacher()
    removed = reg.remove_group_members("Group1")
    assert {m.session_id for m in removed} == {a.session_id, b.session_id}
    assert reg.get(c.session_id) is c
    assert reg.get(t.session_id) is t
    assert reg.member_count("Group1") == 0


def test_is_teacher_and_listings(state):
    reg = state.session_registry
    t = reg.create_teacher()
    s = reg.create_student("Group1")
    assert reg.is_teacher(t.session_id)
    assert not reg.is_teacher(s.session_id)
    assert reg.teacher_sessions() == [t]
    assert len(reg.all_sessions()) == 2
    assert reg.connected_sessions() == []
