"""Structured V1 print rendering, offline and without publication."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from clawfedora import document_exports, odt_documents
from clawfedora.document_media import Figure, load_figures
from clawfedora.document_spec import normalize
from clawfedora.document_theme import DocumentTheme, signature_line

PRINT_FORMATS = frozenset({"docx", "pdf", "odt"})


def _parts(spec: dict[str, Any], figures: dict[str, Figure]) -> list[tuple[str, Any]]:
    parts: list[tuple[str, Any]] = [
        ("title", spec["title"]),
        ("subtitle", spec["identity"]["tagline"]),
    ]
    french = spec["language"] == "fr"
    for index, block in enumerate(spec["blocks"]):
        kind = block["kind"]
        if kind == "heading" and index == 0 and (
            block["text"].casefold() == spec["title"].casefold()
        ):
            continue  # the title banner already says it: never print it twice
        if kind == "heading":
            if block.get("print_page_break_before"):
                parts.append(("print-page-break", None))
            parts.append(("anchor", block["id"]))
            parts.append((f"h{block['level']}", block["text"]))
        elif kind == "list":
            parts.append((
                "numbered-group" if block["ordered"] else "bullet-group", block["items"],
            ))
        elif kind == "table":
            parts.append(("table", [block["headers"], *block["rows"]]))
        elif kind == "image":
            parts.append(("figure", figures[block["id"]]))
        elif kind == "link":
            parts.append(("internal-link", (block["text"], block["target"])))
        elif kind == "callout":
            parts.append(("callout", (block["tone"], block["text"], block.get("items", []))))
        elif kind in {"paragraph", "code"}:
            parts.append((kind, block["text"]))
        else:
            raise ValueError("type de bloc non pris en charge")
    # Block references stay in the source contract; print lists the sources once, at the end.
    if "signature" in spec:
        parts.append(("signature", signature_line(spec["signature"], spec["language"])))
    if spec["sources"]:
        title = "Sources déclarées (non vérifiées)" if french else "Declared sources (unverified)"
        parts.append(("h2", title))
        for source in spec["sources"]:
            parts.append(("reference", f"{source['id']} — {source['path']}"))
    return parts


def export_spec(content: str, kind: str, *, media_dir: Path | None = None) -> bytes:
    if kind not in PRINT_FORMATS:
        raise ValueError("format imprimé docx/pdf/odt requis")
    spec = normalize(content)
    figures, _originals = load_figures(spec, media_dir)
    return render_validated(spec, kind, figures)


def render_validated(
    spec: dict[str, Any], kind: str, figures: dict[str, Figure],
) -> bytes:
    if kind not in PRINT_FORMATS:
        raise ValueError("format imprimé docx/pdf/odt requis")
    theme = DocumentTheme.from_spec(spec)
    if "signature" in spec:
        theme = replace(theme, author=spec["signature"]["author"])
    parts = _parts(spec, figures)
    try:
        if kind == "docx":
            return document_exports._docx(parts, theme)
        if kind == "pdf":
            return document_exports._pdf(parts, theme)
        return odt_documents.render(parts, theme)
    except Exception as exc:
        raise ValueError("export structuré hors limites ou moteur indisponible") from exc
