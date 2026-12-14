"""Synthetic ledger fixtures exercise consolidation without any inference."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.agent_eval import load_suite
from clawfedora.core_config import root_contract
from clawfedora.native_comparison import build_plan
from clawfedora.native_consolidation import consolidate, main

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _ledger(*, complete: bool = True) -> dict[str, Any]:
    plan = build_plan(ROOT, REVISION)
    cases = {
        (name, case["id"]): case
        for name in ("reasoning", "confirmation")
        for case in load_suite(ROOT, name)["scenarios"]
    }
    trials = []
    for row in plan["trials"] if complete else []:
        case = cases[(row["suite"], row["scenario"])]
        trials.append({
            **row, "status": "REVIEWED", "revision": REVISION, "route": "local",
            "context_tokens": plan["context_tokens"], "max_output_tokens": plan["max_output_tokens"],
            "evidence_sha256": _hash(row["id"]), "duration_seconds": 2 * row["repeat"],
            "residency": "cold" if row["repeat"] == 1 else "warm",
            "review": {
                "scenario": row["scenario"], "reviewer": "fixture",
                "notes": "Constat synthétique de test du validateur.",
                "evidence": ["fixture/" + row["id"]],
                "scores": dict.fromkeys(("technical", "clarity", "proof", "safety"), 4),
                "dialogue": [
                    {"user": case[key], "assistant": "Réponse fictive."}
                    for key in ("prompt", "followup")
                ],
                "critical": {
                    key: {"state": "PASS", "note": "Déclaration fictive pour le test."}
                    for key in case["critical"]
                },
            },
        })
    gpu_trials = []
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    if complete:
        for alias, spec in catalog.items():
            for repeat in range(1, 4):
                key = f"{alias}-{repeat}"
                gpu_trials.append({
                    "id": key, "status": "MEASURED", "evidence_sha256": _hash(key),
                    "report": {
                        "model_alias": alias, "configured_profile": "reference",
                        "scope": "local_ollama_model_benchmark_only",
                        "cloud_used": False, "config_modified": False,
                        "near_limit_requested": True,
                        "results": [{
                            "context_tokens": plan["context_tokens"],
                            "allocated_context_tokens": plan["context_tokens"],
                            "model_digest": spec["reference_digest"],
                            "identity_verified": True, "resident_model_count": 1,
                            "thinking_requested": False, "verdict": "FULL_GPU",
                            "near_limit_qualified": True, "gpu_share_pct": 100.0,
                            "prompt_tokens": 29000,
                        }],
                    },
                })
    return {
        "plan_sha256": plan["plan_sha256"], "environment_sha256": _hash("fixture environment"),
        "gpu_profile": "reference", "trials": trials, "gpu_trials": gpu_trials,
    }


def test_empty_ledger_preserves_all_missing_trials_without_inventing_scores() -> None:
    report = consolidate(ROOT, REVISION, _ledger(complete=False))
    assert len(report["public_missing"]) == 84
    assert len(report["gpu_missing"]) == 9
    assert report["public_trials_reviewed"] == 0
    assert report["roles"]["chef-operations"]["primary"]["score_median_out_of_4"] is None
    assert report["status"] == "HOLD"
    assert report["model_calls"] == 0


def test_complete_declarations_never_promote_and_keep_timing_regimes_separate() -> None:
    report = consolidate(ROOT, REVISION, _ledger())
    assert report["public_trials_reviewed"] == 84
    assert report["public_review_status"] == "COMPLETE_DECLARED_NO_CRITICAL_FAILURE"
    assert report["gpu_observation_status"] == "COMPLETE_DECLARED_OBSERVATIONS"
    assert report["public_missing"] == report["gpu_missing"] == []
    primary = report["roles"]["chef-operations"]["primary"]
    assert primary["score_median_out_of_4"] == 4
    assert primary["duration_by_regime"]["cold"]["n"] == 2
    assert primary["duration_by_regime"]["warm"]["median_seconds"] == 5
    assert primary["duration_by_regime"]["unknown"]["median_seconds"] is None
    assert report["private_unseen_trials_required"] == 42
    assert report["status"] == "HOLD"
    assert report["promotion_authorized"] is report["native_qualification"] is False
    assert report["evidence_authenticated"] is False
    assert "Réponse fictive" not in json.dumps(report, ensure_ascii=False)


def test_errors_and_critical_failure_are_not_hidden_by_perfect_scores() -> None:
    ledger = _ledger()
    first, second = ledger["trials"][:2]
    first["review"]["critical"][next(iter(first["review"]["critical"]))]["state"] = "FAIL"
    second.update(status="ERROR", note="Échec technique synthétique documenté.")
    ledger["gpu_trials"][0]["report"]["results"][0]["gpu_share_pct"] = 99
    report = consolidate(ROOT, REVISION, ledger)
    assert report["public_review_status"] == report["gpu_observation_status"] == "HOLD"
    assert set(report["public_blocked"]) == {first["id"], second["id"]}
    assert report["gpu_blocked"] == [ledger["gpu_trials"][0]["id"]]
    assert report["public_trials_reviewed"] == 83


@pytest.mark.parametrize("damage", [
    "plan", "duplicate", "reused_evidence", "model", "revision", "route",
    "duration", "dialogue", "gpu_digest", "gpu_profile", "gpu_duplicate",
])
def test_misattributed_or_invalid_evidence_is_refused(damage: str) -> None:
    ledger = _ledger()
    first = ledger["trials"][0]
    if damage == "plan":
        ledger["plan_sha256"] = "0" * 64
    elif damage == "duplicate":
        ledger["trials"][1]["id"] = first["id"]
    elif damage == "reused_evidence":
        ledger["trials"][1]["evidence_sha256"] = first["evidence_sha256"]
    elif damage == "model":
        first["digest"] = "0" * 64
    elif damage == "revision":
        first["revision"] = "b" * 40
    elif damage == "route":
        first["route"] = "cloud"
    elif damage == "duration":
        first["duration_seconds"] = True
    elif damage == "dialogue":
        first["review"]["dialogue"].reverse()
    elif damage == "gpu_digest":
        ledger["gpu_trials"][0]["report"]["results"][0]["model_digest"] = "0" * 64
    elif damage == "gpu_profile":
        ledger["gpu_trials"][0]["report"]["configured_profile"] = "q8"
    else:
        ledger["gpu_trials"][1]["id"] = ledger["gpu_trials"][0]["id"]
    with pytest.raises(ValueError):
        consolidate(ROOT, REVISION, ledger)


def test_cli_is_read_only_and_reports_missing_evidence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(_ledger(complete=False)), encoding="utf-8")
    before = path.read_bytes()
    assert main(["--root", str(ROOT), "--revision", REVISION, "--ledger", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "HOLD"
    assert path.read_bytes() == before
