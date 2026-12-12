"""Native source candidate changes only approved styles; no native render is claimed."""
from __future__ import annotations

from typing import Any

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.drawio import _document, export_page_svg
from clawfedora.drawio_native_candidate import _apply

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
