"""Deterministic public GitHub Markdown from the common documentary contract."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from clawfedora import public_boundary
from clawfedora.document_model import link_spans, parse_text
from clawfedora.document_spec import normalize
from clawfedora.document_theme import signature_line
from clawfedora.github_pr import SUSPECT_CONTENT, _safe_relative

# Encode markup punctuation in prose, including mention and autolink delimiters.
# Only this renderer introduces Markdown structure and local fragment links.
_MARKUP = re.compile(r"[\\\x60*_[\]{}()#!|~<>&@:.+=-]")


def _literal(value: str) -> str:
    return _MARKUP.sub(lambda match: f"&#{ord(match[0])};", " ".join(value.split()))


def _escape(value: str) -> str:
    """Like ``_literal`` but keeps one space at the edges, so runs stay apart.

    An explicit V1.1 line break stays a Markdown hard break (backslash, newline).
    """
    return "\\\n".join(
        _MARKUP.sub(lambda match: f"&#{ord(match[0])};", re.sub(r"\s+", " ", line))
        for line in value.split("\n")
    )


def _code_span(value: str, *, cell: bool = False) -> str:
    """A code span that parses back to ``value`` exactly (spaces and backticks kept).

    CommonMark strips one space on each side when both are present, so such a value
    is padded. In a GitHub table cell, an unescaped ``|`` ends the cell even inside
    code (M1, G03-1b): it is written ``\\|``, which GFM turns back into ``|`` before
    reading the code span. A backslash just before a pipe has no portable escaped
    form; that code is written as ``<code>`` with every character of markup encoded.
    """
    if cell and "\\|" in value:
        return "<code>" + _MARKUP.sub(lambda match: f"&#{ord(match[0])};", value) + "</code>"
    fence = "`" * (1 + max(map(len, re.findall(r"`+", value)), default=0))
    edges = value[:1] == value[-1:] == " " and value.strip(" ") != ""
    pad = " " if value.startswith("`") or value.endswith("`") or edges else ""
    if cell:
        value = value.replace("|", "\\|")
    return f"{fence}{pad}{value}{pad}{fence}"


def _inline(text: str, rich: bool, *, cell: bool = False) -> str:
    """V1.0 text is literal; V1.1 marks and ``#id`` links are written back safely."""
    if not rich:
        return _literal(text)
    pieces = []
    for target, group in link_spans(parse_text(text)):
        inner = ""
        for run in group:
            piece = _code_span(run.text, cell=cell) if run.code else _escape(run.text)
            if run.italic and not run.code:
                piece = f"*{piece}*"
            if run.bold and not run.code:
                piece = f"**{piece}**"
            inner += piece
        pieces.append(f"[{inner}](#doc-{target})" if target is not None else inner)
    return "".join(pieces).strip()


def _list_lines(block: dict[str, Any], rich: bool, indent: str = "") -> list[str]:
    lines = []
    for number, item in enumerate(block["items"], block.get("start", 1)):
        marker = f"{number}. " if block["ordered"] else "- "
        text = item["text"] if isinstance(item, dict) else item
        lines.append(indent + marker + _inline(text, rich))
        if isinstance(item, dict):
            lines.extend(_list_lines(item["list"], rich, indent + " " * len(marker)))
    return lines


def render_markdown(content: str) -> str:
    spec = normalize(content)
    if spec["visibility"] != "public":
        raise ValueError("GitHub : document privé interdit")
    if any(pattern.search(content) for pattern in SUSPECT_CONTENT):
        raise ValueError("GitHub : contenu potentiellement sensible")
    markers = public_boundary.private_markers(content)
    if markers:
        raise ValueError(public_boundary.refusal("GitHub", markers))
    for source in spec["sources"]:
        _safe_relative(PurePosixPath(source["path"]), allow_workflows=False)
    if any(block["kind"] == "image" for block in spec["blocks"]):
        raise ValueError("GitHub : images à traiter dans le parcours graphique contrôlé")
    french = spec["language"] == "fr"
    rich = spec["schema_version"] == "1.1.0"
    lines = [
        "# " + _literal(spec["title"]), "",
        "*" + _literal(spec["identity"]["tagline"]) + "*", "",
    ]
    for block in spec["blocks"]:
        kind = block["kind"]
        if kind == "heading":
            lines.extend([
                f'<a name="doc-{block["id"]}"></a>',
                "#" * (block["level"] + 1) + " " + _literal(block["text"]),
            ])
        elif kind == "paragraph":
            lines.append(_inline(block["text"], rich))
        elif kind == "list":
            lines.extend(_list_lines(block, rich))
        elif kind == "table":
            lines.append("| " + " | ".join(map(_literal, block["headers"])) + " |")
            lines.append("| " + " | ".join("---" for _ in block["headers"]) + " |")
            lines.extend(
                "| " + " | ".join(_inline(cell, rich, cell=True) for cell in row) + " |"
                for row in block["rows"]
            )
        elif kind == "code":
            text = block["text"]
            fence = "~" * max(3, 1 + max(map(len, re.findall(r"~+", text)), default=0))
            lines.extend([fence + block["language"], text.rstrip("\n"), fence])
        elif kind == "link":
            lines.append(f'[{_literal(block["text"])}](#doc-{block["target"]})')
        elif kind == "callout":
            lines.append("> **" + _literal(block["text"]) + "**")
            if block.get("items"):
                lines.append(">")
                lines.extend("> - " + _inline(item, rich) for item in block["items"])
        else:
            raise ValueError("GitHub : bloc non pris en charge")
        if block["sources"]:
            label = "Références déclarées" if french else "Declared references"
            lines.extend(["", label + " : " + ", ".join(map(_literal, block["sources"]))])
        lines.append("")
    if "signature" in spec:
        signed = signature_line(spec["signature"], spec["language"])
        lines.extend(["*" + _literal(signed) + "*", ""])
    if spec["sources"]:
        label = "Sources déclarées (non vérifiées)" if french else "Declared sources (unverified)"
        lines.extend(["## " + label, ""])
        for source in spec["sources"]:
            lines.append(f'- {_literal(source["id"])} — {_literal(source["path"])}')
    result = "\n".join(lines).rstrip() + "\n"
    if len(result.encode("utf-8")) > 256_000:
        raise ValueError("GitHub : rendu Markdown hors limites")
    if any(pattern.search(result) for pattern in SUSPECT_CONTENT):
        raise ValueError("GitHub : contenu potentiellement sensible")
    return result
