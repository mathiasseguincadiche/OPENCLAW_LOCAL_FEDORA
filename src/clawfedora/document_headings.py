"""R03: located heading signals from Markdown tokens, not editorial judgments."""
from __future__ import annotations

import unicodedata
from typing import Any

from markdown_it import MarkdownIt

# Conventional operational headings (Prérequis, Vérification, Limites, etc.)
# are intentionally not included: familiar navigation can be preferable.
GENERIC = {"introduction", "présentation", "fonctionnement", "conclusion", "généralités"}
MAX_REPORTED = 80
MAX_SIGNALS = 40


def heading_review(content: str) -> dict[str, Any]:
    """Inspect the top-level outline, including Setext, without rendering HTML."""
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    entries: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []
    ancestors: list[tuple[int, int]] = []
    seen: dict[tuple[int | None, int, str], int] = {}
    signal_count = 0

    def add(rule: str, line: int, related: int | None = None) -> None:
        nonlocal signal_count
        signal_count += 1
        if len(signals) < MAX_SIGNALS:
            signals.append({"rule": rule, "line": line, "related_line": related})

    for index, token in enumerate(tokens):
        if token.type != "heading_open" or token.level != 0 or token.map is None:
            continue
        level = int(token.tag[1:])
        line = token.map[0] + 1
        inline = tokens[index + 1]
        text = "".join(
            child.content if child.type in {"text", "code_inline", "image"}
            else " " if child.type in {"softbreak", "hardbreak"} else ""
            for child in (inline.children or [])
        )
        normalized = " ".join(unicodedata.normalize("NFC", text).casefold().split())
        while ancestors and ancestors[-1][0] >= level:
            ancestors.pop()
        parent = ancestors[-1][1] if ancestors else None
        if not entries and level != 1:
            add("first_heading_not_h1", line)
        if ancestors and level > ancestors[-1][0] + 1:
            add("heading_depth_jump", line, parent)
        key = (parent, level, normalized)
        if normalized and key in seen:
            add("repeated_sibling_heading", line, seen[key])
        seen[key] = line
        if not normalized:
            add("heading_without_readable_text", line)
        if level > 1 and normalized in GENERIC:
            add("generic_heading_to_review", line)
        if len(text) > 100:
            add("long_heading_to_review", line)
        following = index + 3  # open, inline, close
        if following >= len(tokens) or (
            tokens[following].type == "heading_open"
            and tokens[following].level == 0
            and int(tokens[following].tag[1:]) <= level
        ):
            add("heading_without_following_content", line)
        entries.append({"line": line, "level": level, "parent_line": parent})
        ancestors.append((level, line))
    return {
        "assessment": "HEADING_SIGNALS_ONLY_NO_EDITORIAL_VERDICT",
        "scope": "top_level_commonmark_outline",
        "heading_count": len(entries),
        "main_heading_count": sum(entry["level"] == 1 for entry in entries),
        "outline": entries[:MAX_REPORTED],
        "signals": signals,
        "signal_count": signal_count,
        "truncated": len(entries) > MAX_REPORTED or signal_count > MAX_SIGNALS,
    }
