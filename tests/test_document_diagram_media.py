from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pypdf import PdfReader

from clawfedora.agent_tools import diagram
from clawfedora.document_bundle import build_deck_bundle, build_spec_bundle

FIXTURES = Path(__file__).resolve().parents[1] / "docs/editorial-demo"


def _sample(root: Path, *, pptx: bool = False) -> dict[str, Any]:
    source: dict[str, Any] = json.loads(
        (FIXTURES / ("atlas-deck.json" if pptx else "atlas-document-spec.json")).read_text()
    )
    document = source["document"] if pptx else source
    generated = diagram({
        "title": "Atelier Atlas", "nodes": ["Interface", "Stockage"], "edges": [[0, 1]],
        "node_types": ["component", "database"], "edge_types": ["application"], "layout": "flow",
    })
    Image.new("RGB", (240, 100), "#175A78").save(root / "atlas.png")
    (root / "atlas.drawio").write_text(generated["drawio"])
    (root / "atlas.svg").write_text(generated["svg"])
    for ext in ("png", "drawio", "svg"):
        asset = root / f"atlas.{ext}"
        document["sources"].append({
            "id": f"atlas-{ext}", "path": asset.name, "visibility": "public",
            "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        })
    document["blocks"].append({
        "id": "graph", "kind": "image", "visibility": "public",
        "sources": ["atlas-png", "atlas-drawio", "atlas-svg"], "asset": "atlas-png",
        "caption": "Schéma de principe", "alt": "Deux composants liés",
        "placement": "inline", "diagram": {"editable": "atlas-drawio", "vector": "atlas-svg"},
    })
    if pptx:
        source["slides"].append({
            "id": "graph", "layout": "image", "title": "Schéma Atlas",
            "blocks": ["graph"], "notes": "Exemple synthétique.",
        })
    return source


@pytest.mark.parametrize("pptx", [False, True])
def test_bundles_archive_verified_pair_and_embed_only_raster(tmp_path: Path, pptx: bool) -> None:
    source = tmp_path / "source.json"
    source.write_text(json.dumps(_sample(tmp_path, pptx=pptx)))
    build = build_deck_bundle if pptx else build_spec_bundle
    receipt = build(source, tmp_path, "atlas", media_dir=tmp_path, apply=True)
    with zipfile.ZipFile(tmp_path / "atlas.media.zip") as originals:
        assert set(originals.namelist()) == {"atlas.drawio", "atlas.svg", "atlas.png"}
        for path in originals.namelist():
            assert originals.read(path) == (tmp_path / path).read_bytes()
            assert hashlib.sha256(originals.read(path)).hexdigest() == receipt["media_sha256"][path]
    if pptx:
        with zipfile.ZipFile(tmp_path / "atlas.pptx") as deck:
            assert any(n.startswith("ppt/media/") and n.endswith(".png") for n in deck.namelist())
            assert not any(n.endswith(".svg") or n.endswith(".drawio") for n in deck.namelist())
    else:
        pdf = PdfReader(io.BytesIO((tmp_path / "atlas.pdf").read_bytes()))
        assert any(page.images for page in pdf.pages)
        assert any("Schéma de principe" in page.extract_text() for page in pdf.pages)
    assert receipt["visual_qualification"] is False


@pytest.mark.parametrize(("extension", "before", "after", "error"), [
    ("svg", "Interface", "Autre", "SVG divergent"),
    ("drawio", "html=0", "html=1", "HTML interdit"),
    ("drawio", 'id="n0"', 'id="n0" link="https://example.invalid"', "non autorisé"),
    ("drawio", "fillColor=#", "fillColor=url(#", "style Draw.io non autorisé"),
])
def test_reject_unsafe_or_divergent_pair_even_with_matching_hash(
    tmp_path: Path, extension: str, before: str, after: str, error: str,
) -> None:
    spec = _sample(tmp_path)
    media = tmp_path / f"atlas.{extension}"
    raw = media.read_text()
    assert before in raw
    media.write_text(raw.replace(before, after, 1))
    decl = next(s for s in spec["sources"] if s["path"] == media.name)
    decl["sha256"] = hashlib.sha256(media.read_bytes()).hexdigest()
    source = tmp_path / "source.json"
    source.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match=error):
        build_spec_bundle(source, tmp_path, "out", media_dir=tmp_path, apply=True)
    assert not list(tmp_path.glob("out.*"))


def test_reject_missing_diagram_reference(tmp_path: Path) -> None:
    spec = _sample(tmp_path)
    spec["blocks"][-1]["sources"].remove("atlas-drawio")
    source = tmp_path / "source.json"
    source.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="références Draw.io"):
        build_spec_bundle(source, tmp_path, "out", media_dir=tmp_path)


def test_refuse_symlink_diagram_even_if_target_matches(tmp_path: Path) -> None:
    spec = _sample(tmp_path)
    media = tmp_path / "atlas.drawio"
    target = tmp_path / "original.drawio"
    media.rename(target)
    media.symlink_to(target)
    source = tmp_path / "source.json"
    source.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="lié"):
        build_spec_bundle(source, tmp_path, "out", media_dir=tmp_path)
