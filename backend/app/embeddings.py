"""Ollama embedding client using the /api/embed endpoint."""

import logging

import httpx

logger = logging.getLogger(__name__)


class ServiceUnavailableError(RuntimeError):
    """Raised when a required downstream dependency (Qdrant/Ollama/LLM) is unavailable."""

    def __init__(self, service: str, detail: str) -> None:
        self.service = service
        self.detail = detail
        super().__init__(f"{service} unavailable: {detail}")


class OllamaEmbedder:
    """Async client for generating embeddings via Ollama.

    Applies nomic-embed-text task prefixes (`search_document:` / `search_query:`)
    for higher cosine-similarity retrieval quality.
    """

    def __init__(
        self,
        base_url: str,
        model: str = "nomic-embed-text",
        timeout_seconds: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=5.0),
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _format_text(self, text: str, task: str) -> str:
        if "nomic-embed-text" in self.model:
            prefix = "search_query: " if task == "query" else "search_document: "
            return f"{prefix}{text}"
        return text

    async def embed_query(self, text: str) -> list[float]:
        """Generate a single query embedding vector."""
        vectors = await self._embed_batch([self._format_text(text, task="query")])
        return vectors[0]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of documentation chunks."""
        if not texts:
            return []
        formatted = [self._format_text(t, task="document") for t in texts]
        return await self._embed_batch(formatted)

    async def _embed_batch(self, inputs: list[str]) -> list[list[float]]:
        try:
            response = await self._client.post(
                "/api/embed",
                json={"model": self.model, "input": inputs},
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.error("Ollama embedding request timed out: %s", exc)
            raise ServiceUnavailableError("ollama", "Embedding request timed out") from exc
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Ollama returned HTTP %s: %s",
                exc.response.status_code,
                exc.response.text[:300],
            )
            raise ServiceUnavailableError(
                "ollama",
                f"Embedding API returned HTTP {exc.response.status_code}",
            ) from exc
        except httpx.RequestError as exc:
            logger.error("Failed to reach Ollama at %s: %s", self.base_url, exc)
            raise ServiceUnavailableError("ollama", "Unable to connect to Ollama service") from exc

        data = response.json()
        embeddings = data.get("embeddings")
        if not embeddings or len(embeddings) != len(inputs):
            raise ServiceUnavailableError(
                "ollama",
                f"Unexpected embedding response shape (expected {len(inputs)} vectors)",
            )
        return embeddings

    async def check_health(self) -> tuple[bool, str]:
        """Verify Ollama is reachable and the configured embedding model is installed."""
        try:
            response = await self._client.get("/api/tags", timeout=5.0)
            response.raise_for_status()
        except httpx.RequestError as exc:
            return False, f"Unreachable ({exc.__class__.__name__})"
        except httpx.HTTPStatusError as exc:
            return False, f"HTTP {exc.response.status_code}"

        models = response.json().get("models", [])
        model_names = [m.get("name", "") for m in models]
        if any(name == self.model or name.startswith(f"{self.model}:") for name in model_names):
            return True, f"Model '{self.model}' available"
        return False, f"Model '{self.model}' not pulled yet"
