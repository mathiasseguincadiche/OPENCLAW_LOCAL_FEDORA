"""Fixed adapters extend only explicitly reviewed source candidates."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora import drawio_native_candidate
from clawfedora.agent_tools import diagram
from clawfedora.drawio import _document, export_page_svg
from clawfedora.drawio_agent_catalog import run, snapshot, store_snapshot
from clawfedora.drawio_fixed_adapters import (
    ADAPTERS,
    CORE,
    DOCKER_ID,
    DOCKER_PATH,
    INGRESS_ID,
    adapter_for,
    verify_adapter,
)
from clawfedora.drawio_native_index import index_palette
from clawfedora.drawio_offline_acceptance import coverage
from clawfedora.drawio_selection_plan import assess, store_approval

ROOT = Path(__file__).resolve().parents[1]


def _row(identifier: str) -> dict[str, Any]:
    recipe = ADAPTERS[identifier]
    return {
        "id": identifier, "origin": recipe["origin"], "title": recipe["title"],
        "family": recipe["family"], "revision": CORE,
        "terms": ["docker", "mscae"] if identifier == DOCKER_ID else ["ing", "ingress", "kubernetes"],
    }


def test_ingress_alias_is_scoped_to_the_reviewed_source_line() -> None:
    call = (
        b"this.createVertexTemplateEntry(s2 + 'icon2;prIcon=ing', w * 0.5, h * 0.48,"
        b" '', 'ING', null, null, this.getTagsForStencil(gn, 'ing', dt).join(' ')),\n"
    )
    palette = index_palette(b"\n" * 33 + call + call, "Kubernetes", CORE)
    assert palette["entries"][0]["id"] == INGRESS_ID
    assert "ingress" in palette["entries"][0]["tags"]
    assert "ingress" not in palette["entries"][1]["tags"]
    other = index_palette(b"\n" * 33 + call, "Kubernetes", "a" * 40)
    assert "ingress" not in other["entries"][0]["tags"]
    index = snapshot({"core_commit": CORE, "palettes": [palette]}, [], {"entries": []}, None)
    matched = coverage({"test": {"queries": {"0": "kubernetes ingress"}}}, index, [])
    assert matched[0]["coverage_reason"] == "FIXED_ADAPTER_CANDIDATE"
    assert matched[0]["fixed_adapter_candidates"] == 1


def test_only_exact_ids_and_metadata_are_eligible() -> None:
    for identifier in (DOCKER_ID, INGRESS_ID):
        row = _row(identifier)
        assert adapter_for(row) is not None
        for change in (
            {"id": "a" * 64}, {"title": "Arbitrary"}, {"revision": "b" * 40},
            {"origin": "complementary"}, {"family": "Other"},
        ):
            assert adapter_for({**row, **change}) is None


def test_fixed_adapter_approval_candidate_and_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Miniature test asset; the upstream source workflow checks the real locked bytes.
    raw = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1"/></svg>'
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    recipe = {**ADAPTERS[DOCKER_ID], "bytes": len(raw), "git_blob_sha1": blob}
    monkeypatch.setitem(ADAPTERS, DOCKER_ID, recipe)
    config = tmp_path / "config/drawio"
    config.mkdir(parents=True)
    (config / "desktop-release-lock.json").write_bytes(
        (ROOT / "config/drawio/desktop-release-lock.json").read_bytes()
    )
    (config / "native-palette-lock.json").write_text(json.dumps({"core_commit": CORE}))
    (config / "native-image-inventory.json").write_text(json.dumps({
        "core_commit": CORE, "images": [{
            "path": "mscae/Docker.svg", "bytes": len(raw), "git_blob_sha1": blob,
        }],
    }))
    source = tmp_path / "source"
    asset = source / DOCKER_PATH
    asset.parent.mkdir(parents=True)
    asset.write_bytes(raw)
    monkeypatch.setattr(drawio_native_candidate, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(drawio_native_candidate, "verified_bundle", lambda *_: b"fixture")
    monkeypatch.setattr(drawio_native_candidate, "stencil_entries", lambda *_, **_kw: {"entries": []})
    row = _row(DOCKER_ID)
    assert verify_adapter(row, config, source)["adapter"] == "DOCKER_PACKAGED_IMAGE_FIXED"
    store_snapshot(tmp_path, {
        "schema": 1, "assessment": "METADATA_ONLY", "core_commit": CORE, "rows": [row],
    })
    search = run(tmp_path, {"operation": "search", "query": "docker"})
    assert search["fixed_adapter_matches"] == 1
    assert search["fixed_adapter_results"][0]["id"] == DOCKER_ID
    assert search["fixed_adapter_results"][0]["activation"] == "NOT_AUTHORIZED"
    assert "image=img/" not in str(search)
    graph: dict[str, Any] = {
        "nodes": ["Docker", "Service"], "node_types": ["service", "service"],
        "edges": [[0, 1]], "audience": "private",
    }
    requests = [{
        "id": DOCKER_ID, "catalog_sha256": search["catalog_sha256"],
        "view_index": 0, "node_index": 0, "node_type": "service",
    }]
    generic = diagram(graph)["drawio"]
    review = assess(tmp_path, generic, requests)
    assert review["state"] == "OPERATOR_REVIEW_REQUIRED"
    with pytest.raises(ValueError, match="accord"):
        drawio_native_candidate.prepare_candidate(tmp_path, graph, requests, source)
    approval = {
        "schema": 1, "plan_sha256": review["plan_sha256"],
        "decision": "APPROVE_NATIVE_SELECTION_ONLY",
        "rights": [{
            "id": DOCKER_ID, "audience": "private", "license": "synthetic fixture only",
            "rights_reference": "test", "notice": "not a real rights review", "decision": "PERMITTED",
        }],
    }
    store_approval(tmp_path, review["plan"], approval)
    candidate = drawio_native_candidate.prepare_candidate(tmp_path, graph, requests, source)
    assert candidate["graph_preserved"] is True
    assert candidate["native_rendering"] == "NOT_TESTED"
    assert candidate["publication"] == "NOT_AUTHORIZED"
    page = _document(candidate["drawio"]).find("diagram")
    assert page is not None
    cell = page.find("mxGraphModel/root/mxCell[@id='n0']")
    assert cell is not None and cell.get("value") == "Docker"
    assert "image=img/lib/mscae/Docker.svg;" in cell.attrib["style"]
    assert candidate["changes"][0]["source_sha256"] == hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="export natif"):
        export_page_svg(page)
    asset.write_bytes(b"x" * len(raw))
    with pytest.raises(ValueError, match="empreinte"):
        drawio_native_candidate.prepare_candidate(tmp_path, graph, requests, source)
