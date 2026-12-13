"""Synthetic R02 probe; only metrics and rule IDs leave the temporary folder."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from clawfedora.document_grammar_engine import execute
from clawfedora.document_grammar_review import _json, _sha, prepare, review

CORPUS = (
    ("R02-01", "Les deux services répond correctement.", "répondent"),
    ("R02-02", "Les requêtes reçues sont traité.", "traitées"),
    ("R02-03", "Le fichier que nous avons modifier est absent.", "modifié"),
    ("R02-04", "Le serveur ne répond pas, car il attend une connexion.", None),
    ("R02-05", "Le service est actif, mais la requête échoue.", None),
    ("R02-06", "La configuration est prête : il reste à vérifier le résultat.", None),
    ("R02-07", "PostgreSQL, OpenTofu et systemd sont utilisés dans ce scénario.", None),
    ("R02-08", "La durée observée est de 2,5 secondes.", None),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    text = "\n\n".join(row[1] for row in CORPUS)
    plan = prepare(text, [])
    with TemporaryDirectory(prefix="clawfedora-r02-") as directory:
        folder = Path(directory)
        for name, raw in (
            ("source.md", text.encode()),
            ("settings.json", _json({"protected_terms": []})),
            ("plan.json", _json(plan)),
        ):
            path = folder / name
            path.write_bytes(raw)
            path.chmod(0o600)
        receipt = execute(folder, args.archive.absolute(), args.image,
                          approved_plan=_sha(_json(plan)))
        result = json.loads((folder / "result.json").read_bytes())
        checked = review(text, plan, result)
        observations: list[dict[str, Any]] = []
        segments = {segment["start_line"]: segment for segment in plan["segments"]}
        for index, (case, _, expected) in enumerate(CORPUS):
            segment = segments.get(2 * index + 1)
            signals = [row for row in checked["suggestions"]
                       if segment is not None and row["segment_id"] == segment["id"]]
            observations.append({
                "case": case, "state": "PROTECTED" if segment is None else "CHECKED",
                "suggestions": len(signals), "rules": sorted({row["rule"] for row in signals}),
                "expected_replacement_seen": None if expected is None else any(
                    expected in row["replacements"] for row in signals
                ),
                "human_verdict": "NOT_EVALUATED",
            })
        assert len(plan["segments"]) == 6
        assert all(row["state"] == "PROTECTED" for row in observations[-2:])
        print(json.dumps({
            "assessment": "SYNTHETIC_R02_ENGINE_OBSERVATIONS_NOT_QUALIFIED",
            "execution": receipt, "cases": observations, "human_review": "NOT_RUN",
            "target_fedora": "NOT_TESTED",
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
