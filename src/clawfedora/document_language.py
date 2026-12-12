"""R11: conservative, localized prose signals without automated rewriting."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from markdown_it import MarkdownIt

from clawfedora.document_paragraphs import PLAIN_INLINE, WORD

MAX_SIGNALS = 16
AMBIGUOUS = re.compile(
    r'https?://|\bwww\.|[«»“”"\x60<>$\\=/@{}]|'
    r'\b[0-9]+[.,][0-9]+|\b(?:[A-Za-z]\.)+|\b[\w-]+\.[\w-]+\b'
)
VAGUE = re.compile(
    r"\b(?:un certain nombre de|dans une certaine mesure|en temps voulu|"
    r"de manière appropriée|d['’]une manière générale)\b"
)
SENTENCE_BOUNDARY = re.compile(r"[.!?]+(?:\s+|$)")
REPEATED = re.compile(r"\b([^\W\d_]{3,})[ \t]+\1\b", re.IGNORECASE)


def language_review(content: str) -> dict[str, Any]:
    """Only plain top-level paragraphs; report locations, never copy or change the prose."""
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    signals: list[dict[str, Any]] = []
    examined = skipped = total = 0

    def add(rule: str, start: int, end: int) -> None:
        nonlocal total
        total += 1
        if len(signals) < MAX_SIGNALS:
            signals.append({"rule": rule, "start_line": start, "end_line": end})

    for index, token in enumerate(tokens):
        if token.type != "paragraph_open" or token.level != 0 or token.map is None:
            continue
        children = tokens[index + 1].children or []
        if any(child.type not in PLAIN_INLINE for child in children):
            skipped += 1
            continue
        text = unicodedata.normalize("NFC", "".join(
            child.content if child.type == "text"
            else " " if child.type in {"softbreak", "hardbreak"} else ""
            for child in children
        ))
        if AMBIGUOUS.search(text):
            skipped += 1
            continue
        examined += 1
        start, end = token.map[0] + 1, token.map[1]
        normalized = text.casefold()
        if REPEATED.search(normalized):
            add("adjacent_word_repetition_to_review", start, end)
        if VAGUE.search(normalized):
            add("imprecise_expression_to_review", start, end)
        if text.rstrip().endswith((".", "!", "?")):
            sentences = SENTENCE_BOUNDARY.split(text)
            if any(len(WORD.findall(sentence)) > 42 for sentence in sentences):
                add("long_sentence_to_review", start, end)
    return {
        "assessment": "LANGUAGE_SIGNALS_ONLY_NO_EDITORIAL_VERDICT",
        "scope": "simple_top_level_commonmark_prose",
        "paragraphs_examined": examined, "paragraphs_skipped": skipped,
        "signals": signals, "signal_count": total, "truncated": total > MAX_SIGNALS,
        "limitations": [
            "Indices de relecture, pas de diagnostic grammatical ni sémantique.",
            "Le code, les citations et les passages ambigus sont hors périmètre.",
            "Ne pas corriger sans vérifier le sens, les faits et les preuves.",
        ],
    }
