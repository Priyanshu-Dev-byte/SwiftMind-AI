"""Shared test fixtures for SwiftMind AI backend tests."""

from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.embeddings import ServiceUnavailableError
from app.llm import MockLLMProvider
from app.main import create_app
from app.rag import RAGPipeline
from app.vector_store import RetrievedChunk


@dataclass
class FakeEmbedder:
    healthy: bool = True
    fail_embed: bool = False
    model: str = "nomic-embed-text"

    async def embed_query(self, text: str) -> list[float]:
        if self.fail_embed:
            raise ServiceUnavailableError("ollama", "Simulated Ollama failure")
        return [0.01] * 768

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self.fail_embed:
            raise ServiceUnavailableError("ollama", "Simulated Ollama failure")
        return [[0.01] * 768 for _ in texts]

    async def check_health(self) -> tuple[bool, str]:
        if not self.healthy:
            return False, "Unreachable (ConnectError)"
        return True, f"Model '{self.model}' available"

    async def close(self) -> None:
        pass


@dataclass
class FakeVectorStore:
    healthy: bool = True
    fail_search: bool = False
    points: int = 120

    def __post_init__(self) -> None:
        self.sample_chunks = [
            RetrievedChunk(
                id=f"chunk-{i}",
                score=round(0.95 - i * 0.04, 4),
                title="Concurrency",
                section=f"Section {i}",
                doc_type="Language Guide",
                source_url=f"https://docs.swift.org/swift-book/documentation/the-swift-programming-language/concurrency/#Section-{i}",
                content=(
                    f"Swift actors protect mutable state by allowing only one task to access it at a time (detail {i}).\n\n"
                    "```swift\nactor TemperatureLogger {\n    var max: Int = 0\n}\n```"
                ),
            )
            for i in range(1, 7)
        ]

    async def search(self, query_vector: list[float], top_k: int = 5) -> list[RetrievedChunk]:
        if self.fail_search:
            raise ServiceUnavailableError("qdrant", "Simulated Qdrant connection failure")
        return self.sample_chunks[:top_k]

    async def check_health(self) -> tuple[bool, str, int | None]:
        if not self.healthy:
            return False, "Unreachable (ConnectError)", None
        if self.points == 0:
            return False, "Collection 'swift_docs' is empty (ingestion pending)", 0
        return True, f"Collection 'swift_docs' ready ({self.points} chunks)", self.points

    async def close(self) -> None:
        pass


@pytest.fixture
def test_settings() -> Settings:
    get_settings.cache_clear()
    return Settings(
        llm_provider="mock",
        anthropic_api_key="",
        qdrant_url="http://localhost:6333",
        ollama_base_url="http://localhost:11434",
        top_k=5,
    )


@pytest.fixture
def client_bundle(test_settings: Settings) -> Any:
    """Provide TestClient wired with controllable fake Qdrant & Ollama doubles."""
    get_settings.cache_clear()
    app = create_app()
    fake_embedder = FakeEmbedder()
    fake_store = FakeVectorStore()
    mock_llm = MockLLMProvider()
    pipeline = RAGPipeline(
        settings=test_settings,
        embedder=fake_embedder,  # type: ignore[arg-type]
        vector_store=fake_store,  # type: ignore[arg-type]
        default_llm=mock_llm,
    )

    with TestClient(app) as client:
        app.state.settings = test_settings
        app.state.embedder = fake_embedder
        app.state.vector_store = fake_store
        app.state.llm_provider = mock_llm
        app.state.pipeline = pipeline
        yield client, fake_store, fake_embedder
