"""Publication options preserve the native source and report nominal readability."""
from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_visual import DARK_PAINT
from clawfedora.drawio import export_page_svg
from clawfedora.editorial_identity import _contrast

BASE = {"nodes": ["Client", "API", "Base"], "edges": [[0, 1], [1, 2]],
        "node_types": ["access", "service", "database"],
        "edge_types": ["application", "administration"]}


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_opt_in_visual_options_regenerate_from_source(theme: str) -> None:
    spec = {**BASE, "theme": theme, "visual_profile": "refined",
            "alt_description": "Le client contacte l'API qui consulte la base.",
            "target_support": "notion_narrow", "title": "Architecture de démonstration",
            "subtitle": "Ce qui s'exécute où et comment les services communiquent.",
            "status_badge": "Exemple fictif, non déployé"}
    result = diagram(spec)
    assert result == diagram(spec)
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    assert export_page_svg(page) == result["svg"]
    svg = ET.fromstring(result["svg"])
    assert svg.find("{*}desc").text == spec["alt_description"]
    assert svg.attrib["aria-labelledby"] == "diagram-title diagram-description"
    assert svg.find("{*}rect").get("fill") == (
        DARK_PAINT["#F5F8FC"] if theme == "dark" else "#F5F8FC"
    )
    assert result["publication"][0]["target_readability"]["width_px"] == 700
    assert "#2469FB" in result["drawio"]  # Light native source remains editable.


def test_dark_paints_preserve_contrast_for_nominal_text_and_flows() -> None:
    background = DARK_PAINT["#F5F8FC"]
    for original in ("#FFFFFF", "#E5EEFE", "#E7F6EC", "#EFE6FE", "#FDE4EF", "#E8F0F8"):
        assert _contrast(DARK_PAINT["#1D2950"], DARK_PAINT[original]) >= 4.5
    for original in ("#2469FB", "#0B7D73", "#DD2F7F", "#C2410C", "#4F5D7E"):
        assert _contrast(DARK_PAINT[original], background) >= 4.5
        assert _contrast(DARK_PAINT[original], DARK_PAINT["#E8F0F8"]) >= 3


def test_dark_cards_and_target_width() -> None:
    spec = {"nodes": ["Préparer"], "layout": "cards", "card_columns": 1,
            "cards": [{"description": "Préparer les ressources.", "tools": ["Git"]}],
            "theme": "dark", "target_support": "telephone", "alt_description": "Une fonction."}
    result = diagram(spec)
    assert result["publication"][0]["target_readability"]["min_text_px"] >= 11
    svg = ET.fromstring(result["svg"])
    assert svg.find("{*}rect").get("fill") == DARK_PAINT["#F5F8FC"]
    assert svg.find("{*}desc").text == "Une fonction."
    narrow = diagram({**BASE, "layout": "timeline", "target_support": "telephone"})
    assert narrow["publication"][0]["target_readability"]["recommendation"] == (
        "SPLIT_OR_OPEN_FULL_SIZE"
    )


def test_refined_header_and_numbered_legend_have_separate_textual_rows() -> None:
    result = diagram({**BASE, "visual_profile": "refined",
                      "title": "Titre très long " * 3 + "de la vue",
                      "subtitle": "Description de la vue " * 5 + "globale",
                      "status_badge": "Conception fictive et non déployée",
                      "edge_labels": ["HTTPS 443", "Déploiement"]})
    svg = ET.fromstring(result["svg"])
    text = svg.findall("{*}text")
    header_rows = [int(node.attrib["y"]) for node in text if int(node.get("y", "0")) < 0]
    assert len(header_rows) >= 4
    assert len(header_rows) == len(set(header_rows))
    assert any("Client → API · Applicatif" in (node.text or "") for node in text)


def test_description_privacy_checks_and_defaults() -> None:
    with pytest.raises(ValueError, match="vue publique"):
        diagram({**BASE, "audience": "public", "alt_description": "VM 192.168.10.2"})
    old = diagram(BASE)
    assert diagram({**BASE, "theme": "light"})["svg"] == old["svg"]
    assert "target_readability" not in old["publication"][0]


@pytest.mark.parametrize("bad", [
    {"theme": "auto"}, {"visual_profile": "unknown"}, {"target_support": "other"},
    {"alt_description": "x" * 361}, {"alt_description": ""}, {"alt_description": None},
])
def test_bad_publication_options_fail_explicitly(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        diagram({**BASE, **bad})
