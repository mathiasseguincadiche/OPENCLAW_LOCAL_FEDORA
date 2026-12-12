"""D08 tests use synthetic metadata, not a real Fedora installation or native exports."""
from pathlib import Path

import pytest

from clawfedora import drawio_offline_acceptance as d08

ROOT = Path(__file__).resolve().parents[1]


def test_plan_and_coverage_include_absence_and_ambiguous_names() -> None:
    plan = d08.plan(ROOT)
    assert len(plan["cases"]) == 27
    assert all(row["state"] == "NOT_RUN" for row in plan["cases"])
    assert plan["native_qualification"] is False
    cases = {"test": {"queries": {"0": "pod", "1": "missing", "2": "switch"}}}
    rows = [
        {"id": "a", "terms": ["pod"], "origin": "compiled_stencil"},
        {"id": "b", "terms": ["switch"], "origin": "compiled_stencil"},
        {"id": "c", "terms": ["switch"], "origin": "image_path"},
    ]
    raw = [
        {"id": "a", "family": "mxgraph.k8s", "title": "Pod"},
        {"id": "b", "family": "mxgraph.network", "title": "Switch"},
        {"id": "d", "family": "mxgraph.network", "title": "Switch"},
    ]
    result = d08.coverage(cases, {"rows": rows}, raw)
    assert [row["registry_candidates"] for row in result] == [1, 0, 0]
    assert [row["matches"] for row in result] == [1, 0, 2]
    assert result[2]["state"] == "NO_ELIGIBLE_STENCIL"


def test_case_reports_missing_nodes_and_formats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def inspect(*_args: object) -> dict[str, str]:
        return {"format": "png", "assessment": "EXPORT_BYTES_AND_CURRENT_SELECTION_MATCH"}

    monkeypatch.setattr(d08, "inspect_export", inspect)
    report = d08.review_case(tmp_path, tmp_path, "kubernetes", "light",
                             [{"node_index": 3, "view_index": 0}], ["a" * 32])
    assert report["missing_formats"] == ["pdf", "svg"]
    assert report["missing_technology_nodes"] == ["1", "2"]
    assert report["native_qualification"] is False
    with pytest.raises(ValueError):
        d08.review_case(tmp_path, tmp_path, "kubernetes", "light",
                        [{"node_index": 0, "view_index": 0}], ["a" * 32])
