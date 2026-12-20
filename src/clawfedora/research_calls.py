from __future__ import annotations

from typing import Any

from clawfedora.research_plan import validate_identifier, validate_source_link

_KINDS = {"query", "fetch"}
_OUTCOMES = ("DECLARED_SUCCEEDED", "DECLARED_FAILED")
UNSET_RESEARCH_CALLS = object()


def validate_research_calls(
    plan: dict[str, Any] | None,
    calls: Any,
    max_identifier_chars: int,
    max_research_calls: int,
) -> list[dict[str, str]] | None:
    if plan is None or "max_calls" not in plan:
        if calls is not UNSET_RESEARCH_CALLS:
            raise ValueError("recherche: journal d'appels sans budget")
        return None
    if calls is UNSET_RESEARCH_CALLS or not isinstance(calls, list):
        raise ValueError("recherche: journal d'appels invalide")
    if len(calls) > plan["max_calls"] or len(calls) > max_research_calls:
        raise ValueError("recherche: budget d'appels dépassé")
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for call in calls:
        if not isinstance(call, dict) or set(call) != {
            "call_id",
            "kind",
            "subquestion_id",
            "outcome",
        }:
            raise ValueError("recherche: appel invalide")
        call_id = validate_identifier(call["call_id"], max_identifier_chars)
        if call_id in seen:
            raise ValueError("recherche: identifiant d'appel dupliqué")
        seen.add(call_id)
        kind = call["kind"]
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ValueError("recherche: type d'appel invalide")
        outcome = call["outcome"]
        if not isinstance(outcome, str) or outcome not in _OUTCOMES:
            raise ValueError("recherche: résultat d'appel invalide")
        identifier = validate_source_link(call, plan)
        if identifier is None:
            raise ValueError("recherche: lien d'appel invalide")
        normalized.append({
            "call_id": call_id,
            "kind": kind,
            "subquestion_id": identifier,
            "outcome": outcome,
        })
    return normalized


def build_call_budget(
    plan: dict[str, Any],
    calls: list[dict[str, str]],
    coverage: dict[str, Any],
) -> dict[str, Any]:
    if coverage.get("status") == "INVALID":
        raise ValueError("recherche: couverture invalide pour le budget d'appels")
    used = len(calls)
    maximum = plan["max_calls"]
    exhausted = used >= maximum
    if coverage.get("status") == "RECEIPTS_COVERED":
        status = "RECEIPTS_COVERED"
    elif exhausted:
        status = "BUDGET_EXHAUSTED"
    else:
        status = "CALLS_REMAINING"
    return {
        "status": status,
        "calls_used": used,
        "max_calls": maximum,
        "budget_exhausted": exhausted,
        "queries_used": sum(call["kind"] == "query" for call in calls),
        "fetches_used": sum(call["kind"] == "fetch" for call in calls),
        "outcomes": {
            outcome: sum(call["outcome"] == outcome for call in calls)
            for outcome in _OUTCOMES
        },
        "web_fetch_verification": "NOT_RUN",
    }
