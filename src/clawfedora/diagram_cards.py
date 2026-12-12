"""Editable editorial presentation cards, intentionally without technical links."""
from __future__ import annotations

import re
from itertools import combinations
from textwrap import wrap
from typing import Any
from xml.etree import ElementTree as ET

from clawfedora.diagram_layouts import NODE_TYPES, _absolute, _place, _typed_list
from clawfedora.diagram_publication import _bounded
from clawfedora.diagram_visual import finish_svg, refined

WIDTH = 420
HEIGHT = 252
MARGIN = 24
GAP = 20
INK = "#1D2950"
MUTED = "#4F5D7E"
FONT = "Inter, Segoe UI, Noto Sans, Helvetica, Arial, sans-serif"
# Native shapes, not external logos or images. Each part fits a 36 x 36 tile.
ICONS: dict[str, tuple[tuple[str, int, int, int, int], ...]] = {
    "component": (("rhombus", 2, 2, 32, 32),),
    "person": (("ellipse", 11, 0, 14, 14), ("rect", 5, 18, 26, 16)),
    "access": (("rect", 2, 2, 32, 22), ("rect", 10, 28, 16, 5)),
    "host": (("rect", 2, 1, 32, 14), ("rect", 2, 20, 32, 14)),
    "service": (("rhombus", 2, 2, 32, 32),),
    "database": (("cylinder", 4, 0, 28, 34),),
    "storage": (("rect", 2, 1, 32, 14), ("rect", 2, 20, 32, 14)),
    "security": (("rhombus", 4, 0, 28, 36),),
    "monitoring": (("rect", 2, 21, 8, 13), ("rect", 14, 11, 8, 23),
                   ("rect", 26, 2, 8, 32)),
    "backup": (("rect", 2, 13, 32, 21), ("triangle", 9, 0, 18, 10)),
    "pipeline": (("rect", 1, 12, 9, 12), ("rect", 14, 12, 9, 12),
                 ("rect", 27, 12, 9, 12)),
}
SHAPES = {"rect", "ellipse", "rhombus", "triangle", "cylinder"}
Box = tuple[int, int, int, int]


def _text(value: object, limit: int, name: str) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip() or not value.isprintable()):
        raise ValueError(f"Draw.io: {name} texte imprimable de 1 à {limit} caractères")
    return value


def _lines(value: str, width: int, size: int) -> list[str]:
    return wrap(value, max(1, int((width - 8) / (size * .68))))


def _text_height(value: str, width: int, size: int) -> int:
    return len(_lines(value, width, size)) * (size + 3) + 10


def _row_metrics(
    cards: list[tuple[str, str, list[str], str]], start: int,
) -> tuple[int, int, int, int, int]:
    """Align the row's titles, descriptions and tags without a fixed empty area."""
    title_h = max(44, max(
        _text_height(f"{start + index + 1:02d} · {card[0]}", 334, 22)
        for index, card in enumerate(cards)
    ))
    desc_y = 23 + title_h + 8
    desc_h = max(_text_height(card[1], 384, 18) for card in cards)
    tag_y = desc_y + desc_h + 8
    height = tag_y + 36 + 12 if any(card[2] for card in cards) else desc_y + desc_h + 18
    return title_h, desc_y, desc_h, tag_y, height


def _cell(
    root: ET.Element, ident: str, parent: str, box: Box, value: str, role: str,
    *, fill: str = "none", stroke: str = "none", font: str = INK,
    size: int = 17, bold: bool = False, shape: str = "rect", center: bool = False,
) -> ET.Element:
    native_shape = "rectangle" if shape == "rect" else shape
    style = (
        f"shape={native_shape};html=0;whiteSpace=wrap;spacing=0;"
        f"fillColor={fill};strokeColor={stroke};fontColor={font};fontSize={size};"
        f"fontStyle={int(bold)};align={'center' if center else 'left'};"
        f"verticalAlign={'middle' if center else 'top'};fontFamily=Inter;"
    )
    if role in {"panel", "pill"}:
        style += "rounded=1;arcSize=12;"
    cell = ET.SubElement(root, "mxCell", {
        "id": ident, "parent": parent, "vertex": "1", "value": value,
        "style": style, "clawfedoraCardRole": role, "clawfedoraCardShape": shape,
    })
    ET.SubElement(cell, "mxGeometry", {"as": "geometry"})
    _place(cell, *box)
    return cell


def compose_cards(page: ET.Element, data: dict[str, Any]) -> None:
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    if (root.findall("mxCell[@edge='1']") or data.get("boundaries")
            or data.get("edge_types") or data.get("edge_labels")
            or data.get("routing", "legacy") != "legacy"):
        raise ValueError("Draw.io: cards est une présentation sans flux ni frontières")
    nodes = root.findall("mxCell[@vertex='1']")
    columns = data.get("card_columns", 2)
    if type(columns) is not int or columns not in (1, 2):
        raise ValueError("Draw.io: card_columns vaut 1 ou 2")
    kinds = _typed_list(data, "node_types", len(nodes), NODE_TYPES, "component")
    cards = data.get("cards")
    if not isinstance(cards, list) or len(cards) != len(nodes):
        raise ValueError("Draw.io: cards exige une description par nœud")
    parsed: list[tuple[str, str, list[str], str]] = []
    for node, card in zip(nodes, cards, strict=True):
        if not isinstance(card, dict) or set(card) - {"description", "tools", "phase"}:
            raise ValueError("Draw.io: champs de carte non reconnus")
        title = _text(node.get("value"), 60, "titre de carte")
        desc = _text(card.get("description"), 120, "description")
        tools = card.get("tools", [])
        if not isinstance(tools, list) or len(tools) > 2:
            raise ValueError("Draw.io: deux étiquettes techniques maximum par carte")
        tags = [_text(tag, 20, "étiquette") for tag in tools]
        phase = _text(card["phase"], 48, "phase") if "phase" in card else ""
        parsed.append((title, desc, tags, phase))
    phases = list(dict.fromkeys(item[3] for item in parsed))
    if (len(phases) > 4 or len(phases) > 1 and "" in phases
            or [item[3] for item in parsed] != sorted(
                (item[3] for item in parsed), key=phases.index)):
        raise ValueError("Draw.io: phases contiguës, toutes nommées, quatre maximum")
    subtitle = _bounded(data, "subtitle", 120)
    badge = _bounded(data, "status_badge", 60)
    footnote = _bounded(data, "footnote", 200)
    page.set("clawfedoraPresentation", "cards")
    for node in nodes:
        root.remove(node)

    inner = columns * WIDTH + (columns - 1) * GAP
    y = MARGIN
    header = _text(page.get("name"), 60, "titre")
    h = _text_height(header, inner, 28)
    _cell(root, "card-header", "1", (MARGIN, y, inner, h), header, "text",
          size=28, bold=True)
    y += h + 8
    if subtitle:
        h = _text_height(subtitle, inner, 18)
        _cell(root, "card-subtitle", "1", (MARGIN, y, inner, h), subtitle,
              "text", size=18, font=MUTED)
        y += h + 8
    if badge:
        h = _text_height(badge, inner, 15)
        _cell(root, "card-status", "1", (MARGIN, y, inner, h), badge,
              "pill", fill="#E5EDF6", size=15, bold=True, center=True)
        y += h + 12
    reading = "Repères numérotés : ordre de lecture, pas un flux technique."
    h = _text_height(reading, inner, 15)
    _cell(root, "card-reading", "1", (MARGIN, y, inner, h), reading, "text",
          font=MUTED, size=15)
    y += h + 8

    index = 0
    for phase in phases:
        if phase:
            h = _text_height(phase, inner, 21)
            _cell(root, f"card-phase-{index}", "1", (MARGIN, y, inner, h), phase,
                  "text", size=21, bold=True)
            y += h + 8
        count = sum(item[3] == phase for item in parsed)
        title_h, desc_y, desc_h, tag_y, row_h = 81, 110, 90, 207, HEIGHT
        compact = refined(page)
        for pos in range(count):
            if compact and pos % columns == 0:
                row = parsed[index:index + min(columns, count - pos)]
                title_h, desc_y, desc_h, tag_y, row_h = _row_metrics(row, index)
            title, desc, tags, _phase = parsed[index]
            fill, accent = NODE_TYPES[kinds[index]]
            parent = f"n{index}"
            x = MARGIN + (pos % columns) * (WIDTH + GAP)
            _cell(root, parent, "1", (x, y, WIDTH, row_h), "", "panel",
                  fill="#FFFFFF", stroke="#C9D3E2")
            prefix = f"card-{index}-"
            _cell(root, prefix + "accent", parent, (14, 10, 392, 4), "",
                  "icon", fill=accent)
            for part, (shape, ix, iy, iw, ih) in enumerate(ICONS[kinds[index]]):
                _cell(root, prefix + f"icon-{part}", parent, (18 + ix, 30 + iy, iw, ih),
                      "", "icon", fill=accent, shape=shape)
            _cell(root, prefix + "title", parent, (68, 23, 334, title_h),
                  f"{index + 1:02d} · {title}", "text", size=22 if compact else 20, bold=True)
            _cell(root, prefix + "description", parent, (18, desc_y, 384, desc_h),
                  desc, "text", size=18 if compact else 17)
            for tag_index, tag in enumerate(tags):
                _cell(root, prefix + f"tag-{tag_index}", parent,
                      (18 + tag_index * 195, tag_y, 189, 36), tag, "pill",
                      fill=fill, size=14, center=True)
            index += 1
            if (pos + 1) % columns == 0 or pos + 1 == count:
                y += row_h + GAP
    if footnote:
        h = _text_height(footnote, inner, 15)
        _cell(root, "card-note", "1", (MARGIN, y, inner, h), footnote,
              "text", font=MUTED, size=15)


def _cells(page: ET.Element) -> dict[str, ET.Element]:
    root = page.find("mxGraphModel/root")
    if root is None or root.findall("mxCell[@edge='1']"):
        raise ValueError("Draw.io: présentation cards invalide")
    cells = {cell.attrib["id"]: cell for cell in root.findall("mxCell[@vertex='1']")}
    if not cells or any(cell.get("parent") != "1" and (
        cell.get("parent", "") not in cells
        or cells[cell.get("parent", "")].get("parent") != "1"
        or cells[cell.get("parent", "")].get("clawfedoraCardRole") != "panel"
    ) for cell in cells.values()):
        raise ValueError("Draw.io: hiérarchie de carte invalide")
    return cells


def card_geometry(page: ET.Element) -> dict[str, Any]:
    cells = _cells(page)
    boxes = {key: _absolute(cell, cells) for key, cell in cells.items()}
    overlaps: list[list[str]] = []
    for (first, a), (second, b) in combinations(boxes.items(), 2):
        if cells[first].get("parent") != cells[second].get("parent"):
            continue
        if max(a[0], b[0]) < min(a[0] + a[2], b[0] + b[2]) and (
            max(a[1], b[1]) < min(a[1] + a[3], b[1] + b[3])
        ):
            overlaps.append([first, second])
    for key, (x, y, w, h) in boxes.items():
        parent = cells[key].get("parent", "")
        if parent in boxes:
            px, py, pw, ph = boxes[parent]
            if x < px or y < py or x + w > px + pw or y + h > py + ph:
                overlaps.append([key, parent])
    return {"title": page.get("name"), "node_overlaps": overlaps,
            "edge_through_nodes": [], "non_orthogonal_edges": [],
            "assessment": "GEOMETRY_SIGNALS_ONLY", "native_visual_review": "NOT_EVALUATED"}


def _color(value: str) -> str:
    if value != "none" and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise ValueError("Draw.io: couleur de carte invalide")
    return value


def _render_cell(svg: ET.Element, cell: ET.Element, box: Box) -> None:
    x, y, w, h = box
    role, shape = cell.get("clawfedoraCardRole"), cell.get("clawfedoraCardShape")
    if role not in {"panel", "pill", "text", "icon"} or shape not in SHAPES:
        raise ValueError("Draw.io: forme de carte non reconnue")
    fields = dict(field.split("=", 1) for field in cell.get("style", "").split(";")
                  if "=" in field)
    paint = {"fill": _color(fields.get("fillColor", "none")),
             "stroke": _color(fields.get("strokeColor", "none"))}
    if role != "text":
        if shape == "ellipse":
            ET.SubElement(svg, "ellipse", {"cx": str(x + w / 2), "cy": str(y + h / 2),
                          "rx": str(w / 2), "ry": str(h / 2), **paint})
        elif shape in {"rhombus", "triangle"}:
            points = (f"{x+w/2},{y} {x+w},{y+h/2} {x+w/2},{y+h} {x},{y+h/2}"
                      if shape == "rhombus" else f"{x},{y} {x+w},{y+h/2} {x},{y+h}")
            ET.SubElement(svg, "polygon", {"points": points, **paint})
        elif shape == "cylinder":
            ry = h / 6
            ET.SubElement(svg, "rect", {"x": str(x), "y": str(y + ry),
                          "width": str(w), "height": str(h - 2 * ry), **paint})
            for cy in (y + h - ry, y + ry):
                ET.SubElement(svg, "ellipse", {"cx": str(x + w / 2), "cy": str(cy),
                              "rx": str(w / 2), "ry": str(ry), **paint})
        else:
            ET.SubElement(svg, "rect", {"x": str(x), "y": str(y), "width": str(w),
                          "height": str(h), "rx": "10" if role in {"panel", "pill"} else "0",
                          **paint})
    value = cell.get("value", "")
    if not value:
        return
    size = int(fields.get("fontSize", "17"))
    if not 12 <= size <= 32:
        raise ValueError("Draw.io: taille de texte de carte invalide")
    center = fields.get("align") == "center"
    line_height = size + 3
    lines = _lines(value, w, size)
    if len(lines) * line_height > h:
        raise ValueError("Draw.io: texte de carte trop dense ; raccourcir ou scinder la vue")
    tx = x + w // 2 if center else x + 2
    baseline = y + (h - len(lines) * line_height) // 2 + size if center else y + size
    text = ET.SubElement(svg, "text", {"x": str(tx), "font-size": str(size),
                         "font-family": FONT, "fill": _color(fields.get("fontColor", INK)),
                         "font-weight": "700" if fields.get("fontStyle") == "1" else "400",
                         "text-anchor": "middle" if center else "start"})
    for index, line in enumerate(lines):
        ET.SubElement(text, "tspan", {"x": str(tx),
                      "y": str(baseline + index * line_height)}).text = line


def export_cards(page: ET.Element) -> str:
    cells = _cells(page)
    boxes = {key: _absolute(cell, cells) for key, cell in cells.items()}
    if card_geometry(page)["node_overlaps"]:
        raise ValueError("Draw.io: chevauchement de cartes ou de leurs éléments")
    width = max(x + w for x, _, w, _ in boxes.values()) + MARGIN
    height = max(y + h for _, y, _, h in boxes.values()) + MARGIN
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", role="img",
                     viewBox=f"0 0 {width} {height}")
    ET.SubElement(svg, "title").text = page.get("name")
    ET.SubElement(svg, "desc").text = (
        "Présentation fonctionnelle par cartes numérotées, sans flux technique "
        "ni preuve de déploiement."
    )
    ET.SubElement(svg, "rect", width=str(width), height=str(height), fill="#F5F8FC")
    for key, cell in cells.items():
        _render_cell(svg, cell, boxes[key])
    result = finish_svg(page, svg)
    if len(result.encode("utf-8")) > 16_000:
        raise ValueError("Draw.io: export SVG de carte trop volumineux ; scinder la vue")
    return result
