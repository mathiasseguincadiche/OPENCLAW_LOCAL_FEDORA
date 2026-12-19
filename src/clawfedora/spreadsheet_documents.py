"""Generate bounded, editable workbooks from the reviewed Atlas document contract."""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime
from decimal import Decimal
from importlib import import_module
from typing import Any

from defusedxml.ElementTree import fromstring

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

MAX_SHEET_BYTES = 90_000
_HEADER_ROW = 3
_OPS = {"sum": "SUM", "average": "AVERAGE", "min": "MIN", "max": "MAX"}
_NAME = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9 _-]{0,30}")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,4})?")
_X = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _column(value: object, width: int) -> int:
    if type(value) is not int or not 1 <= value <= width:
        raise ValueError("classeur : indice de colonne hors limites")
    return value - 1


def normalize_workbook(content: str) -> dict[str, Any]:
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_SHEET_BYTES:
        raise ValueError("classeur : source hors limites")
    raw = _object(parse_response(content, {"type": "object"}), {
        "schema_version", "document", "sheets",
    })
    if raw["schema_version"] != "1.0.0":
        raise ValueError("classeur : version inconnue")
    spec = normalize(json.dumps(raw["document"], ensure_ascii=False))
    require_v10_features(spec, "XLSX")
    known = {block["id"]: block for block in spec["blocks"]}
    consumed: set[str] = set()
    names: set[str] = set()
    sheets: list[dict[str, Any]] = []
    for item in _list(raw["sheets"], 1, 8):
        sheet = _object(item, {"name", "table", "numeric", "summary", "chart"})
        name = _text(sheet["name"], 31)
        if (
            _NAME.fullmatch(name) is None or name != name.strip()
            or name.casefold() in names | {"history", "historique"}
        ):
            raise ValueError("classeur : nom de feuille invalide ou dupliqué")
        ref = _key(sheet["table"])
        if ref not in known or ref in consumed or known[ref]["kind"] != "table":
            raise ValueError("classeur : tableau absent, dupliqué ou non pris en charge")
        headers, rows = known[ref]["headers"], known[ref]["rows"]
        if (
            len({header.strip().casefold() for header in headers}) != len(headers)
            or any(len(h) > 48 or h != h.strip() for h in headers)
            or any(len(cell) > 200 for row in rows for cell in row)
        ):
            raise ValueError("classeur : en-têtes ou cellules hors limites")
        numeric = [_column(value, len(headers)) for value in _list(sheet["numeric"], 0, 6)]
        if len(set(numeric)) != len(numeric) or any(
            _NUMBER.fullmatch(row[column]) is None for column in numeric for row in rows
        ):
            raise ValueError("classeur : colonnes numériques invalides")
        summary: list[dict[str, Any]] = []
        used: set[tuple[int, str]] = set()
        for value in _list(sheet["summary"], 0, 12):
            entry = _object(value, {"column", "operation"})
            col = _column(entry["column"], len(headers))
            op = _choice(entry["operation"], set(_OPS))
            if col not in numeric or (col, op) in used:
                raise ValueError("classeur : agrégat non numérique ou dupliqué")
            used.add((col, op))
            summary.append({"column": col + 1, "operation": op})
        chart = None
        if sheet["chart"] is not None:
            options = _object(sheet["chart"], {"categories", "values"})
            categories = _column(options["categories"], len(headers))
            values = _column(options["values"], len(headers))
            labels = [row[categories] for row in rows]
            if (
                categories in numeric or values not in numeric or not 2 <= len(rows) <= 24
                or len(set(labels)) != len(labels) or any(len(label) > 32 for label in labels)
            ):
                raise ValueError("classeur : catégories ou valeurs de graphique invalides")
            chart = {"categories": categories + 1, "values": values + 1}
        sheets.append({
            "name": name, "table": ref, "numeric": sorted(col + 1 for col in numeric),
            "summary": summary, "chart": chart,
        })
        names.add(name.casefold())
        consumed.add(ref)
    if consumed != set(known):
        raise ValueError("classeur : chaque bloc source doit être un tableau affecté une fois")
    result: dict[str, Any] = {"schema_version": "1.0.0", "document": spec, "sheets": sheets}
    if len(canonical_bytes(result)) > MAX_SHEET_BYTES:
        raise ValueError("classeur : source normalisée hors limites")
    return result


def _aggregate(values: list[Decimal], operation: str) -> Decimal:
    if operation == "sum":
        return sum(values, Decimal(0))
    if operation == "average":
        return sum(values, Decimal(0)) / len(values)
    if operation == "min":
        return min(values)
    return max(values)


def verify_generated_formulas(
    payload: bytes, checks: list[dict[str, tuple[str, str, int, str]]],
) -> int:
    """Check formulas and cached results against the actual serialized cell values."""
    verified = 0
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for index, expected in enumerate(checks, 1):
            root = fromstring(archive.read(f"xl/worksheets/sheet{index}.xml"))
            cells = {c.attrib["r"]: c for c in root.findall(".//s:sheetData/s:row/s:c", _X)}
            formulas = {
                ref: f.text for ref, node in cells.items()
                if (f := node.find("s:f", _X)) is not None
            }
            if formulas != {ref: values[0] for ref, values in expected.items()}:
                raise ValueError("classeur : formule exportée inattendue")
            for ref, (_, letter, count, op) in expected.items():
                values = [
                    Decimal(cells[f"{letter}{row}"].findtext("s:v", "", _X))
                    for row in range(_HEADER_ROW + 2, _HEADER_ROW + 2 + count)
                ]
                written = Decimal(cells[ref].findtext("s:v", "", _X))
                computed = _aggregate(values, op)
                tolerance = max(Decimal("1e-12"), abs(computed) * Decimal("1e-14"))
                if not written.is_finite() or abs(written - computed) > tolerance:
                    raise ValueError("classeur : résultat d'agrégat incohérent")
                verified += 1
    return verified


def render_validated_workbook(spec: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    xlsx = import_module("xlsxwriter")
    theme = DocumentTheme.from_spec(spec["document"])
    data = io.BytesIO()
    book = xlsx.Workbook(data, {
        "in_memory": True, "strings_to_formulas": False, "strings_to_urls": False,
        "strings_to_numbers": False,
    })
    book.set_properties({"title": theme.title, "author": theme.project,
                         "created": datetime(2000, 1, 1)})
    title = book.add_format({"bold": True, "font_size": 16, "font_color": theme.primary})
    scope = book.add_format({"font_color": theme.secondary, "italic": True})
    summary_label = book.add_format({
        "font_color": theme.secondary, "italic": True, "text_wrap": True,
        "valign": "vcenter",
    })
    header = book.add_format({"bg_color": theme.secondary, "font_color": "#FFFFFF", "bold": True})
    number = book.add_format({"num_format": "0.####"})
    checks: list[dict[str, tuple[str, str, int, str]]] = []
    blocks = {block["id"]: block for block in spec["document"]["blocks"]}
    for index, sheet in enumerate(spec["sheets"], 1):
        ws = book.add_worksheet(sheet["name"])
        ws.set_tab_color(theme.accent)
        ws.hide_gridlines(2)
        ws.freeze_panes(_HEADER_ROW + 1, 0)
        ws.set_footer("&L" + theme.footer.replace("&", "&&"))
        ws.write_string(0, 0, theme.title, title)
        ws.write_string(1, 0, theme.footer, scope)
        headers, rows = blocks[sheet["table"]]["headers"], blocks[sheet["table"]]["rows"]
        width = len(headers)
        last_data_row = _HEADER_ROW + len(rows)
        table_status = ws.add_table(_HEADER_ROW, 0, last_data_row, width - 1, {
            "name": f"AtlasTable{index}", "style": "Table Style Medium 2",
            "columns": [{"header": h, "header_format": header} for h in headers],
        })
        if table_status != 0:
            raise ValueError("classeur : création du tableau impossible")
        summary_labels = [
            f"{_OPS[item['operation']]} · {headers[item['column'] - 1]}"
            for item in sheet["summary"]
        ]
        for col, value in enumerate(headers):
            content_width = max(len(value), max(len(row[col]) for row in rows))
            if col == 0 and summary_labels:
                content_width = max(content_width, max(map(len, summary_labels)))
            ws.set_column(col, col, min(48, max(16, 4 + content_width)))
        numeric = {column - 1 for column in sheet["numeric"]}
        for row_idx, row in enumerate(rows, _HEADER_ROW + 1):
            for col, cell in enumerate(row):
                if col in numeric:
                    ws.write_number(row_idx, col, float(cell), number)
                else:
                    ws.write_string(row_idx, col, cell)
        sheet_checks: dict[str, tuple[str, str, int, str]] = {}
        for row_idx, item in enumerate(sheet["summary"], last_data_row + 2):
            col, op = item["column"] - 1, item["operation"]
            letter = "ABCDEF"[col]
            span = f"{letter}{_HEADER_ROW + 2}:{letter}{last_data_row + 1}"
            formula = f"{_OPS[op]}({span})"
            value = _aggregate([Decimal(row[col]) for row in rows], op)
            ws.write_string(row_idx, 0, f"{_OPS[op]} · {headers[col]}", summary_label)
            # Keep even the longest permitted header visible in the bounded column.
            ws.set_row(row_idx, 45 if len(f"{_OPS[op]} · {headers[col]}") > 40 else 30)
            ws.write_formula(row_idx, 1, f"={formula}", number, float(value))
            sheet_checks[f"B{row_idx + 1}"] = (formula, letter, len(rows), op)
        checks.append(sheet_checks)
        if sheet["chart"] is not None:
            chart = book.add_chart({"type": "column"})
            cat, val = (sheet["chart"][k] - 1 for k in ("categories", "values"))
            chart.add_series({
                "name": [sheet["name"], _HEADER_ROW, val],
                "categories": [sheet["name"], _HEADER_ROW + 1, cat, last_data_row, cat],
                "values": [sheet["name"], _HEADER_ROW + 1, val, last_data_row, val],
                "fill": {"color": theme.accent},
            })
            chart.set_title({"name": [sheet["name"], _HEADER_ROW, val]})
            chart.set_legend({"none": True})
            ws.insert_chart(_HEADER_ROW, width + 1, chart)
    book.close()
    payload = data.getvalue()
    verified = verify_generated_formulas(payload, checks)
    return payload, {
        "sheets": len(checks), "formulas_verified": verified,
        "verification": "serialized-values-decimal-v1", "office_recalculation": False,
        "engine_version": str(xlsx.__version__),
    }
