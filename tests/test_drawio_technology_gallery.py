"""D06: all fictitious graphs and variants are reproducible, not native evidence."""
import json
from pathlib import Path

import pytest

from clawfedora.diagram_layouts import _absolute, inline_label_width
from clawfedora.drawio import _document
from clawfedora.drawio_agent_catalog import run, store_snapshot
from clawfedora.drawio_catalog_cache import _sha
from clawfedora.drawio_technology_gallery import VARIANTS, prepare, reference, references

ROOT = Path(__file__).resolve().parents[1]


def test_all_technology_reference_variants_are_generic(tmp_path: Path) -> None:
    cases = references(ROOT)
    assert len(cases) == 9
    for case in cases:
        original, _ = reference(ROOT, case, "light")
        for variant in VARIANTS:
            graph, item = reference(ROOT, case, variant)
            for key in (
                "nodes", "edges", "node_types", "edge_labels", "edge_types", "boundary_paths",
                "alt_description", "audience",
            ):
                assert original.get(key) == graph.get(key)
            assert all(int(node) < len(graph["nodes"]) for node in item["queries"])
            artifacts = prepare(ROOT, tmp_path, case, variant)
            assert artifacts == prepare(ROOT, tmp_path, case, variant)
            manifest = json.loads(artifacts["manifest.json"])
            assert manifest["native_rendering"] == "NOT_TESTED"
            assert "numbered_marker_conflicts" in manifest["geometry"]
            assert "inline_label_conflicts" in manifest["geometry"]
            assert manifest["publication"] == "NOT_AUTHORIZED"
            assert manifest["drawio_sha256"] == _sha(artifacts["generic.drawio"])
            if variant == "mobile":
                reading = manifest["publication_review"]["target_readability"]
                assert reading["width_px"] == 375
                assert reading["min_text_px"] >= 11, (case, reading)
                assert reading["texts_below_11px"] == 0
            page = _document(artifacts["generic.drawio"].decode()).find("diagram")
            assert page is not None
            assert page.get("clawfedoraNativeCandidate") is None
            assert page.get("clawfedoraAudience") == "private"


def test_gallery_selection_is_explicit_and_variant_bound(tmp_path: Path) -> None:
    lock = json.loads((ROOT / "config/drawio/desktop-release-lock.json").read_bytes())
    commit = lock["core_submodule_commit"]
    identifier = "a" * 64
    store_snapshot(tmp_path, {
        "schema": 1, "assessment": "METADATA_ONLY", "core_commit": commit,
        "rows": [{
            "id": identifier, "title": "Pod", "family": "Kubernetes",
            "origin": "compiled_stencil", "revision": commit, "terms": ["kubernetes", "pod"],
        }],
    })
    search = run(tmp_path, {"operation": "search", "query": "kubernetes pod"})
    selection = {
        "id": identifier, "catalog_sha256": search["catalog_sha256"],
        "view_index": 0, "node_index": 3, "node_type": "service",
    }
    light = prepare(ROOT, tmp_path, "kubernetes", "light", [selection])
    mobile = prepare(ROOT, tmp_path, "kubernetes", "mobile", [selection])
    light_report = json.loads(light["manifest.json"])
    mobile_report = json.loads(mobile["manifest.json"])
    assert light_report["selection"]["state"] == "OPERATOR_REVIEW_REQUIRED"
    assert light_report["selection"]["plan_sha256"] != mobile_report["selection"]["plan_sha256"]
    assert light_report["native_rendering"] == "NOT_TESTED"
    assert json.loads(light["requests.json"]) == {"selections": [selection]}
    assert light["generic.drawio"] == prepare(
        ROOT, tmp_path, "kubernetes", "light",
    )["generic.drawio"]
    with pytest.raises(ValueError):
        prepare(ROOT, tmp_path, "kubernetes", "light",
                [{**selection, "node_index": 0, "node_type": "person"}])
    with pytest.raises(ValueError):
        prepare(ROOT, tmp_path, "../unknown", "light")


@pytest.mark.parametrize("variant", ["light", "dark"])
def test_network_reserves_cross_boundary_corridor(tmp_path: Path, variant: str) -> None:
    artifacts = prepare(ROOT, tmp_path, "reseau", variant)
    manifest = json.loads(artifacts["manifest.json"])
    page = _document(artifacts["generic.drawio"].decode()).find("diagram")
    assert page is not None
    vertices = {cell.attrib["id"]: cell for cell in page.findall("mxGraphModel/root/mxCell")
                if cell.get("vertex") == "1"}
    frame = _absolute(vertices["group0"], vertices)
    firewall = _absolute(vertices["n1"], vertices)
    assert firewall[0] - (frame[0] + frame[2]) >= inline_label_width("Demande") + 40
    assert vertices["n0"].get("parent") == "group0"
    assert vertices["n1"].get("parent") == "1"
    edges = page.findall("mxGraphModel/root/mxCell[@edge='1']")
    assert [(edge.get("source"), edge.get("target"), edge.get("value")) for edge in edges] == [
        ("n0", "n1", "Demande"), ("n1", "n2", "Si autorisé"), ("n2", "n3", "Relais"),
    ]
    geometry = manifest["geometry"]
    assert not geometry["node_overlaps"] and not geometry["edge_through_nodes"]
    assert not geometry["boundary_overlaps"] and not geometry["boundary_containment"]
    assert not geometry["numbered_marker_conflicts"]


def test_d06_boundary_retry_keeps_base_geometry_and_no_unresolved_markers(tmp_path: Path) -> None:
    for case in references(ROOT):
        for variant in VARIANTS:
            artifacts = prepare(ROOT, tmp_path, case, variant)
            geometry = json.loads(artifacts["manifest.json"])["geometry"]
            for key in (
                "node_overlaps", "edge_through_nodes", "non_orthogonal_edges",
                "boundary_containment", "boundary_overlaps", "boundary_header_crossings",
                "edge_crossings", "edge_shared_segments", "inline_label_conflicts",
                "numbered_marker_conflicts",
            ):
                assert not geometry.get(key), (case, variant, key, geometry.get(key))
