def test_liveness(client):
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "alive"


def test_health_reports_index_and_db(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["database"] is True
    assert body["index_loaded"] is True
    assert body["chunks_indexed"] > 0
    # Ollama deliberately unreachable in test env
    assert body["llm_reachable"] is False
