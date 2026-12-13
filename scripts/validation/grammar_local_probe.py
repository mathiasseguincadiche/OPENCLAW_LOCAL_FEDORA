"""Synthetic R02 probe: exact-edit observations, not an editorial verdict."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from clawfedora.document_grammar_engine import execute
from clawfedora.document_grammar_review import _json, _sha, prepare, review

# ID, exact Markdown input, expected corrected paragraph (if any), eligibility.
Case = tuple[str, str, str | None, bool]
CORPUS: tuple[Case, ...] = (
    ("R02-01", "Les deux services répond correctement.",
     "Les deux services répondent correctement.", True),
    ("R02-02", "Les requêtes reçues sont traité.",
     "Les requêtes reçues sont traitées.", True),
    ("R02-03", "Le fichier que nous avons modifier est absent.",
     "Le fichier que nous avons modifié est absent.", True),
    ("R02-04", "Le serveur ne répond pas, car il attend une connexion.", None, True),
    ("R02-05", "Le service est actif, mais la requête échoue.", None, True),
    ("R02-06", "La configuration est prête : il reste à vérifier le résultat.", None, True),
    ("R02-07", "PostgreSQL, OpenTofu et systemd sont utilisés dans ce scénario.", None, False),
    ("R02-08", "La durée observée est de 2,5 secondes.", None, False),
)
# New cases fixed before observing the engine; not taken from the editorial examples.
HOLDOUT: tuple[Case, ...] = (
    ("F03C-01", "Les sauvegardes sont disponible.",
     "Les sauvegardes sont disponibles.", True),
    ("F03C-02", "Chaque demande doivent être examinée.",
     "Chaque demande doit être examinée.", True),
    ("F03C-03", "Nous allons vérifié la configuration.",
     "Nous allons vérifier la configuration.", True),
    ("F03C-04", "Les traces que nous avons recueilli sont utiles.",
     "Les traces que nous avons recueillies sont utiles.", True),
    ("F03C-05", "Cette opération nécessitent une autorisation.",
     "Cette opération nécessite une autorisation.", True),
    ("F03C-06", "Le service a été arrêter avant la sauvegarde.",
     "Le service a été arrêté avant la sauvegarde.", True),
    ("F03C-07", "Si la restauration échoue, conservez les traces.", None, True),
    ("F03C-08", "Les données que nous avons reçues restent accessibles.", None, True),
    ("F03C-09", "Seules les demandes autorisées sont traitées.", None, True),
    ("F03C-10", "Le résultat dépend de la configuration\net du contexte.", None, True),
    ("F03C-11", "Exécuter `sudo systemctl status` avant la revue.", None, False),
    ("F03C-12", "~~~bash\nsudo systemctl status\n~~~", None, False),
    ("F03C-13", "Consulter [la référence](https://example.org) avant la revue.", None, False),
    ("F03C-14", "> Le service répond correctement.", None, False),
    ("F03C-15", "| État | Action |\n| --- | --- |\n| Actif | Observer |", None, False),
    ("F03C-16", "Le projet Orme reste disponible.", None, False),
    ("F03C-17", "La durée maximale est de 30 secondes.", None, False),
    ("F03C-18", "- Vérifier le résultat avant la publication.", None, False),
)
PROTECTED_TERMS = ["Orme"]


def build_corpus(cases: tuple[Case, ...]) -> tuple[str, dict[str, Any], dict[str, str]]:
    """Check exact eligibility before sending anything to the real engine."""
    text = "\n\n".join(case[1] for case in cases)
    plan = prepare(text, PROTECTED_TERMS)
    expected: dict[int, tuple[str, str]] = {}
    seen: set[str] = set()
    line = 1
    for case, source, corrected, eligible in cases:
        if case in seen or (corrected is not None and (not eligible or corrected == source)):
            raise ValueError("invalid synthetic case")
        seen.add(case)
        if eligible:
            expected[line] = (case, source)
        line += source.count("\n") + 2
    if len(plan["segments"]) != len(expected):
        raise ValueError("synthetic eligibility count differs")
    mapping: dict[str, str] = {}
    for segment in plan["segments"]:
        target = expected.pop(segment["start_line"], None)
        if target is None or segment["text"] != target[1]:
            raise ValueError("synthetic protected content selected or prose changed")
        mapping[target[0]] = segment["id"]
    if expected:
        raise ValueError("synthetic eligible content missing")
    return text, plan, mapping


def observations(
    cases: tuple[Case, ...], mapping: dict[str, str], checked: dict[str, Any],
) -> dict[str, Any]:
    """Count cases and signals separately; a signal is not necessarily a mistake."""
    rows: list[dict[str, Any]] = []
    for case, source, corrected, eligible in cases:
        segment = mapping.get(case)
        if eligible != (segment is not None):
            raise ValueError("synthetic eligibility differs")
        signals = [
            row for row in checked["suggestions"]
            if segment is not None and row["segment_id"] == segment
        ]
        exact_signals = sum(
            corrected is not None and any(
                source[:row["start_offset"]] + replacement + source[row["end_offset"]:]
                == corrected for replacement in row["replacements"]
            )
            for row in signals
        )
        rows.append({
            "case": case,
            "state": "CHECKED" if eligible else "PROTECTED",
            "expectation": "EXACT_EDIT" if corrected is not None else (
                "CONTROL" if eligible else "EXCLUDED"
            ),
            "suggestions": len(signals),
            "rules": sorted({row["rule"] for row in signals}),
            "expected_edit_seen": bool(exact_signals) if corrected is not None else None,
            "exact_edit_signals": exact_signals,
            "other_signals": len(signals) - exact_signals,
            "human_verdict": "NOT_EVALUATED",
        })
    edits = [row for row in rows if row["expectation"] == "EXACT_EDIT"]
    controls = [row for row in rows if row["expectation"] == "CONTROL"]
    return {
        "cases": rows,
        "expected_edit_cases": len(edits),
        "expected_edit_cases_found": sum(row["expected_edit_seen"] for row in edits),
        "control_cases": len(controls),
        "control_cases_with_signals": sum(row["suggestions"] > 0 for row in controls),
        "protected_cases": sum(row["state"] == "PROTECTED" for row in rows),
        "unclassified_signals": sum(row["other_signals"] for row in rows),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    text, plan, mapping = build_corpus(CORPUS + HOLDOUT)
    with TemporaryDirectory(prefix="clawfedora-r02-") as directory:
        folder = Path(directory)
        for name, raw in (
            ("source.md", text.encode()),
            ("settings.json", _json({"protected_terms": PROTECTED_TERMS})),
            ("plan.json", _json(plan)),
        ):
            path = folder / name
            path.write_bytes(raw)
            path.chmod(0o600)
        receipt = execute(folder, args.archive.absolute(), args.image,
                          approved_plan=_sha(_json(plan)), synthetic_probe=True)
        result = json.loads((folder / "result.json").read_bytes())
        checked = review(text, plan, result)
        print(json.dumps({
            "assessment": "SYNTHETIC_R02_ENGINE_OBSERVATIONS_NOT_QUALIFIED",
            "report_schema": 2,
            "execution": receipt,
            "baseline": observations(CORPUS, mapping, checked),
            "holdout": observations(HOLDOUT, mapping, checked),
            "human_review": "NOT_RUN",
            "target_fedora": "NOT_TESTED",
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
