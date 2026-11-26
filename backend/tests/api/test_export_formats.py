"""不同格式的 Guided Notes 都能正確匯出與寫回（US4、constitution 原則 IV）：題組版、單題版、格式變化版。

位置全部取自匯入時的辨識結果；測試只斷言範本本身的版面事實，程式不寫死任何儲存格或工作表名稱。
"""

import csv
import io

import pytest

from tests.answering_helpers import bearer
from tests.fakes.fake_sheets_gateway import (
    GROUP_SAMPLE,
    SINGLE_SAMPLE,
    VARIATION_SAMPLE,
    FakeSheetsGateway,
)
from tests.writeback_helpers import LINK, cell


def run_round(client, state, sample):
    """用範本完成一場並公布：Group1 先送出（順位 1，預設勝出），Group2 後送出。"""
    gateway = FakeSheetsGateway.from_xlsx(sample)
    state.import_service.gateway = gateway
    teacher = state.session_registry.create_teacher()
    students = {g: state.session_registry.create_student(g) for g in ("Group1", "Group2")}
    imported = client.post("/api/questions/import", json={"source": LINK}, headers=bearer(teacher))
    assert imported.status_code == 200, imported.text
    assert client.post("/api/activity/phase/open-answering", headers=bearer(teacher)).status_code == 200
    questions = state.question_bank.current().questions
    for group, student in students.items():
        for q in questions:
            texts = [f"{group}-{q.number}-{i}" for i in range(1, len(q.answer_cells) + 1)]
            r = client.post(
                "/api/answers",
                json={"questionNumber": q.number, "answers": texts},
                headers=bearer(student),
            )
            assert r.status_code == 200, r.text
    assert client.post("/api/activity/phase/end-answering", headers=bearer(teacher)).status_code == 200
    assert client.post("/api/activity/phase/publish-result", headers=bearer(teacher)).status_code == 200
    return teacher, gateway


def csv_rows(client, teacher):
    r = client.get("/api/results/export.csv", headers=bearer(teacher))
    assert r.status_code == 200
    return list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))[1:]


def writes(gateway):
    return [(w.sheet_name, w.cell, w.text) for w in gateway.applied_writes()]


# ------------------------------------------------------------ 單題版


def test_single_question_sample_csv_and_writeback(client, state):
    teacher, gateway = run_round(client, state, SINGLE_SAMPLE)

    rows = csv_rows(client, teacher)
    assert [r[0] for r in rows] == ["1", "1", "2", "2", "3", "3", "4", "4", "5", "5", "6", "6"]  # 試算表原寫法
    assert {r[2] for r in rows} == {"1"}  # 每題只有 1 個作答格：序號皆為 1
    assert len(rows) == 12  # 6 題 × 2 組

    r = client.post("/api/writeback", headers=bearer(teacher))
    assert r.status_code == 200 and r.json()["status"] == "SUCCEEDED"
    assert writes(gateway) == [
        ("學習單", "G5", "Group1-1-1"),
        ("學習單", "G7", "Group1-2-1"),
        ("學習單", "G9", "Group1-3-1"),
        ("學習單", "G11", "Group1-4-1"),
        ("學習單", "G13", "Group1-5-1"),
        ("學習單", "G15", "Group1-6-1"),
    ]
    assert cell(gateway, "學習單", "H5") in (None, "")  # G5:H5 合併：只寫左上角


# ------------------------------------------------------------ 格式變化版


def test_variation_sample_uses_the_sheet_wording_and_writes_only_the_practice_sheet(client, state):
    gateway = FakeSheetsGateway.from_xlsx(VARIATION_SAMPLE)
    before = [list(map(list, s.values)) for s in gateway.snapshot.sheets]
    teacher, gateway = run_round(client, state, VARIATION_SAMPLE)

    rows = csv_rows(client, teacher)
    assert [r[0] for r in rows] == ["Q1", "Q1", "Q2", "Q2", "Q2", "Q2", "Q3", "Q3"]  # 題號是試算表的原寫法
    assert [(r[0], r[1], r[2]) for r in rows if r[1] == "Group1"] == [
        ("Q1", "Group1", "1"),
        ("Q2", "Group1", "1"),
        ("Q2", "Group1", "2"),
        ("Q3", "Group1", "1"),
    ]

    r = client.post("/api/writeback", headers=bearer(teacher))
    assert r.status_code == 200 and r.json()["status"] == "SUCCEEDED"
    assert writes(gateway) == [
        ("練習", "E3", "Group1-Q1-1"),
        ("練習", "E4", "Group1-Q2-1"),
        ("練習", "E5", "Group1-Q2-2"),
        ("練習", "E6", "Group1-Q3-1"),
    ]
    # 工作表「說明」完全不變
    notes = next(s for s in gateway.snapshot.sheets if s.name == "說明")
    original_notes = next(
        s for s, name in zip(before, ["練習", "說明"], strict=True) if name == "說明"
    )
    assert [list(row) for row in notes.values] == original_notes
    assert len(gateway.writes_log) == 1


# ------------------------------------------------------------ 題組版


def test_group_sample_writes_the_top_left_of_merged_answer_cells_in_question_order(client, state):
    teacher, gateway = run_round(client, state, GROUP_SAMPLE)

    r = client.post("/api/writeback", headers=bearer(teacher))
    assert r.status_code == 200 and r.json()["status"] == "SUCCEEDED"
    assert writes(gateway) == [
        # 由 005 修訂：題 1、2 的作答格由 G 欄（小題標號）改為 H 欄
        ("學習單", "H5", "Group1-1-1"),
        ("學習單", "H6", "Group1-1-2"),
        ("學習單", "H8", "Group1-2-1"),
        ("學習單", "H9", "Group1-2-2"),
        ("學習單", "G11", "Group1-3-1"),  # G11:H11 合併：左上角
        ("學習單", "G13", "Group1-4-1"),  # G13:H13 合併：左上角
    ]
    assert cell(gateway, "學習單", "H11") in (None, "") and cell(gateway, "學習單", "H13") in (None, "")
    # 題內順序不互換
    assert cell(gateway, "學習單", "H5") == "Group1-1-1" and cell(gateway, "學習單", "H6") == "Group1-1-2"  # 由 005 修訂：原為 G5、G6
    assert cell(gateway, "學習單", "G5") == "（1）" and cell(gateway, "學習單", "G6") == "（2）"  # 標號保留

    rows = csv_rows(client, teacher)
    assert len(rows) == 12  # 6 個作答格 × 2 組


@pytest.mark.parametrize("sample", [GROUP_SAMPLE, SINGLE_SAMPLE, VARIATION_SAMPLE], ids=["題組版", "單題版", "格式變化版"])
def test_every_sample_exports_one_csv_row_per_submitted_cell(client, state, sample):
    teacher, _ = run_round(client, state, sample)
    expected = 2 * sum(len(q.answer_cells) for q in state.question_bank.current().questions)
    assert len(csv_rows(client, teacher)) == expected
