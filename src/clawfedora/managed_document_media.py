"""Operator-approved, task-bound media packs. No model-selected disk paths."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
from pathlib import Path
from typing import Any

from clawfedora.document_media import _read, load_figures
from clawfedora.document_spec import PATH, SHA, canonical_bytes, normalize
from clawfedora.structured_response import parse_response

MARKER = "context/document-media.json"
MAX_PACK = 200_000
MAX_RAW = 120_000
EXTENSIONS = {".png", ".jpg", ".jpeg", ".drawio", ".svg"}


def _digest(value: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _metadata(item: dict[str, Any]) -> dict[str, str]:
    path, sha, visibility = (item.get(key) for key in ("path", "sha256", "visibility"))
    if (
        not isinstance(path, str) or len(path) > 240 or PATH.fullmatch(path) is None
        or any(part in {".", ".."} for part in path.split("/"))
        or Path(path).suffix.lower() not in EXTENSIONS
        or not isinstance(sha, str) or SHA.fullmatch(sha) is None
        or visibility not in ("private", "public")
    ):
        raise ValueError("métadonnées média invalides")
    return {"path": path, "sha256": sha, "visibility": str(visibility)}


def decode_pack(content: str) -> tuple[dict[str, bytes], dict[str, dict[str, str]]]:
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_PACK:
        raise ValueError("paquet média hors budget")
    raw = parse_response(content, {"type": "object"})
    if set(raw) != {"schema", "assets"} or type(raw["schema"]) is not int or raw["schema"] != 1:
        raise ValueError("version de paquet média inconnue")
    if not isinstance(raw["assets"], list) or not 1 <= len(raw["assets"]) <= 24:
        raise ValueError("inventaire média hors limites")
    assets: dict[str, bytes] = {}
    metadata: dict[str, dict[str, str]] = {}
    total = 0
    for item in raw["assets"]:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "visibility", "data"}:
            raise ValueError("entrée de paquet média invalide")
        record = _metadata(item)
        path = record["path"]
        if path in assets or not isinstance(item["data"], str):
            raise ValueError("média dupliqué ou données invalides")
        try:
            data = base64.b64decode(item["data"], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("encodage média invalide") from exc
        total += len(data)
        if not data or total > MAX_RAW or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("empreinte média divergente ou budget dépassé")
        assets[path] = data
        metadata[path] = record
    return assets, metadata


def create_pack(root: Path, records: list[dict[str, Any]]) -> str:
    """Only operator CLI calls this function with an explicit directory."""
    if not 1 <= len(records) <= 24:
        raise ValueError("inventaire média hors limites")
    items = []
    total = 0
    for record in records:
        if not isinstance(record, dict) or set(record) != {"path", "sha256", "visibility"}:
            raise ValueError("entrée d'inventaire média invalide")
        entry = _metadata(record)
        data = _read(root, entry["path"], EXTENSIONS)
        total += len(data)
        if total > MAX_RAW:
            raise ValueError("budget total des médias gérés dépassé")
        items.append({**entry, "data": base64.b64encode(data).decode("ascii")})
    pack = canonical_bytes({"schema": 1, "assets": items}).decode("utf-8")
    decode_pack(pack)
    return pack


def render_with_pack(content: str, kind: str, pack: str) -> bytes:
    from clawfedora.document_premium import PRINT_FORMATS, render_validated
    from clawfedora.presentation_documents import normalize_deck, render_validated_deck

    assets, metadata = decode_pack(pack)
    deck = normalize_deck(content) if kind == "pptx" else None
    if deck is None and kind not in PRINT_FORMATS:
        raise ValueError("média non applicable au format")
    spec = deck["document"] if deck is not None else normalize(content)
    declared = {source["path"]: source for source in spec["sources"]}
    for path, record in metadata.items():
        source = declared.get(path)
        if source is None or any(source[key] != record[key] for key in ("sha256", "visibility")):
            raise ValueError("média non déclaré ou classification divergente")
    figures, originals = load_figures(spec, None, assets=assets)
    if set(originals) != set(assets):
        raise ValueError("utiliser exactement les médias approuvés")
    if deck is not None:
        return render_validated_deck(deck, figures)
    return render_validated(spec, kind, figures)


def _path(runtime: Path, project: str, task: str) -> Path:
    from clawfedora.project_common import validate_project_id, validate_task_id

    return (
        runtime / "state/document-media" / validate_project_id(project)
        / validate_task_id(task) / "approval.json"
    )


def _approval(path: Path) -> dict[str, Any]:
    from clawfedora.notion_inventory_diff import _load_snapshot

    record = _load_snapshot(path)
    fields = {"schema", "project_id", "task_id", "role", "task_sha256", "pack"}
    if not isinstance(record, dict) or set(record) != fields | {"approval_sha256"}:
        raise ValueError("autorisation média invalide")
    if record["schema"] != 1 or _digest({key: record[key] for key in fields}) != (
        record["approval_sha256"]
    ):
        raise ValueError("empreinte d'autorisation média divergente")
    decode_pack(record["pack"])
    return record


def approve(
    runtime: Path, project_id: str, task_id: str, media_dir: Path,
    records: list[dict[str, Any]],
) -> str:
    from clawfedora.core_config import AGENT_IDS
    from clawfedora.learning import task_mode
    from clawfedora.notion_inventory_diff import _write_private_report
    from clawfedora.notion_worker_audit import _private_dir
    from clawfedora.project_common import project_path, read_json, validate_task_id
    from clawfedora.project_worker import worker_lock

    task_id = validate_task_id(task_id)
    with worker_lock(runtime, allow_gaming=True):
        project = project_path(runtime, project_id)
        meta = read_json(project / "project.json")
        if meta["status"] not in {"ASSIGNED", "IN_PROGRESS"}:
            raise ValueError("projet assigné requis")
        task = read_json(project / "context/tasks" / f"{task_id}.json")["task"]
        assignment = next((item for item in read_json(
            project / "context/task_assignments.json",
        )["tasks"] if item.get("task_id") == task_id), None)
        if assignment is None or task.get("role") not in AGENT_IDS:
            raise ValueError("tâche média non assignée")
        if assignment.get("revision_reason"):
            task = {**task, "approved_revision": assignment["revision_reason"]}
        if task_mode(project, task) != "direct":
            raise ValueError("médias gérés réservés au mode direct")
        pack = create_pack(media_dir, records)
        body = {
            "schema": 1, "project_id": meta["project_id"], "task_id": task_id,
            "role": task["role"], "task_sha256": _digest(task), "pack": pack,
        }
        digest = _digest(body)
        path = _path(runtime, meta["project_id"], task_id)
        _private_dir(path.parent)
        _write_private_report(path, {**body, "approval_sha256": digest})
        return digest


def _binding(record: dict[str, Any]) -> dict[str, Any]:
    _assets, metadata = decode_pack(record["pack"])
    return {
        "approval_sha256": record["approval_sha256"], "role": record["role"],
        "assets": list(metadata.values()),
    }


def bind_snapshot(
    runtime: Path, project: str, task: dict[str, Any], snapshot: Path,
    *, local: bool, direct: bool,
) -> dict[str, Any] | None:
    from clawfedora.project_common import write_json

    if not local or not direct:
        return None
    path = _path(runtime, project, task["id"])
    if not path.exists() and not path.is_symlink():
        return None
    record = _approval(path)
    if (
        record["project_id"] != project or record["task_id"] != task["id"]
        or record["role"] != task["role"] or record["task_sha256"] != _digest(task)
    ):
        raise ValueError("autorisation média périmée")
    binding = _binding(record)
    write_json(snapshot / MARKER, binding)
    return binding


def active_pack(runtime: Path, workspace: Path, role: str, scope: str) -> str:
    from clawfedora.notion_worker_audit import SESSION
    from clawfedora.project_common import (
        project_path,
        read_json,
        sha256_file,
        validate_project_id,
        validate_task_id,
    )
    from clawfedora.project_control import is_paused, progress

    state = progress(runtime)
    if state.get("active") is not True or state.get("phase") != "running" or state.get(
        "role"
    ) != role:
        raise ValueError("médias réservés à la tâche locale active")
    project = validate_project_id(str(state.get("project_id", "")))
    task = validate_task_id(str(state.get("task_id", "")))
    session = str(state.get("session_id", ""))
    if SESSION.fullmatch(session) is None or scope != f"projects/{project}/{task}/{session}":
        raise ValueError("scope média hors tâche active")
    if is_paused(runtime, project_path(runtime, project)):
        raise ValueError("tâche média en pause")
    marker = workspace / scope / MARKER
    guard = workspace / scope / ".openclaw-fedora-input-guard.json"
    if (
        any(p.is_symlink() for p in (marker, guard, *marker.parents))
        or not marker.is_file() or not guard.is_file()
        or read_json(guard).get("files", {}).get(MARKER) != sha256_file(marker)
    ):
        raise ValueError("autorisation média absente du snapshot protégé")
    record = _approval(_path(runtime, project, task))
    if (
        record["role"] != role or record["project_id"] != project or record["task_id"] != task
        or read_json(marker) != _binding(record)
    ):
        raise ValueError("autorisation média modifiée ou hors périmètre")
    return str(record["pack"])


def revoke(runtime: Path, project: str, task: str, digest: str) -> None:
    from clawfedora.project_worker import worker_lock

    with worker_lock(runtime, allow_gaming=True):
        path = _path(runtime, project, task)
        if _approval(path)["approval_sha256"] != digest:
            raise ValueError("empreinte de révocation divergente")
        path.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autoriser un paquet média local pour une tâche")
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--task", required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    add = sub.add_parser("approve")
    add.add_argument("--media-dir", type=Path, required=True)
    add.add_argument("--manifest", type=Path, required=True)
    remove = sub.add_parser("revoke")
    remove.add_argument("--approval-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "approve":
            from clawfedora.notion_inventory_diff import _load_snapshot

            records = _load_snapshot(args.manifest)
            if not isinstance(records, list):
                raise ValueError("inventaire média attendu")
            digest = approve(args.runtime, args.project, args.task, args.media_dir, records)
            print(json.dumps({"status": "APPROVED", "approval_sha256": digest}))
        else:
            revoke(args.runtime, args.project, args.task, args.approval_sha256)
            print(json.dumps({"status": "REVOKED"}))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("DOCUMENT_MEDIA=REFUSED")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
