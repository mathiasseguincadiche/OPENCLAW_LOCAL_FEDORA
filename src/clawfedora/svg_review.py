"""Review an exported SVG before publication: readability, privacy and file hygiene.

Usage: python -m clawfedora.svg_review FICHIER.svg [--audience public|private]

Works on any SVG, including Draw.io exports. Exit code 1 only when a view declared
public shows private information (blocking defect) or when the file cannot be read.
Signals only: a visual review on the real support remains necessary.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from clawfedora.diagram_publication import UNCONFIRMED, private_markers, readability, svg_text


def review(svg: str, audience: str | None = None) -> dict[str, Any]:
    text = svg_text(svg)
    markers = private_markers(text)
    hygiene = {
        "embedded_font": "@font-face" in svg or "font/woff" in svg or "font/ttf" in svg,
        "external_references": len(re.findall(r"""(?:xlink:)?href=["']https?://""", svg)),
        "title_present": "<title" in svg,
    }
    blocking = audience == "public" and bool(markers)
    signals = []
    if audience == "public" and UNCONFIRMED.search(text):
        signals.append("valeur à confirmer dans une vue publique")
    if hygiene["embedded_font"]:
        signals.append("police intégrée au fichier : vérifier la licence, préférer une pile de "
                       "polices")
    if hygiene["external_references"]:
        signals.append("ressource externe référencée : le rendu dépend du réseau")
    if not hygiene["title_present"]:
        signals.append("pas de <title> : fournir un texte alternatif dans la page")
    return {
        "audience": audience or "NOT_DECLARED",
        "private_markers": markers,
        "blocking": ["information privée dans une vue publique"] if blocking else [],
        "readability": readability(svg),
        "hygiene": hygiene,
        "signals": signals,
        "assessment": "SIGNALS_ONLY_NOT_A_VISUAL_OR_TECHNICAL_REVIEW",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--audience", choices=("public", "private"))
    args = parser.parse_args(argv)
    try:
        report = review(args.path.read_text(encoding="utf-8"), args.audience)
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["blocking"] else 0


if __name__ == "__main__":
    sys.exit(main())
