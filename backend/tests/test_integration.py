"""Live integration tests against running Qdrant + Ollama + Backend services.

Run with:
    pytest -m integration
"""

import os

import httpx
import pytest

BASE_URL = os.getenv("SWIFTMIND_API_URL", "http://localhost:8000")


@pytest.mark.integration
def test_live_health_and_ready() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        ready = client.get("/ready")
        assert ready.status_code == 200
        body = ready.json()
        assert body["status"] == "ready"
        assert body["qdrant"]["ok"] is True
        assert body["ollama"]["ok"] is True
        assert (body["collection_points"] or 0) > 0


@pytest.mark.integration
def test_live_rag_retrieval_with_mock_llm() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
        res = client.post(
            "/ask",
            json={
                "question": "How do Swift actors prevent data races?",
                "top_k": 5,
                "provider": "mock",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["citations"]) == 5
        assert any("concurrency" in c["source_url"].lower() for c in body["citations"])
        assert all(c["source_url"].startswith("https://docs.swift.org/") for c in body["citations"])


@pytest.mark.integration
@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set — skipping live Gemini integration test",
)
def test_live_rag_with_gemini_provider() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=60.0) as client:
        res = client.post(
            "/ask",
            json={
                "question": "How do Swift actors prevent data races?",
                "top_k": 5,
                "provider": "gemini",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["provider"] == "gemini"
        assert len(body["answer"].strip()) > 20
        assert "[1]" in body["answer"] or any(
            f"[{c['index']}]" in body["answer"] for c in body["citations"]
        )
        assert len(body["citations"]) == 5
        assert all(c["source_url"].startswith("https://docs.swift.org/") for c in body["citations"])
