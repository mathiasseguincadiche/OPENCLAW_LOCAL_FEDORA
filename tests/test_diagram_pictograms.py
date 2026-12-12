"""Semantic pictograms are native decoration, not new technical components."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_audit import compare_views
from clawfedora.diagram_gallery import load_reference
from clawfedora.diagram_layouts import NODE_TYPES
from clawfedora.diagram_pictograms import PREFIX, pictograms
from clawfedora.drawio import export_page_svg

ROOT = Path(__file__).resolve().parents[1]


def _page(result: dict[str, object]) -> ET.Element:
    page = ET.fromstring(str(result["drawio"])).find("diagram")
    assert page is not None
    return page


@pytest.mark.parametrize("orientation", [None, "vertical"])
def test_atlas_pictograms_preserve_graph_and_routes(orientation: str | None) -> None:
    spec = load_reference(ROOT, "architecture-globale")
    if orientation:
        spec.update(nested_orientation=orientation, target_support="telephone")
    old = diagram({**spec, "technical_pictograms": False})
    new = diagram(spec)
    assert new == diagram(spec)
    assert compare_views(old["drawio"], new["drawio"])["assessment"] == "LITERAL_SUBSET_MATCH"
    assert old["geometry_review"] == new["geometry_review"]
    page = _page(new)
    vertices = {cell.attrib["id"]: cell for cell in page.findall("mxGraphModel/root/mxCell")
                if cell.get("vertex") == "1"}
    icons = pictograms(page, vertices)
    assert set(icons) == {"n0", "n1", "n2", "n4"}
    assert all(not cell.get("value") for cells in icons.values() for cell in cells)
    assert export_page_svg(page) == new["svg"]
    assert page.get("clawfedoraTechnicalPictograms") == "1"
    if orientation:
        assert new["publication"][0]["target_readability"]["min_text_px"] >= 11
    icon = icons["n0"][0]
    geometry = icon.find("mxGeometry")
    assert geometry is not None
    geometry.set("x", "100")
    with pytest.raises(ValueError, match="pictogramme"):
        export_page_svg(page)


@pytest.mark.parametrize("kind", list(NODE_TYPES))
def test_explicit_types_render_without_external_assets(kind: str) -> None:
    result = diagram({"nodes": ["Composant"], "node_types": [kind],
                      "technical_pictograms": True})
    page = _page(result)
    cells = page.findall("mxGraphModel/root/mxCell")
    assert any(cell.get("id", "").startswith(PREFIX) for cell in cells) == (kind != "database")
    assert "href=" not in result["svg"] and "<image" not in result["svg"]
    assert export_page_svg(page) == result["svg"]


def test_untyped_nodes_remain_untyped_and_cards_reject_option() -> None:
    spec = {"nodes": ["API"]}
    old = diagram(spec)
    new = diagram({**spec, "technical_pictograms": True})
    assert PREFIX not in new["drawio"]
    assert old["svg"] == new["svg"]
    with pytest.raises(ValueError, match="technical_pictograms"):
        diagram({**spec, "technical_pictograms": "yes"})
    with pytest.raises(ValueError, match="technical_pictograms"):
        diagram({**spec, "technical_pictograms": True, "layout": "cards"})
