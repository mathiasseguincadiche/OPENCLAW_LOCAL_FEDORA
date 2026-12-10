"""Publication semantics for diagrams: progress status, audience, header and readability.

V26 grammar: colour says the nature of a flow, the line says its progress (plain = built,
dashed 8 5 = planned). A presentation view and a global architecture view are public; the
detailed view, with private addresses and values still to confirm, stays private. A text
smaller than 11 px once the SVG is scaled to its real support is unreadable there.

These are structural signals. They never prove the architecture, the rendering in
Draw.io, GitHub or Notion, nor the quality of the composition.
"""
from __future__ import annotations

import math
import re
from typing import Any
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from clawfedora.diagram_layouts import _absolute, _typed_list

STATUSES = {"done": "Réalisé", "planned": "Prévu"}
AUDIENCES = ("public", "private")
PLANNED_DASH = "8 5"
SUPPORT_WIDTHS = {"github_readme": 950, "notion": 760, "telephone": 375}
MIN_TEXT_PX = 11.0
ANNOTATION = "annotation-"
PRIVATE_PATTERNS = {
    "adresse_ipv4_privee": re.compile(
        r"(?<![\w.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}"
        r"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?:/\d{1,2})?(?![\w.])"
    ),
    "adresse_ipv6_locale": re.compile(r"(?<![\w:])(?:fd[0-9a-f]{2}|fe80):[0-9a-f:]{2,}", re.I),
    "domaine_interne": re.compile(
        r"(?<![\w-])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:lan|local|internal|corp|home\.arpa)(?![\w-])",
        re.I,
    ),
    "courriel": re.compile(r"(?<![\w.+-])[\w.+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.I),
}
UNCONFIRMED = re.compile(r"à confirmer|a confirmer|TBD|TODO", re.I)


def private_markers(text: str) -> list[str]:
    """Kinds of private information found in visible text (never the values themselves)."""
    return sorted(kind for kind, pattern in PRIVATE_PATTERNS.items() if pattern.search(text))


def _bounded(data: dict[str, Any], key: str, limit: int) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if (
        not isinstance(value, str) or not 1 <= len(value.strip()) <= limit
        or value != value.strip() or not value.isprintable()
    ):
        raise ValueError(f"Draw.io: {key} court et imprimable requis ({limit} caractères)")
    return value


def audience_of(data: dict[str, Any]) -> str | None:
    audience = data.get("audience")
    if audience is not None and audience not in AUDIENCES:
        raise ValueError("Draw.io: audience public ou private")
    return audience if isinstance(audience, str) else None


def _components(root: ET.Element) -> list[ET.Element]:
    return [cell for cell in root.findall("mxCell[@vertex='1']")
            if not cell.get("id", "").startswith(("group", ANNOTATION))]


def apply_status(page: ET.Element, data: dict[str, Any]) -> bool:
    """Dash planned nodes and flows in the editable source; return True if any is planned."""
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    planned = False
    for key, cells in (("node_status", _components(root)),
                       ("edge_status", root.findall("mxCell[@edge='1']"))):
        if key not in data:
            continue
        for cell, status in zip(cells, _typed_list(data, key, len(cells), STATUSES, "done"),
                                strict=True):
            cell.set("clawfedoraStatus", status)
            if status == "planned":
                planned = True
                fields = [field for field in cell.get("style", "").split(";")
                          if field and field.partition("=")[0] not in {"dashed", "dashPattern"}]
                fields.extend(("dashed=1", f"dashPattern={PLANNED_DASH}"))
                cell.set("style", ";".join(fields) + ";")
    return planned


def annotate(page: ET.Element, data: dict[str, Any]) -> None:
    """Subtitle, global status badge and source note as editable Draw.io text cells."""
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    texts = {key: _bounded(data, key, limit) for key, limit in
             (("subtitle", 120), ("status_badge", 60), ("footnote", 200))}
    if not any(texts.values()):
        return
    by_id = {cell.get("id", ""): cell for cell in root.findall("mxCell[@vertex='1']")}
    boxes = [_absolute(cell, by_id) for cell in by_id.values()]
    right = max(x + w for x, _, w, _ in boxes)
    bottom = max(y + h for _, y, _, h in boxes)
    neutral = "strokeColor=none;fillColor=none;html=0;whiteSpace=wrap;"
    cells = {
        "subtitle": (f"text;align=left;fontSize=13;fontColor=#596A80;{neutral}",
                     (20, -36, max(300, right - 260), 22)),
        "status_badge": ("rounded=1;arcSize=50;html=0;whiteSpace=wrap;fontSize=12;"
                         "fontColor=#1D293B;fillColor=#FFFFFF;strokeColor=#C9D3E2;",
                         (max(20, right - 240), -40, 240, 26)),
        "footnote": (f"text;align=left;fontSize=11;fontColor=#596A80;{neutral}",
                     (20, bottom + 28, max(300, right - 20), 34)),
    }
    for key, (style, (x, y, width, height)) in cells.items():
        if not texts[key]:
            continue
        cell = ET.SubElement(root, "mxCell", {
            "id": ANNOTATION + key.replace("_", "-"), "value": texts[key] or "",
            "vertex": "1", "parent": "1", "style": style,
        })
        ET.SubElement(cell, "mxGeometry", {"x": str(x), "y": str(y), "width": str(width),
                                           "height": str(height), "as": "geometry"})


def publication_check(page: ET.Element, data: dict[str, Any]) -> dict[str, Any]:
    """Refuse private information in a view declared public; report it otherwise."""
    audience = audience_of(data)
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    visible = "\n".join([page.get("name", ""),
                         *(cell.get("value", "") for cell in root.iter("mxCell"))])
    markers = private_markers(visible)
    if audience == "public" and markers:
        raise ValueError(
            "Draw.io: vue publique avec une information privée (" + ", ".join(markers)
            + ") ; garder ces détails dans la vue détaillée avec audience=private"
        )
    signals = []
    if audience == "public" and UNCONFIRMED.search(visible):
        signals.append("valeur à confirmer dans une vue publique")
    if audience is None and markers:
        signals.append("diffusion non déclarée : vue à garder privée tant qu'elle contient ces "
                       "informations")
    return {"audience": audience or "NOT_DECLARED", "private_markers": markers,
            "signals": signals}


def _font_px(value: str | None) -> float | None:
    if not value:
        return None
    match = re.match(r"\s*([\d.]+)\s*(px)?\s*$", value)
    return float(match.group(1)) if match else None


def _style_font(style: str | None) -> float | None:
    for field in (style or "").split(";"):
        name, _, value = field.partition(":")
        if name.strip() == "font-size":
            return _font_px(value)
    return None


def svg_text_sizes(svg: str) -> tuple[float, list[float]]:
    """viewBox width and the effective font size of every non-empty text of an SVG."""
    if not svg.strip() or len(svg.encode()) > 4_000_000:
        raise ValueError("SVG vide ou supérieur à 4 Mo")
    try:
        root = SafeET.fromstring(svg, forbid_dtd=False, forbid_entities=True,
                                 forbid_external=True)
    except (DefusedXmlException, ET.ParseError) as exc:
        raise ValueError("SVG illisible ou entités interdites") from exc
    box = (root.get("viewBox") or "").replace(",", " ").split()
    width = float(box[2]) if len(box) == 4 else _font_px(root.get("width")) or 0.0
    if not width or not math.isfinite(width) or width <= 0:
        raise ValueError("SVG sans largeur exploitable")
    sizes: list[float] = []

    def walk(node: ET.Element, inherited: float) -> None:
        size = _style_font(node.get("style")) or _font_px(node.get("font-size")) or inherited
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in {"text", "tspan"} and (node.text or "").strip():
            sizes.append(size)
        for child in node:
            walk(child, size)

    walk(root, 16.0)
    return width, sizes


def readability(svg: str) -> dict[str, Any]:
    """Smallest displayed text at each real support width, in CSS pixels."""
    width, sizes = svg_text_sizes(svg)
    if not sizes:
        return {"viewbox_width": width, "text_count": 0, "supports": [],
                "assessment": "NO_TEXT_FOUND"}
    smallest = min(sizes)
    supports = []
    for support, target in SUPPORT_WIDTHS.items():
        scale = min(target, width) / width
        supports.append({
            "support": support, "width_px": target,
            "min_text_px": math.floor(smallest * scale * 10) / 10,
            "texts_below_11px": sum(size * scale < MIN_TEXT_PX for size in sizes),
        })
    return {
        "viewbox_width": round(width, 1), "text_count": len(sizes),
        "min_font_in_svg": smallest,
        "min_display_width_for_11px": math.ceil(MIN_TEXT_PX * width / smallest),
        "supports": supports,
        "assessment": "TEXT_SIZE_SIGNALS_ONLY_NOT_A_VISUAL_REVIEW",
    }


def svg_text(svg: str) -> str:
    """Visible text of an SVG, for privacy checks on files exported by Draw.io."""
    root = SafeET.fromstring(svg, forbid_dtd=False, forbid_entities=True, forbid_external=True)
    return "\n".join(text for text in root.itertext() if text.strip())
