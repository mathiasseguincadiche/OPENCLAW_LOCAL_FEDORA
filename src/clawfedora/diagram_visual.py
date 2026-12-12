"""Opt-in SVG presentation, accessible metadata and declared support signals.

No browser, font file, external resource or claim of accessibility conformance.
The native Draw.io source retains the light editing palette.
"""
from __future__ import annotations

import math
from textwrap import wrap
from typing import Any
from xml.etree import ElementTree as ET

from clawfedora.diagram_publication import _bounded, svg_text_sizes

TARGET_WIDTHS = {"github_readme": 950, "notion": 760, "notion_narrow": 700, "telephone": 375}
# Named, opaque colours only; not a global inversion. Text and arrowheads use
# the same mapped paints as the shapes they describe.
DARK_PAINT = {
    "#F5F8FC": "#101827", "#FFFFFF": "#202C40",
    "#E8F0F8": "#26354A", "#E5EDF6": "#29384D",
    "#D7E2EF": "#34465F", "#E2EAF4": "#2C3D54", "#EEF3F9": "#253449",
    "#E5EEFE": "#243956", "#EFE6FE": "#382C50",
    "#E7F6EC": "#203D36", "#FEF1EF": "#482C34",
    "#FDE4EF": "#442C45", "#FFF0E1": "#46372B", "#E2F5F1": "#203D42",
    "#1D2950": "#F1F5FF", "#0D1640": "#FFFFFF", "#4F5D7E": "#BECDE5",
    "#94A7C2": "#95ABC8", "#C9D3E2": "#7D91AE",
    "#2469FB": "#93C5FD", "#7B34F0": "#C4B5FD", "#15803D": "#86EFAC",
    "#B42318": "#FCA5A5", "#DD2F7F": "#F9A8D4", "#C2410C": "#FDBA74",
    "#0B7D73": "#5EEAD4",
}


def configure_visual(page: ET.Element, data: dict[str, Any]) -> None:
    for key, attr, options in (
        ("theme", "clawfedoraTheme", ("light", "dark")),
        ("visual_profile", "clawfedoraVisualProfile", ("legacy", "refined")),
        ("target_support", "clawfedoraTargetSupport", (*TARGET_WIDTHS, "full_size")),
    ):
        if key in data:
            value = data[key]
            if not isinstance(value, str) or value not in options:
                raise ValueError(f"Draw.io: {key} non reconnu")
            page.set(attr, value)
    if "alt_description" in data:
        description = _bounded(data, "alt_description", 360)
        if not description:
            raise ValueError("Draw.io: alt_description non vide requis")
        page.set("clawfedoraAltDescription", description)


def refined(page: ET.Element) -> bool:
    return page.get("clawfedoraVisualProfile") == "refined"


def text_lines(value: str, width: int, size: int) -> list[str]:
    return wrap(value, max(1, int(width / (size * .72))))


def render_header(
    svg: ET.Element, width: int, title: str, subtitle: str, badge: str, font: str,
) -> int:
    """Stack independent lines instead of fitting a badge beside a long title."""
    left = 26
    available = width - 2 * left
    title_lines = text_lines(title, available, 24)
    subtitle_lines = text_lines(subtitle, available, 16)
    badge_lines = text_lines(badge, available - 24, 14)
    height = 20 + 30 * len(title_lines)
    if subtitle_lines:
        height += 8 + 21 * len(subtitle_lines)
    if badge_lines:
        height += 10 + 19 * len(badge_lines) + 12
    height += 18
    cursor = -height + 20
    for lines, size, step, color, weight in (
        (title_lines, 24, 30, "#0D1640", "700"),
        (subtitle_lines, 16, 21, "#4F5D7E", "400"),
    ):
        if not lines:
            continue
        for line in lines:
            ET.SubElement(svg, "text", {"x": str(left), "y": str(cursor + size),
                          "font-size": str(size), "font-family": font,
                          "font-weight": weight, "fill": color}).text = line
            cursor += step
        if lines is title_lines and subtitle_lines:
            cursor += 8
    if badge_lines:
        cursor += 10
        badge_height = 19 * len(badge_lines) + 12
        ET.SubElement(svg, "rect", x=str(left), y=str(cursor), width=str(available),
                      height=str(badge_height), rx="8", fill="#FFFFFF", stroke="#C9D3E2")
        for index, line in enumerate(badge_lines):
            ET.SubElement(svg, "text", {"x": str(left + 12),
                          "y": str(cursor + 20 + index * 19), "font-family": font,
                          "font-size": "14", "fill": "#1D2950"}).text = line
    ET.SubElement(svg, "line", x1=str(left), y1="-6", x2=str(width - left), y2="-6",
                  stroke="#C9D3E2")
    return height


def finish_svg(page: ET.Element, svg: ET.Element) -> str:
    """Finish the SVG from source metadata, without altering geometry or labels."""
    title = svg.find("title")
    desc = svg.find("desc")
    description = page.get("clawfedoraAltDescription")
    if description and desc is not None:
        desc.text = description
    if (
        (description or refined(page) or page.get("clawfedoraTheme") == "dark")
        and title is not None and desc is not None
    ):
        title.set("id", "diagram-title")
        desc.set("id", "diagram-description")
        svg.set("aria-labelledby", "diagram-title diagram-description")
    if page.get("clawfedoraTheme") == "dark":
        for element in svg.iter():
            for field in ("fill", "stroke"):
                paint = element.get(field, "").upper()
                if paint in DARK_PAINT:
                    element.set(field, DARK_PAINT[paint])
    result = ET.tostring(svg, encoding="unicode")
    if any(page.get(key) for key in ("clawfedoraTheme", "clawfedoraAltDescription",
                                     "clawfedoraVisualProfile")) and len(result.encode()) > 16_000:
        raise ValueError("Draw.io: export SVG trop volumineux ; répartir la vue")
    return result


def target_readability(page: ET.Element, svg: str) -> dict[str, Any] | None:
    target = page.get("clawfedoraTargetSupport")
    if target is None:
        return None
    width, sizes = svg_text_sizes(svg)
    if target not in TARGET_WIDTHS and target != "full_size":
        raise ValueError("Draw.io: support de lecture inconnu")
    display = width if target == "full_size" else TARGET_WIDTHS[target]
    scale = min(display, width) / width
    too_small = sum(size * scale < 11 for size in sizes)
    return {
        "support": target, "width_px": display,
        "min_text_px": math.floor(min(sizes) * scale * 10) / 10 if sizes else None,
        "texts_below_11px": too_small,
        "recommendation": (
            "SPLIT_OR_OPEN_FULL_SIZE" if too_small else
            "REVIEW_AT_TARGET_WIDTH" if sizes else "TEXT_ALTERNATIVE_REQUIRED"
        ),
        "assessment": "NOMINAL_TEXT_SIZE_ONLY",
    }
