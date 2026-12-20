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
