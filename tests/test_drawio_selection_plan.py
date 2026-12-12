"""D04b: exact graph and audience binding; no native style or changed preview."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.agent_tools import diagram, invoke
from clawfedora.agents import deploy_workspaces
from clawfedora.drawio_agent_catalog import store_snapshot
from clawfedora.drawio_selection_plan import assess, store_approval

ROOT = Path(__file__).resolve().parents[1]
ROLE = "architecte-solutions"


def test_selection_plan_binds_graph_rights_and_preserves_generic_exports(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    workspace = tmp_path / "workspaces" / ROLE
    commit = json.loads((ROOT / "config/drawio/desktop-release-lock.json").read_bytes())[
        "core_submodule_commit"
    ]
    identifier = "a" * 64
    store_snapshot(tmp_path, {
        "schema": 1, "assessment": "METADATA_ONLY", "core_commit": commit,
        "rows": [{
            "id": identifier, "title": "Firewall", "family": "Network",
            "origin": "compiled_stencil", "revision": commit, "terms": ["firewall"],
        }],
    })
    search = invoke(tmp_path, ROLE, workspace, "clawfedora_drawio_catalog",
                    {"operation": "search", "query": "firewall"})
    selection = {
        "catalog_sha256": search["catalog_sha256"], "id": identifier,
        "view_index": 0, "node_index": 0, "node_type": "security",
    }
    data: dict[str, Any] = {
        "nodes": ["Firewall", "Service"], "node_types": ["security", "service"],
        "edges": [[0, 1]], "audience": "public",
    }
    generic = diagram(data)
    planned = invoke(tmp_path, ROLE, workspace, "clawfedora_diagram",
                     {**data, "catalog_selections": [selection]})
    review = planned["catalog_selection"]
    assert review["state"] == "OPERATOR_REVIEW_REQUIRED"
    assert review["plan"]["drawio_sha256"] == planned["drawio_sha256"]
    assert planned["drawio_sha256"] == hashlib.sha256(generic["drawio"].encode()).hexdigest()
    assert planned["artifact_sha256"] == hashlib.sha256(generic["svg"].encode()).hexdigest()
    approval = {
        "schema": 1, "plan_sha256": review["plan_sha256"],
        "decision": "APPROVE_NATIVE_SELECTION_ONLY",
        "rights": [{
            "id": identifier, "audience": "public", "license": "synthetic fixture",
            "rights_reference": "synthetic test only", "notice": "not a real approval",
            "decision": "PERMITTED",
        }],
    }
    path = store_approval(tmp_path, review["plan"], approval)
    assert path.stat().st_mode & 0o222 == 0
    approved = invoke(tmp_path, ROLE, workspace, "clawfedora_diagram",
                      {**data, "catalog_selections": [selection]})
    assert approved["catalog_selection"]["state"] == "SELECTION_APPROVED_NATIVE_RENDERER_REQUIRED"
    assert approved["catalog_selection"]["activation"] == "NOT_AUTHORIZED"
    assert approved["drawio_sha256"] == planned["drawio_sha256"]
    assert approved["artifact_sha256"] == planned["artifact_sha256"]
    changed = diagram({**data, "edges": [[1, 0]]})
    assert assess(tmp_path, changed["drawio"], [selection])["state"] == "OPERATOR_REVIEW_REQUIRED"
    for invalid in (
        {**selection, "node_type": "service"}, {**selection, "view_index": 1},
        {**selection, "id": "b" * 64}, {**selection, "style": "shape=arbitrary"},
    ):
        with pytest.raises(ValueError):
            assess(tmp_path, generic["drawio"], [invalid])
    with pytest.raises(ValueError):
        assess(tmp_path, generic["drawio"], [selection, selection])
    with pytest.raises(ValueError):
        store_approval(tmp_path, review["plan"], {**approval, "rights": []})
    private = diagram({**data, "audience": "private"})
    assert assess(tmp_path, private["drawio"], [selection])["state"] == "OPERATOR_REVIEW_REQUIRED"
    with pytest.raises(ValueError):
        store_approval(tmp_path, review["plan"], {
            **approval, "rights": [{**approval["rights"][0], "audience": "private"}],
        })
    undeclared = diagram({**data, "views": [{"title": "Autre", "nodes": ["Service"]}]})
    with pytest.raises(ValueError, match="même diffusion"):
        assess(tmp_path, undeclared["drawio"], [selection])
    path.chmod(0o600)
    with pytest.raises(ValueError):
        assess(tmp_path, generic["drawio"], [selection])
