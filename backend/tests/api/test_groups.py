def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_list_groups(client, make_teacher_session):
    r = client.get("/api/groups", headers=auth(make_teacher_session().session_id))
    assert r.status_code == 200
    assert len(r.json()["groups"]) == 10
    assert "kickedMembers" not in r.json()


def test_auth_required(client, make_student_session):
    s = make_student_session("Group1")
    for method, path, body in [
        ("get", "/api/groups", None),
        ("post", "/api/groups", {"code": "TeamA"}),
        ("patch", "/api/groups/Group1", {"newCode": "TeamA"}),
        ("delete", "/api/groups/Group1", None),
    ]:
        kwargs = {"json": body} if body else {}
        r = getattr(client, method)(path, **kwargs)
        assert r.status_code == 401
        r = getattr(client, method)(path, headers=auth(s.session_id), **kwargs)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"


def test_add_rename_remove(client, make_teacher_session, make_student_session):
    h = auth(make_teacher_session().session_id)
    r = client.post("/api/groups", json={"code": "TeamA"}, headers=h)
    assert r.status_code == 201
    assert r.json()["groups"][-1] == {"code": "TeamA", "memberCount": 0}

    make_student_session("TeamA")
    make_student_session("TeamA")
    r = client.patch("/api/groups/teama", json={"newCode": "TeamB"}, headers=h)
    assert r.status_code == 200
    assert r.json()["kickedMembers"] == 2
    assert r.json()["groups"][-1] == {"code": "TeamB", "memberCount": 0}

    r = client.delete("/api/groups/TeamB", headers=h)
    assert r.status_code == 200
    assert r.json()["kickedMembers"] == 0
    assert len(r.json()["groups"]) == 10


def test_errors(client, make_teacher_session):
    h = auth(make_teacher_session().session_id)
    r = client.post("/api/groups", json={"code": "group1"}, headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "DUPLICATE_GROUP_CODE")
    r = client.post("/api/groups", json={"code": "  "}, headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "INVALID_GROUP_CODE")
    r = client.patch("/api/groups/Nope", json={"newCode": "X"}, headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "GROUP_NOT_FOUND")
    r = client.delete("/api/groups/Nope", headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "GROUP_NOT_FOUND")


def test_phase_locked_when_not_preparing(client, state, make_teacher_session, set_question_count):
    set_question_count(1)
    h = auth(make_teacher_session().session_id)
    assert client.post("/api/activity/phase/open-answering", headers=h).status_code == 200
    for r in (
        client.post("/api/groups", json={"code": "TeamA"}, headers=h),
        client.patch("/api/groups/Group1", json={"newCode": "TeamA"}, headers=h),
        client.delete("/api/groups/Group1", headers=h),
    ):
        assert r.status_code == 409
        assert r.json()["error"] == {
            "code": "PHASE_LOCKED",
            "message": "只有在「準備中」才能修改組別代碼",
        }
    assert len(client.get("/api/groups", headers=h).json()["groups"]) == 10


def test_router_does_not_check_phase(client, state, make_teacher_session):
    """非準備中時 router 仍會呼叫 GroupRegistry（階段檢查只在 GroupRegistry 內）。"""
    from app.domain.phase import ActivityPhase

    calls = []

    class Recorder:
        async def add_group(self, code):
            calls.append(("add", code))

        async def remove_group(self, code):
            calls.append(("remove", code))
            return []

        async def rename_group(self, code, new_code):
            calls.append(("rename", code, new_code))
            return []

        def list_with_member_counts(self):
            return []

    state.group_registry = Recorder()
    state.activity.phase = ActivityPhase.ENDED
    h = auth(make_teacher_session().session_id)
    assert client.post("/api/groups", json={"code": "A"}, headers=h).status_code == 201
    assert client.patch("/api/groups/A", json={"newCode": "B"}, headers=h).status_code == 200
    assert client.delete("/api/groups/B", headers=h).status_code == 200
    assert calls == [("add", "A"), ("rename", "A", "B"), ("remove", "B")]


def test_kicked_token_is_unauthenticated(client, make_teacher_session, make_student_session):
    s = make_student_session("Group1")
    h = auth(make_teacher_session().session_id)
    assert client.delete("/api/groups/Group1", headers=h).status_code == 200
    r = client.get("/api/activity/phase", headers=auth(s.session_id))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"
