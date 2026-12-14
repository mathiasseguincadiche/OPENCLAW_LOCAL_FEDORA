"""Consolidate declared private evidence against the public comparison plan.

Read-only, offline, no model calls. Neither JSON fingerprints nor human scores
authenticate runtime execution. This review never authorizes promotion.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from statistics import median
from typing import Any

import yaml

from clawfedora.agent_eval import load_suite, review_reasoning_case, review_scores, suite_digest
from clawfedora.core_config import AGENT_IDS, root_contract
from clawfedora.gpu_profiles import PROFILES
from clawfedora.native_comparison import ARMS, SUITES, build_plan

ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 16 * 1024 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}")


def _positive(value: Any) -> float:
    if (
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not 0 < value <= 86400 or not math.isfinite(value)
    ):
        raise ValueError("Durée positive et finie requise")
    return float(value)


def _digest(value: Any) -> bool:
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def _reference(row: dict[str, Any]) -> None:
    if not _digest(row.get("evidence_sha256")):
        raise ValueError("Empreinte de preuve requise")


def _trial(
    expected: dict[str, Any], row: dict[str, Any], case: dict[str, Any],
    revision: str, context: int, output: int,
) -> dict[str, Any]:
    state = row.get("status")
    if state == "ERROR":
        _reference(row)
        if not isinstance(row.get("note"), str) or len(row["note"].strip()) < 15:
            raise ValueError("Incident non documenté")
        return {"status": "ERROR"}
    if state != "REVIEWED":
        raise ValueError("État d'essai inconnu ; omettre les essais non réalisés")
    for key in ("model", "digest", "thinking"):
        if row.get(key) != expected[key]:
            raise ValueError(f"Identité ou profil divergent : {key}")
    if (
        row.get("revision") != revision or row.get("context_tokens") != context
        or row.get("max_output_tokens") != output
        or row.get("route") != "local"
        or row.get("suite_sha256") != expected["suite_sha256"]
    ):
        raise ValueError("Provenance déclarée divergente")
    _reference(row)
    duration = _positive(row.get("duration_seconds"))
    regime = row.get("residency")
    if regime not in ("cold", "warm", "unknown"):
        raise ValueError("Régime de résidence invalide")
    review = row.get("review")
    if not isinstance(review, dict) or review.get("scenario") != expected["scenario"]:
        raise ValueError("Revue de scénario divergente")
    scores = review_scores(review, expected["id"])
    checks = review_reasoning_case(case, review)
    return {
        "status": "REVIEWED",
        "mean_out_of_4": sum(scores.values()) / len(scores),
        "scores": scores,
        "duration_seconds": duration,
        "residency": regime,
        "critical": checks,
        "blocked": any(state != "PASS" for state in checks.values()),
    }


def _gpu_trial(
    row: dict[str, Any], spec: dict[str, Any], alias: str, profile: str, context: int,
) -> dict[str, Any]:
    _reference(row)
    if row.get("status") == "ERROR":
        if not isinstance(row.get("note"), str) or len(row["note"].strip()) < 15:
            raise ValueError("Incident GPU non documenté")
        return {"status": "ERROR"}
    report = row.get("report")
    if row.get("status") != "MEASURED" or not isinstance(report, dict):
        raise ValueError("Rapport GPU requis")
    if (
        report.get("model_alias") != alias or report.get("configured_profile") != profile
        or report.get("scope") != "local_ollama_model_benchmark_only"
        or report.get("cloud_used") is not False or report.get("config_modified") is not False
        or report.get("near_limit_requested") is not True
    ):
        raise ValueError("Provenance GPU divergente")
    rows = report.get("results")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Un seul contexte GPU par essai")
    measured = rows[0]
    if (
        type(measured.get("context_tokens")) is not int or measured["context_tokens"] != context
        or measured.get("model_digest") != spec["reference_digest"]
        or measured.get("identity_verified") is not True
        or type(measured.get("resident_model_count")) is not int
        or measured["resident_model_count"] != 1
        or measured.get("thinking_requested") is not False
    ):
        raise ValueError("Identité GPU divergente")
    tokens = measured.get("prompt_tokens")
    share = measured.get("gpu_share_pct")
    qualified = (
        measured.get("verdict") == "FULL_GPU"
        and measured.get("near_limit_qualified") is True
        and type(tokens) is int and 80 * context <= 100 * tokens
        and tokens < context - 128
        and type(measured.get("allocated_context_tokens")) is int
        and measured["allocated_context_tokens"] == context
        and not isinstance(share, bool) and share == 100
    )
    if measured.get("verdict") not in (
        "FULL_GPU", "PARTIAL_CPU_OFFLOAD", "CPU_ONLY", "PROMPT_TRUNCATED",
    ):
        raise ValueError("Verdict GPU inconnu")
    return {
        "status": "MEASURED", "near_limit_observation": qualified,
        "verdict": measured["verdict"],
    }


def consolidate(root: Path, revision: str, ledger: object) -> dict[str, Any]:
    plan = build_plan(root, revision)
    if not isinstance(ledger, dict) or ledger.get("plan_sha256") != plan["plan_sha256"]:
        raise ValueError("Empreinte du plan divergente")
    if not _digest(ledger.get("environment_sha256")):
        raise ValueError("Empreinte de l'environnement déclaré requise")
    profile = ledger.get("gpu_profile")
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Profil GPU de campagne inconnu")
    context = plan["context_tokens"]
    cases = {
        (name, case["id"]): case
        for name in SUITES for case in load_suite(root, name)["scenarios"]
    }
    expected = {row["id"]: row for row in plan["trials"]}
    rows = ledger.get("trials")
    if not isinstance(rows, list) or len(rows) > len(expected):
        raise ValueError("Registre d'essais invalide")
    observed: dict[str, dict[str, Any]] = {}
    evidence: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Essai invalide")
        key = row.get("id")
        if not isinstance(key, str) or key not in expected or key in observed:
            raise ValueError("Identifiant d'essai inconnu ou répété")
        spec = expected[key]
        result = _trial(
            spec, row, cases[(spec["suite"], spec["scenario"])],
            revision, context, plan["max_output_tokens"],
        )
        fingerprint = row["evidence_sha256"]
        if fingerprint in evidence:
            raise ValueError("Preuve réutilisée entre essais")
        evidence.add(fingerprint)
        observed[key] = result

    roles: dict[str, Any] = {}
    for role in AGENT_IDS:
        arms: dict[str, Any] = {}
        for arm in ARMS:
            ids = [
                key for key, row in expected.items() if row["role"] == role and row["arm"] == arm
            ]
            reviews = [
                observed[key] for key in ids if observed.get(key, {}).get("status") == "REVIEWED"
            ]
            scores = [review["mean_out_of_4"] for review in reviews]
            timings = {
                regime: [review["duration_seconds"] for review in reviews
                         if review["residency"] == regime]
                for regime in ("cold", "warm", "unknown")
            }
            arms[arm] = {
                "planned": len(ids),
                "reviewed": len(reviews),
                "errors": [key for key in ids if observed.get(key, {}).get("status") == "ERROR"],
                "missing": [key for key in ids if key not in observed],
                "critical_blockers": [key for key in ids if observed.get(key, {}).get("blocked")],
                "score_median_out_of_4": median(scores) if scores else None,
                "score_min_out_of_4": min(scores) if scores else None,
                "score_max_out_of_4": max(scores) if scores else None,
                "duration_by_regime": {
                    regime: {"n": len(values), "median_seconds": median(values) if values else None,
                             "min_seconds": min(values) if values else None,
                             "max_seconds": max(values) if values else None}
                    for regime, values in timings.items()
                },
            }
        roles[role] = arms

    catalog = root_contract(root, "model_catalog.yaml")["models"]
    gpu_expected = {f"{alias}-{repeat}": alias for alias in catalog for repeat in range(1, 4)}
    gpu_rows = ledger.get("gpu_trials")
    if not isinstance(gpu_rows, list) or len(gpu_rows) > len(gpu_expected):
        raise ValueError("Registre GPU invalide")
    gpu_observed: dict[str, dict[str, Any]] = {}
    for row in gpu_rows:
        if not isinstance(row, dict):
            raise ValueError("Essai GPU invalide")
        key = row.get("id")
        if not isinstance(key, str) or key not in gpu_expected or key in gpu_observed:
            raise ValueError("Identifiant GPU inconnu ou répété")
        alias = gpu_expected[key]
        result = _gpu_trial(row, catalog[alias], alias, profile, context)
        fingerprint = row["evidence_sha256"]
        if fingerprint in evidence:
            raise ValueError("Preuve réutilisée entre essais")
        evidence.add(fingerprint)
        gpu_observed[key] = result
    blocked = [key for key, result in observed.items()
               if result["status"] == "ERROR" or result.get("blocked")]
    gpu_blocked = [key for key, result in gpu_observed.items()
                   if not result.get("near_limit_observation")]
    missing = sorted(set(expected) - set(observed))
    gpu_missing = sorted(set(gpu_expected) - set(gpu_observed))
    return {
        "status": "HOLD",
        "plan_sha256": plan["plan_sha256"],
        "environment_sha256": ledger["environment_sha256"],
        "ledger_sha256": suite_digest(ledger),
        "public_review_status": (
            "HOLD" if blocked or missing else "COMPLETE_DECLARED_NO_CRITICAL_FAILURE"
        ),
        "public_trials_reviewed": sum(r["status"] == "REVIEWED" for r in observed.values()),
        "public_missing": missing,
        "public_blocked": sorted(blocked),
        "roles": roles,
        "public_observations": observed,
        "gpu_profile": profile,
        "gpu_context_tokens": context,
        "gpu_observations": gpu_observed,
        "gpu_missing": gpu_missing,
        "gpu_blocked": sorted(gpu_blocked),
        "gpu_observation_status": (
            "HOLD" if gpu_blocked or gpu_missing else "COMPLETE_DECLARED_OBSERVATIONS"
        ),
        "private_unseen_trials_required": plan["private_unseen_min_trials"],
        "remaining_manual_gates": [
            "PRIVATE_UNSEEN_COMPARISON", "NATIVE_WEIGHTED_REVIEW_90_PER_TRIAL",
            "TOOL_AND_ARTIFACT_RECEIPTS", "PHYSICAL_STABILITY_AND_COMFORT",
            "INDEPENDENT_OPERATOR_DECISION",
        ],
        "native_qualification": False,
        "promotion_authorized": False,
        "evidence_authenticated": False,
        "model_calls": 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Consolidation locale déclarative, sans inférence")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        with args.ledger.open("rb") as reader:
            raw = reader.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Registre trop volumineux")
        result = consolidate(args.root, args.revision, json.loads(raw))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        print(json.dumps({"status": "REFUSED", "reason": str(exc)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
