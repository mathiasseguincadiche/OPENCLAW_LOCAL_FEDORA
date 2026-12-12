"""Shared geometry of explicit native edge routes and inline text labels."""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any
from xml.etree import ElementTree as ET

from clawfedora.diagram_layouts import (
    BOUNDARY_HEADER,
    _absolute,
    _geom,
    canvas_width,
    inline_label_width,
)

Point = tuple[int, int]
Box = tuple[int, int, int, int]
Segment = tuple[Point, Point]
LABEL_HEIGHT = 22


def intersects(a: Point, b: Point, box: Box) -> bool:
    x, y, w, h = box
    if a[0] == b[0]:
        return x < a[0] < x + w and max(min(a[1], b[1]), y) < min(max(a[1], b[1]), y + h)
    if a[1] == b[1]:
        return y < a[1] < y + h and max(min(a[0], b[0]), x) < min(max(a[0], b[0]), x + w)
    return False


def shared(a: Segment, b: Segment) -> int:
    p, q = a
    r, s = b
    if p[0] == q[0] == r[0] == s[0]:
        axis = 1
    elif p[1] == q[1] == r[1] == s[1]:
        axis = 0
    else:
        return 0
    return max(0, min(max(p[axis], q[axis]), max(r[axis], s[axis]))
               - max(min(p[axis], q[axis]), min(r[axis], s[axis])))


def crosses(a: Segment, b: Segment) -> bool:
    p, q = a
    r, s = b
    if p[1] == q[1] and r[0] == s[0]:
        p, q, r, s = r, s, p, q
    if p[0] != q[0] or r[1] != s[1] or p == q or r == s:
        return False
    x, y = p[0], r[1]
    if not (min(r[0], s[0]) <= x <= max(r[0], s[0])
            and min(p[1], q[1]) <= y <= max(p[1], q[1])):
        return False
    # Common endpoints alone are not crossings; a T-junction is a signal.
    return (x, y) not in (p, q) or (x, y) not in (r, s)


def distance(a: Point, b: Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def segments(points: list[Point]) -> list[Segment]:
    result: list[Segment] = []
    for a, b in zip(points, points[1:], strict=False):
        if a == b:
            continue
        if result:
            p, q = result[-1]
            if q == a and (p[0] == a[0] == b[0] or p[1] == a[1] == b[1]) and (
                distance(p, b) == distance(p, a) + distance(a, b)
            ):
                result[-1] = (p, b)
                continue
        result.append((a, b))
    return result


def _port(edge: ET.Element, box: Box, prefix: str) -> Point:
    fields = dict(item.split("=", 1) for item in edge.get("style", "").split(";") if "=" in item)
    x, y, w, h = box
    return (x + round(w * float(fields.get(prefix + "X", ".5"))),
            y + round(h * float(fields.get(prefix + "Y", ".5"))))


def route(edge: ET.Element, boxes: dict[str, Box]) -> list[Segment]:
    start = _port(edge, boxes[edge.attrib["source"]], "exit")
    end = _port(edge, boxes[edge.attrib["target"]], "entry")
    points = [(int(p.attrib["x"]), int(p.attrib["y"]))
              for p in _geom(edge).findall("Array/mxPoint")]
    return segments([start, *points, end])


def header_boxes(by_id: dict[str, ET.Element]) -> dict[str, Box]:
    result: dict[str, Box] = {}
    for key, cell in by_id.items():
        if key.startswith("group"):
            x, y, w, h = _absolute(cell, by_id)
            result[key] = (x, y, w, min(h, BOUNDARY_HEADER))
    return result


def _overlap(a: Box, b: Box) -> bool:
    return (max(a[0], b[0]) < min(a[0] + a[2], b[0] + b[2])
            and max(a[1], b[1]) < min(a[1] + a[3], b[1] + b[3]))


def label_box(text: str, center: Point) -> Box:
    # Conservative nominal width, not a font measurement.
    width = inline_label_width(text)
    return center[0] - width // 2, center[1] - LABEL_HEIGHT // 2, width, LABEL_HEIGHT


def label_anchor(edge: ET.Element, path: list[Segment]) -> tuple[Point, int]:
    geometry = _geom(edge)
    relative = float(geometry.get("x", "0"))
    normal = float(geometry.get("y", "0"))
    offset = geometry.find("mxPoint[@as='offset']")
    dx = float(offset.get("x", "0")) if offset is not None else 0.0
    dy = float(offset.get("y", "0")) if offset is not None else 0.0
    if (not -1 <= relative <= 1 or not path
            or not all(math.isfinite(v) and abs(v) <= 100_000 for v in (normal, dx, dy))):
        raise ValueError("Draw.io: position de libellé invalide")
    remaining = (relative + 1) / 2 * sum(distance(a, b) for a, b in path)
    for index, (a, b) in enumerate(path):
        length = distance(a, b)
        if remaining <= length or index == len(path) - 1:
            fraction = min(1.0, remaining / length)
            vx, vy = b[0] - a[0], b[1] - a[1]
            return (round(a[0] + vx * fraction + vy / length * normal + dx),
                    round(a[1] + vy * fraction - vx / length * normal + dy)), index
        remaining -= length
    raise ValueError("Draw.io: trajet vide")


def _page_data(page: ET.Element) -> tuple[
    list[ET.Element], dict[str, Box], list[Box], dict[str, list[Segment]], int, int,
]:
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    by_id = {cell.attrib["id"]: cell for cell in root.findall("mxCell[@vertex='1']")}
    all_boxes = {key: _absolute(cell, by_id) for key, cell in by_id.items()
                 if not key.startswith("annotation-")}
    boxes = {key: box for key, box in all_boxes.items() if not key.startswith("group")}
    obstacles = list(boxes.values()) + list(header_boxes(by_id).values())
    width = canvas_width(page, max(x + w for x, _, w, _ in all_boxes.values()))
    bottom = max(y + h for _, y, _, h in all_boxes.values()) + 20
    edges = root.findall("mxCell[@edge='1']")
    paths = {edge.attrib["id"]: route(edge, boxes) for edge in edges}
    return edges, boxes, obstacles, paths, width, bottom


def _free(
    box: Box, obstacles: list[Box], paths: dict[str, list[Segment]], own: str,
    index: int, width: int, bottom: int,
) -> bool:
    x, y, w, h = box
    if x < 4 or y < 4 or x + w > width - 4 or y + h > bottom:
        return False
    if any(_overlap(box, item) for item in obstacles):
        return False
    return not any(intersects(a, b, box) for key, path in paths.items()
                   for i, (a, b) in enumerate(path) if key != own or i != index)


def _frame_borders(page: ET.Element) -> list[Box]:
    vertices = {cell.attrib["id"]: cell for cell in page.findall("mxGraphModel/root/mxCell")
                if cell.get("vertex") == "1"}
    result: list[Box] = []
    for key, cell in vertices.items():
        if key.startswith("group"):
            x, y, w, h = _absolute(cell, vertices)
            result.extend(((x - 1, y - 1, w + 2, 2), (x - 1, y + h - 1, w + 2, 2),
                           (x - 1, y, 2, h), (x + w - 1, y, 2, h)))
    return result


def _marker_candidates(
    a: Point, b: Point, obstacles: list[Box], borders: list[Box],
    paths: dict[str, list[Segment]], width: int, bottom: int,
) -> list[Point]:
    """Bounded critical positions along an orthogonal segment, not a pixel scan."""
    axis = 0 if a[1] == b[1] else 1
    low, high = sorted((a[axis], b[axis]))
    low = max(low + 22, 16)
    high = min(high - 22, width - 16 if axis == 0 else bottom - 12)
    if low > high:
        return []
    projections = [(box[axis], box[axis] + box[axis + 2])
                   for box in (*obstacles, *borders)]
    projections.extend(
        (min(p[axis], q[axis]), max(p[axis], q[axis]))
        for path in paths.values() for p, q in path
    )
    values = {low, high, (low + high) // 2}
    for start, stop in projections:
        # The nominal box extends 12 px each side; include both sides of
        # each contact event, even when the obstacle lies off this segment.
        for coordinate in (start - 12, stop + 12):
            values.update((coordinate - 1, coordinate, coordinate + 1))
    midpoint = (a[axis] + b[axis]) / 2
    return [
        (value, a[1]) if axis == 0 else (a[0], value)
        for value in sorted(values, key=lambda value: (abs(value - midpoint), value))
        if low <= value <= high
    ]


def numbered_markers(page: ET.Element) -> tuple[dict[str, Point], list[str], list[str]]:
    """Place SVG fallback markers on a safe interior of their own explicit route.

    Old sources keep the first-bend renderer. Prefer clear frame borders, but
    never lose the correspondence between a fallback number and its flow.
    """
    if page.get("clawfedoraMarkerPlacement") != "safe":
        return {}, [], []
    edges, boxes, obstacles, paths, width, bottom = _page_data(page)
    borders = _frame_borders(page)
    for edge in edges:
        if edge.get("value") and edge.get("clawfedoraLabelPlacement") == "inline":
            center, _ = label_anchor(edge, paths[edge.attrib["id"]])
            obstacles.append(label_box(edge.attrib["value"], center))
    positions: dict[str, Point] = {}
    unresolved: list[str] = []
    contacts: list[str] = []
    for edge in edges:
        if not edge.get("value") or edge.get("clawfedoraLabelPlacement") == "inline":
            continue
        key = edge.attrib["id"]
        candidates: list[tuple[int, int, Point, Box]] = []
        for index, (a, b) in enumerate(paths[key]):
            length = distance(a, b)
            if (a[0] != b[0] and a[1] != b[1]) or length < 44:
                continue
            for fraction in (0.5, 0.25, 0.75, 0.4, 0.6):
                center = (round(a[0] + (b[0] - a[0]) * fraction),
                          round(a[1] + (b[1] - a[1]) * fraction))
                if min(distance(a, center), distance(center, b)) < 22:
                    continue
                x, y = center
                box = (x - 12, y - 12, 24, 24)
                if _free(box, obstacles, paths, key, index, width, bottom):
                    hits = sum(_overlap(box, border) for border in borders)
                    candidates.append((hits, -length, center, box))
        # Preserve already safe historical placements. Only search additional
        # critical coordinates when the initial fractions fail or hit a border.
        if not candidates or min(item[0] for item in candidates) > 0:
            for index, (a, b) in enumerate(paths[key]):
                length = distance(a, b)
                if (a[0] != b[0] and a[1] != b[1]) or length < 44:
                    continue
                for center in _marker_candidates(a, b, obstacles, borders, paths, width, bottom):
                    x, y = center
                    box = (x - 12, y - 12, 24, 24)
                    if _free(box, obstacles, paths, key, index, width, bottom):
                        hits = sum(_overlap(box, border) for border in borders)
                        candidates.append((hits, -length, center, box))
        if not candidates:
            unresolved.append(key)
            # Reserve the actual historical fallback so later markers avoid it.
            points = _geom(edge).findall("Array/mxPoint")
            center = (int(points[0].attrib["x"]), int(points[0].attrib["y"])) if points else (
                _port(edge, boxes[edge.attrib["source"]], "exit")
            )
            obstacles.append((center[0] - 12, center[1] - 12, 24, 24))
            continue
        hits, _, center, box = min(candidates, key=lambda item: (item[0], item[1]))
        positions[key] = center
        obstacles.append(box)
        if hits:
            contacts.append(key)
    return positions, unresolved, contacts


def position_labels(page: ET.Element) -> None:
    edges, _, obstacles, paths, width, bottom = _page_data(page)
    borders = _frame_borders(page)
    page.set("clawfedoraEdgeLabels", "inline")
    page.set("clawfedoraMarkerPlacement", "safe")
    for edge in edges:
        text = edge.get("value", "")
        if not text:
            continue
        key = edge.attrib["id"]
        path = paths[key]
        total = sum(distance(a, b) for a, b in path)
        offset = 0
        candidates: list[tuple[int, float]] = []
        for a, b in path:
            length = distance(a, b)
            horizontal = a[1] == b[1] and length >= label_box(text, (0, 0))[2] + 8
            vertical = a[0] == b[0] and length >= LABEL_HEIGHT + 8
            if horizontal or vertical:
                for fraction in (0.5, 0.3, 0.7):
                    relative = 2 * (offset + length * fraction) / total - 1
                    candidates.append((length, relative))
            offset += length
        geometry = _geom(edge)
        previous = geometry.get("x")
        edge.set("clawfedoraLabelPlacement", "numbered")
        usable: list[tuple[int, int, float, Box]] = []
        for length, relative in candidates:
            geometry.set("x", f"{relative:.8f}")
            center, index = label_anchor(edge, path)
            box = label_box(text, center)
            if _free(box, obstacles, paths, key, index, width, bottom):
                hits = sum(_overlap(box, border) for border in borders)
                usable.append((hits, -length, relative, box))
        if usable:
            _, _, relative, box = min(usable, key=lambda item: (item[0], item[1]))
            geometry.set("x", f"{relative:.8f}")
            geometry.set("y", "0")
            edge.set("clawfedoraLabelPlacement", "inline")
            edge.set("style", edge.get("style", "") +
                     "labelBackgroundColor=#FFFFFF;fontColor=#1D2950;fontSize=14;")
            obstacles.append(box)
        if edge.get("clawfedoraLabelPlacement") == "numbered":
            if previous is None:
                geometry.attrib.pop("x", None)
            else:
                geometry.set("x", previous)


def edge_signals(page: ET.Element) -> dict[str, Any]:
    edges, _, obstacles, paths, width, bottom = _page_data(page)
    crossings: list[list[str]] = []
    overlaps: list[list[str]] = []
    for (first, a), (second, b) in combinations(paths.items(), 2):
        if any(crosses(p, q) for p in a for q in b):
            crossings.append([first, second])
        if any(shared(p, q) for p in a for q in b):
            overlaps.append([first, second])
    fallback: list[str] = []
    conflicts: list[str] = []
    if page.get("clawfedoraEdgeLabels") == "inline":
        for edge in edges:
            text = edge.get("value", "")
            if not text:
                continue
            key = edge.attrib["id"]
            if edge.get("clawfedoraLabelPlacement") != "inline":
                fallback.append(key)
                continue
            center, index = label_anchor(edge, paths[key])
            box = label_box(text, center)
            if not _free(box, obstacles, paths, key, index, width, bottom):
                conflicts.append(key)
            obstacles.append(box)
    result: dict[str, Any] = {"edge_crossings": crossings, "edge_shared_segments": overlaps,
              "inline_label_fallbacks": fallback, "inline_label_conflicts": conflicts}
    if page.get("clawfedoraMarkerPlacement") == "safe":
        _, unresolved, contacts = numbered_markers(page)
        borders = _frame_borders(page)
        label_contacts = [
            edge.attrib["id"] for edge in edges
            if edge.get("value") and edge.get("clawfedoraLabelPlacement") == "inline"
            and any(_overlap(label_box(edge.attrib["value"], label_anchor(
                edge, paths[edge.attrib["id"]]
            )[0]), border) for border in borders)
        ]
        result.update(numbered_marker_conflicts=unresolved,
                      numbered_marker_boundary_contacts=contacts,
                      inline_label_boundary_contacts=label_contacts)
    return result
