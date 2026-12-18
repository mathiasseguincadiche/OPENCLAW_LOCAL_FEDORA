"""R12: bounded evidence-preservation signals for an independent revision review."""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any

from markdown_it import MarkdownIt

from clawfedora import document_limits
from clawfedora.document_review import BLOCKERS

MAX_BYTES = document_limits.SECTION_BYTES
MAX_LINES = document_limits.SECTION_REVISION_LINES
MAX_HUNKS = document_limits.SECTION_REVISION_HUNKS
MAX_SIGNALS = document_limits.SECTION_REVISION_SIGNALS


def _lines(content: str) -> list[str]:
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_BYTES:
        raise ValueError("version documentaire limitée à 12000 octets")
    # Match Markdown's CR/LF line mapping; preserve the exact source line endings.
    lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n|$)", content)
    if lines and not lines[-1]:
        lines.pop()
    if len(lines) > MAX_LINES:
        raise ValueError("revue de révision limitée à 2000 lignes par version")
    return lines


def _protected(content: str, lines: list[str]) -> dict[tuple[str, str], list[int]]:
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    found: dict[tuple[str, str], list[int]] = defaultdict(list)
    for token in tokens:
        if token.map is None:
            continue
        start, end = token.map
        if token.type in {"fence", "code_block"}:
            found[("code_block", token.info + "\0" + token.content)].append(start + 1)
        elif token.type == "blockquote_open" and token.level == 0:
            found[("quotation", "".join(lines[start:end]))].append(start + 1)
        elif token.type == "inline":
            for child in token.children or []:
                if child.type == "code_inline":
                    found[("inline_code", child.content)].append(start + 1)
                elif child.type == "link_open":
                    found[("link_destination", str(child.attrGet("href") or ""))].append(start + 1)
                elif child.type == "image":
                    found[("image_destination", str(child.attrGet("src") or ""))].append(start + 1)
    return found


def revision_review(baseline: str, content: str) -> dict[str, Any]:
    """Compare two supplied sections; absence of signals never proves preservation."""
    before, after = _lines(baseline), _lines(content)
    old, new = _protected(baseline, before), _protected(content, after)
    signals: list[dict[str, Any]] = []
    count = 0
    for (category, value), locations in old.items():
        missing = len(locations) - len(new.get((category, value), []))
        if missing > 0:
            count += missing
            if len(signals) < MAX_SIGNALS:
                signals.append({
                    "rule": category + "_occurrences_reduced",
                    "baseline_first_line": locations[0],
                    "missing_occurrences": missing,
                })
    hunks: list[dict[str, Any]] = []
    hunk_count = 0
    for change, i1, i2, j1, j2 in SequenceMatcher(None, before, after).get_opcodes():
        if change == "equal":
            continue
        hunk_count += 1
        if len(hunks) < MAX_HUNKS:
            hunks.append({
                "change": change, "baseline_start": i1 + 1, "baseline_end_exclusive": i2 + 1,
                "candidate_start": j1 + 1, "candidate_end_exclusive": j2 + 1,
            })
    return {
        "assessment": "REVISION_SIGNALS_ONLY_INDEPENDENT_REVIEW_REQUIRED",
        "baseline_sha256": hashlib.sha256(baseline.encode()).hexdigest(),
        "candidate_sha256": hashlib.sha256(content.encode()).hexdigest(),
        "scope": "two_supplied_markdown_sections_only",
        "baseline_lines": len(before), "candidate_lines": len(after),
        "hunks": hunks, "hunk_count": hunk_count, "hunks_truncated": hunk_count > MAX_HUNKS,
        "preservation_signals": signals, "missing_occurrence_count": count,
        "signals_truncated": sum(row["missing_occurrences"] for row in signals) < count,
        "blocking_criteria": [{"id": item, "verdict": "NOT_EVALUATED"} for item in BLOCKERS],
        "manual_passes": [
            {"id": "language", "question": "Les mots et phrases gardent-ils le sens exact ?"},
            {"id": "paragraphs", "question": "Les transitions conservent-elles les conditions ?"},
            {"id": "sections", "question": "Les titres, preuves et prérequis sont-ils préservés ?"},
            {"id": "assembly", "question": "Les autres sections et supports ont-ils été revus ?"},
            {"id": "sources", "question": "Chaque constat repose-t-il sur une preuve contrôlée ?"},
        ],
        "editorial_score": None, "independence": "NOT_VERIFIED",
        "limitations": [
            "Les plages sont des indices de lignes, fin exclue ; les valeurs ne sont pas copiées.",
            "Une baisse d'occurrences peut être légitime ; le premier emplacement est indicatif.",
            "Le texte non fourni, les faits, les sources et le rendu restent à vérifier.",
        ],
    }
