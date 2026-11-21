import pytest

from app.domain.phase import ActivityPhase


def join(client, code):
    return client.post("/api/students/join", json={"groupCode": code})


def test_join_returns_canonical_group(client):
    r = join(client, " group3 ")
    assert r.status_code == 200
    body = r.json()
    assert body["group"] == "Group3"
    assert body["role"] == "student"
    assert body["phase"] == "PREPARING"
    assert set(body) == {"sessionToken", "role", "group", "phase"}
    assert "set-cookie" not in r.headers


def test_same_group_twice_gives_different_tokens(client, state):
    a = join(client, "Group1").json()["sessionToken"]
    b = join(client, "Group1").json()["sessionToken"]
    assert a != b
    assert state.session_registry.member_count("Group1") == 2


def test_unknown_group(client):
    r = join(client, "Group99")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "GROUP_NOT_FOUND"


@pytest.mark.parametrize("code", ["", "   "])
def test_empty_code(client, code):
    r = join(client, code)
    assert r.status_code == 422
    assert r.json() == {"error": {"code": "EMPTY_GROUP_CODE", "message": "請輸入組別代碼"}}


@pytest.mark.parametrize("phase", list(ActivityPhase))
def test_join_allowed_in_every_phase(client, state, phase):
    state.activity.phase = phase
    r = join(client, "Group2")
    assert r.status_code == 200
    assert r.json()["phase"] == phase.name
