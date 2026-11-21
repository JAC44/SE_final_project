import pytest


def login(client, account="T001", password="T001"):
    return client.post("/api/auth/teacher/login", json={"account": account, "password": password})


def test_login_success(client):
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "teacher"
    assert body["phase"] == "PREPARING"
    assert body["sessionToken"]
    assert len(body["groups"]) == 10
    assert body["groups"][0] == {"code": "Group1", "memberCount": 0}
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize(
    "account,password", [("T001", "wrong"), ("wrong", "T001"), ("", ""), ("T001", ""), ("老師", "T001")]
)
def test_login_invalid(client, account, password):
    r = login(client, account, password)
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "INVALID_CREDENTIALS", "message": "帳號或密碼錯誤"}}
    assert "set-cookie" not in r.headers


def test_missing_fields_are_invalid_credentials(client):
    r = client.post("/api/auth/teacher/login", json={})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_two_logins_give_two_valid_tokens(client, state):
    t1 = login(client).json()["sessionToken"]
    t2 = login(client).json()["sessionToken"]
    assert t1 != t2
    assert state.session_registry.is_teacher(t1)
    assert state.session_registry.is_teacher(t2)
