from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pptx import Presentation

from clawfedora.document_bundle import build_deck_bundle
from clawfedora.presentation_documents import normalize_deck, render_deck

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-deck.json"


def sample() -> dict[str, Any]:
    deck: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for layout in ("table", "chart"):
        deck["document"]["blocks"].append({
            "id": layout, "kind": "table", "visibility": "public", "sources": [],
            "headers": ["Étape", "Durée"],
            "rows": [["Avant", "12"], ["Après", "5.5"]],
        })
        deck["slides"].append({
            "id": layout, "layout": layout, "title": f"Atlas : {layout}",
            "blocks": [layout], "notes": "Valeurs fictives.",
        })
    return deck


def test_native_table_and_chart() -> None:
    raw = json.dumps(sample())
    data = render_deck(raw)
    assert data == render_deck(raw)
    ppt = Presentation(io.BytesIO(data))
    table = next(s.table for s in ppt.slides[3].shapes if s.has_table)
    assert table.cell(2, 1).text == "5.5"
    chart = next(s.chart for s in ppt.slides[4].shapes if s.has_chart)
    assert list(chart.series[0].values) == [12, 5.5]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        embeds = [n for n in archive.namelist() if n.startswith("ppt/embeddings/")]
        assert len(embeds) == 1
        with zipfile.ZipFile(io.BytesIO(archive.read(embeds[0]))) as workbook:
            assert b"<f>" not in workbook.read("xl/worksheets/sheet1.xml")
            assert not any("externalLinks" in name for name in workbook.namelist())


@pytest.mark.parametrize("value", ["=1+1", "NaN", "1e9", "-2", "1x2"])
def test_chart_refuses_nonliteral_values(value: str) -> None:
    deck = sample()
    deck["document"]["blocks"][-1]["rows"][0][1] = value
    with pytest.raises(ValueError, match="nombre"):
        normalize_deck(json.dumps(deck))


@pytest.mark.parametrize("label", ["=1+1", "https://example.com", "@SUM", "www.example.com"])
def test_chart_refuses_formula_or_link_labels(label: str) -> None:
    deck = sample()
    deck["document"]["blocks"][-1]["rows"][0][0] = label
    with pytest.raises(ValueError, match="libellé"):
        normalize_deck(json.dumps(deck))


def test_image_bundle_preserves_originals(tmp_path: Path) -> None:
    deck = sample()
    asset = tmp_path / "diagram.png"
    Image.new("RGB", (240, 120), "#175A78").save(asset)
    deck["document"]["sources"].append({
        "id": "diagram", "path": asset.name, "visibility": "public",
        "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
    })
    deck["document"]["blocks"].append({
        "id": "visual", "kind": "image", "visibility": "public", "sources": ["diagram"],
        "asset": "diagram", "caption": "Schéma fictif", "alt": "Rectangle bleu",
        "placement": "inline",
    })
    deck["slides"].append({
        "id": "visual", "layout": "image", "title": "Schéma",
        "blocks": ["visual"], "notes": "Illustration seulement.",
    })
    source = tmp_path / "deck.json"
    source.write_text(json.dumps(deck))
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(ValueError, match="explicitement"):
        render_deck(source.read_text())
    report = build_deck_bundle(source, dest, "atlas", apply=True, media_dir=tmp_path)
    assert len(report["files"]) == 4
    ppt = Presentation(dest / "atlas.pptx")
    assert any(
        shape._element.xpath(".//p:cNvPr[@descr='Rectangle bleu']")
        for shape in ppt.slides[-1].shapes
    )
    with zipfile.ZipFile(dest / "atlas.media.zip") as archive:
        assert archive.read(asset.name) == asset.read_bytes()
