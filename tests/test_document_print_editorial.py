"""Editorial details of print exports: author, title, header from page 2, callouts, states."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import pytest
from docx import Document
from pypdf import PdfReader

from clawfedora.document_premium import export_spec
from clawfedora.document_spec import normalize
from clawfedora.github_document_render import render_markdown
from clawfedora.notion_document_render import _page
from clawfedora.odt_documents import NS, extract_text

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-document-spec.json"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _spec(**changes: Any) -> dict[str, Any]:
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    spec.update(changes)
    return spec


def _opsdesk() -> str:
    spec = _spec(title="OpsDesk — Dossier technique — Phase 2")
    spec["identity"]["project"] = "OpsDesk"
    spec["blocks"].insert(0, {
        "id": "repeat", "kind": "heading", "level": 1, "visibility": "public",
        "sources": [], "text": "OpsDesk — Dossier technique — Phase 2",
    })
    spec["blocks"].insert(2, {
        "id": "bref", "kind": "callout", "tone": "en_bref", "text": "En bref",
        "items": ["Trois services", "Une base PostgreSQL"], "visibility": "public",
        "sources": [],
    })
    spec["blocks"].insert(3, {
        "id": "stop", "kind": "callout", "tone": "irreversible", "visibility": "public",
        "sources": [], "text": "La restauration écrase la base en place.",
    })
    next(b for b in spec["blocks"] if b["kind"] == "table")["rows"][0][1] = "Vérifié"
    spec["signature"] = {"author": "Équipe OpsDesk", "role": "Exploitation",
                         "date": "2026-12-09"}
    return json.dumps(spec, ensure_ascii=False)


def test_docx_reads_like_a_signed_document_not_a_tool_output() -> None:
    doc = Document(io.BytesIO(export_spec(_opsdesk(), "docx")))
    assert doc.core_properties.author == "Équipe OpsDesk"
    assert doc.core_properties.last_modified_by == "Équipe OpsDesk"
    text = "\n".join(p.text for p in doc.paragraphs)
    assert text.count("OpsDesk — Dossier technique — Phase 2") == 1
    assert "Réf. déclarées" not in text and "Atelier IA local" not in text
    assert "Rédigé par Équipe OpsDesk · Exploitation · 9 décembre 2026" in text
    assert "docs/adr.md" in text  # sources stay listed once, at the end
    section = doc.sections[0]
    assert section.different_first_page_header_footer
    assert not "".join(p.text for p in section.first_page_header.paragraphs).strip()
    assert section.header.paragraphs[0].text == "OpsDesk — Dossier technique — Phase 2"
    assert "OpsDesk · PUBLIC" in section.first_page_footer.paragraphs[0].text


def test_docx_callouts_carry_colour_and_bullets() -> None:
    doc = Document(io.BytesIO(export_spec(_opsdesk(), "docx")))
    boxes = [t for t in doc.tables if len(t.columns) == 1]
    assert [b.cell(0, 0).paragraphs[0].text for b in boxes] == [
        "En bref", "La restauration écrase la base en place.",
    ]
    fills = [b.cell(0, 0)._tc.tcPr.find(W + "shd").get(W + "fill") for b in boxes]
    rules = [b.cell(0, 0)._tc.tcPr.find(f"{W}tcBorders/{W}left").get(W + "color")
             for b in boxes]
    assert fills == ["F0FDF4", "FEF2F2"] and rules == ["15803D", "B91C1C"]
    assert [p.text for p in boxes[0].cell(0, 0).paragraphs[1:]] == [
        "• Trois services", "• Une base PostgreSQL",
    ]


def test_docx_state_words_are_coloured() -> None:
    doc = Document(io.BytesIO(export_spec(_opsdesk(), "docx")))
    status = next(t for t in doc.tables if len(t.columns) > 1)
    run = status.cell(1, 1).paragraphs[0].runs[0]
    assert run.text == "Vérifié" and run.bold and str(run.font.color.rgb) == "15803D"


def test_pdf_has_author_and_header_only_from_page_two() -> None:
    spec = json.loads(_opsdesk())
    spec["blocks"].extend({
        "id": f"filler-{i}", "kind": "paragraph", "visibility": "public", "sources": [],
        "text": "Paragraphe de remplissage pour atteindre une deuxième page. " * 12,
    } for i in range(12))
    reader = PdfReader(io.BytesIO(export_spec(json.dumps(spec), "pdf")))
    assert reader.metadata and reader.metadata.author == "Équipe OpsDesk"
    assert len(reader.pages) >= 2
    first, second = (" ".join(page.extract_text().split()) for page in reader.pages[:2])
    assert first.count("OpsDesk — Dossier technique — Phase 2") == 1
    assert "OpsDesk — Dossier technique — Phase 2" in second
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "En bref" in text and "Rédigé par Équipe OpsDesk" in text
    assert "Réf. déclarées" not in text


def test_odt_has_empty_first_page_header_callouts_and_signature() -> None:
    data = export_spec(_opsdesk(), "odt")
    text = extract_text(data)
    assert "En bref" in text and "Rédigé par Équipe OpsDesk" in text
    assert "Réf. déclarées" not in text
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        styles = ET.fromstring(archive.read("styles.xml"))
        content = archive.read("content.xml")
    master = styles.find(".//style:master-page", NS)
    assert master is not None
    first = master.find("style:header-first", NS)
    assert first is not None and not "".join(first.itertext()).strip()
    assert b"Callout_en_bref" in content and b"#B91C1C" in content


def test_callout_and_signature_contract() -> None:
    spec = normalize(_opsdesk())
    assert spec["signature"]["date"] == "2026-12-09"
    assert "signature" not in normalize(FIXTURE.read_text(encoding="utf-8"))
    for bad in (
        {"tone": "succes"}, {"items": []}, {"items": ["x"] * 6}, {"icon": "✅"},
    ):
        data = json.loads(_opsdesk())
        data["blocks"][2].update(bad)
        with pytest.raises(ValueError):
            normalize(json.dumps(data))
    data = json.loads(_opsdesk())
    data["signature"]["date"] = "9 décembre"
    with pytest.raises(ValueError, match="AAAA-MM-JJ"):
        normalize(json.dumps(data))


def test_github_and_notion_renderers_keep_the_same_callouts() -> None:
    markdown = render_markdown(_opsdesk())
    assert "> **En bref**" in markdown and "> - Trois services" in markdown
    assert "Rédigé par" in markdown
    page = _page(normalize(_opsdesk()), "🔎")
    tones = [b for b in page["blocks"] if b.get("tone")]
    assert [b["tone"] for b in tones] == ["en_bref", "irreversible"]
    assert tones[0]["items"] == ["Trois services", "Une base PostgreSQL"]


def test_print_page_break_is_explicit_and_preserves_section_content() -> None:
    raw = _spec()
    raw["blocks"].extend([
        {"id": "reprise", "kind": "heading", "level": 1, "text": "Contrôler la reprise",
         "visibility": "public", "sources": [], "print_page_break_before": True},
        {"id": "condition", "kind": "callout", "tone": "attention",
         "text": "Arrêter si la cible est inconnue.", "visibility": "public", "sources": []},
        {"id": "reprise-text", "kind": "paragraph", "text": "Vérifier sur une cible de test.",
         "visibility": "public", "sources": []},
    ])
    content = json.dumps(raw, ensure_ascii=False)
    assert normalize(content)["blocks"][-3]["print_page_break_before"] is True
    pdf = PdfReader(io.BytesIO(export_spec(content, "pdf")))
    assert len(pdf.pages) == 2
    assert "Contrôler la reprise" not in pdf.pages[0].extract_text()
    second = pdf.pages[1].extract_text()
    assert "Contrôler la reprise" in second and "Arrêter si la cible est inconnue." in second
    doc = Document(io.BytesIO(export_spec(content, "docx")))
    heading = next(p for p in doc.paragraphs if p.text == "Contrôler la reprise")
    assert heading.paragraph_format.page_break_before is True
    assert heading._p.find(W + "bookmarkStart") is not None
    odt = export_spec(content, "odt")
    with zipfile.ZipFile(io.BytesIO(odt)) as archive:
        tree = ET.fromstring(archive.read("content.xml"))
    node = tree.find(".//style:style[@style:name='H1PageBreak']", NS)
    assert node is not None
    properties = node.find("style:paragraph-properties", NS)
    assert properties is not None and properties.get("{" + NS["fo"] + "}break-before") == "page"
    heading_node = tree.find(".//text:h[@text:style-name='H1PageBreak']", NS)
    assert heading_node is not None
    assert heading_node.find("text:bookmark", NS) is not None
    assert "Arrêter si la cible est inconnue." in extract_text(odt)
    without = json.loads(content)
    del without["blocks"][-3]["print_page_break_before"]
    plain = json.dumps(without, ensure_ascii=False)
    assert render_markdown(content) == render_markdown(plain)
    assert _page(normalize(content), "🔎") == _page(normalize(plain), "🔎")


@pytest.mark.parametrize("case", ["first", "last", "level", "false", "integer", "paragraph"])
def test_invalid_print_breaks_are_rejected(case: str) -> None:
    raw = _spec()
    block = {"id": "break", "kind": "heading", "level": 1, "text": "Reprise",
             "visibility": "public", "sources": [], "print_page_break_before": True}
    index = 2
    if case == "first":
        index = 0
    elif case == "last":
        index = len(raw["blocks"])
    elif case == "level":
        block["level"] = 2
    elif case == "false":
        block["print_page_break_before"] = False
    elif case == "integer":
        block["print_page_break_before"] = 1
    else:
        block["kind"] = "paragraph"
        del block["level"]
    raw["blocks"].insert(index, block)
    with pytest.raises(ValueError):
        normalize(json.dumps(raw))


def test_revised_atlas_pdf_keeps_recovery_explanation_and_warning_on_page_two() -> None:
    raw = (FIXTURE.parent / "after-d08/guide.json").read_text(encoding="utf-8")
    reader = PdfReader(io.BytesIO(export_spec(raw, "pdf")))
    assert len(reader.pages) == 2
    first, second = (" ".join(page.extract_text().split()) for page in reader.pages)
    assert "Préparer sans modifier le système" in first
    assert "Passer de la copie à la preuve de reprise" not in first
    assert "Passer de la copie à la preuve de reprise" in second
    assert "Ne pas restaurer par-dessus le service actif." in second
    assert "Savoir expliquer et transférer" in second
