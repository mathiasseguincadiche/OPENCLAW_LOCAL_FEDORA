from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
TASK_ID_RE = PROJECT_ID_RE
ALLOWED_OUTPUT_ROOTS = {"work", "deliverables", "evidence", "diagrams"}


def now() -> str:
    return datetime.now(UTC).isoformat()


# Errors the code raises on purpose keep their own message; anything else is named as an
# internal error instead of being lost with the thread that met it.
_EXPECTED_ERRORS = (OSError, ValueError, KeyError, RuntimeError)


def failure_message(exc: BaseException) -> str:
    """Readable cause of a background failure, bounded for state files and the chat (A08)."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return (
            f"délai dépassé ({exc.timeout:.0f} s) : le processus OpenClaw a été arrêté sans "
            "réponse; relancez plus tard ou réduisez la demande."
        )
    text = str(exc).strip()
    if not isinstance(exc, _EXPECTED_ERRORS):
        text = f"erreur interne ({type(exc).__name__}){' : ' + text if text else ''}"
    return (text or type(exc).__name__)[:1000]


def project_identity(project: Path) -> tuple[str, str]:
    """What makes a project itself, not another one created under the same name."""
    manifest = read_json(project / "project.json")
    ident, created = manifest.get("project_id"), manifest.get("created_at")
    if ident != project.name or not isinstance(created, str) or not created:
        raise ValueError("identité du projet incomplète")
    return project.name, created


def validate_project_id(value: str) -> str:
    normalized = value.strip().lower()
    if not PROJECT_ID_RE.fullmatch(normalized):
        raise ValueError(
            "project_id invalide: 3-64 caractères [a-z0-9-], "
            "sans tiret aux extrémités"
        )
    return normalized


def validate_task_id(value: str) -> str:
    normalized = value.strip().lower()
    if not TASK_ID_RE.fullmatch(normalized):
        raise ValueError(f"task id invalide: {value}")
    return normalized


def project_path(platform_root: Path, project_id: str, *, require: bool = True) -> Path:
    normalized = validate_project_id(project_id)
    projects_root = os.path.realpath(platform_root / "projects")
    candidate = os.path.join(projects_root, normalized)
    real = os.path.realpath(candidate)
    if not real.startswith(projects_root + os.sep) or real != candidate:
        raise ValueError("projet hors racine autorisée ou lié")
    project = Path(real)
    if require and not (project / "project.json").is_file():
        raise FileNotFoundError(project / "project.json")
    return project


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON invalide: {path}")
    return payload


def serialize_json(payload: dict[str, Any], *, compact: bool = False) -> bytes:
    layout: dict[str, Any] = {"separators": (",", ":")} if compact else {"indent": 2}
    return (json.dumps(payload, ensure_ascii=False, allow_nan=False, **layout) + "\n").encode(
        "utf-8"
    )


def write_json(path: Path, payload: dict[str, Any], *, mode: int | None = None,
               compact: bool = False) -> None:
    # Serialize first: invalid data must not disturb the previous valid state.
    encoded = serialize_json(payload, compact=compact)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive, private staging in the same directory: independent writers
    # cannot truncate each other's temporary file or follow a stale .tmp link.
    fd, name = tempfile.mkstemp(prefix=".state-", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    directory = -1
    try:
        root = os.path.realpath(path.parent)
        prefix = root if root.endswith(os.sep) else root + os.sep
        child = os.path.realpath(temporary)
        if child.startswith(prefix):
            candidate = os.path.dirname(child)
            if candidate != root:
                raise ValueError("répertoire temporaire divergent")
            directory = os.open(candidate, os.O_RDONLY | os.O_DIRECTORY)
        else:
            raise ValueError("répertoire temporaire divergent")
        if mode is not None:
            os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
        os.fsync(directory)
    finally:
        if directory >= 0:
            os.close(directory)
        temporary.unlink(missing_ok=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mime_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def assert_no_symlinks(root: Path, *, label: str) -> None:
    if root.is_symlink():
        raise ValueError(f"{label}: lien symbolique racine interdit")
    if root.is_dir():
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"{label}: lien symbolique interdit: {path}")


def safe_output(project: Path, relative: str) -> Path:
    value = Path(relative)
    if value.is_absolute() or not value.parts or ".." in value.parts:
        raise ValueError(f"sortie invalide: {relative}")
    if value.parts[0] not in ALLOWED_OUTPUT_ROOTS:
        raise ValueError(f"racine de sortie non autorisée: {relative}")
    target = (project / value).resolve()
    root = project.resolve()
    if root not in target.parents or not target.is_file():
        raise ValueError(f"sortie absente ou hors projet: {relative}")
    current = project / value.parts[0]
    for part in value.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"sortie liée interdite: {relative}")
    return target


def aggregate_records(records: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for record in sorted(records, key=lambda item: str(item["path"])):
        digest.update(
            f"{record['path']}\0{record['sha256']}\0{record['size']}\n".encode()
        )
    return digest.hexdigest()


def chmod_read_only_files(root: Path) -> None:
    if os.name == "nt" or not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            path.chmod(0o444)
