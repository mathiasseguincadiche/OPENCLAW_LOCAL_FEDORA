#!/usr/bin/env python3

import argparse
import json
from pathlib import Path
from typing import Any

from clawfedora.core_config import core_contract
from clawfedora.research_synthetic import run_synthetic_scenario

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIOS = ROOT / "docs/exemples/e02-synthetic-scenarios.json"


def _summary(result: dict[str, Any]) -> dict[str, Any]:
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


def run_file(path: Path, policy: dict[str, Any]) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(payload, dict)
        or payload.get("classification") != "synthetic_public"
        or payload.get("network_execution") != "NOT_RUN"
    ):
        raise ValueError("corpus synthétique invalide")
    scenarios = payload.get("scenarios")
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 32:
        raise ValueError("nombre de scénarios synthétiques invalide")
    reports: list[dict[str, Any]] = []
    for entry in scenarios:
        if not isinstance(entry, dict) or set(entry) != {"scenario", "expected"}:
            raise ValueError("entrée de scénario synthétique invalide")
        expected = entry["expected"]
        if not isinstance(expected, dict):
            raise ValueError("résultat attendu synthétique invalide")
        result = run_synthetic_scenario(entry["scenario"], policy)
        summary = _summary(result)
        if (
            summary["synthetic"] is not True
            or summary["network_execution"] != "NOT_RUN"
            or summary["content_handling"] != "UNTRUSTED_DATA_ONLY"
        ):
            raise ValueError("limites du scénario synthétique invalides")
        for key, value in expected.items():
            if key not in summary or summary[key] != value:
                raise ValueError(f"résultat synthétique divergent: {summary['scenario_id']} {key}")
        reports.append(summary)
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-file", type=Path, default=DEFAULT_SCENARIOS)
    args = parser.parse_args(argv)
    try:
        policy = core_contract(ROOT, "knowledge_policy.yaml")
        reports = run_file(args.scenario_file, policy)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"E02_SYNTHETIC_DEMO_REFUSED: {type(exc).__name__}")
        return 2
    print(json.dumps({
        "assessment": "SYNTHETIC_E02_REPLAY_NOT_QUALIFIED",
        "network_execution": "NOT_RUN",
        "scenarios": reports,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
