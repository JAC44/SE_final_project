"""題目敘述的同步與資訊隔離：questions_updated 只送老師（FR-011、FR-012）。"""

import json
import time
from contextlib import ExitStack

from tests.unit.test_question_descriptions import GROUP_LITERALS

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"


def connect(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    first = ws.receive_json()  # snapshot
    return ws, first


def detail_map(summary):
    return {
        d["cell"]: d["description"]
        for q in summary["questions"]
        for d in q["answerCellDetails"]
    }


def test_both_teacher_tabs_get_descriptions_and_import_status_has_them_too(
    client, make_teacher_session
):
    t1, t2 = make_teacher_session(), make_teacher_session()
    headers = {"Authorization": f"Bearer {t1.session_id}"}
    with ExitStack() as stack:
        w1, _ = connect(client, stack, t1.session_id)
        w2, _ = connect(client, stack, t2.session_id)

        start = time.monotonic()
        r = client.post("/api/questions/import", json={"source": LINK}, headers=headers)
        assert r.status_code == 200
        for ws in (w1, w2):
            msg = ws.receive_json()
            assert msg["type"] == "questions_updated"
            first = msg["summary"]["questions"][0]
            # 由 005 修訂：作答格由 G5、G6（小題標號）改為 H5、H6
            assert first["answerCells"] == ["學習單!H5", "學習單!H6"]
            assert [d["cell"] for d in first["answerCellDetails"]] == ["學習單!H5", "學習單!H6"]
            assert detail_map(msg["summary"])["學習單!H5"] == GROUP_LITERALS["H5"]
            assert detail_map(msg["summary"])["學習單!H6"] == GROUP_LITERALS["H6"]
            assert msg["summary"] == r.json()
        assert time.monotonic() - start < 2

        # 新開的老師分頁以 import-status 載入，同樣含敘述（在連線存活期間，session 才有效）
        status = client.get(
            "/api/questions/import-status", headers={"Authorization": f"Bearer {t2.session_id}"}
        ).json()
        assert detail_map(status["current"]) == detail_map(r.json())
        assert detail_map(status["current"])["學習單!H5"] == GROUP_LITERALS["H5"]  # 由 005 修訂：原為 G5


def test_students_never_receive_any_question_or_description(client, make_teacher_session, make_student_session):
    teacher = make_teacher_session()
    student = make_student_session("Group1")
    received: list[str] = []
    with ExitStack() as stack:
        ws_student, snapshot = connect(client, stack, student.session_id)
        received.append(json.dumps(snapshot, ensure_ascii=False))
        tws, _ = connect(client, stack, teacher.session_id)

        join = client.post("/api/students/join", json={"groupCode": "Group2"})
        received.append(join.text)

        r = client.post(
            "/api/questions/import",
            json={"source": LINK},
            headers={"Authorization": f"Bearer {teacher.session_id}"},
        )
        assert r.status_code == 200
        # 老師有收到（學生加入造成的 groups_updated 會先到，略過）
        types = []
        while not types or types[-1] != "questions_updated":
            types.append(tws.receive_json()["type"])
        assert types[-1] == "questions_updated"

        # 學生連線：下一則就是 pong，把中間收到的所有訊息都收集起來
        ws_student.send_json({"type": "ping"})
        while True:
            msg = ws_student.receive_json()
            received.append(json.dumps(msg, ensure_ascii=False))
            if msg.get("type") == "pong":
                break

    text = "\n".join(received)
    for forbidden in (
        *GROUP_LITERALS.values(),
        "answerCells",
        "answerCellDetails",
        "學習單!G5",
        "學習單!H5",  # 由 005 修訂：作答格改為 H5；保留原有的 G5 檢查，不放寬
        "questions_updated",
        "description",
    ):
        assert forbidden not in text, forbidden


def test_student_token_still_gets_403_on_import_status(client, make_teacher_session, make_student_session):
    teacher = make_teacher_session()
    client.post(
        "/api/questions/import",
        json={"source": LINK},
        headers={"Authorization": f"Bearer {teacher.session_id}"},
    )
    student_headers = {"Authorization": f"Bearer {make_student_session('Group1').session_id}"}
    r = client.get("/api/questions/import-status", headers=student_headers)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"
    assert "學習單" not in r.text and "description" not in r.text
