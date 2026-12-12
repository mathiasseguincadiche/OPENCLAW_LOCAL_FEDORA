from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from defusedxml.ElementTree import fromstring

from clawfedora.document_bundle import build_workbook_bundle, main
from clawfedora.spreadsheet_documents import (
    normalize_workbook,
    render_validated_workbook,
    verify_generated_formulas,
)

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-workbook.json"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _source() -> dict[str, Any]:
    value: dict[str, Any] = json.loads(FIXTURE.read_text())
    return value


def test_native_workbook_structure_and_aggregation() -> None:
    document = _source()
    document["sheets"][0]["summary"] += [
        {"column": 2, "operation": "min"}, {"column": 2, "operation": "max"},
    ]
    spec = normalize_workbook(json.dumps(document))
    data, receipt = render_validated_workbook(spec)
    assert receipt["sheets"] == 2
    assert receipt["formulas_verified"] == 4
    assert receipt["office_recalculation"] is False
    assert data == render_validated_workbook(spec)[0]
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        wb = fromstring(book.read("xl/workbook.xml"))
        assert [x.attrib["name"] for x in wb.findall("s:sheets/s:sheet", NS)] == [
            "Recette", "Inventaire",
        ]
        sheet = fromstring(book.read("xl/worksheets/sheet1.xml"))
        cells = {el.attrib["r"]: el for el in sheet.findall(".//s:sheetData/s:row/s:c", NS)}
        assert [cells[f"B{i}"].findtext("s:f", "", NS) for i in range(9, 13)] == [
            "SUM(B5:B7)", "AVERAGE(B5:B7)", "MIN(B5:B7)", "MAX(B5:B7)",
        ]
        assert [float(cells[f"B{i}"].findtext("s:v", "", NS)) for i in range(9, 13)] == (
            pytest.approx([36.75, 12.25, 8.25, 16.0])
        )
        assert fromstring(book.read("xl/tables/table1.xml")).attrib["ref"] == "A4:C7"
        assert sheet.find(".//s:pane", NS) is not None
        assert {"xl/charts/chart1.xml", "xl/tables/table2.xml"} <= set(book.namelist())


def test_untrusted_text_stays_literal_including_chart_caption() -> None:
    spec = _source()
    block = spec["document"]["blocks"][0]
    block["headers"][1] = "[outside.xlsx]Sheet1!A1"
    block["rows"][0][0] = "=1+1"
    block["rows"][0][2] = "https://example.invalid"
    data, receipt = render_validated_workbook(normalize_workbook(json.dumps(spec)))
    assert receipt["formulas_verified"] == 2
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        assert b"=1+1" in book.read("xl/sharedStrings.xml")
        assert b"https://example.invalid" in book.read("xl/sharedStrings.xml")
        assert b"hyperlink" not in book.read("xl/worksheets/sheet1.xml")
        assert not any("externalLink" in name for name in book.namelist())
        chart = book.read("xl/charts/chart1.xml")
        assert b"<c:f>[outside.xlsx]" not in chart
        assert b"$B$4</c:f>" in chart


@pytest.mark.parametrize(("field", "value"), [
    ("name", "[externe]"), ("name", "Inventaire"), ("table", "unknown"),
    ("numeric", [1]), ("numeric", [2, 2]), ("numeric", [True]),
    ("summary", [{"column": 2, "operation": "execute"}]),
    ("summary", [{"column": 1, "operation": "sum"}]),
    ("chart", {"categories": 2, "values": 2}),
])
def test_invalid_workbook_source_refused(field: str, value: object) -> None:
    spec = _source()
    spec["sheets"][0][field] = value
    with pytest.raises(ValueError):
        normalize_workbook(json.dumps(spec))


def test_invalid_structure_and_budget_refused() -> None:
    spec = _source()
    spec["sheets"].pop()
    with pytest.raises(ValueError, match="affecté"):
        normalize_workbook(json.dumps(spec))
    with pytest.raises(ValueError, match="hors limites"):
        normalize_workbook(" " * 90_001)


def test_verification_rejects_tampered_result() -> None:
    data, _receipt = render_validated_workbook(normalize_workbook(FIXTURE.read_text()))
    tampered = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(tampered, "w") as out:
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content = content.replace(b"<v>36.75</v>", b"<v>0</v>")
            out.writestr(name, content)
    checks = [
        {"B9": ("SUM(B5:B7)", "B", 3, "sum"), "B10": ("AVERAGE(B5:B7)", "B", 3, "average")},
        {},
    ]
    with pytest.raises(ValueError, match="incohérent"):
        verify_generated_formulas(tampered.getvalue(), checks)


def test_cli_bundle_dry_run_atomic_write_and_hashes(tmp_path: Path) -> None:
    argv = ["--workbook", str(FIXTURE), "--output-dir", str(tmp_path), "--name", "atlas"]
    assert main(argv) == 0
    assert not list(tmp_path.iterdir())
    assert main([*argv, "--apply"]) == 0
    report = json.loads((tmp_path / "atlas.manifest.json").read_text())
    assert report["publication_approved"] is False
    for name in ("atlas.json", "atlas.xlsx"):
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == report["exports"][name]
    with pytest.raises(ValueError, match="existe déjà"):
        build_workbook_bundle(FIXTURE, tmp_path, "atlas", apply=True)
    with pytest.raises(SystemExit) as result:
        main([*argv, "--pdf"])
    assert result.value.code == 2


def test_summary_labels_have_space_and_wrapping() -> None:
    document = _source()
    document["document"]["blocks"][0]["headers"][1] = "Durée fictive estimée de restauration (min)"
    data, receipt = render_validated_workbook(normalize_workbook(json.dumps(document)))
    assert receipt["formulas_verified"] == 2
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        sheet = fromstring(book.read("xl/worksheets/sheet1.xml"))
        columns = sheet.findall("s:cols/s:col", NS)
        first = next(col for col in columns if col.attrib["min"] == "1")
        assert float(first.attrib["width"]) >= 40
        row = next(r for r in sheet.findall(".//s:row", NS) if r.attrib["r"] == "10")
        assert float(row.attrib["ht"]) >= 30
        label = row.find("s:c[@r='A10']", NS)
        assert label is not None
        styles = fromstring(book.read("xl/styles.xml"))
        formats = styles.findall("s:cellXfs/s:xf", NS)
        alignment = formats[int(label.attrib["s"])].find("s:alignment", NS)
        assert alignment is not None and alignment.attrib["wrapText"] == "1"
