"""F03c: fixed corpus eligibility and exact-edit metrics, without a real engine."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

from clawfedora.document_grammar_engine import SYNTHETIC_PLAN_SHA256
from clawfedora.document_grammar_review import _json, _sha

PROBE = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/grammar_local_probe.py")
)


def test_synthetic_corpus_exact_eligibility() -> None:
    baseline, holdout = PROBE["CORPUS"], PROBE["HOLDOUT"]
    source, plan, mapping = PROBE["build_corpus"](baseline + holdout)
    assert _sha(_json(plan)) == SYNTHETIC_PLAN_SHA256
    assert len(baseline) == 8 and len(holdout) == 18
    assert len(plan["segments"]) == len(mapping) == 16
    assert len(set(mapping.values())) == 16
    assert set(mapping) == {case[0] for case in baseline + holdout if case[3]}
    selected = "\n".join(segment["text"] for segment in plan["segments"])
    for marker in ("Orme", "systemctl", "example.org", "30 secondes", "PostgreSQL"):
        assert marker in source and marker not in selected


@pytest.mark.parametrize("eligible", [True, False])
def test_synthetic_unexpected_eligibility_is_refused(eligible: bool) -> None:
    source = "sudo systemctl status" if eligible else "Le serveur répond."
    with pytest.raises(ValueError, match="eligibility"):
        PROBE["build_corpus"]((("fixture", source, None, eligible),))


def test_exact_edit_requires_correct_location_and_counts_duplicates_once_per_case() -> None:
    cases = (
        ("error", "Il répond et il répond.", "Il répond et il répondent.", True),
        ("missed", "Les services répond.", "Les services répondent.", True),
        ("control", "Le service répond.", None, True),
        ("protected", "Le projet Orme.", None, False),
    )
    mapping = {"error": "p1", "missed": "p3", "control": "p5"}

    def signal(segment: str, start: int, end: int, rule: str) -> dict[str, object]:
        return {
            "segment_id": segment, "start_offset": start, "end_offset": end,
            "rule": rule, "replacements": ["répondent"],
        }

    # The same replacement at the first occurrence is wrong; the second is exact.
    signals = [
        signal("p1", 3, 9, "WRONG_LOCATION"),
        signal("p1", 16, 22, "EXACT"),
        signal("p1", 16, 22, "EXACT_DUPLICATE"),
        signal("p3", 0, 3, "WRONG_LOCATION"),
        signal("p5", 11, 17, "CONTROL_SIGNAL"),
    ]
    report = PROBE["observations"](cases, mapping, {"suggestions": signals})
    assert report["expected_edit_cases"] == 2
    assert report["expected_edit_cases_found"] == 1
    assert report["control_cases_with_signals"] == 1
    assert report["protected_cases"] == 1
    assert report["unclassified_signals"] == 3
    assert report["cases"][0]["exact_edit_signals"] == 2
    assert report["cases"][1]["expected_edit_seen"] is False
    assert all(row["human_verdict"] == "NOT_EVALUATED" for row in report["cases"])
    assert "répondent" not in str(report)
    assert "Orme" not in str(report)


def test_no_signal_is_a_miss_not_a_qualification() -> None:
    cases = (("error", "Les services répond.", "Les services répondent.", True),)
    report = PROBE["observations"](cases, {"error": "p1"}, {"suggestions": []})
    assert report["expected_edit_cases_found"] == 0
    assert report["cases"][0]["human_verdict"] == "NOT_EVALUATED"
