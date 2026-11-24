"""資訊隔離測試的共用掃描（contracts/view-projection.md「學生投影永遠不含」）。

以帶標記的答案（SECRET-<組>-Q<題>）跑完各階段，再對學生收到的每一份 JSON（view、HTTP 回應、
WebSocket 訊息）做兩種掃描：遞迴比對禁止的鍵名、字串搜尋他組的標記與組別代碼。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, import_sample, set_phase
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE

GROUPS = ("Group1", "Group2", "Group3")

# 不論階段，學生都不得看到
ALWAYS_FORBIDDEN_KEYS = {"submittedBy", "receivedSeq", "cell", "sheetName", "spreadsheetId", "numberCell"}
# 搶答中另外不得出現
ANSWERING_FORBIDDEN_KEYS = {"rank", "decision", "results"}
# 已結束另外不得出現（連本組答案也沒有）
ENDED_FORBIDDEN_KEYS = {"questions", "ownSubmissions", "results", "answers", "rank", "decision"}
PREPARING_FORBIDDEN_KEYS = {"questions", "results", "ownSubmissions"}


def marker(group: str, number: str) -> str:
    return f"SECRET-{group}-Q{number}"


def all_keys(node) -> set[str]:
    keys: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            keys.add(key)
            keys |= all_keys(value)
    elif isinstance(node, list):
        for item in node:
            keys |= all_keys(item)
    return keys


@dataclass
class Scenario:
    students: dict  # 組別代碼 -> StudentMember
    teacher: object
    session_ids: set[str]

    def others(self, group: str) -> list[str]:
        return [g for g in GROUPS if g != group]


def build_scenario(state, *, phase: ActivityPhase = ActivityPhase.ANSWERING) -> Scenario:
    """題組版範本、三組各 1 名學生與 1 名老師；階段直接設定（不產生推送）。"""
    import_sample(state, GROUP_SAMPLE)
    set_phase(state, phase)
    students = {g: state.session_registry.create_student(g) for g in GROUPS}
    teacher = state.session_registry.create_teacher()
    ids = {s.session_id for s in students.values()} | {teacher.session_id}
    return Scenario(students, teacher, ids)


def submit_marked_answers(client, state, scenario: Scenario) -> None:
    """三組各自送出所有題目，每格答案都是該組該題的標記。需要階段為搶答中。"""
    for group, student in scenario.students.items():
        for question in state.question_bank.current().questions:
            texts = [marker(group, question.number)] * len(question.answer_cells)
            r = client.post(
                "/api/answers",
                json={"questionNumber": question.number, "answers": texts},
                headers=bearer(student),
            )
            assert r.status_code == 200, r.text


def advance(client, scenario: Scenario, action: str) -> None:
    """老師以 HTTP 轉換階段（open-answering、end-answering、publish-result）。"""
    r = client.post(f"/api/activity/phase/{action}", headers=bearer(scenario.teacher))
    assert r.status_code == 200, r.text


def play_to(client, state, scenario: Scenario, phase: ActivityPhase) -> None:
    """從準備中的場景用真實轉換（含判定掛鉤）走到 phase。搶答中之後三組都已送出帶標記的答案。"""
    if phase is ActivityPhase.PREPARING:
        return
    advance(client, scenario, "open-answering")
    submit_marked_answers(client, state, scenario)
    if phase is ActivityPhase.ANSWERING:
        return
    advance(client, scenario, "end-answering")
    if phase is ActivityPhase.ENDED:
        return
    advance(client, scenario, "publish-result")


def assert_student_isolated(payload, *, phase: str, group: str, scenario: Scenario) -> None:
    """payload 是學生收到的任何 JSON。phase 為該份資料所屬的階段名稱。"""
    text = json.dumps(payload, ensure_ascii=False)
    keys = all_keys(payload)

    assert not (keys & ALWAYS_FORBIDDEN_KEYS), keys & ALWAYS_FORBIDDEN_KEYS
    for session_id in scenario.session_ids:
        assert session_id not in text

    if phase == "PREPARING":
        assert not (keys & PREPARING_FORBIDDEN_KEYS), keys & PREPARING_FORBIDDEN_KEYS
        assert "SECRET" not in text
    elif phase == "ANSWERING":
        assert not (keys & ANSWERING_FORBIDDEN_KEYS), keys & ANSWERING_FORBIDDEN_KEYS
        for other in scenario.others(group):
            assert other not in text  # 他組的組別代碼不得出現
            assert f"SECRET-{other}-" not in text
    elif phase == "ENDED":
        assert not (keys & ENDED_FORBIDDEN_KEYS), keys & ENDED_FORBIDDEN_KEYS
        assert "SECRET" not in text  # 連本組答案也沒有（clarify Q2）
        for other in scenario.others(group):
            assert other not in text
    elif phase == "RESULT_PUBLISHED":
        # 公布後：每題的判定、各組答案與 rank 都公開；仍不得有 ALWAYS_FORBIDDEN_KEYS（上方已檢查）
        view = payload.get("view", payload) if isinstance(payload, dict) else payload
        assert "results" in view
        assert "awaitingConfirmation" not in view
        for result in view["results"]:
            assert set(result) == {"question", "decision", "submissions"}
            assert set(result["decision"]) == {"kind", "winnerGroup"}
            for submission in result["submissions"]:
                assert set(submission) == {"group", "rank", "answers"}


TEACHER_KEYS = {
    "PREPARING": {"role", "phase"},
    "ANSWERING": {"role", "phase", "groups", "board"},
    "ENDED": {"role", "phase", "groups", "board", "decisions"},
    "RESULT_PUBLISHED": {"role", "phase", "groups", "board", "results"},
}


def assert_teacher_view(payload, *, phase: str, scenario: Scenario) -> None:
    """payload 可以是 view，或含 view 的訊息／回應。老師任何階段都看不到 submittedBy、receivedSeq 與位置資訊。"""
    view = payload["view"] if isinstance(payload, dict) and "view" in payload else payload
    assert view["role"] == "teacher"
    assert view["phase"] == phase
    assert set(view) == TEACHER_KEYS[phase]
    text = json.dumps(view, ensure_ascii=False)
    assert not (all_keys(view) & ALWAYS_FORBIDDEN_KEYS), all_keys(view) & ALWAYS_FORBIDDEN_KEYS
    for session_id in scenario.session_ids:
        assert session_id not in text
    if phase == "PREPARING":
        assert "SECRET" not in text
    if phase in ("ANSWERING", "ENDED", "RESULT_PUBLISHED"):
        assert view["groups"]  # 含所有組別
        for entry in view["board"]:
            assert set(entry) == {"question", "submissions"}
            for submission in entry["submissions"]:
                assert set(submission) == {"group", "rank", "answers"}
    if phase == "ENDED":
        for d in view["decisions"]:
            assert set(d) == {"questionNumber", "kind", "winnerGroup", "isDefault"}
    if phase == "RESULT_PUBLISHED":
        assert [r["question"]["number"] for r in view["results"]] == [
            e["question"]["number"] for e in view["board"]
        ]
