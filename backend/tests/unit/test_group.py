from app.domain.group import Group


def test_matches_strips_whitespace_and_ignores_case():
    g = Group("Group1")
    assert g.matches("Group1")
    assert g.matches("  group1 ")
    assert g.matches("GROUP1")
    assert not g.matches("Group2")
    assert not g.matches("")


def test_find_in_registry(state):
    assert state.group_registry.find(" group3 ").code == "Group3"
    assert state.group_registry.find("Group99") is None


def test_default_groups_in_order(state):
    codes = [g.code for g in state.group_registry.list_with_member_counts()]
    assert codes == [f"Group{i}" for i in range(1, 11)]


def test_member_count_includes_all_statuses(state):
    reg = state.session_registry
    a = reg.create_student("Group1")
    b = reg.create_student("Group1")
    c = reg.create_student("Group1")
    reg.attach_websocket(b.session_id, object())
    reg.attach_websocket(c.session_id, object())
    reg.mark_disconnected(c.session_id)
    counts = {g.code: g.member_count for g in state.group_registry.list_with_member_counts()}
    assert counts["Group1"] == 3  # PENDING + CONNECTED + DISCONNECTED
    reg.remove(a.session_id)
    counts = {g.code: g.member_count for g in state.group_registry.list_with_member_counts()}
    assert counts["Group1"] == 2
