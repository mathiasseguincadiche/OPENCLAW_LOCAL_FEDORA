"""Native editable diagrams and bounded structural checks; no editor or network."""

from __future__ import annotations

import base64
import binascii
import math
import zlib
from textwrap import wrap
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from clawfedora.diagram_cards import export_cards
from clawfedora.diagram_edges import label_anchor, label_box, numbered_markers, route
from clawfedora.diagram_layouts import (
    BOUNDARY_BAND_HEIGHT,
    BOUNDARY_BANDS,
    BOUNDARY_COLORS,
    BOUNDARY_STROKES,
    _absolute,
    _ancestors,
    canvas_width,
)
from clawfedora.diagram_pictograms import pictograms, render_pictogram
from clawfedora.diagram_visual import finish_svg, refined, render_header, text_lines


def _document(content: str) -> ET.Element:
    if not content.strip() or len(content.encode()) > 60000:
        raise ValueError("Draw.io: XML limité à 60000 octets")
    try:
        return SafeET.fromstring(content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except DefusedXmlException as exc:
        raise ValueError("Draw.io: DTD, entités et références externes interdites") from exc
    except ET.ParseError as exc:
        raise ValueError("Draw.io: XML invalide") from exc


def normalize_diagram(content: str) -> str:
    """Import the editor's usual compressed save, with a strict inflation budget."""
    document = _document(content)
    changed = False
    if document.tag == "mxfile":
        pages = document.findall("diagram")
        if not 1 <= len(pages) <= 8:
            raise ValueError("Draw.io: 1 à 8 pages requises")
        for page in pages:
            if page.find("mxGraphModel") is not None or not (page.text or "").strip():
                continue
            try:
                encoded = base64.b64decode((page.text or "").strip().encode("ascii"), validate=True)
                decoder = zlib.decompressobj(wbits=-15)
                # URI encoding may triple the UTF-8 size; no unrestricted flush/inflate.
                inflated = decoder.decompress(encoded, 180001)
                if len(inflated) > 180000 or not decoder.eof or decoder.unused_data:
                    raise ValueError("Draw.io: contenu décompressé trop volumineux ou invalide")
                model = _document(unquote(inflated.decode("utf-8"), errors="strict"))
                if model.tag != "mxGraphModel":
                    raise ValueError("Draw.io: graphe compressé invalide")
                page.text = None
                page.append(model)
                changed = True
            except (binascii.Error, zlib.error, UnicodeError) as exc:
                raise ValueError("Draw.io: sauvegarde compressée invalide") from exc
    if changed:
        document.set("compressed", "false")
        content = ET.tostring(document, encoding="unicode")
    inspect_diagram(content)
    return content


def native_diagram(labels: list[str], edges: list[list[int]]) -> str:
    document = ET.Element("mxfile", {"host": "clawfedora", "compressed": "false"})
    page = ET.SubElement(document, "diagram", {"id": "infrastructure", "name": "Infrastructure"})
    model = ET.SubElement(page, "mxGraphModel", {"grid": "1", "gridSize": "10"})
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
    for index, label in enumerate(labels):
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"n{index}",
                "value": label,
                "vertex": "1",
                "parent": "1",
                "style": "rounded=1;whiteSpace=wrap;html=0;fillColor=#FFFFFF;"
                "fontColor=#1D2950;fontSize=13;strokeColor=#4F5D7E;strokeWidth=1.5;",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {
                "x": "170",
                "y": str(index * 70 + 20),
                "width": "330",
                "height": "48",
                "as": "geometry",
            },
        )
    for index, (source, target) in enumerate(edges):
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"e{index}",
                "edge": "1",
                "parent": "1",
                "source": f"n{source}",
                "target": f"n{target}",
                "style": "edgeStyle=segmentEdgeStyle;html=0;endArrow=block;endFill=1;"
                "strokeColor=#4F5D7E;strokeWidth=2;exitX=0;exitY=0.5;entryX=0;entryY=0.5;",
            },
        )
        geometry = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
        points = ET.SubElement(geometry, "Array", {"as": "points"})
        for node in (source, target):
            ET.SubElement(points, "mxPoint", {"x": str(80 + index * 5), "y": str(node * 70 + 44)})
    result = ET.tostring(document, encoding="unicode")
    inspect_diagram(result)
    return result


def multi_view_diagram(
    labels: list[str], edges: list[list[int]], views: list[dict[str, Any]],
) -> str:
    """One editable Draw.io file with independent bounded views (no flattening).

    Each page is a self-contained graph with its own export.
    """
    if len(views) > 7:
        raise ValueError("Draw.io: 8 vues maximum, vue principale comprise")
    document = ET.fromstring(native_diagram(labels, edges))
    first = document.find("diagram")
    if first is None:
        raise ValueError("Draw.io: vue principale manquante")
    first.set("id", "view-1")
    for index, view in enumerate(views, 2):
        title = view.get("title")
        nodes, links = view.get("nodes"), view.get("edges", [])
        if (
            not isinstance(title, str) or not 1 <= len(title.strip()) <= 60
            or any(c in title for c in "\r\n\x00")
            or not isinstance(nodes, list) or not 1 <= len(nodes) <= 8
            or any(not isinstance(label, str) or not label.strip()
                   or len(label) > 60 for label in nodes)
            or not isinstance(links, list) or len(links) > 12
            or any(not isinstance(link, list) or len(link) != 2
                   or any(type(n) is not int or not 0 <= n < len(nodes) for n in link)
                   for link in links)
        ):
            raise ValueError("Draw.io: titre ou graphe d'une vue invalide")
        other = ET.fromstring(native_diagram(nodes, links))
        page = other.find("diagram")
        if page is None:
            raise ValueError("Draw.io: vue non générée")
        page.set("id", f"view-{index}")
        page.set("name", title.strip())
        document.append(page)
    xml = ET.tostring(document, encoding="unicode")
    inspect_diagram(xml)
    return xml


def inspect_diagram(content: str) -> dict[str, Any]:
    """Check plain XML and editable graph structure, never infrastructure correctness."""
    document = _document(content)
    models = (
        [document]
        if document.tag == "mxGraphModel"
        else document.findall("diagram/mxGraphModel")
        if document.tag == "mxfile"
        else []
    )
    if (
        not 1 <= len(models) <= 8
        or document.tag == "mxfile"
        and len(document.findall("diagram")) != len(models)
    ):
        raise ValueError("Draw.io: enregistrer 1 à 8 pages en XML non compressé")
    shapes = links = 0
    for model in models:
        root = model.find("root")
        if root is None:
            raise ValueError("Draw.io: racine du graphe absente")
        cells = list(root.iter("mxCell"))
        identities = [
            cell.get("id") or parent.get("id")
            for parent in root
            for cell in ([parent] if parent.tag == "mxCell" else parent.findall("mxCell"))
        ]
        if not 2 <= len(cells) <= 256 or len(set(identities)) != len(cells):
            raise ValueError("Draw.io: cellules trop nombreuses ou identifiants invalides")
        if not all(identities) or "0" not in identities or "1" not in identities:
            raise ValueError("Draw.io: cellules structurelles 0 et 1 requises")
        vertices = {
            identity
            for cell, identity in zip(cells, identities, strict=True)
            if cell.get("vertex") == "1"
        }
        if root.find("mxCell[@id='0']") is None or root.find("mxCell[@id='1'][@parent='0']") is None:
            raise ValueError("Draw.io: racine et couche par défaut requises")
        for cell in cells:
            vertex, edge = cell.get("vertex") == "1", cell.get("edge") == "1"
            if vertex and edge or cell.get("parent") not in {None, *identities}:
                raise ValueError("Draw.io: type ou parent de cellule invalide")
            if not (vertex or edge):
                continue
            geometry = cell.find("mxGeometry")
            if geometry is None:
                raise ValueError("Draw.io: géométrie de cellule absente")
            if edge and any(cell.get(key) not in vertices for key in ("source", "target")):
                raise ValueError("Draw.io: connexion sans extrémités connues")
            for key in ("x", "y", "width", "height"):
                try:
                    number = float(geometry.get(key, "0"))
                except ValueError as exc:
                    raise ValueError("Draw.io: coordonnées invalides") from exc
                if not math.isfinite(number) or abs(number) > 100000:
                    raise ValueError("Draw.io: coordonnées hors limites")
                if vertex and key in {"width", "height"} and number <= 0:
                    raise ValueError("Draw.io: dimensions positives requises")
            shapes += vertex
            links += edge
    return {
        "status": "PASS",
        "pages": len(models),
        "shapes": shapes,
        "links": links,
        "runtime_tested": False,
        "scope": "structure XML; infrastructure non vérifiée",
    }


def decorate_page(page: ET.Element, data: dict[str, Any]) -> None:
    """Place nodes inside editable trust boundaries and attach labels to actual edges."""
    root = page.find("mxGraphModel/root")
    assert root is not None
    nodes = root.findall("mxCell[@vertex='1']")
    links = root.findall("mxCell[@edge='1']")

    def labels(key: str, size: int) -> list[str]:
        values = data.get(key, [""] * size)
        if (not isinstance(values, list) or len(values) != size or any(
                not isinstance(v, str) or len(v) > 60 or not v.isprintable() and v
                for v in values)):
            raise ValueError(f"{key}: un libellé court par élément requis")
        return values

    groups = labels("boundaries", len(nodes))
    link_labels = labels("edge_labels", len(links))
    tops: dict[str, int] = {}
    cursor = 20
    order = list(dict.fromkeys(groups))
    for i, name in enumerate(order):
        members = [node for node, group in zip(nodes, groups, strict=True) if group == name]
        if name:
            group_id = f"group{i}"
            height = len(members) * 70 + 48
            frame = ET.Element("mxCell", id=group_id, value=name, vertex="1", parent="1",
                               style="rounded=1;html=0;verticalAlign=top;fillColor=#E8F0F8;"
                               "strokeColor=#94A7C2;fontColor=#1D2950;")
            ET.SubElement(frame, "mxGeometry", {"x": "145", "y": str(cursor), "width": "550",
                          "height": str(height), "as": "geometry"})
            root.insert(2, frame)
        for j, node in enumerate(members):
            geom = node.find("mxGeometry")
            assert geom is not None
            top = j * 70 + (38 if name else 0)
            geom.set("x", "25" if name else "170")
            geom.set("width", "500")
            geom.set("y", str(top if name else cursor + top))
            if name:
                node.set("parent", group_id)
            tops[node.attrib["id"]] = cursor + top + 24
        cursor += len(members) * 70 + (70 if name else 0)
    for i, (edge, text) in enumerate(zip(links, link_labels, strict=True)):
        edge.set("value", text)
        for point, end in zip(edge.findall("mxGeometry/Array/mxPoint"),
                              ("source", "target"), strict=True):
            point.set("y", str(tops[edge.attrib[end]]))
            point.set("x", str(14 + i * 12))


# Never embedded: the reader's first installed font of this stack renders the text.
FONT_STACK = "Inter, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
FLOW_LEGEND = {
    "application": "Applicatif",
    "administration": "Administration et déploiement",
    "monitoring": "Observabilité",
    "backup": "Sauvegarde",
}


def export_page_svg(page: ET.Element) -> str:
    """Inert SVG preview of Draw.io cells, typed flows and bounded compositions.

    Structural export only: browser legibility and infrastructure truth need
    independent review on the real target. All labels remain XML-escaped.
    """
    if page.get("clawfedoraNativeCandidate") == "1":
        raise ValueError("Draw.io: export natif requis, aperçu générique interdit")
    if page.get("clawfedoraPresentation") == "cards":
        return export_cards(page)
    root = page.find("mxGraphModel/root")
    assert root is not None
    boxes: dict[str, tuple[int, int, int, int]] = {}
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", role="img")
    ET.SubElement(svg, "title").text = page.get("name")
    ET.SubElement(svg, "desc").text = (
        "Schéma de principe : composants, frontières et flux, sans preuve de déploiement."
    )
    background = ET.SubElement(svg, "rect", fill="#F5F8FC")
    defs = ET.SubElement(svg, "defs")

    def style(cell: ET.Element, key: str, fallback: str) -> str:
        for field in cell.get("style", "").split(";"):
            name, sep, value = field.partition("=")
            if sep and name == key and value:
                return value
        return fallback

    annotations = {cell.attrib["id"]: cell.get("value", "")
                   for cell in root.findall("mxCell[@vertex='1']")
                   if cell.attrib["id"].startswith("annotation-")}
    nested = page.get("clawfedoraArchitecture") == "nested"
    vertices = root.findall("mxCell[@vertex='1']")
    by_id = {cell.attrib["id"]: cell for cell in vertices}
    icons = pictograms(page, by_id)
    semantic = page.get("clawfedoraTechnicalPictograms") == "1"
    banded = nested and page.get("clawfedoraBoundaryStyle") == "banded"
    if nested:
        # Draw ancestor frames first even after reordering native cells.
        vertices.sort(key=lambda cell: len(_ancestors(cell, by_id)))
    for cell in vertices:
        if cell.attrib["id"].startswith("annotation-"):
            continue
        if nested:
            x, y, w, h = _absolute(cell, by_id)
        else:
            g = cell.find("mxGeometry")
            assert g is not None
            x, y, w, h = (int(g.attrib[k]) for k in ("x", "y", "width", "height"))
            px, py, _, _ = boxes.get(cell.attrib["parent"], (0, 0, 0, 0))
            x, y = x + px, y + py
        ident = cell.attrib["id"]
        boxes[ident] = x, y, w, h
        frame = ident.startswith("group")
        fill = "#E8F0F8" if frame and not nested else style(cell, "fillColor", "#FFFFFF")
        stroke = "#94A7C2" if frame else style(cell, "strokeColor", "#4F5D7E")
        font = "#1D2950" if frame else style(cell, "fontColor", "#1D2950")
        paint = {"fill": fill, "stroke": stroke}
        if banded and frame:
            header_fill = style(cell, "fillColor", "")
            body_fill = style(cell, "swimlaneFillColor", "")
            line_width = style(cell, "strokeWidth", "")
            if (
                header_fill not in BOUNDARY_BANDS or body_fill not in BOUNDARY_COLORS
                or line_width not in BOUNDARY_STROKES
                or style(cell, "shape", "") != "swimlane"
                or style(cell, "startSize", "") != str(BOUNDARY_BAND_HEIGHT)
                or h < BOUNDARY_BAND_HEIGHT or w < 60
            ):
                raise ValueError("Draw.io: style de frontière à bandeau non pris en charge")
            ET.SubElement(svg, "rect", {
                "x": str(x), "y": str(y), "width": str(w), "height": str(h),
                "fill": body_fill, "stroke": stroke, "stroke-width": line_width,
            })
            ET.SubElement(svg, "rect", {
                "x": str(x), "y": str(y), "width": str(w),
                "height": str(BOUNDARY_BAND_HEIGHT), "fill": header_fill,
                "stroke": stroke, "stroke-width": line_width,
            })
            # Keep titles within the reserved 52 px header, with no new graph cells.
            lines = text_lines(cell.get("value", ""), w - 24, 15) or [""]
            if len(lines) > 2:
                raise ValueError("Draw.io: titre de frontière trop long pour le bandeau")
            label = ET.SubElement(svg, "text", {"x": str(x + 12), "fill": "#1D2950",
                                  "text-anchor": "start", "font-family": FONT_STACK,
                                  "font-size": "15", "font-weight": "700"})
            first = y + (27 if len(lines) == 1 else 18)
            for index, line in enumerate(lines):
                ET.SubElement(label, "tspan", x=str(x + 12), y=str(first + index * 18)).text = line
            continue
        if semantic and cell.get("clawfedoraKind") == "database":
            # Continuous cylinder outline, with the top ellipse separate.
            path = (f"M{x} {y+8} V{y+h-8} A{w/2} 8 0 0 0 {x+w} {y+h-8}"
                    f" V{y+8} Z")
            ET.SubElement(svg, "path", {"d": path, **paint})
            ET.SubElement(svg, "ellipse", {"cx": str(x + w / 2), "cy": str(y + 8),
                          "rx": str(w / 2), "ry": "8", **paint})
        elif cell.get("clawfedoraKind") == "database":
            # Recognizable storage shape even in the SVG preview.
            ET.SubElement(svg, "rect", {"x": str(x), "y": str(y + 8), "width": str(w),
                          "height": str(max(1, h - 16)), **paint})
            for top in (y + 8, y + h - 8):
                ET.SubElement(svg, "ellipse", {"cx": str(x + w // 2), "cy": str(top),
                              "rx": str(w // 2), "ry": "8", **paint})
        else:
            ET.SubElement(svg, "rect", {"x": str(x), "y": str(y), "width": str(w),
                          "height": str(h), "rx": "8", **paint})
        value = cell.get("value", "")
        # SVG has no automatic wrapping. Keep labels inside the actual card.
        has_icon = ident in icons
        strong = semantic and not frame and cell.get("clawfedoraKind") is not None
        max_chars = max(1, (w - 66) // 8) if has_icon else max(12, (w - 22) // 7)
        lines = wrap(value, max_chars, break_long_words=True) or [""]
        for icon in icons.get(ident, []):
            render_pictogram(svg, icon, by_id)
        if len(lines) > max(1, (h - 8) // 16) or (
            refined(page) and frame and nested and len(lines) > 2
        ):
            raise ValueError("Draw.io: libellé illisible pour la taille de la forme")
        top = y + (22 if nested else 18) if frame else y + (h - 16 * len(lines)) // 2 + 13
        tx = x + 56 if has_icon else x + w // 2
        label = ET.SubElement(svg, "text", {"x": str(tx),
                              "fill": font, "text-anchor": "start" if has_icon else "middle",
                              "font-family": FONT_STACK,
                              "font-size": "14" if (nested and frame) or strong else "13"})
        if (nested and frame) or strong:
            label.set("font-weight", "700")
        for index, line in enumerate(lines):
            ET.SubElement(label, "tspan", {"x": str(tx),
                          "y": str(top + index * 16)}).text = line

    names = {cell.attrib["id"]: cell.get("value", "")
             for cell in root.findall("mxCell[@vertex='1']")}
    width = canvas_width(page, max(x + w for x, _, w, _ in boxes.values()))
    legend_y = max(y + h for _, y, _, h in boxes.values()) + 24
    safe_markers, _, _ = numbered_markers(page)
    markers: list[tuple[str, str, str]] = []
    inline_labels: list[tuple[str, tuple[int, int, int, int]]] = []
    flows_used: list[tuple[str, str]] = []
    for index, cell in enumerate(root.findall("mxCell[@edge='1']"), 1):
        sx, sy, sw, sh = boxes[cell.attrib["source"]]
        tx, ty, tw, th = boxes[cell.attrib["target"]]
        src_cx, src_cy = sx + sw // 2, sy + sh // 2
        dst_cx, dst_cy = tx + tw // 2, ty + th // 2
        if abs(dst_cx - src_cx) > abs(dst_cy - src_cy):
            start = (sx + sw if dst_cx >= src_cx else sx, src_cy)
            end = (tx if dst_cx >= src_cx else tx + tw, dst_cy)
        else:
            start = (src_cx, sy + sh if dst_cy >= src_cy else sy)
            end = (dst_cx, ty if dst_cy >= src_cy else ty + th)
        # The generator writes explicit fractional ports in the editable cells.
        # Respect them rather than cutting diagonally through the component.
        def anchored(edge: ET.Element, box: tuple[int, int, int, int], prefix: str,
                     fallback: tuple[int, int]) -> tuple[int, int]:
            x, y, w, h = box
            px = style(edge, prefix + "X", "")
            py = style(edge, prefix + "Y", "")
            if px and py:
                return x + round(w * float(px)), y + round(h * float(py))
            return fallback

        start = anchored(cell, (sx, sy, sw, sh), "exit", start)
        end = anchored(cell, (tx, ty, tw, th), "entry", end)
        points = cell.findall("mxGeometry/Array/mxPoint")
        via = " ".join(f"L {p.attrib['x']} {p.attrib['y']}" for p in points)
        stroke = style(cell, "strokeColor", "#4F5D7E")
        # One arrowhead per flow colour, so the head matches its line.
        head = "arrow-" + stroke.lstrip("#").lower()
        if svg.find(f"defs/marker[@id='{head}']") is None:
            marker = ET.SubElement(defs, "marker", id=head, markerWidth="8", markerHeight="8",
                                   refX="8", refY="4", orient="auto")
            ET.SubElement(marker, "path", d="M0 0 L8 4 L0 8 Z", fill=stroke)
        ET.SubElement(svg, "path", {"d": f"M {start[0]} {start[1]} {via} L {end[0]} {end[1]}",
                      "fill": "none", "stroke": stroke, "stroke-width": "2",
                      "marker-end": f"url(#{head})"})
        if (flow := cell.get("clawfedoraFlow")) and (flow, stroke) not in flows_used:
            flows_used.append((flow, stroke))
        if text := cell.get("value"):
            if (page.get("clawfedoraEdgeLabels") == "inline"
                    and cell.get("clawfedoraLabelPlacement") == "inline"):
                center, _ = label_anchor(cell, route(cell, boxes))
                inline_labels.append((text, label_box(text, center)))
                continue
            position = points[0].attrib if points else {"x": str(start[0]), "y": str(start[1])}
            if cell.attrib["id"] in safe_markers:
                mx, my = safe_markers[cell.attrib["id"]]
                position = {"x": str(mx), "y": str(my)}
            markers.append((position["x"], position["y"], str(index)))
            source, target = (names[cell.attrib[key]] for key in ("source", "target"))
            heading = f"{index}. {source} → {target}"
            if refined(page):
                family = cell.get("clawfedoraFlow")
                if family:
                    heading += " · " + FLOW_LEGEND.get(family, family)
                legend_width = width - 68
                lines = [*text_lines(heading, legend_width, 14),
                         *text_lines(text, legend_width, 14)]
            else:
                lines = [*wrap(heading, 75), *wrap(text, 75)]
            for line_number, line in enumerate(lines):
                legend_y += 19
                ET.SubElement(svg, "text", {"x": "26" if line_number == 0 else "42",
                              "y": str(legend_y), "fill": "#1D2950" if refined(page) else stroke,
                              "font-family": FONT_STACK, "font-size": "14"}).text = line
            legend_y += 8
    for lane_x, mid, number in markers:
        ET.SubElement(svg, "circle", cx=lane_x, cy=mid, r="10", fill="#1D2950")
        ET.SubElement(svg, "text", {"x": lane_x, "y": str(int(mid) + 4),
                      "fill": "#ffffff", "text-anchor": "middle",
                      "font-family": FONT_STACK, "font-size": "11"}).text = number
    for text, (x, y, w, h) in inline_labels:
        ET.SubElement(svg, "rect", x=str(x), y=str(y), width=str(w), height=str(h),
                      rx="5", fill="#FFFFFF", stroke="#C9D3E2")
        ET.SubElement(svg, "text", {"x": str(x + w // 2), "y": str(y + 16),
                      "fill": "#1D2950", "text-anchor": "middle",
                      "font-family": FONT_STACK, "font-size": "14"}).text = text
    # Legend limited to the flow kinds actually used (V26).
    legend = [(FLOW_LEGEND.get(flow, flow), stroke) for flow, stroke in flows_used]
    for legend_label, legend_stroke in legend:
        legend_y += 21
        ET.SubElement(svg, "line", {"x1": "26", "y1": str(legend_y - 4), "x2": "54",
                      "y2": str(legend_y - 4), "stroke": legend_stroke, "stroke-width": "2"})
        ET.SubElement(svg, "text", {"x": "64", "y": str(legend_y), "fill": "#1D2950",
                      "font-family": FONT_STACK, "font-size": "13"}).text = legend_label
    if footnote := annotations.get("annotation-footnote"):
        legend_y += 10
        note_size = 14 if refined(page) else 12
        note_lines = (text_lines(footnote, width - 52, note_size)
                      if refined(page) else wrap(footnote, 110))
        for note_line in note_lines:
            legend_y += 19 if refined(page) else 17
            ET.SubElement(svg, "text", {"x": "26", "y": str(legend_y), "fill": "#4F5D7E",
                          "font-family": FONT_STACK, "font-size": str(note_size)}).text = note_line
    # The refined header stacks text and badge; old sources keep their exact layout.
    if refined(page):
        header = render_header(svg, width, page.get("name", "Infrastructure"),
                               annotations.get("annotation-subtitle", ""),
                               annotations.get("annotation-status-badge", ""), FONT_STACK)
        height = legend_y + 24 + header
        background.attrib.update({"x": "0", "y": str(-header), "width": str(width),
                                  "height": str(height)})
        svg.set("viewBox", f"0 {-header} {width} {height}")
        return finish_svg(page, svg)
    # The visible title is distinct from the accessible SVG title metadata.
    subtitle = annotations.get("annotation-subtitle")
    header = 46 + (24 if subtitle else 0)
    height = legend_y + (12 if markers or legend else 0) + header
    background.attrib.update({"x": "0", "y": str(-header), "width": str(width),
                              "height": str(height)})
    ET.SubElement(svg, "text", {
        "x": "26", "y": str(-header + 28), "fill": "#0D1640", "font-family": FONT_STACK,
        "font-size": "20", "font-weight": "700",
    }).text = page.get("name", "Infrastructure")
    if subtitle:
        ET.SubElement(svg, "text", {"x": "26", "y": str(-header + 52), "fill": "#4F5D7E",
                      "font-family": FONT_STACK, "font-size": "13"}).text = subtitle
    if badge := annotations.get("annotation-status-badge"):
        badge_width = 24 + 7 * len(badge)
        ET.SubElement(svg, "rect", x=str(width - 26 - badge_width), y=str(-header + 10),
                      width=str(badge_width), height="26", rx="13", fill="#ffffff",
                      stroke="#C9D3E2")
        ET.SubElement(svg, "text", {"x": str(width - 26 - badge_width // 2),
                      "y": str(-header + 28), "fill": "#1D2950", "text-anchor": "middle",
                      "font-family": FONT_STACK, "font-size": "12"}).text = badge
    ET.SubElement(svg, "line", x1="26", y1="-6", x2=str(width - 26), y2="-6",
                  stroke="#C9D3E2")
    svg.set("viewBox", f"0 {-header} {width} {height}")
    result = finish_svg(page, svg)
    advanced = nested or semantic or bool(
        page.get("clawfedoraEdgeLabels") or page.get("clawfedoraRouting")
    )
    if advanced and len(result.encode("utf-8")) > 16_000:
        raise ValueError("Draw.io: export SVG trop volumineux ; répartir la vue")
    return result
