"""Expose operator-approved GitHub documentary reports to one local worker task."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from clawfedora import github_document_corrections as corrections
from clawfedora import github_pr as pr
from clawfedora import notion_inventory_diff as nd
from clawfedora import notion_worker_audit as transport
from clawfedora.notion_write import _digest
from clawfedora.project_common import (
    project_path,
    read_json,
    sha256_file,
    validate_project_id,
    validate_task_id,
    write_json,
)

TOOL = "clawfedora_github_audit"
ROLES = frozenset({
    "chef-operations", "architecte-solutions", "ingenieur-devops",
    "ingenieur-securite", "redacteur-pedagogique", "auditeur-qualite",
})
SECTIONS = {"inventory": "files", **{key: spec[1] for key, spec in corrections.REPORTS.items()}}
MARKER = "context/github-audit-tool.json"
FIELDS = {
    "schema", "project_id", "task_id", "role", "task_sha256", "repository",
    "commit", "inventory", "reports", "share_findings",
}


def _path(runtime: Path, project_id: str, task_id: str) -> Path:
    return (runtime / "state/github-audit" / validate_project_id(project_id)
            / validate_task_id(task_id) / "approval.json")


def _reports(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    inventory = corrections._checked(record["inventory"], corrections.INVENTORY, "inventory_sha256")
    if (
        inventory.get("repository") != pr._valid_repo(record["repository"])
        or inventory.get("commit") != pr._valid_sha(record["commit"])
    ):
        raise ValueError("inventaire GitHub hors dépôt ou révision approuvée")
    corrections._inventory_files(inventory)
    if not isinstance(record["reports"], list):
        raise ValueError("liste de rapports GitHub requise")
    reports = {"inventory": inventory, **corrections._reports(inventory, record["reports"])}
    for operation, report in reports.items():
        rows = report.get(SECTIONS[operation])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("section de rapport GitHub invalide")
    sharing = record["share_findings"]
    if (
        not isinstance(sharing, list)
        or not all(isinstance(key, str) and key in reports for key in sharing)
        or sharing != sorted(set(sharing))
    ):
        raise ValueError("partage GitHub hors rapports approuvés")
    return reports


def _approval(path: Path) -> dict[str, Any]:
    record = transport._sealed(nd._load_snapshot(path), "approval_sha256", FIELDS)
    if (
        type(record["schema"]) is not int or record["schema"] != 1
        or not isinstance(record["role"], str) or record["role"] not in ROLES
    ):
        raise ValueError("autorisation GitHub invalide")
    _reports(record)
    return record


def approve(
    runtime: Path, project_id: str, task_id: str, repository: str, commit: str,
    inventory: object, reports: list[object], *, share_findings: list[str] | None = None,
) -> str:
    from clawfedora.project_worker import worker_lock

    project_id, task_id = validate_project_id(project_id), validate_task_id(task_id)
    with worker_lock(runtime, allow_gaming=True):
        project = project_path(runtime, project_id)
        if read_json(project / "project.json").get("status") not in {"ASSIGNED", "IN_PROGRESS"}:
            raise ValueError("projet assigné requis")
        task = read_json(project / "context/tasks" / f"{task_id}.json")["task"]
        assignments = read_json(project / "context/task_assignments.json")["tasks"]
        assignment = next((item for item in assignments if item.get("task_id") == task_id), None)
        if assignment is None or task.get("role") not in ROLES:
            raise ValueError("tâche GitHub non assignée ou rôle interdit")
        if assignment.get("revision_reason"):
            task = {**task, "approved_revision": assignment["revision_reason"]}
        body = {
            "schema": 1, "project_id": project_id, "task_id": task_id,
            "role": task["role"], "task_sha256": _digest(task),
            "repository": pr._valid_repo(repository), "commit": pr._valid_sha(commit),
            "inventory": inventory, "reports": reports,
            "share_findings": sorted(set(share_findings or [])),
        }
        _reports(body)
        digest = _digest(body)
        record = {**body, "approval_sha256": digest}
        if transport._json_size(record) > nd.MAX_BYTES:
            raise ValueError("autorisation GitHub trop volumineuse")
        path = _path(runtime, project_id, task_id)
        transport._private_dir(path.parent)
        nd._write_private_report(path, record)
        return digest


def _binding(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "approval_sha256": record["approval_sha256"], "role": record["role"],
        "operations": sorted(_reports(record)), "share_findings": record["share_findings"],
    }


def bind_snapshot(
    runtime: Path, project_id: str, task: dict[str, Any], snapshot: Path, *, local: bool,
) -> dict[str, Any] | None:
    if not local or task.get("role") not in ROLES:
        return None
    task_id = validate_task_id(str(task["id"]))
    path = _path(runtime, project_id, task_id)
    if not path.exists() and not path.is_symlink():
        return None
    record = _approval(path)
    if (
        record["project_id"] != project_id or record["task_id"] != task_id
        or record["role"] != task["role"] or record["task_sha256"] != _digest(task)
    ):
        raise ValueError("autorisation GitHub périmée pour cette tâche")
    binding = _binding(record)
    write_json(snapshot / MARKER, binding)
    return binding


def _active(
    runtime: Path, workspace: Path, role: str, scope: str, operation: str,
) -> dict[str, Any]:
    from clawfedora.project_control import is_paused, progress

    state = progress(runtime)
    if (
        state.get("active") is not True or state.get("phase") != "running"
        or state.get("role") != role or role not in ROLES or operation not in SECTIONS
    ):
        raise ValueError("outil GitHub réservé à la tâche locale active")
    project_id = validate_project_id(str(state.get("project_id", "")))
    task_id = validate_task_id(str(state.get("task_id", "")))
    session = transport._validate_id(state.get("session_id"), transport.SESSION, "session invalide")
    if scope != f"projects/{project_id}/{task_id}/{session}" or is_paused(
        runtime, project_path(runtime, project_id),
    ):
        raise ValueError("outil GitHub hors du snapshot courant ou en pause")
    marker = workspace / scope / MARKER
    guard = workspace / scope / ".openclaw-fedora-input-guard.json"
    if (
        any(parent.is_symlink() for parent in (marker, *marker.parents))
        or guard.is_symlink() or not marker.is_file() or not guard.is_file()
        or read_json(guard).get("files", {}).get(MARKER) != sha256_file(marker)
    ):
        raise ValueError("autorisation GitHub absente du snapshot protégé")
    record = _approval(_path(runtime, project_id, task_id))
    binding = _binding(record)
    if (
        read_json(marker) != binding or binding["role"] != role
        or record["project_id"] != project_id or record["task_id"] != task_id
        or operation not in binding["operations"]
    ):
        raise ValueError("autorisation GitHub modifiée ou hors périmètre")
    return record


def _summary(record: dict[str, Any], scope: str, operation: str) -> dict[str, Any]:
    report = _reports(record)[operation]
    digest = report["inventory_sha256" if operation == "inventory" else "report_sha256"]
    return {
        "scope": scope, "role": record["role"], "operation": operation,
        "approval_sha256": record["approval_sha256"], "report_sha256": digest,
        "commit": record["commit"], "count": len(report[SECTIONS[operation]]),
        "status": "REVIEW_REQUIRED", "remote_write": False,
    }


def run(runtime: Path, workspace: Path, role: str, data: dict[str, Any]) -> dict[str, Any]:
    from clawfedora.specialist_tools import receipt

    scope, operation = data.get("scope"), data.get("operation")
    if (
        set(data) not in ({"scope", "operation"}, {"scope", "operation", "offset", "report_sha256"})
        or not isinstance(scope, str) or not isinstance(operation, str)
    ):
        raise ValueError("scope courant et opération GitHub requis")
    record = _active(runtime, workspace, role, scope, operation)
    summary = _summary(record, scope, operation)
    shared = operation in record["share_findings"]
    if "offset" in data:
        offset = data["offset"]
        if (
            not shared or data["report_sha256"] != summary["report_sha256"]
            or type(offset) is not int or not 0 <= offset <= summary["count"]
        ):
            raise ValueError("lecture détaillée GitHub non approuvée ou position invalide")
        rows = _reports(record)[operation][SECTIONS[operation]]
        result = {
            **summary, "classification": "private_local_only", "offset": offset,
            "row": rows[offset] if offset < len(rows) else None,
            "next_offset": offset + 1 if offset + 1 < len(rows) else None,
        }
        if len(json.dumps(result, ensure_ascii=True).encode()) > transport.MAX_DETAIL_BYTES:
            result.update(row=None, status="OVERSIZE_REVIEW_REQUIRED")
    else:
        result = {**summary, "detail_available": shared}
    if _active(runtime, workspace, role, scope, operation) != record:
        raise ValueError("autorisation GitHub modifiée pendant la lecture")
    if "offset" not in data:
        result["receipt"] = receipt(workspace, TOOL, summary)
    return result


def validate_receipt(
    runtime: Path, proof: dict[str, Any], scope: str, binding: dict[str, Any] | None,
) -> None:
    parts = scope.split("/")
    if binding is None or len(parts) != 4 or parts[0] != "projects":
        raise ValueError("preuve GitHub hors du snapshot courant")
    record = _approval(_path(runtime, parts[1], parts[2]))
    operation = proof.get("operation")
    if (
        record["project_id"] != parts[1] or record["task_id"] != parts[2]
        or binding != _binding(record) or not isinstance(operation, str)
        or operation not in binding["operations"]
    ):
        raise ValueError("preuve GitHub hors autorisation")
    expected = _summary(record, scope, operation)
    if any(proof.get(key) != value for key, value in expected.items()):
        raise ValueError("preuve et rapport GitHub divergents")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autoriser les rapports GitHub d'une tâche locale")
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--report", type=Path, action="append", default=[])
    parser.add_argument("--share-findings", choices=sorted(SECTIONS), action="append")
    args = parser.parse_args(argv)
    try:
        digest = approve(
            args.runtime, args.project, args.task, args.repo, args.commit,
            nd._load_snapshot(args.inventory), [nd._load_snapshot(path) for path in args.report],
            share_findings=args.share_findings,
        )
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("GITHUB_WORKER=REFUSED tâche, révision ou rapports incompatibles")
        return 2
    print(f"GITHUB_WORKER=APPROVED approval_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
