"""Structured V1 print rendering, offline and without publication."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from clawfedora import document_exports, odt_documents
from clawfedora.document_media import Figure, load_figures
from clawfedora.document_spec import normalize
from clawfedora.document_theme import DocumentTheme

PRINT_FORMATS = frozenset({"docx", "pdf", "odt"})


def _parts(spec: dict[str, Any], figures: dict[str, Figure]) -> list[tuple[str, Any]]:
    parts: list[tuple[str, Any]] = [
        ("title", spec["title"]),
        ("subtitle", spec["identity"]["tagline"]),
    ]
    french = spec["language"] == "fr"
    for block in spec["blocks"]:
        kind = block["kind"]
        if kind == "heading":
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
        elif kind in {"paragraph", "code"}:
            parts.append((kind, block["text"]))
        else:
            raise ValueError("type de bloc non pris en charge")
        if block["sources"]:
            prefix = "Réf. déclarées : " if french else "Declared refs: "
            parts.append(("reference", prefix + ", ".join(block["sources"])))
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
    parts = _parts(spec, figures)
    try:
        if kind == "docx":
            return document_exports._docx(parts, theme)
        if kind == "pdf":
            return document_exports._pdf(parts, theme)
        return odt_documents.render(parts, theme)
    except Exception as exc:
        raise ValueError("export structuré hors limites ou moteur indisponible") from exc
