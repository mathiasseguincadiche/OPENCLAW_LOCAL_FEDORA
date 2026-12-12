"""Nested boundaries are editable containment, never inferred isolation."""
from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_layouts import _absolute
from clawfedora.diagram_review import inspect_page
from clawfedora.drawio import export_page_svg, inspect_diagram
from clawfedora.editorial_graphics import inspect_source

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "docs/editorial-demo/atlas-nested.json").read_text(encoding="utf-8"))


def _page(result: dict[str, object]) -> ET.Element:
    page = ET.fromstring(str(result["drawio"])).find("diagram")
    assert page is not None
    return page


def _vertices(page: ET.Element) -> dict[str, ET.Element]:
    return {cell.attrib["id"]: cell for cell in page.findall("mxGraphModel/root/mxCell")
            if cell.get("vertex") == "1"}


def test_nested_example_preserves_links_and_recursive_parent_positions() -> None:
    result = diagram(SPEC)
    assert result == diagram(SPEC)
    assert result["compositions"] == ["nested"]
    page = _page(result)
    cells = _vertices(page)
    assert cells["n0"].get("parent") == "1"
    chain = []
    current = cells["n2"]
    while current.get("parent") != "1":
        current = cells[current.attrib["parent"]]
        chain.append(current.get("value"))
    assert chain == ["Runtime", "VM application", "Réseau", "Hôte"]
    review = result["geometry_review"][0]
    assert not review["node_overlaps"] and not review["boundary_overlaps"]
    assert not review["boundary_containment"] and not review["edge_through_nodes"]
    assert not review["non_orthogonal_edges"]
    assert inspect_diagram(result["drawio"])["links"] == len(SPEC["edges"])
    assert export_page_svg(page) == result["svg"]
    assert inspect_source(result["drawio"], "diagram")[0] == result["svg"]
    outer = current.find("mxGeometry")
    assert outer is not None
    x, y, w, h = _absolute(cells["n2"], cells)
    outer.set("x", str(int(outer.attrib["x"]) + 37))
    assert _absolute(cells["n2"], cells) == (x + 37, y, w, h)
    assert export_page_svg(page) != result["svg"]


def test_same_name_in_distinct_branches_is_not_merged() -> None:
    result = diagram({
        "layout": "nested", "nodes": ["API", "Base"],
        "boundary_paths": [["VM A", "Runtime"], ["VM B", "Runtime"]],
    })
    cells = _vertices(_page(result))
    runtime = [cell for cell in cells.values() if cell.get("value") == "Runtime"]
    assert len(runtime) == 2 and runtime[0].get("parent") != runtime[1].get("parent")


def test_review_signals_containment_overlap_and_invalid_parent_cycle() -> None:
    result = diagram({
        "layout": "nested", "nodes": ["API", "Base"],
        "boundary_paths": [["VM A"], ["VM B"]],
    })
    page = _page(result)
    cells = _vertices(page)
    geo = cells["n0"].find("mxGeometry")
    assert geo is not None
    geo.set("y", "1")
    first = cells["group0"].find("mxGeometry")
    second = cells["group1"].find("mxGeometry")
    assert first is not None and second is not None
    second.set("x", first.attrib["x"])
    second.set("y", first.attrib["y"])
    review = inspect_page(page)
    assert review["boundary_containment"] and review["boundary_overlaps"]
    assert inspect_source(ET.tostring(
        ET.fromstring(result["drawio"]), encoding="unicode"), "diagram")[0] == result["svg"]
    cells["group0"].set("parent", "group0")
    with pytest.raises(ValueError, match="cycle"):
        inspect_page(page)


@pytest.mark.parametrize("bad", [
    {"boundary_paths": []}, {"boundary_paths": [[]] * 5},
    {"boundary_paths": [["A"]] * 4}, {"boundary_paths": ["A"] * 5},
    {"boundary_paths": [["A", "B", "C", "D", "E"]] * 5},
    {"boundary_paths": [[" A"]] * 5}, {"boundary_paths": [[42]] * 5},
    {"boundaries": [""] * 5}, {"layout": "flow"}, {"layout": "cards"},
])
def test_bad_paths_do_not_silently_change_architecture(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        diagram({**SPEC, **bad})


def test_private_information_in_frame_names_is_checked() -> None:
    spec = {"layout": "nested", "nodes": ["API"],
            "boundary_paths": [["Réseau 192.168.10.0/24", "VM"]]}
    with pytest.raises(ValueError, match="vue publique"):
        diagram({**spec, "audience": "public"})
    assert diagram({**spec, "audience": "private"})["publication"][0]["private_markers"]


def test_nested_view_and_flat_view_are_independent() -> None:
    result = diagram({"nodes": ["Présentation"], "views": [SPEC]})
    assert result["compositions"] == ["column", "nested"]
    assert "boundary_containment" not in result["geometry_review"][0]
    assert not result["geometry_review"][1]["boundary_containment"]
