"""POST /api/questions/import 與 GET /api/questions/import-status：成功與權限。"""

SPREADSHEET_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc"
LINK = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit#gid=0"


def teacher(make_teacher_session):
    return {"Authorization": f"Bearer {make_teacher_session().session_id}"}


def test_import_success_returns_summary(client, make_teacher_session):
    r = client.post("/api/questions/import", json={"source": LINK}, headers=teacher(make_teacher_session))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"title", "questionCount", "answerCellCount", "questions", "layouts", "importedAt"}
    assert body["questionCount"] == 4
    assert body["answerCellCount"] == 6
    assert body["questions"] == [
        {"number": "1", "answerCells": ["學習單!G5", "學習單!G6"]},
        {"number": "2", "answerCells": ["學習單!G8", "學習單!G9"]},
        {"number": "3", "answerCells": ["學習單!G11"]},
        {"number": "4", "answerCells": ["學習單!G13"]},
    ]
    assert body["layouts"] == [
        {
            "sheetName": "學習單",
            "headerRow": 4,
            "numberColumn": "B",
            "answerColumn": "G",
            "detectedBy": "HEADER",
        }
    ]
    assert body["importedAt"].endswith("Z")
    assert isinstance(body["title"], str)


def test_summary_has_no_spreadsheet_id_or_credentials(client, make_teacher_session):
    r = client.post("/api/questions/import", json={"source": LINK}, headers=teacher(make_teacher_session))
    text = r.text
    assert SPREADSHEET_ID not in text
    assert "private" not in text.lower()  # 金鑰欄位；完整洩漏檢查見 test_no_secrets_leak.py


def test_accepts_bare_spreadsheet_id(client, make_teacher_session):
    r = client.post(
        "/api/questions/import", json={"source": SPREADSHEET_ID}, headers=teacher(make_teacher_session)
    )
    assert r.status_code == 200


def test_import_status_before_and_after(client, make_teacher_session):
    h = teacher(make_teacher_session)
    before = client.get("/api/questions/import-status", headers=h)
    assert before.status_code == 200
    body = before.json()
    assert body["current"] is None
    assert body["importInProgress"] is False
    assert body["serviceAccount"]["configured"] is True
    assert body["serviceAccount"]["email"] == "fake-importer@test.invalid"
    assert body["serviceAccount"]["setupHint"]

    summary = client.post("/api/questions/import", json={"source": LINK}, headers=h).json()
    after = client.get("/api/questions/import-status", headers=h).json()
    assert after["current"] == summary


def test_students_get_403_on_both_endpoints(client, make_student_session):
    h = {"Authorization": f"Bearer {make_student_session('Group1').session_id}"}
    for r in (
        client.get("/api/questions/import-status", headers=h),
        client.post("/api/questions/import", json={"source": LINK}, headers=h),
    ):
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"


def test_no_token_gets_401_on_both_endpoints(client):
    for r in (
        client.get("/api/questions/import-status"),
        client.post("/api/questions/import", json={"source": LINK}),
    ):
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_student_cannot_import_even_with_valid_link(client, make_student_session, state):
    h = {"Authorization": f"Bearer {make_student_session('Group1').session_id}"}
    client.post("/api/questions/import", json={"source": LINK}, headers=h)
    assert state.question_bank.get_question_count() == 0


def test_open_answering_blocked_before_import_and_allowed_after(client, make_teacher_session):
    h = teacher(make_teacher_session)
    r = client.post("/api/activity/phase/open-answering", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "NO_QUESTIONS"

    assert client.post("/api/questions/import", json={"source": LINK}, headers=h).status_code == 200
    r = client.post("/api/activity/phase/open-answering", headers=h)
    assert r.status_code == 200
    assert r.json() == {"accepted": True, "phase": "ANSWERING"}


def test_import_sets_no_cookie(client, make_teacher_session):
    r = client.post("/api/questions/import", json={"source": LINK}, headers=teacher(make_teacher_session))
    assert "set-cookie" not in r.headers
