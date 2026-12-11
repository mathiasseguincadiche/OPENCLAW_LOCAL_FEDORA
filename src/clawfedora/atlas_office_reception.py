"""Rehearse Writer, Impress and Calc on synthetic Atlas outputs only."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader

from clawfedora.document_bundle import build_deck_bundle, build_spec_bundle, build_workbook_bundle
from clawfedora.document_reception import _render_pdf

_MAIN = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_SHEET = "xl/worksheets/sheet1.xml"
_EXPECTED = {"B9": ("SUM(B5:B7)", "36.75"), "B10": ("AVERAGE(B5:B7)", "12.25")}
_PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
  <item oor:path="/org.openoffice.Office.Calc/Formula/Load">
    <prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop>
  </item>
</oor:items>
"""
_PDF_MAX = 8_000_000


def _check(condition: bool, label: str) -> None:
    if not condition:
        raise ValueError(f"Atlas Office : {label}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _formula_cache(path: Path) -> dict[str, tuple[str, str]]:
    with ZipFile(path) as book:
        sheet = fromstring(book.read(_SHEET), forbid_dtd=True)
    records: dict[str, tuple[str, str]] = {}
    for cell in sheet.findall(".//x:sheetData/x:row/x:c", _MAIN):
        formula = cell.findtext("x:f", None, _MAIN)
        if formula is not None:
            value = cell.findtext("x:v", "", _MAIN)
            records[cell.attrib["r"]] = (formula, value)
    return records


def _erase_cache(original: Path, changed: Path) -> None:
    _check(_formula_cache(original) == _EXPECTED, "valeurs Atlas initiales inattendues")
    with ZipFile(original) as book, ZipFile(changed, "x", ZIP_DEFLATED) as probe:
        for name in book.namelist():
            data = book.read(name)
            if name == _SHEET:
                data, edits = re.subn(rb"(</f><v>)[^<]*(</v>)", rb"\g<1>0\2", data)
                _check(edits == len(_EXPECTED), "nombre de cellules sondes divergent")
            probe.writestr(name, data)
    expected_zero = {ref: (f, "0") for ref, (f, _) in _EXPECTED.items()}
    _check(_formula_cache(changed) == expected_zero, "remise à zéro non vérifiée")


def _office(bindir: str, root: Path, *args: str) -> str:
    profile = root / "profile"
    env = {
        "HOME": str(root), "TMPDIR": str(root / "tmp"), "XDG_CACHE_HOME": str(root / "cache"),
        "PATH": "/usr/bin:/bin", "SAL_USE_VCLPLUGIN": "svp", "LC_ALL": "C.UTF-8",
    }
    try:
        p = subprocess.run(
            [bindir, f"-env:UserInstallation={profile.as_uri()}", "--headless", *args],
            cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=True, timeout=100,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Atlas Office : exécution LibreOffice interrompue") from exc
    return p.stdout.strip()


def _convert(binary: str, stage: Path, src: Path, where: str, kind: str) -> Path:
    out = stage / where
    out.mkdir()
    _office(binary, stage, "--convert-to", kind, "--outdir", str(out), str(src))
    path = out / f"{src.stem}.{kind.split(':', 1)[0]}"
    _check(path.is_file() and 0 < path.stat().st_size <= _PDF_MAX, "sortie native absente ou vide")
    return path


def _pdf(path: Path, titles: list[str], *, slides: bool = False) -> dict[str, Any]:
    doc = PdfReader(path, strict=True)
    count = len(doc.pages)
    _check(0 < count <= 12, "pagination native hors limites")
    bodies = [" ".join(page.extract_text().split()) for page in doc.pages]
    if slides:
        _check(count == len(titles), "nombre de pages Impress divergent")
        for page, title, text in zip(doc.pages, titles, bodies, strict=True):
            ratio = float(page.mediabox.width) / float(page.mediabox.height)
            _check(abs(ratio - 16 / 9) < 0.02 and title in text, "titre ou format Impress divergent")
    else:
        _check(all(title in " ".join(bodies) for title in titles), "titre Writer absent")
    return {"pages": count, "sha256": _sha(path)}


def run_office(root: Path, *, render_pdf: bool = False) -> dict[str, Any]:
    binary = shutil.which("libreoffice") or shutil.which("soffice")
    if binary is None:
        return {"office_native": "UNAVAILABLE", "human_review": "NOT_RUN",
                "reason": "LibreOffice absent"}
    binary = str(Path(binary).absolute())
    fixtures = root / "docs" / "editorial-demo"
    with tempfile.TemporaryDirectory(prefix="atlas-office-g2-") as directory:
        stage = Path(directory)
        for sub in ("tmp", "cache", "profile/user"):
            (stage / sub).mkdir(mode=0o700, parents=True)
        (stage / "profile/user/registrymodifications.xcu").write_text(_PROFILE, encoding="utf-8")
        version = _office(binary, stage, "--version")
        _check("LibreOffice" in version, "version du moteur indéterminée")
        build_spec_bundle(fixtures / "atlas-document-spec.json", stage, "atlas-guide", apply=True)
        build_deck_bundle(fixtures / "atlas-deck.json", stage, "atlas-deck", apply=True)
        build_workbook_bundle(fixtures / "atlas-workbook.json", stage, "atlas-workbook", apply=True)
        titles = ["Atlas — Guide de découverte", "Découvrir Atlas"]
        renders: dict[str, Any] = {}
        for ext in ("docx", "odt"):
            source = stage / f"atlas-guide.{ext}"
            converted = _convert(binary, stage, source, ext, "pdf:writer_pdf_Export")
            renders[ext] = _pdf(converted, titles)
            if render_pdf:
                renders[ext]["pdf_render"] = _render_pdf(
                    converted.parent, renders[ext]["pages"], pdf=converted,
                )
        deck_spec = json.loads((fixtures / "atlas-deck.json").read_text(encoding="utf-8"))
        converted = _convert(
            binary, stage, stage / "atlas-deck.pptx", "pptx", "pdf:impress_pdf_Export",
        )
        renders["pptx"] = _pdf(
            converted, [slide["title"] for slide in deck_spec["slides"]], slides=True,
        )
        if render_pdf:
            renders["pptx"]["pdf_render"] = _render_pdf(
                converted.parent, renders["pptx"]["pages"], pdf=converted,
            )
        synthetic = stage / "atlas-recalc.xlsx"
        _erase_cache(stage / "atlas-workbook.xlsx", synthetic)
        recalculated = _convert(binary, stage, synthetic, "calc", "xlsx:Calc MS Excel 2007 XML")
        _check(_formula_cache(recalculated) == _EXPECTED, "Calc n'a pas recalculé les valeurs")
        return {
            "schema": 1, "scenario": "atlas-synthetic", "office_native": "PASS",
            "libreoffice": version, "renders": renders,
            "calc": {"formulas_recomputed": len(_EXPECTED), "sha256": _sha(recalculated)},
            "human_review": "NOT_RUN", "vision_model_review": "NOT_RUN",
            "target_workstation": "NOT_TESTED",
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--require-office", action="store_true")
    parser.add_argument("--render-pdf", action="store_true", help="signaux visuels Poppler")
    args = parser.parse_args(argv)
    try:
        result = run_office(args.root.absolute(), render_pdf=args.render_pdf)
        if args.require_office and result["office_native"] != "PASS":
            raise ValueError("Atlas Office : LibreOffice requis")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"ATLAS_G2_REFUSED: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
