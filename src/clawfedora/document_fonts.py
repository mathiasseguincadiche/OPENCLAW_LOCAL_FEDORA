"""Embedded PDF fonts with verified bytes and explicit glyph coverage (G03-1a).

DejaVu 2.37 comes unmodified from the upstream release archive
``dejavu-fonts-ttf-2.37.tar.bz2`` (GitHub ``dejavu-fonts/dejavu-fonts``, release
``version_2_37``, SHA-256 fa9ca4d13871dd122f61258a80d01751d603b4d3ee14095d65453b4e846e17d7);
see ``fonts/SOURCE.txt``. Licence: ``fonts/LICENSE-DejaVu.txt`` (Bitstream Vera terms,
DejaVu changes in the public domain). Rendering reads only these packaged files: no
system font and no download is ever used.

No character is removed or replaced. A character that the selected face cannot draw
refuses the PDF with its code point, so a reader never sees an empty box or a silent
substitute; DOCX and ODT keep the text as is and let the office suite choose a font.
"""
from __future__ import annotations

import hashlib
import threading
import unicodedata
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "fonts"
# Internal ReportLab names → (file, SHA-256 of the upstream file).
FONTS = {
    "ClawSans": ("DejaVuSans.ttf",
                 "7da195a74c55bef988d0d48f9508bd5d849425c1770dba5d7bfc6ce9ed848954"),
    "ClawSansBold": ("DejaVuSans-Bold.ttf",
                     "e6476c1b80502924294eed40894c5b18e06c181444ca953e5334262df9c27724"),
    "ClawSansItalic": ("DejaVuSans-Oblique.ttf",
                       "4af75fa16ee6d3ad43e1ecec41862c24954af26a55c6bb1ebb27bd486a50f5f4"),
    "ClawSansBoldItalic": ("DejaVuSans-BoldOblique.ttf",
                           "eb436dca0c2594b73d8b603b892e374fdfd8d885d25ffb4f18df4c4c0b49e50f"),
    "ClawMono": ("DejaVuSansMono.ttf",
                 "b4a6c3e4faab8773f4ff761d56451646409f29abedd68f05d38c2df667d3c582"),
}
LICENSE_SHA256 = "7a083b136e64d064794c3419751e5c7dd10d2f64c108fe5ba161eae5e5958a93"
SANS, BOLD, ITALIC, BOLD_ITALIC, MONO = (
    "ClawSans", "ClawSansBold", "ClawSansItalic", "ClawSansBoldItalic", "ClawMono",
)
# Layout controls, never drawn: a line break and, in code, a tab expanded to its stop.
LAYOUT = frozenset("\n\t")
_LOCK = threading.Lock()
_COVERAGE: dict[str, frozenset[int]] = {}


def register() -> None:
    """Verify every font file once, then register the family with ReportLab."""
    from reportlab.lib.fonts import addMapping  # type: ignore[import-untyped]
    from reportlab.pdfbase import pdfmetrics  # type: ignore[import-untyped]
    from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-untyped]

    with _LOCK:
        if len(_COVERAGE) == len(FONTS):
            return
        licence = FONT_DIR / "LICENSE-DejaVu.txt"
        data = licence.read_bytes() if licence.is_file() and not licence.is_symlink() else b""
        if hashlib.sha256(data).hexdigest() != LICENSE_SHA256:
            raise ValueError("polices d'impression : licence DejaVu modifiée ou absente")
        faces = {}
        for name, (file, digest) in FONTS.items():
            path = FONT_DIR / file
            data = path.read_bytes() if path.is_file() and not path.is_symlink() else b""
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"polices d'impression : {file} absente ou modifiée")
            faces[name] = TTFont(name, path)
        for name, font in faces.items():
            pdfmetrics.registerFont(font)
            # Glyph 0 is .notdef, the empty box: a character mapped to it is not covered.
            _COVERAGE[name] = frozenset(
                code for code, glyph in font.face.charToGlyph.items() if glyph
            )
        for bold, italic, name in (
            (0, 0, SANS), (1, 0, BOLD), (0, 1, ITALIC), (1, 1, BOLD_ITALIC),
        ):
            addMapping(SANS, bold, italic, name)
        for bold, italic in ((0, 0), (1, 0), (0, 1), (1, 1)):
            addMapping(MONO, bold, italic, MONO)


def missing(text: str, font: str) -> list[str]:
    """Distinct characters of ``text`` that ``font`` cannot draw, in reading order."""
    register()
    coverage = _COVERAGE[font]
    return list(dict.fromkeys(
        c for c in text if c not in LAYOUT and ord(c) not in coverage
    ))


def describe(character: str) -> str:
    name = unicodedata.name(character, "")
    category = unicodedata.category(character)
    invisible = category in {"Mn", "Me"} or category[0] in {"C", "Z"}
    shown = "" if invisible else f" « {character} »"
    return f"U+{ord(character):04X}{shown}" + (f" {name}" if name else "")
