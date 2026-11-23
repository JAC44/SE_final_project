"""缺少敘述不影響匯入（User Story 4）：沒有敘述欄、敘述全空、儲存格只有圖片，都能匯入成功。"""

import pytest

from tests.fakes.fake_sheets_gateway import FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"

# 名稱 → (工作表列, 合併, 預期 descriptionColumn, 預期各題作答格)
CASES = {
    "有表頭但沒有敘述欄": (
        [["題號", "作答"], ["1", "a"], ["2", "b"]],
        [],
        None,
        [["學習單!B2"], ["學習單!B3"]],
    ),
    "備援辨識（沒有表頭）": (
        [["1", "題目一", "(1)"], ["2", "題目二", "(1)"]],
        [],
        None,
        [["學習單!C1"], ["學習單!C2"]],
    ),
    "有敘述欄但敘述全空（含只有空白）": (
        [["題號", "題目", "作答"], ["1", "  ", "a"], ["2", "", "b"], ["3", " \t ", "c"]],
        [],
        "B",
        [["學習單!C2"], ["學習單!C3"], ["學習單!C4"]],
    ),
    "儲存格只有圖片（值為空：None 或列尾端省略）": (
        [["題號", "題目", "作答"], ["1", None, "a"], ["2"]],
        [],
        "B",
        [["學習單!C2"], ["學習單!C3"]],
    ),
}


@pytest.fixture
def headers(make_teacher_session):
    return {"Authorization": f"Bearer {make_teacher_session().session_id}"}


@pytest.mark.parametrize("name", list(CASES), ids=list(CASES))
def test_import_succeeds_with_empty_descriptions(client, state, headers, name):
    rows, merges, description_column, expected_cells = CASES[name]
    state.import_service.gateway = FakeSheetsGateway.from_rows("T", [("學習單", rows, merges)])
    r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()

    # 題數與作答格位置與不考慮敘述時相同
    assert body["questionCount"] == len(expected_cells)
    assert [q["answerCells"] for q in body["questions"]] == expected_cells
    assert body["answerCellCount"] == len(expected_cells)
    for q in body["questions"]:
        assert [d["cell"] for d in q["answerCellDetails"]] == q["answerCells"]
        assert all(d["description"] == "" for d in q["answerCellDetails"])
        assert all(d["descriptionTruncated"] is False for d in q["answerCellDetails"])
    assert [lay["descriptionColumn"] for lay in body["layouts"]] == [description_column]

    status = client.get("/api/questions/import-status", headers=headers).json()
    assert status["importInProgress"] is False
    assert status["current"] == body
    assert state.import_service.import_in_progress is False
    assert state.question_bank.get_question_count() == len(expected_cells)


def test_description_column_does_not_change_which_cells_are_answer_cells(client, state, headers):
    plain = [["題號", "作答"], ["1", "a"], ["2", "b"]]
    described = [["題號", "題目", "作答"], ["1", "題一", "a"], ["2", "題二", "b"]]
    answers = []
    for rows in (plain, described):
        state.import_service.gateway = FakeSheetsGateway.from_rows("T", [("學習單", rows, [])])
        body = client.post("/api/questions/import", json={"source": LINK}, headers=headers).json()
        answers.append([(q["number"], len(q["answerCells"])) for q in body["questions"]])
    assert answers[0] == answers[1] == [("1", 1), ("2", 1)]
