"""D04a: only the architect can search and propose inert catalogue selections."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.agent_tools import invoke
from clawfedora.agents import deploy_workspaces
from clawfedora.drawio_agent_catalog import RELATIVE_INDEX, run, snapshot, store_snapshot

ROOT = Path(__file__).resolve().parents[1]
ROLE = "architecte-solutions"
TOOL = "clawfedora_drawio_catalog"


def _snapshot() -> dict[str, Any]:
    commit = json.loads((ROOT / "config/drawio/desktop-release-lock.json").read_bytes())[
        "core_submodule_commit"
    ]
    native = {"core_commit": commit, "palettes": [{"entries": [{
        "id": "a" * 64, "title": "Firewall", "family": "Network",
        "tags": ["security"], "style": "OPAQUE_STYLE",
    }]}]}
    return snapshot(native, [], {"entries": []}, None)


def test_architect_metadata_search_selection_and_fallback(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    workspace = tmp_path / "workspaces" / ROLE
    query = {"operation": "search", "query": "réseau parefeu"}
    assert invoke(tmp_path, ROLE, workspace, TOOL, query)["state"] == "CATALOG_NOT_PREPARED"
    index = _snapshot()
    path = store_snapshot(tmp_path, index)
    assert path == tmp_path / RELATIVE_INDEX
    assert path.stat().st_mode & 0o222 == 0
    assert "OPAQUE_STYLE" not in path.read_text()
    with pytest.raises(FileExistsError):
        store_snapshot(tmp_path, index)
    result = invoke(tmp_path, ROLE, workspace, TOOL, query)
    assert result["match_count"] == 1
    assert result["results"][0]["activation"] == "NOT_AUTHORIZED"
    selection = {
        "operation": "select", "id": "a" * 64, "catalog_sha256": result["catalog_sha256"],
        "node_index": 0, "node_type": "security",
    }
    proposal = invoke(tmp_path, ROLE, workspace, TOOL, selection)
    assert proposal["state"] == "SELECTION_PROPOSED_NOT_AUTHORIZED"
    assert proposal["graph_modified"] is False
    assert proposal["fallback"] == "USE_GENERIC_DECLARED_TYPE"
    for invalid in (
        {**selection, "id": "b" * 64},
        {**selection, "catalog_sha256": "b" * 64},
        {**selection, "node_type": "unknown"},
        {**selection, "node_index": True},
        {**selection, "style": "shape=arbitrary"},
        {**query, "source": "/tmp/anything"},
    ):
        with pytest.raises(ValueError):
            invoke(tmp_path, ROLE, workspace, TOOL, invalid)
    with pytest.raises(ValueError, match="interdit"):
        invoke(tmp_path, "chef-operations", tmp_path / "workspaces/chef-operations", TOOL, query)
    path.chmod(0o600)
    with pytest.raises(ValueError):
        invoke(tmp_path, ROLE, workspace, TOOL, query)
    path.unlink()
    path.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        invoke(tmp_path, ROLE, workspace, TOOL, query)


def test_catalogue_search_exposes_stencils_hidden_by_metadata(tmp_path: Path) -> None:
    index = _snapshot()
    commit = index["core_commit"]
    index["rows"] = [
        {"id": f"{number:064x}", "title": "Firewall", "family": "Network",
         "origin": "image_path", "revision": commit, "terms": ["firewall"]}
        for number in range(1, 21)
    ]
    stencil = {"id": "f" * 64, "title": "Firewall appliance", "family": "Network",
               "origin": "compiled_stencil", "revision": commit,
               "terms": ["firewall", "appliance"]}
    index["rows"].append(stencil)
    store_snapshot(tmp_path, index)
    result = run(tmp_path, {"operation": "search", "query": "firewall"})
    assert result["match_count"] == 21
    assert result["matches_by_origin"] == {"compiled_stencil": 1, "image_path": 20}
    assert len(result["results"]) == 12
    assert all(row["origin"] == "image_path" for row in result["results"])
    assert result["compiled_stencil_matches"] == 1
    assert result["compiled_stencil_results"][0]["id"] == stencil["id"]
    assert result["compiled_stencil_results"][0]["activation"] == "NOT_AUTHORIZED"
    assert result["compiled_stencil_status"] == "REGISTRY_AND_RIGHTS_REVIEW_REQUIRED"
    absent = run(tmp_path, {"operation": "search", "query": "missing"})
    assert absent["state"] == "NO_MATCH_IN_INDEX"
    assert absent["compiled_stencil_results"] == []
