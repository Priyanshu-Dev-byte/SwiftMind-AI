"""Qdrant vector store client wrapper with readiness checking and failover handling."""

import logging
from dataclasses import dataclass
from typing import Any

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.embeddings import ServiceUnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    """A single document chunk returned from Qdrant similarity search."""

    id: str
    score: float
    title: str
    section: str
    doc_type: str
    source_url: str
    content: str


class QdrantVectorStore:
    """Thin async wrapper around Qdrant for Swift documentation chunks."""

    def __init__(
        self,
        url: str,
        collection_name: str,
        vector_size: int = 768,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.url = url.rstrip("/")
        self.collection_name = collection_name
        self.vector_size = vector_size
        self.timeout_seconds = timeout_seconds
        self._client = AsyncQdrantClient(
            url=self.url,
            timeout=timeout_seconds,
            check_compatibility=False,
        )

    async def close(self) -> None:
        await self._client.close()

    async def ensure_collection(self) -> None:
        """Create the collection with cosine distance if it does not exist."""
        try:
            exists = await self._client.collection_exists(self.collection_name)
            if not exists:
                await self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=qmodels.VectorParams(
                        size=self.vector_size,
                        distance=qmodels.Distance.COSINE,
                    ),
                )
                logger.info(
                    "Created Qdrant collection '%s' (dim=%d, cosine)",
                    self.collection_name,
                    self.vector_size,
                )
        except (httpx.HTTPError, ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            raise ServiceUnavailableError("qdrant", f"Failed to initialize collection: {exc}") from exc

    async def recreate_collection(self) -> None:
        """Delete and recreate the collection for a clean re-ingestion."""
        try:
            if await self._client.collection_exists(self.collection_name):
                await self._client.delete_collection(self.collection_name)
            await self.ensure_collection()
        except (httpx.HTTPError, ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            raise ServiceUnavailableError("qdrant", f"Failed to recreate collection: {exc}") from exc

    async def count_points(self) -> int:
        """Return exact point count in the collection."""
        try:
            result = await self._client.count(
                collection_name=self.collection_name,
                exact=True,
            )
            return int(result.count)
        except (httpx.HTTPError, ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            raise ServiceUnavailableError("qdrant", f"Failed to count points: {exc}") from exc

    async def upsert_chunks(
        self,
        ids: list[str],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        """Upsert a batch of embedded documentation chunks into Qdrant."""
        points = [
            qmodels.PointStruct(id=point_id, vector=vector, payload=payload)
            for point_id, vector, payload in zip(ids, vectors, payloads, strict=True)
        ]
        try:
            await self._client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        except (httpx.HTTPError, ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            raise ServiceUnavailableError("qdrant", f"Upsert failed: {exc}") from exc

    async def search(self, query_vector: list[float], top_k: int = 5) -> list[RetrievedChunk]:
        """Search for the top-k most similar Swift documentation chunks."""
        try:
            response = await self._client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                limit=top_k,
                with_payload=True,
            )
        except (httpx.HTTPError, ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            logger.error("Qdrant search failed: %s", exc)
            raise ServiceUnavailableError("qdrant", "Vector database unreachable or query failed") from exc

        results: list[RetrievedChunk] = []
        for point in response.points:
            payload = point.payload or {}
            results.append(
                RetrievedChunk(
                    id=str(point.id),
                    score=float(point.score),
                    title=str(payload.get("title", "Swift Documentation")),
                    section=str(payload.get("section", "")),
                    doc_type=str(payload.get("doc_type", "Language Guide")),
                    source_url=str(payload.get("source_url", "")),
                    content=str(payload.get("content", "")),
                )
            )
        return results

    async def check_health(self) -> tuple[bool, str, int | None]:
        """Check Qdrant connectivity, collection existence, and point count."""
        try:
            exists = await self._client.collection_exists(self.collection_name)
            if not exists:
                return False, f"Collection '{self.collection_name}' does not exist", 0
            count = await self.count_points()
            if count == 0:
                return False, f"Collection '{self.collection_name}' is empty (ingestion pending)", 0
            return True, f"Collection '{self.collection_name}' ready ({count} chunks)", count
        except ServiceUnavailableError as exc:
            return False, exc.detail, None
        except Exception as exc:  # noqa: BLE001
            return False, f"Unreachable ({exc.__class__.__name__})", None
