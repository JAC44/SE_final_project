"""ImportSummary 的新欄位（contracts/http-api.md「欄位規則」）：answerCellDetails、descriptionColumn。"""

from app.domain.question import GuidedNotesImport
from app.services.guided_notes_parser import parse
from tests.unit.test_guided_notes_parser import (
    GROUP_SAMPLE,
    VARIATION_SAMPLE,
    parse_rows,
    snapshot_of_xlsx,
)

TOP_LEVEL = {"title", "questionCount", "answerCellCount", "questions", "layouts", "importedAt"}


def summary_dict(snapshot):
    result = parse(snapshot)
    return GuidedNotesImport("id", "標題", result.questions, result.layouts).to_summary().to_dict()


def test_every_question_has_answer_cells_and_matching_details():
    data = summary_dict(snapshot_of_xlsx(GROUP_SAMPLE))
    assert set(data) == TOP_LEVEL  # 頂層鍵集合不變
    for q in data["questions"]:
        assert set(q) == {"number", "answerCells", "answerCellDetails"}
        assert len(q["answerCellDetails"]) == len(q["answerCells"])
        for cell, detail in zip(q["answerCells"], q["answerCellDetails"]):
            assert detail["cell"] == cell
            assert set(detail) == {"cell", "description", "descriptionTruncated"}
            assert isinstance(detail["description"], str) and detail["description"]
            assert detail["descriptionTruncated"] is False


def test_answer_cells_field_is_unchanged():
    data = summary_dict(snapshot_of_xlsx(GROUP_SAMPLE))
    assert [(q["number"], q["answerCells"]) for q in data["questions"]] == [
        # 由 005 修訂：題 1、2 的作答格由 G 欄（小題標號）改為 H 欄
        ("1", ["學習單!H5", "學習單!H6"]),
        ("2", ["學習單!H8", "學習單!H9"]),
        ("3", ["學習單!G11"]),
        ("4", ["學習單!G13"]),
    ]


def test_layouts_have_description_column_letter():
    data = summary_dict(snapshot_of_xlsx(GROUP_SAMPLE))
    assert [lay["descriptionColumn"] for lay in data["layouts"]] == ["C"]
    data = summary_dict(snapshot_of_xlsx(VARIATION_SAMPLE))
    assert [(lay["sheetName"], lay["descriptionColumn"]) for lay in data["layouts"]] == [("練習", "B")]


def test_description_column_is_none_without_a_description_header_or_in_fallback():
    for rows in (
        [["題號", "作答"], ["1", "a"]],  # 有表頭但沒有敘述表頭
        [["1", "題目", "(1)"]],  # 備援辨識
    ):
        result = parse_rows(rows)
        data = GuidedNotesImport("id", "T", result.questions, result.layouts).to_summary().to_dict()
        assert data["layouts"][0]["descriptionColumn"] is None
        assert [d["description"] for d in data["questions"][0]["answerCellDetails"]] == [""]
        assert set(data) == TOP_LEVEL


def test_details_keep_truncation_flag():
    result = parse_rows([["題號", "題目", "作答"], ["1", "字" * 501, "a"]])
    data = GuidedNotesImport("id", "T", result.questions, result.layouts).to_summary().to_dict()
    detail = data["questions"][0]["answerCellDetails"][0]
    assert (len(detail["description"]), detail["descriptionTruncated"]) == (500, True)


def test_summary_still_has_no_spreadsheet_id_or_credentials():
    result = parse(snapshot_of_xlsx(GROUP_SAMPLE))
    text = str(GuidedNotesImport("SECRET-SPREADSHEET-ID", "T", result.questions, result.layouts).to_summary().to_dict())
    assert "SECRET-SPREADSHEET-ID" not in text
