"""Offline, synthetic Atlas checks; never certify Office or native workstations."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from importlib import import_module
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring
from PIL import Image
from pypdf import PdfReader

from clawfedora.document_bundle import build_deck_bundle, build_spec_bundle, build_workbook_bundle

_PDFTOPPM = Path("/usr/bin/pdftoppm")
_LIMIT = 12
_ODT_NS = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_SHEET_NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_CHECKOUT = re.compile(r"[0-9a-f]{40}")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(f"Atlas : {message}")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _artifact_hashes(out: Path, manifests: dict[str, dict[str, Any]]) -> dict[str, str]:
    expected = {
        "print": {"atlas-guide.json", "atlas-guide.pdf", "atlas-guide.docx", "atlas-guide.odt"},
        "deck": {"atlas-deck.json", "atlas-deck.pptx"},
        "workbook": {"atlas-workbook.json", "atlas-workbook.xlsx"},
    }
    hashes: dict[str, str] = {}
    for kind, bundle in manifests.items():
        declared = bundle["exports"]
        _require(set(declared) == expected[kind], f"liste d'exports inattendue ({kind})")
        for name, digest in declared.items():
            _require(_digest(out / name) == digest, f"empreinte divergente ({name})")
            hashes[name] = digest
    return hashes


def _odt_text(element: Element) -> str:
    if element.tag == f"{_ODT_NS}s":
        return " " * int(element.get(f"{_ODT_NS}c", "1"))
    return (element.text or "") + "".join(
        _odt_text(child) + (child.tail or "") for child in element
    )


def _print_checks(out: Path) -> int:
    pdf = PdfReader(out / "atlas-guide.pdf", strict=True)
    count = len(pdf.pages)
    _require(0 < count <= _LIMIT, "pagination PDF hors budget")
    _require(
        "Découvrir Atlas" in " ".join(page.extract_text() for page in pdf.pages),
        "titre absent du PDF",
    )
    docx = import_module("docx").Document(out / "atlas-guide.docx")
    _require(any(p.text == "Découvrir Atlas" for p in docx.paragraphs), "titre absent du DOCX")
    _require(bool(docx.tables), "tableau absent du DOCX")
    with zipfile.ZipFile(out / "atlas-guide.odt") as odt:
        office = fromstring(odt.read("content.xml"), forbid_dtd=True)
        headings = [_odt_text(node) for node in office.iter(f"{_ODT_NS}h")]
        _require("Découvrir Atlas" in headings, "titre absent de l'ODT")
    return count


def _deck_checks(out: Path, fixture: Path) -> int:
    expected = json.loads(fixture.read_text(encoding="utf-8"))["slides"]
    deck = import_module("pptx").Presentation(out / "atlas-deck.pptx")
    _require(len(deck.slides) == len(expected), "nombre de diapositives divergent")
    ratio = deck.slide_width / deck.slide_height
    _require(abs(ratio - 16 / 9) < 0.001, "présentation hors format 16:9")
    for slide, reference in zip(deck.slides, expected, strict=True):
        texts = [shape.text for shape in slide.shapes if shape.has_text_frame]
        _require(reference["title"] in texts, "titre de diapositive absent")
        _require(
            slide.has_notes_slide
            and reference["notes"] in slide.notes_slide.notes_text_frame.text,
            "note de présentation absente",
        )
    return len(deck.slides)


def _workbook_checks(out: Path, fixture: Path, receipt: dict[str, Any]) -> int:
    expected = json.loads(fixture.read_text(encoding="utf-8"))["sheets"]
    formulas = sum(len(sheet["summary"]) for sheet in expected)
    with zipfile.ZipFile(out / "atlas-workbook.xlsx") as xlsx:
        root = fromstring(xlsx.read("xl/workbook.xml"), forbid_dtd=True)
        names = [e.attrib.get("name") for e in root.findall("s:sheets/s:sheet", _SHEET_NS)]
        _require(names == [sheet["name"] for sheet in expected], "feuilles divergentes")
        actual = sum(
            len(fromstring(xlsx.read(f"xl/worksheets/sheet{i}.xml"), forbid_dtd=True)
                .findall(".//s:f", _SHEET_NS))
            for i in range(1, len(expected) + 1)
        )
        _require(actual == formulas == receipt["formulas_verified"], "agrégats non vérifiés")
    return formulas


def _ink_count(image: Image.Image) -> int:
    """Count pixels darker than the fixed luminance threshold, not text glyphs."""
    return sum(image.histogram()[:224])


def _page_signals(image: Image.Image) -> dict[str, Any]:
    """Advisory measurements only; a decorative page can legitimately trigger them."""
    gray = image.convert("L")
    width, height = gray.size
    _require(width >= 50 and height >= 50, "rendu trop petit pour les mesures")
    total = width * height
    ink = _ink_count(gray)
    # Exclude usual headers, footers and margins for a rough body-density probe.
    left, top = width // 20, height // 8
    body = gray.crop((left, top, width - left, height - top))
    body_density = _ink_count(body) / (body.width * body.height)
    x, y = width // 50, height // 50
    interior = gray.crop((x, y, width - x, height - y))
    edge_density = (ink - _ink_count(interior)) / (
        total - interior.width * interior.height
    )
    alerts: list[str] = []
    if body_density < 0.002:
        alerts.append("BODY_SPARSE")
    if body_density > 0.45:
        alerts.append("BODY_DENSE")
    if edge_density > 0.01:
        alerts.append("EDGE_INK")
    return {
        "width": width, "height": height,
        "ink_ratio": round(ink / total, 6),
        "body_ink_ratio": round(body_density, 6),
        "edge_ink_ratio": round(edge_density, 6),
        "alerts": alerts,
    }


def _render_pdf(out: Path, pages: int, *, pdf: Path | None = None) -> dict[str, Any]:
    if not _PDFTOPPM.is_file():
        return {"state": "UNAVAILABLE", "reason": "pdftoppm absent"}
    _require(0 < pages <= _LIMIT, "pagination du rendu hors budget")
    source = out / "atlas-guide.pdf" if pdf is None else pdf
    _require(source.parent == out and source.is_file() and not source.is_symlink(),
             "PDF généré attendu dans le dossier de recette")
    _require(not any(out.glob("page-*.png")), "dossier de rendu déjà utilisé")
    try:
        # Fixed executable and arguments, generated document only, no shell.
        subprocess.run(
            [str(_PDFTOPPM), "-f", "1", "-l", str(pages), "-r", "72", "-png",
             str(source), str(out / "page")],
            cwd=out, env={"PATH": "/usr/bin:/bin", "HOME": str(out), "LC_ALL": "C"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=30, check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError("Atlas : échec du rendu PDF local") from exc
    images = sorted(out.glob("page-*.png"))
    _require(len(images) == pages, "nombre de pages rendues divergent")
    digests: dict[str, str] = {}
    signals: dict[str, dict[str, Any]] = {}
    for path in images:
        _require(path.is_file() and not path.is_symlink(), "rendu PDF non régulier")
        _require(path.stat().st_size <= 2_000_000, "rendu PDF trop lourd")
        with Image.open(path) as image:
            _require(image.format == "PNG" and image.width * image.height <= 2_000_000,
                     "dimensions ou format de rendu invalide")
            colors = image.convert("L").getcolors(256)
            _require(bool(colors and len(colors) > 1), "page rendue uniforme")
            signals[path.name] = _page_signals(image)
        digests[path.name] = _digest(path)
    return {
        "state": "RENDERED", "renderer": "pdftoppm", "images_sha256": digests,
        "page_signals": signals, "visual_quality": "NOT_EVALUATED",
    }


def run_atlas(root: Path, *, render_pdf: bool = False) -> dict[str, Any]:
    """Build the real bundle outputs from the three versioned synthetic fixtures."""
    inputs = root / "docs" / "editorial-demo"
    guide = inputs / "atlas-document-spec.json"
    deck = inputs / "atlas-deck.json"
    workbook = inputs / "atlas-workbook.json"
    with tempfile.TemporaryDirectory(prefix="clawfedora-atlas-g1-") as directory:
        out = Path(directory)
        manifests = {
            "print": build_spec_bundle(guide, out, "atlas-guide", apply=True),
            "deck": build_deck_bundle(deck, out, "atlas-deck", apply=True),
            "workbook": build_workbook_bundle(workbook, out, "atlas-workbook", apply=True),
        }
        hashes = _artifact_hashes(out, manifests)
        pages = _print_checks(out)
        slides = _deck_checks(out, deck)
        formulas = _workbook_checks(out, workbook, manifests["workbook"]["calculation_receipt"])
        return {
            "schema": 1,
            "scenario": "atlas-synthetic",
            "structural_checks": "PASS",
            "inputs_sha256": {p.name: _digest(p) for p in (guide, deck, workbook)},
            "artifacts_sha256": hashes,
            "pdf_pages": pages,
            "pptx_slides": slides,
            "xlsx_cached_formulas_verified": formulas,
            "pdf_render": _render_pdf(out, pages) if render_pdf else {"state": "NOT_REQUESTED"},
            "office_native": "NOT_RUN",
            "human_review": "NOT_RUN",
            "vision_model_review": "NOT_RUN",
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--commit", help="révision exacte déclarée par l'opérateur (facultative)")
    parser.add_argument("--render-pdf", action="store_true", help="rendu PDF local optionnel")
    args = parser.parse_args(argv)
    try:
        if args.commit is not None and _CHECKOUT.fullmatch(args.commit) is None:
            raise ValueError("Atlas : révision déclarée invalide")
        result = run_atlas(args.root, render_pdf=args.render_pdf)
        result["declared_commit"] = args.commit
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"ATLAS_G1_REFUSED: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
