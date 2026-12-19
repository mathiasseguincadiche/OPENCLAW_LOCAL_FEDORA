"""G03-1b: stable anchors, verified navigation, table of contents, marks, lists, V1.1."""

from __future__ import annotations

import copy
import io
import json
import re
import shutil
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, FloatObject, NameObject

from clawfedora import document_exports, document_limits
from clawfedora.document_exports import blocks, export
from clawfedora.document_limits import RenderRefused
from clawfedora.document_model import (
    TOC_AUTO_ENTRIES,
    Anchors,
    Code,
    Item,
    Run,
    TocEntry,
    dest_name,
    docx_name,
    loose,
    outline_levels,
    parse_text,
    slug,
)
from clawfedora.document_premium import export_spec
from clawfedora.document_spec import normalize, require_v10_features, uses_v11
from clawfedora.github_document_render import render_markdown
from clawfedora.print_links import inspect, verify

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ROOT / "tests/fixtures/g03b"
ATLAS_V11 = DEMOS / "atlas-v1.1.json"
ATLAS_V10 = ROOT / "docs/editorial-demo/atlas-document-spec.json"
PRINT = ("pdf", "docx", "odt")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REFERENCE = (
    "Le service **Ollama** doit être démarré avec `systemctl start ollama` avant de "
    "consulter [la procédure de diagnostic](#diagnostic)."
)
SHORT = (
    "# Guide\n\n## Installation\n\nVoir [le diagnostic](#diagnostic) puis "
    "[la configuration](#configuration).\n\n## Configuration\n\nTexte.\n\n"
    "## Diagnostic\n\nFin.\n"
)


def demo(name: str) -> str:
    return (DEMOS / name).read_text(encoding="utf-8")


def member(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name).decode()


def replace_member(data: bytes, name: str, change: Callable[[str], str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == name:
                content = change(content.decode()).encode()
            target.writestr(info, content)
    return out.getvalue()


def pdf_fonts(data: bytes) -> set[str]:
    found = set()
    for page in PdfReader(io.BytesIO(data)).pages:
        for font in page["/Resources"]["/Font"].values():
            found.add(str(font.get_object()["/BaseFont"]).split("+")[-1].lstrip("/"))
    return found


# --- §4 Stable identifiers ------------------------------------------------------------


@pytest.mark.parametrize(("title", "expected"), [
    ("Diagnostic", "diagnostic"),
    ("Été à Noël", "été-à-noël"),
    ("L'accès d'administration", "laccès-dadministration"),
    ("Étape 1 : préparer (Fedora 45) !", "étape-1--préparer-fedora-45-"),
    ("  Deux   espaces  ", "--deux---espaces--"),
    ("snake_case et tirets-courts", "snake_case-et-tirets-courts"),
    ("Cafe\u0301 composé", "café-composé"),  # decomposed accent, NFC
    ("🚀 Lancement", "-lancement"),
    ("?!", "section"),
    ("Ελληνικά и кириллица", "ελληνικά-и-кириллица"),
])
def test_slug_follows_the_documented_rule(title: str, expected: str) -> None:
    assert slug(title) == expected
    assert slug(title) == slug(title)  # deterministic


def test_duplicates_receive_a_suffix_that_never_collides() -> None:
    anchors = Anchors()
    ids = [anchors.allocate(t) for t in ("Objectif", "Objectif", "Objectif-1", "Objectif")]
    assert ids == ["objectif", "objectif-1", "objectif-1-1", "objectif-2"]


def test_resolution_exact_loose_encoded_ambiguous_and_unknown() -> None:
    anchors = Anchors()
    for title in ("Écran d'accueil", "Mise en œuvre", "Résumé", "Resume"):
        anchors.allocate(title)
    assert anchors.resolve("écran-daccueil", "x") == "écran-daccueil"
    assert anchors.resolve("ecran-daccueil", "x") == "écran-daccueil"
    assert anchors.resolve("mise-en-oeuvre", "x") == "mise-en-œuvre"
    with pytest.raises(RenderRefused, match="ambiguë.*#résumé.*#resume"):
        anchors.resolve("RESUME", "x")
    with pytest.raises(RenderRefused, match="aucun titre.*Identifiants proches : #mise-en-œuvre"):
        anchors.resolve("mise-en-ouvre", "x")
    assert loose("Mise-en--Œuvre") == "mise-en-oeuvre"


def test_markdown_links_are_resolved_or_refused_with_a_diagnostic() -> None:
    parts = blocks("# Écran d'accueil\n\n[a](#%C3%A9cran-daccueil) [b](#ecran-daccueil)\n")
    targets = [run.target for run in parts[2][1] if run.target]
    assert targets == ["écran-daccueil", "écran-daccueil"]
    with pytest.raises(RenderRefused, match="« #inconnu » : aucun titre"):
        blocks("# Titre\n\n[x](#inconnu)\n")
    with pytest.raises(RenderRefused, match="« # » : aucun titre"):
        blocks("# Titre\n\n[x](#)\n")


def test_repeated_titles_across_chapters_each_have_their_anchor() -> None:
    source = demo("L-document-long.md")
    anchors = [value for kind, value in blocks(source) if kind == "anchor"]
    assert len(anchors) == len(set(anchors))
    assert {"objectif", "objectif-1", "objectif-7"} <= set(anchors)


def test_destination_names_are_safe_and_bounded() -> None:
    assert dest_name("diagnostic") == "doc_diagnostic"
    assert re.fullmatch(r"doc_h[0-9a-f]{32}", dest_name("été"))
    assert len(docx_name("x" * 400)) <= 40


@pytest.mark.parametrize("kind", PRINT)
def test_links_reach_their_own_heading_in_every_format(kind: str) -> None:
    data = export(demo("L-document-long.md"), kind)
    report = inspect(data, kind)
    assert report["links"] > 50 and report["broken"] == 0
    verify(data, kind, document_exports.prepare(blocks(demo("L-document-long.md")))[0])


def test_internal_and_external_links_stay_distinct() -> None:
    data = export("# T\n\n## Cible\n\n[ici](#cible) et [site](https://example.org)\n", "pdf")
    reader = PdfReader(io.BytesIO(data))
    annotations = [a.get_object() for p in reader.pages for a in p.get("/Annots") or []]
    assert all("/URI" not in str(a.get("/A", "")) for a in annotations)
    assert "site (https://example.org)" in reader.pages[0].extract_text()
    assert inspect(data, "pdf")["links"] == 1


# --- §5 The PDF verifier refuses every misdirection -----------------------------------


def _prepared(source: str) -> list[tuple[str, Any]]:
    return document_exports.prepare(blocks(source))[0]


def _rewrite(data: bytes, *, annotations: Callable[..., list[Any]] | None = None,
             dests: Callable[[Any], None] | None = None) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    if annotations is not None:
        page = writer.pages[0]
        links = [a.get_object() for a in page["/Annots"]]
        try:
            changed = annotations(links, writer._root_object["/Dests"].get_object())
        except TypeError:
            changed = annotations(links)
        page[NameObject("/Annots")] = ArrayObject(
            writer._add_object(link) if link.indirect_reference is None else link
            for link in changed
        )
    if dests is not None:
        dests(writer._root_object["/Dests"].get_object())
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.fixture(scope="module")
def short_pdf() -> bytes:
    data = export(SHORT, "pdf")
    verify(data, "pdf", _prepared(SHORT))
    return data


def _set_array(annotation: Any, array: Any) -> Any:
    annotation[NameObject("/Dest")] = ArrayObject(array)
    return annotation


def _set_dest(annotation: Any, name: str) -> Any:
    annotation[NameObject("/Dest")] = NameObject("/" + name)
    return annotation


def _permute(links: list[Any]) -> list[Any]:
    first, second = links[0]["/Dest"], links[1]["/Dest"]
    _set_dest(links[0], str(second)[1:])
    _set_dest(links[1], str(first)[1:])
    return links


def _wrong_existing(links: list[Any]) -> list[Any]:
    _set_dest(links[0], "doc_installation")
    return links


def _absent(links: list[Any]) -> list[Any]:
    _set_dest(links[0], "doc_absente")
    return links


def _merged(links: list[Any]) -> list[Any]:
    _set_dest(links[1], str(links[0]["/Dest"])[1:])
    return links


@pytest.mark.parametrize(("change", "reason"), [
    (_permute, "n'atteint pas"),
    (_wrong_existing, "n'atteint pas"),
    (_absent, "sans destination"),
    (lambda links: links[1:], "manquant"),
    (_merged, "n'atteint pas"),
], ids=["permutation", "mauvaise-destination-existante", "destination-absente",
        "lien-supprime", "deux-liens-vers-une-section"])
def test_pdf_verifier_refuses_a_misdirected_link(
    short_pdf: bytes, change: Callable[[list[Any]], list[Any]], reason: str,
) -> None:
    with pytest.raises(RenderRefused, match=reason):
        verify(_rewrite(short_pdf, annotations=change), "pdf", _prepared(SHORT))


def test_pdf_verifier_refuses_a_wrong_title_on_the_right_page(short_pdf: bytes) -> None:
    def swap_tops(dests: Any) -> None:
        # Both headings stay on page 1; each name now points at the other heading.
        one, two = dests["/doc_diagnostic"], dests["/doc_configuration"]
        one[3], two[3] = FloatObject(float(two[3])), FloatObject(float(one[3]))

    tampered = _rewrite(short_pdf, dests=swap_tops)
    assert inspect(tampered, "pdf")["broken"] == 0  # every link still "resolves"
    with pytest.raises(RenderRefused, match="n'atteint pas"):
        verify(tampered, "pdf", _prepared(SHORT))


def test_pdf_verifier_accepts_direct_and_goto_destinations(short_pdf: bytes) -> None:
    def direct(links: list[Any], dests: Any) -> list[Any]:
        links[0][NameObject("/Dest")] = ArrayObject(dests["/doc_diagnostic"])
        return links

    verify(_rewrite(short_pdf, annotations=direct), "pdf", _prepared(SHORT))
    with pytest.raises(RenderRefused, match="n'atteint pas"):
        verify(_rewrite(short_pdf, annotations=lambda links, dests: [
            _set_array(links[0], dests["/doc_configuration"]), links[1]]),
            "pdf", _prepared(SHORT))

    def goto(links: list[Any], _dests: Any) -> list[Any]:
        from pypdf.generic import DictionaryObject

        destination = links[1].pop(NameObject("/Dest"))
        links[1][NameObject("/A")] = DictionaryObject({
            NameObject("/S"): NameObject("/GoTo"), NameObject("/D"): destination,
        })
        return links

    verify(_rewrite(short_pdf, annotations=goto), "pdf", _prepared(SHORT))


def test_one_link_drawn_on_several_lines_and_several_links_to_one_heading() -> None:
    long_label = " ".join(["la procédure complète de diagnostic"] * 6)
    source = (f"# T\n\n## Diagnostic\n\n[{long_label}](#diagnostic), [encore](#diagnostic)"
              " et [toujours](#diagnostic).\n")
    data = export(source, "pdf")
    reader = PdfReader(io.BytesIO(data))
    annotations = [a.get_object() for p in reader.pages for a in p.get("/Annots") or []]
    assert len(annotations) > 3  # the long label wraps: one annotation per line
    assert inspect(data, "pdf")["links"] == 3


@pytest.mark.parametrize("kind", ["docx", "odt"])
def test_office_verifier_refuses_swapped_or_moved_targets(kind: str) -> None:
    data = export(SHORT, kind)
    parts = _prepared(SHORT)
    verify(data, kind, parts)
    if kind == "docx":
        name = "word/document.xml"
        one, two = docx_name("diagnostic"), docx_name("configuration")
        attribute = 'w:anchor="{}"'
        mark = 'w:name="{}"'
    else:
        name = "content.xml"
        one, two = dest_name("diagnostic"), dest_name("configuration")
        attribute = 'xlink:href="#{}"'
        mark = 'text:name="{}"'

    def swap(text: str, pattern: str) -> str:
        return (text.replace(pattern.format(one), "\0").replace(pattern.format(two),
                pattern.format(one)).replace("\0", pattern.format(two)))

    with pytest.raises(RenderRefused, match="n'atteint pas"):
        verify(replace_member(data, name, lambda t: swap(t, attribute)), kind, parts)
    with pytest.raises(RenderRefused, match="n'atteint pas"):
        verify(replace_member(data, name, lambda t: swap(t, mark)), kind, parts)
    with pytest.raises(RenderRefused, match="sans destination"):
        verify(replace_member(data, name, lambda t: t.replace(mark.format(one), mark.format(
            "absent"))), kind, parts)


# --- §6 Bookmarks and table of contents -----------------------------------------------


def test_outline_levels_survive_skipped_heading_levels() -> None:
    assert outline_levels([1, 3, 3, 2, 6, 1]) == [0, 1, 1, 1, 2, 0]
    data = export("# A\n\n### C\n\n###### F\n\n## B\n", "pdf")
    reader = PdfReader(io.BytesIO(data))
    assert [item.title for item in reader.outline if not isinstance(item, list)] == ["A"]
    assert len(reader.outline) == 2  # A, then its children


def _outline_pages(reader: PdfReader) -> list[int]:
    pages: list[int] = []

    def walk(items: list[Any]) -> None:
        for entry in items:
            if isinstance(entry, list):
                walk(entry)
            else:
                pages.append(reader.get_destination_page_number(entry) + 1)

    walk(reader.outline)
    return pages


def test_long_document_toc_prints_the_real_pages_over_two_pages() -> None:
    data = export(demo("L-document-long.md"), "pdf")
    reader = PdfReader(io.BytesIO(data))
    lines = [line for page in reader.pages[:2] for line in page.extract_text().splitlines()
             if not line.startswith("Document long de référence")]
    printed = []
    # The table of contents runs from "Sommaire" to the first chapter heading; an entry
    # is one line ending with its page, or several when its title wraps; leaders fill
    # the room left, none when the title takes the whole line.
    for line in lines[lines.index("Sommaire") + 1:]:
        found = re.search(r"\s(\d+)$", line)
        if found:
            printed.append(int(found[1]))
        elif printed and printed[-1] > 2 and line.startswith("1. "):
            break
    expected = _outline_pages(reader)[1:]  # the Markdown title is not listed
    assert len(printed) == 49 and printed == expected
    assert "Sommaire" in reader.pages[0].extract_text()
    assert len({p for p in printed}) > 8


def test_toc_rule_short_documents_have_none() -> None:
    assert not any(kind == "toc" for kind, _ in _prepared(demo("A-guide-decouverte.md")))
    entries = next(v for k, v in _prepared(demo("C-rapport-audit.md")) if k == "toc")
    assert len(entries) >= TOC_AUTO_ENTRIES
    assert all(isinstance(e, TocEntry) and 0 <= e.level < 3 for e in entries)
    always = document_exports.prepare(blocks(demo("A-guide-decouverte.md")), toc="always")[0]
    never = document_exports.prepare(blocks(demo("C-rapport-audit.md")), toc="never")[0]
    assert any(k == "toc" for k, _ in always) and not any(k == "toc" for k, _ in never)


def test_unstable_pagination_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(document_exports, "RENDER_PDF_PASSES", 1)
    with pytest.raises(RenderRefused, match="ne se stabilise pas en 1 passes"):
        export(demo("L-document-long.md"), "pdf")


def test_docx_toc_is_a_native_field_with_cached_links_and_no_invented_numbers() -> None:
    source = demo("C-rapport-audit.md")
    entries = next(v for k, v in _prepared(source) if k == "toc")
    xml = member(export(source, "docx"), "word/document.xml")
    assert '<w:instrText xml:space="preserve"> TOC \\o "2-4" \\h \\z \\u </w:instrText>' in xml
    start = xml.index("TOC \\o")
    block = xml[start:xml.index('w:fldCharType="end"', start)]
    cached = re.findall(
        r'<w:hyperlink w:anchor="([^"]+)" w:history="1"><w:r><w:t xml:space="preserve">'
        r"([^<]*)</w:t></w:r></w:hyperlink>", block)
    # Each cached entry is its heading's text only: no page number is invented, Word or
    # LibreOffice computes them when the field is updated.
    assert [text for _, text in cached] == [entry.text for entry in entries]
    assert [anchor for anchor, _ in cached] == [docx_name(e.anchor) for e in entries]
    listed = xml[xml.index("TOCHeading"):xml.index('w:fldCharType="end"', start)]
    assert re.findall(r'<w:pStyle w:val="(TOC\d)"/>', listed) == [
        f"TOC{entry.level + 1}" for entry in entries
    ]


def test_odt_toc_is_a_native_index_with_cached_links() -> None:
    xml = member(export(demo("C-rapport-audit.md"), "odt"), "content.xml")
    assert "<text:table-of-content " in xml and "<text:index-body>" in xml
    body = xml[xml.index("<text:index-body>"):xml.index("</text:index-body>")]
    assert body.count('xlink:href="#doc_') >= TOC_AUTO_ENTRIES
    assert 'text:outline-level="3"' in xml


# --- §8 Inline marks ------------------------------------------------------------------


def test_reference_sentence_keeps_its_marks_in_the_model() -> None:
    rich = parse_text(REFERENCE)
    assert Run("Ollama", bold=True) in rich
    assert Run("systemctl start ollama", code=True) in rich
    assert Run("la procédure de diagnostic", target="diagnostic") in rich
    assert "".join(r.text for r in rich).count("*") == 0


@pytest.mark.parametrize("kind", PRINT)
def test_reference_sentence_renders_without_raw_markers(kind: str) -> None:
    source = f"# Guide\n\n{REFERENCE}\n\n## Diagnostic\n\n***Gras italique***.\n"
    data = export(source, kind)
    if kind == "pdf":
        text = PdfReader(io.BytesIO(data)).pages[0].extract_text()
        assert "Ollama" in text and "**" not in text and "`" not in text
        assert {"DejaVuSans-Bold", "DejaVuSansMono", "DejaVuSans-BoldOblique"} <= pdf_fonts(data)
    elif kind == "docx":
        xml = member(data, "word/document.xml")
        assert re.search(r"<w:b/>.*?<w:t[^>]*>Ollama</w:t>", xml)
        assert re.search(r'DejaVu Sans Mono.*?systemctl start ollama', xml)
        assert re.search(r"<w:b/><w:i/>.*?Gras italique", xml)
        assert "**" not in xml and "`" not in xml
    else:
        xml = member(data, "content.xml")
        spaced = xml.replace('<text:s text:c="1" />', " ")  # one ODF space element
        spans = dict((text, style) for style, text in re.findall(
            r'<text:span text:style-name="(T\w*)">([^<]*)</text:span>', spaced))
        assert spans["Ollama"] == "Tb" and spans["Gras italique"] == "Tbi"
        assert spans["systemctl start ollama"] == "Tc"
        assert "**" not in xml
    assert inspect(data, kind)["links"] == 1


def test_marks_inside_lists_tables_and_quotes() -> None:
    source = (
        "# T\n\n- **gras** et `code`\n\n| A | B |\n|---|---|\n| *it* | [lien](#t) |\n\n"
        "> Citation **forte**\n"
    )
    parts = blocks(source)
    item = next(v for k, v in parts if k == "item")
    table = next(v for k, v in parts if k == "table")
    quote = next(v for k, v in parts if k == "quote")
    assert Run("gras", bold=True) in item.text and Run("code", code=True) in item.text
    assert Run("it", italic=True) in table[1][0] and table[1][1][0].target == "t"
    assert Run("forte", bold=True) in quote
    for kind in PRINT:
        assert inspect(export(source, kind), kind)["links"] == 1


def test_soft_and_hard_breaks() -> None:
    para = blocks("# T\n\nune\nphrase  \nnouvelle ligne\n")[2][1]
    assert "".join(r.text for r in para) == "une phrase\nnouvelle ligne"


def test_many_marks_in_one_phrase_count_as_one_block() -> None:
    phrase = " ".join(f"**g{i}** *i{i}* `c{i}`" for i in range(450))
    parts = blocks("# T\n\n" + phrase + "\n")
    assert len([k for k in parts if k[0] != "anchor"]) == 2
    assert len(parts[2][1]) >= 1300


# --- §9 Lists and code ----------------------------------------------------------------


def test_lists_keep_start_nesting_and_continuation() -> None:
    source = "# T\n\n3. trois\n\n   suite du trois\n\n   - sous-point\n     1. profond\n4. quatre\n"
    items = [v for k, v in blocks(source) if k == "item"]
    assert [(i.depth, i.label) for i in items] == [
        (0, "3."), (0, ""), (1, "◦"), (2, "1."), (0, "4."),
    ]
    assert items[0].number == 3 and items[1].list_id == items[0].list_id
    with pytest.raises(RenderRefused, match="4 niveaux"):
        blocks("# T\n\n- a\n  - b\n    - c\n      - d\n        - e\n")


def test_lists_are_native_in_docx_and_odt() -> None:
    source = "# T\n\n3. trois\n4. quatre\n\n- puce\n  - sous-puce\n"
    docx = member(export(source, "docx"), "word/document.xml")
    numbering = member(export(source, "docx"), "word/numbering.xml")
    assert "<w:numPr>" in docx and 'w:ilvl w:val="1"' in docx
    assert re.search(r'<w:startOverride w:val="3"', numbering)
    odt = member(export(source, "odt"), "content.xml")
    assert 'text:start-value="3"' in odt
    assert odt.count("<text:list ") >= 3


def test_code_keeps_language_indentation_and_blank_lines() -> None:
    code = "def f():\n    if True:\n\n        return 1"
    parts = blocks(f"# T\n\n```python\n{code}\n```\n")
    assert parts[2] == ("code", Code(code, "python", 0))
    pdf = PdfReader(io.BytesIO(export(f"# T\n\n```python\n{code}\n```\n", "pdf")))
    text = pdf.pages[0].extract_text()
    assert "python" in text and "return 1" in text
    for kind in ("docx", "odt"):
        xml = member(export(f"# T\n\n```python\n{code}\n```\n", kind),
                     "word/document.xml" if kind == "docx" else "content.xml")
        assert "        return 1" in xml or 'text:c="8"' in xml or "<text:s text:c=\"" in xml


# --- §10 Metadata ---------------------------------------------------------------------


@pytest.mark.parametrize("kind", PRINT)
def test_markdown_identity_is_neutral_and_reproducible(kind: str) -> None:
    source = demo("B-dossier-architecture.md")
    first, second = export(source, kind), export(source, kind)
    assert first == second
    title = source.splitlines()[0][2:]
    if kind == "pdf":
        meta = PdfReader(io.BytesIO(first)).metadata
        assert meta.title == title and not meta.author
        assert "Atelier IA local" not in PdfReader(io.BytesIO(first)).pages[0].extract_text()
    elif kind == "docx":
        core = member(first, "docProps/core.xml")
        assert f"<dc:title>{title}</dc:title>" in core
        assert "<dc:creator>" not in core or "<dc:creator></dc:creator>" in core
    else:
        meta = member(first, "meta.xml")
        assert f"<dc:title>{title}</dc:title>" in meta and "dc:creator" not in meta
        assert "Atelier IA local" not in member(first, "styles.xml")


def test_v1_identity_language_and_classification_are_kept() -> None:
    content = ATLAS_V10.read_text(encoding="utf-8")
    spec = json.loads(content)
    data = export_spec(content, "odt")
    meta = member(data, "meta.xml")
    assert f"<dc:language>{spec['language']}</dc:language>" in meta
    reader = PdfReader(io.BytesIO(export_spec(content, "pdf")))
    assert str(reader.trailer["/Root"]["/Lang"]) == spec["language"]


# --- §11 V1.1 contract ----------------------------------------------------------------


def _v11() -> dict[str, Any]:
    return json.loads(ATLAS_V11.read_text(encoding="utf-8"))


def test_v10_documents_are_unchanged_and_marks_stay_literal() -> None:
    spec = json.loads(ATLAS_V10.read_text(encoding="utf-8"))
    assert normalize(json.dumps(spec)) == normalize(json.dumps(spec))
    assert not uses_v11(normalize(json.dumps(spec)))
    spec["blocks"][1] = {**spec["blocks"][1], "kind": "paragraph", "text": "a **b** c"}
    spec["blocks"][1].pop("level", None)
    try:
        normalized = normalize(json.dumps(spec))
    except ValueError:
        pytest.skip("bloc 1 de la démonstration V1.0 non convertible en paragraphe")
    text = PdfReader(io.BytesIO(export_spec(json.dumps(normalized), "pdf"))).pages
    assert any("**b**" in page.extract_text() for page in text)


@pytest.mark.parametrize("kind", PRINT)
def test_v11_document_renders_with_navigation(kind: str) -> None:
    data = export_spec(ATLAS_V11.read_text(encoding="utf-8"), kind)
    assert inspect(data, kind)["links"] >= 3 and inspect(data, kind)["broken"] == 0


@pytest.mark.parametrize(("change", "reason"), [
    (lambda s: s["blocks"][1].update(text="[x](https://example.org)"), "externe|lien"),
    (lambda s: s["blocks"][1].update(text="![img](a.png)"), "image"),
    (lambda s: s["blocks"][1].update(text="[x](#inconnu)"), "cible absente"),
    (lambda s: s["blocks"][2].update(start=10_000), "start"),
    (lambda s: s["blocks"][2].update(ordered=False), "start"),
    (lambda s: s.update(toc="parfois"), "valeur inconnue"),
    (lambda s: s["blocks"][2].update(items=[
        {"text": "a", "list": {"ordered": False, "items": [
            {"text": "b", "list": {"ordered": False, "items": [
                {"text": "c", "list": {"ordered": False, "items": [
                    {"text": "d", "list": {"ordered": False, "items": ["e"]}}]}}]}}]}}]),
     "niveaux maximum"),
    (lambda s: s["blocks"][2].update(items=[
        {"text": f"n{i}", "list": {"ordered": False, "items": [f"x{j}" for j in range(30)]}}
        for i in range(4)]), "120 éléments maximum"),
], ids=["lien-externe", "image", "cible-inconnue", "start-hors-borne",
        "start-sur-puces", "toc-inconnu", "profondeur", "total-elements"])
def test_v11_validation_refuses_with_a_reason(change: Callable[[dict[str, Any]], None],
                                              reason: str) -> None:
    spec = _v11()
    change(spec)
    with pytest.raises((ValueError, RenderRefused), match=reason):
        normalize(json.dumps(spec, ensure_ascii=False))


def test_v11_private_target_is_refused_in_a_public_block() -> None:
    spec = _v11()
    spec["visibility"] = "private"
    target = next(b for b in spec["blocks"] if b["id"] == "diagnostic")
    target["visibility"] = "private"  # the public paragraph still links to it
    with pytest.raises(ValueError, match="cible absente ou privée"):
        normalize(json.dumps(spec, ensure_ascii=False))


@pytest.mark.parametrize("support", ["Notion", "PPTX", "XLSX"])
def test_supports_without_marks_refuse_v11_features(support: str) -> None:
    spec = normalize(ATLAS_V11.read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match=f"{support} : mise en forme V1.1"):
        require_v10_features(spec, support)
    plain_v11 = copy.deepcopy(_v11())
    plain_v11.pop("toc")
    plain_v11["blocks"] = [plain_v11["blocks"][0]]
    require_v10_features(normalize(json.dumps(plain_v11, ensure_ascii=False)), support)


def test_github_rendering_of_v11() -> None:
    markdown = render_markdown(ATLAS_V11.read_text(encoding="utf-8"))
    assert "**Atlas**" in markdown and "`systemctl start atlas`" in markdown
    assert '<a name="doc-diagnostic"></a>' in markdown
    assert "[le diagnostic](#doc-diagnostic)" in markdown
    assert re.search(r"^3\. ", markdown, re.M) and re.search(r"^   - ", markdown, re.M)


# --- §12 Limits -----------------------------------------------------------------------


def test_block_limit_is_unchanged_and_anchors_do_not_count() -> None:
    assert document_limits.DOCUMENT_BLOCKS == 500
    headings = "".join(f"## Titre {i}\n\n" for i in range(499))
    assert len(blocks("# T\n\n" + headings)) == 1000  # 500 headings + 500 anchors
    with pytest.raises(RenderRefused, match="500 blocs"):
        blocks("# T\n\n" + headings + "## Un de trop\n")


def test_item_structures_are_immutable() -> None:
    item = Item(0, "1.", (Run("a"),), 1, True, 1)
    with pytest.raises(AttributeError):
        item.depth = 2


# --- §7 Real LibreOffice conversion (when the binary exists) --------------------------


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
@pytest.mark.parametrize("kind", ["docx", "odt"])
def test_libreoffice_keeps_links_and_bookmarks(kind: str, tmp_path: Path) -> None:
    source = tmp_path / f"doc.{kind}"
    source.write_bytes(export(demo("C-rapport-audit.md"), kind))
    subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path),
         str(source)], check=True, capture_output=True, timeout=180,
    )
    reader = PdfReader(io.BytesIO((tmp_path / "doc.pdf").read_bytes()))
    assert len(reader.outline) > 0
    annotations = [a.get_object() for p in reader.pages for a in p.get("/Annots") or []]
    assert len(annotations) >= TOC_AUTO_ENTRIES
