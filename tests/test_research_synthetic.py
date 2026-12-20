import hashlib
import importlib.util
import json
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from clawfedora.core_config import core_contract
from clawfedora.knowledge import build_index, search, store_note
from clawfedora.project_common import read_json
from clawfedora.project_intake import create_project
from clawfedora.research_synthetic import run_synthetic_scenario

ROOT = Path(__file__).resolve().parents[1]
POLICY = core_contract(ROOT, "knowledge_policy.yaml")
SCENARIO_FILE = ROOT / "docs/exemples/e02-synthetic-scenarios.json"
DEMO_FILE = ROOT / "scripts/validation/demo_synthetic_research.py"
ENTRIES = json.loads(SCENARIO_FILE.read_text(encoding="utf-8"))["scenarios"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("APPEL_RESEAU_INTERDIT")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def _entry(scenario_id: str) -> dict[str, Any]:
    return next(entry for entry in ENTRIES if entry["scenario"]["scenario_id"] == scenario_id)


def _result(scenario_id: str) -> dict[str, Any]:
    return run_synthetic_scenario(_entry(scenario_id)["scenario"], POLICY)


def _fetch(call_id: str, **extra: Any) -> dict[str, Any]:
    step = {
        "call_id": call_id,
        "kind": "fetch",
        "subquestion_id": "q1",
        "status": "success",
        "url": "https://docs.test/a",
        "accessed_at": "2024-01-01T00:00:00+00:00",
        "passage": "Passage fictif",
    }
    step.update(extra)
    return step


def _single_scenario() -> dict[str, Any]:
    return {
        "scenario_id": "E02-INVALID",
        "research_plan": {
            "question": "Question",
            "subquestions": [{"id": "q1", "question": "Q1"}],
            "max_receipts": 1,
            "max_calls": 1,
        },
        "steps": [_fetch("fetch-1")],
    }


def _demo_module() -> Any:
    spec = importlib.util.spec_from_file_location("demo_synthetic_research", DEMO_FILE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry["scenario"]["scenario_id"])
def test_fixture_scenarios(entry: dict[str, Any]) -> None:
    result = run_synthetic_scenario(entry["scenario"], POLICY)
    expected = entry["expected"]
    assert result["synthetic"] is True
    assert result["network_execution"] == "NOT_RUN"
    assert result["content_handling"] == "UNTRUSTED_DATA_ONLY"
    assert result["stop_reason"] == expected["stop_reason"]
    assert result["steps_executed"] == expected["steps_executed"]
    assert result["steps_skipped"] == expected["steps_skipped"]
    assert result["research_coverage"]["status"] == expected["coverage_status"]
    assert result["research_coverage"]["receipts_used"] == expected["receipts_used"]
    assert result["research_call_budget"]["status"] == expected["call_status"]
    assert result["research_call_budget"]["calls_used"] == expected["calls_used"]
    assert [error["code"] for error in result["errors"]] == expected["error_codes"]
    if "independence_status" in expected:
        assert result["research_independence"]["status"] == expected["independence_status"]
    if "contradictions_status" in expected:
        assert result["research_contradictions"]["status"] == expected["contradictions_status"]
    if "content_handling" in expected:
        assert result["content_handling"] == expected["content_handling"]
    if "network_execution" in expected:
        assert result["network_execution"] == expected["network_execution"]


def test_demo_main_outputs_only_sanitized_summaries(capsys: pytest.CaptureFixture[str]) -> None:
    module = _demo_module()
    assert module.main([]) == 0
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["assessment"] == "SYNTHETIC_E02_REPLAY_NOT_QUALIFIED"
    assert payload["network_execution"] == "NOT_RUN"
    assert len(payload["scenarios"]) == len(ENTRIES)
    assert all(item["network_execution"] == "NOT_RUN" for item in payload["scenarios"])
    assert "research_plan" not in output
    assert "research_calls" not in output
    assert "Position documentaire A" not in output
    assert "Même passage fictif" not in output
    assert "fetch-1" not in output
    assert "query-1" not in output


def test_demo_rejects_expected_mismatch(tmp_path: Path) -> None:
    payload = json.loads(SCENARIO_FILE.read_text(encoding="utf-8"))
    payload["scenarios"][0]["expected"]["steps_executed"] = 99
    path = tmp_path / "mismatch.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    module = _demo_module()
    with pytest.raises(ValueError, match="résultat synthétique divergent"):
        module.run_file(path, POLICY)


def test_result_can_be_stored_and_recomputed(tmp_path: Path) -> None:
    result = _result("E02-COMPOSITION")
    intake = tmp_path / "source.md"
    intake.write_text("Contenu local synthetic." * 20, encoding="utf-8")
    project = create_project(
        ROOT,
        tmp_path / "runtime",
        "synthetic-integration",
        "Intégration",
        intake_items=[intake],
    )
    note = store_note(
        ROOT,
        project,
        "Résultat synthétique",
        "texteindexable synthetic integration",
        kind="research",
        sources=result["sources"],
        research_plan=result["research_plan"],
        research_calls=result["research_calls"],
    )
    assert note.is_file()
    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"] == result["research_coverage"]
    assert hit["research_independence"] == result["research_independence"]
    assert hit["research_contradictions"] == result["research_contradictions"]
    assert hit["research_call_budget"] == result["research_call_budget"]
    assert "research_calls" not in hit
    assert "research_plan" not in hit
    serialized = json.dumps(hit, ensure_ascii=False)
    assert "Position documentaire A" not in serialized
    assert "fetch-1" not in serialized


def _composition_scenario(required: int, review: bool) -> dict[str, Any]:
    plan = {
        "question": "Composition",
        "subquestions": [{"id": "q1", "question": "Q1"}],
        "max_receipts": 2,
        "max_calls": 3,
        "required_independent_sources": required,
    }
    if review:
        plan["contradiction_review"] = True
    first = _fetch(
        "fetch-1",
        url="https://docs.test/a",
        source_kind="primary",
        independence_id="docs",
    )
    second = _fetch(
        "fetch-2",
        url="https://vendor.test/b",
        source_kind="primary",
        independence_id="vendor",
    )
    third = _fetch(
        "fetch-3",
        url="https://other.test/c",
        source_kind="primary",
        independence_id="mirror",
    )
    if review:
        first.update(claim_id="claim-a", claim_stance="supports")
        second.update(claim_id="claim-a", claim_stance="contradicts")
        third.update(claim_id="claim-a", claim_stance="supports")
    return {
        "scenario_id": "E02-STOP",
        "research_plan": plan,
        "steps": [first, second, third],
    }


def test_stop_waits_for_independence_threshold() -> None:
    result = run_synthetic_scenario(_composition_scenario(required=2, review=False), POLICY)
    assert result["steps_executed"] == 2
    assert result["steps_skipped"] == 1
    assert result["research_independence"]["status"] == "DECLARED_SATISFIED"
    assert "research_contradictions" not in result


def test_contradiction_review_does_not_stop_at_independence_threshold() -> None:
    result = run_synthetic_scenario(_composition_scenario(required=1, review=True), POLICY)
    assert result["stop_reason"] == "RECEIPT_BUDGET_EXHAUSTED"
    assert result["steps_executed"] == 2
    assert result["steps_skipped"] == 1
    assert result["research_independence"]["status"] == "DECLARED_SATISFIED"
    assert result["research_contradictions"]["status"] == "DECLARED_CONTRADICTION_PRESENT"


def test_contradiction_review_replays_late_contradiction() -> None:
    scenario = _composition_scenario(required=1, review=True)
    scenario["research_plan"]["max_receipts"] = 3
    scenario["steps"][1]["claim_stance"] = "supports"
    scenario["steps"][2]["claim_stance"] = "contradicts"
    result = run_synthetic_scenario(scenario, POLICY)
    assert result["stop_reason"] == "BUDGET_EXHAUSTED"
    assert result["steps_executed"] == 3
    assert result["steps_skipped"] == 0
    assert result["research_independence"]["status"] == "DECLARED_SATISFIED"
    assert result["research_contradictions"]["status"] == "DECLARED_CONTRADICTION_PRESENT"
    claim = result["research_contradictions"]["subquestions"][0]["claims"][0]
    assert claim["status"] == "DECLARED_CONTESTED"
    assert claim["supporting_independent_ids"] == ["docs", "vendor"]
    assert claim["contradicting_independent_ids"] == ["mirror"]


def test_contradiction_review_continues_after_early_contradiction() -> None:
    scenario = _composition_scenario(required=1, review=True)
    scenario["research_plan"]["max_receipts"] = 3
    result = run_synthetic_scenario(scenario, POLICY)
    assert result["stop_reason"] == "BUDGET_EXHAUSTED"
    assert result["steps_executed"] == 3
    assert result["steps_skipped"] == 0
    assert result["research_contradictions"]["status"] == "DECLARED_CONTRADICTION_PRESENT"
    claim = result["research_contradictions"]["subquestions"][0]["claims"][0]
    assert claim["supporting_independent_ids"] == ["docs", "mirror"]
    assert claim["contradicting_independent_ids"] == ["vendor"]


def test_steps_exhaustion_is_distinct_from_call_budget() -> None:
    scenario = _composition_scenario(required=2, review=False)
    scenario["steps"] = scenario["steps"][:1]
    result = run_synthetic_scenario(scenario, POLICY)
    assert result["stop_reason"] == "STEPS_EXHAUSTED"
    assert result["steps_executed"] == 1
    assert result["steps_skipped"] == 0
    assert result["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert result["research_independence"]["status"] == "DECLARED_INSUFFICIENT"
    assert result["research_call_budget"]["status"] == "RECEIPTS_COVERED"
    assert result["research_call_budget"]["budget_exhausted"] is False


@pytest.mark.parametrize(
    "url",
    [
        "http://docs.test/a",
        "https://example.org/a",
        "https://127.0.0.1/a",
        "https://localhost/a",
        "https://docs.test.evil.com/a",
        "https://user@docs.test/a",
        "https://@docs.test/a",
        "https://:@docs.test/a",
        "https://docs.test:443/a",
        "https://docs.test:/a",
        "https://docs.test:bad/a",
        "https://.test/a",
        "https://foo..test/a",
        "https://-.test/a",
        "https://foo-.test/a",
        "https://%64ocs.test/a",
        "https://" + "a" * 64 + ".test/a",
        "https://" + ".".join(["a" * 63] * 4) + ".test/a",
        "https://docs.test/a\nb",
    ],
)
def test_non_synthetic_destinations_are_refused(url: str) -> None:
    scenario = _single_scenario()
    scenario["steps"][0]["url"] = url
    with pytest.raises(ValueError, match="destination synthétique invalide"):
        run_synthetic_scenario(scenario, POLICY)


def test_synthetic_destination_accepts_uppercase_dns_labels() -> None:
    scenario = _single_scenario()
    scenario["steps"][0]["url"] = "https://DOCS.TEST/a"
    result = run_synthetic_scenario(scenario, POLICY)
    assert result["steps_executed"] == 1
    assert result["sources"][0]["url"] == "https://DOCS.TEST/a"


@pytest.mark.parametrize(
    "case",
    [
        "missing-budget",
        "empty-steps",
        "too-many-steps",
        "duplicate-id",
        "unknown-scenario-field",
        "unknown-step-field",
        "invalid-kind",
        "invalid-status",
        "missing-passage",
        "query-url",
        "error-passage",
        "future-date",
        "surrogate-passage",
    ],
)
def test_invalid_scenarios_are_refused(case: str) -> None:
    scenario = _single_scenario()
    if case == "missing-budget":
        del scenario["research_plan"]["max_calls"]
    elif case == "empty-steps":
        scenario["steps"] = []
    elif case == "too-many-steps":
        scenario["research_plan"]["max_calls"] = 8
        scenario["steps"] = [
            {
                "call_id": f"query-{index}",
                "kind": "query",
                "subquestion_id": "q1",
                "status": "success",
            }
            for index in range(9)
        ]
    elif case == "duplicate-id":
        scenario["research_plan"]["max_calls"] = 2
        scenario["steps"] = [
            {"call_id": "duplicate", "kind": "query", "subquestion_id": "q1", "status": "success"},
            {"call_id": " duplicate ", "kind": "query", "subquestion_id": "q1", "status": "success"},
        ]
    elif case == "unknown-scenario-field":
        scenario["secret"] = "valeur"
    elif case == "unknown-step-field":
        scenario["steps"][0]["secret"] = "valeur"
    elif case == "invalid-kind":
        scenario["steps"][0]["kind"] = "web"
    elif case == "invalid-status":
        scenario["steps"][0]["status"] = "unknown"
    elif case == "missing-passage":
        del scenario["steps"][0]["passage"]
    elif case == "query-url":
        scenario["steps"] = [{
            "call_id": "query-1",
            "kind": "query",
            "subquestion_id": "q1",
            "status": "success",
            "url": "https://docs.test/a",
        }]
    elif case == "error-passage":
        scenario["steps"][0]["status"] = "error"
    elif case == "future-date":
        scenario["steps"][0]["accessed_at"] = "2999-01-01T00:00:00+00:00"
    elif case == "surrogate-passage":
        scenario["steps"][0]["passage"] = "\ud800"
    with pytest.raises(ValueError):
        run_synthetic_scenario(scenario, POLICY)


def test_existing_declaration_conflicts_are_reused() -> None:
    scenario = _composition_scenario(required=2, review=False)
    scenario["steps"][1]["url"] = scenario["steps"][0]["url"]
    with pytest.raises(ValueError, match="déclarations divergentes"):
        run_synthetic_scenario(scenario, POLICY)


@pytest.mark.parametrize("path", ["direct", "synthetic"])
@pytest.mark.parametrize("order", ["recent-first", "old-first"])
@pytest.mark.parametrize("aged", [False, True])
def test_duplicate_freshness_is_conservative_in_both_orders_and_paths(
    tmp_path: Path,
    path: str,
    order: str,
    aged: bool,
) -> None:
    now = datetime.now(UTC)
    recent = (now - timedelta(hours=1)).isoformat()
    older = (now - timedelta(hours=48 if aged else 2)).isoformat()
    dates = [recent, older] if order == "recent-first" else [older, recent]
    passage = "Passage identique"
    sources = [
        {
            "url": "https://docs.test/a",
            "accessed_at": stamp,
            "subquestion_id": "q1",
            "passage": passage,
            "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
            "source_kind": "primary",
            "independence_id": "docs",
        }
        for stamp in dates
    ]
    plan = {
        "question": "Audit",
        "subquestions": [{"id": "q1", "question": "Q1"}],
        "max_receipts": 2,
        "required_independent_sources": 2,
    }
    intake = tmp_path / "intake.md"
    intake.write_text("Contenu local", encoding="utf-8")
    project = create_project(
        ROOT,
        tmp_path / "runtime",
        "freshness",
        "Freshness",
        intake_items=[intake],
    )
    if path == "direct":
        note = store_note(
            ROOT,
            project,
            "Direct",
            "FreshnessDuplicate",
            kind="research",
            sources=sources,
            research_plan=plan,
        )
    else:
        scenario_plan = {**plan, "max_calls": 2}
        steps = [
            {
                "call_id": f"fetch-{index}",
                "kind": "fetch",
                "subquestion_id": "q1",
                "status": "success",
                "url": source["url"],
                "accessed_at": source["accessed_at"],
                "passage": passage,
                "source_kind": "primary",
                "independence_id": "docs",
            }
            for index, source in enumerate(sources)
        ]
        result = run_synthetic_scenario(
            {
                "scenario_id": "FRESHNESS-DUPLICATE",
                "research_plan": scenario_plan,
                "steps": steps,
            },
            POLICY,
        )
        assert result["research_call_budget"]["calls_used"] == 2
        assert len(result["sources"]) == 1
        note = store_note(
            ROOT,
            project,
            "Synthetic",
            "FreshnessDuplicate",
            kind="research",
            sources=result["sources"],
            research_plan=result["research_plan"],
            research_calls=result["research_calls"],
        )

    build_index(ROOT, project)
    relative = note.relative_to(project).as_posix()
    hit = next(
        item
        for item in search(ROOT, project, "FreshnessDuplicate")
        if item["path"] == relative
    )

    assert hit["stale"] is aged
    assert read_json(note)["sources"][0]["accessed_at"] == min(dates)
