"""Operator-only PDF rendering of a generated deck; no imported Office files."""

from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from pypdf import PdfReader

OFFICE = Path("/usr/bin/libreoffice")
MAX_PDF_BYTES = 25_000_000
MAX_PPTX_BYTES = 12_000_000
TIMEOUT = 90


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def inspect_pdf(data: bytes, titles: list[str]) -> dict[str, Any]:
    """Structural checks only: no claim about clipping, appearance or correctness."""
    if not 0 < len(data) <= MAX_PDF_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("PDF absent, invalide ou hors limites")
    if not 2 <= len(titles) <= 20:
        raise ValueError("nombre de diapositives attendu invalide")
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted or len(reader.pages) != len(titles):
            raise ValueError("PDF chiffré ou nombre de pages divergent")
        for index, (page, title) in enumerate(zip(reader.pages, titles, strict=True), 1):
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            if (
                width <= 0 or height <= 0 or abs(width / height - 16 / 9) > 0.02
                or page.rotation % 360 != 0
            ):
                raise ValueError(f"PDF page {index} : format 16:9 attendu")
            if _normalized(title) not in _normalized(page.extract_text() or ""):
                raise ValueError(f"PDF page {index} : titre attendu non retrouvé")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("structure PDF illisible") from exc
    return {
        "pages": len(titles),
        "titles_verified": len(titles),
        "aspect_ratio": "16:9",
        "verdict": "STRUCTURE_VALID",
        "visual_qualification": False,
        "pdf_sha256": hashlib.sha256(data).hexdigest(),
    }


def _convert(pptx: bytes) -> tuple[bytes, str]:
    if not OFFICE.is_file():
        raise ValueError("LibreOffice Impress requis pour l'option PDF")
    if not 0 < len(pptx) <= MAX_PPTX_BYTES:
        raise ValueError("PPTX hors limites pour conversion")
    with tempfile.TemporaryDirectory(prefix="clawfedora-office-") as directory:
        root = Path(directory)
        source = root / "presentation.pptx"
        source.write_bytes(pptx)
        profile = root / "profile"
        output = root / "presentation.pdf"
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(root),
            "TMPDIR": str(root),
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_CACHE_HOME": str(root / "cache"),
            "XDG_DATA_HOME": str(root / "data"),
            "LANG": "C.UTF-8",
        }
        options = {
            "ExportNotesPages": {"type": "boolean", "value": "false"},
            "ExportOnlyNotesPages": {"type": "boolean", "value": "false"},
            "ExportNotes": {"type": "boolean", "value": "false"},
            "ExportHiddenSlides": {"type": "boolean", "value": "false"},
        }
        prefix = [str(OFFICE), f"-env:UserInstallation={profile.as_uri()}", "--headless"]
        try:
            version = subprocess.run(
                [*prefix, "--version"], env=env, cwd=root, capture_output=True,
                timeout=15, check=True, text=True,
            ).stdout.strip()
            if not re.fullmatch(r"LibreOffice [\w.+(): -]{1,150}", version):
                raise ValueError("version LibreOffice illisible")
            subprocess.run(
                [*prefix, "--nologo", "--nodefault", "--norestore",
                 "--convert-to", "pdf:impress_pdf_Export:" + json.dumps(options),
                 "--outdir", str(root), str(source)],
                env=env, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=TIMEOUT, check=True,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise ValueError("conversion LibreOffice refusée ou interrompue") from exc
        if output.is_symlink() or not output.is_file() or output.stat().st_size > MAX_PDF_BYTES:
            raise ValueError("conversion sans PDF régulier dans le budget")
        with output.open("rb") as handle:
            data = handle.read(MAX_PDF_BYTES + 1)
        return data, version


def convert_generated_deck(
    pptx: bytes, deck: dict[str, Any],
) -> tuple[bytes, dict[str, Any]]:
    """Called only by the operator bundle after generating its own PPTX."""
    data, version = _convert(pptx)
    titles = [str(item["title"]) for item in deck["slides"]]
    report = inspect_pdf(data, titles)
    return data, {
        **report,
        "engine": version,
        "pptx_sha256": hashlib.sha256(pptx).hexdigest(),
        "notes_export_requested": False,
        "publication_approved": False,
    }
