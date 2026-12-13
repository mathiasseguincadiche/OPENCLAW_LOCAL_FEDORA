"""F03a: private, source-bound grammar review exchange; no engine invocation or rewrite."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

from clawfedora.document_language import AMBIGUOUS
from clawfedora.drawio_catalog_cache import _read
from clawfedora.editorial_acceptance import _private
from clawfedora.structured_response import parse_response

MAX_SOURCE = 12_000
MAX_SEGMENTS = 48
MAX_MATCHES = 120
MAX_RESULT = 100_000
RULE = re.compile(r"[A-Za-z0-9_.-]{1,100}")
# Prefer exclusion over trying to reconstruct prose from technical markup.
TECHNICAL = re.compile(
    r"[\d|{}\[\]*_~#&%+\\]|\b[A-Z]{2,}\b|\b[a-z]+[A-Z][A-Za-z]*\b|"
    r"\b(?:sudo|systemctl|systemd|kubectl|curl|wget|dnf|chmod|chown|"
    r"git|podman|docker|bash|ssh|openssl|postgresql|opentofu)\b",
)
TECH_WORDS = frozenset({
    "sudo", "systemctl", "systemd", "kubectl", "curl", "wget", "dnf", "chmod",
    "chown", "git", "podman", "docker", "bash", "ssh", "openssl", "postgresql", "opentofu",
})


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def prepare(content: str, protected: list[str]) -> dict[str, Any]:
    """Only exact, unmarked top-level prose; preserve source line ranges and segment bytes."""
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_SOURCE:
        raise ValueError("section limitée à 12000 octets")
    if len(protected) > 64 or any(
        not isinstance(term, str) or not 1 <= len(term) <= 80
        or not term.isprintable() or term != term.strip() for term in protected
    ):
        raise ValueError("glossaire protégé invalide")
    terms = sorted(set(term.casefold() for term in protected))
    lines = re.split(r"\r\n|\r|\n", content)
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    segments: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for index, token in enumerate(tokens):
        if token.type != "paragraph_open" or token.level != 0 or token.map is None:
            continue
        start, end = token.map
        text = "\n".join(lines[start:end])
        children = tokens[index + 1].children or []
        literal = "".join(
            child.content if child.type == "text" else "\n"
            for child in children
        )
        reason = None
        if (
            any(child.type not in {"text", "softbreak"} for child in children)
            or literal != text or not text.strip()
            or any(not c.isprintable() and c != "\n" for c in text)
        ):
            reason = "MARKUP_OR_NON_LITERAL"
        elif (
            AMBIGUOUS.search(text) or TECHNICAL.search(text)
            or TECH_WORDS.intersection(re.findall(r"[^\W_]+", text.casefold()))
            or any(term in text.casefold() for term in terms)
        ):
            reason = "TECHNICAL_OR_PROTECTED"
        elif len(segments) >= MAX_SEGMENTS:
            reason = "SEGMENT_BUDGET"
        if reason is not None:
            skipped.append({"start_line": start + 1, "end_line": end, "reason": reason})
            continue
        segments.append({
            "id": f"p{start + 1}", "start_line": start + 1, "end_line": end,
            "sha256": _sha(text.encode()), "text": text,
        })
    return {
        "schema": 1, "assessment": "PROSE_PREPARED_ENGINE_NOT_RUN",
        "source_sha256": _sha(content.encode()), "protected_terms": terms,
        "segments": segments, "skipped_paragraphs": skipped,
        "excluded_nonparagraph_blocks": True, "manual_privacy_review_required": True,
        "engine_executed": False, "automatic_rewrite": False,
    }


def _utf16_positions(text: str) -> dict[int, int]:
    """Map UTF-16 code-unit boundaries to Unicode scalar offsets; reject split surrogates."""
    offsets = {0: 0}
    units = 0
    for index, char in enumerate(text, 1):
        units += 2 if ord(char) > 0xFFFF else 1
        offsets[units] = index
    return offsets


def review(content: str, plan: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Validate normalized, operator-supplied suggestions; never apply them."""
    if plan != prepare(content, plan["protected_terms"]):
        raise ValueError("plan ou source modifié")
    if (
        set(result) != {"schema", "plan_sha256", "engine", "segments"}
        or result["schema"] != 1 or result["plan_sha256"] != _sha(_json(plan))
        or not isinstance(result["engine"], str) or not RULE.fullmatch(result["engine"])
        or not isinstance(result["segments"], list)
        or len(result["segments"]) != len(plan["segments"])
    ):
        raise ValueError("rapport linguistique divergent ou incomplet")
    expected = {segment["id"]: segment for segment in plan["segments"]}
    seen: set[str] = set()
    suggestions: list[dict[str, Any]] = []
    for row in result["segments"]:
        if not isinstance(row, dict) or set(row) != {"id", "sha256", "matches"}:
            raise ValueError("segment de résultat invalide")
        identifier = row["id"]
        segment = expected.get(identifier)
        if (
            segment is None or identifier in seen or row["sha256"] != segment["sha256"]
            or not isinstance(row["matches"], list)
            or len(suggestions) + len(row["matches"]) > MAX_MATCHES
        ):
            raise ValueError("segment divergent, répété ou hors budget")
        seen.add(identifier)
        offsets = _utf16_positions(segment["text"])
        for match in row["matches"]:
            if not isinstance(match, dict) or set(match) != {
                "offset", "length", "rule", "replacements",
            }:
                raise ValueError("signal linguistique invalide")
            start, length = match["offset"], match["length"]
            if (
                type(start) is not int or type(length) is not int or length < 0
                or start not in offsets or start + length not in offsets
                or not isinstance(match["rule"], str) or not RULE.fullmatch(match["rule"])
            ):
                raise ValueError("plage UTF-16 ou règle invalide")
            replacements = match["replacements"]
            if (
                not isinstance(replacements, list) or len(replacements) > 5
                or any(not isinstance(value, str) or len(value) > 160
                       or (value and not value.isprintable()) for value in replacements)
            ):
                raise ValueError("propositions hors contrat")
            lo, hi = offsets[start], offsets[start + length]
            suggestions.append({
                "segment_id": identifier, "start_line": segment["start_line"],
                "end_line": segment["end_line"], "start_offset": lo, "end_offset": hi,
                "rule": match["rule"], "replacements": replacements,
                "verdict": "NOT_EVALUATED",
            })
    return {
        "assessment": "GRAMMAR_SUGGESTIONS_IMPORTED_NOT_QUALIFIED",
        "source_sha256": plan["source_sha256"], "plan_sha256": result["plan_sha256"],
        "declared_engine": result["engine"], "engine_execution_attested": False,
        "result_sha256": _sha(_json(result)), "segments_reviewed": len(seen),
        "suggestion_count": len(suggestions), "suggestions": suggestions,
        "automatic_rewrite": False, "editorial_score": None, "publication": "NOT_AUTHORIZED",
    }


def _private_read(path: Path, limit: int) -> bytes:
    _private(path)
    return _read(path, limit)


def _write(path: Path, value: dict[str, Any]) -> None:
    raw = _json(value)
    if len(raw) > MAX_RESULT:
        raise ValueError("rapport trop volumineux")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
    except OSError:
        path.unlink()
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "review"))
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    folder = args.folder.absolute()
    try:
        _private(folder, directory=True)
        if any((path / ".git").exists() for path in (folder, *folder.parents)):
            raise ValueError("dossier privé hors Git requis")
        content = _private_read(folder / "source.md", MAX_SOURCE).decode()
        settings = parse_response(_private_read(folder / "settings.json", 10_000).decode(),
                                  {"type": "object"})
        if set(settings) != {"protected_terms"} or not isinstance(settings["protected_terms"], list):
            raise ValueError("glossaire requis")
        plan = prepare(content, settings["protected_terms"])
        if args.operation == "prepare":
            _write(folder / "plan.json", plan)
            print("GRAMMAR_PREPARED_ENGINE_NOT_RUN")
        else:
            stored = parse_response(_private_read(folder / "plan.json", MAX_RESULT).decode(),
                                    {"type": "object"})
            if plan != stored:
                raise ValueError("plan divergent de la source ou du glossaire")
            result = parse_response(_private_read(folder / "result.json", MAX_RESULT).decode(),
                                    {"type": "object"})
            _write(folder / "review.json", review(content, stored, result))
            print("GRAMMAR_REVIEW_IMPORTED_NOT_QUALIFIED")
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        print(f"GRAMMAR_REVIEW_REFUSE: {type(exc).__name__}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
