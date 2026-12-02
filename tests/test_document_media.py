from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from PIL import Image
from pypdf import PdfReader

from clawfedora.document_bundle import build_spec_bundle
from clawfedora.document_premium import export_spec

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-document-spec.json"


def sample(root: Path) -> dict[str, Any]:
    image = root / "figure.png"
    Image.new("RGB", (240, 100), "#175A78").save(image)
    spec: dict[str, Any] = json.loads(FIXTURE.read_text())
    spec["sources"].append({
        "id": "figure", "path": "figure.png", "visibility": "public",
        "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    })
    spec["blocks"].insert(0, {
        "id": "cover", "kind": "image", "visibility": "public", "sources": ["figure"],
        "asset": "figure", "caption": "Illustration fictive", "alt": "Rectangle bleu",
        "placement": "cover",
    })
    spec["blocks"].append({
        "id": "back", "kind": "link", "visibility": "public", "sources": [],
        "text": "Retour au début", "target": "intro",
    })
    return spec


@pytest.mark.parametrize("kind", ["docx", "pdf", "odt"])
def test_embedded_media_and_local_navigation(tmp_path: Path, kind: str) -> None:
    raw = json.dumps(sample(tmp_path))
    data = export_spec(raw, kind, media_dir=tmp_path)
    assert export_spec(raw, kind, media_dir=tmp_path) == data
    if kind == "docx":
        doc = Document(io.BytesIO(data))
        assert len(doc.inline_shapes) == 1
        assert doc.inline_shapes[0]._inline.docPr.get("descr") == "Rectangle bleu"
        assert doc.element.xpath(".//w:hyperlink[@w:anchor]")
        assert doc.element.xpath(".//w:bookmarkStart")
        assert any(p.text == "Illustration fictive" for p in doc.paragraphs)
    elif kind == "pdf":
        reader = PdfReader(io.BytesIO(data))
        assert any(page.images for page in reader.pages)
        assert any(page.get("/Annots") for page in reader.pages)
        assert "Illustration fictive" in "".join(p.extract_text() for p in reader.pages)
    else:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("content.xml")
            assert b"Pictures/figure-1.png" in xml
            assert b"Rectangle bleu" in xml and b"#doc_intro" in xml
            assert archive.read("Pictures/figure-1.png").startswith(b"\x89PNG")
            assert b"image/png" in archive.read("META-INF/manifest.xml")


def test_media_requires_explicit_directory_and_matching_hash(tmp_path: Path) -> None:
    raw = json.dumps(sample(tmp_path))
    with pytest.raises(ValueError, match="explicitement"):
        export_spec(raw, "pdf")
    (tmp_path / "figure.png").write_bytes(b"modified")
    with pytest.raises(ValueError, match="empreinte"):
        export_spec(raw, "pdf", media_dir=tmp_path)


def test_refuse_symlink_and_unapproved_link(tmp_path: Path) -> None:
    spec = sample(tmp_path)
    image = tmp_path / "figure.png"
    other = tmp_path / "other.png"
    image.rename(other)
    image.symlink_to(other)
    with pytest.raises(ValueError, match="lié"):
        export_spec(json.dumps(spec), "docx", media_dir=tmp_path)
    spec["blocks"][-1]["target"] = "missing"
    with pytest.raises(ValueError, match="cible"):
        export_spec(json.dumps(spec), "docx", media_dir=tmp_path)


def test_bundle_preserves_original_media(tmp_path: Path) -> None:
    spec = sample(tmp_path)
    source = tmp_path / "source.json"
    source.write_text(json.dumps(spec))
    dest = tmp_path / "out"
    dest.mkdir()
    report = build_spec_bundle(source, dest, "atlas", apply=True, media_dir=tmp_path)
    assert len(report["files"]) == 6
    with zipfile.ZipFile(dest / "atlas.media.zip") as archive:
        assert archive.read("figure.png") == (tmp_path / "figure.png").read_bytes()
    assert report["media_sha256"]["figure.png"] == spec["sources"][-1]["sha256"]
    assert report["source_bytes_verified"] is False


def test_invalid_raster_with_matching_hash_is_refused(tmp_path: Path) -> None:
    spec = sample(tmp_path)
    invalid = b"not a PNG image"
    (tmp_path / "figure.png").write_bytes(invalid)
    spec["sources"][-1]["sha256"] = hashlib.sha256(invalid).hexdigest()
    with pytest.raises(ValueError, match="raster illisible"):
        export_spec(json.dumps(spec), "pdf", media_dir=tmp_path)


def test_private_media_cannot_be_embedded_in_public_document(tmp_path: Path) -> None:
    spec = sample(tmp_path)
    spec["sources"][-1]["visibility"] = "private"
    with pytest.raises(ValueError, match="privée"):
        export_spec(json.dumps(spec), "docx", media_dir=tmp_path)
