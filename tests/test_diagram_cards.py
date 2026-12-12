"""Presentation cards stay native, deterministic and separate from technical flows."""
from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_review import inspect_page
from clawfedora.drawio import export_page_svg, inspect_diagram

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "docs/editorial-demo/atlas-cards.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("columns", [1, 2])
def test_cards_are_editable_and_reproducible(columns: int) -> None:
    spec = {**SPEC, "card_columns": columns}
    result = diagram(spec)
    assert result == diagram(spec)
    assert result["compositions"] == ["cards"]
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    root = page.find("mxGraphModel/root")
    assert root is not None
    assert root.find("mxCell[@id='card-0-title']").get("parent") == "n0"
    assert root.find("mxCell[@id='card-0-tag-0']").get("value") == "Terraform"
    assert inspect_diagram(result["drawio"])["links"] == 0
    assert not result["geometry_review"][0]["node_overlaps"]
    assert export_page_svg(page) == result["svg"]
    svg = ET.fromstring(result["svg"])
    assert svg.find("{*}title") is not None and svg.find("{*}desc") is not None
    assert "Construire et automatiser" in result["svg"]
    assert "pas un flux" in result["svg"]
    assert "<image" not in result["svg"] and "marker-end" not in result["svg"]
    assert result["publication"][0]["readability"]["min_font_in_svg"] == 14
    if columns == 1:
        assert result["publication"][0]["readability"]["supports"][2]["min_text_px"] >= 11


def test_editing_a_card_updates_its_export_and_geometry() -> None:
    page = ET.fromstring(diagram(SPEC)["drawio"]).find("diagram")
    assert page is not None
    desc = page.find("mxGraphModel/root/mxCell[@id='card-0-description']")
    assert desc is not None
    desc.set("value", "Nouvelle description.")
    assert "Nouvelle description." in export_page_svg(page)
    geometry = desc.find("mxGeometry")
    assert geometry is not None
    geometry.set("y", "10")
    assert inspect_page(page)["node_overlaps"]
    with pytest.raises(ValueError, match="chevauchement"):
        export_page_svg(page)


@pytest.mark.parametrize("bad", [
    {"edges": [[0, 1]]}, {"boundaries": ["A"] * 4}, {"routing": "avoid"},
    {"card_columns": True}, {"cards": []}, {"layout": "flow"},
    {"cards": [{"description": "x", "phase": "A"}, {"description": "y"},
               {"description": "z", "phase": "A"}, {"description": "w"}]},
])
def test_cards_reject_ambiguous_or_invalid_inputs(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        diagram({**SPEC, **bad})


def test_card_publication_checks_all_literal_fields() -> None:
    for key, value in (("description", "Machine 192.168.10.2"),
                       ("phase", "site.internal"), ("tools", ["site.internal"])):
        spec = {**SPEC, "nodes": ["Service"], "node_types": ["service"],
                "cards": [{"description": "Service fictif", key: value}]}
        with pytest.raises(ValueError, match="vue publique"):
            diagram(spec)
    result = diagram({**SPEC, "nodes": ["Service"], "node_types": ["service"],
                      "cards": [{"description": "<script> & texte"}]})
    assert "<script>" not in result["svg"] and "&lt;script&gt;" in result["svg"]
