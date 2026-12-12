"""Conservative intake for private native SVG/PDF candidates, not a sanitizer."""
from __future__ import annotations

import io
import math
import re
from typing import Any
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, PdfObject, StreamObject

SVG = "{http://www.w3.org/2000/svg}"
XML = "{http://www.w3.org/XML/1998/namespace}"
TAGS = {
    "svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "text", "tspan", "title", "desc", "clipPath", "mask", "linearGradient", "radialGradient",
    "stop", "marker", "switch",
}
FRAGMENT = re.compile(r"#[A-Za-z0-9_.:-]{1,160}")
LOCAL_URL = re.compile(r"url\(\s*(#[A-Za-z0-9_.:-]{1,160})\s*\)", re.I)
DANGEROUS = re.compile(
    r"url\s*\(|@|\\|(?:https?|file|data|javascript|vbscript):|expression\s*\(", re.I,
)
FORBIDDEN_PDF = {
    "/AA", "/OpenAction", "/A", "/Annots", "/AcroForm", "/XFA", "/JavaScript", "/JS",
    "/EmbeddedFiles", "/EF", "/AF", "/Launch", "/RichMedia", "/Collection", "/Names",
}
FORBIDDEN_TYPES = {"/Action", "/Filespec", "/EmbeddedFile"}
MAX_OBJECTS = 20_000
MAX_VECTOR = 8_000_000


def validate_svg(raw: bytes) -> dict[str, Any]:
    """Accept an inert subset only; no embedded fonts, images, HTML or external resources."""
    if not 0 < len(raw) <= MAX_VECTOR:
        raise ValueError("SVG natif hors budget")
    try:
        content = raw.decode("utf-8-sig")
        body = re.sub(r"^\s*<\?xml\s+[^?]*\?>", "", content, count=1)
        if "<?" in body:
            raise ValueError("instruction XML interdite")
        root = SafeET.fromstring(content, forbid_dtd=True, forbid_entities=True,
                                 forbid_external=True)
    except (UnicodeError, ET.ParseError, DefusedXmlException) as exc:
        raise ValueError("SVG natif illisible") from exc
    if root.tag != SVG + "svg":
        raise ValueError("racine SVG requise")
    view = root.get("viewBox", "").replace(",", " ").split()
    if len(view) != 4:
        raise ValueError("viewBox SVG requis")
    x, y, width, height = (float(value) for value in view)
    if not all(math.isfinite(v) and abs(v) <= 100_000 for v in (x, y, width, height)):
        raise ValueError("géométrie SVG hors limites")
    if not 0 < width <= 8192 or not 0 < height <= 8192:
        raise ValueError("dimensions SVG hors limites")
    for field in ("width", "height"):
        declared = root.get(field)
        if declared is not None:
            match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(?:px)?", declared)
            if match is None or not 0 < float(match[1]) <= 8192:
                raise ValueError("taille intrinsèque SVG hors limites")
    stack = [(root, 0)]
    ids: set[str] = set()
    references: set[str] = set()
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > MAX_OBJECTS or depth > 64:
            raise ValueError("structure SVG hors budget")
        if (
            not node.tag.startswith(SVG) or node.tag[len(SVG):] not in TAGS
            or depth > 0 and node.tag == SVG + "svg"
        ):
            raise ValueError("élément SVG hors sous-ensemble inerte")
        for key, value in node.attrib.items():
            local = key.rsplit("}", 1)[-1]
            if key.startswith("{") and key != XML + "space":
                raise ValueError("attribut SVG hors espace de noms")
            if local.lower().startswith("on") or local in {"base", "content", "src", "href"}:
                raise ValueError("attribut SVG actif ou embarqué")
            if local == "id":
                if not FRAGMENT.fullmatch("#" + value) or value in ids:
                    raise ValueError("identifiant SVG ambigu")
                ids.add(value)
            for match in LOCAL_URL.finditer(value):
                references.add(match[1][1:])
            rest = LOCAL_URL.sub("", value)
            if DANGEROUS.search(rest) or "/*" in rest or any(ord(char) < 32 for char in rest):
                raise ValueError("valeur SVG active, externe ou ambiguë")
        stack.extend((child, depth + 1) for child in node)
    if not references <= ids:
        raise ValueError("référence locale SVG absente")
    return {"width": width, "height": height, "elements": count,
            "validation": "RESTRICTED_SVG_SUBSET_ONLY"}


def validate_pdf(raw: bytes) -> dict[str, Any]:
    """Inspect reachable object metadata without decoding page content or executing actions."""
    if not 0 < len(raw) <= MAX_VECTOR or not raw.startswith(b"%PDF-"):
        raise ValueError("PDF natif hors budget ou signature absente")
    if not raw.rstrip().endswith(b"%%EOF"):
        raise ValueError("fin PDF absente")
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise ValueError("PDF chiffré interdit")
        pending: list[PdfObject] = [reader.trailer]
        seen: set[tuple[int, int]] = set()
        direct: set[int] = set()
        count = 0
        while pending:
            item = pending.pop()
            count += 1
            if count > MAX_OBJECTS:
                raise ValueError("graphe PDF hors budget")
            if isinstance(item, IndirectObject):
                key = (item.idnum, item.generation)
                if key not in seen:
                    seen.add(key)
                    resolved = item.get_object()
                    if resolved is None:
                        raise ValueError("objet PDF introuvable")
                    pending.append(resolved)
            elif isinstance(item, (DictionaryObject, ArrayObject)):
                if id(item) in direct:
                    continue
                direct.add(id(item))
                if isinstance(item, DictionaryObject):
                    if (
                        FORBIDDEN_PDF.intersection(item.keys())
                        or str(item.get("/Type", "")) in FORBIDDEN_TYPES
                        or isinstance(item, StreamObject) and "/F" in item
                    ):
                        raise ValueError("action, annotation ou ressource PDF non admissible")
                    pending.extend(item.values())
                else:
                    pending.extend(item)
            if len(pending) > MAX_OBJECTS:
                raise ValueError("graphe PDF hors budget")
        if len(reader.pages) != 1:
            raise ValueError("une seule page PDF native attendue")
        box = reader.pages[0].mediabox
        width, height = float(box.width), float(box.height)
        if not all(math.isfinite(v) and 0 < v <= 8192 for v in (width, height)):
            raise ValueError("dimensions PDF hors limites")
    except (PdfReadError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError("PDF natif illisible ou hors contrat") from exc
    return {"width": width, "height": height, "pages": 1, "objects_examined": count,
            "validation": "REACHABLE_PDF_METADATA_ONLY"}
