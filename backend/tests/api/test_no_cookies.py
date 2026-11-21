"""所有端點的回應都不得設定 Cookie，且伺服器不讀取 Cookie 做為身分。"""


def no_cookie(response):
    assert "set-cookie" not in response.headers, response.request.url
    return response


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_no_set_cookie_on_any_endpoint(client, set_question_count):
    set_question_count(3)
    # 登入：失敗與成功
    assert no_cookie(client.post("/api/auth/teacher/login", json={"account": "x", "password": "y"})).status_code == 401
    r = no_cookie(client.post("/api/auth/teacher/login", json={"account": "T001", "password": "T001"}))
    teacher = bearer(r.json()["sessionToken"])

    # 加入：失敗與成功
    assert no_cookie(client.post("/api/students/join", json={"groupCode": "Nope"})).status_code == 404
    assert no_cookie(client.post("/api/students/join", json={"groupCode": ""})).status_code == 422
    r = no_cookie(client.post("/api/students/join", json={"groupCode": "Group1"}))
    student = bearer(r.json()["sessionToken"])

    # 階段：成功與失敗
    assert no_cookie(client.get("/api/activity/phase")).status_code == 401
    assert no_cookie(client.get("/api/activity/phase", headers=student)).status_code == 200
    assert no_cookie(client.post("/api/activity/phase/open-answering", headers=student)).status_code == 403
    assert no_cookie(client.post("/api/activity/phase/end-answering", headers=teacher)).status_code == 409
    assert no_cookie(client.post("/api/groups", json={"code": "TeamA"}, headers=teacher)).status_code == 201

    # 組別 CRUD（準備中）
    assert no_cookie(client.get("/api/groups", headers=teacher)).status_code == 200
    assert no_cookie(client.post("/api/groups", json={"code": "group1"}, headers=teacher)).status_code == 409
    assert no_cookie(client.patch("/api/groups/TeamA", json={"newCode": "TeamB"}, headers=teacher)).status_code == 200
    assert no_cookie(client.delete("/api/groups/TeamB", headers=teacher)).status_code == 200
    assert no_cookie(client.delete("/api/groups/TeamB", headers=teacher)).status_code == 404

    # 開啟、結束搶答，之後組別修改被鎖
    assert no_cookie(client.post("/api/activity/phase/open-answering", headers=teacher)).status_code == 200
    assert no_cookie(client.post("/api/groups", json={"code": "Late"}, headers=teacher)).status_code == 409
    assert no_cookie(client.post("/api/activity/phase/end-answering", headers=teacher)).status_code == 200


def test_cookie_header_alone_is_not_authentication(client, make_teacher_session):
    token = make_teacher_session().session_id
    cookies = {"Cookie": f"sessionToken={token}; session={token}; token={token}"}
    for method, path in [
        ("get", "/api/activity/phase"),
        ("post", "/api/activity/phase/open-answering"),
        ("post", "/api/activity/phase/end-answering"),
        ("get", "/api/groups"),
        ("post", "/api/groups"),
        ("patch", "/api/groups/Group1"),
        ("delete", "/api/groups/Group1"),
    ]:
        r = no_cookie(getattr(client, method)(path, headers=cookies))
        assert r.status_code == 401, path
        assert r.json()["error"]["code"] == "UNAUTHENTICATED", path
