def test_create_and_get_session(client):
    resp = client.post("/sessions", json={"title": "My chat"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "My chat"
    session_id = body["id"]

    get_resp = client.get(f"/sessions/{session_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == session_id


def test_get_missing_session_404(client):
    resp = client.get("/sessions/does-not-exist")
    assert resp.status_code == 404


def test_list_sessions_includes_created(client):
    created = client.post("/sessions", json={"title": "Listed session"}).json()
    resp = client.get("/sessions")
    assert resp.status_code == 200
    ids = [s["id"] for s in resp.json()]
    assert created["id"] in ids


def test_delete_session(client):
    created = client.post("/sessions", json={"title": "To delete"}).json()
    session_id = created["id"]
    del_resp = client.delete(f"/sessions/{session_id}")
    assert del_resp.status_code == 204
    get_resp = client.get(f"/sessions/{session_id}")
    assert get_resp.status_code == 404


def test_chat_requires_existing_session(client):
    resp = client.post("/chat", json={"session_id": "nope", "message": "hi"})
    assert resp.status_code == 404


def test_chat_persists_user_message_even_if_llm_unavailable(client):
    """Regression guard: the user's message must be saved before generation
    is attempted, so a provider outage never loses what the user typed.
    Uses a query that DOES match the fixture transcript, so grounded_qa
    proceeds to call the (unreachable) LLM instead of short-circuiting."""
    session_id = client.post("/sessions", json={"title": "s"}).json()["id"]
    resp = client.post(
        "/chat",
        json={"session_id": session_id, "message": "how do I know if I have product market fit"},
    )
    assert resp.status_code == 503  # no LLM provider reachable in test env

    messages = client.get(f"/sessions/{session_id}/messages").json()
    assert len(messages) == 1
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "how do I know if I have product market fit"


def test_chat_returns_graceful_no_match_without_calling_llm(client):
    """When retrieval finds nothing relevant, the app should respond 200
    with a 'not grounded' message rather than erroring or hallucinating."""
    session_id = client.post("/sessions", json={"title": "s"}).json()["id"]
    resp = client.post(
        "/chat", json={"session_id": session_id, "message": "recipe for chocolate chip cookies"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounded"] is False
    assert body["provider_used"] == "none"
