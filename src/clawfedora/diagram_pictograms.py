"""Native child shapes for optional semantic technical cards.

No inferred component types, logos, external assets or changes to edge endpoints.
"""
from __future__ import annotations

from collections import defaultdict
from xml.etree import ElementTree as ET

from clawfedora.diagram_cards import ICONS, _cell, _render_cell
from clawfedora.diagram_layouts import NODE_TYPES, _absolute, _geom

PREFIX = "annotation-pictogram-"
# Use the same bounded shape grammar as functional cards, with distinct technical symbols.
TECH_ICONS = {
    **ICONS,
    "service": (("rect", 2, 2, 32, 32), ("rect", 8, 8, 8, 8),
                ("rect", 20, 8, 8, 8), ("rect", 8, 20, 20, 8)),
    "storage": (("rect", 2, 8, 32, 26), ("rect", 8, 2, 14, 8),
                ("rect", 11, 18, 14, 8)),
    "security": (("rhombus", 2, 0, 32, 36), ("rect", 14, 10, 8, 16)),
}


def add_pictograms(page: ET.Element) -> None:
    root = page.find("mxGraphModel/root")
    if root is None:
        raise ValueError("Draw.io: page incomplète")
    page.set("clawfedoraTechnicalPictograms", "1")
    for node in root.findall("mxCell[@vertex='1']"):
        key = node.attrib["id"]
        kind = node.get("clawfedoraKind")
        if key.startswith(("group", "annotation-")) or kind not in TECH_ICONS:
            continue
        assert kind is not None
        geometry = _geom(node)
        w, h = int(geometry.attrib["width"]), int(geometry.attrib["height"])
        if w < 144 or h < 44:
            raise ValueError("Draw.io: composant trop étroit pour un pictogramme")
        fields = [field for field in node.get("style", "").split(";") if field and
                  field.partition("=")[0] not in {
                      "fontSize", "fontStyle", "align", "spacingLeft", "spacingRight",
                  }]
        fields.extend(("fontSize=14", "fontStyle=1"))
        if kind != "database":
            fields.extend(("align=left", "spacingLeft=56", "spacingRight=10"))
        node.set("style", ";".join(fields) + ";")
        if kind == "database":
            # The cylinder already distinguishes the data store.
            continue
        _, stroke = NODE_TYPES[kind]
        for index, (shape, x, y, width, height) in enumerate(TECH_ICONS[kind]):
            # Only bounded native geometry. The coloured outline remains meaningful in dark mode.
            _cell(root, f"{PREFIX}{key}-{index}", key,
                  (12 + x, (h - 36) // 2 + y, width, height), "", "icon",
                  fill="#FFFFFF", stroke=stroke, shape=shape)


def pictograms(page: ET.Element, vertices: dict[str, ET.Element]) -> dict[str, list[ET.Element]]:
    """Validate decorative children independently of graph vertices."""
    if page.get("clawfedoraTechnicalPictograms") != "1":
        return {}
    result: dict[str, list[ET.Element]] = defaultdict(list)
    for key, cell in vertices.items():
        if not key.startswith(PREFIX):
            continue
        parent = cell.get("parent", "")
        node = vertices.get(parent)
        if (node is None or parent.startswith(("group", "annotation-"))
                or node.get("clawfedoraKind") not in TECH_ICONS
                or node.get("clawfedoraKind") == "database"
                or cell.get("value") or cell.get("clawfedoraCardRole") != "icon"):
            raise ValueError("Draw.io: pictogramme technique invalide")
        x, y, w, h = _absolute(cell, vertices)
        nx, ny, nw, nh = _absolute(node, vertices)
        if not (nx + 12 <= x and x + w <= nx + min(48, nw)
                and ny <= y and y + h <= ny + nh):
            raise ValueError("Draw.io: pictogramme hors de son emplacement")
        result[parent].append(cell)
    # A missing icon is not silently replaced by another inferred symbol.
    for key, node in vertices.items():
        kind = node.get("clawfedoraKind")
        if key.startswith(("group", "annotation-")) or kind not in TECH_ICONS:
            continue
        assert kind is not None
        expected = 0 if kind == "database" else len(TECH_ICONS[kind])
        if len(result.get(key, [])) != expected:
            raise ValueError("Draw.io: pictogramme technique incomplet")
    return dict(result)


def render_pictogram(svg: ET.Element, cell: ET.Element,
                     vertices: dict[str, ET.Element]) -> None:
    _render_cell(svg, cell, _absolute(cell, vertices))
