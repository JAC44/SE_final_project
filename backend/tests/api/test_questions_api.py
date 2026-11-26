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
    # 由 003 修訂：specs/003-question-descriptions/contracts/changes-to-002.md §6
    assert body["questions"] == [
        {
            "number": "1",
            # 由 005 修訂：題 1、2 的作答格由 G 欄（小題標號）改為 H 欄
            "answerCells": ["學習單!H5", "學習單!H6"],
            "answerCellDetails": [
                {
                    "cell": "學習單!H5",
                    "description": "根據文章第一段，小明升級的電腦「大腦」硬體，其英文簡稱是什麼？",
                    "descriptionTruncated": False,
                },
                {
                    "cell": "學習單!H6",
                    "description": "而他安裝的 Windows 負責管理電腦的軟硬體資源，這種系統軟體統稱為什麼？",
                    "descriptionTruncated": False,
                },
            ],
        },
        {
            "number": "2",
            "answerCells": ["學習單!H8", "學習單!H9"],
            "answerCellDetails": [
                {
                    "cell": "學習單!H8",
                    "description": "為了處理角色移動，小明設計了步驟明確的邏輯，這在程式設計中稱為什麼？",
                    "descriptionTruncated": False,
                },
                {
                    "cell": "學習單!H9",
                    "description": "而他用來實作「上一步／復原」功能，採用了「後進先出」機制的資料結構，中文稱為什麼？",
                    "descriptionTruncated": False,
                },
            ],
        },
        {
            "number": "3",
            "answerCells": ["學習單!G11"],
            "answerCellDetails": [
                {
                    "cell": "學習單!G11",
                    "description": "無論小明寫的高階語言多麼複雜，最終都會被轉換成由數字 1 和哪一個數字構成的二進位訊號？",
                    "descriptionTruncated": False,
                },
            ],
        },
        {
            "number": "4",
            "answerCells": ["學習單!G13"],
            "answerCellDetails": [
                {
                    "cell": "學習單!G13",
                    "description": "專案最後的連線失敗，是因為小明的筆電沒有成功取得一組在網路世界中用來辨識身分的獨一無二之編碼，這個號碼被稱為什麼位址？",
                    "descriptionTruncated": False,
                },
            ],
        },
    ]
    # 由 003 修訂：specs/003-question-descriptions/contracts/changes-to-002.md §6
    assert body["layouts"] == [
        {
            "sheetName": "學習單",
            "headerRow": 4,
            "numberColumn": "B",
            "answerColumn": "G",
            "descriptionColumn": "C",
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
