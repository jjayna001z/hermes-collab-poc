"""Chat with a room's agent through the backend (F-05 AC1-AC5), against a fake Hermes."""

from fake_hermes import hermes_key


def new_chat(client, room="dev"):
    r = client.post(f"/tenants/{room}/sessions")
    assert r.status_code == 201, r.text
    return r.json()


def send(client, chat_id, text="ตอบสั้น ๆ ว่าคุณคือใคร", room="dev"):
    r = client.post(f"/tenants/{room}/sessions/{chat_id}/messages", json={"text": text})
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


# --- AC1: the message reaches only the chosen room's Hermes -----------------------------


def test_message_goes_to_the_rooms_own_hermes_with_its_own_key(client, login, fake_hermes):
    login("somchai")
    send(client, new_chat(client)["id"])
    for request in fake_hermes.requests:
        assert request.url.host == "hermes-dev"
        assert request.headers["Authorization"] == f"Bearer {hermes_key('dev')}"
    run = fake_hermes.calls("POST", "/v1/runs")[0]
    assert run.read().decode().startswith('{"input":')


def test_each_room_uses_its_own_hermes(client, login, fake_hermes, add_user):
    add_user("somsri", ["dev", "admin"])
    login("somsri")
    send(client, new_chat(client, "admin")["id"], room="admin")
    assert {r.url.host for r in fake_hermes.requests} == {"hermes-admin"}
    assert {r.headers["Authorization"] for r in fake_hermes.requests} == {
        f"Bearer {hermes_key('admin')}"
    }


# --- AC2: the answer is passed on as a stream --------------------------------------------


def test_events_are_relayed_as_server_sent_events(client, login, fake_hermes):
    login("somchai")
    run_id = send(client, new_chat(client)["id"])
    r = client.get(f"/tenants/dev/runs/{run_id}/events")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert "no-transform" in r.headers["cache-control"]
    # exactly what Hermes sent, in order: nothing collected, reworded or dropped
    assert r.content == b"".join(fake_hermes.events[run_id])


# --- AC3: history survives a reload -------------------------------------------------------


def test_history_comes_back_from_hermes(client, login):
    login("somchai")
    chat = new_chat(client)
    send(client, chat["id"], "ข้อแรก")
    send(client, chat["id"], "ข้อสอง")
    r = client.get(f"/tenants/dev/sessions/{chat['id']}/messages")
    assert r.status_code == 200
    # tool steps and empty assistant steps are left out
    assert [(m["role"], m["content"]) for m in r.json()] == [
        ("user", "ข้อแรก"),
        ("assistant", "สวัสดีจาก hermes-dev"),
        ("user", "ข้อสอง"),
        ("assistant", "สวัสดีจาก hermes-dev"),
    ]


def test_chat_list_is_newest_first_and_titled_by_the_first_message(client, login):
    login("somchai")
    first, second = new_chat(client), new_chat(client)
    send(client, first["id"], "ก" * 100)
    send(client, first["id"], "ข้อความที่สองไม่เปลี่ยนชื่อ")
    chats = client.get("/tenants/dev/sessions").json()
    assert [c["id"] for c in chats] == [second["id"], first["id"]]
    assert chats[1]["title"] == "ก" * 60
    assert chats[0]["title"] == ""


# --- AC4: the browser never sees a Hermes key ----------------------------------------------


def test_responses_never_contain_a_hermes_key(client, login):
    login("somchai")
    chat = new_chat(client)
    run_id = send(client, chat["id"])
    responses = [
        client.get("/tenants/dev/sessions"),
        client.get(f"/tenants/dev/sessions/{chat['id']}/messages"),
        client.get(f"/tenants/dev/runs/{run_id}/events"),
        client.get("/tenants/dev"),
        client.get("/me/tenants"),
    ]
    for r in responses:
        seen = r.text + str(r.headers)
        assert "test-key-" not in seen
        assert "hermes-dev:8642" not in seen and "dev-session-" not in seen


# --- AC5: other people's chats and runs ----------------------------------------------------


def test_other_peoples_chats_and_runs_look_missing(client, login, add_user):
    add_user("somsri", ["dev"])
    login("somchai")
    chat = new_chat(client)
    run_id = send(client, chat["id"])
    login("somsri")  # same room, same Hermes, different person
    assert client.get("/tenants/dev/sessions").json() == []
    assert client.get(f"/tenants/dev/sessions/{chat['id']}/messages").status_code == 404
    r = client.post(f"/tenants/dev/sessions/{chat['id']}/messages", json={"text": "แอบส่ง"})
    assert r.status_code == 404
    assert client.get(f"/tenants/dev/runs/{run_id}/events").status_code == 404
    assert client.get("/tenants/dev/runs/run_made_up/events").status_code == 404


def test_a_chat_belongs_to_its_room(client, login, add_user):
    add_user("somsri", ["dev", "admin"])
    login("somsri")
    chat = new_chat(client, "dev")
    assert client.get("/tenants/admin/sessions").json() == []
    assert client.get(f"/tenants/admin/sessions/{chat['id']}/messages").status_code == 404


# --- errors and limits --------------------------------------------------------------------


def test_hermes_down_gives_502_without_details(client, login, fake_hermes):
    login("somchai")
    fake_hermes.down = True
    r = client.post("/tenants/dev/sessions")
    assert r.status_code == 502
    assert r.json() == {"detail": "Agent is not reachable"}
    assert client.get("/tenants/dev/sessions").json() == []  # nothing half-created


def test_message_length_is_limited(client, login, fake_hermes):
    login("somchai")
    chat = new_chat(client)
    for text in ("", "ก" * 8001):
        r = client.post(f"/tenants/dev/sessions/{chat['id']}/messages", json={"text": text})
        assert r.status_code == 422
    assert fake_hermes.calls("POST", "/v1/runs") == []
