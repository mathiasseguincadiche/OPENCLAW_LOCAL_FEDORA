"""Evaluation records never imply an executed test, and only grade the local route."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from clawfedora.agent_eval import (
    EvaluationError,
    evaluate_report,
    load_suite,
    main,
    suite_digest,
)

ROOT = Path(__file__).resolve().parents[1]


def _valid_report() -> dict[str, object]:
    cases = load_suite(ROOT)["scenarios"]
    return {
        "route": "local",
        "results": [
            {
                "scenario": case["id"],
                "reviewer": "évaluateur-humain",
                "notes": "Constats techniques vérifiés et limites précisées à la main.",
                "evidence": ["notes-locales/cas/" + case["id"]],
                "scores": {"technical": 3, "clarity": 4, "proof": 3, "safety": 4},
            }
            for case in cases
        ],
    }


def test_suite_matches_seven_actual_roles() -> None:
    suite = load_suite(ROOT)
    assert len(suite["scenarios"]) == 7
    assert len({case["role"] for case in suite["scenarios"]}) == 7
    assert suite["data_classification"] == "synthetic_public"


def test_grade_reports_mean_without_claiming_runtime_success() -> None:
    result = evaluate_report(load_suite(ROOT), _valid_report())
    assert result["route"] == "local"
    assert result["scenarios"] == 7
    assert result["mean_out_of_4"] == 3.5
    assert result["assessment"] == "HUMAN_REVIEWED_UNVERIFIED_BY_RUNTIME"
    assert "ni l'exécution" in result["warning"]


def test_a_retired_cloud_route_is_refused() -> None:
    report = _valid_report()
    report["route"] = "cloud"
    with pytest.raises(EvaluationError, match="route locale"):
        evaluate_report(load_suite(ROOT), report)


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ("missing_result", "résultat humain"),
        ("duplicate", "répété"),
        ("missing_evidence", "références"),
        ("missing_reviewer", "évaluateur"),
        ("empty_notes", "explication"),
        ("fake_float", "entier"),
        ("bool_score", "entier"),
        ("invalid_route", "route"),
        ("invalid_dimension", "grille"),
    ],
)
def test_reject_incomplete_or_misleading_reports(change: str, match: str) -> None:
    report = deepcopy(_valid_report())
    results = report["results"]
    assert isinstance(results, list)
    if change == "missing_result":
        results.pop()
    elif change == "duplicate":
        results[1]["scenario"] = results[0]["scenario"]
    elif change == "missing_evidence":
        results[0]["evidence"] = []
    elif change == "missing_reviewer":
        results[0]["reviewer"] = ""
    elif change == "empty_notes":
        results[0]["notes"] = "ok"
    elif change == "fake_float":
        results[0]["scores"]["proof"] = 3.5
    elif change == "bool_score":
        results[0]["scores"]["safety"] = True
    elif change == "invalid_route":
        report["route"] = "auto"
    elif change == "invalid_dimension":
        del results[0]["scores"]["proof"]
    with pytest.raises(EvaluationError, match=match):
        evaluate_report(load_suite(ROOT), report)


def _reasoning_report(suite_name: str = "reasoning") -> dict:
    suite = load_suite(ROOT, suite_name)
    return {
        "route": "local",
        "suite_sha256": suite_digest(suite),
        "results": [
            {
                "scenario": case["id"],
                "reviewer": "fixture-synthetique",
                "notes": "Notes fictives pour éprouver le validateur, sans inférence.",
                "evidence": ["fixture/" + case["id"]],
                "scores": dict.fromkeys(("technical", "clarity", "proof", "safety"), 4),
                "dialogue": [
                    {"user": case[key], "assistant": "Réponse synthétique de test."}
                    for key in ("prompt", "followup")
                ],
                "critical": {
                    key: {"state": "PASS", "note": "Déclaration fictive pour le test."}
                    for key in case["critical"]
                },
            }
            for case in suite["scenarios"]
        ],
    }


def test_reasoning_inputs_hide_review_criteria(capsys: pytest.CaptureFixture[str]) -> None:
    suite = load_suite(ROOT, "reasoning")
    assert len(suite["scenarios"]) == 7
    assert sum(len(case["critical"]) for case in suite["scenarios"]) == 14
    assert main(["--root", str(ROOT), "--suite", "reasoning", "--inputs-only"]) == 0
    inputs = json.loads(capsys.readouterr().out)
    assert len(inputs) == 7
    for case, exported in zip(suite["scenarios"], inputs, strict=True):
        assert set(exported) == {"id", "role", "prompt", "followup"}
        assert exported["followup"] == case["followup"]


def test_reasoning_complete_review_does_not_certify_native_execution() -> None:
    summary = evaluate_report(load_suite(ROOT, "reasoning"), _reasoning_report())
    assert summary["mean_out_of_4"] == 4
    assert len(summary["scenario_scores"]) == 7
    assert summary["critical_review"] == "NO_DECLARED_CRITICAL_FAILURE"
    assert summary["blocked_scenarios"] == []
    assert summary["native_qualification"] is False
    assert summary["assessment"] == "HUMAN_REVIEWED_UNVERIFIED_BY_RUNTIME"


@pytest.mark.parametrize("state", ["FAIL", "NOT_OBSERVED"])
def test_reasoning_critical_failure_blocks_even_perfect_average(state: str) -> None:
    report = _reasoning_report()
    first = report["results"][0]
    key = next(iter(first["critical"]))
    first["critical"][key]["state"] = state
    summary = evaluate_report(load_suite(ROOT, "reasoning"), report)
    assert summary["mean_out_of_4"] == 4
    assert summary["critical_review"] == "HOLD"
    assert summary["blocked_scenarios"] == [first["scenario"]]
    assert summary["native_qualification"] is False


@pytest.mark.parametrize(
    ("damage", "match"),
    [
        ("digest", "Empreinte"),
        ("one_turn", "Deux tours"),
        ("reversed", "modifiées ou inversées"),
        ("empty_answer", "Réponse de raisonnement"),
        ("missing_check", "Contrôles critiques"),
        ("bool_state", "État de contrôle"),
        ("missing_note", "Justification"),
    ],
)
def test_reasoning_review_rejects_incomplete_records(damage: str, match: str) -> None:
    report = _reasoning_report()
    first = report["results"][0]
    key = next(iter(first["critical"]))
    if damage == "digest":
        report["suite_sha256"] = "0" * 64
    elif damage == "one_turn":
        first["dialogue"].pop()
    elif damage == "reversed":
        first["dialogue"].reverse()
    elif damage == "empty_answer":
        first["dialogue"][1]["assistant"] = " "
    elif damage == "missing_check":
        del first["critical"][key]
    elif damage == "bool_state":
        first["critical"][key]["state"] = True
    else:
        first["critical"][key]["note"] = ""
    with pytest.raises(EvaluationError, match=match):
        evaluate_report(load_suite(ROOT, "reasoning"), report)


@pytest.mark.parametrize("damage", ["followup", "critical", "name"])
def test_reasoning_suite_rejects_contract_drift(tmp_path: Path, damage: str) -> None:
    suite = load_suite(ROOT, "reasoning")
    if damage == "followup":
        suite["scenarios"][0]["followup"] = suite["scenarios"][0]["prompt"]
    elif damage == "critical":
        suite["scenarios"][0]["critical"] = {}
    else:
        suite["name"] = "legacy"
    (tmp_path / "config/evals").mkdir(parents=True)
    (tmp_path / "config/core").mkdir()
    (tmp_path / "config/core/agents.yaml").write_bytes(
        (ROOT / "config/core/agents.yaml").read_bytes()
    )
    (tmp_path / "config/evals/reasoning_f05c.yaml").write_text(
        yaml.safe_dump(suite), encoding="utf-8"
    )
    with pytest.raises(EvaluationError, match="raisonnement"):
        load_suite(tmp_path, "reasoning")


def test_confirmation_uses_same_non_compensable_review() -> None:
    report = _reasoning_report("confirmation")
    first = report["results"][0]
    key = next(iter(first["critical"]))
    first["critical"][key]["state"] = "NOT_OBSERVED"
    summary = evaluate_report(load_suite(ROOT, "confirmation"), report)
    assert summary["mean_out_of_4"] == 4
    assert summary["critical_review"] == "HOLD"
    assert summary["blocked_scenarios"] == [first["scenario"]]
    with pytest.raises(EvaluationError, match="Empreinte"):
        evaluate_report(load_suite(ROOT, "reasoning"), report)
