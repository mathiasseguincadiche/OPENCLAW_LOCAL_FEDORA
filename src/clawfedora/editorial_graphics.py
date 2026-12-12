"""Managed graphic pairs; native rendering remains a separate human check."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as SafeET

from clawfedora.diagram_publication import publication_check
from clawfedora.diagram_review import inspect_page
from clawfedora.diagram_visual import target_readability
from clawfedora.drawio import export_page_svg, inspect_diagram
from clawfedora.editorial_identity import from_json

CRITERIA = {
    "accuracy": "Composants, frontières, sens des flux et libellés justifiés par les sources.",
    "composition": "Hiérarchie, alignements, densité et composition au service de la question.",
    "legibility": "Textes, flux et espaces à la largeur prévue ; contraste et alternative à relire.",
    "purpose": "Fonctions, mécanisme ou exploitation selon la vue, sans étiqueter le lecteur.",
    "preservation": "Exigences, relations, frontières et cohérence des vues, source éditable.",
    "security": "Diffusion explicite, aucune donnée privée publique ni secret dans les sources.",
    "evidence": "Cible distincte du réel ; preuves datées et limites des contrôles explicites.",
}


def profile(task: dict[str, Any]) -> str | None:
    outputs = task["expected_outputs"]
    if len(outputs) != 2:
        return None
    paths = [Path(item) for item in outputs]
    if paths[0].with_suffix("") != paths[1].with_suffix(""):
        return None
    extensions = {path.suffix for path in paths}
    if any(path.parts[0] not in {"diagrams", "work", "deliverables"} for path in paths):
        return None
    role = task["role"]
    if extensions == {".drawio", ".svg"} and role == "architecte-solutions":
        return "diagram"
    if extensions == {".json", ".svg"} and role in {
        "architecte-solutions", "redacteur-pedagogique",
    }:
        return "identity"
    return None


def source_path(task: dict[str, Any], kind: str) -> str:
    suffix = ".drawio" if kind == "diagram" else ".json"
    return next(
        path for path in task["expected_outputs"]
        if isinstance(path, str) and Path(path).suffix == suffix
    )


def verify_refs(task: dict[str, Any], kind: str, response: dict[str, Any]) -> None:
    source = source_path(task, kind)
    svg = str(Path(source).with_suffix(".svg"))
    files = response.get("files", {})
    left, right = files.get(source), files.get(svg)
    if not isinstance(left, str) or not isinstance(right, str):
        raise ValueError("revue graphique : paire de références manquante")
    if kind == "diagram":
        if not left.startswith("@tool-drawio:") or right != (
            "@tool-svg:" + left.removeprefix("@tool-drawio:")
        ):
            raise ValueError("revue graphique : Draw.io et SVG du même outil requis")
    else:
        parts = left.split(":")
        if len(parts) != 3 or parts[0] != "@tool-file" or parts[2] != "json" or right != (
            f"@tool-file:{parts[1]}:svg"
        ):
            raise ValueError("revue graphique : JSON et SVG du même outil requis")


def inspect_source(source: str, kind: str) -> tuple[str, list[str]]:
    if kind == "identity":
        normalized, svg = from_json(source)
        if source != normalized:
            raise ValueError("revue graphique : source JSON canonique requise")
        return svg, []
    inspect_diagram(source)
    document = SafeET.fromstring(source)
    pages = document.findall("diagram")
    if document.tag != "mxfile" or len(pages) != 1:
        raise ValueError("revue graphique : une seule vue Draw.io par paire")
    page = pages[0]
    publication = publication_check(page, {"audience": page.get("clawfedoraAudience")})
    geometry = inspect_page(page)
    issues = []
    for pair in geometry["node_overlaps"]:
        issues.append(f"Chevauchement de composants : {pair[0]} / {pair[1]}.")
    for item in geometry["edge_through_nodes"]:
        issues.append(f"Flux {item['edge']} traversant {item['node']}.")
    for edge in geometry["non_orthogonal_edges"]:
        issues.append(f"Segment non orthogonal à revoir : {edge}.")
    for pair in geometry.get("boundary_overlaps", []):
        issues.append(f"Chevauchement de frontières : {pair[0]} / {pair[1]}.")
    for item in geometry.get("boundary_containment", []):
        issues.append(f"Frontière incohérente : {item['cell']} / {item['parent']}.")
    for item in geometry.get("boundary_header_crossings", []):
        issues.append(f"Flux {item['edge']} traversant le titre de {item['boundary']}.")
    for pair in geometry.get("edge_crossings", []):
        issues.append(f"Croisement de flux à relire : {pair[0]} / {pair[1]}.")
    for pair in geometry.get("edge_shared_segments", []):
        issues.append(f"Segments de flux superposés : {pair[0]} / {pair[1]}.")
    for edge in geometry.get("inline_label_conflicts", []):
        issues.append(f"Libellé de flux en conflit : {edge}.")
    for edge in geometry.get("inline_label_fallbacks", []):
        issues.append(f"Libellé de flux reporté en légende numérotée : {edge}.")
    for edge in geometry.get("numbered_marker_conflicts", []):
        issues.append(f"Repère numéroté sans emplacement dégagé : {edge}.")
    for edge in geometry.get("numbered_marker_boundary_contacts", []):
        issues.append(f"Repère numéroté proche d'une frontière : {edge}.")
    for edge in geometry.get("inline_label_boundary_contacts", []):
        issues.append(f"Libellé de flux au contact d'une frontière : {edge}.")
    svg = export_page_svg(page)
    issues.extend(publication["signals"])
    target = target_readability(page, svg)
    if target and target["texts_below_11px"]:
        issues.append(
            f"Texte nominal sous 11 px sur {target['support']} : scinder ou ouvrir en grand."
        )
    return svg, issues


def verify_pair(task: dict[str, Any], kind: str, files: dict[str, str]) -> dict[str, str]:
    source = source_path(task, kind)
    svg_path = str(Path(source).with_suffix(".svg"))
    expected, _ = inspect_source(files[source], kind)
    if expected != files[svg_path]:
        raise ValueError("revue graphique : SVG divergent de la source")
    return {
        path: hashlib.sha256(files[path].encode("utf-8")).hexdigest()
        for path in (source, svg_path)
    }
