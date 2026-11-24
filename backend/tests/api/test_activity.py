def teacher_headers(make_teacher_session):
    return {"Authorization": f"Bearer {make_teacher_session().session_id}"}


def student_headers(make_student_session):
    return {"Authorization": f"Bearer {make_student_session('Group1').session_id}"}


def test_get_phase_for_teacher_and_student(client, make_teacher_session, make_student_session):
    for h in (teacher_headers(make_teacher_session), student_headers(make_student_session)):
        r = client.get("/api/activity/phase", headers=h)
        assert r.status_code == 200
        assert r.json()["phase"] == "PREPARING"
        assert r.json()["changedAt"].endswith("Z")


def test_get_phase_requires_token(client):
    r = client.get("/api/activity/phase")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_open_and_end(client, make_teacher_session, set_question_count):
    set_question_count(3)
    h = teacher_headers(make_teacher_session)
    r = client.post("/api/activity/phase/open-answering", headers=h)
    assert r.status_code == 200 and r.json() == {"accepted": True, "phase": "ANSWERING"}
    r = client.post("/api/activity/phase/end-answering", headers=h)
    assert r.status_code == 200 and r.json() == {"accepted": True, "phase": "ENDED"}


def test_student_forbidden_and_anonymous_unauthenticated(client, make_student_session):
    h = student_headers(make_student_session)
    for path in ("open-answering", "end-answering"):
        r = client.post(f"/api/activity/phase/{path}", headers=h)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"
        r = client.post(f"/api/activity/phase/{path}")
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_no_questions(client, make_teacher_session):
    r = client.post("/api/activity/phase/open-answering", headers=teacher_headers(make_teacher_session))
    assert r.status_code == 409
    assert r.json()["error"] == {"code": "NO_QUESTIONS", "message": "尚未匯入題目，無法開啟搶答"}


def test_invalid_transition_includes_phase(client, make_teacher_session, set_question_count):
    set_question_count(3)
    h = teacher_headers(make_teacher_session)
    r = client.post("/api/activity/phase/end-answering", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INVALID_TRANSITION"
    assert r.json()["error"]["phase"] == "PREPARING"
    client.post("/api/activity/phase/open-answering", headers=h)
    r = client.post("/api/activity/phase/open-answering", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["phase"] == "ANSWERING"
    assert "「搶答中」" in r.json()["error"]["message"]


# 由 004 修訂：子功能 1 預留的 publish-result 端點由本功能提供（spec FR-026），
# 原本斷言 404，改為準備中呼叫回 409 INVALID_TRANSITION 且 error.phase == "PREPARING"（仍是完全相等的比對）
def test_publish_result_requires_ended(client, make_teacher_session):
    r = client.post("/api/activity/phase/publish-result", headers=teacher_headers(make_teacher_session))
    assert r.status_code == 409
    assert r.json()["error"] == {
        "code": "INVALID_TRANSITION",
        "message": "目前階段為「準備中」，無法執行此操作",
        "phase": "PREPARING",
    }
