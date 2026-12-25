"""FastAPI application entrypoint for SwiftMind AI."""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.embeddings import OllamaEmbedder, ServiceUnavailableError
from app.llm import create_llm_provider
from app.logging_config import configure_logging
from app.rag import RAGPipeline
from app.schemas import (
    AskRequest,
    AskResponse,
    DependencyStatus,
    HealthResponse,
    ReadyResponse,
)
from app.vector_store import QdrantVectorStore

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        embedder = OllamaEmbedder(
            base_url=settings.ollama_base_url,
            model=settings.ollama_embed_model,
            timeout_seconds=settings.ollama_embed_timeout_seconds,
        )
        vector_store = QdrantVectorStore(
            url=settings.qdrant_url,
            collection_name=settings.qdrant_collection,
            vector_size=settings.vector_size,
            timeout_seconds=settings.qdrant_timeout_seconds,
        )
        llm_provider = create_llm_provider(settings)
        logger.info(
            "Starting %s v%s (provider=%s, model=%s, configured=%s, embed_model=%s)",
            settings.app_name,
            settings.app_version,
            llm_provider.provider_name,
            llm_provider.model_name,
            llm_provider.is_configured(),
            settings.ollama_embed_model,
        )
        pipeline = RAGPipeline(
            settings=settings,
            embedder=embedder,
            vector_store=vector_store,
            default_llm=llm_provider,
        )

        app.state.settings = settings
        app.state.embedder = embedder
        app.state.vector_store = vector_store
        app.state.llm_provider = llm_provider
        app.state.pipeline = pipeline

        try:
            yield
        finally:
            logger.info("Shutting down %s cleanly", settings.app_name)
            await llm_provider.close()
            await embedder.close()
            await vector_store.close()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Production-ready RAG assistant for official Swift programming documentation.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())[:8]
        start = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        if request.url.path != "/health":
            logger.info(
                "HTTP request completed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": latency_ms,
                },
            )
        return response

    @app.exception_handler(ServiceUnavailableError)
    async def service_unavailable_handler(
        request: Request,
        exc: ServiceUnavailableError,
    ) -> JSONResponse:
        logger.warning(
            "Returning 503 for %s due to %s: %s",
            request.url.path,
            exc.service,
            exc.detail,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": "service_unavailable",
                "service": exc.service,
                "detail": exc.detail,
            },
        )

    @app.get("/health", response_model=HealthResponse, tags=["Operations"])
    async def health() -> HealthResponse:
        """Liveness probe confirming the FastAPI process is responsive."""
        return HealthResponse(
            status="ok",
            service="swiftmind-ai",
            version=settings.app_version,
        )

    @app.get(
        "/ready",
        response_model=ReadyResponse,
        responses={503: {"model": ReadyResponse}},
        tags=["Operations"],
    )
    async def ready(request: Request) -> JSONResponse:
        """Readiness probe verifying Qdrant, Ollama embedding model, and vector collection state."""
        vector_store: QdrantVectorStore = request.app.state.vector_store
        embedder: OllamaEmbedder = request.app.state.embedder
        llm_provider = request.app.state.llm_provider

        qdrant_ok, qdrant_detail, point_count = await vector_store.check_health()
        ollama_ok, ollama_detail = await embedder.check_health()

        is_ready = qdrant_ok and ollama_ok
        payload = ReadyResponse(
            status="ready" if is_ready else "not_ready",
            qdrant=DependencyStatus(ok=qdrant_ok, detail=qdrant_detail),
            ollama=DependencyStatus(ok=ollama_ok, detail=ollama_detail),
            collection_points=point_count,
            llm_provider=llm_provider.provider_name,
            llm_model=llm_provider.model_name,
            llm_configured=llm_provider.is_configured(),
        )
        http_status = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(status_code=http_status, content=payload.model_dump())

    @app.post("/ask", response_model=AskResponse, tags=["RAG"])
    async def ask(payload: AskRequest, request: Request) -> AskResponse:
        """Answer a Swift question using top-k official documentation chunks and citations."""
        pipeline: RAGPipeline = request.app.state.pipeline
        return await pipeline.answer(
            question=payload.question,
            top_k=payload.top_k,
            provider_override=payload.provider,
            history=payload.history,
        )

    return app


app = create_app()
