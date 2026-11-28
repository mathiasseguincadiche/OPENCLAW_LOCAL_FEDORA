"""Bind a reviewed rationalization issue to the existing controlled edit workflow."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from clawfedora import notion_duplicates as dup
from clawfedora import notion_inventory_diff as nd
from clawfedora import notion_non_regression as nr
from clawfedora import notion_write as nw


def prepare(
    before: dict[str, Any], *, root_page: str, page: str,
    rationalization: dict[str, Any], approved_plan: str, issue_id: str,
    manifest: dict[str, Any], approved_manifest: str, annotations: object = None,
) -> dict[str, Any]:
    """Produce a private review receipt, not a new write authorization."""
    root, page = nw._id(root_page), nw._id(page)
    inventory, rows, _, _ = nr._capture(before, root)
    if (
        not nd._matches(approved_plan, nd.SHA)
        or rationalization.get("plan_sha256") != approved_plan
        or nw._digest({k: v for k, v in rationalization.items() if k != "plan_sha256"})
        != approved_plan
        or rationalization.get("schema") != 1
        or rationalization.get("assessment") != "NATIVE_RATIONALIZATION_PLAN_REVIEW_REQUIRED"
        or rationalization.get("classification") != "private_local_only"
        or rationalization.get("remote_write") is not False
        or rationalization.get("executable") is not False
        or rationalization.get("root_page") != root
        or rationalization.get("inventory_structure_sha256") != inventory["structure_sha256"]
    ):
        raise nw.NotionWriteError("plan de rationalisation non approuvé ou état divergent")
    duplicate_report = dup.analyze(inventory, root_page=root, evidence=annotations)
    if (
        rationalization["evidence_reports"]["duplicates"]["report_sha256"]
        != duplicate_report["report_sha256"]
        or rationalization["protected_objects"] != duplicate_report["protected_objects"]
    ):
        raise nw.NotionWriteError("annotations ou protections divergentes du plan")
    issues = [row for row in rationalization["issues"] if row["issue_id"] == issue_id]
    if len(issues) != 1:
        raise nw.NotionWriteError("constat absent ou ambigu")
    issue = issues[0]
    allowed = set()
    for location in issue["locations"]:
        key = dup._evidence_key(location, rows)
        if location != nd._location(rows[key]):
            raise nw.NotionWriteError("emplacement du constat divergent")
        if key[0] == "block":
            allowed.add(key[1])
    for item in issue["content_to_preserve"]:
        key = dup._evidence_key(item, rows)
        if item["sha256"] != rows[key]["sha256"]:
            raise nw.NotionWriteError("contenu du constat modifié depuis le plan")
    expectation = nr.prepare(
        before, root_page=root, page=page, plan=manifest,
        approved_manifest=approved_manifest, annotations=annotations,
    )
    if any(edit["id"] not in allowed for edit in expectation["edits"]):
        raise nw.NotionWriteError("modification hors du constat approuvé")
    # An authority or link finding may require a different workflow. Never
    # reinterpret a protected or uncertain model observation as an edit order.
    if issue["signal"] not in {
        "duplicate_exact", "duplicate_semantic", "semantic_equivalent",
        "semantic_contradiction", "divergent_observable_evidence", "different_order",
    }:
        raise nw.NotionWriteError("constat hors du circuit de correction textuelle")
    observation = issue["proof"]["observation"]
    if observation.get("status") == "protected_context":
        raise nw.NotionWriteError("constat en contexte protégé")
    body = {
        "schema": 1, "classification": "private_local_only",
        "assessment": "CORRECTION_REVIEW_REQUIRED", "root_page": root, "page_id": page,
        "plan_sha256": approved_plan, "issue_id": issue_id,
        "manifest_sha256": approved_manifest, "before_sha256": before["capture_sha256"],
        "expectation": expectation, "remote_write": False, "executable": False,
        "limits": ["operator_review_required", "existing_apply_approval_required",
                   "no_claim_of_semantic_correctness", "no_native_render_verification"],
    }
    return nr._seal(body, "receipt_sha256")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Relier un constat Notion à une correction")
    parser.add_argument("--page", required=True)
    parser.add_argument("--edit-page", required=True)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--rationalization", type=Path, required=True)
    parser.add_argument("--approve-plan", required=True)
    parser.add_argument("--issue", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--approve-manifest", required=True)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        output = nd._private_path(args.output)
        if output.exists():
            raise nw.NotionWriteError("destination déjà présente")
        result = prepare(
            nr._json(args.before), root_page=args.page, page=args.edit_page,
            rationalization=nr._json(args.rationalization), approved_plan=args.approve_plan,
            issue_id=args.issue, manifest=nr._json(args.manifest),
            approved_manifest=args.approve_manifest,
            annotations=nr._json(args.annotations) if args.annotations is not None else None,
        )
        nd._write_private_report(output, result)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("NOTION_CORRECTION=REFUSED plan, constat, capture ou manifeste incompatible")
        return 2
    print(f"NOTION_CORRECTION=REVIEW_REQUIRED receipt_sha256={result['receipt_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
