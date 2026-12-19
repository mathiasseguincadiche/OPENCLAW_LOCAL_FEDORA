"""Bounded editable PowerPoint composition from a reviewed documentary source."""

from __future__ import annotations

import io
import json
import re
import textwrap
import zipfile
from datetime import datetime
from importlib import import_module
from pathlib import Path
from typing import Any

from clawfedora.document_media import Figure, load_figures
from clawfedora.document_spec import (
    _choice,
    _key,
    _list,
    _object,
    _text,
    canonical_bytes,
    normalize,
    require_v10_features,
)
from clawfedora.document_theme import DocumentTheme
from clawfedora.structured_response import parse_response

MAX_DECK_BYTES = 90_000
LAYOUTS = {"cover", "content", "comparison", "table", "chart", "image"}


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


def _chart_data(block: dict[str, Any]) -> tuple[list[str], list[float]]:
    if block["kind"] != "table" or len(block["headers"]) != 2:
        raise ValueError("graphique : tableau à deux colonnes requis")
    if not 2 <= len(block["rows"]) <= 8:
        raise ValueError("graphique : deux à huit catégories requises")
    labels: list[str] = []
    values: list[float] = []
    for label, raw in block["rows"]:
        # XlsxWriter must not infer formulas or hyperlinks in the embedded workbook.
        if (
            len(label) > 24 or label.lstrip().startswith(("=", "+", "-", "@"))
            or ":" in label or "/" in label or "www." in label.lower()
        ):
            raise ValueError("graphique : libellé littéral court requis")
        if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,4})?", raw):
            raise ValueError("graphique : nombre décimal positif ou nul requis")
        labels.append(label)
        values.append(float(raw))
    if len(set(labels)) != len(labels) or not any(values):
        raise ValueError("graphique : catégories uniques et au moins une valeur positive requises")
    series: str = block["headers"][1]
    if (
        len(series) > 40 or series.lstrip().startswith(("=", "+", "-", "@"))
        or ":" in series or "/" in series or "www." in series.lower()
    ):
        raise ValueError("graphique : nom de série littéral requis")
    return labels, values


def _visual_budget(layout: str, refs: list[str], known: dict[str, Any]) -> None:
    if len(refs) != 1:
        raise ValueError("composition visuelle : un seul bloc requis")
    block = known[refs[0]]
    if layout == "chart":
        _chart_data(block)
    elif layout == "image":
        if block["kind"] != "image" or block["placement"] != "inline":
            raise ValueError("diapositive image : média inline requis")
    elif (
        block["kind"] != "table" or len(block["headers"]) > 4
        or len(block["rows"]) > 6
        or any(len(cell) > 40 for row in [block["headers"], *block["rows"]] for cell in row)
    ):
        raise ValueError("tableau : quatre colonnes, six lignes et cellules courtes au maximum")


def normalize_deck(content: str) -> dict[str, Any]:
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_DECK_BYTES:
        raise ValueError("présentation : budget source dépassé")
    raw = _object(parse_response(content, {"type": "object"}), {
        "schema_version", "document", "slides",
    })
    if raw["schema_version"] != "1.0.0":
        raise ValueError("présentation : version inconnue")
    spec = normalize(json.dumps(raw["document"], ensure_ascii=False))
    require_v10_features(spec, "PPTX")
    known = {block["id"]: block for block in spec["blocks"]}
    consumed: set[str] = set()
    slide_ids: set[str] = set()
    slides: list[dict[str, Any]] = []
    for index, item in enumerate(_list(raw["slides"], 2, 20)):
        fields = {"id", "layout", "title", "blocks", "notes"}
        slide = _object(item, fields | ({"column_titles"} if
                                       isinstance(item, dict) and "column_titles" in item else set()))
        ident = _key(slide["id"])
        layout = _choice(slide["layout"], LAYOUTS)
        title = _text(slide["title"], 75)
        notes = _text(slide["notes"], 1800, multiline=True)
        refs = [_key(value) for value in _list(slide["blocks"], 0, 6)]
        column_titles: list[str] | None = None
        if "column_titles" in slide:
            if layout != "comparison":
                raise ValueError("titres de colonnes réservés à la comparaison")
            column_titles = [_text(value, 28) for value in _list(slide["column_titles"], 2, 2)]
            if len({title.casefold() for title in column_titles}) != 2:
                raise ValueError("titres de colonnes distincts requis")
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
                rows = _rows(known[ref])
                _budget(rows, 2)
                if column_titles is not None and sum(
                    max(1, len(textwrap.wrap(row, 28))) for row in rows
                ) > 6:
                    raise ValueError("comparaison titrée trop dense")
        elif layout in {"table", "chart", "image"}:
            _visual_budget(layout, refs, known)
        else:
            _budget([row for ref in refs for row in _rows(known[ref])], 1)
        consumed.update(refs)
        slide_ids.add(ident)
        slides.append({
            "id": ident, "layout": layout, "title": title, "blocks": refs, "notes": notes,
            **({"column_titles": column_titles} if column_titles is not None else {}),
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


def _table(slide: Any, block: dict[str, Any], theme: DocumentTheme) -> None:
    units = import_module("pptx.util")
    rgb = import_module("pptx.dml.color").RGBColor
    rows = [block["headers"], *block["rows"]]
    table = slide.shapes.add_table(
        len(rows), len(rows[0]), units.Inches(0.95), units.Inches(2.0),
        units.Inches(11.45), units.Inches(min(4.4, len(rows) * 0.63)),
    ).table
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            cell.text = value
            cell.fill.solid()
            background = theme.secondary if i == 0 else "#F1F4F7" if i % 2 else "#FFFFFF"
            cell.fill.fore_color.rgb = rgb.from_string(background[1:])
            cell.text_frame.word_wrap = True
            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.name = "DejaVu Sans"
                paragraph.font.size = units.Pt(18 if len(row) <= 3 else 15)
                paragraph.font.bold = i == 0
                paragraph.font.color.rgb = rgb.from_string(
                    "FFFFFF" if i == 0 else theme.primary[1:]
                )


def _chart(slide: Any, block: dict[str, Any], theme: DocumentTheme) -> None:
    labels, values = _chart_data(block)
    units = import_module("pptx.util")
    rgb = import_module("pptx.dml.color").RGBColor
    data = import_module("pptx.chart.data").CategoryChartData()
    data.categories = labels
    data.add_series(block["headers"][1], values)
    enums = import_module("pptx.enum.chart")
    chart = slide.shapes.add_chart(
        enums.XL_CHART_TYPE.COLUMN_CLUSTERED, units.Inches(1.0), units.Inches(2.0),
        units.Inches(11.4), units.Inches(4.65), data,
    ).chart
    chart.has_legend = False
    chart.value_axis.minimum_scale = 0
    chart.value_axis.tick_labels.font.size = units.Pt(13)
    chart.category_axis.tick_labels.font.size = units.Pt(13)
    chart.series[0].format.fill.solid()
    chart.series[0].format.fill.fore_color.rgb = rgb.from_string(theme.secondary[1:])
    chart.plots[0].has_data_labels = True
    chart.plots[0].data_labels.font.size = units.Pt(14)


def _figure(slide: Any, figure: Figure, theme: DocumentTheme) -> None:
    units = import_module("pptx.util")
    scale = min(11.0 / figure.width, 3.9 / figure.height)
    width, height = figure.width * scale, figure.height * scale
    picture = slide.shapes.add_picture(
        io.BytesIO(figure.png), units.Inches((13.333 - width) / 2),
        units.Inches(2.0), units.Inches(width), units.Inches(height),
    )
    picture._element.nvPicPr.cNvPr.set("descr", figure.alt)
    _text_box(slide, [figure.caption], 0.95, 6.05, 11.4, 0.65, 14, theme.secondary)


def render_deck(content: str, *, media_dir: Path | None = None) -> bytes:
    deck = normalize_deck(content)
    figures, _originals = load_figures(deck["document"], media_dir)
    return render_validated_deck(deck, figures)


def render_validated_deck(deck: dict[str, Any], figures: dict[str, Figure]) -> bytes:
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
                    if "column_titles" in item:
                        _bar(slide, left, 1.9, 5.55, 4.6, "#F2F5F8")
                        _bar(slide, left, 1.9, 5.55, 0.08, theme.secondary)
                        _text_box(
                            slide, [item["column_titles"][column]], left + 0.22, 2.14,
                            5.11, 0.65, 20, theme.primary, bold=True,
                        )
                        _text_box(
                            slide, _rows(known[ref]), left + 0.22, 2.95,
                            5.11, 3.35, 20, theme.primary,
                        )
                    else:
                        _bar(slide, left, 1.9, 5.55, 0.06, theme.secondary)
                        _text_box(
                            slide, _rows(known[ref]), left, 2.2, 5.55, 4.3, 22, theme.primary,
                        )
            elif item["layout"] == "table":
                _table(slide, known[item["blocks"][0]], theme)
            elif item["layout"] == "chart":
                _chart(slide, known[item["blocks"][0]], theme)
            elif item["layout"] == "image":
                _figure(slide, figures[item["blocks"][0]], theme)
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
    return _stable_package(output.getvalue())


def _stable_package(data: bytes) -> bytes:
    """Normalize our own OOXML packages, including the native chart workbook."""
    stable = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as original, zipfile.ZipFile(stable, "w") as archive:
        for name in sorted(original.namelist()):
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            payload = original.read(name)
            if name.startswith("ppt/embeddings/") and name.endswith(".xlsx"):
                payload = _stable_package(payload)
            elif name == "docProps/core.xml":
                payload = re.sub(
                    rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:(?:created|modified)>)",
                    rb"\g<1>2000-01-01T00:00:00Z\g<2>", payload,
                )
            archive.writestr(entry, payload)
    return stable.getvalue()
