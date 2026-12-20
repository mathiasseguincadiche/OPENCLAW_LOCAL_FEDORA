from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_HASH_MATCHED = "HASH_MATCHED_NOT_FETCH_VERIFIED"


def _text(value: Any, label: str, max_chars: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_chars:
        raise ValueError(f"recherche: {label} invalide")
    normalized = value.strip()
    try:
        normalized.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"recherche: {label} UTF-8 invalide") from exc
    return normalized


def validate_identifier(value: Any, max_chars: int) -> str:
    if not isinstance(value, str):
        raise ValueError("recherche: identifiant de sous-question invalide")
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > max_chars
        or not _IDENTIFIER.fullmatch(normalized)
    ):
        raise ValueError("recherche: identifiant de sous-question invalide")
    return normalized


def canonical_source_url(value: str) -> str:
    raw = value.strip()
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("recherche: URL canonique invalide") from exc
    scheme = parsed.scheme.lower()
    if (
        scheme not in {"http", "https"}
        or not hostname
        or parsed.username
        or parsed.password
        or port == 0
        or any(char.isspace() for char in hostname)
        or any(ord(char) < 32 or ord(char) == 127 for char in raw)
    ):
        raise ValueError("recherche: URL canonique invalide")
    host = hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    default_port = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    netloc = host if port is None or default_port else f"{host}:{port}"
    return urlunsplit((scheme, netloc, parsed.path or "/", parsed.query, ""))


def validate_plan(
    value: Any,
    policy: dict[str, Any],
    max_receipts: int,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("recherche: plan invalide")
    keys = set(value)
    required_keys = {"question", "subquestions", "max_receipts"}
    optional_keys = {"required_independent_sources", "contradiction_review", "max_calls"}
    if not required_keys <= keys or keys - required_keys - optional_keys:
        raise ValueError("recherche: plan invalide")
    question = _text(
        value["question"],
        "question",
        int(policy["max_question_chars"]),
    )
    raw_subquestions = value["subquestions"]
    max_subquestions = int(policy["max_subquestions"])
    if not isinstance(raw_subquestions, list) or not 1 <= len(raw_subquestions) <= max_subquestions:
        raise ValueError("recherche: nombre de sous-questions invalide")
    subquestions: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_subquestions:
        if not isinstance(item, dict) or set(item) != {"id", "question"}:
            raise ValueError("recherche: sous-question invalide")
        identifier = validate_identifier(item["id"], int(policy["max_subquestion_id_chars"]))
        if identifier in seen:
            raise ValueError("recherche: identifiant de sous-question dupliqué")
        seen.add(identifier)
        subquestions.append({
            "id": identifier,
            "question": _text(
                item["question"],
                "sous-question",
                int(policy["max_question_chars"]),
            ),
        })
    budget = value["max_receipts"]
    if type(budget) is not int or not 1 <= budget <= max_receipts:
        raise ValueError("recherche: budget de reçus invalide")
    normalized = {
        "question": question,
        "subquestions": subquestions,
        "max_receipts": budget,
    }
    if "required_independent_sources" in value:
        independence = value["required_independent_sources"]
        if type(independence) is not int or not 1 <= independence <= budget:
            raise ValueError("recherche: seuil d'indépendance invalide")
        normalized["required_independent_sources"] = independence
    if "contradiction_review" in value:
        if value["contradiction_review"] is not True:
            raise ValueError("recherche: revue de contradictions invalide")
        if "required_independent_sources" not in normalized:
            raise ValueError("recherche: revue de contradictions sans seuil d'indépendance")
        normalized["contradiction_review"] = True
    if "max_calls" in value:
        calls = value["max_calls"]
        if type(calls) is not int or not 1 <= calls <= int(policy["max_research_calls"]):
            raise ValueError("recherche: budget d'appels invalide")
        normalized["max_calls"] = calls
    return normalized


def validate_source_link(
    source: dict[str, Any],
    plan: dict[str, Any] | None,
) -> str | None:
    if plan is None:
        if "subquestion_id" in source:
            raise ValueError("recherche: subquestion_id exige un plan")
        return None
    if "subquestion_id" not in source or not isinstance(source["subquestion_id"], str):
        raise ValueError("recherche: subquestion_id requis pour chaque source")
    identifier = source["subquestion_id"].strip()
    if identifier not in {item["id"] for item in plan["subquestions"]}:
        raise ValueError("recherche: sous-question inconnue")
    return identifier


def build_coverage(
    plan: dict[str, Any],
    sources: list[Any],
    status_for: Callable[[dict[str, Any]], str],
) -> dict[str, Any]:
    if len(sources) > plan["max_receipts"]:
        raise ValueError("recherche: budget de reçus dépassé")
    linked: dict[str, list[dict[str, Any]]] = {
        item["id"]: [] for item in plan["subquestions"]
    }
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("recherche: source invalide")
        identifier = validate_source_link(source, plan)
        if identifier is None:
            raise ValueError("recherche: lien de source invalide")
        linked[identifier].append(source)
    covered: list[str] = []
    missing: list[str] = []
    unverified: list[str] = []
    invalid = False
    for item in plan["subquestions"]:
        identifier = item["id"]
        receipts = linked[identifier]
        statuses = [status_for(source) for source in receipts]
        invalid = invalid or any(status == "INVALID" for status in statuses)
        if not receipts:
            missing.append(identifier)
        elif any(status == _HASH_MATCHED for status in statuses):
            covered.append(identifier)
        else:
            unverified.append(identifier)
    if invalid:
        status = "INVALID"
    elif not missing and not unverified:
        status = "RECEIPTS_COVERED"
    elif len(sources) >= plan["max_receipts"]:
        status = "BUDGET_EXHAUSTED"
    else:
        status = "INCOMPLETE"
    return {
        "status": status,
        "covered_subquestion_ids": covered,
        "missing_subquestion_ids": missing,
        "unverified_subquestion_ids": unverified,
        "receipts_used": len(sources),
        "max_receipts": plan["max_receipts"],
        "web_fetch_verification": "NOT_RUN",
    }
