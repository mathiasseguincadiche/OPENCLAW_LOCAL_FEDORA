from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

import pytest
from reportlab.pdfgen import canvas

from clawfedora import presentation_pdf
from clawfedora.document_bundle import build_deck_bundle

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-deck.json"


def pdf(titles: list[str], size: tuple[int, int] = (960, 540)) -> bytes:
    output = io.BytesIO()
    doc = canvas.Canvas(output, pagesize=size)
    for title in titles:
        doc.drawString(40, size[1] - 50, title)
        doc.showPage()
    doc.save()
    return output.getvalue()


def test_pdf_structure_checks_titles_page_count_and_ratio() -> None:
    data = pdf(["Cover", "Content"])
    result = presentation_pdf.inspect_pdf(data, ["Cover", "Content"])
    assert result["pages"] == result["titles_verified"] == 2
    assert result["pdf_sha256"] == hashlib.sha256(data).hexdigest()
    assert result["visual_qualification"] is False
    with pytest.raises(ValueError, match="nombre"):
        presentation_pdf.inspect_pdf(data, ["Cover", "Content", "Extra"])
    with pytest.raises(ValueError, match="titre"):
        presentation_pdf.inspect_pdf(data, ["Cover", "Missing"])
    with pytest.raises(ValueError, match="16:9"):
        presentation_pdf.inspect_pdf(pdf(["Cover", "Content"], (600, 800)), ["Cover", "Content"])


def test_pdf_missing_engine_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(presentation_pdf, "OFFICE", tmp_path / "absent")
    with pytest.raises(ValueError, match="LibreOffice"):
        build_deck_bundle(FIXTURE, tmp_path, "atlas", apply=True, include_pdf=True)
    assert not list(tmp_path.iterdir())


def test_optional_pdf_bundle_hashes_actual_pptx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    deck: dict[str, Any] = json.loads(FIXTURE.read_text())
    titles = [slide["title"] for slide in deck["slides"]]

    def fake_convert(_pptx: bytes) -> tuple[bytes, str]:
        return pdf(titles), "LibreOffice TEST"

    monkeypatch.setattr(presentation_pdf, "_convert", fake_convert)
    result = build_deck_bundle(FIXTURE, tmp_path, "atlas", apply=True, include_pdf=True)
    assert len(result["files"]) == 4
    receipt = result["pdf_conversion"]
    pptx = (tmp_path / "atlas.pptx").read_bytes()
    data = (tmp_path / "atlas.pdf").read_bytes()
    assert receipt["pptx_sha256"] == hashlib.sha256(pptx).hexdigest()
    assert receipt["pdf_sha256"] == hashlib.sha256(data).hexdigest()
    assert receipt["notes_export_requested"] is False
    assert receipt["visual_qualification"] is False
    assert result["visual_qualification"] is False


@pytest.mark.skipif(not presentation_pdf.OFFICE.is_file(), reason="LibreOffice non installé")
def test_native_impress_conversion_when_available(tmp_path: Path) -> None:
    result = build_deck_bundle(FIXTURE, tmp_path, "atlas", apply=True, include_pdf=True)
    assert result["pdf_conversion"]["pages"] == 3
    assert result["pdf_conversion"]["verdict"] == "STRUCTURE_VALID"
    assert result["visual_qualification"] is False
