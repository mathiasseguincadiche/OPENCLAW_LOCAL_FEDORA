"""Opt-in bounded orthogonal routing for generated diagrams.

Search explicit ports and corridors. Never invent links or silently cross a node.
This is a geometry aid, not a visual or technical acceptance decision.
"""
from __future__ import annotations

from itertools import product
from xml.etree import ElementTree as ET

from clawfedora.diagram_edges import crosses, header_boxes
from clawfedora.diagram_layouts import _absolute, _geom
from clawfedora.diagram_review import Box, Point, _intersects

Port = tuple[float, float]
Segment = tuple[Point, Point]
GAP = 12


def _ports(box: Box) -> list[tuple[Port, Point, Point]]:
    x, y, w, h = box
    result: list[tuple[Port, Point, Point]] = []
    for fraction in (0.5, 0.25, 0.75):
        cx, cy = x + round(w * fraction), y + round(h * fraction)
        result.extend((
            ((0.0, fraction), (x, cy), (x - GAP, cy)),
            ((1.0, fraction), (x + w, cy), (x + w + GAP, cy)),
            ((fraction, 0.0), (cx, y), (cx, y - GAP)),
            ((fraction, 1.0), (cx, y + h), (cx, y + h + GAP)),
        ))
    return result


def _segments(points: list[Point]) -> list[Segment]:
    return [(a, b) for a, b in zip(points, points[1:], strict=False) if a != b]


def _length(segments: list[Segment]) -> int:
    return sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in segments)


def _shared(a: Segment, b: Segment) -> int:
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


def _corridors(a: Point, b: Point, xs: list[int], ys: list[int]) -> list[list[Point]]:
    ax, ay = a
    bx, by = b
    return [
        [a, (ax, by), b],
        [a, (bx, ay), b],
        *([a, (x, ay), (x, by), b] for x in xs),
        *([a, (ax, y), (bx, y), b] for y in ys),
    ]


def _choose(
    source: Box, target: Box, boxes: list[Box], used: list[Segment],
    *, smart: bool = False, headers: list[Box] | None = None,
) -> tuple[Port, Port, list[Point]]:
    header_list = headers or []
    corridors = [*boxes, *header_list]
    xs = sorted({value for x, _, w, _ in corridors for value in (x - GAP, x + w + GAP)})
    ys = sorted({value for _, y, _, h in corridors for value in (y - GAP, y + h + GAP)})
    best: tuple[int, int, int, int] | None = None
    selected: tuple[Port, Port, list[Point]] | None = None
    for (sp, start, a), (tp, end, b) in product(_ports(source), _ports(target)):
        for middle in _corridors(a, b, xs, ys):
            # Keep stubs in the editable route and inside the export's outer margin.
            points = [start, *middle, end]
            if any(x < 0 or y < 0 for x, y in points):
                continue
            segments = _segments(points)
            if any(_intersects(p, q, box) for p, q in segments for box in boxes):
                continue
            # A corridor must not reverse immediately into its own anchor.
            if len(segments) < 2 or (
                _shared(segments[0], segments[1]) or _shared(segments[-1], segments[-2])
            ):
                continue
            length = _length(segments)
            overlap = sum(_shared(segment, previous) for segment in segments
                          for previous in used)
            header_hits = sum(any(_intersects(p, q, box) for p, q in segments)
                              for box in header_list)
            crossings = sum(crosses(segment, previous) for segment in segments
                            for previous in used) if smart else 0
            score = (header_hits, length + 4 * overlap + 8 * len(segments) + 60 * crossings,
                     overlap, length)
            if best is None or score < best:
                best = score
                selected = (sp, tp, middle)
    if selected is None:
        raise ValueError("Draw.io: aucun corridor libre trouvé ; répartir la vue")
    return selected


def avoid_nodes(page: ET.Element, *, smart: bool = False) -> None:
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    by_id = {cell.attrib["id"]: cell for cell in root.findall("mxCell[@vertex='1']")}
    boxes = {key: _absolute(cell, by_id) for key, cell in by_id.items()
             if not key.startswith(("group", "annotation-"))}
    used: list[Segment] = []
    headers = list(header_boxes(by_id).values()) if smart else []
    if smart:
        page.set("clawfedoraRouting", "smart")
    for edge in root.findall("mxCell[@edge='1']"):
        source, target = edge.attrib["source"], edge.attrib["target"]
        if source == target:
            raise ValueError("Draw.io: boucle locale non prise en charge par routing=avoid")
        sp, tp, points = _choose(boxes[source], boxes[target], list(boxes.values()), used,
                                 smart=smart, headers=headers)
        start = next(point for port, point, _ in _ports(boxes[source]) if port == sp)
        end = next(point for port, point, _ in _ports(boxes[target]) if port == tp)
        used.extend(_segments([start, *points, end]))
        fields = [field for field in edge.get("style", "").split(";")
                  if field and field.partition("=")[0]
                  not in {"exitX", "exitY", "entryX", "entryY"}]
        fields.extend((f"exitX={sp[0]}", f"exitY={sp[1]}",
                       f"entryX={tp[0]}", f"entryY={tp[1]}"))
        edge.set("style", ";".join(fields) + ";")
        geometry = _geom(edge)
        previous = geometry.find("Array[@as='points']")
        if previous is not None:
            geometry.remove(previous)
        array = ET.SubElement(geometry, "Array", {"as": "points"})
        for x, y in points:
            ET.SubElement(array, "mxPoint", {"x": str(x), "y": str(y)})
