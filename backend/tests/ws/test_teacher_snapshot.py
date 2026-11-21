def test_teacher_snapshot(client):
    token = client.post(
        "/api/auth/teacher/login", json={"account": "T001", "password": "T001"}
    ).json()["sessionToken"]
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        snap = ws.receive_json()
        assert snap["type"] == "snapshot"
        assert snap["role"] == "teacher"
        assert snap["phase"] == "PREPARING"
        assert len(snap["groups"]) == 10
        assert snap["groups"][0] == {"code": "Group1", "memberCount": 0}
