"""Download and parse official Swift Programming Language DocC Markdown documentation."""

import io
import logging
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
DOC_LINK_RE = re.compile(r"<doc:([^>#]+)(?:#([^>]+))?>")
H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class SwiftDocument:
    """Represents a single official Swift documentation chapter/article."""

    slug: str
    title: str
    doc_type: str
    source_url: str
    content: str
    filename: str


DIRECTIVE_PREFIXES = (
    "@Comment",
    "@Metadata",
    "@Options",
    "@PageImage",
    "@Image",
    "@Row",
    "@Column",
    "@TabNavigator",
    "@Tab",
    "@Links",
    "@Callout",
    "@Small",
    "@Available",
)


def clean_docc_markdown(raw_text: str) -> str:
    """Convert Swift-DocC Markdown quirks into clean, readable Markdown."""
    text = raw_text.replace("\r\n", "\n")
    # Remove HTML comments (copyright headers, TODOs)
    text = COMMENT_RE.sub("", text)

    # Strip DocC directives outside fenced code blocks while tracking brace depth
    cleaned_lines: list[str] = []
    in_fence = False
    skip_brace_depth = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            if skip_brace_depth == 0:
                cleaned_lines.append(line)
            continue

        if in_fence:
            if skip_brace_depth == 0:
                cleaned_lines.append(line)
            continue

        if skip_brace_depth > 0:
            skip_brace_depth += stripped.count("{") - stripped.count("}")
            if skip_brace_depth < 0:
                skip_brace_depth = 0
            continue

        if stripped.startswith(DIRECTIVE_PREFIXES):
            delta = stripped.count("{") - stripped.count("}")
            if delta > 0:
                skip_brace_depth = delta
            continue

        if stripped == "}":
            continue

        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Normalize <doc:Chapter#Section> links into readable text
    def _replace_doc_link(match: re.Match[str]) -> str:
        chapter = match.group(1).strip()
        section = match.group(2)
        if section:
            return f"{section.replace('-', ' ').strip()} ({chapter})"
        return chapter

    text = DOC_LINK_RE.sub(_replace_doc_link, text)

    # Collapse excess blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_title(markdown: str, fallback_stem: str) -> str:
    """Extract the H1 heading as the document title."""
    match = H1_RE.search(markdown)
    if match:
        return match.group(1).strip()
    # Split CamelCase fallback stem into words
    return re.sub(r"(?<!^)(?=[A-Z])", " ", fallback_stem).strip()


def build_source_url(base_url: str, filename_stem: str) -> str:
    """Map a TSPL.docc Markdown filename to its canonical docs.swift.org URL."""
    slug = filename_stem.lower()
    return f"{base_url.rstrip('/')}/{slug}/"


def _is_safe_tar_member(member: tarfile.TarInfo) -> bool:
    """Prevent path traversal when extracting tar archives."""
    parts = Path(member.name).parts
    return not member.isabs() if hasattr(member, "isabs") else (
        not Path(member.name).is_absolute() and ".." not in parts
    )


def download_and_extract_swift_book(
    archive_url: str,
    cache_dir: str | Path,
    force_download: bool = False,
) -> Path:
    """Download and extract the official swiftlang/swift-book TSPL.docc directory."""
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    tspl_marker = cache_path / "TSPL.docc"

    if tspl_marker.exists() and not force_download:
        logger.info("Using cached Swift documentation at %s", tspl_marker)
        return tspl_marker

    logger.info("Downloading official Swift documentation from %s ...", archive_url)
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        response = client.get(archive_url)
        response.raise_for_status()
        archive_bytes = response.content

    logger.info("Downloaded %.2f MB archive; extracting TSPL.docc Markdown files...", len(archive_bytes) / (1024 * 1024))

    extracted_count = 0
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile() or not _is_safe_tar_member(member):
                continue
            # Match .../TSPL.docc/(LanguageGuide|ReferenceGuide)/*.md
            parts = Path(member.name).parts
            if "TSPL.docc" not in parts:
                continue
            idx = parts.index("TSPL.docc")
            rel_parts = parts[idx:]
            if len(rel_parts) >= 3 and rel_parts[1] in {"GuidedTour", "LanguageGuide", "ReferenceManual"} and rel_parts[-1].endswith(".md"):
                target = cache_path.joinpath(*rel_parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                extracted = tar.extractfile(member)
                if extracted is not None:
                    target.write_bytes(extracted.read())
                    extracted_count += 1

    if extracted_count == 0 or not tspl_marker.exists():
        raise RuntimeError(
            f"No TSPL.docc LanguageGuide/ReferenceGuide Markdown files found in archive from {archive_url}"
        )

    logger.info("Extracted %d official Swift documentation Markdown files", extracted_count)
    return tspl_marker


def load_swift_documents(tspl_dir: Path, base_url: str) -> list[SwiftDocument]:
    """Load and normalize all Language Guide and Language Reference Markdown files."""
    documents: list[SwiftDocument] = []
    guide_dirs = [
        ("GuidedTour", "Guided Tour"),
        ("LanguageGuide", "Language Guide"),
        ("ReferenceManual", "Language Reference"),
    ]

    for subdir, doc_type in guide_dirs:
        folder = tspl_dir / subdir
        if not folder.exists():
            logger.warning("Expected directory missing: %s", folder)
            continue

        for md_file in sorted(folder.glob("*.md")):
            # Skip index/overview table-of-contents files with little prose
            if md_file.stem.lower() in {"abouttheswiftreference"}:
                continue
            raw = md_file.read_text(encoding="utf-8", errors="replace")
            cleaned = clean_docc_markdown(raw)
            if len(cleaned) < 120:
                continue

            title = extract_title(cleaned, md_file.stem)
            source_url = build_source_url(base_url, md_file.stem)
            documents.append(
                SwiftDocument(
                    slug=md_file.stem.lower(),
                    title=title,
                    doc_type=doc_type,
                    source_url=source_url,
                    content=cleaned,
                    filename=str(md_file.relative_to(tspl_dir)),
                )
            )

    logger.info("Loaded %d Swift documentation chapters", len(documents))
    return documents
