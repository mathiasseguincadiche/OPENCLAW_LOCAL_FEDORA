"""Read-only comparison of managed graphic pairs, not a visual or technical verdict."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from clawfedora.diagram_layouts import _ancestors
from clawfedora.diagram_publication import readability
from clawfedora.diagram_visual import target_readability
from clawfedora.drawio import inspect_diagram
from clawfedora.editorial_graphics import inspect_source
from clawfedora.public_boundary import has_secret, public_text_problems

Node = tuple[str, tuple[str, ...]]
Flow = tuple[str, str, str]
FAMILIES = ("presentation", "global", "detail", "pedagogical")


def _page(source: str) -> ET.Element:
    inspect_diagram(source)
    doc = SafeET.fromstring(source)
    pages = doc.findall("diagram")
    if doc.tag != "mxfile" or len(pages) != 1:
        raise ValueError("audit graphique : une vue par paire requise")
    return pages[0]


def _decoded(element: ET.Element) -> str:
    return "\n".join(
        value for node in element.iter()
        for value in (*node.attrib.values(), node.text or "", node.tail or "")
    )


def audit_pair(source: str, svg: str, *, family: str, audience: str) -> dict[str, Any]:
    if family not in FAMILIES or audience not in ("public", "private"):
        raise ValueError("audit graphique : famille et diffusion explicites requises")
    if not 0 < len(svg.encode()) <= 16_000:
        raise ValueError("audit graphique : SVG géré limité à 16000 octets")
    page = _page(source)
    svg_root = SafeET.fromstring(svg)
    blocking: list[str] = []
    signals: list[str] = []
    declared = page.get("clawfedoraAudience")
    if declared is not None and declared != audience:
        blocking.append("AUDIENCE_MISMATCH")
    if family == "detail" and audience == "public":
        blocking.append("DETAILED_VIEW_PUBLIC")
    texts = (source, _decoded(page), svg, _decoded(svg_root))
    if any(has_secret(text) for text in texts):
        blocking.append("SECRET_DETECTED")
    if audience == "public" and any(public_text_problems(text) for text in texts):
        blocking.append("PUBLIC_BOUNDARY")
    if declared is None:
        signals.append("SOURCE_AUDIENCE_NOT_DECLARED")
    cards = page.get("clawfedoraPresentation") == "cards"
    if family in ("global", "detail") and cards:
        blocking.append("PRESENTATION_NOT_ARCHITECTURE")
    if family == "presentation" and not cards:
        signals.append("REVIEW_FUNCTIONAL_PRESENTATION")
    if not page.get("clawfedoraAltDescription"):
        signals.append("CUSTOM_TEXT_ALTERNATIVE_NOT_DECLARED")
    pair_matches: bool | None = None
    structure_count: int | None = None
    target: dict[str, Any] | None = None
    if not blocking:
        regenerated, issues = inspect_source(source, "diagram")
        pair_matches = regenerated == svg
        structure_count = len(issues)
        if not pair_matches:
            blocking.append("PAIR_DIVERGENCE")
        if issues:
            signals.append("STRUCTURAL_REVIEW_REQUIRED")
        target = target_readability(page, svg)
        if target is None:
            signals.append("TARGET_SUPPORT_NOT_DECLARED")
        elif target["texts_below_11px"]:
            signals.append("SPLIT_OR_OPEN_FULL_SIZE")
    return {
        "family": family, "audience": audience,
        "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "svg_sha256": hashlib.sha256(svg.encode()).hexdigest(),
        "pair_matches": pair_matches, "blocking": blocking, "signals": signals,
        "structure_issue_count": structure_count,
        "readability": readability(svg) if not blocking else None,
        "target_readability": target,
        "technical_review": "NOT_EVALUATED", "native_visual_review": "NOT_EVALUATED",
        "human_comprehension": "NOT_EVALUATED", "score": None, "assessment": "SIGNALS_ONLY",
    }


def _graph(source: str) -> tuple[dict[str, Node], Counter[Flow]]:
    page = _page(source)
    if page.get("clawfedoraPresentation") == "cards":
        raise ValueError("audit graphique : cartes sans graphe technique comparable")
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("audit graphique : racine absente")
    vertices = {cell.attrib["id"]: cell for cell in root.findall("mxCell[@vertex='1']")}
    labels: dict[str, str] = {}
    nodes: dict[str, Node] = {}
    for key, cell in vertices.items():
        if key.startswith(("group", "annotation-")):
            continue
        name = cell.get("value", "")
        if not name or name in nodes:
            raise ValueError("audit graphique : correspondance de noms non univoque")
        parents = _ancestors(cell, vertices)
        if any(not parent.startswith("group") for parent in parents):
            raise ValueError("audit graphique : hiérarchie non comparable")
        path = tuple(vertices[parent].get("value", "") for parent in reversed(parents))
        nodes[name] = (cell.get("clawfedoraKind", ""), path)
        labels[key] = name
    flows: Counter[Flow] = Counter()
    for edge in root.findall("mxCell[@edge='1']"):
        if edge.get("source") not in labels or edge.get("target") not in labels:
            raise ValueError("audit graphique : extrémités non comparables")
        flows[(labels[edge.attrib["source"]], labels[edge.attrib["target"]],
               edge.get("clawfedoraFlow", ""))] += 1
    return nodes, flows


def compare_views(global_source: str, detail_source: str) -> dict[str, Any]:
    """Strict same-name correspondence; extra detail is allowed, no semantic inference."""
    scope = {
        "scope": "EXACT_NAMES_KINDS_BOUNDARIES_DIRECTED_FLOW_COUNTS",
        "technical_review": "NOT_EVALUATED",
        "semantic_label_review": "NOT_EVALUATED",
        "status_and_source_review": "NOT_EVALUATED",
        "native_visual_review": "NOT_EVALUATED",
    }
    try:
        global_nodes, global_flows = _graph(global_source)
        detail_nodes, detail_flows = _graph(detail_source)
    except ValueError:
        return {**scope, "assessment": "NOT_COMPARABLE"}
    common = global_nodes.keys() & detail_nodes.keys()
    missing_nodes = global_nodes.keys() - detail_nodes.keys()
    node_differences = sum(global_nodes[name] != detail_nodes[name] for name in common)
    comparable_flows = Counter({
        flow: count for flow, count in global_flows.items()
        if flow[0] in common and flow[1] in common
    })
    missing_flows = sum((comparable_flows - detail_flows).values())
    assessment = "DIFFERENCES_TO_REVIEW" if node_differences or missing_flows else (
        "PARTIAL_CORRESPONDENCE" if missing_nodes or not common else "LITERAL_SUBSET_MATCH"
    )
    return {
        **scope, "assessment": assessment,
        "matched_nodes": len(common), "unmapped_global_nodes": len(missing_nodes),
        "additional_detail_nodes": len(detail_nodes.keys() - global_nodes.keys()),
        "kind_or_boundary_differences": node_differences,
        "missing_or_changed_directed_flows": missing_flows,
        "unmapped_global_flows": sum((global_flows - comparable_flows).values()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--family", choices=FAMILIES, required=True)
    parser.add_argument("--audience", choices=("public", "private"), required=True)
    parser.add_argument("--detail-source", type=Path)
    parser.add_argument("--detail-svg", type=Path)
    args = parser.parse_args(argv)
    if bool(args.detail_source) != bool(args.detail_svg):
        parser.error("la paire détaillée complète est requise")
    if args.detail_source and (args.family != "global" or args.audience != "public"):
        parser.error("comparer une vue globale publique à une vue détaillée privée")
    try:
        source, svg = (path.read_text(encoding="utf-8") for path in (args.source, args.svg))
        report = audit_pair(source, svg, family=args.family, audience=args.audience)
        failed = bool(report["blocking"])
        if args.detail_source and args.detail_svg:
            detail = args.detail_source.read_text(encoding="utf-8")
            detail_report = audit_pair(detail, args.detail_svg.read_text(encoding="utf-8"),
                                       family="detail", audience="private")
            report["detail"] = detail_report
            failed = failed or bool(detail_report["blocking"])
            report["comparison"] = (
                {"assessment": "NOT_COMPARABLE"} if failed else compare_views(source, detail)
            )
    except (OSError, ValueError, ET.ParseError, DefusedXmlException, KeyError, TypeError):
        print(json.dumps({"assessment": "NOT_EVALUATED", "error": "INVALID_OR_UNREADABLE_PAIR"}))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
