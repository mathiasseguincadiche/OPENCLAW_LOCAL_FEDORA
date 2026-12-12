"""D08 tests use synthetic metadata, not a real Fedora installation or native exports."""
import hashlib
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


def test_pinned_resource_bytes_and_symlink_refusal(tmp_path: Path) -> None:
    raw = b"synthetic resource"
    path = tmp_path / "asset.svg"
    path.write_bytes(raw)
    record = {
        "bytes": len(raw),
        "git_blob_sha1": hashlib.sha1(
            f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False,
        ).hexdigest(),
    }
    assert d08._blob(tmp_path, "asset.svg", record) == len(raw)
    path.write_bytes(b"x" * len(raw))
    with pytest.raises(ValueError, match="divergents"):
        d08._blob(tmp_path, "asset.svg", record)
    path.unlink()
    path.symlink_to(tmp_path / "other.svg")
    with pytest.raises(ValueError):
        d08._blob(tmp_path, "asset.svg", record)


def test_preflight_distinguishes_index_readiness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(d08, "_target", lambda *_: {"fedora": "45"})
    monkeypatch.setattr(d08, "verify_rpm", lambda *_: {"assessment": "fixture"})
    for state, expected in (
        ("INDEX_NOT_INSTALLED", "INDEX_REQUIRES_OPERATOR_ACTION"),
        ("INSTALLED_INDEX_DIVERGENT", "INDEX_REQUIRES_OPERATOR_ACTION"),
        ("INSTALLED_INDEX_MATCHES_LOCAL_INPUTS", "READY_FOR_CASE_TESTS"),
    ):
        monkeypatch.setattr(d08, "verify_catalog", lambda *_, s=state: {"index_state": s})
        report = d08.preflight(tmp_path, tmp_path, tmp_path, "sha256:" + "a" * 64)
        assert report["assessment"] == expected
        assert report["native_qualification"] is False
        assert report["publication"] == "NOT_AUTHORIZED"
