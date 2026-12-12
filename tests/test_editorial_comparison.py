"""R14: private paired inputs, evidence declarations and no fabricated qualification."""
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_review import BLOCKERS
from clawfedora.editorial_comparison import CRITERIA, briefs, evaluate, prepare

ROOT = Path(__file__).resolve().parents[1]


def _write(root: Path, name: str, raw: bytes) -> str:
    path = root / name
    path.write_bytes(raw)
    path.chmod(0o600)
    return hashlib.sha256(raw).hexdigest()


def _pair(root: Path) -> None:
    root.chmod(0o700)
    brief = briefs(ROOT)["cours"]["brief"]
    conditions = _write(root, "conditions.json", json.dumps({
        "model": "fixture", "generation": "fixture", "sources": "brief",
        "collaboration": "fixture",
    }).encode())
    before = _write(root, "baseline.md", b"# Cours\n\nUn exemple fictif.")
    after = _write(root, "candidate.md", b"# Cours\n\nUn exemple plus precis.")
    _write(root, "pair.json", json.dumps({
        "schema": 1, "case": "cours", "section": 1,
        "brief_sha256": hashlib.sha256(brief.encode()).hexdigest(),
        "baseline_commit": "a" * 40, "candidate_commit": "b" * 40,
        "conditions_sha256": conditions, "baseline_sha256": before, "candidate_sha256": after,
    }).encode())


def test_comparison_rejects_changed_inputs(tmp_path: Path) -> None:
    assert len(briefs(ROOT)) == 6
    _pair(tmp_path)
    report = prepare(ROOT, tmp_path)
    assert report["editorial_score"] is None
    assert report["human_review"] == "NOT_RUN"
    assert report["revision_signals"]["hunk_count"] > 0
    assert "Un exemple" not in json.dumps(report)
    _write(tmp_path, "candidate.md", b"changed")
    with pytest.raises(ValueError, match="modifié"):
        prepare(ROOT, tmp_path)


def test_declared_blocker_never_becomes_qualification(tmp_path: Path) -> None:
    _pair(tmp_path)
    prepared = prepare(ROOT, tmp_path)
    form: dict[str, Any] = {
        "schema": 1, "pair_sha256": prepared["pair_sha256"], "independent_review_declared": True,
        "criteria": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in CRITERIA},
        "blockers": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in BLOCKERS},
    }
    digest = _write(tmp_path, "observation.txt", b"synthetic observation, not real qualification")
    form["blockers"]["technical_error"] = {
        "verdict": "PRESENT", "evidence": {"file": "observation.txt", "sha256": digest},
    }
    _write(tmp_path, "review.json", json.dumps(form).encode())
    result = evaluate(ROOT, tmp_path)
    assert result["assessment"] == "DECLARED_BLOCKER_PRESENT"
    assert result["editorial_score"] is None and not result["publication_approved"]
    assert result["independence_verified"] is False
    _write(tmp_path, "observation.txt", b"tampered")
    with pytest.raises(ValueError):
        evaluate(ROOT, tmp_path)


def test_not_evaluated_review_is_not_complete(tmp_path: Path) -> None:
    _pair(tmp_path)
    prepared = prepare(ROOT, tmp_path)
    form = {
        "schema": 1, "pair_sha256": prepared["pair_sha256"], "independent_review_declared": False,
        "criteria": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in CRITERIA},
        "blockers": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in BLOCKERS},
    }
    _write(tmp_path, "review.json", json.dumps(form).encode())
    assert evaluate(ROOT, tmp_path)["assessment"] == "DECLARED_REVIEW_INCOMPLETE"
