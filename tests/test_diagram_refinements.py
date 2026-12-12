"""Corrections motivated by actual G08 browser captures, not a visual verdict."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_edges import distance, numbered_markers, route
from clawfedora.diagram_gallery import load_reference
from clawfedora.diagram_layouts import _absolute, inline_label_width
from clawfedora.drawio import export_page_svg

ROOT = Path(__file__).resolve().parents[1]


def _page(result: dict[str, object]) -> ET.Element:
    page = ET.fromstring(str(result["drawio"])).find("diagram")
    assert page is not None
    return page


@pytest.mark.parametrize("name", [
    "pipeline-cicd", "securite", "observabilite", "sauvegarde-restauration",
])
def test_atlas_timeline_reserves_label_corridors(name: str) -> None:
    spec = load_reference(ROOT, name)
    result = diagram(spec)
    page = _page(result)
    report = result["geometry_review"][0]
    assert not report["inline_label_fallbacks"]
    assert not report["inline_label_conflicts"]
    assert not report["edge_through_nodes"]
    assert not report["edge_crossings"]
    assert export_page_svg(page) == result["svg"]
    cells = {cell.attrib["id"]: cell for cell in page.findall("mxGraphModel/root/mxCell")}
    for edge in cells.values():
        if edge.get("edge") != "1":
            continue
        source = cells[edge.attrib["source"]].find("mxGeometry")
        target = cells[edge.attrib["target"]].find("mxGeometry")
        assert source is not None and target is not None
        gap = int(target.attrib["x"]) - int(source.attrib["x"]) - int(source.attrib["width"])
        assert gap >= inline_label_width(edge.attrib["value"]) + 40
        assert edge.get("clawfedoraLabelPlacement") == "inline"


def test_numbered_layout_unchanged_and_long_label_preserved() -> None:
    spec = {"nodes": ["A", "B"], "edges": [[0, 1]], "layout": "timeline"}
    numbered = diagram(spec)
    assert numbered == diagram({**spec, "edge_label_mode": "numbered"})
    node = _page(numbered).find("mxGraphModel/root/mxCell[@id='n1']/mxGeometry")
    assert node is not None and node.get("x") == "300" and node.get("width") == "220"
    text = "Transfert de données et contrôle de la réponse applicative"
    result = diagram({**spec, "edge_label_mode": "inline", "routing": "smart",
                      "edge_labels": [text]})
    assert result["geometry_review"][0]["inline_label_fallbacks"] == ["e0"]
    assert text in result["svg"] and text in result["drawio"]


@pytest.mark.parametrize("columns", [1, 2])
def test_refined_atlas_cards_use_less_vertical_space(columns: int) -> None:
    spec = {**load_reference(ROOT, "presentation"), "card_columns": columns}
    old = diagram({**spec, "visual_profile": "legacy"})
    new = diagram(spec)
    old_svg, new_svg = (ET.fromstring(item["svg"]) for item in (old, new))
    assert new_svg.attrib["viewBox"].split()[2] == old_svg.attrib["viewBox"].split()[2]
    assert int(new_svg.attrib["viewBox"].split()[3]) < int(old_svg.attrib["viewBox"].split()[3])
    assert not new["geometry_review"][0]["node_overlaps"]
    assert export_page_svg(_page(new)) == new["svg"]
    assert new["publication"][0]["readability"]["min_font_in_svg"] == 14
    old_values, new_values = (
        [(cell.get("id"), cell.get("parent"), cell.get("value"))
         for cell in _page(item).findall("mxGraphModel/root/mxCell")]
        for item in (old, new)
    )
    assert new_values == old_values


def test_compact_cards_keep_mixed_rows_and_long_text() -> None:
    result = diagram({
        "title": "Présentation", "nodes": ["A", "Une fonction " * 4 + "complexe", "C"],
        "layout": "cards", "visual_profile": "refined", "card_columns": 2,
        "cards": [{"description": "Court.", "tools": ["Git"]},
                  {"description": "Un mécanisme décrit en termes simples. " * 3 + "Fin"},
                  {"description": "Une dernière fonction."}],
    })
    assert not result["geometry_review"][0]["node_overlaps"]
    page = _page(result)
    first, second, third = (
        page.find(f"mxGraphModel/root/mxCell[@id='n{i}']/mxGeometry") for i in range(3)
    )
    assert first is not None and second is not None and third is not None
    assert first.get("height") == second.get("height")
    assert int(third.attrib["y"]) > int(first.attrib["y"]) + int(first.attrib["height"])


def _boxes(result: dict[str, object]) -> dict[str, tuple[int, int, int, int]]:
    vertices = {cell.attrib["id"]: cell for cell in _page(result).findall(
        "mxGraphModel/root/mxCell[@vertex='1']"
    )}
    return {key: _absolute(cell, vertices) for key, cell in vertices.items()}


def test_nested_linked_leaves_reserve_space_without_changing_parent() -> None:
    spec = {"nodes": ["API", "Base"], "edges": [[0, 1]], "layout": "nested",
            "boundary_paths": [["Hôte", "Runtime"], ["Hôte", "Runtime"]],
            "edge_labels": ["Accès aux données"], "routing": "smart"}
    old = diagram(spec)
    result = diagram({**spec, "edge_label_mode": "inline"})
    boxes = _boxes(result)
    x, y, w, _ = boxes["n0"]
    assert boxes["n1"][1] == y
    assert boxes["n1"][0] - x - w >= inline_label_width("Accès aux données") + 40
    assert _boxes(old)["n1"][0] - _boxes(old)["n0"][0] - w == 24
    review = result["geometry_review"][0]
    assert not review["inline_label_fallbacks"]
    assert not review["inline_label_conflicts"] and not review["edge_through_nodes"]
    assert not review["boundary_containment"] and not review["boundary_overlaps"]
    assert export_page_svg(_page(result)) == result["svg"]


def test_zones_reserve_cross_group_and_vertical_label_corridors() -> None:
    spec = load_reference(ROOT, "segmentation-reseau")
    result = diagram(spec)
    boxes = _boxes(result)
    assert boxes["n1"][1] == boxes["n0"][1] == boxes["n2"][1]
    assert boxes["n1"][0] - boxes["n0"][0] - boxes["n0"][2] >= 100
    assert boxes["n3"][1] - boxes["n2"][1] - boxes["n2"][3] == 50
    review = result["geometry_review"][0]
    assert not review["inline_label_conflicts"] and not review["edge_through_nodes"]
    assert not review["node_overlaps"] and not review["non_orthogonal_edges"]
    assert export_page_svg(_page(result)) == result["svg"]
    assert result == diagram(spec)


def test_grouped_numbered_mode_keeps_original_geometry() -> None:
    spec = load_reference(ROOT, "segmentation-reseau")
    result = diagram({**spec, "edge_label_mode": "numbered"})
    boxes = _boxes(result)
    assert boxes["n1"][0] == 350 and boxes["n1"][1] == 46
    assert boxes["n3"][1] - boxes["n2"][1] - boxes["n2"][3] == 20


@pytest.mark.parametrize("name", ["architecture-globale", "architecture-detaillee"])
def test_atlas_fallback_markers_clear_ports_and_bends(name: str) -> None:
    result = diagram(load_reference(ROOT, name))
    page = _page(result)
    positions, unresolved, contacts = numbered_markers(page)
    assert positions and not unresolved
    assert result["geometry_review"][0]["numbered_marker_boundary_contacts"] == contacts
    svg = ET.fromstring(result["svg"])
    circles = {(int(c.attrib["cx"]), int(c.attrib["cy"])) for c in svg.findall("{*}circle")}
    assert set(positions.values()) <= circles
    boxes = _boxes(result)
    for key, center in positions.items():
        edge = page.find(f"mxGraphModel/root/mxCell[@id='{key}']")
        assert edge is not None
        assert any(
            distance(a, center) + distance(center, b) == distance(a, b)
            and min(distance(a, center), distance(center, b)) >= 22
            for a, b in route(edge, boxes)
        )
    assert export_page_svg(page) == result["svg"]
    # Existing sources without the new marker metadata keep their renderer.
    page.attrib.pop("clawfedoraMarkerPlacement")
    assert numbered_markers(page) == ({}, [], [])
    assert export_page_svg(page) != result["svg"]


def test_short_fallback_retains_legend_and_reports_unresolved_marker() -> None:
    text = "Transfert de données et contrôle de la réponse applicative"
    result = diagram({"nodes": ["A", "B"], "edges": [[0, 1]], "layout": "timeline",
                      "edge_labels": [text], "routing": "smart", "edge_label_mode": "inline"})
    page = _page(result)
    # Force a short straight corridor while keeping the original label intact.
    nodes = page.findall("mxGraphModel/root/mxCell[@vertex='1']")
    geo = nodes[1].find("mxGeometry")
    assert geo is not None
    geo.set("x", "280")
    edge = page.find("mxGraphModel/root/mxCell[@id='e0']")
    assert edge is not None
    edge.set("style", "exitX=1;exitY=0.5;entryX=0;entryY=0.5;")
    points = edge.find("mxGeometry/Array")
    assert points is not None
    points.clear()
    assert numbered_markers(page)[1] == ["e0"]
    assert text in export_page_svg(page)
