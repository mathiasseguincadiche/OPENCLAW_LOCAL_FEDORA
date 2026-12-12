"""Native source candidate changes only approved styles; no native render is claimed."""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

from clawfedora import drawio_native_candidate
from clawfedora.agent_tools import diagram
from clawfedora.drawio import _document, export_page_svg
from clawfedora.drawio_agent_catalog import run, store_snapshot
from clawfedora.drawio_native_candidate import _apply, prepare_candidate
from clawfedora.drawio_selection_plan import assess, store_approval
from clawfedora.drawio_stencil_metadata import stencil_entries

COMMIT = "a" * 40


def test_native_candidate_preserves_graph_and_refuses_generic_preview() -> None:
    generic = diagram({
        "nodes": ["Firewall", "Service"], "node_types": ["security", "service"],
        "edges": [[0, 1]], "audience": "private",
    })["drawio"]
    review = {
        "plan_sha256": "b" * 64, "approval_sha256": "c" * 64,
        "plan": {"selections": [{
            "view_index": 0, "node_index": 0, "id": "d" * 64, "revision": COMMIT,
        }]},
    }
    entry: dict[str, Any] = {
        "id": "d" * 64, "family": "mxgraph.network", "title": "Firewall Icon",
        "collection": "network.xml",
    }
    candidate = _apply(generic, review, [entry], COMMIT, "e" * 64)
    assert candidate["graph_preserved"] is True
    assert candidate["native_rendering"] == "NOT_TESTED"
    assert candidate["publication"] == "NOT_AUTHORIZED"
    page = _document(candidate["drawio"]).find("diagram")
    assert page is not None
    cell = page.find("mxGraphModel/root/mxCell[@id='n0']")
    assert cell is not None
    assert cell.attrib["style"].startswith("shape=mxgraph.network.firewall_icon;")
    assert cell.attrib["value"] == "Firewall"
    with pytest.raises(ValueError, match="export natif"):
        export_page_svg(page)
    for entries in (
        [], [entry, {**entry, "id": "f" * 64}],
        [{**entry, "title": "Firewall;image=https://example.invalid"}],
    ):
        with pytest.raises(ValueError):
            _apply(generic, review, entries, COMMIT, "e" * 64)


def test_preparation_revalidates_approval_and_pinned_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[1]
    desktop_raw = (root / "config/drawio/desktop-release-lock.json").read_bytes()
    commit = json.loads(desktop_raw)["core_submodule_commit"]
    # Original, minimal shape-set fixture, not an actual vendor logo.
    ops = bytes([0, 1, 0, 0, 3, 1, 0, 0, 255])
    strings = b"shapes\0name\0mxgraph.synthetic\0shape\0Example\0"
    streams = (ops, b"", b"", b"", strings)
    raw = struct.pack(">5I", *(len(stream) for stream in streams)) + b"".join(streams)
    encoder = zlib.compressobj(wbits=-15)
    payload = base64.b64encode(encoder.compress(raw) + encoder.flush())
    bundle = b"f['synthetic.xml'] = '" + payload + b"';\n"
    blob = hashlib.sha1(f"blob {len(bundle)}\0".encode() + bundle, usedforsecurity=False)
    config = tmp_path / "config/drawio"
    config.mkdir(parents=True)
    (config / "desktop-release-lock.json").write_bytes(desktop_raw)
    relative = "src/main/webapp/js/stencils.min.js"
    source = tmp_path / "core"
    path = source / relative
    path.parent.mkdir(parents=True)
    path.write_bytes(bundle)
    lock = {
        "core_commit": commit,
        "unindexed_resources": {"stencil_bundle": {
            "path": relative, "bytes": len(bundle), "git_blob_sha1": blob.hexdigest(),
        }},
    }
    (config / "native-palette-lock.json").write_text(json.dumps(lock))
    monkeypatch.setattr(drawio_native_candidate, "REPO_ROOT", tmp_path)
    entry = stencil_entries(bundle, commit)["entries"][0]
    store_snapshot(tmp_path, {
        "schema": 1, "assessment": "METADATA_ONLY", "core_commit": commit,
        "rows": [{
            "id": entry["id"], "title": entry["title"], "family": entry["family"],
            "origin": "compiled_stencil", "revision": commit, "terms": ["example"],
        }],
    })
    search = run(tmp_path, {"operation": "search", "query": "example"})
    graph: dict[str, Any] = {
        "nodes": ["Example"], "node_types": ["service"], "audience": "private",
    }
    requests = [{
        "id": entry["id"], "catalog_sha256": search["catalog_sha256"],
        "view_index": 0, "node_index": 0, "node_type": "service",
    }]
    with pytest.raises(ValueError, match="accord"):
        prepare_candidate(tmp_path, graph, requests, source)
    review = assess(tmp_path, diagram(graph)["drawio"], requests)
    approval = {
        "schema": 1, "plan_sha256": review["plan_sha256"],
        "decision": "APPROVE_NATIVE_SELECTION_ONLY",
        "rights": [{
            "id": entry["id"], "audience": "private", "license": "synthetic fixture",
            "rights_reference": "test only", "notice": "not an asset", "decision": "PERMITTED",
        }],
    }
    approved = store_approval(tmp_path, review["plan"], approval)
    candidate = prepare_candidate(tmp_path, graph, requests, source)
    assert candidate["changes"][0]["registry_name"] == "mxgraph.synthetic.example"
    assert candidate["graph_preserved"] is True
    path.write_bytes(b"x" * len(bundle))
    with pytest.raises(ValueError, match="empreinte"):
        prepare_candidate(tmp_path, graph, requests, source)
    path.write_bytes(bundle)
    approved.unlink()
    with pytest.raises(ValueError, match="accord"):
        prepare_candidate(tmp_path, graph, requests, source)
