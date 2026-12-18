"""Embedded print fonts with verified bytes and explicit glyph coverage (G03-1).

DejaVu 2.37 comes from the upstream release archive
``dejavu-fonts-ttf-2.37.tar.bz2`` (GitHub ``dejavu-fonts/dejavu-fonts``, tag
``version_2_37``, SHA-256 fa9ca4d13871dd122f61258a80d01751d603b4d3ee14095d65453b4e846e17d7).
Licence: ``fonts/LICENSE-DejaVu.txt`` (Bitstream Vera terms, DejaVu changes in the
public domain). The PDF never falls back silently: a character that the selected
font cannot draw is refused with its code point.
"""
from __future__ import annotations

import hashlib
import threading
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
    "ClawMono": ("DejaVuSansMono.ttf",
                 "b4a6c3e4faab8773f4ff761d56451646409f29abedd68f05d38c2df667d3c582"),
}
LICENSE_SHA256 = "7a083b136e64d064794c3419751e5c7dd10d2f64c108fe5ba161eae5e5958a93"
SANS, BOLD, ITALIC, MONO = "ClawSans", "ClawSansBold", "ClawSansItalic", "ClawMono"
# Presentation selectors and joiners change no glyph in these fonts; they are dropped.
IGNORABLE = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0xFE0E, 0xFE0F})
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
        if hashlib.sha256(licence.read_bytes()).hexdigest() != LICENSE_SHA256:
            raise ValueError("polices d'impression : licence DejaVu modifiée ou absente")
        for name, (file, digest) in FONTS.items():
            path = FONT_DIR / file
            data = path.read_bytes() if path.is_file() and not path.is_symlink() else b""
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"polices d'impression : {file} absente ou modifiée")
            font = TTFont(name, path)
            pdfmetrics.registerFont(font)
            _COVERAGE[name] = frozenset(font.face.charToGlyph)
        # Bold italic has no dedicated file: it is drawn in bold, never in a substitute family.
        for bold, italic, name in ((0, 0, SANS), (1, 0, BOLD), (0, 1, ITALIC), (1, 1, BOLD)):
            addMapping(SANS, bold, italic, name)
        for bold, italic in ((0, 0), (1, 0), (0, 1), (1, 1)):
            addMapping(MONO, bold, italic, MONO)


def printable(text: str) -> str:
    """Remove invisible presentation selectors, which no print font needs."""
    return "".join(c for c in text if ord(c) not in IGNORABLE)


def require_glyphs(text: str, font: str) -> None:
    """Refuse instead of printing empty boxes for characters the font lacks."""
    register()
    coverage = _COVERAGE[font]
    missing = sorted({
        c for c in text
        if c not in "\n\t" and ord(c) not in IGNORABLE and ord(c) not in coverage
    })
    if missing:
        shown = ", ".join(f"U+{ord(c):04X} {c!r}" for c in missing[:8])
        more = f" (+{len(missing) - 8})" if len(missing) > 8 else ""
        raise ValueError(
            f"PDF : caractères non couverts par la police {FONTS[font][0]} : {shown}{more}. "
            "Les remplacer (par exemple un mot ou une flèche simple) ; aucun substitut "
            "silencieux n'est imprimé."
        )
