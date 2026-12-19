#!/usr/bin/env python3
"""Structural report of rendered PDF, DOCX and ODT files: navigation and fidelity (G03-1b).

Reads produced files only; renders nothing and needs no network. Used to compare the
same sources before and after a change. The report is a [mesure] of file structure,
not a visual or human qualification.

    report_document_navigation.py FILE... > report.json
"""
from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

from defusedxml.ElementTree import fromstring

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
XLINK = "{http://www.w3.org/1999/xlink}"
DC = "{http://purl.org/dc/elements/1.1/}"
# Markdown syntax that should never reach the reader once recognised.
RAW_MARKERS = re.compile(r"\*\*|(?<![\w])`|\]\(#|\(#[\w-]")


def _outline(reader: Any, items: Any, level: int = 0) -> list[list[Any]]:
    result: list[list[Any]] = []
    for item in items:
        if isinstance(item, list):
            result.extend(_outline(reader, item, level + 1))
        else:
            result.append([level, str(item.title), reader.get_destination_page_number(item) + 1])
    return result


def pdf(data: bytes) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    links = uri = 0
    for page in reader.pages:
        for ref in page.get("/Annots") or []:
            annotation = ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A")
            if action is not None and action.get_object().get("/S") == "/URI":
                uri += 1
            else:
                links += 1
    fonts: set[str] = set()
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        for font in (resources.get("/Font") or {}).values():
            fonts.add(str(font.get_object().get("/BaseFont")).split("+")[-1])
    info = reader.metadata or {}
    return {
        "pages": len(reader.pages),
        "outline": _outline(reader, reader.outline),
        "internal_links": links,
        "uri_links": uri,
        "fonts": sorted(fonts),
        "title": str(info.get("/Title", "")),
        "author": str(info.get("/Author", "")),
        "raw_markdown_markers": len(RAW_MARKERS.findall(text)),
        "toc_page_numbers": bool(re.search(r"(?m)^(Sommaire|Table des matières|Contents)\s*$", text)),
    }


def _zip_xml(data: bytes, member: str) -> Any:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if member not in archive.namelist():
            return None
        return fromstring(archive.read(member))


def docx(data: bytes) -> dict[str, Any]:
    root = _zip_xml(data, "word/document.xml")
    styles = [
        node.get(W + "val") for node in root.iter(W + "pStyle")
    ]
    instructions = " ".join(
        (node.text or "") for node in root.iter(W + "instrText")
    ) + " ".join(node.get(W + "instr") or "" for node in root.iter(W + "fldSimple"))
    levels = [int(node.get(W + "val")) for node in root.iter(W + "ilvl")]
    bold = sum(1 for node in root.iter(W + "b"))
    italic = sum(1 for node in root.iter(W + "i"))
    text = "\n".join(t.text or "" for t in root.iter(W + "t"))
    core = _zip_xml(data, "docProps/core.xml")
    footers = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith("word/footer"):
                node = fromstring(archive.read(name))
                value = "".join(t.text or "" for t in node.iter(W + "t"))
                fields = [n.get(W + "instr") for n in node.iter(W + "fldSimple")]
                footers.append({"text": value, "fields": fields})
    return {
        "headings": sorted({s for s in styles if s and s.startswith("Heading")}),
        "hyperlinks_internal": sum(1 for n in root.iter(W + "hyperlink") if n.get(W + "anchor")),
        "bookmarks": sum(1 for _ in root.iter(W + "bookmarkStart")),
        "toc_field": "TOC" in instructions,
        "list_levels": sorted(set(levels)),
        "bold_runs": bold,
        "italic_runs": italic,
        "raw_markdown_markers": len(RAW_MARKERS.findall(text)),
        "title": (core.find(f"{DC}title").text or "") if core is not None
        and core.find(f"{DC}title") is not None else "",
        "language": next((n.text or "" for n in core.iter() if n.tag.endswith("language")), "")
        if core is not None else "",
        "footers": footers,
    }


def odt(data: bytes) -> dict[str, Any]:
    root = _zip_xml(data, "content.xml")
    styles_root = _zip_xml(data, "styles.xml")
    meta = _zip_xml(data, "meta.xml")

    def depth(node: Any, current: int = 0) -> int:
        best = current
        for child in node:
            best = max(best, depth(child, current + (child.tag == TEXT + "list")))
        return best

    text = "\n".join("".join(node.itertext()) for node in root.iter(TEXT + "p"))
    footer = ""
    if styles_root is not None:
        for node in styles_root.iter("{urn:oasis:names:tc:opendocument:xmlns:style:1.0}footer"):
            footer = "".join(node.itertext())
    return {
        "headings": sorted({int(h.get(TEXT + "outline-level") or 0) for h in root.iter(TEXT + "h")}),
        "links_internal": sum(
            1 for a in root.iter(TEXT + "a") if (a.get(XLINK + "href") or "").startswith("#")
        ),
        "bookmarks": sum(1 for _ in root.iter(TEXT + "bookmark")),
        "toc": sum(1 for _ in root.iter(TEXT + "table-of-content")),
        "list_depth": depth(root),
        "spans": sum(1 for _ in root.iter(TEXT + "span")),
        "raw_markdown_markers": len(RAW_MARKERS.findall(text)),
        "meta_title": next(
            ("".join(n.itertext()) for n in meta.iter(f"{DC}title")), ""
        ) if meta is not None else "",
        "footer": footer,
    }


def report(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    kind = path.suffix[1:]
    readers = {"pdf": pdf, "docx": docx, "odt": odt}
    return {"file": path.name, "bytes": len(data), **readers[kind](data)}


def main(argv: list[str]) -> int:
    json.dump([report(Path(item)) for item in argv], sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
