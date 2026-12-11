"""Check that the E00 notebook mirrors the actual plan and E02 cases remain explicit."""
from __future__ import annotations

import json
import re
from pathlib import Path

from clawfedora.acceptance_campaign import STAGES

ROOT = Path(__file__).resolve().parents[1]


def test_e00_notebook_matches_native_plan() -> None:
    notebook = (ROOT / "docs/validation/EXCELLENCE_E00_CARNET.md").read_text(
        encoding="utf-8"
    )
    rows = re.findall(
        r"^\| ([a-z-]+) \| \[Procédure\]\(\.\./([^)]*)\) \| [^|]+ "
        r"\| NOT_RUN \| — \|$",
        notebook, re.M,
    )
    assert rows == [(stage[0], stage[2]) for stage in STAGES]
    assert "NOT_END_TO_END_QUALIFIED" in notebook
    assert "C11 physique | NOT_RUN" in notebook
    assert "C12 physique | NOT_RUN" in notebook


def test_e02_corpus_covers_research_and_negative_boundaries() -> None:
    corpus = json.loads(
        (ROOT / "docs/exemples/excellence-e02-recherche.example.json").read_text(
            encoding="utf-8"
        )
    )
    assert corpus["classification"] == "synthetic_public"
    assert corpus["status"] == "NOT_RUN"
    cases = corpus["cases"]
    positives = [case for case in cases if case["environment"] == "public_research"]
    negatives = [case for case in cases if case["environment"] == "controlled_negative"]
    assert len(positives) >= 10 and len(negatives) >= 4
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["kind"] for case in positives} >= {
        "version", "compatibility", "comparison", "incident", "contradiction", "pdf",
        "repository", "freshness",
    }
    assert {case["kind"] for case in negatives} >= {
        "inaccessible", "injection", "private_mode", "budget",
    }
    for case in cases:
        assert case["status"] == "NOT_RUN"
        assert len(case["question"]) >= 20 and len(case["expected_review"]) >= 20
