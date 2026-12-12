"""R14: operator-only paired editorial comparison, no model call or automatic score."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from clawfedora.document_review import BLOCKERS
from clawfedora.document_revision_audit import revision_review
from clawfedora.editorial_acceptance import _private, _proof, _read
from clawfedora.storage import REPO_ROOT
from clawfedora.structured_response import parse_response

SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
CRITERIA = (
    "accuracy", "writing", "structure", "pedagogy", "preservation", "support_fit",
)
OUTCOMES = {"BASELINE_BETTER", "CANDIDATE_BETTER", "EQUIVALENT", "NOT_EVALUATED"}


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def briefs(repo: Path) -> dict[str, Any]:
    value = json.loads((repo / "config/editorial/comparative-briefs.json").read_text())
    cases = value["cases"]
    if (
        value["schema"] != 1 or value["assessment"] != "FICTITIOUS_BRIEFS_NOT_RUN"
        or not isinstance(cases, dict) or not cases
    ):
        raise ValueError("briefs comparatifs invalides")
    return cases


def prepare(repo: Path, folder: Path) -> dict[str, Any]:
    """Bind the two supplied sections and the declared experimental conditions."""
    _private(folder, directory=True)
    if any((path / ".git").exists() for path in (folder, *folder.parents)):
        raise ValueError("comparaison privée hors dépôt Git requise")
    raw = _read(folder / "pair.json", 24_000)
    spec = parse_response(raw.decode(), {"type": "object"})
    if set(spec) != {
        "schema", "case", "brief_sha256", "baseline_commit", "candidate_commit",
        "conditions_sha256", "section", "baseline_sha256", "candidate_sha256",
    } or spec["schema"] != 1:
        raise ValueError("contrat de comparaison inconnu")
    case = briefs(repo).get(spec["case"])
    if case is None:
        raise ValueError("brief comparatif inconnu")
    if any(not isinstance(spec[key], str) or not COMMIT.fullmatch(spec[key])
           for key in ("baseline_commit", "candidate_commit")):
        raise ValueError("révisions exactes requises")
    if spec["baseline_commit"] == spec["candidate_commit"]:
        raise ValueError("révisions avant/après distinctes requises")
    if any(not isinstance(spec[key], str) or not SHA.fullmatch(spec[key]) for key in (
        "brief_sha256", "conditions_sha256", "baseline_sha256", "candidate_sha256",
    )):
        raise ValueError("empreintes de comparaison invalides")
    section = spec["section"]
    if (
        type(section) is not int
        or section not in ((1, 2, 3) if spec["case"] == "dossier-long" else (1,))
    ):
        raise ValueError("section comparative invalide")
    # The common brief and experimental conditions are bound, not independently attested.
    brief_hash = _digest(case["brief"].encode())
    conditions = _read(folder / "conditions.json", 24_000)
    settings = parse_response(conditions.decode(), {"type": "object"})
    if set(settings) != {"model", "generation", "sources", "collaboration"} or any(
        not isinstance(value, str) or not value.strip() or len(value) > 2000
        for value in settings.values()
    ):
        raise ValueError("conditions comparables à documenter")
    baseline = _read(folder / "baseline.md", 12_000)
    candidate = _read(folder / "candidate.md", 12_000)
    if (brief_hash, _digest(conditions), _digest(baseline), _digest(candidate)) != (
        spec["brief_sha256"], spec["conditions_sha256"],
        spec["baseline_sha256"], spec["candidate_sha256"],
    ):
        raise ValueError("brief, conditions ou document modifié")
    signals = revision_review(baseline.decode(), candidate.decode())
    return {
        "assessment": "PAIRED_COMPARISON_PREPARED_NOT_QUALIFIED",
        "pair_sha256": _digest(raw), "case": spec["case"], "section": section,
        "baseline_commit": spec["baseline_commit"], "candidate_commit": spec["candidate_commit"],
        "brief_sha256": brief_hash, "conditions_sha256": spec["conditions_sha256"],
        "baseline_sha256": spec["baseline_sha256"], "candidate_sha256": spec["candidate_sha256"],
        "kind": case["kind"], "support": case["support"], "revision_signals": signals,
        "criteria": [{"id": key, "verdict": "NOT_EVALUATED"} for key in CRITERIA],
        "human_review": "NOT_RUN", "native_review": "NOT_RUN", "editorial_score": None,
        "conditions_attested": False, "publication_approved": False,
    }


def evaluate(repo: Path, folder: Path) -> dict[str, Any]:
    """Check explicit independent reader declarations and unique evidence files."""
    prepared = prepare(repo, folder)
    raw = _read(folder / "review.json", 24_000)
    form = parse_response(raw.decode(), {"type": "object"})
    if (
        set(form) != {"schema", "pair_sha256", "independent_review_declared", "criteria", "blockers"}
        or form["schema"] != 1 or form["pair_sha256"] != prepared["pair_sha256"]
        or type(form["independent_review_declared"]) is not bool
        or not isinstance(form["criteria"], dict) or set(form["criteria"]) != set(CRITERIA)
        or not isinstance(form["blockers"], dict) or set(form["blockers"]) != set(BLOCKERS)
    ):
        raise ValueError("revue comparative divergente")
    used = {"pair.json", "conditions.json", "baseline.md", "candidate.md", "review.json"}
    hashes: set[str] = {
        prepared["pair_sha256"], prepared["conditions_sha256"],
        prepared["baseline_sha256"], prepared["candidate_sha256"], _digest(raw),
    }
    rows: dict[str, Any] = {}
    for group, allowed in (("criteria", OUTCOMES),
                           ("blockers", {"PRESENT", "NOT_OBSERVED", "NOT_EVALUATED"})):
        result: dict[str, Any] = {}
        for key, row in form[group].items():
            if not isinstance(row, dict) or set(row) != {"verdict", "evidence"}:
                raise ValueError("constat comparatif invalide")
            verdict, evidence = row["verdict"], row["evidence"]
            if verdict not in allowed:
                raise ValueError("verdict comparatif inconnu")
            if verdict == "NOT_EVALUATED":
                if evidence is not None:
                    raise ValueError("constat non évalué avec preuve")
                digest = None
            else:
                if not form["independent_review_declared"]:
                    raise ValueError("revue indépendante déclarée requise")
                digest = _proof(folder, evidence, used)
                if digest in hashes:
                    raise ValueError("preuve comparative réutilisée")
                hashes.add(digest)
            result[key] = {"verdict": verdict, "evidence_sha256": digest}
        rows[group] = result
    blocked = any(row["verdict"] == "PRESENT" for row in rows["blockers"].values())
    incomplete = any(row["verdict"] == "NOT_EVALUATED"
                     for group in rows.values() for row in group.values())
    if prepare(repo, folder) != prepared:
        raise ValueError("comparaison modifiée pendant revue")
    return {
        **prepared, "assessment": (
            "DECLARED_BLOCKER_PRESENT" if blocked else
            "DECLARED_REVIEW_INCOMPLETE" if incomplete else "DECLARED_REVIEW_RECORDED"
        ),
        "manual_declarations": rows, "review_sha256": _digest(raw),
        "human_review": "OPERATOR_DECLARATION_NOT_INDEPENDENTLY_VERIFIED",
        "independence_verified": False, "native_review": "NOT_RUN",
        "editorial_score": None, "publication_approved": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--review", action="store_true")
    args = parser.parse_args()
    try:
        folder = args.folder.absolute()
        report = evaluate(REPO_ROOT, folder) if args.review else prepare(REPO_ROOT, folder)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        print(f"EDITORIAL_COMPARISON_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 1 if args.review and report["assessment"] != "DECLARED_REVIEW_RECORDED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
