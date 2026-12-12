"""G08 synthetic regression evidence; never a native or human qualification."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET

from clawfedora.diagram_audit import audit_pair, compare_views
from clawfedora.diagram_gallery import REFERENCES, VARIANTS
from clawfedora.public_boundary import public_text_problems


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _family(name: str) -> str:
    if name.startswith("presentation"):
        return "presentation"
    if name.startswith("architecture-detaillee"):
        return "detail"
    if name.startswith("architecture-globale") or name == "segmentation-reseau":
        return "global"
    return "pedagogical"


def _without_theme(source: str) -> str:
    document = SafeET.fromstring(source)
    page = document.find("diagram")
    if page is None:
        raise ValueError("G08: page absente")
    page.attrib.pop("clawfedoraTheme", None)
    return ET.tostring(document, encoding="unicode")


def _without_paint(svg: str) -> str:
    root = SafeET.fromstring(svg)
    for element in root.iter():
        for key in ("fill", "stroke"):
            element.attrib.pop(key, None)
    return ET.tostring(root, encoding="unicode")


def _card_values(source: str) -> list[tuple[str, str, str]]:
    root = SafeET.fromstring(source)
    return [(cell.get("id", ""), cell.get("parent", ""), cell.get("value", ""))
            for cell in root.findall("diagram/mxGraphModel/root/mxCell[@vertex='1']")]


def _edge_values(source: str) -> list[tuple[str, str, str, str, str]]:
    root = SafeET.fromstring(source)
    return [(cell.get("id", ""), cell.get("source", ""), cell.get("target", ""),
             cell.get("value", ""), cell.get("clawfedoraFlow", ""))
            for cell in root.findall("diagram/mxGraphModel/root/mxCell[@edge='1']")]


def verify_gallery(artifacts: dict[str, str], commit: str) -> dict[str, Any]:
    """Bind all gallery pairs and variants to a synthetic revision report."""
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("G08: SHA de révision exact requis")
    names = (*REFERENCES, *(variant[0] for variant in VARIANTS))
    expected = {"manifest.json", *(f"{name}.{ext}" for name in names
                                    for ext in ("drawio", "svg"))}
    if set(artifacts) != expected:
        raise ValueError("G08: galerie incomplète ou fichier inattendu")
    manifest = json.loads(artifacts["manifest.json"])
    if (
        manifest.get("assessment") != "SYNTHETIC_GALLERY_NOT_NATIVE_QUALIFICATION"
        or manifest.get("human_review") != "NOT_RUN"
        or manifest.get("target_workstation") != "NOT_TESTED"
        or set(manifest["examples"]) != set(names)
    ):
        raise ValueError("G08: manifeste synthétique incohérent")
    results: dict[str, Any] = {}
    for name in names:
        source, svg = artifacts[f"{name}.drawio"], artifacts[f"{name}.svg"]
        entry = manifest["examples"][name]
        family = _family(name)
        audience = "private" if family == "detail" else "public"
        if (
            entry["audience"] != audience or entry["drawio_sha256"] != _sha(source)
            or entry["svg_sha256"] != _sha(svg)
            or public_text_problems(source) or public_text_problems(svg)
        ):
            raise ValueError(f"G08: empreinte ou diffusion incohérente : {name}")
        report = audit_pair(source, svg, family=family, audience=audience)
        if report["blocking"] or report["pair_matches"] is not True:
            raise ValueError(f"G08: paire refusée : {name}")
        results[name] = report
    for name in ("architecture-globale", "architecture-detaillee", "architecture-globale-mobile"):
        if (
            _without_theme(artifacts[f"{name}.drawio"])
            != _without_theme(artifacts[f"{name}-dark.drawio"])
            or _without_paint(artifacts[f"{name}.svg"])
            != _without_paint(artifacts[f"{name}-dark.svg"])
            or artifacts[f"{name}.svg"] == artifacts[f"{name}-dark.svg"]
        ):
            raise ValueError(f"G08: variante sombre divergente : {name}")
    if _card_values(artifacts["presentation.drawio"]) != _card_values(
        artifacts["presentation-mobile.drawio"]
    ):
        raise ValueError("G08: contenu des cartes mobiles divergent")
    original = artifacts["architecture-globale.drawio"]
    mobile = artifacts["architecture-globale-mobile.drawio"]
    if (
        _card_values(original) != _card_values(mobile)
        or _edge_values(original) != _edge_values(mobile)
        or compare_views(original, mobile)["assessment"] != "LITERAL_SUBSET_MATCH"
        or results["architecture-globale-mobile"]["target_readability"]["min_text_px"] < 11
        or results["architecture-globale-mobile-dark"]["target_readability"]["min_text_px"] < 11
    ):
        raise ValueError("G08: contenu ou lisibilité nominale de l'architecture mobile divergents")
    comparison = compare_views(artifacts["architecture-globale.drawio"],
                               artifacts["architecture-detaillee.drawio"])
    if comparison["assessment"] != "LITERAL_SUBSET_MATCH":
        raise ValueError("G08: correspondance des architectures à revoir")
    return {
        "schema": 1, "tested_commit": commit,
        "assessment": "G08_SYNTHETIC_REGRESSION_PASS",
        "manifest_sha256": _sha(artifacts["manifest.json"]),
        "pair_count": len(results), "pairs": results, "comparison": comparison,
        "theme_structure_preserved": True, "mobile_card_values_preserved": True,
        "mobile_architecture_graph_preserved": True,
        "native_visual_review": "NOT_RUN", "technical_truth_review": "NOT_RUN",
        "human_comprehension": "NOT_RUN", "target_workstation": "NOT_TESTED",
        "remote_actions_executed": False, "score": None,
    }
