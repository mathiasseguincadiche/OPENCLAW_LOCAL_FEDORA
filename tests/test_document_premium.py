from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from docx import Document
from pypdf import PdfReader

from clawfedora.document_bundle import build_spec_bundle
from clawfedora.document_premium import PRINT_FORMATS, export_spec
from clawfedora.odt_documents import NS, extract_text

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-document-spec.json"


@pytest.mark.parametrize("kind", sorted(PRINT_FORMATS))
def test_premium_print_outputs_are_real_and_deterministic(kind: str) -> None:
    raw = FIXTURE.read_text(encoding="utf-8")
    data = export_spec(raw, kind)
    assert export_spec(raw, kind) == data
    if kind == "docx":
        doc = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert doc.paragraphs[0].style.name == "Title"
        assert len(doc.tables) == 1
        assert doc.tables[0].cell(1, 1).text == "À tester"
        assert doc.tables[0].rows[0]._tr.xpath("./w:trPr/w:tblHeader")
        numbered = [p for p in doc.paragraphs if p.style.name == "List Number"]
        assert len(numbered) == 2
        assert numbered[0]._p.xpath("./w:pPr/w:numPr/w:numId")
        assert "Atlas" in doc.sections[0].footer.paragraphs[0].text
    elif kind == "pdf":
        reader = PdfReader(io.BytesIO(data))
        assert reader.metadata and reader.metadata.title == "Atlas — Guide de découverte"
        text = "\n".join(page.extract_text() for page in reader.pages)
        assert "1. Préparer" in text
        assert "2. Vérifier" in text
    else:
        text = extract_text(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = ET.fromstring(archive.read("content.xml"))
            styles = ET.fromstring(archive.read("styles.xml"))
            assert xml.find(".//text:list[@text:style-name='Numbered']", NS) is not None
            assert xml.find(".//table:table-header-rows", NS) is not None
            assert styles.find(".//text:page-number", NS) is not None
            assert b"#175A78" in archive.read("styles.xml")
    for fragment in ("Découvrir Atlas", "Exemple fictif", "Préparer", "Vérifier", "docs/adr.md"):
        assert fragment in text
    assert "Sources déclarées (non vérifiées)" in text


def test_bundle_preserves_canonical_source_and_hashes(tmp_path: Path) -> None:
    preview = build_spec_bundle(FIXTURE, tmp_path, "atlas")
    assert preview["dry_run"] is True
    assert not list(tmp_path.iterdir())
    actual = build_spec_bundle(FIXTURE, tmp_path, "atlas", apply=True)
    assert not actual["dry_run"]
    assert not actual["visual_qualification"]
    assert not actual["source_bytes_verified"]
    assert not actual["publication_approved"]
    assert len(actual["files"]) == 5
    manifest = json.loads((tmp_path / "atlas.manifest.json").read_text())
    for name, digest in manifest["exports"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="existe déjà"):
        build_spec_bundle(FIXTURE, tmp_path, "atlas", apply=True)


def test_refuse_unsupported_format_and_invalid_contract() -> None:
    raw = FIXTURE.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="format imprimé"):
        export_spec(raw, "pptx")
    with pytest.raises(ValueError):
        export_spec('{"schema_version": "unknown"}', "pdf")


def test_numbered_lists_restart() -> None:
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    spec["visibility"] = "private"
    second = dict(spec["blocks"][2], id="steps-two", items=["Recommencer"])
    spec["blocks"].append(second)
    raw = json.dumps(spec)
    doc = Document(io.BytesIO(export_spec(raw, "docx")))
    ids = [
        p._p.xpath("./w:pPr/w:numPr/w:numId")[0].get(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val"
        )
        for p in doc.paragraphs if p.style.name == "List Number"
    ]
    assert ids[0] == ids[1] and ids[2] != ids[0]
    assert "PRIVÉ" in doc.sections[0].footer.paragraphs[0].text
    pdf = PdfReader(io.BytesIO(export_spec(raw, "pdf")))
    text = "\n".join(page.extract_text() for page in pdf.pages)
    assert "1. Recommencer" in text and "PRIVÉ" in text
