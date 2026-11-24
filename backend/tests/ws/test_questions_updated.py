"""questions_updated：只送老師連線，2 秒內到達；失敗不送出。"""

import time
from contextlib import ExitStack

from app.domain.import_error import ImportErrorCode
from tests.fakes.fake_sheets_gateway import GROUP_SAMPLE, FakeSheetsGateway

LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBc/edit"


def connect(client, stack, token):
    ws = stack.enter_context(client.websocket_connect("/ws"))
    ws.send_json({"type": "auth", "token": token})
    ws.receive_json()  # snapshot
    return ws


def test_questions_updated_reaches_all_teachers_but_no_student(
    client, make_teacher_session, make_student_session
):
    t1, t2 = make_teacher_session(), make_teacher_session()
    student = make_student_session("Group1")
    with ExitStack() as stack:
        w1 = connect(client, stack, t1.session_id)
        w2 = connect(client, stack, t2.session_id)
        ws_student = connect(client, stack, student.session_id)

        start = time.monotonic()
        r = client.post(
            "/api/questions/import",
            json={"source": LINK},
            headers={"Authorization": f"Bearer {t1.session_id}"},
        )
        assert r.status_code == 200
        for ws in (w1, w2):
            msg = ws.receive_json()
            assert msg["type"] == "questions_updated"
            assert msg["summary"] == r.json()
        assert time.monotonic() - start < 2

        # 學生沒有收到任何題目資訊：下一則訊息就是 pong
        ws_student.send_json({"type": "ping"})
        assert ws_student.receive_json() == {"type": "pong"}


def test_failed_import_sends_nothing(client, state, make_teacher_session):
    state.import_service.gateway = FakeSheetsGateway.from_xlsx(
        GROUP_SAMPLE, fail_on_fetch=ImportErrorCode.NO_ACCESS
    )
    teacher = make_teacher_session()
    with ExitStack() as stack:
        ws = connect(client, stack, teacher.session_id)
        r = client.post(
            "/api/questions/import",
            json={"source": LINK},
            headers={"Authorization": f"Bearer {teacher.session_id}"},
        )
        assert r.status_code == 403
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_teacher_snapshot_is_unchanged_by_questions(client, make_teacher_session):
    teacher = make_teacher_session()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": teacher.session_id})
        snap = ws.receive_json()
        # 由 004 修訂：snapshot 新增 view（contracts/websocket.md）；題目仍不在 snapshot 的頂層
        assert set(snap) == {"type", "role", "phase", "groups", "view"}
        assert snap["view"] == {"role": "teacher", "phase": "PREPARING"}
