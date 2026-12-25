"""Idempotent CLI ingestion pipeline for official Swift documentation."""

import argparse
import asyncio
import logging
import sys
import time

from app.chunker import chunk_document
from app.config import get_settings
from app.doc_loader import download_and_extract_swift_book, load_swift_documents
from app.embeddings import OllamaEmbedder
from app.logging_config import configure_logging
from app.vector_store import QdrantVectorStore

logger = logging.getLogger(__name__)


async def run_ingestion(force: bool = False) -> dict[str, int | float | bool]:
    """Download, chunk, embed, and upsert official Swift docs into Qdrant."""
    settings = get_settings()
    should_force = force or settings.ingest_force
    started = time.perf_counter()

    vector_store = QdrantVectorStore(
        url=settings.qdrant_url,
        collection_name=settings.qdrant_collection,
        vector_size=settings.vector_size,
        timeout_seconds=30.0,
    )
    embedder = OllamaEmbedder(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
        timeout_seconds=120.0,
    )

    try:
        # Ensure collection exists and check idempotency
        if should_force:
            logger.info("Force re-ingestion requested; recreating collection '%s'", settings.qdrant_collection)
            await vector_store.recreate_collection()
        else:
            await vector_store.ensure_collection()
            existing = await vector_store.count_points()
            if existing > 0:
                elapsed = round(time.perf_counter() - started, 2)
                logger.info(
                    "Collection '%s' already contains %d chunks — skipping ingestion (idempotent). Use --force to rebuild.",
                    settings.qdrant_collection,
                    existing,
                )
                return {
                    "skipped": True,
                    "existing_chunks": existing,
                    "indexed_chunks": 0,
                    "elapsed_seconds": elapsed,
                }

        # Verify embedding model is available before downloading/chunking
        ok, detail = await embedder.check_health()
        if not ok:
            raise RuntimeError(f"Ollama embedder not ready: {detail}")

        # Download & parse official Swift documentation
        tspl_dir = download_and_extract_swift_book(
            archive_url=settings.swift_docs_archive_url,
            cache_dir=settings.docs_cache_dir,
            force_download=should_force,
        )
        documents = load_swift_documents(tspl_dir, base_url=settings.swift_docs_base_url)

        all_chunks = []
        for doc in documents:
            all_chunks.extend(
                chunk_document(
                    doc,
                    max_chars=settings.chunk_max_chars,
                    overlap_chars=settings.chunk_overlap_chars,
                )
            )

        total_chunks = len(all_chunks)
        logger.info("Prepared %d chunks from %d Swift documentation chapters", total_chunks, len(documents))

        if total_chunks == 0:
            raise RuntimeError("No chunks generated from Swift documentation")

        # Embed & upsert in CPU-friendly batches
        batch_size = settings.ingest_batch_size
        indexed = 0
        for start in range(0, total_chunks, batch_size):
            batch = all_chunks[start : start + batch_size]
            embed_inputs = [
                f"{c.title} — {c.section}\n{c.content}" if c.section else f"{c.title}\n{c.content}"
                for c in batch
            ]
            vectors = await embedder.embed_documents(embed_inputs)
            ids = [c.id for c in batch]
            payloads = [
                {
                    "title": c.title,
                    "section": c.section,
                    "doc_type": c.doc_type,
                    "source_url": c.source_url,
                    "content": c.content,
                    "content_hash": c.content_hash,
                    "chunk_index": c.chunk_index,
                }
                for c in batch
            ]
            await vector_store.upsert_chunks(ids=ids, vectors=vectors, payloads=payloads)
            indexed += len(batch)
            if indexed % (batch_size * 5) == 0 or indexed == total_chunks:
                logger.info("Ingestion progress: %d / %d chunks indexed (%.1f%%)", indexed, total_chunks, (indexed / total_chunks) * 100)

        elapsed = round(time.perf_counter() - started, 2)
        logger.info(
            "Ingestion complete: %d documents, %d chunks indexed in %.2fs",
            len(documents),
            indexed,
            elapsed,
        )
        return {
            "skipped": False,
            "documents": len(documents),
            "indexed_chunks": indexed,
            "elapsed_seconds": elapsed,
        }
    finally:
        await embedder.close()
        await vector_store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest official Swift documentation into Qdrant.")
    parser.add_argument("--force", action="store_true", help="Drop and rebuild collection from scratch.")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)

    try:
        asyncio.run(run_ingestion(force=args.force))
        return 0
    except Exception as exc:  # noqa: BLE001
        logger.exception("Ingestion failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
