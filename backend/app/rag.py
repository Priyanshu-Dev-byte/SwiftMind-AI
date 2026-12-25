"""Core RAG pipeline: embed query -> retrieve top-k chunks -> grounded generation with citations."""

import logging
import time

from app.config import Settings
from app.embeddings import OllamaEmbedder
from app.llm import LLMProvider, create_llm_provider
from app.schemas import AskResponse, ChatHistoryTurn, Citation
from app.vector_store import QdrantVectorStore, RetrievedChunk

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are SwiftMind AI, an expert assistant strictly grounded in the official Swift Programming Language documentation (docs.swift.org).

Rules:
1. Answer using ONLY the provided documentation context blocks. Do not fabricate APIs or facts not supported by the context.
2. Cite your sources inline using bracketed numbers matching the context blocks, e.g. [1] or [2][3].
3. Include concise, valid Swift code examples inside ```swift fenced code blocks when helpful and supported by the context.
4. If the retrieved context does not contain enough information to answer accurately, clearly say what is missing rather than guessing.
5. Keep answers structured, clear, and practical for Swift developers."""


def build_user_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    """Format retrieved chunks as numbered context blocks for citation grounding."""
    context_blocks: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        heading = f"{chunk.title} — {chunk.section}" if chunk.section else chunk.title
        context_blocks.append(
            f"[{idx}] {heading}\n"
            f"Source: {chunk.source_url}\n"
            f"Content:\n{chunk.content}"
        )
    context_text = "\n\n---\n\n".join(context_blocks)
    return (
        f"Official Swift Documentation Context:\n\n{context_text}\n\n"
        f"Question: {question}\n\n"
        "Provide a clear, accurate answer grounded in the context above with inline citations like [1]."
    )


def build_citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    """Convert retrieved chunks to API Citation objects with concise snippets."""
    citations: list[Citation] = []
    for idx, chunk in enumerate(chunks, start=1):
        snippet = chunk.content.strip().replace("\n", " ")
        if len(snippet) > 220:
            snippet = snippet[:217].rstrip() + "..."
        citations.append(
            Citation(
                index=idx,
                title=chunk.title,
                section=chunk.section,
                doc_type=chunk.doc_type,
                source_url=chunk.source_url,
                score=round(chunk.score, 4),
                snippet=snippet,
            )
        )
    return citations


class RAGPipeline:
    """Coordinates embedding, Qdrant retrieval, and LLM answer generation."""

    def __init__(
        self,
        settings: Settings,
        embedder: OllamaEmbedder,
        vector_store: QdrantVectorStore,
        default_llm: LLMProvider,
    ) -> None:
        self.settings = settings
        self.embedder = embedder
        self.vector_store = vector_store
        self.default_llm = default_llm

    async def answer(
        self,
        question: str,
        top_k: int | None = None,
        provider_override: str | None = None,
        history: list[ChatHistoryTurn] | None = None,
    ) -> AskResponse:
        """Execute full RAG pipeline and return grounded answer with citations and timings."""
        t_start = time.perf_counter()
        k = top_k or self.settings.top_k

        # 1. Embed query + retrieve top-k chunks
        t_retrieval = time.perf_counter()
        query_vector = await self.embedder.embed_query(question.strip())
        chunks = await self.vector_store.search(query_vector=query_vector, top_k=k)
        retrieval_ms = (time.perf_counter() - t_retrieval) * 1000.0

        if not chunks:
            total_ms = (time.perf_counter() - t_start) * 1000.0
            return AskResponse(
                answer="I could not find relevant passages in the indexed Swift documentation for that question.",
                citations=[],
                provider=self.default_llm.provider_name,
                model=self.default_llm.model_name,
                retrieval_ms=round(retrieval_ms, 2),
                generation_ms=0.0,
                total_ms=round(total_ms, 2),
            )

        # 2. Select LLM provider (reuse default instance when possible)
        ephemeral_llm: LLMProvider | None = None
        if provider_override and provider_override != self.default_llm.provider_name:
            if not self.settings.allow_provider_override:
                llm = self.default_llm
            else:
                ephemeral_llm = create_llm_provider(self.settings, provider_override=provider_override)
                llm = ephemeral_llm
        else:
            llm = self.default_llm

        # 3. Generate grounded answer
        t_gen = time.perf_counter()
        try:
            user_prompt = build_user_prompt(question=question.strip(), chunks=chunks)
            answer_text = await llm.generate(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=user_prompt,
                history=history,
            )
        finally:
            if ephemeral_llm is not None:
                await ephemeral_llm.close()

        generation_ms = (time.perf_counter() - t_gen) * 1000.0
        total_ms = (time.perf_counter() - t_start) * 1000.0

        return AskResponse(
            answer=answer_text,
            citations=build_citations(chunks),
            provider=llm.provider_name,
            model=llm.model_name,
            retrieval_ms=round(retrieval_ms, 2),
            generation_ms=round(generation_ms, 2),
            total_ms=round(total_ms, 2),
        )
