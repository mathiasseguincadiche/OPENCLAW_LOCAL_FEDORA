"""Banded boundaries are editable frames with unchanged containment and routes."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_audit import compare_views
from clawfedora.diagram_gallery import load_reference
from clawfedora.diagram_layouts import BOUNDARY_BANDS, BOUNDARY_BAND_HEIGHT
from clawfedora.diagram_visual import DARK_PAINT
from clawfedora.drawio import export_page_svg

ROOT = Path(__file__).resolve().parents[1]


def _page(source: str) -> ET.Element:
    page = ET.fromstring(source).find("diagram")
    assert page is not None
    return page


@pytest.mark.parametrize("vertical", [False, True])
def test_atlas_banded_frames_keep_geometry_and_graph(vertical: bool) -> None:
    spec = load_reference(ROOT, "architecture-globale")
    if vertical:
        spec.update(nested_orientation="vertical", target_support="telephone")
    original_spec = {key: value for key, value in spec.items() if key != "boundary_style"}
    original = diagram(original_spec)
    new = diagram(spec)
    assert new == diagram(spec)
    assert compare_views(original["drawio"], new["drawio"])["assessment"] == (
        "LITERAL_SUBSET_MATCH"
    )
    assert original["geometry_review"] == new["geometry_review"]
    page = _page(new["drawio"])
    assert page.get("clawfedoraBoundaryStyle") == "banded"
    old = _page(original["drawio"])
    assert old.get("clawfedoraBoundaryStyle") is None
    for cell in page.findall("mxGraphModel/root/mxCell"):
        identity = cell.attrib["id"]
        previous = old.find(f"mxGraphModel/root/mxCell[@id='{identity}']")
        assert previous is not None
        assert cell.get("parent") == previous.get("parent")
        assert cell.get("value") == previous.get("value")
        assert ET.tostring(cell) == ET.tostring(previous) or identity.startswith("group")
        if identity.startswith("group"):
            assert "shape=swimlane;" in cell.attrib["style"]
            assert f"startSize={BOUNDARY_BAND_HEIGHT};" in cell.attrib["style"]
            geometry, old_geometry = cell.find("mxGeometry"), previous.find("mxGeometry")
            assert geometry is not None and old_geometry is not None
            assert ET.tostring(geometry) == ET.tostring(old_geometry)
    assert export_page_svg(page) == new["svg"]
    svg = ET.fromstring(new["svg"])
    bands = [rect for rect in svg.findall("{*}rect")
             if rect.get("height") == str(BOUNDARY_BAND_HEIGHT)]
    assert len(bands) == 5
    assert {rect.get("fill") for rect in bands} == set(BOUNDARY_BANDS)
    dark = diagram({**spec, "theme": "dark"})
    dark_bands = [rect for rect in ET.fromstring(dark["svg"]).findall("{*}rect")
                  if rect.get("height") == str(BOUNDARY_BAND_HEIGHT)]
    assert {rect.get("fill") for rect in dark_bands} == {
        DARK_PAINT[color] for color in BOUNDARY_BANDS
    }
    if vertical:
        assert new["publication"][0]["target_readability"]["min_text_px"] >= 11


@pytest.mark.parametrize("overrides", [
    {"layout": "zones"}, {"visual_profile": "legacy"}, {"boundary_style": None},
    {"boundary_style": "unknown"},
])
def test_banded_requires_explicit_compatible_profile(overrides: dict[str, object]) -> None:
    spec = load_reference(ROOT, "architecture-globale")
    with pytest.raises(ValueError, match="boundary_style"):
        diagram({**spec, **overrides})


def test_reject_oversized_boundary_title_without_truncating() -> None:
    spec = {"nodes": ["API"], "layout": "nested", "visual_profile": "refined",
            "boundary_style": "banded", "nested_orientation": "vertical",
            "boundary_paths": [["W" * 60]]}
    with pytest.raises(ValueError, match="titre de frontière"):
        diagram(spec)


def test_refuse_unsupported_band_paint_on_edited_source() -> None:
    result = diagram(load_reference(ROOT, "architecture-globale"))
    page = _page(result["drawio"])
    group = page.find("mxGraphModel/root/mxCell[@id='group0']")
    assert group is not None
    group.set("style", group.attrib["style"].replace(BOUNDARY_BANDS[0], "#FF0000"))
    with pytest.raises(ValueError, match="style de frontière"):
        export_page_svg(page)
