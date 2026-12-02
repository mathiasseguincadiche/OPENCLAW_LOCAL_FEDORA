"""Verify inert, single-view managed diagram originals before archival."""

from __future__ import annotations

import re
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from clawfedora.editorial_graphics import inspect_source

# Only structural fields used by the local editable generator. No object/link elements,
# XML processing instructions, attached URLs, or executable HTML in archived pairs.
_FIELDS = {
    "mxfile": {"host", "compressed"},
    "diagram": {"id", "name"},
    "mxGraphModel": {"grid", "gridSize"},
    "root": set(),
    "mxCell": {
        "id", "value", "parent", "vertex", "edge", "source", "target", "style",
        "clawfedoraKind", "clawfedoraFlow",
    },
    "mxGeometry": {"x", "y", "width", "height", "as", "relative"},
    "Array": {"as"},
    "mxPoint": {"x", "y", "as"},
}
_STYLES = {
    "align", "edgeStyle", "endArrow", "endFill", "entryX", "entryY", "exitX", "exitY",
    "fillColor", "fontColor", "fontSize", "html", "rounded", "shape", "strokeColor",
    "strokeWidth", "verticalAlign", "whiteSpace", "dashed", "dashPattern", "fontStyle",
    "container", "collapsible", "recursiveResize", "startSize", "swimlaneFillColor",
    "spacingLeft", "spacingRight", "spacingTop", "opacity",
}
_STYLE_VALUE = re.compile(r"[A-Za-z0-9# ._+%-]{1,48}")
_COLOR = re.compile(r"#[a-fA-F0-9]{6}|none")


def verify_diagram_pair(editable: bytes, vector: bytes) -> None:
    if not 0 < len(editable) <= 60_000:
        raise ValueError("diagramme : source Draw.io hors limites")
    try:
        text = editable.decode("utf-8")
        if "<?" in text:
            raise ValueError("diagramme : instruction XML interdite")
        root = fromstring(text, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        for node in root.iter():
            if node.tag not in _FIELDS or set(node.attrib) - _FIELDS[node.tag]:
                raise ValueError("diagramme : élément ou attribut Draw.io non autorisé")
            style = node.get("style", "")
            fields: dict[str, str] = {}
            for part in filter(None, style.split(";")):
                key, sep, value = part.partition("=")
                if (
                    not sep or key not in _STYLES or key in fields
                    or _STYLE_VALUE.fullmatch(value) is None
                    or (key.endswith("Color") and _COLOR.fullmatch(value) is None)
                ):
                    raise ValueError("diagramme : style Draw.io non autorisé")
                fields[key] = value
            if (node.get("vertex") == "1" or node.get("edge") == "1") and fields.get("html") != "0":
                raise ValueError("diagramme : contenu HTML interdit")
        generated, _ = inspect_source(text, "diagram")
    except (
        ParseError, DefusedXmlException, UnicodeError, KeyError, ArithmeticError, AssertionError,
    ) as exc:
        raise ValueError("diagramme : source Draw.io invalide") from exc
    if generated.encode("utf-8") != vector:
        raise ValueError("diagramme : SVG divergent de la source Draw.io")
