#!/usr/bin/env python3
"""Reproducible walk through a sectioned edition (G03-2) on the fictitious InfraOps file.

Copies ``tests/fixtures/g03-2-infraops`` into a new working directory, then runs:
interruption after the 3rd section, resumed dry run, unchanged run, targeted change
of section 2, refusal of the stale approval, publication of the reviewed edition,
offline verification. Prints one line per step and the files actually produced.
No network; nothing outside the working directory is written.

    demo_assembly.py WORKDIR        (WORKDIR must not exist)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from clawfedora import document_assembly as A  # noqa: E402

DEMO = ROOT / "tests" / "fixtures" / "g03-2-infraops"


def _line(step: str, report: dict[str, Any]) -> None:
    actions = ", ".join(f"{s['id']}={s['action']}" for s in report.get("sections", []))
    rendering = ", ".join(f"{k}={v}" for k, v in report.get("rendering", {}).items())
    print(f"{step:<28} édition {report.get('edition_id', '-')} | {actions} | {rendering}")


def main(argv: list[str]) -> int:
    if len(argv) != 1 or Path(argv[0]).exists():
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    work = Path(argv[0])
    work.mkdir(parents=True, mode=0o700)
    source = work / "dossier"
    shutil.copytree(DEMO, source)
    plan = source / "plan.json"
    out = work / "livraisons"
    out.mkdir()

    def run(**kw: Any) -> dict[str, Any]:
        options = {"apply": False, "approve": None, "formats": A.PRINT_KINDS,
                   "state_dir": None, **kw}
        return A.run_plan(plan, out, "dossier-infraops", **options)

    def stop(identifier: str) -> None:
        if identifier == "stockage":
            raise KeyboardInterrupt

    A._checkpoint = stop
    try:
        run()
    except KeyboardInterrupt:
        print("1. Ctrl-C après la 3e section : livraisons", sorted(out.iterdir()))
    A._checkpoint = lambda _identifier: None
    _line("2. reprise (prévisualisation)", first := run())
    _line("3. relance sans changement", run())
    section = source / "02-reseau" / "notes.md"
    section.write_text(section.read_text(encoding="utf-8").replace(
        "deux commutateurs", "deux commutateurs redondants"), encoding="utf-8")
    _line("4. section 2 modifiée", changed := run())
    try:
        run(apply=True, approve=first["edition_id"])
    except ValueError as exc:
        print("5. ancienne validation :", str(exc)[:110], "…")
    _line("6. publication validée", run(apply=True, approve=changed["edition_id"]))
    verdict = A.verify_delivery(out / "dossier-infraops", rebuild=True)
    print("7. vérification hors ligne :", json.dumps(
        {k: verdict[k] for k in ("ok", "problems", "notes")}, ensure_ascii=False))
    for path in sorted((out / "dossier-infraops").rglob("*")):
        if path.is_file():
            print(f"   {path.relative_to(out)}  {path.stat().st_size} octets")
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
