"""G03-1a: a document the validation accepts renders, or is refused with a precise cause."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from clawfedora import (
    document_bundle,
    document_continuity,
    document_exports,
    document_fonts,
    document_limits,
    document_revision_audit,
    document_spec,
    file_artifacts,
    odt_documents,
)
from clawfedora.document_exports import export, render_print
from clawfedora.document_limits import RenderRefused
from clawfedora.document_pdf import code_block, segments
from clawfedora.document_premium import export_spec
from clawfedora.print_links import inspect, verify

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/g03"
ATLAS = ROOT / "docs/editorial-demo/atlas-document-spec.json"
PRINT = ("pdf", "docx", "odt")


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def pdf_fonts(data: bytes) -> set[str]:
    names = set()
    for page in PdfReader(io.BytesIO(data)).pages:
        fonts = page["/Resources"].get_object().get("/Font", {})
        names |= {str(font.get_object()["/BaseFont"]).split("+")[-1] for font in fonts.values()}
    return names


def spec_with(blocks: list[dict[str, Any]], **changes: Any) -> str:
    spec = json.loads(ATLAS.read_text(encoding="utf-8"))
    spec.update(blocks=blocks, **changes)
    return json.dumps(spec, ensure_ascii=False)


def block(kind: str, identifier: str, **fields: Any) -> dict[str, Any]:
    return {"id": identifier, "kind": kind, "visibility": "public", "sources": [], **fields}


# --- Limits: one declaration, same values, documented units -------------------------


def test_limits_are_declared_once_and_modules_keep_their_aliases() -> None:
    limits = document_limits
    assert document_spec.MAX_BYTES == limits.CONTRACT_SOURCE_BYTES == 60_000
    assert document_bundle.MAX_PARTS == limits.SECTION_MAX_PARTS == 16
    assert document_bundle.MAX_PART_BYTES == limits.SECTION_BYTES == 12_000
    assert document_bundle.MAX_COMBINED_BYTES == limits.DOCUMENT_SOURCE_BYTES == 60_000
    assert document_revision_audit.MAX_BYTES == limits.SECTION_BYTES
    assert document_revision_audit.MAX_LINES == limits.SECTION_REVISION_LINES == 2_000
    assert document_continuity.MAX_SECTIONS == limits.CONTINUITY_SECTIONS == 16
    assert limits.CONTINUITY_TASK_BYTES == 12_000
    assert odt_documents.MAX_INPUT == limits.INGESTION_ODT_BYTES == 8 * 1024 * 1024
    assert limits.GENERATION_SOURCE_BYTES == 12_000
    assert limits.RENDER_PDF_PAGES == 80
    # G03-2: the sectioned edition has its own, measured ceilings; DOCUMENT is unchanged.
    assert limits.ASSEMBLY_SOURCE_BYTES == 192_000 and limits.ASSEMBLY_BLOCKS == 2_400
    assert limits.ASSEMBLY_PDF_PAGES == 200 and limits.ASSEMBLY_SECTIONS == 16
    assert limits.DOCUMENT_BLOCKS == 500
    # No layer arithmetic is imposed: 16 sections of 12 000 bytes exceed 60 000 bytes.
    assert limits.SECTION_MAX_PARTS * limits.SECTION_BYTES > limits.DOCUMENT_SOURCE_BYTES
    names = [name for name in vars(limits) if name.isupper() and name not in {
        "SIZE", "PAGINATION", "LINK", "TYPOGRAPHY", "STRUCTURE", "ENGINE", "CATEGORIES",
    }]
    assert names and all(
        name.split("_")[0] in {
            "GENERATION", "SECTION", "CONTINUITY", "DOCUMENT", "ASSEMBLY", "CONTRACT",
            "RENDER", "INGESTION",
        } for name in names
    )
    assert all(isinstance(getattr(limits, name), int) and getattr(limits, name) > 0
               for name in names)


def test_render_refused_is_a_value_error_with_a_known_category() -> None:
    refusal = RenderRefused(document_limits.LINK, "lien")
    assert isinstance(refusal, ValueError) and refusal.category == "lien"
    with pytest.raises(ValueError, match="catégorie"):
        RenderRefused("autre", "x")


# --- Every accepted Markdown ceiling renders in the three formats --------------------


def _table(columns: int, rows: int, cell: str) -> str:
    header = "|" + "|".join(f"C{i}" for i in range(columns)) + "|\n"
    rule = "|" + "|".join("---" for _ in range(columns)) + "|\n"
    return "# Tableau\n\n" + header + rule + ("|" + "|".join([cell] * columns) + "|\n") * rows


@pytest.mark.parametrize("columns", range(1, 7))
def test_longest_accepted_cell_renders_in_every_format(columns: int) -> None:
    cell = ("jalon " * 500)[: document_limits.DOCUMENT_TABLE_CELL_CHARS]
    markdown = _table(columns, 2, cell)
    for kind in PRINT:
        assert export(markdown, kind)
    text = squeeze(pdf_text(export(markdown, "pdf")))
    # No silent loss: every word of every cell is printed, rows split across pages.
    assert text.count("jalon") == 2 * columns * cell.count("jalon")


def test_markdown_ceilings_render_everywhere() -> None:
    largest_table = _table(document_limits.DOCUMENT_TABLE_COLUMNS,
                           document_limits.DOCUMENT_TABLE_ROWS - 1, "valeur")
    many_blocks = "\n\n".join(f"Paragraphe {i}." for i in range(document_limits.DOCUMENT_BLOCKS))
    prose = "# Prose\n\n" + "\n\n".join(
        ("Une phrase de prose française écrite pour remplir la page. " * 9).strip()
        for _ in range(120)
    )
    prose = prose.encode()[: document_limits.DOCUMENT_SOURCE_BYTES - 4].decode(errors="ignore")
    for markdown in (largest_table, many_blocks, prose):
        for kind in PRINT:
            assert export(markdown, kind)
    with pytest.raises(RenderRefused) as refused:
        export(many_blocks + "\n\nUn de trop.", "pdf")
    assert refused.value.category == "taille"


def test_contract_ceilings_render_everywhere() -> None:
    limits = document_limits
    headers = ["E" * limits.CONTRACT_TABLE_HEADER_CHARS] * limits.CONTRACT_TABLE_COLUMNS
    cell = ("donnée " * 200)[: limits.CONTRACT_TABLE_CELL_CHARS]
    blocks = [
        block("heading", "titre", level=1, text="T" * limits.CONTRACT_HEADING_CHARS),
        block("paragraph", "texte", text=("Phrase. " * 600)[: limits.CONTRACT_PARAGRAPH_CHARS]),
        block("list", "liste", ordered=True,
              items=["élément de liste"] * limits.CONTRACT_LIST_ITEMS),
        block("table", "tableau", headers=headers, rows=[[cell] * 6] * 4),
        block("code", "code", language="bash",
              text="\n".join(f"echo {i}" for i in range(1_000))[: limits.CONTRACT_CODE_CHARS]),
        block("heading", "niveau4", level=limits.CONTRACT_HEADING_LEVELS, text="Profond"),
    ]
    source = spec_with(blocks)
    assert len(source.encode()) <= limits.CONTRACT_SOURCE_BYTES
    for kind in PRINT:
        assert export_spec(source, kind)


# --- Format independence and atomic delivery -----------------------------------------


LONG_CODE = "# Code\n\n```\n" + "x\n" * 6_000 + "```\n"


def test_pdf_page_limit_refuses_only_the_pdf() -> None:
    with pytest.raises(RenderRefused) as refused:
        export(LONG_CODE, "pdf")
    assert refused.value.category == "pagination"
    assert "80 pages" in str(refused.value) and "DOCX" in str(refused.value)
    assert export(LONG_CODE, "docx") and export(LONG_CODE, "odt")


def test_grouped_delivery_fails_whole_with_the_precise_cause(tmp_path: Path) -> None:
    data = {"format": "markdown", "content": "# Code\n\n```\n" + "x\n" * 5_990 + "```\n",
            "filename": "long.md", "exports": ["docx", "pdf"]}
    with pytest.raises(RenderRefused, match="80 pages"):
        file_artifacts.produce(tmp_path, "redacteur-pedagogique", data)
    # Nothing is published when one mandatory format fails.
    evidence = tmp_path / ".clawfedora-tool-evidence"
    assert not evidence.exists() or not any(evidence.iterdir())
    data["exports"] = ["docx", "odt"]
    produced = file_artifacts.produce(tmp_path, "redacteur-pedagogique", data)
    assert set(produced["references"]) == {"md", "docx", "odt"}


# --- G03-A01 and link resolution ------------------------------------------------------


def _a01_source() -> str:
    spec = json.loads(ATLAS.read_text(encoding="utf-8"))
    spec["blocks"][0]["text"] = spec["title"]
    spec["blocks"].append(block("link", "retour", text="Retour au début",
                                target=spec["blocks"][0]["id"]))
    return json.dumps(spec, ensure_ascii=False)


@pytest.mark.parametrize("kind", PRINT)
def test_link_to_deduplicated_first_heading_resolves(kind: str) -> None:
    data = export_spec(_a01_source(), kind)
    report = inspect(data, kind)
    assert report["links"] == 1 and report["broken"] == 0
    if kind == "pdf":
        text = pdf_text(data)
        assert text.count("Atlas — Guide de découverte") == 1  # printed once, in the banner


@pytest.mark.parametrize("kind", PRINT)
def test_orphan_link_is_refused_before_rendering(kind: str) -> None:
    parts = [("title", "T"), ("h1", "Chapitre"), ("internal-link", ("Aller", "absent"))]
    with pytest.raises(RenderRefused) as refused:
        render_print(parts, kind)
    assert refused.value.category == "lien" and "absent" in str(refused.value)


@pytest.mark.parametrize("kind", ["docx", "odt"])
def test_a_link_left_dead_by_an_engine_is_refused(
    kind: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    parts = [("anchor", "cible"), ("h1", "Chapitre"), ("internal-link", ("Aller", "cible"))]
    real = render_print(parts, kind)
    member = "word/document.xml" if kind == "docx" else "content.xml"

    def broken(*_args: Any, **_kwargs: Any) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(real)) as source, zipfile.ZipFile(out, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name == member:
                    data = data.replace(b"bookmarkStart", b"proofErr").replace(
                        b"text:bookmark ", b"text:span ")
                target.writestr(name, data)
        return out.getvalue()

    if kind == "docx":
        monkeypatch.setattr(document_exports, "_docx", broken)
    else:
        monkeypatch.setattr(odt_documents, "render", broken)
    with pytest.raises(RenderRefused, match="sans destination"):
        render_print(parts, kind)


def _pdf_with_link(destination: Any, *, named: dict[str, Any] | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(200, 200)
    target = writer.pages[1].indirect_reference
    if named:
        for name, page in named.items():
            writer.add_named_destination(name, page)
    link = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link"),
        NameObject("/Rect"): ArrayObject([NumberObject(0)] * 4),
        NameObject("/Dest"): destination(target) if callable(destination) else destination,
    })
    writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(link)])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_link_check_accepts_direct_and_named_destinations() -> None:
    direct = _pdf_with_link(lambda page: ArrayObject([page, NameObject("/Fit")]))
    assert inspect(direct, "pdf") == {"links": 1, "broken": 0, "destinations": 0}
    named = _pdf_with_link(TextStringObject("ici"), named={"ici": 1})
    assert inspect(named, "pdf")["broken"] == 0
    dead = _pdf_with_link(TextStringObject("ailleurs"), named={"ici": 1})
    assert inspect(dead, "pdf")["broken"] == 1


# --- Fonts: packaged, verified, offline, no silent change ----------------------------


def test_fonts_are_packaged_with_licence_and_provenance() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    patterns = project["tool"]["setuptools"]["package-data"]["clawfedora"]
    assert {"fonts/*.ttf", "fonts/*.txt"} <= set(patterns)
    source = (document_fonts.FONT_DIR / "SOURCE.txt").read_text()
    assert "fa9ca4d13871dd122f61258a80d01751d603b4d3ee14095d65453b4e846e17d7" in source
    for file, digest in [*document_fonts.FONTS.values(),
                         ("LICENSE-DejaVu.txt", document_fonts.LICENSE_SHA256)]:
        data = (document_fonts.FONT_DIR / file).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        assert f"{digest}  {file}" in source


def test_a_modified_font_file_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for item in document_fonts.FONT_DIR.iterdir():
        (tmp_path / item.name).write_bytes(item.read_bytes())
    font = tmp_path / "DejaVuSansMono.ttf"
    data = bytearray(font.read_bytes())
    data[len(data) // 2] ^= 0xFF
    font.write_bytes(bytes(data))
    monkeypatch.setattr(document_fonts, "FONT_DIR", tmp_path)
    monkeypatch.setattr(document_fonts, "_COVERAGE", {})
    with pytest.raises(ValueError, match="DejaVuSansMono.ttf absente ou modifiée"):
        document_fonts.register()


def test_bold_italic_uses_the_true_face() -> None:
    from reportlab.lib.fonts import tt2ps

    document_fonts.register()
    assert tt2ps(document_fonts.SANS, 1, 1) == document_fonts.BOLD_ITALIC
    assert tt2ps(document_fonts.SANS, 0, 1) == document_fonts.ITALIC


def test_pdf_embeds_dejavu_only_and_draws_french_and_technical_text() -> None:
    markdown = (FIXTURES / "reference-runbook.md").read_text(encoding="utf-8")
    data = export(markdown, "pdf")
    # G03-1b: *italique* is printed with the true oblique face, nothing else is added.
    assert pdf_fonts(data) == {
        "DejaVuSans", "DejaVuSans-Bold", "DejaVuSans-Oblique", "DejaVuSansMono",
    }
    text = pdf_text(data)
    for sample in ("Échec constaté", "≤ 1500", "≥ 9000", "21 °C ± 1", "client → pare-feu",
                   "✓", "✗", "├── system-connections/", "└── 90-dns.conf"):
        assert sample in text


@pytest.mark.parametrize(("markdown", "code", "where"), [
    ("# T\n\nBravo 漢 fin\n", "U+6F22", "ligne 3, colonne 7"),
    ("# T\n\nRenard 🦊 fin\n", "U+1F98A", "ligne 3, colonne 8"),
    ("# T\n\n```\nok ✔️\n```\n", "U+FE0F", "ligne 4, colonne 5"),
    ("# T\n\n```\nfamille 👨‍👩‍👧\n```\n", "U+1F468", "ligne 4, colonne 9"),
])
def test_unprintable_character_is_refused_with_code_point_and_place(
    markdown: str, code: str, where: str,
) -> None:
    with pytest.raises(RenderRefused) as refused:
        export(markdown, "pdf")
    message = str(refused.value)
    assert refused.value.category == "typographie"
    assert code in message and where in message and "DOCX" in message
    # DOCX and ODT keep every code point of the source, selectors and joiners included.
    for kind, member in (("docx", "word/document.xml"), ("odt", "content.xml")):
        with zipfile.ZipFile(io.BytesIO(export(markdown, kind))) as archive:
            xml = archive.read(member).decode()
        special = [c for c in markdown if ord(c) > 0x2000]
        assert special and all(c in xml for c in special)


def test_composed_sequences_print_without_loss() -> None:
    markdown = "# T\n\nCafé composé : e\u0301 ; ✔\ufe0f validé ; jointure a\u200db.\n"
    data = export(markdown, "pdf")
    assert "Café" in pdf_text(data)
    with zipfile.ZipFile(io.BytesIO(export(markdown, "odt"))) as archive:
        assert "e\u0301" in archive.read("content.xml").decode()


@pytest.mark.parametrize("kind", PRINT)
def test_xml_forbidden_control_is_refused_in_every_format(kind: str) -> None:
    with pytest.raises(RenderRefused, match="U\\+0001"):
        export("# T\n\ntexte \x01 contrôle\n", kind)


# --- Code blocks -------------------------------------------------------------------


def test_segments_fold_without_adding_or_dropping_characters() -> None:
    line = "sudo podman run --rm " + "--opt valeur " * 30 + "image:1.4.2"
    pieces = segments(line, 300, lambda _character: 5.0)
    assert len(pieces) > 1 and "".join(pieces) == line
    assert all(len(piece) <= 60 for piece in pieces)


def test_code_block_splits_long_blocks_and_keeps_short_ones_together() -> None:
    short = code_block("\n".join(f"ligne {i}" for i in range(8)))
    short.wrap(480, 1000)
    assert short.split(480, 40) == []
    long = code_block("\n".join(f"ligne {i}" for i in range(300)))
    long.wrap(480, 1000)
    head, tail = long.split(480, 300)
    assert len(head.rows) + len(tail.rows) == 300


def test_code_sample_is_monospace_folded_and_complete() -> None:
    markdown = (FIXTURES / "code-and-tables.md").read_text(encoding="utf-8")
    data = export(markdown, "pdf")
    assert "DejaVuSansMono" in pdf_fonts(data)
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) >= 4
    text = squeeze(pdf_text(data))
    for fence in re.findall(r"```[a-z]*\n(.*?)```", markdown, re.S):
        for line in fence.splitlines():
            assert squeeze(line) in text  # folding adds no character to any command
    layout = reader.pages[0].extract_text(extraction_mode="layout")
    assert re.search(r"\n {8,}if ! ssh -o BatchMode=yes", layout)  # indentation kept


@pytest.mark.parametrize("kind", PRINT)
def test_code_and_table_sample_renders(kind: str) -> None:
    markdown = (FIXTURES / "code-and-tables.md").read_text(encoding="utf-8")
    assert export(markdown, kind)


def test_multipage_table_repeats_its_header() -> None:
    markdown = (FIXTURES / "code-and-tables.md").read_text(encoding="utf-8")
    pages = PdfReader(io.BytesIO(export(markdown, "pdf"))).pages
    with_rows = [page.extract_text() for page in pages if "VLAN" in page.extract_text()]
    assert len(with_rows) >= 2 and all("Hôte" in page and "État" in page for page in with_rows)


def test_docx_and_odt_tables_repeat_their_header_in_both_paths() -> None:
    markdown = (FIXTURES / "code-and-tables.md").read_text(encoding="utf-8")
    spec = spec_with([block("table", "t", headers=["A", "B"], rows=[["1", "2"]] * 3)])
    for data in (export(markdown, "docx"), export_spec(spec, "docx")):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            assert "<w:tblHeader/>" in archive.read("word/document.xml").decode()
    for data in (export(markdown, "odt"), export_spec(spec, "odt")):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            assert "<table:table-header-rows>" in archive.read("content.xml").decode()


def test_contract_table_with_long_cells_splits_rows() -> None:
    cell = ("jalon " * 200)[: document_limits.CONTRACT_TABLE_CELL_CHARS]
    blocks = [block("table", "tableau", headers=[f"C{i}" for i in range(6)],
                    rows=[[cell] * 6 for _ in range(4)])]
    data = export_spec(spec_with(blocks), "pdf")
    assert squeeze(pdf_text(data)).count("jalon") == 24 * cell.count("jalon")


# --- Diagnostics ----------------------------------------------------------------------


def test_unexpected_engine_error_is_chained_and_does_not_blame_the_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing(*_args: Any, **_kwargs: Any) -> bytes:
        raise TypeError("panne simulée")

    monkeypatch.setattr(document_exports, "_docx", failing)
    with pytest.raises(RenderRefused) as refused:
        export("# T\n\nTexte.\n", "docx")
    assert refused.value.category == "moteur"
    assert isinstance(refused.value.__cause__, TypeError)
    assert "ne la corrige pas forcément" in str(refused.value)


def test_size_refusals_keep_their_message_through_the_agent_tool(tmp_path: Path) -> None:
    content = "# T\n\n" + "\n\n".join(f"p{i}" for i in range(600))
    with pytest.raises(RenderRefused, match="500 blocs"):
        file_artifacts.produce(tmp_path, "redacteur-pedagogique", {
            "format": "markdown", "content": content, "filename": "long.md",
            "exports": ["pdf"],
        })


def test_rendering_is_deterministic() -> None:
    markdown = (FIXTURES / "code-and-tables.md").read_text(encoding="utf-8")
    for kind in PRINT:
        assert export(markdown, kind) == export(markdown, kind)
    spec = _a01_source()
    assert export_spec(spec, "pdf") == export_spec(copy.copy(spec), "pdf")


# --- Contre-audit M1 : one logical link, however many lines it takes ----------------

LONG_LABEL = (
    "Retour à la section consacrée aux procédures de restauration du serveur de "
    "production après une interruption de service prolongée"
)


def _link_parts(*links: tuple[str, str]) -> list[tuple[str, Any]]:
    return [
        ("anchor", "a"), ("h1", "Chapitre A"), ("anchor", "b"),
        ("h1", "Chapitre B"), *(("internal-link", link) for link in links),
    ]


@pytest.mark.parametrize("label", ["Court", LONG_LABEL, " ".join([LONG_LABEL] * 5)],
                         ids=["une-ligne", "deux-lignes", "plusieurs-lignes"])
@pytest.mark.parametrize("kind", PRINT)
def test_a_wrapped_link_stays_one_link(label: str, kind: str) -> None:
    data = render_print(_link_parts((label, "a")), kind)
    assert inspect(data, kind) | {"destinations": 0} == {
        "links": 1, "broken": 0, "destinations": 0,
    } | ({"duplicates": 0} if kind != "pdf" else {})
    if kind == "pdf":
        annotation = PdfReader(io.BytesIO(data)).pages[0]["/Annots"][0].get_object()
        assert annotation["/Contents"] == label  # one annotation carries the whole label


def test_atlas_link_of_129_characters_renders_in_every_format() -> None:
    spec = json.loads(ATLAS.read_text(encoding="utf-8"))
    assert spec["blocks"][0]["text"] != spec["title"] and len(LONG_LABEL) == 129
    spec["blocks"].append(block("link", "retour", text=LONG_LABEL, target="intro"))
    for kind in PRINT:
        report = inspect(export_spec(json.dumps(spec, ensure_ascii=False), kind), kind)
        assert report["links"] == 1 and report["broken"] == 0


@pytest.mark.parametrize("kind", PRINT)
def test_several_links_to_one_and_to_distinct_destinations(kind: str) -> None:
    links = (("Vers A", "a"), (LONG_LABEL, "a"), ("Vers B", "b"), (LONG_LABEL, "b"),
             ("Encore A", "a"))
    data = render_print(_link_parts(*links), kind)
    assert inspect(data, kind)["links"] == 5
    with pytest.raises(RenderRefused, match="n'atteint pas"):
        # The same file checked against swapped targets: a misdirected link is caught.
        verify(data, kind, _link_parts(("Vers A", "b"), *links[1:]))


def _rewrite_annotations(data: bytes, change: Any) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    page = writer.pages[0]
    page[NameObject("/Annots")] = ArrayObject(change(list(page["/Annots"]), writer))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_orphan_or_missing_annotation_is_refused() -> None:
    parts = _link_parts(("Vers A", "a"), (LONG_LABEL, "b"))
    data = render_print(parts, "pdf")
    verify(data, "pdf", parts)

    def orphan(annotations: list[Any], writer: PdfWriter) -> list[Any]:
        dead = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([NumberObject(0)] * 4),
            NameObject("/Dest"): TextStringObject("nulle-part"),
        })
        return [*annotations, writer._add_object(dead)]

    def duplicate(annotations: list[Any], _writer: PdfWriter) -> list[Any]:
        return [*annotations, annotations[0]]

    def drop(annotations: list[Any], _writer: PdfWriter) -> list[Any]:
        return annotations[:1]

    for change, reason in ((orphan, "sans destination"), (duplicate, "en trop"),
                           (drop, "manquant")):
        with pytest.raises(RenderRefused, match=reason):
            verify(_rewrite_annotations(data, change), "pdf", parts)


# --- Contre-audit M2 : extracted text equals the source -----------------------------


def test_text_beyond_the_bmp_is_extracted_exactly(caplog: pytest.LogCaptureFixture) -> None:
    line = ("Été ≤ ≥ ≠ ± ° → ✓ ✗ µs 25 € — Cafe\u0301 ✔\ufe0f a\u200db "
            "Test 😀 fin 𐌀 ☃")
    with caplog.at_level("WARNING"):
        data = export("# Titre\n\n" + line + "\n", "pdf")
        assert line in PdfReader(io.BytesIO(data)).pages[0].extract_text()
    assert not [record for record in caplog.records if "hex" in record.getMessage()]


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler-utils absent")
def test_poppler_extracts_the_same_text(tmp_path: Path) -> None:
    pdf = tmp_path / "texte.pdf"
    pdf.write_bytes(export("Test 😀 fin 𐌀\n", "pdf"))
    extracted = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True,
                               text=True, check=True).stdout
    assert "Test 😀 fin 𐌀" in extracted


def test_to_unicode_cmap_writes_surrogate_pairs_and_keeps_bmp_output() -> None:
    from reportlab.pdfbase import ttfonts

    document_fonts.register()
    assert "<00> <D83DDE00>" in ttfonts.makeToUnicodeCMap("F", [0x1F600])
    subset = [0x20, 0x41, 0xE9, 0x2192, 0x2713, 0xFE0F, 0xFFFD]
    for original in document_fonts._REPLACED:  # ReportLab's own, where it was replaced
        assert original("F", subset) == document_fonts.to_unicode_cmap("F", subset)  # type: ignore[operator]


def test_astral_characters_are_refused_when_extraction_cannot_be_faithful(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document_fonts.register()
    monkeypatch.setattr(document_fonts, "_ASTRAL_TEXT", False)
    with pytest.raises(RenderRefused, match="U\\+1F600"):
        export("Test 😀 fin\n", "pdf")
    assert export("Test é → ✓ fin\n", "pdf")
