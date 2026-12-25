"""Heading- and code-fence-aware Markdown chunker preserving Swift source URLs."""

import hashlib
import re
import uuid
from dataclasses import dataclass

from app.doc_loader import SwiftDocument

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
ANCHOR_STRIP_RE = re.compile(r"[^a-zA-Z0-9\s-]")


@dataclass(frozen=True)
class DocumentChunk:
    """A self-contained documentation chunk ready for embedding and upsert."""

    id: str
    title: str
    section: str
    doc_type: str
    source_url: str
    content: str
    content_hash: str
    chunk_index: int


def make_section_anchor(section_title: str) -> str:
    """Create a URL-safe DocC-style section anchor from a Markdown heading."""
    cleaned = ANCHOR_STRIP_RE.sub("", section_title).strip()
    return re.sub(r"\s+", "-", cleaned)


def split_into_blocks(text: str) -> list[str]:
    """Split Markdown text into paragraphs while keeping fenced code blocks intact."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            current.append(line)
            if in_fence:
                blocks.append("\n".join(current).strip())
                current = []
                in_fence = False
            else:
                in_fence = True
            continue

        if in_fence:
            current.append(line)
            continue

        if not stripped:
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue

        current.append(line)

    if current:
        blocks.append("\n".join(current).strip())

    return [b for b in blocks if b]


def split_by_headings(markdown: str) -> list[tuple[str, str]]:
    """Split a Markdown document into (section_heading, body) pairs respecting code fences."""
    sections: list[tuple[str, str]] = []
    current_heading = ""
    current_lines: list[str] = []
    in_fence = False

    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence:
            heading_match = HEADING_RE.match(stripped)
            if heading_match:
                body = "\n".join(current_lines).strip()
                if body:
                    sections.append((current_heading, body))
                level = len(heading_match.group(1))
                heading_text = heading_match.group(2).strip()
                # H1 represents chapter title; keep section empty for chapter intro
                current_heading = "" if level == 1 else heading_text
                current_lines = []
                continue

        current_lines.append(line)

    trailing_body = "\n".join(current_lines).strip()
    if trailing_body:
        sections.append((current_heading, trailing_body))

    return sections


def _pack_blocks(blocks: list[str], max_chars: int, overlap_chars: int) -> list[str]:
    """Greedily pack paragraph/code blocks into chunks with gentle overlap."""
    chunks: list[str] = []
    current_blocks: list[str] = []
    current_len = 0

    for block in blocks:
        block_len = len(block)
        # Keep oversized single block (e.g. long code snippet) whole if reasonable
        if not current_blocks:
            current_blocks.append(block)
            current_len = block_len
            continue

        separator_len = 2  # "\n\n"
        if current_len + separator_len + block_len <= max_chars:
            current_blocks.append(block)
            current_len += separator_len + block_len
        else:
            chunks.append("\n\n".join(current_blocks))

            # Carry trailing non-huge blocks for continuity
            overlap_blocks: list[str] = []
            overlap_len = 0
            if overlap_chars > 0:
                for prev in reversed(current_blocks):
                    if overlap_len + len(prev) <= overlap_chars:
                        overlap_blocks.insert(0, prev)
                        overlap_len += len(prev) + 2
                    else:
                        break
            current_blocks = overlap_blocks + [block]
            current_len = sum(len(b) for b in current_blocks) + 2 * max(0, len(current_blocks) - 1)

    if current_blocks:
        chunks.append("\n\n".join(current_blocks))

    return chunks


def chunk_document(
    document: SwiftDocument,
    max_chars: int = 2000,
    overlap_chars: int = 200,
) -> list[DocumentChunk]:
    """Split a SwiftDocument into semantic, URL-annotated chunks."""
    sections = split_by_headings(document.content)
    if not sections:
        return []

    chunks: list[DocumentChunk] = []
    chunk_index = 0

    for section_title, body in sections:
        if len(body) < 40 and not section_title:
            continue

        blocks = split_into_blocks(body)
        if not blocks:
            continue

        packed = _pack_blocks(blocks, max_chars=max_chars, overlap_chars=overlap_chars)
        anchor = make_section_anchor(section_title) if section_title else ""
        source_url = f"{document.source_url}#{anchor}" if anchor else document.source_url

        for piece in packed:
            if len(piece.strip()) < 40:
                continue
            header_prefix = (
                f"{document.title} > {section_title}" if section_title else document.title
            )
            full_text = f"{header_prefix}\n\n{piece.strip()}"
            content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:16]
            point_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{source_url}::{chunk_index}::{content_hash}",
                )
            )
            chunks.append(
                DocumentChunk(
                    id=point_id,
                    title=document.title,
                    section=section_title,
                    doc_type=document.doc_type,
                    source_url=source_url,
                    content=piece.strip(),
                    content_hash=content_hash,
                    chunk_index=chunk_index,
                )
            )
            chunk_index += 1

    return chunks
