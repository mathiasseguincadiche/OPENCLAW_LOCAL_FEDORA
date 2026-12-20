from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlsplit

from clawfedora.knowledge import _citation_status, _deduplicate_sources, _validated_source
from clawfedora.research_calls import build_call_budget, validate_research_calls
from clawfedora.research_contradictions import build_contradictions
from clawfedora.research_independence import build_independence
from clawfedora.research_plan import (
    build_coverage,
    validate_identifier,
    validate_plan,
    validate_source_link,
)

_KINDS = {"query", "fetch"}
_STATUSES = {"success", "error", "redirect"}
_COMMON = {"call_id", "kind", "subquestion_id", "status"}
_DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def _synthetic_url(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 2048:
        raise ValueError("recherche: destination synthétique invalide")
    raw = value.strip()
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("recherche: destination synthétique invalide") from exc
    if (
        parsed.scheme != "https"
        or not hostname
        or not hostname.endswith(".test")
        or parsed.netloc.casefold() != hostname.casefold()
        or port is not None
        or len(hostname) > 253
        or any(not _DNS_LABEL.fullmatch(label) for label in hostname.split("."))
        or any(ord(char) < 32 or ord(char) == 127 for char in raw)
    ):
        raise ValueError("recherche: destination synthétique invalide")
    return raw


def _location(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 2048:
        raise ValueError("recherche: redirection synthétique invalide")
    raw = value.strip()
    if any(ord(char) < 32 or ord(char) == 127 for char in raw):
        raise ValueError("recherche: redirection synthétique invalide")
    return raw


def _prepare_step(
    value: Any,
    plan: dict[str, Any],
    policy: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if not isinstance(value, dict):
        raise ValueError("recherche: étape synthétique invalide")
    kind = value.get("kind")
    status = value.get("status")
    if kind not in _KINDS or status not in _STATUSES:
        raise ValueError("recherche: étape synthétique invalide")
    keys = set(value)
    if kind == "query":
        required = set(_COMMON)
        allowed = set(_COMMON)
        if status == "redirect":
            required.add("location")
            allowed.add("location")
    elif status == "success":
        required = _COMMON | {"url", "passage", "accessed_at"}
        allowed = required | {
            "version",
            "section",
            "source_kind",
            "independence_id",
            "claim_id",
            "claim_stance",
        }
    elif status == "error":
        required = _COMMON | {"url"}
        allowed = set(required)
    else:
        required = _COMMON | {"url", "location"}
        allowed = set(required)
    if not required <= keys or keys - allowed:
        raise ValueError("recherche: champs d'étape synthétique invalides")
    max_identifier_chars = int(policy["research"]["max_subquestion_id_chars"])
    identifier = validate_source_link(value, plan)
    if identifier is None:
        raise ValueError("recherche: lien d'étape invalide")
    step: dict[str, Any] = {
        "call_id": validate_identifier(value["call_id"], max_identifier_chars),
        "kind": kind,
        "subquestion_id": identifier,
        "status": status,
    }
    if "url" in value:
        step["url"] = _synthetic_url(value["url"])
    if "location" in value:
        step["location"] = _location(value["location"])
    if kind != "fetch" or status != "success":
        return step, None
    passage = value["passage"]
    if not isinstance(passage, str):
        raise ValueError("recherche: passage synthétique invalide")
    try:
        digest = hashlib.sha256(passage.encode("utf-8")).hexdigest()
    except UnicodeEncodeError as exc:
        raise ValueError("recherche: passage synthétique UTF-8 invalide") from exc
    raw_source = {
        "url": step["url"],
        "accessed_at": value["accessed_at"],
        "subquestion_id": identifier,
        "passage": passage,
        "passage_sha256": digest,
    }
    for key in (
        "version",
        "section",
        "source_kind",
        "independence_id",
        "claim_id",
        "claim_stance",
    ):
        if key in value:
            raw_source[key] = value[key]
    source = _validated_source(
        raw_source,
        int(policy["notes"]["max_passage_chars"]),
        plan,
        max_identifier_chars,
    )
    source.pop("citation_status", None)
    source["url"] = _synthetic_url(source["url"])
    return step, source


def _prepare_scenario(
    scenario: Any,
    policy: dict[str, Any],
) -> tuple[str, dict[str, Any], list[tuple[dict[str, Any], dict[str, Any] | None]]]:
    if not isinstance(scenario, dict) or set(scenario) != {
        "scenario_id",
        "research_plan",
        "steps",
    }:
        raise ValueError("recherche: scénario synthétique invalide")
    max_identifier_chars = int(policy["research"]["max_subquestion_id_chars"])
    scenario_id = validate_identifier(scenario["scenario_id"], max_identifier_chars)
    plan = validate_plan(
        scenario["research_plan"],
        policy["research"],
        int(policy["notes"]["max_sources"]),
    )
    if "max_calls" not in plan:
        raise ValueError("recherche: max_calls requis pour le scénario synthétique")
    raw_steps = scenario["steps"]
    max_steps = int(policy["research"]["max_research_calls"])
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= max_steps:
        raise ValueError("recherche: nombre d'étapes synthétiques invalide")
    prepared: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    seen: set[str] = set()
    for raw_step in raw_steps:
        step, source = _prepare_step(raw_step, plan, policy)
        call_id = step["call_id"]
        if call_id in seen:
            raise ValueError("recherche: identifiant d'appel dupliqué")
        seen.add(call_id)
        prepared.append((step, source))
    return scenario_id, plan, prepared


def _stop_satisfied(
    plan: dict[str, Any],
    sources: list[dict[str, Any]],
    max_identifier_chars: int,
) -> bool:
    coverage = build_coverage(plan, sources, _citation_status)
    if coverage["status"] != "RECEIPTS_COVERED":
        return False
    if "required_independent_sources" not in plan:
        return True
    independence = build_independence(
        plan,
        sources,
        _citation_status,
        max_identifier_chars,
    )
    if independence is None:
        raise ValueError("recherche: indépendance synthétique absente")
    if independence["status"] == "INVALID":
        raise ValueError("recherche: indépendance synthétique invalide")
    if independence["status"] != "DECLARED_SATISFIED":
        return False
    return plan.get("contradiction_review") is not True


def run_synthetic_scenario(
    scenario: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    scenario_id, plan, prepared = _prepare_scenario(scenario, policy)
    max_identifier_chars = int(policy["research"]["max_subquestion_id_chars"])
    sources: list[dict[str, Any]] = []
    calls: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    stop_reason = "CALLS_REMAINING"
    skipped = 0
    for index, (step, source) in enumerate(prepared):
        if len(calls) >= plan["max_calls"]:
            stop_reason = "BUDGET_EXHAUSTED"
            skipped = len(prepared) - index
            break
        candidate = sources
        if source is not None:
            candidate = _deduplicate_sources([*sources, source])
            if len(candidate) > plan["max_receipts"]:
                stop_reason = "RECEIPT_BUDGET_EXHAUSTED"
                skipped = len(prepared) - index
                break
        calls.append({
            "call_id": step["call_id"],
            "kind": step["kind"],
            "subquestion_id": step["subquestion_id"],
            "outcome": (
                "DECLARED_SUCCEEDED"
                if step["status"] == "success"
                else "DECLARED_FAILED"
            ),
        })
        if step["status"] == "redirect":
            errors.append({
                "call_id": step["call_id"],
                "subquestion_id": step["subquestion_id"],
                "code": "REDIRECT_REFUSED",
            })
            stop_reason = "REDIRECT_REFUSED"
            skipped = len(prepared) - index - 1
            break
        if step["status"] == "error":
            errors.append({
                "call_id": step["call_id"],
                "subquestion_id": step["subquestion_id"],
                "code": "SYNTHETIC_CALL_FAILED",
            })
        if source is not None:
            sources = candidate
            if _stop_satisfied(plan, sources, max_identifier_chars):
                stop_reason = "RECEIPTS_COVERED"
                skipped = len(prepared) - index - 1
                break
    else:
        stop_reason = (
            "BUDGET_EXHAUSTED"
            if len(calls) >= plan["max_calls"]
            else "STEPS_EXHAUSTED"
        )
    normalized_calls = validate_research_calls(
        plan,
        calls,
        max_identifier_chars,
        int(policy["research"]["max_research_calls"]),
    )
    if normalized_calls is None:
        raise ValueError("recherche: journal synthétique absent")
    coverage = build_coverage(plan, sources, _citation_status)
    result: dict[str, Any] = {
        "scenario_id": scenario_id,
        "synthetic": True,
        "network_execution": "NOT_RUN",
        "content_handling": "UNTRUSTED_DATA_ONLY",
        "stop_reason": stop_reason,
        "steps_executed": len(normalized_calls),
        "steps_skipped": skipped,
        "errors": errors,
        "research_plan": plan,
        "sources": sources,
        "research_calls": normalized_calls,
        "research_coverage": coverage,
        "research_call_budget": build_call_budget(plan, normalized_calls, coverage),
    }
    independence = build_independence(
        plan,
        sources,
        _citation_status,
        max_identifier_chars,
    )
    if independence is not None:
        result["research_independence"] = independence
    contradictions = build_contradictions(
        plan,
        sources,
        _citation_status,
        max_identifier_chars,
    )
    if contradictions is not None:
        result["research_contradictions"] = contradictions
    return result


def summarize_synthetic_result(result: dict[str, Any]) -> dict[str, Any]:
    coverage = result["research_coverage"]
    call_budget = result["research_call_budget"]
    return {
        "scenario_id": result["scenario_id"],
        "synthetic": result["synthetic"],
        "network_execution": result["network_execution"],
        "content_handling": result["content_handling"],
        "stop_reason": result["stop_reason"],
        "steps_executed": result["steps_executed"],
        "steps_skipped": result["steps_skipped"],
        "error_codes": [error["code"] for error in result["errors"]],
        "coverage_status": coverage["status"],
        "receipts_used": coverage["receipts_used"],
        "independence_status": result.get("research_independence", {}).get("status", "ABSENT"),
        "contradictions_status": result.get("research_contradictions", {}).get("status", "ABSENT"),
        "call_status": call_budget["status"],
        "calls_used": call_budget["calls_used"],
        "budget_exhausted": call_budget["budget_exhausted"],
    }
