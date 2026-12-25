"""Unit tests for official Swift DocC Markdown parsing and URL generation."""

from pathlib import Path

from app.doc_loader import (
    build_source_url,
    clean_docc_markdown,
    extract_title,
    load_swift_documents,
)

BASE_URL = "https://docs.swift.org/swift-book/documentation/the-swift-programming-language"


def test_clean_docc_markdown_removes_comments_and_normalizes_links() -> None:
    raw = """<!--
    Copyright (c) 2024 Apple Inc.
    -->
    # Concurrency

    @Metadata {
        @PageImage(purpose: icon, source: "icon")
    }

    See <doc:ErrorHandling#Throwing-Errors> and <doc:Types> for details.

    ```swift
    func fetch() async throws -> String {
        return "ok"
    }
    ```
    """
    cleaned = clean_docc_markdown(raw)
    assert "Copyright" not in cleaned
    assert "@Metadata" not in cleaned
    assert "Throwing Errors (ErrorHandling)" in cleaned
    assert "Types" in cleaned
    assert "```swift" in cleaned
    assert "func fetch() async throws -> String" in cleaned


def test_extract_title_prefers_h1() -> None:
    md = "# Automatic Reference Counting\n\nSwift uses ARC to track memory."
    assert extract_title(md, "AutomaticReferenceCounting") == "Automatic Reference Counting"


def test_extract_title_falls_back_to_camelcase_stem() -> None:
    md = "No heading present in this snippet."
    assert extract_title(md, "ErrorHandling") == "Error Handling"


def test_build_source_url_lowercases_slug() -> None:
    url = build_source_url(BASE_URL, "Concurrency")
    assert url == f"{BASE_URL}/concurrency/"


def test_load_swift_documents_reads_both_guides(tmp_path: Path) -> None:
    lang = tmp_path / "LanguageGuide"
    ref = tmp_path / "ReferenceManual"
    lang.mkdir()
    ref.mkdir()

    (lang / "Concurrency.md").write_text(
        "# Concurrency\n\n" + ("Swift has built-in support for writing asynchronous and parallel code. " * 4),
        encoding="utf-8",
    )
    (ref / "Types.md").write_text(
        "# Types\n\n" + ("In Swift, there are two kinds of types: named types and compound types. " * 4),
        encoding="utf-8",
    )

    docs = load_swift_documents(tmp_path, base_url=BASE_URL)
    assert len(docs) == 2
    assert {d.doc_type for d in docs} == {"Language Guide", "Language Reference"}
    assert any(d.source_url.endswith("/concurrency/") for d in docs)
    assert any(d.source_url.endswith("/types/") for d in docs)
