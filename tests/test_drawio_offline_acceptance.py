"""D08 tests use synthetic metadata, not a real Fedora installation or native exports."""
import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

from clawfedora import drawio_offline_acceptance as d08
from clawfedora.drawio_agent_catalog import store_snapshot
from clawfedora.drawio_native_index import PREFIX
from clawfedora.drawio_unified_index import IMAGE_PREFIX, NOTICE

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
    assert [row["coverage_reason"] for row in result] == [
        "UNIQUE_REGISTRY_CANDIDATE", "NO_METADATA_MATCH",
        "STENCIL_NAME_AMBIGUOUS_OR_UNSUPPORTED",
    ]
    metadata_only = d08.coverage(
        {"test": {"queries": {"0": "switch"}}}, {"rows": [rows[2]]}, raw,
    )
    assert metadata_only[0]["coverage_reason"] == "METADATA_ONLY_OTHER_ORIGINS"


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


def test_catalogue_preflight_reconstructs_real_pipeline_with_synthetic_inputs(tmp_path: Path) -> None:
    # Exercise all readers together with original miniature fixtures, not upstream artwork.
    repo = tmp_path / "repo"
    config = repo / "config/drawio"
    config.mkdir(parents=True)
    source = tmp_path / "core"
    desktop_raw = (ROOT / "config/drawio/desktop-release-lock.json").read_bytes()
    commit = json.loads(desktop_raw)["core_submodule_commit"]
    (config / "desktop-release-lock.json").write_bytes(desktop_raw)
    (config / "technology-gallery.json").write_bytes(
        (ROOT / "config/drawio/technology-gallery.json").read_bytes()
    )

    def resource(relative: str, raw: bytes) -> dict[str, object]:
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
        return {"path": relative, "bytes": len(raw), "git_blob_sha1": digest.hexdigest()}

    palette = resource(
        f"{PREFIX}Sidebar-Network.js",
        b"this.createVertexTemplateEntry(s + 'opaque', 50, 50, '', 'Firewall', "
        b"null, null, this.getTagsForStencil(gn, 'security firewall', dt).join(' ')),\n",
    )
    ops = bytes([0, 1, 0, 0, 3, 1, 0, 0, 255])
    strings = b"shapes\0name\0mxgraph.synthetic\0shape\0Firewall\0"
    streams = (ops, b"", b"", b"", strings)
    raw = struct.pack(">5I", *(len(stream) for stream in streams)) + b"".join(streams)
    encoder = zlib.compressobj(wbits=-15)
    payload = base64.b64encode(encoder.compress(raw) + encoder.flush())
    bundle = resource("src/main/webapp/js/stencils.min.js",
                      b"f['synthetic.xml'] = '" + payload + b"';\n")
    image_path = "network/Firewall.svg"
    image = resource(IMAGE_PREFIX + image_path, b'<svg xmlns="http://www.w3.org/2000/svg"/>')
    notice = resource(NOTICE, b"Original synthetic test notice, not upstream license.")
    lock = {
        "schema": 1, "assessment": "PINNED_SOURCE_METADATA_ONLY", "core_commit": commit,
        "palettes": [{**palette, "family": "Network"}],
        "unindexed_resources": {
            "image_file_count": 1, "stencil_bundle": bundle, "stencil_notice": notice,
        },
    }
    (config / "native-palette-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    manifest = {"schema": 1, "assessment": "SOURCE_PATH_METADATA_ONLY", "core_commit": commit,
                "images": [{**image, "path": image_path}]}
    (config / "native-image-inventory.json").write_text(json.dumps(manifest), encoding="utf-8")
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    report = d08.verify_catalog(repo, runtime, source)
    assert report["index_state"] == "INDEX_NOT_INSTALLED"
    evidence = d08.source_coverage(repo, source, "a" * 40)
    assert evidence["catalogue"] == report
    assert evidence["tested_commit"] == "a" * 40
    assert evidence["native_qualification"] is False
    assert evidence["native_rendering"] == "NOT_TESTED"
    assert evidence["target_workstation"] == "NOT_TESTED"
    assert evidence["publication"] == "NOT_AUTHORIZED"
    assert sum(evidence["query_reasons"].values()) == report["query_count"]
    digest = evidence.pop("report_sha256")
    assert digest == d08._sha(d08._canonical(evidence))
    with pytest.raises(ValueError, match="révision"):
        d08.source_coverage(repo, source, "main")
    assert report["image_files_verified"] == report["stencil_collections"] == 1
    assert report["entries_by_origin"] == {
        "compiled_stencil": 1, "image_path": 1, "native_palette": 1,
    }
    assert any(q["registry_candidates"] == 1 for q in report["queries"])
    desktop = json.loads(desktop_raw)
    native = d08.build_native_index(lock, desktop, source)
    images = d08.image_entries(manifest, commit)
    stencils = d08.stencil_entries(d08.verified_bundle(lock, source), commit)
    index = d08.snapshot(native, images, stencils, None)
    target = store_snapshot(runtime, index)
    checked = d08.verify_catalog(repo, runtime, source)
    assert checked["index_state"] == "INSTALLED_INDEX_MATCHES_LOCAL_INPUTS"
    assert checked["catalog_sha256"] == report["catalog_sha256"]
    target.unlink()
    index["rows"].pop()
    store_snapshot(runtime, index)
    assert d08.verify_catalog(repo, runtime, source)["index_state"] == "INSTALLED_INDEX_DIVERGENT"
    (source / (IMAGE_PREFIX + image_path)).write_bytes(b"tampered")
    with pytest.raises(ValueError):
        d08.verify_catalog(repo, runtime, source)
