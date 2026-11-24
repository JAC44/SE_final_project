"""結果確認的推送（research R7）：結束搶答、判定變更只給老師、公布給所有人，皆在 2 秒內。"""

import time
from contextlib import ExitStack

from app.domain.phase import ActivityPhase
from tests.answering_helpers import bearer, recv
from tests.isolation import GROUPS, Scenario, advance, build_scenario, submit_marked_answers

QUESTION_COUNT = 4  # 題組版範本


def connect(client, stack, session):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": session.session_id})
    assert ws.receive_json()["type"] == "snapshot"
    return ws


def assert_quiet(ws):
    ws.send_json({"type": "ping"})
    assert recv(ws) == {"type": "pong"}


def decide(client, teacher, number, kind, group=None):
    body = {"questionNumber": number, "kind": kind}
    if group:
        body["winnerGroup"] = group
    r = client.post("/api/results/decisions", json=body, headers=bearer(teacher))
    assert r.status_code == 200, r.text
    return r


class Room:
    """三組學生、兩個老師分頁都已連線，並已走完開啟搶答與三組送出。"""

    def __init__(self, client, state, stack):
        self.scenario: Scenario = build_scenario(state, phase=ActivityPhase.PREPARING)
        self.teacher2 = state.session_registry.create_teacher()
        s = self.scenario
        self.student_ws = {g: connect(client, stack, st) for g, st in s.students.items()}
        self.t1 = connect(client, stack, s.teacher)
        self.t2 = connect(client, stack, self.teacher2)
        advance(client, s, "open-answering")
        for ws in (*self.student_ws.values(), self.t1, self.t2):
            assert recv(ws)["type"] == "phase_changed"
            assert recv(ws)["type"] == "view_updated"
        submit_marked_answers(client, state, s)
        for g, ws in self.student_ws.items():
            for _ in range(QUESTION_COUNT):
                assert recv(ws)["type"] == "view_updated"
        for ws in (self.t1, self.t2):
            for _ in range(QUESTION_COUNT * len(GROUPS)):
                assert recv(ws)["type"] == "view_updated"


def test_end_answering_pushes_awaiting_to_students_and_decisions_to_teachers(client, state):
    with ExitStack() as stack:
        room = Room(client, state, stack)
        start = time.monotonic()
        advance(client, room.scenario, "end-answering")

        for g, ws in room.student_ws.items():
            assert recv(ws)["type"] == "phase_changed"
            view = recv(ws)["view"]
            assert view == {
                "role": "student",
                "phase": "ENDED",
                "group": g,
                "awaitingConfirmation": True,
            }
        for ws in (room.t1, room.t2):
            assert recv(ws)["type"] == "phase_changed"
            view = recv(ws)["view"]
            assert view["phase"] == "ENDED"
            assert [d["winnerGroup"] for d in view["decisions"]] == ["Group1"] * QUESTION_COUNT
            assert all(d["isDefault"] for d in view["decisions"])
        assert time.monotonic() - start < 2


def test_decision_change_reaches_both_teacher_tabs_within_2_seconds_and_no_student(client, state):
    with ExitStack() as stack:
        room = Room(client, state, stack)
        advance(client, room.scenario, "end-answering")
        for ws in (*room.student_ws.values(), room.t1, room.t2):
            recv(ws), recv(ws)

        start = time.monotonic()
        decide(client, room.scenario.teacher, "1", "WINNER", "Group3")
        m1, m2 = recv(room.t1), recv(room.t2)
        assert time.monotonic() - start < 2
        for msg in (m1, m2):
            assert msg["type"] == "view_updated"
            first = msg["view"]["decisions"][0]
            assert first == {
                "questionNumber": "1",
                "kind": "WINNER",
                "winnerGroup": "Group3",
                "isDefault": False,
            }
        assert m1["view"] == m2["view"]

        for ws in room.student_ws.values():
            assert_quiet(ws)  # 學生下一則就是 pong


def test_unchanged_decision_pushes_nothing(client, state):
    with ExitStack() as stack:
        room = Room(client, state, stack)
        advance(client, room.scenario, "end-answering")
        for ws in (*room.student_ws.values(), room.t1, room.t2):
            recv(ws), recv(ws)
        r = decide(client, room.scenario.teacher, "1", "WINNER", "Group1")
        assert r.json()["changed"] is False
        for ws in (room.t1, room.t2, *room.student_ws.values()):
            assert_quiet(ws)


def test_publish_reaches_everyone_with_results_within_2_seconds(client, state):
    with ExitStack() as stack:
        room = Room(client, state, stack)
        advance(client, room.scenario, "end-answering")
        for ws in (*room.student_ws.values(), room.t1, room.t2):
            recv(ws), recv(ws)
        decide(client, room.scenario.teacher, "1", "WINNER", "Group2")
        recv(room.t1), recv(room.t2)
        decide(client, room.scenario.teacher, "2", "NO_CORRECT")
        recv(room.t1), recv(room.t2)

        start = time.monotonic()
        advance(client, room.scenario, "publish-result")
        everyone = [*room.student_ws.values(), room.t1, room.t2]
        views = []
        for ws in everyone:
            assert recv(ws)["type"] == "phase_changed"
            msg = recv(ws)
            assert msg["type"] == "view_updated"
            views.append(msg["view"])
        assert time.monotonic() - start < 2

        for view in views:
            assert view["phase"] == "RESULT_PUBLISHED"
            results = view["results"]
            assert [r["question"]["number"] for r in results] == ["1", "2", "3", "4"]
            assert results[0]["decision"] == {"kind": "WINNER", "winnerGroup": "Group2"}
            assert results[1]["decision"] == {"kind": "NO_CORRECT", "winnerGroup": None}
            assert results[2]["decision"] == {"kind": "WINNER", "winnerGroup": "Group1"}  # 預設
            assert [(s["group"], s["rank"]) for s in results[0]["submissions"]] == [
                ("Group1", 1),
                ("Group2", 2),
                ("Group3", 3),
            ]
            assert results[0]["question"]["cells"][0]["description"]  # 每題敘述
            assert all(s["answers"] for s in results[0]["submissions"])
        # 公布後的判定變更被拒，不再推送
        r = client.post(
            "/api/results/decisions",
            json={"questionNumber": "1", "kind": "NO_CORRECT"},
            headers=bearer(room.scenario.teacher),
        )
        assert r.status_code == 409
        for ws in everyone:
            assert_quiet(ws)
