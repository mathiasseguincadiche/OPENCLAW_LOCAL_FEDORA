"""Opt-in diagram compositions for the existing editable Draw.io/SVG tool.

Never infer technical truth from geometry. Defaults are unchanged for older agents.
"""
from __future__ import annotations

from typing import Any
from xml.etree import ElementTree as ET

LAYOUTS = ("column", "flow", "zones", "timeline", "hub", "nested")
BOUNDARY_HEADER = 52
BOUNDARY_PAD = 18
BOUNDARY_GAP = 24
BOUNDARY_COLORS = ("#E5EDF6", "#F5F8FC", "#E8F0F8", "#FFFFFF")
BOUNDARY_BANDS = ("#D7E2EF", "#E2EAF4", "#EEF3F9", "#F5F8FC")
BOUNDARY_BAND_HEIGHT = 44
BOUNDARY_STROKES = ("2", "1.5", "1.25", "1")
# Corrected V3 palette (OpsDesk V3 look, contrasts measured against WCAG 2.1): every stroke and
# coloured text reaches 4.5:1 on white, except the observability stroke (4.39:1, graphic only).
# Colour is never the only signal: the label and, for data, the cylinder carry the meaning.
NODE_TYPES = {
    "component": ("#FFFFFF", "#4F5D7E"),
    "person": ("#E5EEFE", "#2469FB"),     # access and interface
    "access": ("#E5EEFE", "#2469FB"),     # browser, frontend, entry point
    "host": ("#E5EDF6", "#4F5D7E"),       # infrastructure
    "service": ("#EFE6FE", "#7B34F0"),    # processing: API, services
    "database": ("#E7F6EC", "#15803D"),   # data (cylinder)
    "storage": ("#E7F6EC", "#15803D"),    # data: volumes, archives
    "security": ("#FEF1EF", "#B42318"),
    "monitoring": ("#FDE4EF", "#DD2F7F"),
    "backup": ("#FFF0E1", "#C2410C"),     # resilience
    "pipeline": ("#E2F5F1", "#0B7D73"),   # administration and automation
}
# The four V26 flow kinds.
EDGE_TYPES = {
    "application": "#2469FB",
    "administration": "#0B7D73",
    "monitoring": "#DD2F7F",
    "backup": "#C2410C",
}


def inline_label_width(text: str) -> int:
    """Conservative nominal cartouche width, shared by placement and layout."""
    return max(28, len(text) * 10 + 16)


def _label_gaps(edges: list[ET.Element], data: dict[str, Any]) -> dict[frozenset[str], int]:
    """Bounded space reservations for actual labelled links, never inferred links."""
    result: dict[frozenset[str], int] = {}
    if data.get("edge_label_mode") != "inline":
        return result
    for edge in edges:
        label = edge.get("value", "")
        required = inline_label_width(label) + 40
        if label and required <= 240:
            pair = frozenset((edge.attrib["source"], edge.attrib["target"]))
            result[pair] = max(result.get(pair, 0), required)
    return result


def _timeline(
    nodes: list[ET.Element], edges: list[ET.Element], data: dict[str, Any],
) -> None:
    if data.get("edge_label_mode") != "inline":
        for index, node in enumerate(nodes):
            _place(node, 30 + index * 270, 52, 220, 88)
        return
    # Reserve room for actual adjacent-edge labels before routing. Do not add
    # dependencies, expand for arbitrarily long labels, or enlarge font budgets.
    positions = {node.attrib["id"]: index for index, node in enumerate(nodes)}
    gaps = [50] * (len(nodes) - 1)
    for edge in edges:
        source, target = sorted((positions[edge.attrib["source"]],
                                 positions[edge.attrib["target"]]))
        label = edge.get("value", "")
        if target != source + 1 or not label:
            continue
        required = inline_label_width(label) + 40
        if required <= 240:
            gaps[source] = max(gaps[source], required)
    # Smaller cards compensate for the extra corridors; 88 px height is retained.
    width = 180 if any(gap > 50 for gap in gaps) else 220
    x = 30
    for index, node in enumerate(nodes):
        _place(node, x, 52, width, 88)
        if index < len(gaps):
            x += width + gaps[index]


def _typed_list(data: dict[str, Any], key: str, count: int,
                known: dict[str, Any], fallback: str) -> list[str]:
    values = data.get(key, [fallback] * count)
    if (
        not isinstance(values, list) or len(values) != count
        or any(not isinstance(item, str) or item not in known for item in values)
    ):
        raise ValueError(f"Draw.io: {key} exige {count} types autorisés")
    return values


def _geom(node: ET.Element) -> ET.Element:
    geometry = node.find("mxGeometry")
    if geometry is None:
        raise ValueError("Draw.io: géométrie absente")
    return geometry


def _place(node: ET.Element, x: int, y: int, width: int, height: int) -> None:
    _geom(node).attrib.update({
        "x": str(x), "y": str(y), "width": str(width), "height": str(height),
    })


def _ancestors(node: ET.Element, by_id: dict[str, ET.Element]) -> list[str]:
    """Resolve local coordinates through real parents, rejecting broken hierarchies."""
    seen = {node.attrib["id"]}
    ancestors: list[str] = []
    parent = node.get("parent", "1")
    while parent != "1":
        if parent in seen or parent not in by_id:
            raise ValueError("Draw.io: cycle ou parent de frontière invalide")
        seen.add(parent)
        ancestors.append(parent)
        parent = by_id[parent].get("parent", "1")
    return ancestors


def _absolute(node: ET.Element, by_id: dict[str, ET.Element]) -> tuple[int, int, int, int]:
    geometry = _geom(node)
    x, y = int(geometry.get("x", "0")), int(geometry.get("y", "0"))
    width, height = int(geometry.get("width", "0")), int(geometry.get("height", "0"))
    for parent in _ancestors(node, by_id):
        container = _geom(by_id[parent])
        x += int(container.get("x", "0"))
        y += int(container.get("y", "0"))
    return x, y, width, height


def canvas_width(page: ET.Element, right: int) -> int:
    """Share the canvas budget between the label planner and SVG exporter."""
    compact = page.get("clawfedoraCompactColumn") == "1"
    vertical = page.get("clawfedoraNestedOrientation") == "vertical"
    minimum = 375 if compact or vertical else 720
    return max(minimum, right + 28)


def _nested(
    root: ET.Element, nodes: list[ET.Element], data: dict[str, Any],
) -> None:
    """Pack a tree of explicitly supplied containment paths, not inferred network zones."""
    raw = data.get("boundary_paths")
    if "boundaries" in data or not isinstance(raw, list) or len(raw) != len(nodes):
        raise ValueError("Draw.io: boundary_paths par nœud, sans boundaries, requis")
    if any(not isinstance(path, list) or len(path) > 4 or any(
        not isinstance(label, str) or not 1 <= len(label) <= 60
        or label != label.strip() or not label.isprintable()
        for label in path
    ) for path in raw) or not any(raw):
        raise ValueError("Draw.io: 1 à 4 frontières nommées par chemin non vide")
    # Prefix identity matters: two VMs can each contain a group named Runtime.
    children: dict[tuple[str, ...], list[tuple[str, ...] | ET.Element]] = {(): []}
    descendants: dict[tuple[str, ...], set[str]] = {}
    for node, labels in zip(nodes, raw, strict=True):
        prefix: tuple[str, ...] = ()
        for label in labels:
            path = (*prefix, label)
            if path not in children:
                children[prefix].append(path)
                children[path] = []
            descendants.setdefault(path, set()).add(node.attrib["id"])
            prefix = path
        children[prefix].append(node)
    edges = root.findall("mxCell[@edge='1']")
    gaps = _label_gaps(edges, data)
    vertical = data.get("nested_orientation") == "vertical"
    banded = data.get("boundary_style") == "banded"
    for cell in [*nodes, *edges]:
        root.remove(cell)
    ids: dict[tuple[str, ...], str] = {}

    def member_ids(item: tuple[str, ...] | ET.Element) -> set[str]:
        return descendants[item] if isinstance(item, tuple) else {item.attrib["id"]}

    def pack(path: tuple[str, ...], parent: str) -> tuple[int, int]:
        left = (14 if vertical else BOUNDARY_PAD) if path else 28
        top = BOUNDARY_HEADER if path else 28
        x, y = left, top
        row_height, right, bottom = 0, left, top
        previous: tuple[str, ...] | ET.Element | None = None
        siblings: list[ET.Element] = []
        for item in children[path]:
            if isinstance(item, tuple):
                ident = f"group{len(ids)}"
                ids[item] = ident
                fill = BOUNDARY_COLORS[len(item) - 1]
                frame = ET.SubElement(root, "mxCell", {
                    "id": ident, "value": item[-1], "vertex": "1", "parent": parent,
                    "style": "rounded=1;html=0;container=1;recursiveResize=0;"
                             "verticalAlign=top;spacingTop=7;whiteSpace=wrap;"
                             f"fillColor={fill};strokeColor=#94A7C2;"
                             "fontColor=#1D2950;fontSize=14;fontStyle=1;",
                })
                if banded:
                    depth = len(item) - 1
                    frame.set("style", (
                        "shape=swimlane;horizontal=1;rounded=0;html=0;container=1;"
                        "recursiveResize=0;whiteSpace=wrap;align=left;"
                        "verticalAlign=middle;spacingLeft=12;spacingRight=12;"
                        f"startSize={BOUNDARY_BAND_HEIGHT};fillColor={BOUNDARY_BANDS[depth]};"
                        f"swimlaneFillColor={fill};strokeColor=#94A7C2;"
                        f"strokeWidth={BOUNDARY_STROKES[depth]};"
                        "fontColor=#1D2950;fontSize=15;fontStyle=1;"
                    ))
                ET.SubElement(frame, "mxGeometry", {"as": "geometry"})
                width, height = pack(item, ident)
                cell = frame
            else:
                cell = item
                cell.set("parent", parent)
                root.append(cell)
                width, height = (184, 88) if vertical else (244, 68)
            # Keep leaf reservations. Also reserve a bounded corridor across
            # consecutive sibling subtrees when their actual descendants are linked.
            # A frame is not itself an endpoint, and unrelated siblings get no gap.
            extra = 0
            if previous is not None and not vertical:
                if isinstance(previous, tuple) or isinstance(item, tuple):
                    before, after = member_ids(previous), member_ids(item)
                    required = max((gap for pair, gap in gaps.items()
                                    if pair & before and pair & after), default=0)
                    reserved = max(0, required - BOUNDARY_GAP)
                    # Do not force a new row just to reserve a cross-frame label.
                    if x + reserved + width <= 820:
                        extra = reserved
                else:
                    pair = frozenset((previous.attrib["id"], item.attrib["id"]))
                    extra = max(0, gaps.get(pair, 0) - BOUNDARY_GAP)
            x += extra
            if not vertical and x > left and x + width > 820:
                x, y = left, y + row_height + BOUNDARY_GAP + (30 if extra else 0)
                row_height = 0
            _place(cell, x, y, width, height)
            right = max(right, x + width)
            bottom = max(bottom, y + height)
            row_height = max(row_height, height)
            if vertical:
                siblings.append(cell)
                y += height + 56
            else:
                x += width + BOUNDARY_GAP
            previous = item
        if vertical:
            # Centre direct siblings within their parent's own local coordinates.
            for sibling in siblings:
                geometry = _geom(sibling)
                width = int(geometry.attrib["width"])
                geometry.set("x", str(left + (right - left - width) // 2))
        return right + left, bottom + (14 if vertical else BOUNDARY_PAD)

    pack((), "1")
    root.extend(edges)


def _route(root: ET.Element, nodes: list[ET.Element], edges: list[ET.Element]) -> None:
    by_id = {node.get("id", ""): node for node in root.findall("mxCell[@vertex='1']")}
    boxes = {node.attrib["id"]: _absolute(node, by_id) for node in nodes}
    for edge in edges:
        sx, sy, sw, sh = boxes[edge.attrib["source"]]
        tx, ty, tw, th = boxes[edge.attrib["target"]]
        src_cx, src_cy = sx + sw // 2, sy + sh // 2
        dst_cx, dst_cy = tx + tw // 2, ty + th // 2
        exit_port: tuple[float, float]
        entry_port: tuple[float, float]
        if abs(dst_cx - src_cx) > abs(dst_cy - src_cy):
            start_x = sx + sw if dst_cx >= src_cx else sx
            end_x = tx if dst_cx >= src_cx else tx + tw
            center = (start_x + end_x) // 2
            points = ((center, src_cy), (center, dst_cy))
            exit_port = (1, 0.5) if dst_cx >= src_cx else (0, 0.5)
            entry_port = (0, 0.5) if dst_cx >= src_cx else (1, 0.5)
        else:
            start_y = sy + sh if dst_cy >= src_cy else sy
            end_y = ty if dst_cy >= src_cy else ty + th
            center = (start_y + end_y) // 2
            points = ((src_cx, center), (dst_cx, center))
            exit_port = (0.5, 1) if dst_cy >= src_cy else (0.5, 0)
            entry_port = (0.5, 0) if dst_cy >= src_cy else (0.5, 1)
        # Keep the editable ports and the generated SVG on the same route.
        fields = [
            field for field in edge.get("style", "").split(";")
            if field and field.partition("=")[0] not in {"exitX", "exitY", "entryX", "entryY"}
        ]
        fields.extend((
            f"exitX={exit_port[0]}", f"exitY={exit_port[1]}",
            f"entryX={entry_port[0]}", f"entryY={entry_port[1]}",
        ))
        edge.set("style", ";".join(fields) + ";")
        geometry = _geom(edge)
        old = geometry.find("Array[@as='points']")
        if old is not None:
            geometry.remove(old)
        arr = ET.SubElement(geometry, "Array", {"as": "points"})
        for x, y in points:
            ET.SubElement(arr, "mxPoint", {"x": str(x), "y": str(y)})


def style_and_arrange(page: ET.Element, data: dict[str, Any]) -> str:
    """Apply an explicitly chosen composition, with bounded visual semantics."""
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    nodes = [node for node in root.findall("mxCell[@vertex='1']")
             if not node.attrib.get("id", "").startswith("group")]
    edges = root.findall("mxCell[@edge='1']")
    layout = data.get("layout", "column")
    if not isinstance(layout, str) or layout not in LAYOUTS:
        raise ValueError("Draw.io: composition non reconnue")
    kinds = _typed_list(data, "node_types", len(nodes), NODE_TYPES, "component")
    flows = _typed_list(data, "edge_types", len(edges), EDGE_TYPES, "application")
    if "node_types" in data:
        for node, kind in zip(nodes, kinds, strict=True):
            fill, stroke = NODE_TYPES[kind]
            shape = "shape=cylinder;" if kind == "database" else "rounded=1;"
            node.set("style", (
                f"{shape}whiteSpace=wrap;html=0;fillColor={fill};"
                f"fontColor=#1D2950;fontSize=13;strokeColor={stroke};strokeWidth=1.5;"
            ))
            node.set("clawfedoraKind", kind)
    if "edge_types" in data:
        for edge, kind in zip(edges, flows, strict=True):
            edge.set("style", (
                "edgeStyle=segmentEdgeStyle;html=0;endArrow=block;endFill=1;"
                f"strokeColor={EDGE_TYPES[kind]};strokeWidth=2;"
                "exitX=0;exitY=0.5;entryX=0;entryY=0.5;"
            ))
            edge.set("clawfedoraFlow", kind)
    if layout == "column":
        # A refined, explicitly smart-routed flat phone view needs actual
        # reflow, not a 720 px canvas scaled down to 375 px. Leave historic
        # column coordinates and routes untouched in every other profile.
        if (
            data.get("visual_profile") == "refined"
            and data.get("target_support") == "telephone"
            and data.get("routing") == "smart"
            and all(node.get("parent") == "1" for node in nodes)
        ):
            page.set("clawfedoraCompactColumn", "1")
            for index, node in enumerate(nodes):
                _place(node, 72, 28 + index * 144, 230, 88)
        return layout
    if layout == "nested":
        _nested(root, nodes, data)
        page.set("clawfedoraArchitecture", "nested")
        if data.get("boundary_style") == "banded":
            page.set("clawfedoraBoundaryStyle", "banded")
        if data.get("nested_orientation") == "vertical":
            page.set("clawfedoraNestedOrientation", "vertical")
    elif layout == "flow":
        if any(node.get("parent") != "1" for node in nodes):
            raise ValueError(
                "Draw.io: flux en grille incompatible avec les frontières; utiliser zones"
            )
        # Use the same bounded label reservation as timeline and nested views.
        # Keep the three-column grid and reserve only for adjacent linked leaves.
        gaps = _label_gaps(edges, data)
        columns = [43, 43]
        for index, (left, right) in enumerate(zip(nodes, nodes[1:], strict=False)):
            column = index % 3
            if column < 2:
                pair = frozenset((left.attrib["id"], right.attrib["id"]))
                columns[column] = max(columns[column], gaps.get(pair, 0))
        offsets = (28, 28 + 225 + columns[0], 28 + 450 + sum(columns))
        for index, node in enumerate(nodes):
            _place(node, offsets[index % 3], 35 + (index // 3) * 115, 225, 72)
    elif layout in {"timeline", "hub"}:
        if any(node.get("parent") != "1" for node in nodes):
            raise ValueError("Draw.io: composition sans groupes ; utiliser zones")
        if layout == "timeline":
            # Direction and dependency remain the supplied edges.
            _timeline(nodes, edges, data)
        else:
            # Explicit first node is the hub, with satellites in two columns.
            _place(nodes[0], 360, 260, 240, 88)
            positions = ((30, 35), (690, 35), (30, 185), (690, 185),
                         (30, 335), (690, 335), (360, 485))
            for node, (x, y) in zip(nodes[1:], positions, strict=False):
                _place(node, x, y, 240, 88)
    else:
        # Actual trust boundaries become independent columns; no artificial cloud zones.
        groups: dict[str, list[ET.Element]] = {}
        for node in nodes:
            groups.setdefault(node.get("parent", "1"), []).append(node)
        if len(groups) < 2 or all(key == "1" for key in groups):
            raise ValueError("Draw.io: la vue zones demande au moins deux groupes réels")
        by_id = {node.get("id", ""): node for node in root.findall("mxCell[@vertex='1']")}
        gaps = _label_gaps(edges, data)
        parents = {node.attrib["id"]: node.get("parent", "1") for node in nodes}
        across = max((gap for pair, gap in gaps.items()
                      if len({parents[key] for key in pair}) > 1), default=0)
        column_stride = 280 + max(30, across)
        steps: dict[str, int] = {}
        heights: dict[str, int] = {}
        for parent, members in groups.items():
            adjacent = any(frozenset((a.attrib["id"], b.attrib["id"])) in gaps
                           for a, b in zip(members, members[1:], strict=False))
            steps[parent] = 112 if adjacent else 82
            heights[parent] = 140 + (len(members) - 1) * steps[parent]
        # The next row must clear the tallest frame, including the reserved corridors.
        stride = max(410, max(heights.values()) + 36)
        for index, (parent, members) in enumerate(groups.items()):
            column, row = index % 3, index // 3
            x, y = 26 + column * column_stride, 26 + row * stride
            step = steps[parent]
            if parent == "1":
                # Align the free component with the first member of neighbouring frames.
                top = 42 if across else 20
                for position, node in enumerate(members):
                    _place(node, x + 14, y + position * step + top, 250, 62)
            else:
                outer = by_id[parent]
                _place(outer, x, y, 280, heights[parent])
                for position, node in enumerate(members):
                    _place(node, 15, 42 + position * step, 250, 62)
    _route(root, nodes, edges)
    return layout
