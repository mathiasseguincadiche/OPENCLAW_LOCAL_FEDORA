"""CPU-only, deterministic document exports from bounded Markdown, without resource fetches."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

from clawfedora import document_fonts
from clawfedora.document_limits import (
    DOCUMENT_BLOCKS,
    DOCUMENT_LIST_DEPTH,
    DOCUMENT_SOURCE_BYTES,
    DOCUMENT_TABLE_CELL_CHARS,
    DOCUMENT_TABLE_COLUMNS,
    DOCUMENT_TABLE_ROWS,
    LINK,
    PAGINATION,
    RENDER_PDF_PAGES,
    RENDER_PDF_PASSES,
    SIZE,
    STRUCTURE,
    TYPOGRAPHY,
    RenderRefused,
    refuse_unexpected,
)
from clawfedora.document_model import (
    Anchors,
    Code,
    Item,
    Rich,
    Run,
    check_depth,
    document_title,
    from_inline,
    heading_anchors,
    is_heading,
    label_for,
    link_spans,
    link_targets,
    plain,
    with_contents,
)
from clawfedora.document_theme import (
    CALLOUT_TONES,
    DocumentTheme,
    running_header,
    state_color,
)

EXPORT_PREFIX = "@document-export:"
EXPORT_KINDS = frozenset({"pdf", "docx", "odt", "txt"})
EXPORTS = {"." + kind for kind in EXPORT_KINDS}
STRUCTURED_EXPORTS = frozenset({"pptx", "xlsx"})
STRUCTURED_PRINT_EXPORTS = frozenset({"docx", "pdf", "odt"})
# Points: a third of the A4 frame (257 mm), so a repeated header leaves room for rows.
MAX_REPEATED_HEADER = 240
XML_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def blocks(
    markdown: str, *, source_bytes: int = DOCUMENT_SOURCE_BYTES,
    max_blocks: int = DOCUMENT_BLOCKS,
) -> list[tuple[str, Any]]:
    """The common part model of a Markdown source (G03-1b: marks, lists, anchors).

    Inline marks become runs, list items keep their depth and number, code keeps its
    language, each heading receives a stable identifier and every ``#`` link is
    resolved to one of them, or refused with the closest identifiers. The defaults are
    the DOCUMENT limits; only the sectioned assembly passes its own (ASSEMBLY layer).
    """
    if not isinstance(markdown, str) or not 0 < len(markdown.encode()) <= source_bytes:
        raise RenderRefused(SIZE, f"source Markdown limitée à {source_bytes} octets")
    anchors = Anchors()
    result = parse_blocks(markdown, anchors)
    count_blocks(result, max_blocks)
    return resolve_links(result, anchors)


def count_blocks(parts: list[tuple[str, Any]], max_blocks: int = DOCUMENT_BLOCKS) -> None:
    if sum(kind != "anchor" for kind, _ in parts) > max_blocks:
        raise RenderRefused(
            SIZE, f"{max_blocks} blocs maximum par export; découper le document",
        )


def resolve_links(parts: list[tuple[str, Any]], anchors: Any) -> list[tuple[str, Any]]:
    """Each written ``#cible`` becomes the identifier of its heading (``anchors.resolve``)."""
    return [_resolve(kind, value, anchors) for kind, value in parts]


def parse_blocks(markdown: str, anchors: Any) -> list[tuple[str, Any]]:
    """Parts of one Markdown source, links not yet resolved; ``anchors.allocate`` names
    each heading. No size check: callers bound the source first."""
    tokens = MarkdownIt("commonmark", {"html": False}).enable("table").parse(markdown)
    result: list[tuple[str, Any]] = []
    row: list[Rich] = []
    table: list[list[Rich]] = []
    heading: str | None = None
    in_table, quoting, list_ids = False, 0, 0
    # Open lists, innermost last: [list id, ordered, next number, item still unlabelled].
    lists: list[list[Any]] = []

    def item(text: Rich) -> None:
        identifier, ordered, number, fresh = lists[-1]
        depth = len(lists) - 1
        if fresh:
            lists[-1][2], lists[-1][3] = number + 1, False
            result.append(("item", Item(
                depth, label_for(ordered, depth, number), text, identifier, ordered,
                number if ordered else None,
            )))
        else:
            result.append(("item", Item(depth, "", text, identifier, ordered)))

    for token in tokens:
        kind = token.type
        if kind == "heading_open":
            heading = token.tag
        elif kind == "heading_close":
            heading = None
        elif kind == "blockquote_open":
            quoting += 1
        elif kind == "blockquote_close":
            quoting -= 1
        elif kind in {"bullet_list_open", "ordered_list_open"}:
            check_depth(len(lists))
            if lists and lists[-1][3]:
                item(())  # an item that opens directly on a nested list
            list_ids += 1
            ordered = kind == "ordered_list_open"
            # Absent means 1; an explicit 0 is a valid start ("0." in the source).
            written = token.attrGet("start") if ordered else None
            start = int(written) if written is not None else 1
            lists.append([list_ids, ordered, start, False])
        elif kind in {"bullet_list_close", "ordered_list_close"}:
            lists.pop()
        elif kind == "list_item_open":
            lists[-1][3] = True
        elif kind == "list_item_close":
            if lists[-1][3]:
                item(())  # an empty item still prints its bullet or number
        elif kind == "table_open":
            in_table, table = True, []
        elif kind == "tr_open":
            row = []
        elif kind == "tr_close":
            table.append(row)
        elif kind == "table_close":
            in_table = False
            if len(table) > DOCUMENT_TABLE_ROWS or any(
                len(r) > DOCUMENT_TABLE_COLUMNS for r in table
            ):
                raise RenderRefused(
                    SIZE,
                    f"table limitée à {DOCUMENT_TABLE_ROWS} lignes et "
                    f"{DOCUMENT_TABLE_COLUMNS} colonnes",
                )
            if any(len(plain(c)) > DOCUMENT_TABLE_CELL_CHARS for r in table for c in r):
                raise RenderRefused(
                    SIZE, f"cellule de table limitée à {DOCUMENT_TABLE_CELL_CHARS} caractères",
                )
            result.append(("table", table))
        elif kind == "hr":
            result.append(("rule", None))
        elif kind == "inline":
            text = from_inline(token.children or [])
            if in_table:
                row.append(text)
            elif heading:
                result.append(("anchor", anchors.allocate(" ".join(plain(text).split()))))
                result.append((heading, text))
            elif lists:
                item(text)
            else:
                result.append(("quote" if quoting else "paragraph", text))
        elif kind in {"fence", "code_block"}:
            if lists and lists[-1][3]:
                item(())
            language = token.info.split()[0] if kind == "fence" and token.info.strip() else ""
            result.append(("code", Code(token.content.rstrip("\n"), language, len(lists))))
    return result


def _resolve(kind: str, value: Any, anchors: Any) -> tuple[str, Any]:
    """Replace each written ``#cible`` by the identifier of the heading it designates."""

    def fix(text: Any) -> Any:
        if isinstance(text, str) or not any(run.target is not None for run in text):
            return text
        resolved: list[Run] = []
        for target, group in link_spans(text):
            if target is not None:
                target = anchors.resolve(target, plain(group))
            resolved.extend(replace(run, target=target) for run in group)
        return tuple(resolved)

    if kind == "table":
        return kind, [[fix(cell) for cell in row] for row in value]
    if kind == "item":
        return kind, replace(value, text=fix(value.text))
    if kind in {"paragraph", "quote"} or is_heading(kind):
        return kind, fix(value)
    return kind, value


def _plain_text(parts: list[tuple[str, Any]]) -> str:
    lines: list[str] = []
    for kind, value in parts:
        if kind == "table":
            lines.append("\n".join(" | ".join(plain(cell) for cell in row) for row in value))
        elif kind == "item":
            indent = "  " * value.depth
            label = value.label if value.ordered else ("-" if value.label else "")
            lines.append(indent + (label + " " if label else "  ") + plain(value.text))
        elif kind == "code":
            lines.append(value.text)
        elif kind == "rule":
            lines.append("---")
        elif kind != "anchor":
            lines.append(plain(value))
    return "\n\n".join(lines) + "\n"


def export(markdown: str, kind: str) -> bytes:
    parts = blocks(markdown)
    if kind == "txt":
        return _plain_text(parts).encode()
    if kind not in {"odt", "docx", "pdf"}:
        raise ValueError("export pdf/docx/odt/txt requis")
    from clawfedora.document_pdf import locate_in

    return render_print(parts, kind, locate=locate_in(markdown))


def check_text(parts: list[tuple[str, Any]]) -> None:
    """XML 1.0 (DOCX, ODT) forbids these controls; the PDF has no glyph for them either."""
    from clawfedora.document_pdf import LABELS, drawn_texts

    for index, (kind, value) in enumerate(parts, 1):
        for _font, text in drawn_texts(kind, value):
            found = XML_FORBIDDEN.search(text)
            if found:
                raise RenderRefused(
                    TYPOGRAPHY,
                    f"caractère de contrôle U+{ord(found.group()):04X} interdit dans un document "
                    f"imprimable (bloc {index}, {LABELS.get(kind, kind)}) ; le retirer de la source",
                )


def check_links(parts: list[tuple[str, Any]]) -> None:
    """Every internal link needs an anchor that a printed heading or title carries."""
    carried: set[str] = set()
    pending: str | None = None
    for kind, value in parts:
        if kind == "anchor":
            if pending is not None:
                raise RenderRefused(LINK, f"ancre « {pending} » sans titre imprimé")
            if value in carried:
                raise RenderRefused(LINK, f"ancre « {value} » portée par deux titres")
            pending = value
        elif pending is not None and (kind == "title" or is_heading(kind)):
            carried.add(pending)
            pending = None
    if pending is not None:
        raise RenderRefused(LINK, f"ancre « {pending} » sans titre imprimé")
    for label, target in link_targets(parts):
        if target not in carried:
            raise RenderRefused(
                LINK,
                f"lien interne « {label} » vers « {target} » : aucun titre imprimé ne "
                "porte cette cible ; corriger la cible ou le titre visé",
            )


def prepare(
    parts: list[tuple[str, Any]], theme: DocumentTheme | None = None, toc: str = "auto",
) -> tuple[list[tuple[str, Any]], DocumentTheme]:
    """Anchors on every heading, the table of contents rule, and a neutral identity."""
    prepared = with_contents(heading_anchors(parts), toc)
    return prepared, theme or DocumentTheme.neutral(document_title(prepared))


def render_print(
    parts: list[tuple[str, Any]], kind: str, theme: DocumentTheme | None = None,
    *, locate: Callable[[str], str | None] | None = None, toc: str = "auto",
    max_pages: int = RENDER_PDF_PAGES,
) -> bytes:
    """One engine, one diagnosis: expected refusals keep their message, others are chained.

    ``max_pages`` is the PDF page ceiling; only the sectioned assembly raises it.
    """
    parts, theme = prepare(parts, theme, toc)
    check_text(parts)
    check_links(parts)
    try:
        if kind == "odt":
            from clawfedora.odt_documents import render

            result = render(parts, theme)
        elif kind == "docx":
            result = _docx(parts, theme)
        else:
            result = _pdf(parts, theme, locate=locate, max_pages=max_pages)
        if link_targets(parts):
            from clawfedora.print_links import verify

            verify(result, kind, parts)
        return result
    except RenderRefused:
        raise
    except Exception as exc:
        raise refuse_unexpected(kind, exc) from exc


def export_structured(content: str, kind: str, *, media_pack: str | None = None) -> bytes:
    """Pure local rendering; optional verified in-memory media, no file access."""
    if media_pack is not None:
        from clawfedora.managed_document_media import render_with_pack

        result = render_with_pack(content, kind, media_pack)
    elif kind == "pptx":
        from clawfedora.presentation_documents import render_deck

        result = render_deck(content)
    elif kind == "xlsx":
        from clawfedora.spreadsheet_documents import normalize_workbook, render_validated_workbook

        result, _receipt = render_validated_workbook(normalize_workbook(content))
    elif kind == "notion":
        from clawfedora.notion_document_render import render_wiki

        result = render_wiki(content).encode("utf-8")
    elif kind == "md":
        from clawfedora.github_document_render import render_markdown

        result = render_markdown(content).encode("utf-8")
    elif kind in STRUCTURED_PRINT_EXPORTS:
        from clawfedora.document_premium import export_spec

        result = export_spec(content, kind)
    else:
        raise ValueError("export structuré PPTX/XLSX/DOCX/PDF/ODT/MD requis")
    if len(result) > 2_000_000:
        raise ValueError("export structuré limité à 2 Mo")
    return result


def output_bytes(relative: str, files: dict[str, str]) -> bytes:
    content = files[relative]
    suffix = Path(relative).suffix.lower()
    if relative.endswith(".notion.json") and content.startswith(EXPORT_PREFIX):
        source = relative.removesuffix(".notion.json") + ".notion-source.json"
        if content != EXPORT_PREFIX + source or source not in files:
            raise ValueError("wiki : source privée du même nom requise")
        return export_structured(files[source], "notion")
    structured_source = str(Path(relative).with_suffix(".json"))
    if suffix[1:] in STRUCTURED_EXPORTS or (
        suffix[1:] in STRUCTURED_PRINT_EXPORTS | {"md"}
        and content == EXPORT_PREFIX + structured_source
    ):
        if not content.startswith(EXPORT_PREFIX):
            raise ValueError("export structuré : référence de source JSON requise")
        source = content[len(EXPORT_PREFIX):]
        if source != structured_source or source not in files:
            raise ValueError("export structuré : source JSON de même nom requise")
        media_source = str(Path(relative).with_suffix(".media.json"))
        return export_structured(files[source], suffix[1:], media_pack=files.get(media_source))
    if content.startswith(EXPORT_PREFIX):
        source = content[len(EXPORT_PREFIX) :]
        if (
            suffix not in EXPORTS
            or source not in files
            or Path(source).suffix != ".md"
            or files[source].startswith(EXPORT_PREFIX)
            or Path(source).parent != Path(relative).parent
            or Path(source).stem != Path(relative).stem
        ):
            raise ValueError("export: source .md attendue dans la même tâche et le même dossier")
        return export(files[source], suffix[1:])
    if suffix in EXPORTS - {".txt"}:
        raise ValueError(
            "PDF/DOCX/ODT: source .md ou .json et référence d’export, pas du texte renommé"
        )
    return content.encode()


# OOXML keeps pPr children in a fixed order; Word refuses a file that breaks it.
_AFTER_PBDR = (
    "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
    "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi",
    "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
    "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
    "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
    "w:pPrChange",
)


def _border(
    paragraph: Any, edge: str, color: str, element: Any, qn: Any, *, size: int = 6,
) -> None:
    """A thin rule above or below a paragraph (title banner, header, signature)."""
    properties = paragraph.get_or_add_pPr()
    borders = element("w:pBdr")
    line = element(f"w:{edge}")
    for key, item in (("val", "single"), ("sz", str(size)), ("space", "4"),
                      ("color", color[1:])):
        line.set(qn(f"w:{key}"), item)
    borders.append(line)
    properties.insert_element_before(borders, *_AFTER_PBDR)


# Twips per list level and label width: room for a label up to "999." (0.95 cm).
_DOCX_LIST_INDENT = 540
_DOCX_LIST_ABSTRACT = {False: 9001, True: 9002}


def _docx_numbering(doc: Any) -> None:
    """Two multilevel definitions (bullets, numbers) for every list of the document."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    from clawfedora.document_model import BULLETS

    numbering: Any = doc.part.numbering_part.element
    first_num = numbering.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}num",
    )
    for ordered, identifier in _DOCX_LIST_ABSTRACT.items():
        levels = []
        for level in range(DOCUMENT_LIST_DEPTH):
            text = f"%{level + 1}." if ordered else BULLETS[level % len(BULLETS)]
            levels.append(
                f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/>'
                f'<w:numFmt w:val="{"decimal" if ordered else "bullet"}"/>'
                f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/>'
                f'<w:pPr><w:ind w:left="{_DOCX_LIST_INDENT * (level + 1)}" '
                f'w:hanging="{_DOCX_LIST_INDENT}"/></w:pPr>'
                '<w:rPr><w:rFonts w:ascii="DejaVu Sans" w:hAnsi="DejaVu Sans"/></w:rPr></w:lvl>'
            )
        element = parse_xml(
            f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{identifier}">'
            '<w:multiLevelType w:val="multilevel"/>' + "".join(levels) + "</w:abstractNum>"
        )
        if first_num is not None:
            first_num.addprevious(element)
        else:
            numbering.append(element)


def _docx_fonts(doc: Any) -> None:
    """Every style in DejaVu: a theme font (Calibri, Cambria) would win over the name.

    python-docx's template keeps ``w:asciiTheme`` on headings and defaults; Word and
    LibreOffice then substitute Carlito or Caladea. The declared face is made the
    only one, so the document reads the same in every office suite that has DejaVu.
    """
    from docx.oxml.ns import qn

    for fonts in doc.styles.element.iter(qn("w:rFonts")):
        for key in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{key}"), None)
        if fonts.get(qn("w:ascii")) is None:
            for key in ("ascii", "hAnsi", "cs"):
                fonts.set(qn(f"w:{key}"), "DejaVu Sans")


def _docx_runs(
    paragraph: Any, value: Any, *, inherit: bool = False, bold: bool = False,
    color: str | None = None, size: int | None = None,
) -> None:
    """Append rich text to a paragraph: marks as run properties, links as hyperlinks.

    Every internal link is a ``w:hyperlink``, wherever it is (heading, header cell,
    coloured state cell). ``inherit``: the link keeps the surrounding colour and is
    only underlined (headings, white header text); ``bold``, ``color`` (hex) and
    ``size`` (half-points) apply to every run, as a cell style would.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    from clawfedora.document_model import docx_name, runs

    def run_element(run: Any, in_link: bool) -> Any:
        element = OxmlElement("w:r")
        properties = OxmlElement("w:rPr")
        if run.code:
            fonts = OxmlElement("w:rFonts")
            for key in ("ascii", "hAnsi", "cs"):
                fonts.set(qn(f"w:{key}"), "DejaVu Sans Mono")
            properties.append(fonts)
        if run.bold or bold:
            properties.append(OxmlElement("w:b"))
        if run.italic:
            properties.append(OxmlElement("w:i"))
        ink = color or ("1D4ED8" if in_link and not inherit else None)
        if ink:
            shade_of_text = OxmlElement("w:color")
            shade_of_text.set(qn("w:val"), ink)
            properties.append(shade_of_text)
        points = 18 if run.code else size
        if points:
            size_element = OxmlElement("w:sz")
            size_element.set(qn("w:val"), str(points))
            properties.append(size_element)
        if in_link:
            underline = OxmlElement("w:u")
            underline.set(qn("w:val"), "single")
            properties.append(underline)
        if run.code:
            shade = OxmlElement("w:shd")
            for key, item in (("val", "clear"), ("color", "auto"), ("fill", "EEF3F6")):
                shade.set(qn(f"w:{key}"), item)
            properties.append(shade)
        if len(properties):
            element.append(properties)
        for index, line in enumerate(run.text.split("\n")):
            if index:
                element.append(OxmlElement("w:br"))
            if line:
                text = OxmlElement("w:t")
                text.set(qn("xml:space"), "preserve")
                text.text = line
                element.append(text)
        return element

    for target, group in link_spans(runs(value)):
        parent = paragraph._p
        if target is not None:
            parent = OxmlElement("w:hyperlink")
            parent.set(qn("w:anchor"), docx_name(target))
            parent.set(qn("w:history"), "1")
            paragraph._p.append(parent)
        for run in group:
            parent.append(run_element(run, target is not None))


def _docx(parts: list[tuple[str, Any]], theme: DocumentTheme) -> bytes:
    from docx import Document
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    from clawfedora.document_model import docx_name, headings
    from clawfedora.document_pdf import TOC_TITLES

    doc = Document()
    properties = doc.core_properties
    properties.created = properties.modified = datetime(2000, 1, 1)
    # The author is the project or the declared signatory, never the tool that renders.
    properties.author = properties.last_modified_by = theme.author
    properties.title = theme.title
    properties.language = theme.language
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2)
    section.left_margin = section.right_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "DejaVu Sans", Pt(10.5)
    normal.paragraph_format.space_after = Pt(7)
    secondary = RGBColor.from_string(theme.secondary[1:])
    for level, size in ((1, 19), (2, 15), (3, 12), (4, 11), (5, 10.5), (6, 10.5)):
        heading = doc.styles[f"Heading {level}"]
        heading.font.name = "DejaVu Sans"
        heading.font.size = Pt(size)
        heading.font.color.rgb = secondary
        heading.paragraph_format.keep_with_next = True
        heading.paragraph_format.space_before = Pt(12)
    for level in range(1, 4):
        toc_style = doc.styles.add_style(f"TOC {level}", WD_STYLE_TYPE.PARAGRAPH)
        toc_style.base_style = normal
        toc_style.paragraph_format.left_indent = Cm(0.5 * (level - 1))
        toc_style.paragraph_format.space_after = Pt(2)
        toc_style.font.bold = level == 1
    header_text = running_header(theme)
    # Page 1 carries the title banner alone; the running header starts on page 2.
    section.different_first_page_header_footer = True
    if header_text:
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        header_run = header.add_run(header_text)
        header_run.font.size = Pt(8.5)
        header_run.font.color.rgb = secondary
        _border(header._p, "bottom", theme.accent, OxmlElement, qn)
    for footer in (section.footer.paragraphs[0], section.first_page_footer.paragraphs[0]):
        footer.text = theme.footer + "  ·  " if theme.footer else ""
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        footer._p.append(field)
    for style_name, size, color in (
        ("Title", 27, theme.primary), ("Subtitle", 12, theme.secondary),
    ):
        style = doc.styles[style_name]
        style.font.name = "DejaVu Sans"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color[1:])
        style.font.bold = style_name == "Title"  # as in the PDF and the ODT
        style.font.italic = False
        style.paragraph_format.keep_with_next = True
    # The banner keeps a single accent rule, under the subtitle.
    title_properties = doc.styles["Title"].element.pPr
    for rule in title_properties.findall(qn("w:pBdr")) if title_properties is not None else []:
        title_properties.remove(rule)
    _docx_fonts(doc)
    _docx_numbering(doc)
    numbering: Any = doc.part.numbering_part.element
    instances: dict[int, int] = {}

    bookmark_id = 0
    pending_anchor: str | None = None
    page_break_before = False
    levels = {anchor: level for level, _text, anchor in headings(parts)}

    def bookmark(paragraph: Any) -> None:
        nonlocal bookmark_id, pending_anchor
        if pending_anchor is None:
            return
        bookmark_id += 1
        begin = OxmlElement("w:bookmarkStart")
        begin.set(qn("w:id"), str(bookmark_id))
        begin.set(qn("w:name"), docx_name(pending_anchor))
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), str(bookmark_id))
        properties = paragraph._p.find(qn("w:pPr"))
        paragraph._p.insert(1 if properties is not None else 0, begin)
        paragraph._p.append(end)
        pending_anchor = None

    def field_char(paragraph: Any, kind: str) -> None:
        run = OxmlElement("w:r")
        char = OxmlElement("w:fldChar")
        char.set(qn("w:fldCharType"), kind)
        run.append(char)
        paragraph._p.append(run)

    for kind, value in parts:
        if kind == "print-page-break":
            page_break_before = True
        elif kind == "anchor":
            pending_anchor = value
        elif kind == "toc":
            doc.add_paragraph(
                TOC_TITLES["en" if theme.language == "en" else "fr"], style="TOC Heading",
            )
            top = min(levels[entry.anchor] for entry in value)
            # Native field: Word and LibreOffice recompute page numbers on update;
            # the cached entries below are clickable from the first opening.
            for index, entry in enumerate(value):
                paragraph = doc.add_paragraph(style=f"TOC {entry.level + 1}")
                if index == 0:
                    field_char(paragraph, "begin")
                    instruction = OxmlElement("w:r")
                    text = OxmlElement("w:instrText")
                    text.set(qn("xml:space"), "preserve")
                    text.text = f' TOC \\o "{top}-{top + 2}" \\h \\z \\u '
                    instruction.append(text)
                    paragraph._p.append(instruction)
                    field_char(paragraph, "separate")
                link = OxmlElement("w:hyperlink")
                link.set(qn("w:anchor"), docx_name(entry.anchor))
                link.set(qn("w:history"), "1")
                run = OxmlElement("w:r")
                text = OxmlElement("w:t")
                text.set(qn("xml:space"), "preserve")
                text.text = entry.text
                run.append(text)
                link.append(run)
                paragraph._p.append(link)
                if index == len(value) - 1:
                    field_char(paragraph, "end")
        elif kind == "rule":
            _border(doc.add_paragraph()._p, "bottom", theme.accent, OxmlElement, qn)
        elif kind == "figure":
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.keep_with_next = True
            width, height = value.dimensions_cm()
            shape = paragraph.add_run().add_picture(
                io.BytesIO(value.png), width=Cm(width), height=Cm(height),
            )
            shape._inline.docPr.set("descr", value.alt)
            caption = doc.add_paragraph(value.caption, style="Caption")
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "internal-link":
            label, target = value
            _docx_runs(doc.add_paragraph(), (Run(label, target=target),))
        elif kind in {"title", "subtitle"}:
            banner = doc.add_paragraph(value, style=kind.title())
            if kind == "title":
                bookmark(banner)  # G03-A01: the deduplicated first heading's anchor
            if kind == "subtitle":
                banner.paragraph_format.space_after = Pt(18)
                _border(banner._p, "bottom", theme.accent, OxmlElement, qn, size=12)
        elif kind == "callout":
            tone, label, items = value
            ink, fill = CALLOUT_TONES[tone]
            box = doc.add_table(rows=1, cols=1)
            cell = box.cell(0, 0)
            properties = cell._tc.get_or_add_tcPr()
            borders = OxmlElement("w:tcBorders")
            for edge in ("top", "left", "bottom", "right"):
                line = OxmlElement(f"w:{edge}")
                line.set(qn("w:val"), "single" if edge == "left" else "nil")
                if edge == "left":
                    line.set(qn("w:sz"), "24")
                    line.set(qn("w:color"), ink[1:])
                borders.append(line)
            properties.append(borders)  # tcBorders precedes shd in tcPr
            shade = OxmlElement("w:shd")
            shade.set(qn("w:val"), "clear")
            shade.set(qn("w:fill"), fill[1:])
            properties.append(shade)
            heading_run = cell.paragraphs[0].add_run(label)
            heading_run.bold = True
            heading_run.font.color.rgb = RGBColor.from_string(ink[1:])
            for item in items:
                bullet = cell.add_paragraph("• ")
                bullet.paragraph_format.space_after = Pt(2)
                _docx_runs(bullet, item)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "signature":
            signed = doc.add_paragraph()
            signed.paragraph_format.space_before = Pt(18)
            signed.paragraph_format.keep_together = True
            signed_run = signed.add_run(value)
            signed_run.italic = True
            signed_run.font.color.rgb = secondary
            _border(signed._p, "top", theme.accent, OxmlElement, qn)
        elif kind == "item":
            paragraph = doc.add_paragraph(style=(
                "List Paragraph" if not value.label
                else "List Number" if value.ordered else "List Bullet"
            ))
            paragraph.paragraph_format.space_after = Pt(3)
            if value.label:
                if value.list_id not in instances:
                    instance = numbering.add_num(_DOCX_LIST_ABSTRACT[value.ordered])
                    if value.ordered:
                        override = instance.add_lvlOverride(value.depth)
                        override.add_startOverride(1 if value.number is None else value.number)
                    instances[value.list_id] = instance.numId
                num_pr = paragraph._p.get_or_add_pPr().get_or_add_numPr()
                num_pr.get_or_add_ilvl().val = value.depth
                num_pr.get_or_add_numId().val = instances[value.list_id]
            else:
                paragraph.paragraph_format.left_indent = Cm(
                    _DOCX_LIST_INDENT * (value.depth + 1) / 567,
                )
            _docx_runs(paragraph, value.text)
        elif is_heading(kind):
            heading_paragraph = doc.add_paragraph(style=f"Heading {int(kind[1:])}")
            _docx_runs(heading_paragraph, value, inherit=True)
            if page_break_before:
                heading_paragraph.paragraph_format.page_break_before = True
                page_break_before = False
            bookmark(heading_paragraph)
        elif kind == "table":
            table = doc.add_table(rows=0, cols=max(len(r) for r in value))
            table.style = "Light Shading Accent 1"
            for index, row in enumerate(value):
                table_row = table.add_row()
                cells = table_row.cells
                if index == 0 and len(value) > 1:
                    # Repeated on each page, as in the PDF and the ODT.
                    table_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                for i, cell in enumerate(row):
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:fill"), theme.secondary[1:] if index == 0 else (
                        "F1F4F7" if index % 2 == 0 else "FFFFFF"
                    ))
                    cells[i]._tc.get_or_add_tcPr().append(shade)
                    target = cells[i].paragraphs[0]
                    state = state_color(plain(cell)) if index else None
                    if index == 0 or state:
                        # Header and state cells keep their marks and links (G03-1b).
                        _docx_runs(
                            target, cell, inherit=True, bold=True, size=19,
                            color="FFFFFF" if index == 0 else state[1:],  # type: ignore[index]
                        )
                    else:
                        _docx_runs(target, cell)
        elif kind == "reference":
            run = doc.add_paragraph().add_run(value)
            run.italic = True
            run.font.size = Pt(8)
        elif kind == "code":
            code = value if isinstance(value, Code) else Code(value)
            indent = Cm(_DOCX_LIST_INDENT * code.depth / 567) if code.depth else None
            if code.language:
                label = doc.add_paragraph(style="No Spacing")
                label.paragraph_format.keep_with_next = True
                label.paragraph_format.left_indent = indent
                language_run = label.add_run(code.language)
                language_run.font.size = Pt(7.5)
                language_run.font.color.rgb = RGBColor(0x5F, 0x74, 0x80)
            p = doc.add_paragraph(style="No Spacing")
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.left_indent = indent
            run = p.add_run(code.text)
            run.font.name, run.font.size = "DejaVu Sans Mono", Pt(8)
        elif kind in {"numbered-group", "bullet-group"}:
            for index, item in enumerate(value, 1):
                prefix = f"{index}. " if kind == "numbered-group" else "• "
                doc.add_paragraph(prefix + item)
        elif kind == "quote":
            _docx_runs(doc.add_paragraph(style="Quote"), value)
        else:
            _docx_runs(doc.add_paragraph(), value)
    buffer = io.BytesIO()
    doc.save(buffer)
    # ZIP metadata must be stable: reviewed bytes must equal the collected export.
    out = io.BytesIO()
    with (
        zipfile.ZipFile(buffer) as original,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for name in sorted(original.namelist()):
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(entry, original.read(name))
    return out.getvalue()


class _TooManyPages(Exception):
    """Internal stop signal of the PDF page callback; never shown to a user."""


def _pdf(
    parts: list[tuple[str, Any]], theme: DocumentTheme,
    *, locate: Callable[[str], str | None] | None = None, max_pages: int = RENDER_PDF_PAGES,
) -> bytes:
    """PDF in as many layout passes as the table of contents needs (bounded)."""
    from clawfedora.document_model import dest_name, headings, outline_levels
    from clawfedora.document_pdf import require_glyphs

    # Packaged, hash-checked DejaVu: identical output on every machine, no download.
    document_fonts.register()
    require_glyphs(parts, [
        ("pied de page", theme.footer), ("en-tête", running_header(theme)),
    ], locate=locate)
    found = headings(parts)
    outline = {
        dest_name(anchor): (text, level)
        for (_, text, anchor), level in zip(
            found, outline_levels([level for level, _, _ in found]), strict=True,
        )
    }
    has_toc = any(kind == "toc" for kind, _ in parts)
    pages: dict[str, int] = {}
    for _attempt in range(RENDER_PDF_PASSES):
        landed: dict[str, int] = {}
        data = _pdf_pass(parts, theme, pages, landed, outline, max_pages)
        if not has_toc or landed == pages:
            return data
        pages = landed
    raise RenderRefused(
        PAGINATION,
        f"PDF : la pagination du sommaire ne se stabilise pas en {RENDER_PDF_PASSES} "
        "passes ; réduire les titres très longs ou désactiver le sommaire",
    )


def _pdf_pass(
    parts: list[tuple[str, Any]], theme: DocumentTheme, pages: dict[str, int],
    landed: dict[str, int], outline: dict[str, tuple[str, int]],
    max_pages: int = RENDER_PDF_PAGES,
) -> bytes:
    from reportlab.lib import colors  # type: ignore[import-untyped]
    from reportlab.lib.enums import TA_LEFT  # type: ignore[import-untyped]
    from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]
    from reportlab.lib.styles import ParagraphStyle  # type: ignore[import-untyped]
    from reportlab.lib.units import mm  # type: ignore[import-untyped]
    from reportlab.platypus import (  # type: ignore[import-untyped]
        HRFlowable,
        Image,
        Indenter,
        KeepTogether,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.platypus.doctemplate import LayoutError  # type: ignore[import-untyped]

    from clawfedora.document_model import dest_name
    from clawfedora.document_pdf import (
        LIST_INDENT,
        TOC_TITLES,
        code_block,
        internal_link,
        keep_heading_class,
        link_canvas_class,
        markup,
        toc_flowables,
    )

    sans, bold = document_fonts.SANS, document_fonts.BOLD
    counter = iter(range(1, 1_000_000))

    def next_link() -> int:
        return next(counter)

    heading_color = colors.HexColor(theme.secondary)
    body = ParagraphStyle(
        "body", fontName=sans, fontSize=10, leading=15, spaceAfter=8,
        alignment=TA_LEFT, splitLongWords=True,
    )
    styles = {
        "body": body,
        "h1": ParagraphStyle("h1", fontName=bold, fontSize=17, leading=22, spaceAfter=10,
                             spaceBefore=12, keepWithNext=True, textColor=heading_color),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=14, leading=19, spaceBefore=10,
                             spaceAfter=8, keepWithNext=True, textColor=heading_color),
        "h3": ParagraphStyle("h3", fontName=bold, fontSize=11.5, leading=16, spaceBefore=9,
                             spaceAfter=6, keepWithNext=True, textColor=heading_color),
        "h4": ParagraphStyle("h4", fontName=bold, fontSize=10.5, leading=15, spaceBefore=8,
                             spaceAfter=5, keepWithNext=True, textColor=heading_color),
        "quote": ParagraphStyle("quote", parent=body, leftIndent=10 * mm, spaceBefore=4,
                                spaceAfter=9, textColor=colors.HexColor("#4d6570")),
        "title": ParagraphStyle("title", fontName=bold, fontSize=26, leading=33.8,
                                textColor=colors.HexColor(theme.primary), spaceAfter=10,
                                keepWithNext=True),
        "subtitle": ParagraphStyle("subtitle", fontName=sans, fontSize=12, leading=15.6,
                                   textColor=heading_color, spaceAfter=10, keepWithNext=True),
        "reference": ParagraphStyle("reference", fontName=sans, fontSize=8, leading=10.4,
                                    textColor=heading_color, spaceAfter=10),
        "table_header": ParagraphStyle("table_header", parent=body, fontName=bold,
                                       textColor=colors.white, fontSize=9.5, leading=13,
                                       spaceAfter=0),
        "table_cell": ParagraphStyle("table_cell", parent=body, fontSize=9.5, leading=13,
                                     spaceAfter=0),
        "signature": ParagraphStyle("signature", parent=body, spaceBefore=18,
                                    textColor=heading_color),
        "callout_item": ParagraphStyle("callout_item", parent=body, spaceAfter=2,
                                       leftIndent=10, firstLineIndent=-8),
        "code_language": ParagraphStyle("code_language", fontName=sans, fontSize=7.5,
                                        leading=9, spaceAfter=1, keepWithNext=True,
                                        textColor=colors.HexColor("#5f7480")),
        "toc_title": ParagraphStyle("toc_title", fontName=bold, fontSize=14, leading=19,
                                    spaceBefore=6, spaceAfter=10, textColor=heading_color),
        "toc0": ParagraphStyle("toc0", fontName=bold, fontSize=10, leading=14),
        "toc": ParagraphStyle("toc", fontName=sans, fontSize=9.5, leading=13),
    }
    for level in (5, 6):
        styles[f"h{level}"] = styles["h4"]
    story: list[Any] = []
    pending_anchor: str | None = None
    for position, (kind, value) in enumerate(parts):
        if kind == "print-page-break":
            story.append(PageBreak())
        elif kind == "anchor":
            pending_anchor = value
        elif kind == "toc":
            story.extend(toc_flowables(
                value, pages, styles, next_link,
                TOC_TITLES["en" if theme.language == "en" else "fr"],
            ))
            story.append(Spacer(1, 10))
        elif kind == "rule":
            story.append(HRFlowable(width="100%", thickness=0.6, spaceBefore=4, spaceAfter=10,
                                    color=colors.HexColor(theme.accent)))
        elif kind == "figure":
            width, height = value.dimensions_cm()
            image = Image(io.BytesIO(value.png), width=width * 10 * mm, height=height * 10 * mm)
            image.hAlign = "CENTER"
            caption = Paragraph(escape(value.caption), styles["reference"])
            alt = Paragraph(escape(value.alt), styles["reference"])
            story.append(KeepTogether([image, caption, alt]))
        elif kind == "internal-link":
            label, target = value
            story.append(internal_link(
                f"<u>{escape(label)}</u>", body, f"{dest_name(target)}~{next_link()}",
            ))
        elif kind in {"title", "subtitle", "reference"}:
            prefix = ""
            if kind == "title" and pending_anchor is not None:
                # A first heading equal to the title is printed once, in the banner,
                # and keeps its anchor there (G03-A01).
                prefix, pending_anchor = f'<a name="{dest_name(pending_anchor)}"/>', None
            story.append(Paragraph(prefix + escape(value), styles[kind]))
            if kind == "subtitle":
                rule = Table([[""]], colWidths=[170 * mm], rowHeights=[1])
                rule.setStyle(TableStyle([
                    ("FONTNAME", (0, 0), (-1, -1), sans),
                    ("LINEBELOW", (0, 0), (-1, -1), 1.2, colors.HexColor(theme.accent)),
                ]))
                story.extend([rule, Spacer(1, 12)])
        elif kind == "callout":
            tone, label, items = value
            ink, fill = CALLOUT_TONES[tone]
            heading = ParagraphStyle(
                "callout_head", parent=body, fontName=bold,
                textColor=colors.HexColor(ink), spaceAfter=3,
            )
            rows = [[Paragraph(escape(label), heading)]] + [
                [Paragraph("• " + markup(item, next_link), styles["callout_item"])]
                for item in items
            ]
            box = Table(rows, colWidths=[170 * mm])
            box.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), sans),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(fill)),
                ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(ink)),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 6),
            ]))
            story.extend([KeepTogether([box]), Spacer(1, 8)])
        elif kind == "signature":
            story.append(Paragraph("<i>" + escape(value) + "</i>", styles["signature"]))
        elif kind == "item":
            indent = LIST_INDENT * (value.depth + 1)
            following = parts[position + 1] if position + 1 < len(parts) else ("", None)
            last = following[0] != "item" and not (
                isinstance(following[1], Code) and following[1].depth > 0
            )
            style = ParagraphStyle(
                f"item{value.depth}", parent=body, leftIndent=indent,
                bulletIndent=indent - LIST_INDENT, bulletFontName=sans,
                spaceAfter=8 if last else 3,
            )
            story.append(Paragraph(
                markup(value.text, next_link) or "&nbsp;", style,
                bulletText=value.label or None,
            ))
        elif kind == "table":
            columns = max(len(r) for r in value)

            def cell_markup(text: Any, header: bool) -> str:
                state = None if header else state_color(plain(text))
                if state:
                    inner = markup(text, next_link, inherit=True)
                    return f'<font color="{state}"><b>{inner}</b></font>'
                return markup(text, next_link, inherit=header)

            cells = [
                [
                    Paragraph(cell_markup(c, index == 0),
                              styles["table_header" if index == 0 else "table_cell"])
                    for c in row
                ]
                for index, row in enumerate(value)
            ]
            width = 165 * mm / columns
            # A header repeated on every page must leave room for the body: a header
            # taller than a third of the frame is printed once (no text is dropped).
            header_height = max(
                cell.wrap(width - 12, 10_000)[1] + 6 for cell in cells[0]
            ) if cells else 0
            table = Table(
                cells,
                colWidths=[width] * columns,
                repeatRows=1 if len(cells) > 1 and header_height < MAX_REPEATED_HEADER else 0,
                # A row taller than a page is split between pages instead of failing.
                splitInRow=1,
            )
            table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), sans),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(theme.secondary)),
                *[
                    ("BACKGROUND", (0, row), (-1, row), colors.HexColor("#F1F4F7"))
                    for row in range(2, len(cells), 2)
                ],
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
            ]))
            story.extend([table, Spacer(1, 8)])
        elif kind == "code":
            code = value if isinstance(value, Code) else Code(value)
            indent = LIST_INDENT * code.depth
            if indent:
                story.append(Indenter(left=indent))
            if code.language:
                story.append(Paragraph(escape(code.language), styles["code_language"]))
            # Folded for print only, with a drawn mark; the source keeps exact lines.
            story.append(code_block(code.text))
            if indent:
                story.append(Indenter(left=-indent))
        elif kind in {"numbered-group", "bullet-group"}:
            for index, item in enumerate(value, 1):
                prefix = f"{index}. " if kind == "numbered-group" else "• "
                story.append(Paragraph(prefix + escape(item), styles["callout_item"]))
        else:
            style = styles.get(kind) if is_heading(kind) else (
                styles["quote"] if kind == "quote" else body
            )
            prefix = ""
            if pending_anchor is not None:
                prefix = f'<a name="{dest_name(pending_anchor)}"/>'
                pending_anchor = None
            story.append(Paragraph(
                prefix + markup(value, next_link, inherit=is_heading(kind)), style,
            ))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=theme.title,
        author=theme.author,
    )

    doc.keepTogetherClass = keep_heading_class()
    header = running_header(theme)

    def footer(canvas: Any, document: Any) -> None:
        if document.page > max_pages:
            # ReportLab re-creates exceptions raised in page callbacks: stop with a
            # private marker and report the refusal once the build has unwound.
            raise _TooManyPages
        canvas.setFont(sans, 8)
        canvas.setFillColor(colors.HexColor(theme.primary))
        if header and document.page > 1:  # page 1 carries the title banner alone
            canvas.drawRightString(190 * mm, 287 * mm, header)
            canvas.setStrokeColor(colors.HexColor(theme.accent))
            canvas.line(20 * mm, 283 * mm, 190 * mm, 283 * mm)
        canvas.drawString(20 * mm, 12 * mm, theme.footer)
        canvas.drawRightString(190 * mm, 12 * mm, str(document.page))

    try:
        doc.build(story, onFirstPage=footer, onLaterPages=footer,
                  canvasmaker=link_canvas_class(landed, outline, theme.language))
    except _TooManyPages as exc:
        raise RenderRefused(
            PAGINATION,
            f"PDF : {max_pages} pages maximum, limite propre à l'impression ; "
            "découper le document en parties, ou produire le DOCX ou l'ODT, "
            "qui ne sont pas concernés",
        ) from exc
    except LayoutError as exc:
        raise RenderRefused(
            STRUCTURE,
            "PDF : un élément ne tient pas dans une page A4 et ne peut pas être coupé "
            "(par exemple une image ou un encadré trop haut) ; le scinder dans la source",
        ) from exc
    return buffer.getvalue()
