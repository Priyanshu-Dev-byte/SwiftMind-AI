"""Pydantic request and response schemas for the SwiftMind AI API."""

from typing import Literal

from pydantic import BaseModel, Field


class ChatHistoryTurn(BaseModel):
    """Optional prior conversation turn for multi-turn grounding."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class AskRequest(BaseModel):
    """Request payload for POST /ask."""

    question: str = Field(..., min_length=2, max_length=2000, description="Swift programming question")
    top_k: int | None = Field(default=None, ge=1, le=10, description="Number of chunks to retrieve (default: 5)")
    provider: Literal["gemini", "anthropic", "ollama", "mock"] | None = Field(
        default=None,
        description="Optional LLM provider override",
    )
    history: list[ChatHistoryTurn] = Field(
        default_factory=list,
        max_length=10,
        description="Optional recent chat turns for follow-up context",
    )


class Citation(BaseModel):
    """A retrieved official Swift documentation source cited in the answer."""

    index: int = Field(..., ge=1)
    title: str
    section: str
    doc_type: str
    source_url: str
    score: float
    snippet: str


class AskResponse(BaseModel):
    """Response payload for POST /ask."""

    answer: str
    citations: list[Citation]
    provider: str
    model: str
    retrieval_ms: float
    generation_ms: float
    total_ms: float


class HealthResponse(BaseModel):
    """Liveness check response for GET /health."""

    status: Literal["ok"] = "ok"
    service: str
    version: str


class DependencyStatus(BaseModel):
    """Health details for a single downstream dependency."""

    ok: bool
    detail: str


class ReadyResponse(BaseModel):
    """Readiness check response for GET /ready."""

    status: Literal["ready", "not_ready"]
    qdrant: DependencyStatus
    ollama: DependencyStatus
    collection_points: int | None = None
    llm_provider: str
    llm_model: str
    llm_configured: bool
