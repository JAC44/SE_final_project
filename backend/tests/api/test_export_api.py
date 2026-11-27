"""GET /api/results/export.csv（contracts/http-api.md、csv-format.md）。"""

import csv
import io
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_rows, recv
from tests.isolation import build_scenario, play_to

URL = "/api/results/export.csv"
TZ = timezone(timedelta(hours=8))
FIXED = datetime(2026, 11, 25, 14, 30, 5, tzinfo=TZ)  # 本機時間 14:30:05，UTC 06:30:05
EXPECTED_DISPOSITION = (
    'attachment; filename="quiz-results_20261125-143005.csv"; '
    "filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv"
)


def played(client, state, phase):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, phase)
    state.export_clock = lambda: FIXED
    return scenario


def rows_of(response) -> list[list[str]]:
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))


# ------------------------------------------------------------ 階段與身分


@pytest.mark.parametrize(
    "phase", [ActivityPhase.PREPARING, ActivityPhase.ANSWERING, ActivityPhase.ENDED], ids=lambda p: p.name
)
def test_export_before_publish_is_rejected_with_phase(client, state, phase):
    scenario = played(client, state, phase)
    r = client.get(URL, headers=bearer(scenario.teacher))
    assert r.status_code == 409
    assert r.json() == {
        "error": {"code": "RESULT_NOT_PUBLISHED", "message": "結果公布後才能匯出或寫回", "phase": phase.name}
    }
    assert state.export_state.csv_exported_at is None


def test_student_forbidden_and_anonymous_unauthenticated(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    r = client.get(URL, headers=bearer(scenario.students["Group1"]))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"
    anonymous = client.get(URL)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHENTICATED"


# ------------------------------------------------------------ 成功


def test_success_headers_and_body(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    r = client.get(URL, headers=bearer(scenario.teacher))
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert r.headers["content-disposition"] == EXPECTED_DISPOSITION
    assert r.headers["cache-control"] == "no-store"
    assert r.content[:3] == b"\xef\xbb\xbf"

    parsed = rows_of(r)
    assert parsed[0] == ["題號", "組別", "作答格序號", "答案", "搶答順位", "是否勝出", "本題判定"]
    # SC-001：三組 × 題組版範本的 6 個作答格（題 1、2 各 2 格，題 3、4 各 1 格）＝ 18 列
    assert len(parsed) - 1 == 18
    assert all(len(row) == 7 for row in parsed)


def test_csv_ranks_winners_and_decisions_come_from_the_server(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    parsed = rows_of(client.get(URL, headers=bearer(scenario.teacher)))[1:]
    q1 = [row for row in parsed if row[0] == "1"]
    assert [(row[1], row[2], row[4], row[5], row[6]) for row in q1] == [
        ("Group1", "1", "1", "是", "Group1"),
        ("Group1", "2", "1", "是", "Group1"),
        ("Group2", "1", "2", "否", "Group1"),
        ("Group2", "2", "2", "否", "Group1"),
        ("Group3", "1", "3", "否", "Group1"),
        ("Group3", "2", "3", "否", "Group1"),
    ]
    assert q1[0][3] == "SECRET-Group1-Q1"  # 答案原文


def test_csv_follows_a_changed_decision(client, state):
    scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
    play_to(client, state, scenario, ActivityPhase.ENDED)
    decided = client.post(
        "/api/results/decisions",
        json={"questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group3"},
        headers=bearer(scenario.teacher),
    )
    assert decided.status_code == 200
    client.post("/api/activity/phase/publish-result", headers=bearer(scenario.teacher))
    q1 = [row for row in rows_of(client.get(URL, headers=bearer(scenario.teacher))) if row[0] == "1"]
    assert {row[1]: row[5] for row in q1} == {"Group1": "否", "Group2": "否", "Group3": "是"}
    assert {row[6] for row in q1} == {"Group3"}
    assert {row[1]: row[4] for row in q1} == {"Group1": "1", "Group2": "2", "Group3": "3"}  # 順位不變


def test_csv_exported_at_is_recorded_when_the_snapshot_is_taken(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    assert state.export_state.csv_exported_at is None
    assert client.get(URL, headers=bearer(scenario.teacher)).status_code == 200
    assert state.export_state.csv_exported_at == FIXED
    view = client.get("/api/view", headers=bearer(scenario.teacher)).json()["view"]
    assert view["export"]["csvExportedAt"] == "2026-11-25T06:30:05Z"


def test_export_succeeds_while_a_writeback_is_in_progress(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    state.export_state.writeback_in_progress = True  # 寫回不阻擋匯出
    r = client.get(URL, headers=bearer(scenario.teacher))
    assert r.status_code == 200
    assert state.export_state.writeback_in_progress is True


def test_two_teachers_exporting_at_once_get_identical_content(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    teacher2 = state.session_registry.create_teacher()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(client.get, URL, headers=bearer(who)) for who in (scenario.teacher, teacher2)
        ]
        responses = [f.result() for f in futures]
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].content == responses[1].content
    assert responses[0].headers["content-disposition"] == EXPECTED_DISPOSITION


# ------------------------------------------------------------ 推送


def test_export_pushes_only_to_teachers_and_students_receive_nothing(client, state):
    scenario = played(client, state, ActivityPhase.RESULT_PUBLISHED)
    teacher2 = state.session_registry.create_teacher()
    with ExitStack() as stack:
        def connect(session):
            ws = stack.enter_context(client.websocket_connect("/ws"))
            ws.send_json({"type": "auth", "token": session.session_id})
            assert ws.receive_json()["type"] == "snapshot"
            return ws

        t1, t2 = connect(scenario.teacher), connect(teacher2)
        students = [connect(s) for s in scenario.students.values()]

        assert client.get(URL, headers=bearer(scenario.teacher)).status_code == 200
        for ws in (t1, t2):
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            assert msg["view"]["export"]["csvExportedAt"] == "2026-11-25T06:30:05Z"
        for ws in students:  # 學生下一則就是 pong
            ws.send_json({"type": "ping"})
            assert recv(ws) == {"type": "pong"}


# ------------------------------------------------------------ 效能（SC-006）


def test_export_of_100_questions_and_10_groups_finishes_within_3_seconds(client, state):
    import_rows(state, [(str(i), [f"敘述 {i}"]) for i in range(1, 101)])
    teacher = state.session_registry.create_teacher()
    students = [state.session_registry.create_student(f"Group{g}") for g in range(1, 11)]
    assert client.post("/api/activity/phase/open-answering", headers=bearer(teacher)).status_code == 200
    for student in students:
        for i in range(1, 101):
            r = client.post(
                "/api/answers",
                json={"questionNumber": str(i), "answers": [f"{student.group_code}-答案-{i}"]},
                headers=bearer(student),
            )
            assert r.status_code == 200
    assert client.post("/api/activity/phase/end-answering", headers=bearer(teacher)).status_code == 200
    assert client.post("/api/activity/phase/publish-result", headers=bearer(teacher)).status_code == 200

    start = time.monotonic()
    r = client.get(URL, headers=bearer(teacher))
    elapsed = time.monotonic() - start
    assert r.status_code == 200
    assert len(rows_of(r)) - 1 == 1000
    assert elapsed < 3


# ------------------------------------------------------------ 第二場不含第一場資料（SC-008、FR-026）


def run_round(client, state, teacher, groups, bank, marker):
    import_rows(state, bank)
    assert client.post("/api/activity/phase/open-answering", headers=bearer(teacher)).status_code == 200
    for group in groups:
        student = state.session_registry.create_student(group)
        for q in state.question_bank.current().questions:
            texts = [f"{marker}{group}-{q.number}-{i}" for i in range(len(q.answer_cells))]
            r = client.post(
                "/api/answers",
                json={"questionNumber": q.number, "answers": texts},
                headers=bearer(student),
            )
            assert r.status_code == 200, r.text
    assert client.post("/api/activity/phase/end-answering", headers=bearer(teacher)).status_code == 200
    assert client.post("/api/activity/phase/publish-result", headers=bearer(teacher)).status_code == 200


def test_second_round_with_the_same_question_numbers_shows_only_the_second_round(client, state):
    """第二場沿用相同題號：若重新開始漏清第一場的提交，第一場的組別、答案與順位會出現在這份 CSV。"""
    teacher = state.session_registry.create_teacher()
    state.export_clock = lambda: FIXED
    bank = [("1", ["一"]), ("2", ["二"])]
    run_round(client, state, teacher, ["Group1", "Group2"], bank, "ROUND1-")
    assert client.post("/api/activity/phase/restart", headers=bearer(teacher)).status_code == 200
    run_round(client, state, teacher, ["Group3"], [("1", ["第二場一"]), ("2", ["第二場二"])], "ROUND2-")

    response = client.get(URL, headers=bearer(teacher))
    parsed = rows_of(response)[1:]
    text = response.content.decode("utf-8-sig")
    assert "ROUND1-" not in text and "Group1" not in text and "Group2" not in text
    assert [(row[0], row[1], row[4], row[5], row[6]) for row in parsed] == [
        ("1", "Group3", "1", "是", "Group3"),  # 第二場第一個送出的組：順位 1，預設勝出
        ("2", "Group3", "1", "是", "Group3"),
    ]


def test_second_round_csv_contains_nothing_from_the_first_round(client, state):
    teacher = state.session_registry.create_teacher()
    state.export_clock = lambda: FIXED
    run_round(client, state, teacher, ["Group1", "Group2"], [("1", ["一"]), ("2", ["二", "二乙"])], "ROUND1-")
    first = client.get(URL, headers=bearer(teacher))
    assert b"ROUND1-" in first.content  # 第一場確實有這些資料
    assert state.export_state.csv_exported_at == FIXED

    assert client.post("/api/activity/phase/restart", headers=bearer(teacher)).status_code == 200
    assert state.export_state.csv_exported_at is None  # 匯出紀錄已清除
    run_round(client, state, teacher, ["Group3"], [("11", ["第二場一"]), ("12", ["第二場二"])], "ROUND2-")

    second = client.get(URL, headers=bearer(teacher))
    assert second.status_code == 200
    text = second.content.decode("utf-8-sig")
    assert "ROUND1-" not in text  # 沒有第一場的答案
    parsed = rows_of(second)[1:]
    assert {row[0] for row in parsed} == {"11", "12"}  # 沒有第一場的題號
    assert {row[1] for row in parsed} == {"Group3"}  # 第一場送出的 Group1、Group2 不出現
    assert "Group1" not in text and "Group2" not in text
    assert len(parsed) == 2
    assert all(row[3].startswith("ROUND2-") for row in parsed)
