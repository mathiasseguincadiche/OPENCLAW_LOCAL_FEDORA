from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from clawfedora.cli import main
from clawfedora.project_common import read_json
from clawfedora.project_intake import create_project

ROOT = Path(__file__).resolve().parents[1]


def test_project_selftest_runs_complete_offline_cycle(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--root", str(ROOT), "project", "selftest"]) == 0
    output = capsys.readouterr().out
    assert '"verdict": "PASS"' in output
    assert '"status": "COMPLETE"' in output


def test_project_research_accepts_offline_plan(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_args: None)
    intake = tmp_path / "source.md"
    intake.write_text("# Source\nContenu synthétique.\n", encoding="utf-8")
    runtime = tmp_path / "runtime"
    project = create_project(ROOT, runtime, "research-plan", "Recherche", intake_items=[intake])
    passage = "Passage de la sous-question."
    request = tmp_path / "research.json"
    request.write_text(
        json.dumps({
            "title": "Recherche planifiée",
            "text": "Texte de la recherche.",
            "research_plan": {
                "question": "Question principale",
                "subquestions": [{"id": "q1", "question": "Première question"}],
                "max_receipts": 1,
                "required_independent_sources": 1,
            },
            "sources": [{
                "url": "https://example.org/source",
                "accessed_at": "2024-01-01T00:00:00+00:00",
                "subquestion_id": "q1",
                "source_kind": "primary",
                "independence_id": "documentation",
                "passage": passage,
                "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
            }],
        }),
        encoding="utf-8",
    )

    assert main([
        "--root",
        str(ROOT),
        "project",
        "research",
        "--runtime-root",
        str(runtime),
        "--project-id",
        "research-plan",
        "--file",
        str(request),
    ]) == 0
    capsys.readouterr()
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    stored = read_json(notes[0])
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert stored["research_coverage"]["web_fetch_verification"] == "NOT_RUN"
    assert stored["research_independence"]["status"] == "DECLARED_SATISFIED"
    assert stored["research_independence"]["web_fetch_verification"] == "NOT_RUN"


def test_project_research_accepts_offline_contradiction_review(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_args: None)
    intake = tmp_path / "source.md"
    intake.write_text("# Source\nContenu synthétique.\n", encoding="utf-8")
    runtime = tmp_path / "runtime"
    project = create_project(
        ROOT,
        runtime,
        "research-contradictions",
        "Recherche",
        intake_items=[intake],
    )
    sources = []
    for group, stance, url in (
        ("docs", "supports", "https://docs.example/source"),
        ("vendor", "contradicts", "https://vendor.example/source"),
    ):
        passage = f"Passage déclaré {stance}."
        sources.append({
            "url": url,
            "accessed_at": "2024-01-01T00:00:00+00:00",
            "subquestion_id": "q1",
            "source_kind": "primary",
            "independence_id": group,
            "claim_id": "validate-deployment",
            "claim_stance": stance,
            "passage": passage,
            "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
        })
    request = tmp_path / "research-contradictions.json"
    request.write_text(
        json.dumps({
            "title": "Recherche contradictoire",
            "text": "Texte de la recherche.",
            "research_plan": {
                "question": "Question principale",
                "subquestions": [{"id": "q1", "question": "Première question"}],
                "max_receipts": 2,
                "required_independent_sources": 2,
                "contradiction_review": True,
            },
            "sources": sources,
        }),
        encoding="utf-8",
    )

    assert main([
        "--root",
        str(ROOT),
        "project",
        "research",
        "--runtime-root",
        str(runtime),
        "--project-id",
        "research-contradictions",
        "--file",
        str(request),
    ]) == 0
    capsys.readouterr()
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    stored = read_json(notes[0])
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert stored["research_independence"]["status"] == "DECLARED_SATISFIED"
    report = stored["research_contradictions"]
    assert report["status"] == "DECLARED_CONTRADICTION_PRESENT"
    assert report["subquestions"][0]["claims"][0]["status"] == "DECLARED_CONTESTED"
    assert report["semantic_detection"] == "NOT_RUN"
    assert report["resolution"] == "NOT_RUN"
    assert report["web_fetch_verification"] == "NOT_RUN"


def test_project_research_accepts_offline_call_budget(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_args: None)
    intake = tmp_path / "source.md"
    intake.write_text("# Source\nContenu synthétique.\n", encoding="utf-8")
    runtime = tmp_path / "runtime"
    project = create_project(
        ROOT,
        runtime,
        "research-calls",
        "Recherche",
        intake_items=[intake],
    )
    passage = "Passage de la sous-question."
    request = tmp_path / "research-calls.json"
    request.write_text(
        json.dumps({
            "title": "Recherche avec appels déclarés",
            "text": "Texte de la recherche.",
            "research_plan": {
                "question": "Question principale",
                "subquestions": [{"id": "q1", "question": "Première question"}],
                "max_receipts": 1,
                "max_calls": 2,
            },
            "sources": [{
                "url": "https://example.org/source",
                "accessed_at": "2024-01-01T00:00:00+00:00",
                "subquestion_id": "q1",
                "passage": passage,
                "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
            }],
            "research_calls": [
                {
                    "call_id": "query-1",
                    "kind": "query",
                    "subquestion_id": "q1",
                    "outcome": "DECLARED_SUCCEEDED",
                },
                {
                    "call_id": "fetch-2",
                    "kind": "fetch",
                    "subquestion_id": "q1",
                    "outcome": "DECLARED_FAILED",
                },
            ],
        }),
        encoding="utf-8",
    )

    assert main([
        "--root",
        str(ROOT),
        "project",
        "research",
        "--runtime-root",
        str(runtime),
        "--project-id",
        "research-calls",
        "--file",
        str(request),
    ]) == 0
    capsys.readouterr()
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    stored = read_json(notes[0])
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    report = stored["research_call_budget"]
    assert report["status"] == "RECEIPTS_COVERED"
    assert report["calls_used"] == 2
    assert report["max_calls"] == 2
    assert report["budget_exhausted"] is True
    assert report["queries_used"] == 1
    assert report["fetches_used"] == 1
    assert report["outcomes"] == {
        "DECLARED_SUCCEEDED": 1,
        "DECLARED_FAILED": 1,
    }
    assert report["web_fetch_verification"] == "NOT_RUN"
    assert len(stored["research_calls"]) == 2


def test_project_research_rejects_null_call_journal(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_args: None)
    intake = tmp_path / "source.md"
    intake.write_text("# Source\nContenu synthétique.\n", encoding="utf-8")
    runtime = tmp_path / "runtime"
    project = create_project(
        ROOT,
        runtime,
        "research-null-calls",
        "Recherche",
        intake_items=[intake],
    )
    passage = "Passage de la sous-question."
    request = tmp_path / "research-null-calls.json"
    request.write_text(
        json.dumps({
            "title": "Journal nul",
            "text": "Texte de la recherche.",
            "research_plan": {
                "question": "Question principale",
                "subquestions": [{"id": "q1", "question": "Première question"}],
                "max_receipts": 1,
            },
            "sources": [{
                "url": "https://example.org/source",
                "accessed_at": "2024-01-01T00:00:00+00:00",
                "subquestion_id": "q1",
                "passage": passage,
                "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
            }],
            "research_calls": None,
        }),
        encoding="utf-8",
    )

    assert main([
        "--root",
        str(ROOT),
        "project",
        "research",
        "--runtime-root",
        str(runtime),
        "--project-id",
        "research-null-calls",
        "--file",
        str(request),
    ]) == 2
    assert "journal d'appels sans budget" in capsys.readouterr().out
    assert not list((project / "context/knowledge/notes").glob("*.json"))
