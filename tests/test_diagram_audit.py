"""G07 audit evidence distinguishes literal correspondence from native validation."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_audit import audit_pair, compare_views, main
from clawfedora.diagram_gallery import load_reference
from clawfedora.editorial_graphics import inspect_source

ROOT = Path(__file__).resolve().parents[1]
BASE = {"nodes": ["API", "Base"], "edges": [[0, 1]], "audience": "public",
        "edge_types": ["application"], "node_types": ["service", "database"]}


def test_generated_audience_is_persisted_and_checked_after_edit() -> None:
    result = diagram(BASE)
    doc = ET.fromstring(result["drawio"])
    page = doc.find("diagram")
    assert page is not None and page.get("clawfedoraAudience") == "public"
    node = page.find("mxGraphModel/root/mxCell[@id='n0']")
    assert node is not None
    node.set("value", "VM 192.168.10.2")
    source = ET.tostring(doc, encoding="unicode")
    with pytest.raises(ValueError, match="vue publique"):
        inspect_source(source, "diagram")
    report = audit_pair(source, result["svg"], family="global", audience="public")
    assert "PUBLIC_BOUNDARY" in report["blocking"]
    assert "192.168.10.2" not in str(report)


def test_secret_refused_even_for_private_diagram() -> None:
    secret = "ghp_" + "x" * 36
    with pytest.raises(ValueError, match="secret"):
        diagram({"nodes": [secret], "audience": "private"})


def test_pair_report_distinguishes_blocking_and_unmeasured_criteria() -> None:
    result = diagram({**BASE, "target_support": "telephone"})
    report = audit_pair(result["drawio"], result["svg"], family="global", audience="public")
    assert report["pair_matches"] is True and not report["blocking"]
    assert "SPLIT_OR_OPEN_FULL_SIZE" in report["signals"]
    assert report["native_visual_review"] == report["technical_review"] == "NOT_EVALUATED"
    assert report["score"] is None
    assert "sous 11 px" in " ".join(inspect_source(result["drawio"], "diagram")[1])
    divergent = audit_pair(result["drawio"], result["svg"] + " ", family="global",
                           audience="public")
    assert "PAIR_DIVERGENCE" in divergent["blocking"]
    assert "DETAILED_VIEW_PUBLIC" in audit_pair(
        result["drawio"], result["svg"], family="detail", audience="public",
    )["blocking"]


def test_exact_name_comparison_of_atlas_and_changed_flows() -> None:
    first = diagram(load_reference(ROOT, "architecture-globale"))
    second = diagram(load_reference(ROOT, "architecture-detaillee"))
    report = compare_views(first["drawio"], second["drawio"])
    assert report["assessment"] == "LITERAL_SUBSET_MATCH"
    assert report["semantic_label_review"] == "NOT_EVALUATED"
    reverse = diagram({**BASE, "edges": [[1, 0]], "audience": "private"})
    original = diagram(BASE)
    assert compare_views(original["drawio"], reverse["drawio"])[
        "missing_or_changed_directed_flows"
    ] == 1
    ambiguous = diagram({"nodes": ["API", "API"]})
    assert compare_views(original["drawio"], ambiguous["drawio"])["assessment"] == "NOT_COMPARABLE"


def test_additional_detail_and_unmapped_names_do_not_fake_a_match() -> None:
    first = diagram(BASE)
    detail = diagram({"nodes": ["API", "Base", "Logs"], "node_types": [
        "service", "database", "monitoring"], "edges": [[0, 1], [0, 2]],
        "edge_types": ["application", "monitoring"]})
    assert compare_views(first["drawio"], detail["drawio"])["assessment"] == "LITERAL_SUBSET_MATCH"
    renamed = diagram({**BASE, "nodes": ["API", "Stockage"]})
    assert compare_views(first["drawio"], renamed["drawio"])[
        "assessment"
    ] == "PARTIAL_CORRESPONDENCE"


def test_cli_read_only_and_pair_divergence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    result = diagram(BASE)
    source, svg = tmp_path / "a.drawio", tmp_path / "a.svg"
    source.write_text(result["drawio"], encoding="utf-8")
    svg.write_text(result["svg"], encoding="utf-8")
    args = [str(source), str(svg), "--family", "global", "--audience", "public"]
    assert main(args) == 0
    assert "NOT_EVALUATED" in capsys.readouterr().out
    svg.write_text(result["svg"] + " ", encoding="utf-8")
    assert main(args) == 1
    assert "PAIR_DIVERGENCE" in capsys.readouterr().out
    assert source.read_text(encoding="utf-8") == result["drawio"]
