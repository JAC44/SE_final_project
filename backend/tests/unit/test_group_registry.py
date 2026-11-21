import pytest

from app.domain.phase import ActivityPhase as P
from app.errors import AppError

pytestmark = pytest.mark.anyio


def codes(state):
    return [g.code for g in state.group_registry.list_with_member_counts()]


async def raises(coro, code):
    with pytest.raises(AppError) as exc:
        await coro
    assert exc.value.code == code


@pytest.mark.parametrize("bad", ["", "   ", "x" * 33])
async def test_invalid_code_on_add_and_rename(state, bad):
    await raises(state.group_registry.add_group(bad), "INVALID_GROUP_CODE")
    await raises(state.group_registry.rename_group("Group1", bad), "INVALID_GROUP_CODE")
    assert len(codes(state)) == 10


async def test_boundary_length_32_ok_and_trimmed(state):
    await state.group_registry.add_group("  " + "x" * 32 + "  ")
    assert codes(state)[-1] == "x" * 32


async def test_duplicate_case_insensitive(state):
    await raises(state.group_registry.add_group(" group1 "), "DUPLICATE_GROUP_CODE")
    await raises(state.group_registry.rename_group("Group1", "GROUP2"), "DUPLICATE_GROUP_CODE")
    assert codes(state)[:2] == ["Group1", "Group2"]


async def test_rename_to_own_case_variant_allowed_and_kicks(state, make_student_session):
    m = make_student_session("Group1")
    kicked = await state.group_registry.rename_group("Group1", "GROUP1")
    assert codes(state)[0] == "GROUP1"
    assert [k.session_id for k in kicked] == [m.session_id]
    assert state.session_registry.get(m.session_id) is None


async def test_not_found(state):
    await raises(state.group_registry.remove_group("Nope"), "GROUP_NOT_FOUND")
    await raises(state.group_registry.rename_group("Nope", "X"), "GROUP_NOT_FOUND")


@pytest.mark.parametrize("phase", [P.ANSWERING, P.ENDED, P.RESULT_PUBLISHED])
async def test_phase_locked_in_all_non_preparing_phases(state, phase):
    state.activity.phase = phase
    before = codes(state)
    await raises(state.group_registry.add_group("TeamA"), "PHASE_LOCKED")
    await raises(state.group_registry.remove_group("Group1"), "PHASE_LOCKED")
    await raises(state.group_registry.rename_group("Group1", "TeamA"), "PHASE_LOCKED")
    assert codes(state) == before


async def test_phase_check_happens_inside_activity_lock(state):
    observed = []
    original = state.phase_manager.current_phase

    def spy():
        observed.append(state.activity_lock.locked())
        return original()

    state.phase_manager.current_phase = spy
    await state.group_registry.add_group("TeamA")
    await state.group_registry.rename_group("TeamA", "TeamB")
    await state.group_registry.remove_group("TeamB")
    assert observed == [True, True, True]


async def test_remove_and_rename_with_members(state, make_student_session):
    a1, a2 = make_student_session("Group1"), make_student_session("Group1")
    b = make_student_session("Group2")
    kicked = await state.group_registry.rename_group("Group1", "TeamC")
    assert {k.session_id for k in kicked} == {a1.session_id, a2.session_id}
    assert state.session_registry.get(a1.session_id) is None
    assert state.session_registry.get(b.session_id) is b
    assert codes(state)[0] == "TeamC"

    c = make_student_session("TeamC")
    kicked = await state.group_registry.remove_group("TeamC")
    assert [k.session_id for k in kicked] == [c.session_id]
    assert "TeamC" not in codes(state)
    assert state.session_registry.get(b.session_id) is b
