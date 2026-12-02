"""Bounded editable PowerPoint composition from a reviewed documentary source."""

from __future__ import annotations

import io
import json
import textwrap
import zipfile
from datetime import datetime
from importlib import import_module
from typing import Any

from clawfedora.document_spec import _choice, _key, _list, _object, _text, canonical_bytes, normalize
from clawfedora.document_theme import DocumentTheme
from clawfedora.structured_response import parse_response

MAX_DECK_BYTES = 90_000
LAYOUTS = {"cover", "content", "comparison"}


def _rows(block: dict[str, Any]) -> list[str]:
    kind = block["kind"]
    if kind in {"heading", "paragraph"}:
        text: str = block["text"]
        return text.splitlines()
    if kind == "list":
        return [
            (f"{index}. " if block["ordered"] else "• ") + item
            for index, item in enumerate(block["items"], 1)
        ]
    raise ValueError("diapositive : type de bloc non pris en charge en D1")


def _budget(rows: list[str], columns: int) -> None:
    width = 64 if columns == 1 else 28
    lines = sum(max(1, len(textwrap.wrap(row, width))) for row in rows)
    if not rows or len(rows) > 8 or lines > 9:
        raise ValueError("diapositive trop dense : scinder le contenu")


def normalize_deck(content: str) -> dict[str, Any]:
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_DECK_BYTES:
        raise ValueError("présentation : budget source dépassé")
    raw = _object(parse_response(content, {"type": "object"}), {
        "schema_version", "document", "slides",
    })
    if raw["schema_version"] != "1.0.0":
        raise ValueError("présentation : version inconnue")
    spec = normalize(json.dumps(raw["document"], ensure_ascii=False))
    known = {block["id"]: block for block in spec["blocks"]}
    consumed: set[str] = set()
    slide_ids: set[str] = set()
    slides: list[dict[str, Any]] = []
    for index, item in enumerate(_list(raw["slides"], 2, 20)):
        slide = _object(item, {"id", "layout", "title", "blocks", "notes"})
        ident = _key(slide["id"])
        layout = _choice(slide["layout"], LAYOUTS)
        title = _text(slide["title"], 75)
        notes = _text(slide["notes"], 1800, multiline=True)
        refs = [_key(value) for value in _list(slide["blocks"], 0, 6)]
        if ident in slide_ids or len(set(refs)) != len(refs):
            raise ValueError("diapositive ou bloc dupliqué")
        if any(ref not in known or ref in consumed for ref in refs):
            raise ValueError("diapositive : bloc absent ou déjà utilisé")
        if index == 0:
            if layout != "cover" or refs or title != spec["title"]:
                raise ValueError("première diapositive : couverture avec titre du document requis")
        elif layout == "cover":
            raise ValueError("une seule couverture, en première position")
        elif layout == "comparison":
            if len(refs) != 2:
                raise ValueError("comparaison : deux blocs requis")
            for ref in refs:
                _budget(_rows(known[ref]), 2)
        else:
            _budget([row for ref in refs for row in _rows(known[ref])], 1)
        consumed.update(refs)
        slide_ids.add(ident)
        slides.append({
            "id": ident, "layout": layout, "title": title, "blocks": refs, "notes": notes,
        })
    if consumed != set(known):
        raise ValueError("présentation : blocs source non affectés")
    result: dict[str, Any] = {"schema_version": "1.0.0", "document": spec, "slides": slides}
    if len(canonical_bytes(result)) > MAX_DECK_BYTES:
        raise ValueError("présentation normalisée hors limites")
    return result


def _text_box(
    slide: Any, rows: list[str], x: float, y: float, w: float, h: float,
    size: int, color: str, *, bold: bool = False,
) -> None:
    units = import_module("pptx.util")
    rgb = import_module("pptx.dml.color").RGBColor
    box = slide.shapes.add_textbox(*(units.Inches(v) for v in (x, y, w, h)))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = import_module("pptx.enum.text").MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    for index, row in enumerate(rows):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = row
        paragraph.space_after = units.Pt(12 if size >= 20 else 2)
        paragraph.font.name = "DejaVu Sans"
        paragraph.font.size = units.Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = rgb.from_string(color[1:])


def _bar(slide: Any, x: float, y: float, w: float, h: float, color: str) -> None:
    units = import_module("pptx.util")
    shape_type = import_module("pptx.enum.shapes").MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, *(units.Inches(v) for v in (x, y, w, h)))
    shape.fill.solid()
    shape.fill.fore_color.rgb = import_module("pptx.dml.color").RGBColor.from_string(color[1:])
    shape.line.fill.background()


def render_deck(content: str) -> bytes:
    deck = normalize_deck(content)
    spec = deck["document"]
    theme = DocumentTheme.from_spec(spec)
    known = {block["id"]: block for block in spec["blocks"]}
    pptx = import_module("pptx")
    units = import_module("pptx.util")
    rgb = import_module("pptx.dml.color").RGBColor
    presentation = pptx.Presentation()
    presentation.slide_width = units.Inches(13.333)
    presentation.slide_height = units.Inches(7.5)
    presentation.core_properties.title = theme.title
    presentation.core_properties.author = "Atelier IA local"
    presentation.core_properties.created = datetime(2000, 1, 1)
    presentation.core_properties.modified = datetime(2000, 1, 1)
    for index, item in enumerate(deck["slides"], 1):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        cover = item["layout"] == "cover"
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb.from_string(
            theme.primary[1:] if cover else "FFFFFF"
        )
        if cover:
            _bar(slide, 0.65, 1.8, 0.10, 3.1, theme.accent)
            _text_box(slide, [theme.project], 0.95, 1.1, 11.4, 0.5, 17, theme.accent)
            _text_box(slide, [item["title"]], 0.95, 2.0, 11.3, 1.9, 40, "#FFFFFF", bold=True)
            _text_box(
                slide, [spec["identity"]["tagline"]], 0.95, 4.1, 11.3, 1.1, 24, "#FFFFFF",
            )
        else:
            _bar(slide, 0.65, 0.6, 0.09, 0.9, theme.secondary)
            _text_box(slide, [item["title"]], 0.95, 0.6, 11.65, 1.15, 30, theme.primary, bold=True)
            if item["layout"] == "comparison":
                for column, ref in enumerate(item["blocks"]):
                    left = 0.95 + column * 6.05
                    _bar(slide, left, 1.9, 5.55, 0.06, theme.secondary)
                    _text_box(
                        slide, _rows(known[ref]), left, 2.2, 5.55, 4.3, 22, theme.primary,
                    )
            else:
                rows = [row for ref in item["blocks"] for row in _rows(known[ref])]
                _text_box(slide, rows, 0.95, 2.0, 11.5, 4.5, 24, theme.primary)
        footer_color = "#FFFFFF" if cover else theme.secondary
        _text_box(
            slide, [f"{theme.footer}  |  {index:02d}/{len(deck['slides']):02d}"],
            0.95, 7.0, 11.5, 0.35, 10, footer_color,
        )
        refs = sorted({ref for block in item["blocks"] for ref in known[block]["sources"]})
        note = item["notes"]
        if refs:
            label = "Références déclarées" if theme.language == "fr" else "Declared references"
            note += "\n\n" + label + " : " + ", ".join(refs)
        slide.notes_slide.notes_text_frame.text = note
    output = io.BytesIO()
    presentation.save(output)
    stable = io.BytesIO()
    with zipfile.ZipFile(output) as original, zipfile.ZipFile(stable, "w") as archive:
        for name in sorted(original.namelist()):
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, original.read(name))
    return stable.getvalue()
