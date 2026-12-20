#!/usr/bin/env python3

import argparse
import json
from pathlib import Path
from typing import Any

from clawfedora.core_config import core_contract
from clawfedora.research_synthetic import run_synthetic_scenario, summarize_synthetic_result

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIOS = ROOT / "docs/exemples/e02-synthetic-scenarios.json"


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
        summary = summarize_synthetic_result(result)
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
