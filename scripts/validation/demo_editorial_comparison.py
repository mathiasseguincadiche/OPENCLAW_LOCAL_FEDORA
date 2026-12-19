"""Generate private synthetic R14 pairs without model calls or qualification."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from clawfedora.document_review import BLOCKERS
from clawfedora.editorial_comparison import CRITERIA, briefs, evaluate, prepare

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("docs/editorial-demo/r14-synthetic.json")
CASE_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
CONDITION_KEYS = {"model", "generation", "sources", "collaboration"}


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _write(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(raw)
    path.chmod(0o600)


def _source(repo: Path) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    raw = (repo / SOURCE).read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    available = briefs(repo)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema", "assessment", "conditions", "cases"}
        or payload["schema"] != 1
        or payload["assessment"] != "SYNTHETIC_FICTITIOUS_PAIRS_NOT_QUALIFIED"
        or not isinstance(payload["conditions"], dict)
        or set(payload["conditions"]) != CONDITION_KEYS
        or not isinstance(payload["cases"], dict)
        or set(payload["cases"]) != set(available)
    ):
        raise ValueError("source de démonstration R14 invalide")
    return payload, available, raw


def _sections(case: str, value: Any) -> list[dict[str, Any]]:
    expected = [1, 2, 3] if case == "dossier-long" else [1]
    if not CASE_NAME.fullmatch(case) or not isinstance(value, dict) or set(value) != {"sections"}:
        raise ValueError("cas de démonstration R14 invalide")
    rows = value["sections"]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("sections de démonstration R14 invalides")
    if [row.get("section") for row in rows] != expected:
        raise ValueError("sections de démonstration R14 incomplètes")
    for row in rows:
        if set(row) != {"section", "baseline", "candidate"}:
            raise ValueError("paire de démonstration R14 invalide")
        for label in ("baseline", "candidate"):
            text = row[label]
            if not isinstance(text, str) or not 0 < len(text.encode("utf-8")) <= 12_000:
                raise ValueError("texte de démonstration R14 invalide")
    return rows


def _pair(
    repo: Path,
    output: Path,
    case: str,
    section: dict[str, Any],
    conditions: bytes,
    brief: str,
) -> dict[str, Any]:
    number = section["section"]
    folder = output / f"{case}-{number:02d}"
    folder.mkdir(mode=0o700)
    folder.chmod(0o700)
    baseline = section["baseline"].encode("utf-8")
    candidate = section["candidate"].encode("utf-8")
    _write(folder / "conditions.json", conditions)
    _write(folder / "baseline.md", baseline)
    _write(folder / "candidate.md", candidate)
    pair = {
        "schema": 1,
        "case": case,
        "section": number,
        "brief_sha256": _digest(brief.encode("utf-8")),
        "baseline_commit": "a" * 40,
        "candidate_commit": "b" * 40,
        "conditions_sha256": _digest(conditions),
        "baseline_sha256": _digest(baseline),
        "candidate_sha256": _digest(candidate),
    }
    _write(folder / "pair.json", _json(pair))
    prepared = prepare(repo, folder)
    _write(folder / "prepared.json", _json(prepared))
    review = {
        "schema": 1,
        "pair_sha256": prepared["pair_sha256"],
        "independent_review_declared": False,
        "criteria": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in CRITERIA},
        "blockers": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in BLOCKERS},
    }
    _write(folder / "review.json", _json(review))
    evaluation = evaluate(repo, folder)
    _write(folder / "evaluation.json", _json(evaluation))
    if (
        prepared["assessment"] != "PAIRED_COMPARISON_PREPARED_NOT_QUALIFIED"
        or evaluation["assessment"] != "DECLARED_REVIEW_INCOMPLETE"
        or evaluation["editorial_score"] is not None
        or evaluation["publication_approved"]
    ):
        raise ValueError("démonstration R14 inattendue")
    return {
        "case": case,
        "section": number,
        "pair_sha256": prepared["pair_sha256"],
        "baseline_sha256": prepared["baseline_sha256"],
        "candidate_sha256": prepared["candidate_sha256"],
        "prepared_assessment": prepared["assessment"],
        "evaluation_assessment": evaluation["assessment"],
    }


def generate(repo: Path, output: Path) -> dict[str, Any]:
    payload, available, source_raw = _source(repo)
    output = output.absolute()
    if any(path.is_symlink() for path in (output, *output.parents)):
        raise ValueError("chemin de réception lié interdit")
    if output.resolve().is_relative_to(repo.resolve()):
        raise ValueError("sortie R14 hors du dépôt Git requise")
    if any((path / ".git").exists() for path in (output, *output.parents)):
        raise ValueError("sortie R14 hors d'un dépôt Git requise")
    sections = [
        (case, section, definition["brief"])
        for case, definition in available.items()
        for section in _sections(case, payload["cases"][case])
    ]
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    output.chmod(0o700)
    conditions = _json(payload["conditions"])
    pairs = []
    for case, section, brief in sections:
        pairs.append(_pair(repo, output, case, section, conditions, brief))
    report = {
        "assessment": "SYNTHETIC_R14_DEMONSTRATIONS_NOT_QUALIFIED",
        "source_sha256": _digest(source_raw),
        "pair_count": len(pairs),
        "pairs": pairs,
        "actual_agent_outputs": False,
        "synthetic_commit_identifiers": True,
        "conditions_attested": False,
        "human_review": "NOT_RUN",
        "native_review": "NOT_RUN",
        "editorial_score": None,
        "publication_approved": False,
    }
    report["files"] = {
        path.relative_to(output).as_posix(): _digest(path.read_bytes())
        for path in sorted(output.rglob("*")) if path.is_file()
    }
    _write(output / "report.json", _json(report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = generate(ROOT, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"R14_SYNTHETIC_DEMO_REFUSED: {type(exc).__name__}")
        return 2
    print(f"R14_SYNTHETIC_DEMOS pairs={report['pair_count']} assessment={report['assessment']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
