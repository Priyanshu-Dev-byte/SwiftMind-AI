"""API contract, readiness probe, and failover tests using mock LLM & doubles."""

from typing import Any


def test_health_endpoint_returns_ok(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "swiftmind-ai"
    assert "X-Request-ID" in res.headers


def test_ready_endpoint_returns_200_when_dependencies_healthy(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.get("/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ready"
    assert body["qdrant"]["ok"] is True
    assert body["ollama"]["ok"] is True
    assert body["collection_points"] == 120
    assert body["llm_provider"] == "mock"


def test_ready_endpoint_returns_503_when_qdrant_down(client_bundle: Any) -> None:
    client, fake_store, _ = client_bundle
    fake_store.healthy = False
    res = client.get("/ready")
    assert res.status_code == 503
    body = res.json()
    assert body["status"] == "not_ready"
    assert body["qdrant"]["ok"] is False

    # Recover and confirm 200
    fake_store.healthy = True
    recovered = client.get("/ready")
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "ready"


def test_ask_returns_top_5_citations_and_mock_answer(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.post("/ask", json={"question": "How do actors work in Swift?"})
    assert res.status_code == 200
    body = res.json()
    assert "mock response" in body["answer"]
    assert len(body["citations"]) == 5
    assert body["citations"][0]["index"] == 1
    assert body["citations"][0]["source_url"].startswith("https://docs.swift.org/")
    assert body["provider"] == "mock"
    assert body["retrieval_ms"] >= 0
    assert body["total_ms"] >= 0


def test_ask_returns_503_when_qdrant_fails_and_recovers(client_bundle: Any) -> None:
    client, fake_store, _ = client_bundle
    fake_store.fail_search = True
    res = client.post("/ask", json={"question": "What is optional chaining?"})
    assert res.status_code == 503
    body = res.json()
    assert body["error"] == "service_unavailable"
    assert body["service"] == "qdrant"

    # Simulate Qdrant recovery
    fake_store.fail_search = False
    recovered = client.post("/ask", json={"question": "What is optional chaining?"})
    assert recovered.status_code == 200
    assert len(recovered.json()["citations"]) == 5


def test_ask_returns_503_when_ollama_fails(client_bundle: Any) -> None:
    client, _, fake_embedder = client_bundle
    fake_embedder.fail_embed = True
    res = client.post("/ask", json={"question": "Explain Swift protocols."})
    assert res.status_code == 503
    assert res.json()["service"] == "ollama"


def test_ask_validates_empty_question(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.post("/ask", json={"question": "a"})
    assert res.status_code == 422


def test_ask_respects_provider_override_mock(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.post(
        "/ask",
        json={"question": "What are generics?", "top_k": 3, "provider": "mock"},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["citations"]) == 3
    assert body["provider"] == "mock"


def test_ask_gemini_override_without_api_key_returns_503(client_bundle: Any) -> None:
    client, _, _ = client_bundle
    res = client.post(
        "/ask",
        json={"question": "How do Swift actors work?", "provider": "gemini"},
    )
    assert res.status_code == 503
    body = res.json()
    assert body["error"] == "service_unavailable"
    assert body["service"] == "gemini"
    assert "GEMINI_API_KEY" in body["detail"]
