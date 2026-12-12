"""Corrections motivated by actual G08 browser captures, not a visual verdict."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_gallery import load_reference
from clawfedora.diagram_layouts import inline_label_width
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
                  {"description": "Un mécanisme décrit en termes simples. " * 3 + "Fin."},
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
