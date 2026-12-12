from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from pptx import Presentation

from clawfedora.document_bundle import build_deck_bundle
from clawfedora.presentation_documents import normalize_deck, render_deck

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-deck.json"


def sample() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_editable_pptx_is_deterministic_with_notes_and_layouts() -> None:
    raw = FIXTURE.read_text(encoding="utf-8")
    data = render_deck(raw)
    assert render_deck(raw) == data
    presentation = Presentation(io.BytesIO(data))
    assert len(presentation.slides) == 3
    assert abs(presentation.slide_width / presentation.slide_height - 16 / 9) < 0.001
    for index, slide in enumerate(presentation.slides):
        text = "\n".join(shape.text for shape in slide.shapes if shape.has_text_frame)
        expected = sample()["slides"][index]
        assert expected["title"] in text
        assert expected["notes"] in slide.notes_slide.notes_text_frame.text
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert not any("vbaProject" in name for name in archive.namelist())
        assert not any(
            b'TargetMode="External"' in archive.read(name)
            for name in archive.namelist() if name.endswith(".rels")
        )


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "dense", "wrong-cover", "extra"])
def test_invalid_decks_fail_closed(mutation: str) -> None:
    deck = sample()
    if mutation == "duplicate":
        deck["slides"][2]["blocks"][0] = "goal"
    elif mutation == "missing":
        deck["slides"][1]["blocks"].pop()
    elif mutation == "dense":
        deck["document"]["blocks"][0]["text"] = "Long contenu " * 120
    elif mutation == "wrong-cover":
        deck["slides"][0]["title"] = "Autre titre"
    else:
        deck["publish"] = True
    with pytest.raises(ValueError):
        normalize_deck(json.dumps(deck))


def test_deck_bundle_retains_source_and_hashes(tmp_path: Path) -> None:
    preview = build_deck_bundle(FIXTURE, tmp_path, "atlas")
    assert preview["dry_run"] is True
    assert not list(tmp_path.iterdir())
    result = build_deck_bundle(FIXTURE, tmp_path, "atlas", apply=True)
    assert len(result["files"]) == 3
    assert not result["visual_qualification"] and not result["publication_approved"]
    for name, digest in result["exports"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="existe déjà"):
        build_deck_bundle(FIXTURE, tmp_path, "atlas", apply=True)


def test_explicit_comparison_titles_are_editable_and_bounded() -> None:
    deck = sample()
    deck["slides"][2]["column_titles"] = ["Approche manuelle", "Cible proposée"]
    content = json.dumps(deck)
    assert normalize_deck(content)["slides"][2]["column_titles"] == [
        "Approche manuelle", "Cible proposée",
    ]
    slide = Presentation(io.BytesIO(render_deck(content))).slides[2]
    text = [shape.text for shape in slide.shapes if shape.has_text_frame]
    assert "Approche manuelle" in text and "Cible proposée" in text
    assert render_deck(content) == render_deck(content)
    for titles in (["Unique"], ["Même", "même"], ["x" * 29, "Cible"]):
        deck["slides"][2]["column_titles"] = titles
        with pytest.raises(ValueError):
            normalize_deck(json.dumps(deck))
    deck["slides"][2]["column_titles"] = ["Avant", "Après"]
    deck["slides"][1]["column_titles"] = ["Avant", "Après"]
    with pytest.raises(ValueError):
        normalize_deck(json.dumps(deck))
