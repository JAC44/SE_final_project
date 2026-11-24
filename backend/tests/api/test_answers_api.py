"""POST /api/answers（contracts/http-api.md 錯誤表每一列）。"""

import json

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_rows, import_sample, set_phase
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE

LONG = "中" * 201


@pytest.fixture
def answering(state):
    import_sample(state, GROUP_SAMPLE)  # 題 1、2 各 2 格，題 3、4 各 1 格
    set_phase(state, ActivityPhase.ANSWERING)
    return state


def post(client, student, number, answers, **extra):
    return client.post(
        "/api/answers",
        json={"questionNumber": number, "answers": answers, **extra},
        headers=bearer(student),
    )


def error(response, status, code, message, **extra):
    assert response.status_code == status, response.text
    assert response.json() == {"error": {"code": code, "message": message, **extra}}


# ------------------------------------------------------------ 身分


def test_teacher_gets_student_only(client, answering, make_teacher_session):
    r = post(client, make_teacher_session(), "1", ["a", "b"])
    error(r, 403, "STUDENT_ONLY", "只有學生可以送出答案")


def test_missing_token_is_unauthenticated(client, answering):
    r = client.post("/api/answers", json={"questionNumber": "1", "answers": ["a", "b"]})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_student_of_a_removed_group_cannot_submit(client, state, make_teacher_session):
    import_sample(state, GROUP_SAMPLE)
    teacher = make_teacher_session()
    student = state.session_registry.create_student("Group4")
    # 準備中：老師移除 Group4 → 該組成員的身分被移除
    r = client.delete("/api/groups/Group4", headers=bearer(teacher))
    assert r.status_code == 200
    assert client.post("/api/activity/phase/open-answering", headers=bearer(teacher)).status_code == 200

    r = post(client, student, "1", ["a", "b"])
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert state.submission_book.all() == []


# ------------------------------------------------------------ 階段


def test_preparing_is_not_open(client, answering, make_student_session):
    set_phase(answering, ActivityPhase.PREPARING)
    r = post(client, make_student_session("Group1"), "1", ["a", "b"])
    error(r, 409, "ANSWERING_NOT_OPEN", "搶答尚未開始，無法送出", phase="PREPARING")


@pytest.mark.parametrize("phase", [ActivityPhase.ENDED, ActivityPhase.RESULT_PUBLISHED])
def test_after_answering_is_closed(client, answering, make_student_session, phase):
    set_phase(answering, phase)
    r = post(client, make_student_session("Group1"), "1", ["a", "b"])
    error(r, 409, "ANSWERING_CLOSED", "搶答已結束，無法送出", phase=phase.name)


# ------------------------------------------------------------ 題號、已送出、格數


def test_unknown_question(client, answering, make_student_session):
    r = post(client, make_student_session("Group1"), "99", ["a"])
    error(r, 404, "QUESTION_NOT_FOUND", "題號不存在")


def test_already_submitted(client, answering, make_student_session):
    a, b = make_student_session("Group1"), make_student_session("Group1")
    assert post(client, a, "1", ["a", "b"]).status_code == 200
    error(post(client, b, "1", ["x", "y"]), 409, "ALREADY_SUBMITTED", "本組已送出此題，不可修改")
    # 保存的仍是第一次的答案
    stored = answering.submission_book.find("1", "Group1")
    assert [x.text for x in stored.answers] == ["a", "b"]


def test_cell_count_mismatch(client, answering, make_student_session):
    r = post(client, make_student_session("Group1"), "1", ["only one"])
    error(r, 422, "CELL_COUNT_MISMATCH", "作答格數量不符，請重新整理後再送出", expected=2)


# ------------------------------------------------------------ 內容（3 格題：以題庫建立，不寫死位置）


@pytest.fixture
def three_cells(state):
    import_rows(state, [("1", ["a", "b", "c"]), ("2", ["x"])])
    set_phase(state, ActivityPhase.ANSWERING)
    return state


def test_single_empty_cell_message(client, three_cells, make_student_session):
    r = post(client, make_student_session("Group1"), "1", ["a", "  ", "c"])
    error(r, 422, "INCOMPLETE_ANSWER", "第 2 格尚未填寫", emptyCells=[2], tooLongCells=[])


def test_multiple_empty_cells_are_joined_with_the_enumeration_comma(
    client, three_cells, make_student_session
):
    r = post(client, make_student_session("Group1"), "1", ["", "b", "　"])
    error(r, 422, "INCOMPLETE_ANSWER", "第 1、3 格尚未填寫", emptyCells=[1, 3], tooLongCells=[])


def test_too_long_cell_message(client, three_cells, make_student_session):
    r = post(client, make_student_session("Group1"), "1", [LONG, "b", "c"])
    error(r, 422, "ANSWER_TOO_LONG", "第 1 格超過 200 字", tooLongCells=[1])


def test_multiple_too_long_cells_are_joined(client, three_cells, make_student_session):
    r = post(client, make_student_session("Group1"), "1", [LONG, "b", LONG])
    error(r, 422, "ANSWER_TOO_LONG", "第 1、3 格超過 200 字", tooLongCells=[1, 3])


def test_empty_and_too_long_together_report_incomplete_with_both_lists(
    client, three_cells, make_student_session
):
    r = post(client, make_student_session("Group1"), "1", ["", LONG, "c"])
    error(r, 422, "INCOMPLETE_ANSWER", "第 1 格尚未填寫", emptyCells=[1], tooLongCells=[2])


def test_rejected_submission_leaves_state_unchanged(client, three_cells, make_student_session):
    s = make_student_session("Group1")
    post(client, s, "1", ["", LONG, "c"])
    assert three_cells.submission_book.all() == []
    assert three_cells.submission_book.ranking.next_seq == 1
    assert post(client, s, "1", ["a", "b", "c"]).status_code == 200  # 修正後可再送出


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"questionNumber": "1"},
        {"answers": ["a"]},
        {"questionNumber": "1", "answers": "not-a-list"},
        {"questionNumber": "1", "answers": [1, 2]},
        {"questionNumber": ["1"], "answers": ["a"]},
    ],
)
def test_malformed_body_is_validation_error(client, answering, make_student_session, body):
    r = client.post("/api/answers", json=body, headers=bearer(make_student_session("Group1")))
    error(r, 422, "VALIDATION_ERROR", "請求內容格式不正確")


# ------------------------------------------------------------ 成功


def test_success_returns_accepted_and_own_view_without_rank(client, answering, make_student_session):
    student = make_student_session("Group2")
    r = post(client, student, "1", ["  第一格  ", "第二格"])
    assert r.status_code == 200
    body = r.json()
    assert body["accepted"] is True
    view = body["view"]
    assert view["role"] == "student" and view["group"] == "Group2" and view["phase"] == "ANSWERING"
    assert view["ownSubmissions"] == [{"questionNumber": "1", "answers": ["第一格", "第二格"]}]
    text = json.dumps(body)
    for forbidden in ("rank", "receivedSeq", "submittedBy", "receivedAt"):
        assert forbidden not in text


def test_view_after_submit_matches_get_view(client, answering, make_student_session):
    student = make_student_session("Group2")
    posted = post(client, student, "3", ["c"]).json()["view"]
    got = client.get("/api/view", headers=bearer(student)).json()["view"]
    assert posted == got


def test_client_supplied_time_and_rank_fields_are_ignored(client, answering, make_student_session):
    g1, g2 = make_student_session("Group1"), make_student_session("Group2")
    first = post(client, g1, "1", ["a", "b"], clientTime="1999-01-01T00:00:00Z", rank=9, receivedSeq=99)
    assert first.status_code == 200
    second = post(client, g2, "1", ["a", "b"], clientTime="1970-01-01T00:00:00Z", rank=1, receivedSeq=1)
    assert second.status_code == 200
    stored = answering.submission_book.submissions_of("1")
    assert [(s.group_code, s.rank, s.received_seq) for s in stored] == [
        ("Group1", 1, 1),
        ("Group2", 2, 2),
    ]


def test_chinese_question_numbers_travel_in_the_json_body(client, state, make_student_session):
    import_rows(state, [("第1題", ["敘述一"]), ("第2題", ["敘述二"])])
    set_phase(state, ActivityPhase.ANSWERING)
    student = make_student_session("Group1")
    r = post(client, student, "第1題", ["答案一"])
    assert r.status_code == 200
    assert r.json()["view"]["ownSubmissions"][0]["questionNumber"] == "第1題"
    assert [q["number"] for q in r.json()["view"]["questions"]] == ["第1題", "第2題"]
