"""Check that the internal links of a rendered document reach a destination (G03-1a).

This reads the produced bytes, not the renderer's intentions. Internal links are
distinct from navigation bookmarks (the PDF outline), which G03-1b adds:

* PDF: every ``/Link`` annotation without ``/URI`` must resolve, whether it carries a
  direct ``/Dest`` (array or name), or a ``/GoTo`` action; a name must exist in the
  catalog ``/Dests`` or the ``/Names`` ``/Dests`` tree and point to a page of the file.
* DOCX: every ``w:hyperlink/@w:anchor`` must match one ``w:bookmarkStart/@w:name``.
* ODT: every ``text:a`` whose ``xlink:href`` starts with ``#`` must match one
  ``text:bookmark`` or ``text:bookmark-start`` name.
"""
from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Callable
from typing import Any

from defusedxml.ElementTree import fromstring

from clawfedora.document_limits import LINK, RenderRefused

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
XLINK = "{http://www.w3.org/1999/xlink}"


def _pdf_names(reader: Any) -> dict[str, Any]:
    from pypdf.generic import ArrayObject, DictionaryObject

    root = reader.trailer["/Root"]
    names: dict[str, Any] = {}
    legacy = root.get("/Dests")
    if legacy is not None:
        for key, value in legacy.get_object().items():
            names[str(key)] = value
    tree = root.get("/Names")
    tree = tree.get_object() if tree is not None else {}
    stack = [tree["/Dests"]] if "/Dests" in tree else []
    while stack:
        node = stack.pop().get_object()
        pairs = node.get("/Names", ArrayObject())
        for position in range(0, len(pairs) - 1, 2):
            value = pairs[position + 1].get_object()
            if isinstance(value, DictionaryObject):
                value = value.get("/D")
            names[str(pairs[position])] = value
        stack.extend(node.get("/Kids", ArrayObject()))
    return names


Scan = tuple[dict[str, int], list[str]]


def _pdf(data: bytes) -> Scan:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = {
        getattr(page.indirect_reference, "idnum", None): number
        for number, page in enumerate(reader.pages, 1)
    }
    pages.pop(None, None)
    names = _pdf_names(reader)
    broken = 0
    targets: list[str] = []
    for page in reader.pages:
        for reference in page.get("/Annots") or []:
            annotation = reference.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A")
            action = action.get_object() if action is not None else None
            if action is not None and action.get("/S") == "/URI":
                continue
            destination = annotation.get("/Dest")
            if destination is None and action is not None and action.get("/S") == "/GoTo":
                destination = action.get("/D")
            destination = destination.get_object() if destination is not None else None
            if destination is not None and not isinstance(destination, list):
                destination = names.get(str(destination))
                destination = destination.get_object() if destination is not None else None
            page_ref = destination[0] if isinstance(destination, list) and destination else None
            number = pages.get(getattr(page_ref, "idnum", None))
            if number is None:
                broken += 1
                targets.append("")
                continue
            assert isinstance(destination, list)
            # Page and position identify the place a link lands on, whatever the form.
            position = ",".join(
                f"{float(value):.2f}" for value in destination[2:4]
                if isinstance(value, (int, float))
            )
            targets.append(f"p{number}:{destination[1]}:{position}")
    return {"links": len(targets), "broken": broken, "destinations": len(names)}, targets


def _xml(data: bytes, member: str) -> Any:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return fromstring(archive.read(member))


def _docx(data: bytes) -> Scan:
    root = _xml(data, "word/document.xml")
    marks = [item.get(W + "name") for item in root.iter(W + "bookmarkStart")]
    anchors = [item.get(W + "anchor") for item in root.iter(W + "hyperlink")]
    anchors = [anchor for anchor in anchors if anchor is not None]
    return {
        "links": len(anchors), "broken": sum(anchor not in marks for anchor in anchors),
        "destinations": len(marks), "duplicates": len(marks) - len(set(marks)),
    }, anchors


def _odt(data: bytes) -> Scan:
    root = _xml(data, "content.xml")
    marks = [
        item.get(TEXT + "name")
        for tag in ("bookmark", "bookmark-start")
        for item in root.iter(TEXT + tag)
    ]
    hrefs = [item.get(XLINK + "href") or "" for item in root.iter(TEXT + "a")]
    internal = [href[1:] for href in hrefs if href.startswith("#")]
    return {
        "links": len(internal), "broken": sum(href not in marks for href in internal),
        "destinations": len(marks), "duplicates": len(marks) - len(set(marks)),
    }, internal


def _scan(data: bytes, kind: str) -> Scan:
    scanners: dict[str, Callable[[bytes], Scan]] = {"pdf": _pdf, "docx": _docx, "odt": _odt}
    return scanners[kind](data)


def inspect(data: bytes, kind: str) -> dict[str, int]:
    """Counts of internal links, unresolved links and destinations in a rendered file.

    A logical link is one link annotation (PDF), one ``w:hyperlink`` (DOCX) or one
    ``text:a`` (ODT); the renderers never split one link into several.
    """
    return _scan(data, kind)[0]


def _pattern(values: list[str]) -> list[int]:
    """Which earlier item each item repeats: [a, b, a] and [x, y, x] give [0, 1, 0]."""
    first: dict[str, int] = {}
    return [first.setdefault(value, len(first)) for value in values]


def verify(data: bytes, kind: str, parts: list[tuple[str, Any]]) -> None:
    """Each expected link is present once, resolves, and lands where its target is."""
    expected = [value[1] for part, value in parts if part == "internal-link"]
    report, found = _scan(data, kind)
    if kind == "docx":
        wanted = ["doc_" + hashlib.sha256(t.encode()).hexdigest()[:32] for t in expected]
        landing = found == wanted
    elif kind == "odt":
        landing = found == ["doc_" + target for target in expected]
    else:
        # PDF destinations are positions, not names: links to the same target must land
        # on the same place, links to different targets on different places.
        landing = len(found) == len(expected) and _pattern(found) == _pattern(expected)
    if report["broken"] or report.get("duplicates") or len(found) != len(expected):
        raise RenderRefused(
            LINK,
            f"export {kind.upper()} : {report['broken']} lien(s) interne(s) sans destination "
            f"sur {len(found)} trouvé(s), {len(expected)} attendu(s) ; aucun fichier n'est "
            "livré avec un lien mort, manquant ou en trop",
        )
    if not landing:
        raise RenderRefused(
            LINK,
            f"export {kind.upper()} : un lien interne n'atteint pas le titre qu'il vise ; "
            "aucun fichier n'est livré avec un lien mal dirigé",
        )
