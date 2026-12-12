"""Opt-in routes keep the graph editable and separate publication scopes."""
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_routing import _parallel_near, route_inline_nested
from clawfedora.drawio import export_page_svg

BASE = {"nodes": ["Source", "Intermédiaire", "Cible"], "edges": [[0, 2]],
        "layout": "timeline"}


def test_opt_in_route_avoids_intermediate_and_preserves_pair() -> None:
    legacy = diagram(BASE)
    assert legacy["geometry_review"][0]["edge_through_nodes"]
    result = diagram({**BASE, "routing": "avoid", "edge_labels": ["échange"]})
    geometry = result["geometry_review"][0]
    assert not geometry["edge_through_nodes"]
    assert not geometry["non_orthogonal_edges"]
    page = ET.fromstring(result["drawio"]).find("diagram")
    assert page is not None
    edge = page.find("mxGraphModel/root/mxCell[@id='e0']")
    assert edge is not None
    assert (edge.get("source"), edge.get("target"), edge.get("value")) == ("n0", "n2", "échange")
    assert export_page_svg(page) == result["svg"]
    assert result == diagram({**BASE, "routing": "avoid", "edge_labels": ["échange"]})
    assert legacy == diagram({**BASE, "routing": "legacy"})


def test_parallel_links_choose_distinct_ports_when_space_allows() -> None:
    result = diagram({"nodes": ["Source", "Cible"], "edges": [[0, 1], [0, 1]],
                      "layout": "flow", "routing": "avoid"})
    edges = ET.fromstring(result["drawio"]).findall("diagram/mxGraphModel/root/mxCell[@edge='1']")
    assert edges[0].get("style") != edges[1].get("style")
    assert not result["geometry_review"][0]["edge_through_nodes"]


def test_routing_is_per_view_and_validated() -> None:
    result = diagram({**BASE, "views": [{**BASE, "title": "Autre vue", "routing": "avoid"}]})
    assert result["geometry_review"][0]["edge_through_nodes"]
    assert not result["geometry_review"][1]["edge_through_nodes"]
    with pytest.raises(ValueError, match="routing"):
        diagram({**BASE, "routing": "unknown"})
    with pytest.raises(ValueError, match="boucle"):
        diagram({"nodes": ["Source"], "edges": [[0, 0]], "routing": "avoid"})


@pytest.mark.parametrize("detail", [
    {"audience": "private", "nodes": ["Détail"]},
    {"nodes": ["Machine 192.168.10.2"]},
])
def test_public_pair_refuses_private_page(detail: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="fichiers distincts"):
        diagram({**BASE, "audience": "public",
                 "views": [{"title": "Détail", **detail}]})
    assert diagram({"nodes": ["Détail"], "audience": "private"})["views_generated"] == 1


def test_parallel_border_penalty_preserves_perpendicular_crossings() -> None:
    frame = (28, 120, 280, 138)
    assert _parallel_near([((34, 100), (34, 280))], [frame]) == 138
    assert _parallel_near([((42, 100), (42, 280))], [frame]) == 0
    assert _parallel_near([((0, 180), (100, 180))], [frame]) == 0
    assert _parallel_near([((50, 124), (150, 124))], [frame]) == 100


@pytest.mark.parametrize(("after", "accepted"), [
    ({"numbered_marker_boundary_contacts": []}, True),
    ({"numbered_marker_boundary_contacts": ["e0"]}, False),
    ({"numbered_marker_boundary_contacts": [], "edge_crossings": [["e0", "e1"]]}, False),
])
def test_boundary_retry_accepts_only_an_improvement(
    monkeypatch: pytest.MonkeyPatch, after: dict[str, object], accepted: bool,
) -> None:
    from clawfedora import diagram_routing

    page = ET.Element("diagram")

    def route(candidate: ET.Element, *, smart: bool, frame_clearance: bool = False) -> None:
        assert smart
        candidate.set("attempt", "alternative" if frame_clearance else "original")

    def review(candidate: ET.Element) -> dict[str, object]:
        if candidate.get("attempt") == "alternative":
            return after
        return {"numbered_marker_boundary_contacts": ["e0"]}

    monkeypatch.setattr(diagram_routing, "avoid_nodes", route)
    monkeypatch.setattr(diagram_routing, "position_labels", lambda _: None)
    monkeypatch.setattr(diagram_routing, "inspect_page", review)
    route_inline_nested(page)
    assert page.get("attempt") == ("alternative" if accepted else "original")
