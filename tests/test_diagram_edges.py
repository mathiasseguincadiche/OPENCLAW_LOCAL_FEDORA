"""Advanced connectors preserve technical truth and signal geometric ambiguity."""
from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_edges import _free, _marker_candidates, crosses, shared
from clawfedora.diagram_review import inspect_page
from clawfedora.drawio import export_page_svg
from clawfedora.editorial_graphics import inspect_source

BASE = {"nodes": ["Source", "Intermédiaire", "Cible"], "edges": [[0, 2]],
        "layout": "timeline", "edge_labels": ["HTTPS 443"]}


def test_crossing_and_shared_segment_signals() -> None:
    assert crosses(((0, 5), (10, 5)), ((5, 0), (5, 10)))
    assert crosses(((0, 5), (10, 5)), ((5, 0), (5, 5)))
    assert not crosses(((0, 5), (5, 5)), ((5, 5), (5, 10)))
    assert not crosses(((0, 5), (10, 5)), ((11, 0), (11, 10)))
    assert shared(((0, 5), (10, 5)), ((5, 5), (15, 5))) == 5


def test_smart_route_and_inline_label_are_reproducible() -> None:
    spec = {**BASE, "routing": "smart", "edge_label_mode": "inline"}
    result = diagram(spec)
    assert result == diagram(spec)
    assert not result["geometry_review"][0]["edge_through_nodes"]
    assert not result["geometry_review"][0]["inline_label_fallbacks"]
    assert not result["geometry_review"][0]["inline_label_conflicts"]
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    edge = page.find("mxGraphModel/root/mxCell[@id='e0']")
    assert edge is not None and edge.get("value") == "HTTPS 443"
    assert edge.get("clawfedoraLabelPlacement") == "inline"
    assert edge.find("mxGeometry").get("x") is not None
    svg = ET.fromstring(result["svg"])
    assert any(node.text == "HTTPS 443" for node in svg.findall("{*}text"))
    assert export_page_svg(page) == result["svg"]
    assert inspect_source(result["drawio"], "diagram")[0] == result["svg"]
    geometry = edge.find("mxGeometry")
    assert geometry is not None
    geometry.set("x", "-1")
    assert inspect_page(page)["inline_label_conflicts"]


def test_long_label_fallback_keeps_the_entire_value() -> None:
    text = "Transfert de données et contrôle de la réponse applicative"
    result = diagram({"nodes": ["A", "B"], "edges": [[0, 1]], "layout": "flow",
                      "edge_labels": [text], "routing": "smart", "edge_label_mode": "inline"})
    assert result["geometry_review"][0]["inline_label_fallbacks"] == ["e0"]
    assert text in result["svg"]
    assert text in result["drawio"]


def test_smart_avoids_header_if_a_side_corridor_exists() -> None:
    spec = {"nodes": ["Client", "API"], "edges": [[0, 1]], "layout": "nested",
            "boundary_paths": [[], ["VM application"]], "routing": "smart"}
    report = diagram(spec)["geometry_review"][0]
    assert not report["edge_through_nodes"]
    assert not report["boundary_header_crossings"]


def test_legacy_defaults_and_views_are_preserved() -> None:
    old = diagram(BASE)
    assert old == diagram({**BASE, "edge_label_mode": "numbered"})
    assert "edge_crossings" not in old["geometry_review"][0]
    result = diagram({**BASE, "views": [{**BASE, "title": "Flux", "routing": "smart"}]})
    assert "edge_crossings" not in result["geometry_review"][0]
    assert "edge_crossings" in result["geometry_review"][1]
    with pytest.raises(ValueError, match="edge_label_mode"):
        diagram({**BASE, "edge_label_mode": "unknown"})


def test_inline_labels_cannot_bypass_publication_rules() -> None:
    with pytest.raises(ValueError, match="vue publique"):
        diagram({**BASE, "edge_labels": ["192.168.10.2"], "audience": "public",
                 "routing": "smart", "edge_label_mode": "inline"})


def test_flow_reserves_inline_label_corridors_without_changing_relations() -> None:
    data = {"nodes": ["Git", "CI", "Registry", "Revue"],
            "edges": [[0, 1], [1, 2], [2, 3]], "layout": "flow",
            "edge_labels": ["Déclenche", "Si tests réussis", "Soumettre"],
            "routing": "smart", "edge_label_mode": "inline"}
    result = diagram(data)
    geometry = result["geometry_review"][0]
    assert "e0" not in geometry["inline_label_fallbacks"]
    assert "e1" not in geometry["inline_label_fallbacks"]
    assert not geometry["inline_label_conflicts"]
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    edges = page.findall("mxGraphModel/root/mxCell[@edge='1']")
    assert [(e.get("source"), e.get("target"), e.get("value")) for e in edges] == [
        ("n0", "n1", "Déclenche"), ("n1", "n2", "Si tests réussis"),
        ("n2", "n3", "Soumettre"),
    ]


def test_marker_search_finds_narrow_clearance_between_fixed_samples() -> None:
    # Only the small corridor x=35..39 is safe; the traditional samples miss it.
    a, b = (0, 50), (100, 50)
    obstacles = [(0, 40, 23, 20), (51, 40, 49, 20)]
    paths = {"e0": [(a, b)]}
    centers = _marker_candidates(a, b, obstacles, [], paths, 120, 100)
    safe = [center for center in centers if _free(
        (center[0] - 12, center[1] - 12, 24, 24), obstacles, paths, "e0", 0, 120, 100,
    )]
    assert safe
    assert all(35 <= x <= 39 and y == 50 for x, y in safe)
    assert not {25, 40, 50, 60, 75} & {x for x, _ in safe}
