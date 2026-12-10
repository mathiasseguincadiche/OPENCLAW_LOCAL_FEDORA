"""Persistent FIFO of at most four projects, served by the single GPU worker (#124).

The queue never starts anything on its own: ``run_next`` is an explicit operator call.
Each pass runs one project through ``run_project_tasks`` (which holds ``worker_lock``),
then rotates it to the back while it still has work. Pause, resume and cancel are
idempotent and survive a crash: a pass interrupted while ``RUNNING`` is put back in
the queue by the next call, and the worker's own task recovery takes over.
"""

from __future__ import annotations

import fcntl
import os
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from clawfedora.project_common import now, project_path, read_json, validate_project_id, write_json
from clawfedora.project_control import clear_pause, request_pause
from clawfedora.project_engine import current_status

MAX_PROJECTS = 4
RUNNABLE = {"ASSIGNED", "IN_PROGRESS"}
STATES = {"QUEUED", "PAUSED", "RUNNING", "BLOCKED"}
SCHEMA = 1

Runner = Callable[[Path, Path, Path], list[dict[str, Any]]]
Consent = Callable[[Path, Path, Path], dict[str, Any]]


def queue_path(runtime: Path) -> Path:
    return runtime / "state" / "project-queue.json"


@contextmanager
def _locked(runtime: Path) -> Iterator[list[dict[str, Any]]]:
    """Serialize queue edits; distinct from the worker lock so listing never waits on a run."""
    state = runtime / "state"
    if runtime.is_symlink() or state.is_symlink():
        raise ValueError("file de projets dans un runtime lié")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = state / "project-queue.lock"
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("verrou de file non régulier")
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            entries = _load(runtime)
            before = [dict(entry) for entry in entries]
            yield entries
            if entries != before:
                write_json(queue_path(runtime), {"schema_version": SCHEMA, "entries": entries})
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _load(runtime: Path) -> list[dict[str, Any]]:
    path = queue_path(runtime)
    if path.is_symlink():
        raise ValueError("file de projets liée")
    if not path.exists():
        return []
    data = read_json(path)
    entries = data.get("entries")
    if data.get("schema_version") != SCHEMA or not isinstance(entries, list):
        raise ValueError("file de projets illisible : schéma inattendu")
    seen: set[str] = set()
    for entry in entries:
        if (
            not isinstance(entry, dict) or entry.get("state") not in STATES
            or not isinstance(entry.get("project_id"), str)
            or validate_project_id(entry["project_id"]) in seen
        ):
            raise ValueError("file de projets illisible : entrée invalide ou dupliquée")
        seen.add(entry["project_id"])
    if len(entries) > MAX_PROJECTS:
        raise ValueError("file de projets illisible : plus de quatre projets")
    return entries


def _find(entries: list[dict[str, Any]], project_id: str) -> dict[str, Any] | None:
    return next((entry for entry in entries if entry["project_id"] == project_id), None)


def _view(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "max_projects": MAX_PROJECTS,
        "entries": [{"position": index, **entry} for index, entry in enumerate(entries, 1)],
    }


def list_queue(runtime: Path) -> dict[str, Any]:
    with _locked(runtime) as entries:
        return _view(entries)


def enqueue(runtime: Path, project_id: str) -> dict[str, Any]:
    """Add at the back. Already queued: unchanged. A fifth project is refused, not dropped."""
    project_id = validate_project_id(project_id)
    project = project_path(runtime, project_id)
    if current_status(project) not in RUNNABLE:
        raise ValueError("file : projet ASSIGNED ou IN_PROGRESS requis (plan approuvé)")
    with _locked(runtime) as entries:
        if _find(entries, project_id) is None:
            if len(entries) >= MAX_PROJECTS:
                raise ValueError("file pleine : quatre projets au plus, en retirer un d'abord")
            entries.append({"project_id": project_id, "state": "QUEUED", "queued_at": now()})
        return _view(entries)


def pause(runtime: Path, project_id: str) -> dict[str, Any]:
    """Keep the place in the queue; a running pass stops at the next task boundary."""
    project_id = validate_project_id(project_id)
    with _locked(runtime) as entries:
        entry = _find(entries, project_id)
        if entry is None:
            raise ValueError("projet absent de la file")
        if entry["state"] != "PAUSED":
            request_pause(runtime, project_path(runtime, project_id))
            entry["state"] = "PAUSED"
            entry.pop("reason", None)
        return _view(entries)


def resume(runtime: Path, project_id: str) -> dict[str, Any]:
    """Make a paused or blocked entry eligible again, keeping its position."""
    project_id = validate_project_id(project_id)
    with _locked(runtime) as entries:
        entry = _find(entries, project_id)
        if entry is None:
            raise ValueError("projet absent de la file")
        if entry["state"] in {"PAUSED", "BLOCKED"}:
            entry["state"] = "QUEUED"
            entry.pop("reason", None)
        return _view(entries)


def cancel(runtime: Path, project_id: str) -> dict[str, Any]:
    """Leave the queue. The project itself and its files are untouched. Absent: no-op."""
    project_id = validate_project_id(project_id)
    with _locked(runtime) as entries:
        entry = _find(entries, project_id)
        if entry is not None:
            if entry["state"] == "RUNNING":
                request_pause(runtime, project_path(runtime, project_id))
            entries.remove(entry)
        return _view(entries)


def _default_runner(repo_root: Path, runtime: Path, project: Path) -> list[dict[str, Any]]:
    from clawfedora.project_worker import run_project_tasks

    return run_project_tasks(repo_root, runtime, project, resume=True)


def _default_consent(repo_root: Path, runtime: Path, project: Path) -> dict[str, Any]:
    from clawfedora.project_cloud import consent_state

    return consent_state(repo_root, runtime, project)


def _worker_busy(runtime: Path) -> bool:
    from clawfedora.project_worker import worker_lock

    try:
        with worker_lock(runtime):
            return False
    except ValueError as exc:
        if "déjà actif" in str(exc):
            return True
        raise


def run_next(
    repo_root: Path, runtime: Path, *, apply: bool = False,
    runner: Runner | None = None, consent: Consent | None = None,
) -> dict[str, Any]:
    """Serve the head of the queue once. Without ``apply``, only say what would run."""
    busy = _worker_busy(runtime)
    with _locked(runtime) as entries:
        for entry in entries:
            if entry["state"] == "RUNNING" and not busy:
                entry["state"] = "QUEUED"
                entry["reason"] = "passage interrompu repris (arrêt ou redémarrage)"
        if busy:
            return {"result": "BUSY", "reason": "un worker GPU est déjà actif", **_view(entries)}
        head = next((entry for entry in entries if entry["state"] == "QUEUED"), None)
        if head is None:
            return {"result": "EMPTY", **_view(entries)}
        project = project_path(runtime, head["project_id"])
        status = current_status(project)
        if status not in RUNNABLE:
            entries.remove(head)
            return {"result": "REMOVED", "project_id": head["project_id"],
                    "reason": f"projet {status} : plus rien à exécuter", **_view(entries)}
        # Checked at dequeue time, not at enqueue time: sources or consent may have changed.
        state = (consent or _default_consent)(repo_root, runtime, project)
        if state.get("state") not in {"none", "granted"}:
            head["state"] = "BLOCKED"
            head["reason"] = str(state.get("reason", "accord cloud à revoir"))
            return {"result": "BLOCKED", "project_id": head["project_id"],
                    "consent": state, **_view(entries)}
        if not apply:
            return {"result": "PLAN", "project_id": head["project_id"],
                    "consent": state, **_view(entries)}
        head["state"] = "RUNNING"
        head["started_at"] = now()
        head.pop("reason", None)
        project_id = head["project_id"]
    clear_pause(runtime, project)
    try:
        results = (runner or _default_runner)(repo_root, runtime, project)
    except ValueError as exc:
        with _locked(runtime) as entries:
            if (failed := _find(entries, project_id)) is not None:
                failed["state"] = "QUEUED"
                failed["reason"] = str(exc)[:300]
            return {"result": "NOT_RUN", "project_id": project_id,
                    "reason": str(exc)[:300], **_view(entries)}
    with _locked(runtime) as entries:
        served = _find(entries, project_id)
        if served is None:
            outcome = "CANCELLED"
        else:
            entries.remove(served)
            served.pop("started_at", None)
            if served["state"] == "PAUSED" or any(r.get("status") == "PAUSED" for r in results):
                served["state"], outcome = "PAUSED", "PAUSED"
                entries.append(served)
            elif current_status(project) in RUNNABLE:
                served["state"], outcome = "QUEUED", "ROTATED"
                entries.append(served)
            else:
                outcome = "DONE"
        return {"result": outcome, "project_id": project_id,
                "tasks": [{"task_id": r.get("task_id"), "status": r.get("status")}
                          for r in results],
                "consent": state, **_view(entries)}
