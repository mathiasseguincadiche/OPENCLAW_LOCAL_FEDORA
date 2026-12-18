"""R09: compare declared section facts, vocabulary and prerequisites, not prose semantics."""
from __future__ import annotations

import hashlib
import re
from typing import Any

from clawfedora import document_limits

KEY = re.compile(r"[a-z][a-z0-9_-]{0,39}")
DIGEST = re.compile(r"[0-9a-f]{64}")
MAX_SECTIONS = document_limits.CONTINUITY_SECTIONS
MAX_KEYS = document_limits.CONTINUITY_KEYS
MAX_SIGNALS = document_limits.CONTINUITY_SIGNALS


def _key(value: Any) -> str:
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise ValueError("identifiant de continuité invalide")
    return value


def _values(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or len(value) > MAX_KEYS:
        raise ValueError("registre de continuité hors budget")
    result: dict[str, str] = {}
    for key, text in value.items():
        name = _key(key)
        if (
            not isinstance(text, str) or not 1 <= len(text) <= 160
            or not text.isprintable() or text != text.strip()
        ):
            raise ValueError("valeur de continuité invalide")
        result[name] = text
    return result


def continuity_review(content: str, manifest: Any) -> dict[str, Any]:
    """Only one chunk's bytes can be checked; all declarations need human source review."""
    if not isinstance(manifest, dict) or set(manifest) != {
        "facts", "terms", "sections", "reviewed_section",
    }:
        raise ValueError("manifeste de continuité invalide")
    facts, terms = _values(manifest["facts"]), _values(manifest["terms"])
    current = _key(manifest["reviewed_section"])
    sections = manifest["sections"]
    if not isinstance(sections, list) or not 1 <= len(sections) <= MAX_SECTIONS:
        raise ValueError("1 à 16 sections de continuité requises")
    signals: list[dict[str, str]] = []
    count = 0

    def add(rule: str, section: str, key: str) -> None:
        nonlocal count
        count += 1
        if len(signals) < MAX_SIGNALS:
            signals.append({"rule": rule, "section": section, "key": key})

    seen: set[str] = set()
    actual_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    declarations: list[dict[str, Any]] = []
    for section in sections:
        if not isinstance(section, dict) or set(section) != {
            "id", "sha256", "depends_on", "facts", "terms",
        }:
            raise ValueError("section de continuité invalide")
        identifier = _key(section["id"])
        digest = section["sha256"]
        if identifier in seen or not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise ValueError("section dupliquée ou empreinte invalide")
        if identifier == current and digest != actual_digest:
            raise ValueError("section relue différente des octets déclarés")
        dependencies = section["depends_on"]
        if not isinstance(dependencies, list) or len(dependencies) > MAX_SECTIONS:
            raise ValueError("dépendances de section invalides")
        checked = [_key(value) for value in dependencies]
        if len(set(checked)) != len(checked):
            raise ValueError("dépendance dupliquée")
        for dependency in checked:
            if dependency not in seen:
                add("prerequisite_not_preceding", identifier, dependency)
        for label, registry in (("fact", facts), ("term", terms)):
            declared = _values(section[label + "s"])
            for key, value in declared.items():
                if key not in registry:
                    add(label + "_not_in_registry", identifier, key)
                elif value != registry[key]:
                    add(label + "_differs_from_registry", identifier, key)
        declarations.append({
            "id": identifier,
            "content_state": "HASH_MATCHED" if identifier == current else "NOT_READ",
        })
        seen.add(identifier)
    if current not in seen:
        raise ValueError("section relue absente du manifeste")
    return {
        "assessment": "DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT",
        "reviewed_section": current, "sections": declarations,
        "signals": signals, "signal_count": count, "truncated": count > MAX_SIGNALS,
        "manual_review": [
            "Comparer chaque déclaration aux passages réels et aux sources.",
            "Relire les transitions, répétitions, références croisées et limites.",
            "Vérifier que les sections indispensables et les preuves sont conservées.",
        ],
    }
