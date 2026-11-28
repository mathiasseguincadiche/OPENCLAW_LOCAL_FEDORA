"""Collect a reviewed GitHub audit campaign and reuse its task-scoped reports."""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clawfedora import github_document_boundaries as boundaries
from clawfedora import github_document_ci as ci
from clawfedora import github_document_coherence as coherence
from clawfedora import github_document_corrections as corrections
from clawfedora import github_document_inventory as inventory
from clawfedora import github_document_links as links
from clawfedora import github_worker_audit as worker
from clawfedora import notion_inventory_diff as nd
from clawfedora import notion_worker_audit as transport
from clawfedora import source_connectors as sources
from clawfedora.notion_write import _digest

FAMILIES = frozenset(corrections.REPORTS)
REQUEST_FIELDS = {
    "schema", "repository", "commit", "operations", "link_scopes", "ci_documents",
    "public_scopes", "contract", "private_policy",
}


def _paths(value: object, maximum: int) -> list[str]:
    if (
        not isinstance(value, list) or len(value) > maximum
        or any(not isinstance(path, str) for path in value)
    ):
        raise ValueError("périmètre documentaire invalide")
    result = [boundaries._path(path) for path in value]
    if len(set(result)) != len(result):
        raise ValueError("périmètre documentaire répété")
    return result


def preview(request: object) -> dict[str, Any]:
    """Validate all choices before contacting the fixed GitHub API."""
    if (
        not isinstance(request, dict) or set(request) != REQUEST_FIELDS
        or type(request["schema"]) is not int or request["schema"] != 1
        or not isinstance(request["repository"], str) or not isinstance(request["commit"], str)
        or not isinstance(request["operations"], list) or not request["operations"]
        or any(not isinstance(name, str) or name not in FAMILIES
               for name in request["operations"])
        or request["operations"] != sorted(set(request["operations"]))
    ):
        raise ValueError("demande de campagne GitHub invalide")
    repo = sources._safe_repo(request["repository"])
    commit = sources._safe_sha(request["commit"])
    operations = request["operations"]
    for family, key, maximum in (
        ("links", "link_scopes", 40), ("ci", "ci_documents", ci.MAX_DOCUMENTS),
        ("boundaries", "public_scopes", boundaries.MAX_SCOPES),
    ):
        paths = _paths(request[key], maximum)
        if (family in operations) != bool(paths):
            raise ValueError("périmètre explicite requis pour chaque audit sélectionné")
    if "coherence" in operations:
        coherence._path(request["contract"])
    elif request["contract"] is not None:
        raise ValueError("contrat documentaire hors campagne")
    if "boundaries" in operations:
        boundaries._policy(request["private_policy"])
    elif request["private_policy"] is not None:
        raise ValueError("politique privée hors campagne")
    body = {
        "schema": 1, "repository": repo, "commit": commit, "operations": operations,
        "request_sha256": _digest(request), "classification": inventory.CLASSIFICATION,
        "remote_write": False,
    }
    return {**body, "approval_sha256": _digest(body)}


def collect(request: object, *, approval: str) -> dict[str, Any]:
    plan = preview(request)
    if approval != plan["approval_sha256"] or not isinstance(request, dict):
        raise ValueError("campagne GitHub non approuvée")
    repo, commit = plan["repository"], plan["commit"]
    manifest = inventory.inventory_github(repo, commit)
    expected = manifest["inventory_sha256"]
    reports: list[object] = []
    for operation in plan["operations"]:
        if operation == "links":
            report = links.audit_github(repo, commit, request["link_scopes"],
                                       expected_inventory=expected)
        elif operation == "coherence":
            report = coherence.audit_github(repo, commit, request["contract"],
                                           expected_inventory=expected)
        elif operation == "ci":
            report = ci.audit_github(repo, commit, request["ci_documents"],
                                    expected_inventory=expected)
        else:
            report = boundaries.audit_github(repo, commit, request["public_scopes"],
                                            policy=request["private_policy"],
                                            expected_inventory=expected)
        reports.append(report)
    worker._reports({"repository": repo, "commit": commit, "inventory": manifest,
                     "reports": reports, "share_findings": []})
    body = {
        "schema": 1, "assessment": "GITHUB_AUDIT_CAMPAIGN_REVIEW_REQUIRED",
        "classification": inventory.CLASSIFICATION, "repository": repo, "commit": commit,
        "collected_at": datetime.now(UTC).isoformat(), "plan": plan,
        "inventory": manifest, "reports": reports, "remote_write": False,
    }
    bundle = {**body, "bundle_sha256": _digest(body)}
    if transport._json_size(bundle) > nd.MAX_BYTES:
        raise ValueError("campagne GitHub trop volumineuse")
    return bundle


def approve_bundle(
    runtime: Path, project: str, task: str, bundle: object, *,
    approval: str, share_findings: list[str] | None = None,
) -> str:
    """Require a second approval after the operator has reviewed the collected reports."""
    record = corrections._checked(bundle, "GITHUB_AUDIT_CAMPAIGN_REVIEW_REQUIRED",
                                  "bundle_sha256")
    if record["bundle_sha256"] != approval or record.get("remote_write") is not False:
        raise ValueError("campagne collectée non approuvée")
    return worker.approve(
        runtime, project, task, record["repository"], record["commit"],
        record["inventory"], record["reports"], share_findings=share_findings,
    )


def prepare_correction(
    runtime: Path, project: str, task: str, *, approval: str, base: str,
    branch: str, changes: Path, selections: list[str],
) -> dict[str, Any]:
    """Reuse only the approved task evidence; never publish or approve a PR."""
    from clawfedora.project_worker import worker_lock

    with worker_lock(runtime, allow_gaming=True):
        record = worker._approval(worker._path(runtime, project, task))
        if (
            record["approval_sha256"] != approval or record["project_id"] != project
            or record["task_id"] != task
        ):
            raise ValueError("autorisation de tâche GitHub divergente")
        if record["role"] == "auditeur-qualite":
            raise ValueError("auditeur réservé à la revue indépendante")
        for selection in selections:
            match = corrections.LOCATION.fullmatch(selection)
            if match is None or match[1] not in record["share_findings"]:
                raise ValueError("constat hors partage approuvé")
        review = corrections.prepare(
            repo=record["repository"], base=base, base_sha=record["commit"], branch=branch,
            changes=changes, inventory=record["inventory"], reports=record["reports"],
            selections=selections,
        )
        body = {key: value for key, value in review.items() if key != "report_sha256"}
        body["worker_review"] = {
            "project_id": project, "task_id": task, "approval_sha256": approval,
            "remote_write": False,
        }
        return {**body, "report_sha256": _digest(body)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Campagne documentaire GitHub contrôlée")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "collect"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--request", required=True, type=Path)
        if name == "collect":
            cmd.add_argument("--approve-sha256", required=True)
            cmd.add_argument("--output", required=True, type=Path)
    for name in ("approve", "prepare"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--runtime", required=True, type=Path)
        cmd.add_argument("--project", required=True)
        cmd.add_argument("--task", required=True)
        cmd.add_argument("--approve-sha256", required=True)
        if name == "approve":
            cmd.add_argument("--bundle", required=True, type=Path)
            cmd.add_argument("--share-findings", action="append", choices=sorted(worker.SECTIONS))
        else:
            cmd.add_argument("--base", default="main")
            cmd.add_argument("--branch", required=True)
            cmd.add_argument("--changes", required=True, type=Path)
            cmd.add_argument("--finding", required=True, action="append")
            cmd.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            plan = preview(nd._load_snapshot(args.request))
            print(f"GITHUB_CAMPAIGN=PREVIEW approval_sha256={plan['approval_sha256']}")
            return 0
        if args.command == "approve":
            digest = approve_bundle(
                args.runtime, args.project, args.task, nd._load_snapshot(args.bundle),
                approval=args.approve_sha256, share_findings=args.share_findings,
            )
            print(f"GITHUB_CAMPAIGN=APPROVED approval_sha256={digest}")
            return 0
        output = nd._private_path(args.output)
        if output.exists():
            raise ValueError("destination déjà présente")
        if args.command == "collect":
            result = collect(nd._load_snapshot(args.request), approval=args.approve_sha256)
            digest = result["bundle_sha256"]
        else:
            if output.is_relative_to(args.changes.resolve()):
                raise ValueError("rapport privé hors dossier de publication requis")
            result = prepare_correction(
                args.runtime, args.project, args.task, approval=args.approve_sha256,
                base=args.base, branch=args.branch, changes=args.changes, selections=args.finding,
            )
            digest = result["report_sha256"]
        nd._write_private_report(output, result)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("GITHUB_CAMPAIGN=REFUSED demande, autorisation, rapports ou destination invalides")
        return 2
    print(f"GITHUB_CAMPAIGN=REVIEW_REQUIRED sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
