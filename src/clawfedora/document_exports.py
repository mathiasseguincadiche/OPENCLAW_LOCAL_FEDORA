"""CPU-only, deterministic document exports from bounded Markdown, without resource fetches."""

from __future__ import annotations

import hashlib
import io
import textwrap
import zipfile
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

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


def blocks(markdown: str) -> list[tuple[str, Any]]:
    if not isinstance(markdown, str) or not 0 < len(markdown.encode()) <= 60000:
        raise ValueError("source Markdown limitée à 60000 octets")
    tokens = MarkdownIt("commonmark", {"html": False}).enable("table").parse(markdown)
    result: list[tuple[str, Any]] = []
    row: list[str] = []
    table: list[list[str]] = []
    heading, listing, in_table, quoting = "paragraph", 0, False, 0
    for token in tokens:
        if token.type == "heading_open":
            heading = token.tag
        elif token.type == "heading_close":
            heading = "paragraph"
        elif token.type == "blockquote_open":
            quoting += 1
        elif token.type == "blockquote_close":
            quoting -= 1
        elif token.type in {"bullet_list_open", "ordered_list_open"}:
            listing += 1
        elif token.type in {"bullet_list_close", "ordered_list_close"}:
            listing -= 1
        elif token.type == "table_open":
            in_table, table = True, []
        elif token.type == "tr_open":
            row = []
        elif token.type == "tr_close":
            table.append(row)
        elif token.type == "table_close":
            in_table = False
            if len(table) > 100 or any(len(r) > 6 for r in table):
                raise ValueError("table limitée à 100 lignes et 6 colonnes")
            if any(len(c) > 3000 for r in table for c in r):
                raise ValueError("cellule de table limitée à 3000 caractères")
            result.append(("table", table))
        elif token.type == "inline":
            fragments: list[str] = []
            destinations: list[str] = []
            for child in token.children or []:
                if child.type == "link_open":
                    destinations.append(str(child.attrGet("href") or ""))
                elif child.type == "link_close" and destinations:
                    fragments.append(" (" + destinations.pop() + ")")
                elif child.type in {"text", "code_inline", "image"}:
                    fragments.append(child.content)
                elif child.type in {"softbreak", "hardbreak"}:
                    fragments.append("\n")
            text = "".join(fragments)
            if in_table:
                row.append(text)
            else:
                result.append(("list" if listing else "quote" if quoting else heading, text))
        elif token.type in {"fence", "code_block"}:
            result.append(("code", token.content.rstrip()))
    if len(result) > 500:
        raise ValueError("500 blocs maximum par export; découper le document")
    return result


def export(markdown: str, kind: str) -> bytes:
    parts = blocks(markdown)
    if kind == "txt":
        return (
            "\n\n".join(
                "\n".join(" | ".join(row) for row in value) if block == "table" else value
                for block, value in parts
            )
            + "\n"
        ).encode()
    try:
        if kind == "odt":
            from clawfedora.odt_documents import render

            return render(parts)
        if kind == "docx":
            return _docx(parts)
        if kind == "pdf":
            return _pdf(parts)
    except Exception as exc:
        raise ValueError("export hors limites ou moteur indisponible") from exc
    raise ValueError("export pdf/docx/odt/txt requis")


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


def _docx(parts: list[tuple[str, Any]], theme: DocumentTheme | None = None) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    doc.core_properties.created = doc.core_properties.modified = datetime(2000, 1, 1)
    # The author is the project or the declared signatory, never the tool that renders.
    doc.core_properties.author = theme.author if theme else ""
    doc.core_properties.last_modified_by = doc.core_properties.author
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "DejaVu Sans", Pt(10.5)
    normal.paragraph_format.space_after = Pt(7)
    for level, size in ((1, 19), (2, 15), (3, 12), (4, 11)):
        heading = doc.styles[f"Heading {level}"]
        heading.font.name = "DejaVu Sans"
        heading.font.size = Pt(size)
        heading.font.color.rgb = (
            RGBColor.from_string(theme.secondary[1:]) if theme else RGBColor(18, 107, 116)
        )
        heading.paragraph_format.keep_with_next = True
        heading.paragraph_format.space_before = Pt(12)
    section.footer.paragraphs[0].text = "Atelier IA local · Infrastructure & OPS"
    if theme:
        doc.core_properties.title = theme.title
        doc.core_properties.language = theme.language
        section.left_margin = section.right_margin = Cm(2)
        # Page 1 carries the title banner alone; the running header starts on page 2.
        section.different_first_page_header_footer = True
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        header_run = header.add_run(running_header(theme))
        header_run.font.size = Pt(8.5)
        header_run.font.color.rgb = RGBColor.from_string(theme.secondary[1:])
        _border(header._p, "bottom", theme.accent, OxmlElement, qn)
        for footer in (section.footer.paragraphs[0], section.first_page_footer.paragraphs[0]):
            footer.text = theme.footer + "  ·  "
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
            style.paragraph_format.keep_with_next = True
        # The banner keeps a single accent rule, under the subtitle.
        title_properties = doc.styles["Title"].element.pPr
        for rule in title_properties.findall(qn("w:pBdr")) if title_properties is not None else []:
            title_properties.remove(rule)

    bookmark_id = 0
    pending_anchor: str | None = None
    page_break_before = False
    for kind, value in parts:
        if kind == "print-page-break":
            page_break_before = True
        elif kind == "anchor":
            pending_anchor = value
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
            paragraph = doc.add_paragraph()
            link = OxmlElement("w:hyperlink")
            link.set(qn("w:anchor"), "doc_" + hashlib.sha256(target.encode()).hexdigest()[:32])
            run_element = OxmlElement("w:r")
            properties = OxmlElement("w:rPr")
            underline = OxmlElement("w:u")
            underline.set(qn("w:val"), "single")
            properties.append(underline)
            run_element.append(properties)
            text_element = OxmlElement("w:t")
            text_element.text = label
            run_element.append(text_element)
            link.append(run_element)
            paragraph._p.append(link)
        elif kind in {"title", "subtitle"}:
            banner = doc.add_paragraph(value, style=kind.title())
            if theme and kind == "subtitle":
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
                cell.add_paragraph("• " + item).paragraph_format.space_after = Pt(2)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "signature":
            signed = doc.add_paragraph()
            signed.paragraph_format.space_before = Pt(18)
            signed.paragraph_format.keep_together = True
            signed_run = signed.add_run(value)
            signed_run.italic = True
            if theme:
                signed_run.font.color.rgb = RGBColor.from_string(theme.secondary[1:])
                _border(signed._p, "top", theme.accent, OxmlElement, qn)
        elif kind in {"numbered-group", "bullet-group"}:
            style_name = "List Number" if kind == "numbered-group" else "List Bullet"
            numbering: Any = doc.part.numbering_part.element
            style_element: Any = doc.styles[style_name].element
            original = numbering.num_having_numId(style_element.pPr.numPr.numId.val)
            instance = numbering.add_num(original.abstractNumId.val)
            instance.add_lvlOverride(0).add_startOverride(1)
            for item in value:
                paragraph = doc.add_paragraph(item, style=style_name)
                num_pr = paragraph._p.get_or_add_pPr().get_or_add_numPr()
                num_pr.get_or_add_ilvl().val = 0
                num_pr.get_or_add_numId().val = instance.numId
        elif kind.startswith("h") and kind[1:].isdigit():
            heading_paragraph = doc.add_heading(value, min(int(kind[1:]), 6))
            if page_break_before:
                heading_paragraph.paragraph_format.page_break_before = True
                page_break_before = False
            if pending_anchor is not None:
                bookmark_id += 1
                begin = OxmlElement("w:bookmarkStart")
                begin.set(qn("w:id"), str(bookmark_id))
                digest = hashlib.sha256(pending_anchor.encode()).hexdigest()[:32]
                begin.set(qn("w:name"), "doc_" + digest)
                end = OxmlElement("w:bookmarkEnd")
                end.set(qn("w:id"), str(bookmark_id))
                heading_paragraph._p.insert(1, begin)
                heading_paragraph._p.append(end)
                pending_anchor = None
        elif kind == "table":
            table = doc.add_table(rows=0, cols=max(len(r) for r in value))
            table.style = "Light Shading Accent 1"
            for index, row in enumerate(value):
                table_row = table.add_row()
                cells = table_row.cells
                if theme and index == 0:
                    table_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                for i, cell in enumerate(row):
                    cells[i].text = cell
                    if theme:
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), theme.secondary[1:] if index == 0 else (
                            "F1F4F7" if index % 2 == 0 else "FFFFFF"
                        ))
                        cells[i]._tc.get_or_add_tcPr().append(shade)
                        state = state_color(cell) if index else None
                        for run in cells[i].paragraphs[0].runs:
                            run.font.size = Pt(9.5)
                            if index == 0:
                                run.bold = True
                                run.font.color.rgb = RGBColor(255, 255, 255)
                            elif state:
                                run.bold = True
                                run.font.color.rgb = RGBColor.from_string(state[1:])
        elif kind == "reference":
            run = doc.add_paragraph().add_run(value)
            run.italic = True
            run.font.size = Pt(8)
        elif kind == "code":
            p = doc.add_paragraph(style="No Spacing")
            p.paragraph_format.space_after = Pt(8)
            run = p.add_run(value)
            run.font.name, run.font.size = "DejaVu Sans Mono", Pt(8)
        elif kind == "quote":
            doc.add_paragraph(value, style="Quote")
        else:
            doc.add_paragraph(value, style="List Bullet" if kind == "list" else None)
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


def _pdf(parts: list[tuple[str, Any]], theme: DocumentTheme | None = None) -> bytes:
    import reportlab  # type: ignore[import-untyped]
    from reportlab.lib import colors  # type: ignore[import-untyped]
    from reportlab.lib.enums import TA_LEFT  # type: ignore[import-untyped]
    from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]
    from reportlab.lib.styles import ParagraphStyle  # type: ignore[import-untyped]
    from reportlab.lib.units import mm  # type: ignore[import-untyped]
    from reportlab.pdfbase import pdfmetrics  # type: ignore[import-untyped]
    from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-untyped]
    from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]
    from reportlab.platypus import (  # type: ignore[import-untyped]
        Image,
        KeepTogether,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    font_dir = Path(reportlab.__file__).parent / "fonts"
    # Bundled fonts make outputs independent of desktop packages and reproducible in CI.
    for name, file in (("Atelier", "Vera.ttf"), ("AtelierBold", "VeraBd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
    heading_color = theme.secondary if theme else "#126b74"
    styles = {
        "body": ParagraphStyle(
            "body",
            fontName="Atelier",
            fontSize=10,
            leading=15,
            spaceAfter=8,
            alignment=TA_LEFT,
            splitLongWords=True,
        ),
        "heading": ParagraphStyle(
            "heading",
            fontName="AtelierBold",
            fontSize=17,
            leading=22,
            spaceAfter=10,
            spaceBefore=12,
            keepWithNext=True,
            textColor=colors.HexColor(heading_color),
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName="AtelierBold",
            fontSize=14,
            leading=19,
            spaceBefore=10,
            spaceAfter=8,
            keepWithNext=True,
            textColor=colors.HexColor(heading_color),
        ),
        "h3": ParagraphStyle(
            "h3",
            fontName="AtelierBold",
            fontSize=11,
            leading=16,
            spaceBefore=9,
            spaceAfter=6,
            keepWithNext=True,
            textColor=colors.HexColor(heading_color),
        ),
        "quote": ParagraphStyle(
            "quote",
            fontName="Atelier",
            fontSize=10,
            leading=15,
            leftIndent=10 * mm,
            spaceBefore=4,
            spaceAfter=9,
            textColor=colors.HexColor("#4d6570"),
        ),
        "code": ParagraphStyle(
            "code",
            fontName="Atelier",
            fontSize=8,
            leading=11,
            spaceAfter=8,
            backColor=colors.HexColor("#eef3f6"),
        ),
    }
    if theme:
        for name, font, size, color in (
            ("title", "AtelierBold", 26, theme.primary),
            ("subtitle", "Atelier", 12, theme.secondary),
            ("reference", "Atelier", 8, theme.secondary),
        ):
            styles[name] = ParagraphStyle(
                name, fontName=font, fontSize=size, leading=size * 1.3,
                textColor=colors.HexColor(color), spaceAfter=10,
                keepWithNext=name != "reference",
            )
        styles["table_header"] = ParagraphStyle(
            "table_header", parent=styles["body"], fontName="AtelierBold",
            textColor=colors.white, fontSize=9.5, leading=13, spaceAfter=0,
        )
        styles["table_cell"] = ParagraphStyle(
            "table_cell", parent=styles["body"], fontSize=9.5, leading=13, spaceAfter=0,
        )
        styles["group_item"] = ParagraphStyle(
            "group_item", parent=styles["body"], leftIndent=15, firstLineIndent=-12,
        )
        styles["signature"] = ParagraphStyle(
            "signature", parent=styles["body"], fontName="Atelier", spaceBefore=18,
            textColor=colors.HexColor(theme.secondary),
        )
    styles.setdefault("signature", ParagraphStyle(
        "signature", parent=styles["body"], spaceBefore=18,
    ))
    styles["callout_item"] = ParagraphStyle(
        "callout_item", parent=styles["body"], spaceAfter=2, leftIndent=10, firstLineIndent=-8,
    )
    story = []
    pending_anchor = None
    for kind, value in parts:
        if kind == "print-page-break":
            story.append(PageBreak())
        elif kind == "anchor":
            pending_anchor = value
        elif kind == "figure":
            width, height = value.dimensions_cm()
            image = Image(io.BytesIO(value.png), width=width * 10 * mm, height=height * 10 * mm)
            image.hAlign = "CENTER"
            caption = Paragraph(escape(value.caption), styles["reference"])
            alt = Paragraph(escape(value.alt), styles["reference"])
            story.append(KeepTogether([image, caption, alt]))
        elif kind == "internal-link":
            label, target = value
            markup = f'<link href="#doc_{target}"><u>{escape(label)}</u></link>'
            story.append(Paragraph(markup, styles["body"]))
        elif kind in {"title", "subtitle", "reference"}:
            story.append(Paragraph(escape(value), styles[kind]))
            if theme and kind == "subtitle":
                rule = Table([[""]], colWidths=[170 * mm], rowHeights=[1])
                rule.setStyle(TableStyle([
                    ("LINEBELOW", (0, 0), (-1, -1), 1.2, colors.HexColor(theme.accent)),
                ]))
                story.extend([rule, Spacer(1, 12)])
        elif kind == "callout":
            tone, label, items = value
            ink, fill = CALLOUT_TONES[tone]
            heading = ParagraphStyle(
                "callout_head", parent=styles["body"], fontName="AtelierBold",
                textColor=colors.HexColor(ink), spaceAfter=3,
            )
            rows = [[Paragraph(escape(label), heading)]] + [
                [Paragraph("• " + escape(item), styles["callout_item"])] for item in items
            ]
            box = Table(rows, colWidths=[170 * mm])
            box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(fill)),
                ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(ink)),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 6),
            ]))
            story.extend([KeepTogether([box]), Spacer(1, 8)])
        elif kind == "signature":
            story.append(Paragraph("<i>" + escape(value) + "</i>", styles["signature"]))
        elif kind in {"numbered-group", "bullet-group"}:
            for index, item in enumerate(value, 1):
                prefix = f"{index}. " if kind == "numbered-group" else "• "
                story.append(Paragraph(prefix + escape(item), styles["group_item"]))
        elif kind == "table":
            columns = max(len(r) for r in value)
            def cell_markup(text: str, header: bool) -> str:
                state = None if header else state_color(text)
                if state:
                    return f'<font color="{state}"><b>{escape(text)}</b></font>'
                return escape(text)

            table = Table(
                [
                    [
                        Paragraph(cell_markup(c, index == 0), styles[
                            ("table_header" if index == 0 else "table_cell") if theme else "body"
                        ])
                        for c in row
                    ]
                    for index, row in enumerate(value)
                ],
                colWidths=[(165 if theme else 170) * mm / columns] * columns,
                repeatRows=1,
                splitInRow=1 if theme else 0,
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(
                            theme.secondary if theme else "#eaf5f3"
                        )),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])
        elif kind == "code":
            # Wrap for print only; the Markdown source keeps exact executable lines.
            for line in value.splitlines() or [""]:
                for wrapped in textwrap.wrap(
                    line, 88, replace_whitespace=False, drop_whitespace=False
                ) or [""]:
                    story.append(
                        Paragraph(escape(wrapped).replace(" ", "&#160;") or "&#160;", styles["code"])
                    )
        else:
            style = (
                styles["heading"] if kind == "h1"
                else styles["h2"] if kind == "h2"
                else styles["h3"] if kind in {"h3", "h4", "h5", "h6"}
                else styles["quote"] if kind == "quote"
                else styles["body"]
            )
            prefix = ""
            if pending_anchor is not None:
                prefix = f'<a name="doc_{pending_anchor}"/>'
                pending_anchor = None
            story.append(Paragraph(
                prefix + ("• " if kind == "list" else "") + escape(value).replace("\n", "<br/>"),
                style,
            ))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=theme.title if theme else "Atelier IA local",
        author=theme.author if theme else "",
    )

    def footer(canvas: Any, document: Any) -> None:
        if document.page > 80:
            raise ValueError("80 pages maximum; découper le document")
        canvas.setFont("Atelier", 8)
        if theme:
            canvas.setFillColor(colors.HexColor(theme.primary))
            if document.page > 1:  # page 1 carries the title banner alone
                canvas.drawRightString(190 * mm, 287 * mm, running_header(theme))
                canvas.setStrokeColor(colors.HexColor(theme.accent))
                canvas.line(20 * mm, 283 * mm, 190 * mm, 283 * mm)
            canvas.drawString(20 * mm, 12 * mm, theme.footer)
        else:
            canvas.drawString(20 * mm, 12 * mm, "Atelier IA local · Infrastructure & OPS")
        canvas.drawRightString(190 * mm, 12 * mm, str(document.page))

    def stable_canvas(*args: Any, **kwargs: Any) -> Any:
        kwargs["invariant"] = 1
        return Canvas(*args, **kwargs)

    doc.build(story, onFirstPage=footer, onLaterPages=footer, canvasmaker=stable_canvas)
    return buffer.getvalue()
