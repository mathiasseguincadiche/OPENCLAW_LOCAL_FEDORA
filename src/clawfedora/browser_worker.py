"""Task-scoped, local-only browser observations and non-executable proposals."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from clawfedora import browser_rehearsal as rehearsal
from clawfedora import browser_session as browser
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

TOOL = rehearsal.PROPOSAL_TOOL
ROLES = rehearsal.PROPOSAL_ROLES
MARKER = "context/browser-observation-tool.json"
FIELDS = {
    "schema", "project_id", "task_id", "role", "task_sha256",
    "directory", "observation_sha256",
}


def _path(runtime: Path, project: str, task: str) -> Path:
    return (runtime / "state/browser-observations" / validate_project_id(project)
            / validate_task_id(task) / "approval.json")


def _observation(record: dict[str, Any]) -> dict[str, Any]:
    observation, _ = browser._observation(
        Path(record["directory"]), record["observation_sha256"],
    )
    return observation


def _approval(path: Path) -> dict[str, Any]:
    record = transport._sealed(nd._load_snapshot(path), "approval_sha256", FIELDS)
    if type(record["schema"]) is not int or record["schema"] != 1 or record["role"] not in ROLES:
        raise ValueError("autorisation navigateur invalide")
    _observation(record)
    return record


def approve(
    runtime: Path, project_id: str, task_id: str, directory: Path, observation_sha256: str,
) -> str:
    from clawfedora.project_worker import worker_lock

    project_id, task_id = validate_project_id(project_id), validate_task_id(task_id)
    with worker_lock(runtime, allow_gaming=True):
        project = project_path(runtime, project_id)
        if read_json(project / "project.json").get("status") not in {"ASSIGNED", "IN_PROGRESS"}:
            raise ValueError("projet assigné requis")
        task = read_json(project / "context/tasks" / f"{task_id}.json")["task"]
        assignment = next((item for item in read_json(
            project / "context/task_assignments.json",
        )["tasks"] if item.get("task_id") == task_id), None)
        if assignment is None or task.get("role") not in ROLES:
            raise ValueError("tâche navigateur non assignée ou rôle interdit")
        if assignment.get("revision_reason"):
            task = {**task, "approved_revision": assignment["revision_reason"]}
        body = {
            "schema": 1, "project_id": project_id, "task_id": task_id,
            "role": task["role"], "task_sha256": _digest(task),
            "directory": str(directory), "observation_sha256": observation_sha256,
        }
        _observation(body)
        digest = _digest(body)
        path = _path(runtime, project_id, task_id)
        transport._private_dir(path.parent)
        nd._write_private_report(path, {**body, "approval_sha256": digest})
        return digest


def _binding(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record[key] for key in ("approval_sha256", "observation_sha256", "role")}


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
        raise ValueError("autorisation navigateur périmée")
    binding = _binding(record)
    write_json(snapshot / MARKER, binding)
    return binding


def _active(runtime: Path, workspace: Path, role: str, scope: str) -> dict[str, Any]:
    from clawfedora.project_control import is_paused, progress

    state = progress(runtime)
    if (state.get("active") is not True or state.get("phase") != "running"
            or state.get("role") != role or role not in ROLES):
        raise ValueError("outil navigateur réservé à la tâche locale active")
    project = validate_project_id(str(state.get("project_id", "")))
    task = validate_task_id(str(state.get("task_id", "")))
    session = transport._validate_id(state.get("session_id"), transport.SESSION, "session invalide")
    if scope != f"projects/{project}/{task}/{session}" or is_paused(
        runtime, project_path(runtime, project),
    ):
        raise ValueError("outil navigateur hors snapshot courant ou en pause")
    marker = workspace / scope / MARKER
    guard = workspace / scope / ".openclaw-fedora-input-guard.json"
    if (
        any(parent.is_symlink() for parent in (marker, *marker.parents))
        or guard.is_symlink() or not marker.is_file() or not guard.is_file()
        or read_json(guard).get("files", {}).get(MARKER) != sha256_file(marker)
    ):
        raise ValueError("observation absente du snapshot protégé")
    record = _approval(_path(runtime, project, task))
    if (
        read_json(marker) != _binding(record) or record["role"] != role
        or record["project_id"] != project or record["task_id"] != task
    ):
        raise ValueError("autorisation navigateur modifiée ou hors périmètre")
    return record


def _proposal(record: dict[str, Any], action: dict[str, Any]) -> dict[str, Any]:
    observation = _observation(record)
    directory = Path(record["directory"])
    if set(action) == {"index"}:
        browser._plan(directory, observation, action["index"], 0)
    elif set(action) == {"id", "value"}:
        browser._field_plan(directory, observation, action["id"], action["value"], 0)
    else:
        raise ValueError("action navigateur hors contrat")
    body = {
        "schema": 1, "status": "PROPOSED", "operator_approval_required": True,
        "project_id": record["project_id"], "task_id": record["task_id"], "role": record["role"],
        "observation_sha256": record["observation_sha256"],
        "approval_sha256": record["approval_sha256"], "action": action,
        "remote_write": False, "execution_authorized": False,
    }
    return {**body, "proposal_sha256": _digest(body)}


def run(runtime: Path, workspace: Path, role: str, data: dict[str, Any]) -> dict[str, Any]:
    from clawfedora.specialist_tools import receipt

    scope, operation = data.get("scope"), data.get("operation")
    if not isinstance(scope, str):
        raise ValueError("scope courant requis")
    record = _active(runtime, workspace, role, scope)
    if operation == "observe" and set(data) == {"scope", "operation"}:
        result = {
            "status": "OBSERVED", "classification": "private_local_only",
            "observation_sha256": record["observation_sha256"],
            "state": _observation(record)["state"], "remote_write": False,
        }
        if transport._json_size(result) > transport.MAX_DETAIL_BYTES:
            raise ValueError("observation trop volumineuse, réduire le paquet")
    elif operation == "propose" and set(data) == {"scope", "operation", "action"}:
        if not isinstance(data["action"], dict):
            raise ValueError("action structurée requise")
        result = _proposal(record, data["action"])
        proof = {**result, "scope": scope, "operation": operation}
        if _active(runtime, workspace, role, scope) != record:
            raise ValueError("autorisation navigateur modifiée")
        result["receipt"] = receipt(workspace, TOOL, proof)
    else:
        raise ValueError("observation ou proposition navigateur requise")
    if _active(runtime, workspace, role, scope) != record:
        raise ValueError("autorisation navigateur modifiée")
    return result


def validate_receipt(
    runtime: Path, proof: dict[str, Any], scope: str, binding: dict[str, Any] | None,
) -> None:
    parts = scope.split("/")
    if binding is None or len(parts) != 4 or parts[0] != "projects":
        raise ValueError("preuve navigateur hors snapshot")
    record = _approval(_path(runtime, parts[1], parts[2]))
    if (binding != _binding(record) or proof.get("scope") != scope
            or proof.get("operation") != "propose"):
        raise ValueError("preuve navigateur hors autorisation")
    expected = _proposal(record, proof["action"])
    if any(proof.get(key) != value for key, value in expected.items()):
        raise ValueError("preuve navigateur divergente")


def prepare(
    runtime: Path, project: str, task: str, action: dict[str, Any], proposal_sha256: str,
) -> dict[str, Any]:
    """Operator-only step: create a plan, never consume its execution approval."""
    from clawfedora.project_worker import worker_lock

    with worker_lock(runtime, allow_gaming=True):
        record = _approval(_path(runtime, project, task))
        if record["project_id"] != project or record["task_id"] != task:
            raise ValueError("proposition hors tâche")
        project_dir = project_path(runtime, project)
        current = read_json(project_dir / "context/tasks" / f"{task}.json")["task"]
        assignment = next((item for item in read_json(
            project_dir / "context/task_assignments.json",
        )["tasks"] if item.get("task_id") == task), None)
        if assignment is None:
            raise ValueError("tâche non assignée")
        if assignment.get("revision_reason"):
            current = {**current, "approved_revision": assignment["revision_reason"]}
        if _digest(current) != record["task_sha256"]:
            raise ValueError("autorisation navigateur périmée")
        proposal = _proposal(record, action)
        if proposal["proposal_sha256"] != proposal_sha256:
            raise ValueError("empreinte de proposition divergente")
        directory = Path(record["directory"])
        if "index" in action:
            return browser.preview(directory, record["observation_sha256"], action["index"])
        return browser.preview_field(
            directory, record["observation_sha256"], action["id"], action["value"],
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Partager une observation navigateur locale")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("approve", "prepare"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--runtime", required=True, type=Path)
        cmd.add_argument("--project", required=True)
        cmd.add_argument("--task", required=True)
        if name == "approve":
            cmd.add_argument("--session", required=True, type=Path)
            cmd.add_argument("--observation-sha256", required=True)
        else:
            cmd.add_argument("--action", required=True, type=Path)
            cmd.add_argument("--proposal-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "approve":
            digest = approve(args.runtime, args.project, args.task,
                             args.session, args.observation_sha256)
            result = {"status": "APPROVED", "approval_sha256": digest}
        else:
            action = nd._load_snapshot(args.action)
            if not isinstance(action, dict):
                raise ValueError("action structurée requise")
            plan = prepare(args.runtime, args.project, args.task, action, args.proposal_sha256)
            result = {"session": plan["session"], "approval_sha256": plan["approval_sha256"]}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("BROWSER_WORKER=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
