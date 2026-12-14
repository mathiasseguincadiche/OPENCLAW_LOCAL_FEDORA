"""Offline paired-role comparison manifest. No generation or routing changes."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml

from clawfedora.agent_eval import load_suite, suite_digest
from clawfedora.core_config import AGENT_IDS, core_contract, daily_limits, root_contract

ROOT = Path(__file__).resolve().parents[2]
SUITES = ("reasoning", "confirmation")
ARMS = ("primary", "alternative")


def build_plan(root: Path, revision: str) -> dict[str, Any]:
    """Bind the public comparison to a revision and the existing candidate matrix."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("SHA Git complet requis")
    matrix = json.loads(
        (root / "config/evals/excellence_native_candidates.json").read_text(encoding="utf-8")
    )
    catalog = root_contract(root, "model_catalog.yaml")["models"]
    agents = core_contract(root, "agents.yaml")["agents"]
    limits = daily_limits(root)
    if matrix["min_repetitions_per_case"] != 3 or matrix["min_distinct_cases_per_role"] != 2:
        raise ValueError("Matrice de répétitions divergente")
    models = {spec["family"]: spec for spec in catalog.values()}
    if set(models) != set(matrix["models"]) or len(models) != len(catalog):
        raise ValueError("Modèles de la matrice divergents")
    for family, spec in models.items():
        historical = matrix["models"][family]
        if (
            spec["runtime_id"] != historical["runtime_id"]
            or spec["reference_digest"] != historical["digest"]
        ):
            raise ValueError("Identité de modèle divergente")
    by_role = {item["role"]: item for item in matrix["roles"]}
    if set(by_role) != set(AGENT_IDS) or len(matrix["roles"]) != len(AGENT_IDS):
        raise ValueError("Rôles de la matrice divergents")
    cases = {name: load_suite(root, name) for name in SUITES}
    fingerprints = {name: suite_digest(suite) for name, suite in cases.items()}
    trials: list[dict[str, Any]] = []
    for role in AGENT_IDS:
        pair = by_role[role]
        primary, alternative = pair["primary"], pair["alternative"]
        if (
            primary != catalog[agents[role]["model"]]["family"]
            or alternative not in models or primary == alternative
        ):
            raise ValueError(f"Candidats divergents pour {role}")
        for suite_index, (name, suite) in enumerate(cases.items()):
            case = next(item for item in suite["scenarios"] if item["role"] == role)
            for repeat in range(1, 4):
                # Alternate execution order to mitigate systematic warm/cold order bias.
                order = ARMS if (repeat + suite_index) % 2 else tuple(reversed(ARMS))
                for arm in order:
                    family = pair[arm]
                    spec = models[family]
                    trials.append({
                        "id": f"{case['id']}-{repeat}-{arm}",
                        "role": role,
                        "suite": name,
                        "suite_sha256": fingerprints[name],
                        "scenario": case["id"],
                        "repeat": repeat,
                        "arm": arm,
                        "model": spec["runtime_id"],
                        "digest": spec["reference_digest"],
                        "thinking": spec.get("thinking_default", "off"),
                        "status": "NOT_RUN",
                    })
    plan: dict[str, Any] = {
        "status": "PLAN_ONLY_NO_MODEL_CALLS",
        "revision_declared": revision,
        "context_tokens": limits["context_tokens"],
        "max_output_tokens": limits["max_output_tokens"],
        "suite_sha256": fingerprints,
        "comparison_kind": "PUBLIC_PAIRED_PROFILE_REHEARSAL",
        "native_qualification": False,
        "promotion_authorized": False,
        "private_unseen_cases_required": len(AGENT_IDS),
        "private_unseen_min_trials": len(AGENT_IDS) * 2 * 3,
        "trials": trials,
    }
    plan["plan_sha256"] = suite_digest(plan)
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan comparatif local, sans appel de modèle")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--revision", required=True, help="SHA du checkout préparé")
    args = parser.parse_args(argv)
    try:
        plan = build_plan(args.root, args.revision)
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        print(json.dumps({"status": "REFUSED", "reason": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
