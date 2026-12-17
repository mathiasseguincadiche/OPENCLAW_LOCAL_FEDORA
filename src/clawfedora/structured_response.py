"""Explicit response contracts and the strict reading of a model's structured answer.

Each caller builds its contract from approved program data (expected outputs, criteria,
editorial profile), never from the wording of the prompt. A structured answer is either
valid as written or refused: no second model call ever repairs or completes it. The only
normalization removes one recognised Markdown fence around an otherwise complete object.
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_RESPONSE_CHARS = 1_000_000
# Explicit nesting bound for model answers, checked before decoding so the refusal never
# depends on the interpreter's recursion limit. Production contracts need depth 4; the
# free-form audit findings get ample room.
MAX_RESPONSE_DEPTH = 32
_TYPES = {"object", "array", "string", "boolean"}
# One whole-answer fence, ```json or bare ```, with nothing before or after it.
_FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*)\n```", re.DOTALL)


def _criterion(properties: dict[str, Any]) -> dict[str, Any]:
    # Every declared property is required: the feedback criterion has no reference,
    # the audit criterion must name what it examined, even for a failed criterion.
    return {
        "type": "object",
        "required": list(properties),
        "additionalProperties": False,
        "properties": properties,
    }


def task_schema(expected_outputs: list[str]) -> dict[str, Any]:
    """Production and revision: exactly the approved output paths, plus a summary."""
    if (
        not isinstance(expected_outputs, list) or not expected_outputs
        or any(not isinstance(path, str) or not path.strip() for path in expected_outputs)
        or len(set(expected_outputs)) != len(expected_outputs)
    ):
        raise ValueError("contrat de tâche : chemins attendus uniques requis")
    return {
        "type": "object",
        "required": ["files", "summary"],
        "additionalProperties": False,
        "properties": {
            "files": {
                "type": "object",
                "required": list(expected_outputs),
                "additionalProperties": False,
                "properties": {
                    path: {"type": "string", "minLength": 1, "maxLength": 256000}
                    for path in expected_outputs
                },
            },
            "summary": {"type": "string", "minLength": 1, "maxLength": 4000},
        },
    }


def feedback_schema(criteria_count: int) -> dict[str, Any]:
    """Learning feedback: one judged entry per approved acceptance criterion."""
    if isinstance(criteria_count, bool) or not isinstance(criteria_count, int) or criteria_count < 1:
        raise ValueError("contrat pédagogique : au moins un critère requis")
    return {
        "type": "object",
        "required": ["verdict", "feedback", "next_action", "criteria"],
        "additionalProperties": False,
        "properties": {
            "verdict": {"type": "string", "enum": ["PASS", "REVISE"]},
            "feedback": {"type": "string", "minLength": 1, "maxLength": 2000},
            "next_action": {"type": "string", "minLength": 1, "maxLength": 500},
            "criteria": {
                "type": "array",
                "minItems": criteria_count,
                "maxItems": criteria_count,
                "items": _criterion({
                    "passed": {"type": "boolean"},
                    "evidence": {"type": "string", "minLength": 1},
                }),
            },
        },
    }


def independent_audit_schema(criteria: dict[str, list[str]]) -> dict[str, Any]:
    """Independent audit: every planned task, one entry per approved criterion."""
    if (
        not isinstance(criteria, dict) or not criteria
        or any(not isinstance(items, list) or not items for items in criteria.values())
    ):
        raise ValueError("contrat d'audit : critères approuvés requis pour chaque tâche")
    item = _criterion({
        "passed": {"type": "boolean"},
        "reference": {"type": "string", "minLength": 1},
        "evidence": {"type": "string", "minLength": 1},
    })
    properties = {
        task: {"type": "array", "minItems": len(items), "maxItems": len(items), "items": item}
        for task, items in criteria.items()
    }
    return {
        "type": "object",
        "required": ["verdict", "findings", "criteria"],
        "additionalProperties": False,
        "properties": {
            "verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
            "findings": {"type": "array", "maxItems": 30, "items": {"type": "object"}},
            "criteria": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


def check_schema(schema: Any) -> None:
    """Refuse a missing or incoherent contract before any inference."""
    if not isinstance(schema, dict) or schema.get("type") not in _TYPES:
        raise ValueError("contrat de réponse invalide : type inconnu")
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        raise ValueError("contrat de réponse invalide : enum vide")
    if schema["type"] == "object":
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        if (
            not isinstance(properties, dict) or not isinstance(required, list)
            or not set(required) <= set(properties)
        ):
            raise ValueError("contrat de réponse invalide : propriétés requises non déclarées")
        for child in properties.values():
            check_schema(child)
    elif schema["type"] == "array":
        check_schema(schema.get("items"))


def validate_response(value: Any, schema: dict[str, Any]) -> None:
    """Validate the deliberately small schema vocabulary built above."""
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError("réponse structurée: objet requis")
        required = set(schema.get("required", []))
        properties = schema.get("properties", {})
        if not required.issubset(value) or (
            schema.get("additionalProperties") is False and set(value) - set(properties)
        ):
            raise ValueError("réponse structurée: propriétés divergentes du schéma")
        for key, child in properties.items():
            if key in value:
                validate_response(value[key], child)
    elif kind == "array":
        if not isinstance(value, list) or not int(schema.get("minItems", 0)) <= len(value) <= int(
            schema.get("maxItems", 1000)
        ):
            raise ValueError("réponse structurée: liste divergente du schéma")
        for item in value:
            validate_response(item, schema["items"])
    elif kind == "string":
        if not isinstance(value, str) or not int(schema.get("minLength", 0)) <= len(
            value.strip()
        ) <= int(schema.get("maxLength", 256000)):
            raise ValueError("réponse structurée: chaîne divergente du schéma")
    elif kind == "boolean" and not isinstance(value, bool):
        raise ValueError("réponse structurée: booléen requis")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError("réponse structurée: valeur hors enum")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise ValueError("réponse structurée: clé JSON dupliquée")
        value[key] = child
    return value


def _reject_constant(_constant: str) -> Any:
    raise ValueError("réponse structurée: constante non JSON")


def parse_response(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    try:
        value = json.loads(
            text, object_pairs_hook=_unique_object, parse_constant=_reject_constant,
        )
    except RecursionError as exc:
        raise ValueError("réponse structurée : imbrication excessive") from exc
    validate_response(value, schema)
    if not isinstance(value, dict):
        raise ValueError("réponse structurée: objet requis")
    return value


def _check_depth(text: str) -> None:
    """Refuse nesting deeper than MAX_RESPONSE_DEPTH, ignoring brackets inside strings."""
    depth = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_RESPONSE_DEPTH:
                raise ValueError("réponse structurée : imbrication excessive")
        elif char in "]}":
            depth -= 1


def parse_model_response(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Read a model's structured answer as written, or refuse it.

    Accepted: the object alone, with outer whitespace, or inside one whole-answer
    ``json`` (or bare) fence. Nothing is added, removed, reordered or chosen between
    candidates: the inner text must itself be exactly one valid object.
    """
    if not isinstance(text, str) or len(text) > MAX_RESPONSE_CHARS:
        raise ValueError("réponse structurée : texte absent ou trop volumineux")
    stripped = text.strip()
    if stripped.startswith("```"):
        fenced = _FENCE.fullmatch(stripped)
        if fenced is None:
            raise ValueError("réponse structurée : enveloppe Markdown non reconnue")
        stripped = fenced.group(1)
    _check_depth(stripped)
    return parse_response(stripped, schema)
