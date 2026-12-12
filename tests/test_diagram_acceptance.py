"""Regression receipt for G08, with no synthetic native verdict."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from clawfedora.diagram_acceptance import verify_gallery
from clawfedora.diagram_gallery import render_gallery

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


@pytest.fixture(scope="module")
def gallery() -> dict[str, str]:
    return render_gallery(ROOT)


def test_all_pairs_and_variants_have_revision_bound_receipts(gallery: dict[str, str]) -> None:
    report = verify_gallery(gallery, COMMIT)
    assert report["tested_commit"] == COMMIT
    assert report["pair_count"] == 15
    assert report["mobile_architecture_graph_preserved"]
    assert report["assessment"] == "G08_SYNTHETIC_REGRESSION_PASS"
    assert report["theme_structure_preserved"] and report["mobile_card_values_preserved"]
    assert report["native_visual_review"] == report["human_comprehension"] == "NOT_RUN"
    assert report["target_workstation"] == "NOT_TESTED" and report["score"] is None
    assert not report["remote_actions_executed"]
    assert report["comparison"]["assessment"] == "LITERAL_SUBSET_MATCH"
    assert all(pair["pair_matches"] for pair in report["pairs"].values())


@pytest.mark.parametrize("problem", ["missing", "extra", "modified", "false_native", "commit"])
def test_invalid_or_tampered_gallery_is_refused(gallery: dict[str, str], problem: str) -> None:
    candidate = dict(gallery)
    commit = COMMIT
    if problem == "missing":
        del candidate["presentation.svg"]
    elif problem == "extra":
        candidate["other.svg"] = candidate["presentation.svg"]
    elif problem == "modified":
        candidate["presentation.svg"] += " "
    elif problem == "false_native":
        manifest = json.loads(candidate["manifest.json"])
        manifest["human_review"] = "PASS"
        candidate["manifest.json"] = json.dumps(manifest)
    else:
        commit = "main"
    with pytest.raises(ValueError):
        verify_gallery(candidate, commit)
