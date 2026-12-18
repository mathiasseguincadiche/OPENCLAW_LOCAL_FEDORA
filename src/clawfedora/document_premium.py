"""Structured V1 print rendering, offline and without publication."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from clawfedora import document_exports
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
            # The title banner already says it: never print it twice, but keep its
            # anchor on the banner so a link to this heading still lands (G03-A01).
            parts.insert(0, ("anchor", block["id"]))
            continue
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
    return document_exports.render_print(parts, kind, theme, locate=_locate(spec))


def _locate(spec: dict[str, Any]) -> Callable[[str], str | None]:
    """Name the V1 block that holds a character, so the author knows what to edit."""

    def locate(character: str) -> str | None:
        if character in spec["title"]:
            return "titre du document"
        if character in spec["identity"]["tagline"]:
            return "sous-titre (identity.tagline)"
        for block in spec["blocks"]:
            texts = [str(block.get(key, "")) for key in ("text", "caption", "alt")]
            texts += [*block.get("items", []), *block.get("headers", [])]
            texts += [cell for row in block.get("rows", []) for cell in row]
            if any(character in text for text in texts):
                return f"bloc « {block['id']} »"
        return None

    return locate
