"""PDF layout pieces: code blocks, typographic coverage (G03-1a), rich text and navigation (G03-1b).

A code block is drawn line by line in DejaVu Sans Mono. A source line wider than the
frame is folded at the frame width; the continuation is marked by a hook drawn as a
vector path in the left gutter, so copying the text adds no character to a command.
Spaces are drawn as they are; a tab moves to the next multiple of ``TAB`` columns.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from clawfedora import document_fonts
from clawfedora.document_limits import TYPOGRAPHY, RenderRefused
from clawfedora.document_theme import state_color

TAB = 8
PAD_X, PAD_Y, GUTTER = 6.0, 4.0, 9.0
KEEP_TOGETHER_ROWS = 8  # a short block never splits across pages
MIN_PIECE_ROWS = 2  # no single orphan or widow row
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6", "title"}
LABELS = {
    "title": "titre", "subtitle": "sous-titre", "code": "bloc de code", "table": "tableau",
    "list": "liste", "quote": "citation", "paragraph": "paragraphe", "reference": "source",
    "callout": "encadré", "signature": "signature", "figure": "légende de figure",
    "internal-link": "lien", "numbered-group": "liste", "bullet-group": "liste",
    "item": "élément de liste", "toc": "sommaire",
}


def segments(line: str, usable: float, width: Callable[[str], float]) -> list[str]:
    """Fold one expanded line at ``usable`` points, preferring a break after a space."""
    pieces: list[str] = []
    start, used = 0, 0.0
    for index, character in enumerate(line):
        advance = width(character)
        if used + advance > usable and index > start:
            cut = line.rfind(" ", start, index) + 1
            if cut <= start + (index - start) * 2 // 5:
                cut = index  # no useful space: fold at the exact column
            pieces.append(line[start:cut])
            start = cut
            used = sum(width(c) for c in line[start:index])
        used += advance
    pieces.append(line[start:])
    return pieces


def code_block(text: str, *, size: float = 8, leading: float = 11) -> Any:
    from reportlab.lib import colors  # type: ignore[import-untyped]
    from reportlab.pdfbase.pdfmetrics import stringWidth  # type: ignore[import-untyped]
    from reportlab.platypus import Flowable  # type: ignore[import-untyped]

    document_fonts.register()
    widths: dict[str, float] = {}

    def width(character: str) -> float:
        if character not in widths:
            widths[character] = stringWidth(character, document_fonts.MONO, size)
        return widths[character]

    class CodeBlock(Flowable):  # type: ignore[misc]
        """Rows are (text, folded): ``folded`` marks the continuation of a source line."""

        def __init__(self, lines: list[str], *, top: bool = True, bottom: bool = True):
            super().__init__()
            self.lines, self.top, self.bottom = lines, top, bottom
            self.rows: list[tuple[str, bool]] = []
            self.laid_width = -1.0

        def _layout(self, available: float) -> None:
            if available == self.laid_width:
                return
            usable = max(available - 2 * PAD_X - GUTTER, 20 * width("0"))
            self.rows = [
                (piece, position > 0)
                for line in self.lines
                for position, piece in enumerate(segments(line, usable, width))
            ]
            self.laid_width = available

        def _height(self, rows: int) -> float:
            return rows * leading + PAD_Y * (int(self.top) + int(self.bottom))

        def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
            self._layout(available_width)
            self.width, self.height = available_width, self._height(len(self.rows))
            return self.width, self.height

        def split(self, available_width: float, available_height: float) -> list[Any]:
            self._layout(available_width)
            total = len(self.rows)
            fit = int((available_height - PAD_Y * int(self.top)) // leading)
            first = min(fit, total - MIN_PIECE_ROWS)
            if total <= KEEP_TOGETHER_ROWS or first < MIN_PIECE_ROWS:
                return []  # move the whole block (or what is left) to the next page

            def lines_of(rows: list[tuple[str, bool]]) -> list[str]:
                lines: list[str] = []
                for piece, folded in rows:
                    if folded and lines:
                        lines[-1] += piece
                    else:
                        lines.append(piece)
                return lines

            head = CodeBlock(lines_of(self.rows[:first]), top=self.top, bottom=False)
            tail = CodeBlock(lines_of(self.rows[first:]), top=False, bottom=self.bottom)
            # A source line folded across the page break keeps its mark: rows carry it.
            head.rows, head.laid_width = self.rows[:first], available_width
            tail.rows, tail.laid_width = self.rows[first:], available_width
            return [head, tail]

        def draw(self) -> None:
            canvas = self.canv
            canvas.saveState()
            canvas.setFillColor(colors.HexColor("#eef3f6"))
            canvas.rect(0, 0, self.width, self.height, stroke=0, fill=1)
            canvas.setStrokeColor(colors.HexColor("#9fb3bd"))
            canvas.setLineWidth(1.2)
            canvas.line(0.6, 0, 0.6, self.height)
            y = self.height - PAD_Y * int(self.top) - leading + (leading - size) / 2 + 1
            for piece, folded in self.rows:
                if folded:
                    self._hook(canvas, y)
                canvas.setFillColor(colors.HexColor("#1e293b"))
                canvas.setFont(document_fonts.MONO, size)
                canvas.drawString(PAD_X + GUTTER, y, piece)
                y -= leading
            canvas.restoreState()

        @staticmethod
        def _hook(canvas: Any, y: float) -> None:
            """↪ drawn as a path: a reader sees the fold, a copy gets no extra glyph."""
            canvas.setStrokeColor(colors.HexColor("#7b8f99"))
            canvas.setFillColor(colors.HexColor("#7b8f99"))
            canvas.setLineWidth(0.7)
            x, mid = PAD_X + 1, y + size * 0.35
            path = canvas.beginPath()
            path.moveTo(x, y + size * 0.85)
            path.lineTo(x, mid)
            path.lineTo(x + 5, mid)
            canvas.drawPath(path, stroke=1, fill=0)
            head = canvas.beginPath()
            head.moveTo(x + 6.5, mid)
            head.lineTo(x + 4, mid + 1.8)
            head.lineTo(x + 4, mid - 1.8)
            head.close()
            canvas.drawPath(head, stroke=0, fill=1)

        def getSpaceAfter(self) -> float:  # noqa: N802 - ReportLab API
            return 8.0 if self.bottom else 0.0

    lines = [line.expandtabs(TAB) for line in (text.split("\n") if text else [""])]
    return CodeBlock(lines)


def drawn_texts(kind: str, value: Any) -> Iterator[tuple[str, str]]:
    """(font, text) pairs exactly as the PDF renderer draws them."""
    from clawfedora.document_model import Code, plain

    sans, bold, italic, mono = (
        document_fonts.SANS, document_fonts.BOLD, document_fonts.ITALIC, document_fonts.MONO,
    )
    if kind in {"anchor", "print-page-break", "rule"}:
        return
    if kind == "code":
        if isinstance(value, Code):
            yield mono, value.text
            if value.language:
                yield sans, value.language
        else:
            yield mono, value
    elif kind in HEADINGS:
        yield from run_fonts(value, bold)
    elif kind == "signature":
        yield italic, value
    elif kind == "table":
        for index, row in enumerate(value):
            for cell in row:
                strong = index == 0 or state_color(plain(cell)) is not None
                yield from run_fonts(cell, bold if strong else sans)
    elif kind == "callout":
        _tone, label, items = value
        yield bold, label
        for item in items:
            yield from run_fonts(item, sans)
    elif kind in {"numbered-group", "bullet-group"}:
        for item in value:
            yield sans, item
    elif kind == "item":
        yield sans, value.label
        yield from run_fonts(value.text, sans)
    elif kind == "toc":
        yield bold, TOC_TITLES["fr"] + TOC_TITLES["en"]
        yield sans, ".0123456789"
        for entry in value:
            yield (bold if entry.level == 0 else sans), entry.text
    elif kind == "figure":
        yield sans, value.caption
        yield sans, value.alt
    elif kind == "internal-link":
        yield sans, value[0]
    else:
        yield from run_fonts(value, sans)


TOC_TITLES = {"fr": "Sommaire", "en": "Contents"}


FACE_NAMES = {
    document_fonts.SANS: "DejaVu Sans", document_fonts.BOLD: "DejaVu Sans Bold",
    document_fonts.ITALIC: "DejaVu Sans Oblique", document_fonts.MONO: "DejaVu Sans Mono",
}


def require_glyphs(
    parts: list[tuple[str, Any]], extra: Sequence[tuple[str, str]] = (),
    *, locate: Callable[[str], str | None] | None = None,
) -> None:
    """Refuse before layout when a character would print as an empty box."""
    problems: list[tuple[str, str, int, str]] = []
    for index, (kind, value) in enumerate(parts, 1):
        for font, text in drawn_texts(kind, value):
            problems += [(c, font, index, kind) for c in document_fonts.missing(text, font)]
    for label, text in extra:
        problems += [
            (c, document_fonts.SANS, 0, label)
            for c in document_fonts.missing(text, document_fonts.SANS)
        ]
    if not problems:
        return
    character, font, index, kind = problems[0]
    where = (locate(character) if locate else None) or (
        f"bloc {index} ({LABELS.get(kind, 'titre' if kind in HEADINGS else kind)})"
        if index else kind
    )
    others = list(dict.fromkeys(c for c, *_ in problems[1:] if c != character))
    tail = ""
    if others:
        shown = ", ".join(f"U+{ord(c):04X}" for c in others[:8])
        tail = f" Autres caractères concernés : {shown}" + (
            f" (+{len(others) - 8})." if len(others) > 8 else "."
        )
    raise RenderRefused(
        TYPOGRAPHY,
        f"PDF : {document_fonts.describe(character)} ({where}) n'existe pas dans la police "
        f"embarquée {FACE_NAMES.get(font, font)} et ne peut pas être imprimé fidèlement. "
        "Correction possible : le remplacer dans la source par un texte équivalent, ou "
        "produire seulement le DOCX ou l'ODT, qui conservent le caractère ; la source "
        f"n'est pas modifiée et aucun substitut n'est imprimé.{tail}",
    )


def locate_in(source: str) -> Callable[[str], str | None]:
    """Line and column (from 1) of the first occurrence in a Markdown source."""

    def locate(character: str) -> str | None:
        offset = source.find(character)
        if offset < 0:
            return None
        line = source.count("\n", 0, offset) + 1
        column = offset - (source.rfind("\n", 0, offset) + 1) + 1
        return f"ligne {line}, colonne {column}"

    return locate


def keep_heading_class() -> Any:
    """Keep a heading with the start of what follows, without moving a long block.

    ReportLab moves a heading and its whole next flowable to a new page when they do
    not fit together, which leaves most of a page empty before a long table or code
    block. Here the group stays in place when the next flowable can split and its
    first piece fits under the heading; a short group still moves as a whole.
    """
    from reportlab.platypus.flowables import KeepTogether  # type: ignore[import-untyped]

    class KeepHeading(KeepTogether):  # type: ignore[misc]
        def split(self, available_width: float, available_height: float) -> list[Any]:
            content = self._content
            if len(content) > 1 and getattr(self, "_H", 0) > available_height:
                used = 0.0
                for flowable in content[:-1]:
                    used += flowable.wrap(available_width, available_height)[1]
                    used += flowable.getSpaceAfter() + flowable.getSpaceBefore()
                last = content[-1]
                room = available_height - used - last.getSpaceBefore()
                if room > 0 and len(last.split(available_width, room)) > 1:
                    return list(content)
            return list(super().split(available_width, available_height))

    return KeepHeading


def internal_link(label_markup: str, style: Any, destination: str) -> Any:
    """One logical internal link = one PDF link annotation, whatever its line count.

    ReportLab's ``<link>`` markup emits one annotation per wrapped line, so a link
    could not be counted or checked as a whole. Here the label is drawn as an
    ordinary paragraph and a single annotation covers all its lines; its
    ``/Contents`` carries the label for assistive technologies.
    """
    from reportlab.platypus import Flowable, Paragraph

    class InternalLink(Flowable):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.paragraph = Paragraph(label_markup, style)

        def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
            self.width, self.height = self.paragraph.wrap(available_width, available_height)
            return self.width, self.height

        def draw(self) -> None:
            self.paragraph.drawOn(self.canv, 0, 0)
            widths = self.paragraph.getActualLineWidths0() or [self.width]
            self.canv.linkRect(
                self.paragraph.getPlainText(), destination,
                (0, 0, min(max(widths), self.width), self.height), relative=1, thickness=0,
            )

        def getSpaceBefore(self) -> float:  # noqa: N802 - ReportLab API
            return float(self.paragraph.getSpaceBefore())

        def getSpaceAfter(self) -> float:  # noqa: N802 - ReportLab API
            return float(self.paragraph.getSpaceAfter())

    return InternalLink()


# --- G03-1b: rich text, lists, named destinations, outline and contents -----------

LINK_COLOR = "#1d4ed8"
CODE_BACK = "#eef3f6"
LIST_INDENT = 18.0  # points per list level, label column included
LINK_NM = "clawfedora-link-"  # /NM of every internal link annotation: "<prefix><link>.<part>"


def code_spaces(text: str) -> str:
    """Keep every space of inline code in a ReportLab paragraph (M2, G03-1b).

    ReportLab joins words with one space, so a run of spaces would print as one.
    Inside code, a space that is not the first of an interior run (and every space
    at the edges of the run) becomes U+00A0 in the *markup* only: ReportLab keeps it
    and writes an ordinary U+0020 in the page content, so the PDF shows, extracts
    and copies the exact spaces. The first space of an interior run stays breakable.
    """
    def edge(found: re.Match[str]) -> str:
        return "\u00a0" * len(found[0])

    text = re.sub(r"^ +| +$", edge, text)
    return re.sub(r"  +", lambda found: " " + "\u00a0" * (len(found[0]) - 1), text)


def markup(value: Any, links: Callable[[], int] | None = None, *, inherit: bool = False) -> str:
    """ReportLab paragraph markup of plain or rich text.

    Marks become <b>, <i> and a monospace <font>; an internal link becomes one
    ``<a href>`` whose name carries the logical link number, so every annotation
    ReportLab emits for it (one per line or per font change) is traced to that link.
    ``inherit``: the link keeps the surrounding colour (headings, header and state
    cells) and is only underlined.
    """
    from html import escape

    from clawfedora.document_model import dest_name, link_spans, runs

    pieces: list[str] = []
    for target, group in link_spans(runs(value)):
        inner = []
        for run in group:
            text = escape(code_spaces(run.text) if run.code else run.text)
            text = text.replace("\n", "<br/>")
            if run.code:
                text = (
                    f'<font face="{document_fonts.MONO}" backColor="{CODE_BACK}">{text}</font>'
                )
            if run.italic:
                text = f"<i>{text}</i>"
            if run.bold:
                text = f"<b>{text}</b>"
            inner.append(text)
        joined = "".join(inner)
        if target is not None and links is not None:
            color = "" if inherit else f' color="{LINK_COLOR}"'
            joined = f'<a href="#{dest_name(target)}~{links()}"{color}><u>{joined}</u></a>'
        pieces.append(joined)
    return "".join(pieces)


def run_fonts(value: Any, base: str) -> Iterator[tuple[str, str]]:
    """(font, text) of each run as drawn on a paragraph whose face is ``base``."""
    from clawfedora.document_model import runs

    sans, bold, italic, both, mono = (
        document_fonts.SANS, document_fonts.BOLD, document_fonts.ITALIC,
        document_fonts.BOLD_ITALIC, document_fonts.MONO,
    )
    for run in runs(value):
        if run.code:
            yield mono, run.text
            continue
        heavy = run.bold or base in {bold, both}
        slanted = run.italic or base in {italic, both}
        face = both if heavy and slanted else bold if heavy else italic if slanted else sans
        yield face, run.text


def link_canvas_class(record: dict[str, int], outline: dict[str, tuple[str, int]],
                      language: str) -> Any:
    """Canvas that writes named destinations and records where each anchor lands.

    * every internal link annotation points to a destination *name* (``/Dest /doc_…``)
      listed in the catalog ``/Dests``, and carries ``/NM`` with its logical link
      number, so a verifier can pair each link with its intended target;
    * ``record`` receives the page of each anchor, for the table of contents;
    * an anchor listed in ``outline`` adds its native bookmark (title, level).
    """
    from reportlab.pdfbase import pdfdoc  # type: ignore[import-untyped]
    from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]

    class NamedLink(pdfdoc.LinkAnnotation):  # type: ignore[misc]
        permitted = pdfdoc.LinkAnnotation.permitted + ("NM",)

    class LinkCanvas(Canvas):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["invariant"] = 1
            kwargs["initialFontName"] = document_fonts.SANS  # no stray Helvetica
            super().__init__(*args, **kwargs)
            self._parts: dict[str, int] = {}

        def bookmarkPage(self, key: str, *args: Any, **kwargs: Any) -> Any:  # noqa: N802
            result = super().bookmarkPage(key, *args, **kwargs)
            record[key] = self.getPageNumber()
            if key in outline:
                title, level = outline[key]
                self.addOutlineEntry(title, key, level, closed=False)
            return result

        def linkRect(self, contents: str, destinationname: str, Rect: Any = None,  # noqa: N802,N803
                     addtopage: int = 1, name: Any = None, relative: int = 1,
                     thickness: int = 0, color: Any = None, dashArray: Any = None,  # noqa: N803
                     **kw: Any) -> Any:
            target, _, ident = destinationname.partition("~")
            part = self._parts.get(ident, 0)
            self._parts[ident] = part + 1
            annotation = NamedLink(
                Rect=self._absRect(Rect, relative), Contents=contents,
                Destination=pdfdoc.PDFName(target), Border="[0 0 0]",
                NM=pdfdoc.PDFString(f"{LINK_NM}{ident}.{part}"),
            )
            return self._addAnnotation(annotation, name, addtopage)

        def save(self) -> None:
            catalog = self._doc.Catalog
            named = {
                key: value for key, value in sorted(self._destinations.items())
                if key.startswith("doc_")
            }
            if named:
                catalog.Dests = pdfdoc.PDFDictionary(named)
            if outline:
                self.showOutline()
            if language:
                catalog.Lang = pdfdoc.PDFString(language)
            super().save()

    return LinkCanvas


def toc_flowables(entries: Sequence[Any], pages: dict[str, int], styles: dict[str, Any],
                  links: Callable[[], int], heading: str) -> list[Any]:
    """The printed table of contents: one line per entry, one link per line."""
    from html import escape

    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Flowable, Paragraph

    from clawfedora.document_model import dest_name

    number_width = 28.0

    class TocLine(Flowable):  # type: ignore[misc]
        def __init__(self, entry: Any) -> None:
            super().__init__()
            self.entry = entry
            self.name = dest_name(entry.anchor)
            self.ident = links()
            style = styles["toc0"] if entry.level == 0 else styles["toc"]
            self.indent = 14.0 * entry.level
            self.paragraph = Paragraph(escape(entry.text), style)
            self.font, self.size = style.fontName, style.fontSize

        def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
            usable = available_width - self.indent - number_width - 6
            _, height = self.paragraph.wrap(usable, available_height)
            self.width, self.height = available_width, height
            return self.width, self.height

        def draw(self) -> None:
            canvas = self.canv
            self.paragraph.drawOn(canvas, self.indent, 0)
            page = pages.get(self.name)
            label = str(page) if page else ""
            widths = self.paragraph.getActualLineWidths0() or [0]
            baseline = self.paragraph.style.leading - self.size
            dots_from = self.indent + widths[-1] + 4
            dots_to = self.width - number_width + 2
            canvas.saveState()
            canvas.setFont(document_fonts.SANS, self.size)
            canvas.setFillColorRGB(0.45, 0.5, 0.55)
            dot = stringWidth(".", document_fonts.SANS, self.size) * 2
            x = dot * math.ceil(dots_from / dot)  # leaders aligned from line to line
            while x + dot < dots_to:
                canvas.drawString(x, baseline + 1, ".")
                x += dot
            canvas.setFillColorRGB(0.12, 0.16, 0.23)
            canvas.setFont(self.font, self.size)
            canvas.drawRightString(self.width, baseline + 1, label)
            canvas.restoreState()
            canvas.linkRect(
                self.entry.text, f"{self.name}~{self.ident}",
                (self.indent, 0, self.width, self.height), relative=1,
            )

        def getSpaceAfter(self) -> float:  # noqa: N802 - ReportLab API
            return 3.0 if self.entry.level else 4.0

    title = Paragraph(escape(heading), styles["toc_title"])
    return [title, *(TocLine(entry) for entry in entries)]
