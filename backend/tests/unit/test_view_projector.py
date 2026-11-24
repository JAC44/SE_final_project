"""ViewProjector：依「角色 × 階段」產生唯一的 view（contracts/view-projection.md）。

US1：題目下發。US3 的學生 × 階段隔離矩陣在檔案下半部（T023）；老師端與「結果已公布」於 T038 擴充。
"""

import json

import pytest

from app.domain.phase import ActivityPhase
from app.services.view_projector import ViewProjector
from tests.answering_helpers import import_rows, import_sample, set_phase
from tests.fakes.fake_sheets_gateway import (
    GROUP_SAMPLE,
    SINGLE_SAMPLE,
    VARIATION_SAMPLE,
    FakeSheetsGateway,
)

FORBIDDEN_KEYS = {"cell", "sheetName", "spreadsheetId", "numberCell", "answerCells", "layouts"}


def all_keys(node) -> set[str]:
    """遞迴取得所有 dict 鍵名。"""
    keys: set[str] = set()
    if isinstance(node, dict):
        for k, v in node.items():
            keys.add(k)
            keys |= all_keys(v)
    elif isinstance(node, list):
        for item in node:
            keys |= all_keys(item)
    return keys


@pytest.fixture
def projector(state):
    return ViewProjector(state)


# ---------------------------------------------------------------- 準備中


def test_student_preparing_view_has_exactly_three_keys(state, projector, make_student_session):
    import_sample(state, GROUP_SAMPLE)  # 題庫已匯入也一樣：準備中不得出現題目
    student = make_student_session("Group3")
    assert projector.project(student) == {"role": "student", "phase": "PREPARING", "group": "Group3"}


def test_teacher_preparing_view_is_exactly_role_and_phase(state, projector, make_teacher_session):
    import_sample(state, GROUP_SAMPLE)
    teacher = make_teacher_session()
    assert projector.project(teacher) == {"role": "teacher", "phase": "PREPARING"}


# ---------------------------------------------------------------- 搶答中（題組版）


def test_student_answering_questions_follow_bank_order_and_counts(
    state, projector, make_student_session
):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)
    view = projector.project(make_student_session("Group1"))

    assert view["role"] == "student"
    assert view["phase"] == "ANSWERING"
    assert view["group"] == "Group1"
    assert [(q["number"], q["cellCount"]) for q in view["questions"]] == [
        ("1", 2),
        ("2", 2),
        ("3", 1),
        ("4", 1),
    ]
    for q in view["questions"]:
        assert set(q) == {"number", "cellCount", "cells"}
        assert [c["index"] for c in q["cells"]] == list(range(1, q["cellCount"] + 1))
        for cell in q["cells"]:
            assert set(cell) == {"index", "description", "descriptionTruncated"}


def test_group_sample_q1_descriptions_are_the_original_c5_and_c6(
    state, projector, make_student_session
):
    gateway = FakeSheetsGateway.from_xlsx(GROUP_SAMPLE)
    from tests.answering_helpers import import_from_gateway

    import_from_gateway(state, gateway)
    set_phase(state, ActivityPhase.ANSWERING)
    sheet = gateway.snapshot.sheets[0]
    c5, c6 = sheet.text(4, 2), sheet.text(5, 2)  # C5、C6（0 起算）
    assert c5 and c6

    q1 = projector.project(make_student_session("Group1"))["questions"][0]
    assert [c["description"] for c in q1["cells"]] == [c5, c6]
    assert all(c["descriptionTruncated"] is False for c in q1["cells"])


def test_student_answering_view_has_no_own_submissions_yet(state, projector, make_student_session):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)
    view = projector.project(make_student_session("Group1"))
    assert view["ownSubmissions"] == []


def test_empty_description_is_empty_string_not_missing(state, projector, make_student_session):
    import_rows(state, [("1", ["有敘述"]), ("2", [""])])
    set_phase(state, ActivityPhase.ANSWERING)
    questions = projector.project(make_student_session("Group1"))["questions"]
    assert questions[0]["cells"][0]["description"] == "有敘述"
    assert questions[1]["cells"][0] == {"index": 1, "description": "", "descriptionTruncated": False}


def test_truncated_flag_is_passed_through(state, projector, make_student_session):
    import_rows(state, [("1", ["字" * 600])])
    set_phase(state, ActivityPhase.ANSWERING)
    cell = projector.project(make_student_session("Group1"))["questions"][0]["cells"][0]
    assert cell["descriptionTruncated"] is True
    assert len(cell["description"]) == 500


def test_serialized_student_view_has_no_sheet_locations_or_ids(
    state, projector, make_student_session
):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ANSWERING)
    view = projector.project(make_student_session("Group1"))
    assert not (all_keys(view) & FORBIDDEN_KEYS)
    text = json.dumps(view, ensure_ascii=False)
    for needle in ("fake-spreadsheet-id", "學習單!", "!G5", "G5", "G6", "B5"):
        assert needle not in text, needle


def test_questions_is_empty_list_when_bank_is_empty(state, projector, make_student_session):
    assert state.question_bank.current() is None
    set_phase(state, ActivityPhase.ANSWERING)
    view = projector.project(make_student_session("Group1"))
    assert view["questions"] == []
    assert view["ownSubmissions"] == []


def test_student_ended_view_is_awaiting_confirmation_only(state, projector, make_student_session):
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, ActivityPhase.ENDED)
    assert projector.project(make_student_session("Group2")) == {
        "role": "student",
        "phase": "ENDED",
        "group": "Group2",
        "awaitingConfirmation": True,
    }


# ------------------------------------- 三份範本（題數、題號、格數、敘述都取自題庫，不寫死欄位或列號）

SAMPLES = [
    pytest.param(GROUP_SAMPLE, [("1", 2), ("2", 2), ("3", 1), ("4", 1)], id="題組版"),
    pytest.param(SINGLE_SAMPLE, [(str(i), 1) for i in range(1, 7)], id="單題版"),
    pytest.param(VARIATION_SAMPLE, [("Q1", 1), ("Q2", 2), ("Q3", 1)], id="格式變化版"),
]


@pytest.mark.parametrize(("sample", "shape"), SAMPLES)
def test_view_questions_come_from_the_question_bank(
    state, projector, make_student_session, sample, shape
):
    imported = import_sample(state, sample)
    set_phase(state, ActivityPhase.ANSWERING)
    questions = projector.project(make_student_session("Group1"))["questions"]

    assert [(q["number"], q["cellCount"]) for q in questions] == shape
    assert len(questions) == len(imported.questions)
    for view_q, bank_q in zip(questions, imported.questions, strict=True):
        assert view_q["number"] == bank_q.number
        assert view_q["cellCount"] == len(bank_q.answer_cells)
        assert [c["description"] for c in view_q["cells"]] == [
            a.description for a in bank_q.answer_cells
        ]
        assert [c["descriptionTruncated"] for c in view_q["cells"]] == [
            a.description_truncated for a in bank_q.answer_cells
        ]
        assert all(c["description"] for c in view_q["cells"])  # 三份範本每格都有敘述


def test_variation_sample_descriptions_are_the_original_cells(
    state, projector, make_student_session
):
    from tests.answering_helpers import import_from_gateway

    gateway = FakeSheetsGateway.from_xlsx(VARIATION_SAMPLE)
    import_from_gateway(state, gateway)
    set_phase(state, ActivityPhase.ANSWERING)
    sheet = next(s for s in gateway.snapshot.sheets if s.name == "練習")
    expected = [sheet.text(r, 1) for r in (2, 3, 4, 5)]  # B3、B4、B5、B6
    questions = projector.project(make_student_session("Group1"))["questions"]
    flat = [c["description"] for q in questions for c in q["cells"]]
    assert flat == expected


# ---------------------------------------------------------------- US3：學生 × 階段隔離矩陣（T023）
# 老師端與 RESULT_PUBLISHED 於 T038 擴充。

from tests.isolation import (  # noqa: E402
    GROUPS,
    assert_student_isolated,
    build_scenario,
    marker,
    submit_marked_answers,
)

MATRIX_PHASES = [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.ENDED]


@pytest.fixture
def marked(client, state):
    """三組都已送出全部題目（帶標記的答案）；階段停在搶答中，由各測試再切換。"""
    scenario = build_scenario(state)
    submit_marked_answers(client, state, scenario)
    return scenario


@pytest.mark.parametrize("phase", MATRIX_PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_student_view_matrix_never_leaks_other_groups(state, marked, phase, group):
    set_phase(state, phase)
    view = state.view_projector.project(marked.students[group])
    assert view["phase"] == phase.name
    assert view["group"] == group
    assert_student_isolated(view, phase=phase.name, group=group, scenario=marked)


@pytest.mark.parametrize("group", GROUPS)
def test_answering_view_contains_own_answers_and_only_own(state, marked, group):
    view = state.view_projector.project(marked.students[group])
    own = view["ownSubmissions"]
    assert [s["questionNumber"] for s in own] == ["1", "2", "3", "4"]
    for submission in own:
        assert set(submission) == {"questionNumber", "answers"}
        assert set(submission["answers"]) == {marker(group, submission["questionNumber"])}


def test_ended_view_is_exactly_four_keys_even_with_own_submissions(state, marked):
    set_phase(state, ActivityPhase.ENDED)
    view = state.view_projector.project(marked.students["Group1"])
    assert view == {
        "role": "student",
        "phase": "ENDED",
        "group": "Group1",
        "awaitingConfirmation": True,
    }


def test_preparing_view_is_exactly_three_keys_even_with_submissions_in_the_book(state, marked):
    set_phase(state, ActivityPhase.PREPARING)
    assert state.view_projector.project(marked.students["Group2"]) == {
        "role": "student",
        "phase": "PREPARING",
        "group": "Group2",
    }


# ---------------------------------------------------------------- US4：老師作答狀況（T028）


@pytest.fixture
def board_state(client, state):
    """題組版、Group2 先送出題 1、Group1 後送出題 1、Group3 只送出題 3；階段為搶答中。"""
    scenario = build_scenario(state)
    def post(group, number, answers):
        r = client.post(
            "/api/answers",
            json={"questionNumber": number, "answers": answers},
            headers={"Authorization": f"Bearer {scenario.students[group].session_id}"},
        )
        assert r.status_code == 200, r.text

    post("Group2", "1", ["二-1", "二-2"])
    post("Group1", "1", ["一-1", "一-2"])
    post("Group3", "3", ["三-3"])
    return scenario


@pytest.mark.parametrize("phase", [ActivityPhase.ANSWERING, ActivityPhase.ENDED], ids=lambda p: p.name)
def test_teacher_view_groups_include_every_group_in_list_order(state, board_state, phase):
    set_phase(state, phase)
    view = state.view_projector.project(board_state.teacher)
    expected = [g.code for g in state.group_registry.list_with_member_counts()]
    assert view["groups"] == expected
    assert "Group10" in view["groups"]  # 成員數 0 的組也在
    assert state.session_registry.member_count("Group10") == 0


@pytest.mark.parametrize("phase", [ActivityPhase.ANSWERING, ActivityPhase.ENDED], ids=lambda p: p.name)
def test_teacher_board_follows_question_order_and_rank_order(state, board_state, phase):
    set_phase(state, phase)
    view = state.view_projector.project(board_state.teacher)
    board = view["board"]
    assert [b["question"]["number"] for b in board] == ["1", "2", "3", "4"]
    for entry in board:
        assert set(entry) == {"question", "submissions"}
        assert set(entry["question"]) == {"number", "cellCount", "cells"}
        assert entry["question"]["cells"][0]["description"]  # 題目敘述一併提供

    q1, q2, q3, q4 = (b["submissions"] for b in board)
    assert q1 == [
        {"group": "Group2", "rank": 1, "answers": ["二-1", "二-2"]},
        {"group": "Group1", "rank": 2, "answers": ["一-1", "一-2"]},
    ]
    assert q2 == [] and q4 == []
    assert q3 == [{"group": "Group3", "rank": 1, "answers": ["三-3"]}]


def test_teacher_answering_view_has_exactly_the_documented_keys(state, board_state):
    view = state.view_projector.project(board_state.teacher)
    assert set(view) == {"role", "phase", "groups", "board"}
    assert view["role"] == "teacher" and view["phase"] == "ANSWERING"
    text = json.dumps(view)
    for forbidden in ("submittedBy", "receivedSeq", "decisions", "results"):
        assert forbidden not in text
    for session_id in board_state.session_ids:
        assert session_id not in text


def test_no_view_contains_submitted_by_or_received_seq_in_any_phase(state, marked):
    for phase in MATRIX_PHASES:
        set_phase(state, phase)
        for student in marked.students.values():
            text = json.dumps(state.view_projector.project(student))
            assert "submittedBy" not in text and "receivedSeq" not in text


# ------------------------------- T038：矩陣擴充到「結果已公布」與老師端四個階段（真實的階段轉換）

from tests.isolation import assert_teacher_view, play_to  # noqa: E402

ALL_PHASES = list(ActivityPhase)


def played(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    assert state.activity.phase is phase
    return scenario


@pytest.mark.parametrize("phase", ALL_PHASES, ids=lambda p: p.name)
@pytest.mark.parametrize("group", GROUPS)
def test_student_matrix_with_real_transitions_covers_every_phase(client, state, phase, group):
    scenario = played(client, state, phase)
    view = state.view_projector.project(scenario.students[group])
    assert view["phase"] == phase.name
    assert_student_isolated(view, phase=phase.name, group=group, scenario=scenario)


@pytest.mark.parametrize("group", GROUPS)
def test_published_student_view_has_every_groups_answers_and_ranks(client, state, group):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    view = state.view_projector.project(scenario.students[group])
    assert set(view) == {"role", "phase", "group", "results"}
    assert [r["question"]["number"] for r in view["results"]] == ["1", "2", "3", "4"]
    for result in view["results"]:
        number = result["question"]["number"]
        assert [(s["group"], s["rank"]) for s in result["submissions"]] == [
            ("Group1", 1),
            ("Group2", 2),
            ("Group3", 3),
        ]
        for s in result["submissions"]:
            assert set(s["answers"]) == {marker(s["group"], number)}
        assert result["decision"] == {"kind": "WINNER", "winnerGroup": "Group1"}  # 預設：最早提交
        assert all(c["description"] for c in result["question"]["cells"])


@pytest.mark.parametrize("phase", ALL_PHASES, ids=lambda p: p.name)
def test_teacher_matrix_covers_every_phase(client, state, phase):
    scenario = played(client, state, phase)
    view = state.view_projector.project(scenario.teacher)
    assert_teacher_view(view, phase=phase.name, scenario=scenario)


def test_teacher_ended_view_has_default_decisions_in_question_order(client, state):
    scenario = played(client, state, ActivityPhase.ENDED)
    view = state.view_projector.project(scenario.teacher)
    assert view["decisions"] == [
        {"questionNumber": n, "kind": "WINNER", "winnerGroup": "Group1", "isDefault": True}
        for n in ("1", "2", "3", "4")
    ]


def test_teacher_published_view_keeps_the_board_next_to_the_results(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    view = state.view_projector.project(scenario.teacher)
    assert view["results"] == state.view_projector.project(scenario.students["Group1"])["results"]
    assert "decisions" not in view
    assert [len(b["submissions"]) for b in view["board"]] == [3, 3, 3, 3]
