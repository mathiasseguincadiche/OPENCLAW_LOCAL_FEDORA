from __future__ import annotations

from collections.abc import Callable
from typing import Any

from clawfedora.research_plan import (
    canonical_source_url,
    validate_identifier,
    validate_source_link,
)

_HASH_MATCHED = "HASH_MATCHED_NOT_FETCH_VERIFIED"
_SOURCE_KINDS = {"primary", "secondary", "unclassified"}


def validate_assessment(
    source: dict[str, Any],
    plan: dict[str, Any] | None,
    max_identifier_chars: int,
) -> dict[str, str] | None:
    required = plan is not None and "required_independent_sources" in plan
    if not required:
        if "source_kind" in source or "independence_id" in source:
            raise ValueError("recherche: évaluation de source sans seuil d'indépendance")
        return None
    if "source_kind" not in source or "independence_id" not in source:
        raise ValueError("recherche: source_kind et independence_id requis")
    kind = source["source_kind"]
    if not isinstance(kind, str) or kind not in _SOURCE_KINDS:
        raise ValueError("recherche: source_kind invalide")
    return {
        "source_kind": kind,
        "independence_id": validate_identifier(
            source["independence_id"],
            max_identifier_chars,
        ),
    }


def build_independence(
    plan: dict[str, Any],
    sources: list[Any],
    status_for: Callable[[dict[str, Any]], str],
    max_identifier_chars: int,
) -> dict[str, Any] | None:
    if "required_independent_sources" not in plan:
        return None
    if len(sources) > plan["max_receipts"]:
        raise ValueError("recherche: budget de reçus dépassé")
    required = plan["required_independent_sources"]
    groups: dict[str, set[str]] = {
        item["id"]: set() for item in plan["subquestions"]
    }
    declarations: dict[str, tuple[str, str]] = {}
    invalid = False
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("recherche: source invalide")
        identifier = validate_source_link(source, plan)
        if identifier is None:
            raise ValueError("recherche: lien de source invalide")
        assessment = validate_assessment(source, plan, max_identifier_chars)
        if assessment is None:
            raise ValueError("recherche: évaluation de source absente")
        url = source.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError("recherche: URL d'indépendance invalide")
        declaration = (assessment["independence_id"], assessment["source_kind"])
        normalized_url = canonical_source_url(url)
        if normalized_url in declarations and declarations[normalized_url] != declaration:
            raise ValueError("recherche: URL associée à des déclarations divergentes")
        declarations[normalized_url] = declaration
        status = status_for(source)
        invalid = invalid or status == "INVALID"
        if status == _HASH_MATCHED and assessment["source_kind"] == "primary":
            groups[identifier].add(assessment["independence_id"])
    rows: list[dict[str, Any]] = []
    satisfied = True
    for item in plan["subquestions"]:
        identifier = item["id"]
        independent_ids = sorted(groups[identifier])
        row_satisfied = len(independent_ids) >= required
        satisfied = satisfied and row_satisfied
        rows.append({
            "subquestion_id": identifier,
            "declared_primary_independent_ids": independent_ids,
            "satisfied": row_satisfied,
        })
    if invalid:
        status = "INVALID"
    elif satisfied:
        status = "DECLARED_SATISFIED"
    else:
        status = "DECLARED_INSUFFICIENT"
    return {
        "status": status,
        "required_independent_sources": required,
        "subquestions": rows,
        "web_fetch_verification": "NOT_RUN",
    }
