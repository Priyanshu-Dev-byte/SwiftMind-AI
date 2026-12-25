"""Unit tests for heading- and code-fence-aware chunking."""

from app.chunker import chunk_document, make_section_anchor, split_by_headings, split_into_blocks
from app.doc_loader import SwiftDocument


def test_make_section_anchor() -> None:
    assert make_section_anchor("Defining and Calling Functions!") == "Defining-and-Calling-Functions"
    assert make_section_anchor("Actors") == "Actors"


def test_split_into_blocks_keeps_code_fences_intact() -> None:
    text = """First paragraph explaining actors.

```swift
actor Counter {
    var value = 0

    func increment() {
        value += 1
    }
}
```

Second paragraph after code block."""
    blocks = split_into_blocks(text)
    assert len(blocks) == 3
    assert blocks[1].startswith("```swift")
    assert blocks[1].endswith("```")
    assert "func increment()" in blocks[1]


def test_split_by_headings_ignores_hashes_inside_code_blocks() -> None:
    md = """# Concurrency

Intro paragraph about concurrency in Swift that is long enough to be meaningful.

## Actors

```swift
// # Not a markdown heading
actor BankAccount {
    let accountNumber: String = "123"
}
```

Actors ensure safe access to mutable state."""
    sections = split_by_headings(md)
    assert len(sections) == 2
    assert sections[0][0] == ""
    assert sections[1][0] == "Actors"
    assert "# Not a markdown heading" in sections[1][1]


def test_chunk_document_preserves_source_url_and_deterministic_ids() -> None:
    doc = SwiftDocument(
        slug="optionals",
        title="The Basics",
        doc_type="Language Guide",
        source_url="https://docs.swift.org/swift-book/documentation/the-swift-programming-language/thebasics/",
        content=(
            "# The Basics\n\n"
            "## Optionals\n\n"
            + ("You use optionals in situations where a value might be absent. " * 30)
            + "\n\n```swift\nlet possibleNumber = \"123\"\nlet convertedNumber = Int(possibleNumber)\n```\n"
        ),
        filename="LanguageGuide/TheBasics.md",
    )

    chunks_first = chunk_document(doc, max_chars=700, overlap_chars=120)
    chunks_second = chunk_document(doc, max_chars=700, overlap_chars=120)

    assert len(chunks_first) >= 2
    assert [c.id for c in chunks_first] == [c.id for c in chunks_second]
    assert all(c.source_url.endswith("/thebasics/#Optionals") for c in chunks_first)
    assert all(c.title == "The Basics" and c.section == "Optionals" for c in chunks_first)
    # Ensure code fence was never cut open
    for chunk in chunks_first:
        assert chunk.content.count("```") % 2 == 0
