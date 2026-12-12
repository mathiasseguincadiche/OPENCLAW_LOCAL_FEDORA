"""D07: replay a native export's admission and bind a manual fidelity review to its bytes."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from clawfedora.drawio_catalog_cache import MAX_SELECTION, _object, _read, _sha, _unlinked
from clawfedora.drawio_native_candidate import prepare_candidate
from clawfedora.drawio_native_export import _image, _png
from clawfedora.drawio_selection_plan import MAX_APPROVAL
from clawfedora.drawio_vector_validation import MAX_VECTOR, validate_pdf, validate_svg
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

RUN_ID = re.compile(r"[0-9a-f]{32}")
FORMATS = ("png", "svg", "pdf")
CRITERIA = (
    "technology_identity", "labels_and_flows", "boundaries_and_geometry",
    "theme_and_readability", "text_alternative", "native_opening", "rights_and_audience",
)


def _private(path: Path) -> None:
    _unlinked(path)
    if path.stat().st_mode & 0o077:
        raise ValueError("preuve privée requise")


def inspect_export(
    runtime: Path, run: str, graph: dict[str, Any], requests: Any, core: Path,
) -> dict[str, Any]:
    """Read only fixed private artifacts, regenerate the approved candidate, check exact bytes."""
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise ValueError("identifiant d'export natif invalide")
    root = runtime / "runtime/drawio-catalog/native-exports" / run
    _private(root)
    if not root.is_dir():
        raise ValueError("dossier d'export absent")
    receipt_path = root / "receipt.json"
    _private(receipt_path)
    receipt_raw = _read(receipt_path, MAX_APPROVAL)
    receipt = _object(receipt_raw)
    kind = receipt["format"]
    if not isinstance(kind, str) or kind not in FORMATS or set(p.name for p in root.iterdir()) != {
        "candidate.drawio", "receipt.json", f"view.{kind}",
    }:
        raise ValueError("inventaire d'export divergent")
    candidate = prepare_candidate(runtime, graph, requests, core)
    source_path = root / "candidate.drawio"
    _private(source_path)
    source = _read(source_path, 60_000)
    if source != candidate["drawio"].encode() or any(
        receipt.get(key) != value
        for key, value in candidate.items() if key not in {"drawio", "state", "native_rendering"}
    ):
        raise ValueError("source, catalogue, plan ou accord divergent")
    desktop = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    _image(receipt["image_id"])
    if (
        receipt.get("rpm_sha256") != desktop["asset"]["sha256"]
        or receipt.get("rpm_package_check") != "MATCHED_METADATA_AND_RPM_VERIFY"
        or receipt.get("image_provenance") != "OPERATOR_SELECTED_NOT_ATTESTED"
        or receipt.get("network") != "none"
        or receipt.get("state") != f"NATIVE_{kind.upper()}_PRODUCED_VISUAL_REVIEW_REQUIRED"
        or receipt.get("native_rendering") != f"{kind.upper()}_PRODUCED_NOT_VISUALLY_QUALIFIED"
        or receipt.get("publication") != "NOT_AUTHORIZED"
        or type(receipt.get("page")) is not int
        or not any(change["view_index"] + 1 == receipt["page"] for change in candidate["changes"])
    ):
        raise ValueError("déclaration de rendu incohérente")
    elapsed = receipt.get("container_elapsed_ms")
    if elapsed is not None and (type(elapsed) is not int or elapsed < 0):
        raise ValueError("durée déclarée invalide")
    output = root / f"view.{kind}"
    _private(output)
    if kind == "png":
        raw, dimensions = _png(output)
        intake = {"validation": "PNG_DECODED", **dimensions}
    else:
        raw = _read(output, MAX_VECTOR)
        intake = validate_svg(raw) if kind == "svg" else validate_pdf(raw)
    if (
        receipt.get(f"{kind}_sha256") != _sha(raw)
        or receipt.get(f"{kind}_bytes") != len(raw)
        or receipt.get("intake") != intake
        or receipt.get("dimensions") != {key: intake[key] for key in ("width", "height")}
        or _read(receipt_path, MAX_APPROVAL) != receipt_raw
        or _read(source_path, 60_000) != source
        or prepare_candidate(runtime, graph, requests, core) != candidate
    ):
        raise ValueError("export, admission ou reçu divergent")
    return {
        "assessment": "EXPORT_BYTES_AND_CURRENT_SELECTION_MATCH",
        "receipt_sha256": _sha(receipt_raw), "drawio_sha256": _sha(source),
        "export_sha256": _sha(raw), "format": kind, "page": receipt["page"],
        "image_id": receipt["image_id"], "graph_preserved": True,
        "container_elapsed_ms": elapsed, "timing_attested": False,
        "approval_sha256": candidate["approval_sha256"],
        "plan_sha256": candidate["plan_sha256"],
        "manual_criteria": [{"id": key, "verdict": "NOT_EVALUATED"} for key in CRITERIA],
        "native_execution_attested": False, "visual_fidelity": "NOT_EVALUATED",
        "rights_verified": False, "publication": "NOT_AUTHORIZED",
    }


def compare_exports(reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare admitted outputs from the same candidate and page, not their visual content."""
    if not 2 <= len(reviews) <= 3:
        raise ValueError("deux ou trois formats requis")
    if any(row.get("assessment") != "EXPORT_BYTES_AND_CURRENT_SELECTION_MATCH" for row in reviews):
        raise ValueError("revue d'export requise")
    if len({row["format"] for row in reviews}) != len(reviews):
        raise ValueError("format répété")
    for key in ("drawio_sha256", "page", "image_id", "approval_sha256", "plan_sha256"):
        if len({row[key] for row in reviews}) != 1:
            raise ValueError("candidat, page, image, plan ou accord différents")
    return {
        "assessment": "SAME_CANDIDATE_PAGE_IMAGE_DECLARED",
        "formats": sorted(row["format"] for row in reviews),
        "receipts": sorted(row["receipt_sha256"] for row in reviews),
        "visual_equivalence": "NOT_EVALUATED", "publication": "NOT_AUTHORIZED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="append", required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    args = parser.parse_args()
    try:
        runtime = load_settings().runtime_root
        require_storage(runtime)
        graph = _object(_read(args.graph.absolute(), MAX_APPROVAL))
        requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
        if not 1 <= len(args.run) <= 3 or len(set(args.run)) != len(args.run):
            raise ValueError("un à trois exports distincts requis")
        reviews = [inspect_export(runtime, run, graph, requests, args.source.absolute())
                   for run in args.run]
        report = {"exports": reviews, "comparison": compare_exports(reviews)
                  if len(reviews) > 1 else None}
    except (OSError, ValueError, KeyError, TypeError, RecursionError, SyntaxError) as exc:
        print(f"NATIVE_REVIEW_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
