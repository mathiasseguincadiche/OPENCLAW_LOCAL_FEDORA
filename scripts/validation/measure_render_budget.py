#!/usr/bin/env python3
"""Measure the cost of the enriched document model at and near its limits (G03-1b).

Each case is rendered in a fresh subprocess (PDF, DOCX, ODT) so peak memory is the
case's own. Output: one JSON line per case with block, run, item, anchor and
contents counts, render time and peak resident memory. Synthetic content only; no
network. This is a [mesure] on the machine that runs it, not a hardware qualification.

    measure_render_budget.py [--case NAME]
"""
from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "g03b"


def _cases() -> dict[str, str]:
    marks = " ".join(f"**gras {n}** *it {n}* `code{n}` [lien](#cible)" for n in range(450))
    headings = "".join(
        f"## Section {n} au titre assez long pour être replié dans le sommaire\n\n"
        f"Texte {n}.\n\n" for n in range(240)
    )
    items = "".join(f"- élément {n}\n" for n in range(495))
    nested = "".join(
        f"1. niveau 1 n°{n}\n   - niveau 2\n     1. niveau 3\n        - niveau 4\n"
        for n in range(120)
    )
    return {
        **{path.stem: path.read_text(encoding="utf-8") for path in sorted(FIXTURES.glob("*.md"))},
        "phrase-450-marques": "# Cible\n\n" + marks + "\n",
        "240-titres-sommaire": "# Document\n\n" + headings,
        "liste-495-elements": "# Liste\n\n" + items,
        "liste-4-niveaux-480-elements": "# Liste\n\n" + nested,
    }


def _child(name: str) -> None:
    from clawfedora.document_exports import blocks, export
    from clawfedora.document_model import heading_anchors, link_targets, runs, with_contents

    source = _cases()[name]
    result: dict[str, object] = {"case": name, "source_bytes": len(source.encode())}
    try:
        parts = blocks(source)
    except ValueError as exc:
        result["refused"] = str(exc)
        print(json.dumps(result, ensure_ascii=False))
        return
    prepared = with_contents(heading_anchors(parts))
    result |= {
        "blocks": sum(kind != "anchor" for kind, _ in parts),
        "items": sum(kind == "item" for kind, _ in parts),
        "max_depth": max((value.depth for kind, value in parts if kind == "item"), default=-1) + 1,
        "runs": sum(
            len(runs(value)) for kind, value in parts
            if kind in {"paragraph", "quote"} or kind.startswith("h")
        ),
        "anchors": sum(kind == "anchor" for kind, _ in parts),
        "links": len(link_targets(prepared)),
        "toc_entries": sum(len(value) for kind, value in prepared if kind == "toc"),
    }
    for kind in ("pdf", "docx", "odt"):
        start = time.perf_counter()
        try:
            data = export(source, kind)
            result[f"{kind}_seconds"] = round(time.perf_counter() - start, 2)
            result[f"{kind}_bytes"] = len(data)
        except ValueError as exc:
            result[f"{kind}_refused"] = str(exc)[:160]
    result["peak_rss_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    print(json.dumps(result, ensure_ascii=False))


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--child":
        _child(argv[1])
        return 0
    names = [argv[1]] if len(argv) == 2 and argv[0] == "--case" else list(_cases())
    for name in names:
        subprocess.run([sys.executable, __file__, "--child", name], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
