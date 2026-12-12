"""R04: bounded prose signals, not semantic or grammatical judgments."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from markdown_it import MarkdownIt

WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")
PLAIN_INLINE = {"text", "softbreak", "hardbreak", "em_open", "em_close",
                "strong_open", "strong_close"}
MAX_SIGNALS = 40


def paragraph_review(content: str) -> dict[str, Any]:
    """Inspect simple top-level prose; skip technical or ambiguous inline markup."""
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    signals: list[dict[str, Any]] = []
    seen: dict[tuple[str, ...], int] = {}
    previous: tuple[tuple[str, ...], int, int] | None = None
    count = skipped = signal_count = 0

    def add(rule: str, start: int, end: int, related: int | None = None) -> None:
        nonlocal signal_count
        signal_count += 1
        if len(signals) < MAX_SIGNALS:
            signals.append({"rule": rule, "start_line": start, "end_line": end,
                            "related_line": related})

    for index, token in enumerate(tokens):
        if token.type != "paragraph_open" or token.level != 0 or token.map is None:
            continue
        children = tokens[index + 1].children or []
        start, end = token.map[0] + 1, token.map[1]
        if any(child.type not in PLAIN_INLINE for child in children):
            skipped += 1
            previous = None
            continue
        text = "".join(
            child.content if child.type == "text"
            else " " if child.type in {"softbreak", "hardbreak"} else ""
            for child in children
        )
        # Bare URLs and quoted material may be legitimate repetitions; stay conservative.
        if re.search(r"https?://|\bwww\.|[«»\u201c\u201d`]|(?:^|\s)[\w.-]+/[\w./-]+", text):
            skipped += 1
            previous = None
            continue
        words = tuple(WORD.findall(unicodedata.normalize("NFC", text).casefold()))
        if not words:
            continue
        count += 1
        if len(words) > 120:
            add("long_paragraph_to_review", start, end)
        if len(words) >= 8 and words in seen:
            add("repeated_paragraph_to_review", start, end, seen[words])
        elif len(words) >= 8:
            seen[words] = start
        # Compare openings only when the token blocks really are adjacent.
        if previous is not None and previous[2] == index:
            prior_words, prior_line, _ = previous
            if (
                len(words) >= 8 and len(prior_words) >= 8 and words != prior_words
                and words[:5] == prior_words[:5]
            ):
                add("repeated_adjacent_opening_to_review", start, end, prior_line)
        previous = (words, start, index + 3)
    return {
        "assessment": "PARAGRAPH_SIGNALS_ONLY_NO_EDITORIAL_VERDICT",
        "scope": "simple_top_level_commonmark_prose",
        "paragraphs_examined": count, "paragraphs_skipped": skipped,
        "signals": signals, "signal_count": signal_count,
        "truncated": signal_count > MAX_SIGNALS,
    }
