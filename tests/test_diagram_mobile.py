"""Vertical nested architecture keeps technical content without shrinking the text."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_audit import compare_views
from clawfedora.diagram_gallery import load_reference
from clawfedora.drawio import export_page_svg

ROOT = Path(__file__).resolve().parents[1]


def test_vertical_atlas_preserves_graph_and_nominal_size() -> None:
    spec = load_reference(ROOT, "architecture-globale")
    original = diagram(spec)
    narrow = {**spec, "nested_orientation": "vertical", "target_support": "telephone"}
    result = diagram(narrow)
    assert result == diagram(narrow)
    assert compare_views(original["drawio"], result["drawio"])["assessment"] == (
        "LITERAL_SUBSET_MATCH"
    )
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    assert page.get("clawfedoraNestedOrientation") == "vertical"
    assert export_page_svg(page) == result["svg"]
    svg = ET.fromstring(result["svg"])
    assert int(svg.attrib["viewBox"].split()[2]) == 375
    assert result["publication"][0]["target_readability"]["min_text_px"] >= 11
    report = result["geometry_review"][0]
    assert not report["node_overlaps"] and not report["edge_through_nodes"]
    assert not report["boundary_overlaps"] and not report["boundary_containment"]
    assert not report["non_orthogonal_edges"]
    for index, label in enumerate(spec["edge_labels"]):
        edge = page.find(f"mxGraphModel/root/mxCell[@id='e{index}']")
        assert edge is not None and edge.get("value") == label


@pytest.mark.parametrize("overrides", [
    {"layout": "flow"}, {"nested_orientation": "horizontal"},
    {"nested_orientation": None}, {"visual_profile": "legacy"},
])
def test_vertical_option_requires_explicit_compatible_profile(overrides: dict[str, object]) -> None:
    spec = load_reference(ROOT, "architecture-globale")
    with pytest.raises(ValueError, match="nested_orientation"):
        diagram({**spec, "nested_orientation": "vertical", **overrides})
