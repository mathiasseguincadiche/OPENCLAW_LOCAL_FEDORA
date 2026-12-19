"""Check that each internal link of a rendered document reaches its own heading.

This reads the produced bytes, not the renderer's intentions (G03-1a, G03-1b). For
every expected link, in reading order (table of contents included), three facts are
established from the file:

1. the link is present once, and nothing else is there (no dead, orphan, duplicated
   or extra link);
2. it designates the destination of *its* target: a permutation, a link redirected
   to another existing heading or two links merged onto one heading are refused;
3. that destination is where the heading is printed: the text found at the
   destination is the heading's own text, so a destination moved to another heading
   (even on the right page) is refused.

* PDF: a link annotation (``/Link`` without ``/URI``) carries ``/NM``
  ``clawfedora-link-<n>.<part>``: ``n`` is its rank among the expected links, ``part``
  numbers the annotations of one link (one per printed line). It points to a named
  destination (``/Dest`` name, or ``/GoTo`` ``/D``) of the catalog ``/Dests`` or
  ``/Names`` tree; a direct destination array is accepted when it equals the
  expected named destination. The text drawn just below the destination's top must
  begin with the heading.
* DOCX: ``w:hyperlink/@w:anchor`` in order, against ``w:bookmarkStart/@w:name``; the
  bookmarked paragraph's text is the heading.
* ODT: ``text:a/@xlink:href`` (``#name``) in order, against ``text:bookmark``; the
  bookmarked paragraph or heading's text is the heading.
"""
from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable
from typing import Any

from defusedxml.ElementTree import fromstring

from clawfedora.document_limits import LINK, RenderRefused
from clawfedora.document_model import dest_name, docx_name, headings, link_targets
from clawfedora.document_pdf import LINK_NM

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
XLINK = "{http://www.w3.org/1999/xlink}"
_NM = re.compile(re.escape(LINK_NM) + r"(\d+)\.(\d+)")


def _pdf_names(reader: Any) -> dict[str, Any]:
    from pypdf.generic import ArrayObject, DictionaryObject

    root = reader.trailer["/Root"]
    names: dict[str, Any] = {}
    legacy = root.get("/Dests")
    if legacy is not None:
        for key, value in legacy.get_object().items():
            names[str(key).lstrip("/")] = value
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
            names[str(pairs[position]).lstrip("/")] = value
        stack.extend(node.get("/Kids", ArrayObject()))
    return names


Place = tuple[int, float]  # page (from 1), top of the destination


class _Pdf:
    """Link annotations and named destinations of one PDF, resolved to places."""

    def __init__(self, data: bytes) -> None:
        from pypdf import PdfReader

        self.reader = PdfReader(io.BytesIO(data))
        self.pages = {
            getattr(page.indirect_reference, "idnum", None): number
            for number, page in enumerate(self.reader.pages, 1)
        }
        self.pages.pop(None, None)
        self.names = _pdf_names(self.reader)
        # (link rank, part, destination name or None, place or None) per annotation;
        # rank None: an annotation this renderer did not write.
        self.links: list[tuple[int | None, int, str | None, Place | None]] = []
        for page in self.reader.pages:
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
                name = None
                if destination is not None and not isinstance(destination, list):
                    name = str(destination).lstrip("/")
                    destination = self.names.get(name)
                found = _NM.fullmatch(str(annotation.get("/NM", "")))
                rank, part = (int(found[1]), int(found[2])) if found else (None, 0)
                self.links.append((rank, part, name, self.place(destination)))

    def place(self, destination: Any) -> Place | None:
        destination = destination.get_object() if destination is not None else None
        if not isinstance(destination, list) or not destination:
            return None
        number = self.pages.get(getattr(destination[0], "idnum", None))
        if number is None:
            return None
        top = destination[3] if len(destination) > 3 and destination[1] == "/XYZ" else None
        return number, float(top) if isinstance(top, (int, float)) else 1e9

    def text_below(self, place: Place, length: int) -> str:
        """Text drawn from the destination's top downwards, without spaces."""
        page_number, top = place
        rows: dict[float, list[tuple[float, str]]] = {}

        def visit(text: str, cm: Any, tm: Any, _font: Any, _size: Any) -> None:
            if not text.strip():
                return
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if y <= top + 1:
                rows.setdefault(round(y), []).append((x, text))

        self.reader.pages[page_number - 1].extract_text(visitor_text=visit)
        joined = ""
        for y in sorted(rows, reverse=True):
            joined += "".join(text for _, text in sorted(rows[y]))
            joined = re.sub(r"\s+", "", joined)
            if len(joined) >= length:
                break
        return joined


def _xml(data: bytes, member: str) -> Any:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return fromstring(archive.read(member))


def _bare(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _docx(data: bytes) -> tuple[dict[str, int], list[str], dict[str, str]]:
    root = _xml(data, "word/document.xml")
    marks: dict[str, str] = {}
    duplicates = 0
    for paragraph in root.iter(W + "p"):
        text = "".join(node.text or "" for node in paragraph.iter(W + "t"))
        for mark in paragraph.iter(W + "bookmarkStart"):
            name = mark.get(W + "name") or ""
            duplicates += name in marks
            marks[name] = text
    anchors = [
        node.get(W + "anchor") or "" for node in root.iter(W + "hyperlink")
        if node.get(W + "anchor") is not None
    ]
    return {
        "links": len(anchors), "broken": sum(anchor not in marks for anchor in anchors),
        "destinations": len(marks), "duplicates": duplicates,
    }, anchors, marks


def _odt(data: bytes) -> tuple[dict[str, int], list[str], dict[str, str]]:
    root = _xml(data, "content.xml")
    marks: dict[str, str] = {}
    duplicates = 0
    for holder in [*root.iter(TEXT + "h"), *root.iter(TEXT + "p")]:
        for tag in ("bookmark", "bookmark-start"):
            for mark in holder.findall(TEXT + tag):
                name = mark.get(TEXT + "name") or ""
                duplicates += name in marks
                marks[name] = "".join(holder.itertext())
    hrefs = [item.get(XLINK + "href") or "" for item in root.iter(TEXT + "a")]
    internal = [href[1:] for href in hrefs if href.startswith("#")]
    return {
        "links": len(internal), "broken": sum(href not in marks for href in internal),
        "destinations": len(marks), "duplicates": duplicates,
    }, internal, marks


def inspect(data: bytes, kind: str) -> dict[str, int]:
    """Counts of internal links, unresolved links and destinations in a rendered file.

    A logical link is one ``w:hyperlink`` (DOCX), one ``text:a`` (ODT) or one link
    rank of the PDF, whatever the number of annotations drawn for its lines.
    """
    if kind == "pdf":
        pdf = _Pdf(data)
        ranks = {rank for rank, _part, _name, _place in pdf.links if rank is not None}
        return {
            "links": len(ranks) + sum(rank is None for rank, _, _, _ in pdf.links),
            "broken": sum(place is None for _, _, _, place in pdf.links),
            "destinations": len(pdf.names),
        }
    scanners: dict[str, Callable[[bytes], tuple[dict[str, int], list[str], dict[str, str]]]] = {
        "docx": _docx, "odt": _odt,
    }
    return scanners[kind](data)[0]


def _refuse_count(kind: str, broken: int, found: int, expected: int) -> RenderRefused:
    return RenderRefused(
        LINK,
        f"export {kind.upper()} : {broken} lien(s) interne(s) sans destination sur "
        f"{found} trouvé(s), {expected} attendu(s) ; aucun fichier n'est livré avec un "
        "lien mort, manquant ou en trop",
    )


def _refuse_landing(kind: str, label: str, heading: str) -> RenderRefused:
    return RenderRefused(
        LINK,
        f"export {kind.upper()} : le lien interne « {label} » n'atteint pas le titre "
        f"qu'il vise (« {heading} ») ; aucun fichier n'est livré avec un lien mal dirigé",
    )


def verify(data: bytes, kind: str, parts: list[tuple[str, Any]]) -> None:
    """Each expected link is present once, resolves, and lands on its own heading."""
    expected = link_targets(parts)
    titles = {anchor: text for _level, text, anchor in headings(parts)}
    if kind == "pdf":
        _verify_pdf(data, expected, titles)
        return
    report, found, marks = (_docx if kind == "docx" else _odt)(data)
    naming = docx_name if kind == "docx" else dest_name
    wanted = [naming(anchor) for _label, anchor in expected]
    if report["broken"] or report["duplicates"] or len(found) != len(wanted):
        raise _refuse_count(kind, report["broken"], len(found), len(wanted))
    for (label, anchor), name, got in zip(expected, wanted, found, strict=True):
        if got != name:
            raise _refuse_landing(kind, label, titles.get(anchor, anchor))
        heading = titles.get(anchor)
        if heading is not None and _bare(marks[name]) != _bare(heading):
            raise _refuse_landing(kind, label, heading)


def _verify_pdf(data: bytes, expected: list[tuple[str, str]], titles: dict[str, str]) -> None:
    pdf = _Pdf(data)
    seen: set[tuple[int, int]] = set()
    groups: dict[int, list[tuple[str | None, Place]]] = {}
    broken = 0
    for rank, part, name, place in pdf.links:
        if rank is None or place is None or (rank, part) in seen:
            broken += rank is None or place is None
            raise _refuse_count("pdf", broken, len(groups), len(expected))
        seen.add((rank, part))
        groups.setdefault(rank, []).append((name, place))
    if sorted(groups) != list(range(1, len(expected) + 1)):
        raise _refuse_count("pdf", broken, len(groups), len(expected))
    checked: dict[str, bool] = {}
    for rank, (label, anchor) in enumerate(expected, 1):
        name = dest_name(anchor)
        target = pdf.place(pdf.names.get(name))
        heading = titles.get(anchor, anchor)
        if target is None:
            raise _refuse_landing("pdf", label, heading)
        for got_name, place in groups[rank]:
            if (got_name is not None and got_name != name) or place != target:
                raise _refuse_landing("pdf", label, heading)
        if anchor in titles and name not in checked:
            text = _bare(titles[anchor])
            checked[name] = pdf.text_below(target, len(text)).startswith(text)
        if not checked.get(name, True):
            raise _refuse_landing("pdf", label, heading)
