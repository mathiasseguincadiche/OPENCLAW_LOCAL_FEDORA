#!/usr/bin/env python3
"""Structural render metrics for one Markdown source (G03).

The report counts what survives in the generated PDF, DOCX and ODT files:
characters, inline emphasis, native list numbering, navigation and code fonts.
It is a structural check, not a visual, human or hardware qualification.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

from defusedxml import ElementTree
from markdown_it import MarkdownIt
from pypdf import PdfReader

from clawfedora.document_exports import export


def _expected_characters(markdown: str) -> set[str]:
    """Every non-ASCII printable character of the visible text and code."""
    text = []
    for token in MarkdownIt("commonmark").enable("table").parse(markdown):
        if token.type in {"fence", "code_block"}:
            text.append(token.content)
        for child in token.children or []:
            if child.type in {"text", "code_inline"}:
                text.append(child.content)
    return {c for c in "".join(text) if ord(c) > 127 and c.isprintable() and not c.isspace()}


def _pdf(data: bytes, expected: set[str]) -> dict[str, Any]:
    reader = PdfReader(io.BytesIO(data))
    text = "".join(page.extract_text() or "" for page in reader.pages)
    fonts: set[str] = set()
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        for font in (resources.get("/Font") or {}).values():
            fonts.add(str(font.get_object().get("/BaseFont", "")).split("+")[-1])

    def outline_count(items: Any) -> int:
        return sum(outline_count(i) if isinstance(i, list) else 1 for i in items)

    return {
        "pages": len(reader.pages),
        "outline_entries": outline_count(reader.outline),
        "fonts": sorted(fonts),
        "monospace_font": any("Mono" in f or "Courier" in f for f in fonts),
        "missing_characters": sorted(c for c in expected if c not in text),
        "numbered_steps_visible": all(f"{n}. " in text for n in (1, 2, 3)),
    }


def _docx(data: bytes) -> dict[str, Any]:
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
    return {
        "headings": len(re.findall(r'w:pStyle w:val="Heading[1-6]"', xml)),
        "bold_runs": xml.count("<w:b/>"),
        "italic_runs": xml.count("<w:i/>"),
        "native_list_paragraphs": xml.count("<w:numPr>"),
        "nested_list_paragraphs": len(re.findall(r'<w:ilvl w:val="[1-8]"/>', xml)),
        "toc_field": "TOC \\o" in xml,
        "repeated_table_header": "<w:tblHeader/>" in xml,
        "monospace_runs": xml.count("DejaVu Sans Mono"),
    }


def _odt(data: bytes) -> dict[str, Any]:
    xml = zipfile.ZipFile(io.BytesIO(data)).read("content.xml").decode()
    root = ElementTree.fromstring(xml)
    text = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    nested = sum(
        1 for item in root.iter(text + "list-item") for child in item if child.tag == text + "list"
    )
    return {
        "outline_headings": len(re.findall(r"<text:h ", xml)),
        "lists": xml.count("<text:list "),
        "nested_lists": nested,
        "emphasis_spans": len(
            re.findall(r'<text:span text:style-name="(?:Strong|Emphasis|Inline)', xml)
        ),
        "table_of_content": "<text:table-of-content" in xml,
        "repeated_table_header": "<table:table-header-rows>" in xml,
    }


def report(source: Path) -> dict[str, Any]:
    markdown = source.read_text(encoding="utf-8")
    expected = _expected_characters(markdown)
    result: dict[str, Any] = {
        "source": source.name, "source_bytes": len(markdown.encode()),
        "scope": "STRUCTURAL_CHECK (not visual, human or hardware qualification)",
    }
    for kind, inspect in (("pdf", lambda d: _pdf(d, expected)), ("docx", _docx), ("odt", _odt)):
        started = time.perf_counter()
        try:
            data = export(markdown, kind)
        except ValueError as exc:
            result[kind] = {"refused": str(exc), "category": getattr(exc, "category", None)}
            continue
        result[kind] = {"bytes": len(data), "seconds": round(time.perf_counter() - started, 2),
                        **inspect(data)}
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(report(args.source), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
