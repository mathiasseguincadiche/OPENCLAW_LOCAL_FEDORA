from __future__ import annotations

from collections.abc import Callable
from typing import Any

from clawfedora.research_independence import validate_assessment
from clawfedora.research_plan import (
    canonical_source_url,
    validate_identifier,
    validate_source_link,
)

_HASH_MATCHED = "HASH_MATCHED_NOT_FETCH_VERIFIED"
_STANCES = {"supports", "contradicts"}


def validate_contradiction(
    source: dict[str, Any],
    plan: dict[str, Any] | None,
    max_identifier_chars: int,
) -> dict[str, str] | None:
    required = plan is not None and plan.get("contradiction_review") is True
    if not required:
        if "claim_id" in source or "claim_stance" in source:
            raise ValueError("recherche: déclaration de claim sans revue de contradictions")
        return None
    if "claim_id" not in source or "claim_stance" not in source:
        raise ValueError("recherche: claim_id et claim_stance requis")
    stance = source["claim_stance"]
    if not isinstance(stance, str) or stance not in _STANCES:
        raise ValueError("recherche: claim_stance invalide")
    return {
        "claim_id": validate_identifier(
            source["claim_id"],
            max_identifier_chars,
        ),
        "claim_stance": stance,
    }


def _invalid_result() -> dict[str, Any]:
    return {
        "status": "INVALID",
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }


def build_contradictions(
    plan: dict[str, Any],
    sources: list[Any],
    status_for: Callable[[dict[str, Any]], str],
    max_identifier_chars: int,
) -> dict[str, Any] | None:
    if plan.get("contradiction_review") is not True:
        return None
    if len(sources) > plan["max_receipts"]:
        raise ValueError("recherche: budget de reçus dépassé")
    claims: dict[str, dict[str, dict[str, set[str]]]] = {
        item["id"]: {} for item in plan["subquestions"]
    }
    url_declarations: dict[tuple[str, str], str] = {}
    group_declarations: dict[tuple[str, str], str] = {}
    claim_subquestions: dict[str, str] = {}
    invalid = False
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("recherche: source invalide")
        identifier = validate_source_link(source, plan)
        if identifier is None:
            raise ValueError("recherche: lien de source invalide")
        assessment = validate_assessment(source, plan, max_identifier_chars)
        contradiction = validate_contradiction(source, plan, max_identifier_chars)
        if assessment is None or contradiction is None:
            raise ValueError("recherche: déclaration de contradiction absente")
        url = source.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError("recherche: URL de contradiction invalide")
        claim_id = contradiction["claim_id"]
        if claim_subquestions.setdefault(claim_id, identifier) != identifier:
            raise ValueError("recherche: claim associé à des sous-questions divergentes")
        stance = contradiction["claim_stance"]
        independence_id = assessment["independence_id"]
        normalized_url = canonical_source_url(url)
        url_key = (normalized_url, claim_id)
        if url_declarations.setdefault(url_key, stance) != stance:
            raise ValueError("recherche: URL associée à des positions divergentes")
        group_key = (claim_id, independence_id)
        if group_declarations.setdefault(group_key, stance) != stance:
            raise ValueError("recherche: groupe associé à des positions divergentes")
        sides = claims[identifier].setdefault(
            claim_id,
            {"supports": set(), "contradicts": set()},
        )
        status = status_for(source)
        invalid = invalid or status == "INVALID"
        if status == _HASH_MATCHED and assessment["source_kind"] == "primary":
            sides[stance].add(independence_id)
    rows: list[dict[str, Any]] = []
    contested = False
    for item in plan["subquestions"]:
        identifier = item["id"]
        claim_rows: list[dict[str, Any]] = []
        for claim_id in sorted(claims[identifier]):
            sides = claims[identifier][claim_id]
            supporting = sorted(sides["supports"])
            contradicting = sorted(sides["contradicts"])
            if supporting and contradicting:
                claim_status = "DECLARED_CONTESTED"
                contested = True
            elif supporting or contradicting:
                claim_status = "DECLARED_ONE_SIDED"
            else:
                claim_status = "DECLARED_UNVERIFIED"
            claim_rows.append({
                "claim_id": claim_id,
                "status": claim_status,
                "supporting_independent_ids": supporting,
                "contradicting_independent_ids": contradicting,
            })
        rows.append({"subquestion_id": identifier, "claims": claim_rows})
    if invalid:
        return _invalid_result()
    return {
        "status": (
            "DECLARED_CONTRADICTION_PRESENT"
            if contested
            else "DECLARED_CONTRADICTION_NOT_ESTABLISHED"
        ),
        "subquestions": rows,
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }
