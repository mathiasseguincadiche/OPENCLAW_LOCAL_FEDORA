"""Documents written in the chat, kept in the project as proposals until the user accepts them.

A proposal is the text of a model answer, saved by the ``!garder`` command. It is data, not a
deliverable: accepting it adds a note to ``context/chat/notes`` that the roles and the chat can
read, with its origin. Nothing here touches ``intake``, ``deliverables`` or the project status,
so the independent audit and the packaging of the atelier are unchanged; turning a note into a
deliverable goes through a task and its audit (a later step of the plan).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from clawfedora.project_common import assert_no_symlinks, now, read_json, write_json

PROPOSALS = "context/chat/proposals"
NOTES = "context/chat/notes"
MAX_TEXT_BYTES = 100_000
MAX_PROPOSALS = 60
MAX_TITLE = 80
STATUSES = ("pending", "accepted", "refused")


def confined(runtime: Path, project: Path) -> Path:
    """The project's real path, checked to sit inside ``<runtime>/projects``. Every path used
    below is built from this value, never from the name received from the chat."""
    root = os.path.realpath(runtime / "projects")
    real = os.path.realpath(project)
    if not real.startswith(root + os.sep):
        raise ValueError("projet hors racine autorisée")
    return Path(real)


def _folder(runtime: Path, project: Path, relative: str) -> Path:
    base = confined(runtime, project)
    path = base / relative
    for part in (base / "context", base / "context/chat", path):
        if part.is_symlink():
            raise ValueError("dossier de propositions lié interdit")
    return path


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def clean_title(title: str, text: str) -> str:
    """A short single-line title: the one given, else the first line of the text."""
    candidate = title.strip()
    if not candidate:
        candidate = next((line for line in text.splitlines() if line.strip()), "")
    candidate = re.sub(r"[#*`|>\[\]\r\n]+", " ", candidate)
    candidate = re.sub(r"\s+", " ", candidate).strip()
    return candidate[:MAX_TITLE] or "Sans titre"


def _path(runtime: Path, project: Path, number: int) -> Path:
    if not 1 <= number <= 999:
        raise ValueError("numéro de proposition invalide")
    return _folder(runtime, project, PROPOSALS) / f"proposition-{number:03d}.json"


def load_all(runtime: Path, project: Path) -> list[dict[str, Any]]:
    folder = _folder(runtime, project, PROPOSALS)
    if not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.glob("proposition-*.json"))[: MAX_PROPOSALS + 10]:
        if path.is_symlink():
            continue
        try:
            record = read_json(path)
        except (OSError, ValueError):
            continue
        if (
            isinstance(record.get("number"), int)
            and record.get("status") in STATUSES
            and isinstance(record.get("text"), str)
        ):
            rows.append(record)
    return rows


def get(runtime: Path, project: Path, number: int) -> dict[str, Any]:
    path = _path(runtime, project, number)
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"proposition {number} introuvable (`!propositions`)")
    record = read_json(path)
    if record.get("status") not in STATUSES or not isinstance(record.get("text"), str):
        raise ValueError(f"proposition {number} illisible")
    return record


def save(
    runtime: Path, project: Path, text: str, title: str, route: str, model: str
) -> dict[str, Any]:
    """Store a model answer as a pending proposal. The caller holds the worker lock."""
    body = text.strip()
    if not body:
        raise ValueError("aucune réponse à garder: demandez d'abord le document au rôle")
    if len(body.encode()) > MAX_TEXT_BYTES:
        raise ValueError(f"réponse trop longue pour une proposition ({MAX_TEXT_BYTES // 1000} Ko)")
    assert_no_symlinks(confined(runtime, project), label="projet")
    rows = load_all(runtime, project)
    if len(rows) >= MAX_PROPOSALS:
        raise ValueError("trop de propositions: en refuser quelques-unes d'abord")
    number = max((r["number"] for r in rows), default=0) + 1
    if number > 999:
        raise ValueError("trop de propositions dans ce projet")
    record = {
        "number": number,
        "title": clean_title(title, body),
        "created_at": now(),
        "route": "local",
        "model": re.sub(r"[^\w .:/·()+-]", "", model)[:60],
        "sha256": digest(body),
        "size": len(body.encode()),
        "status": "pending",
        "text": body,
    }
    write_json(_path(runtime, project, number), record)
    return record


def shown_digest(record: dict[str, Any]) -> str:
    """Everything a person reads of a proposal and that acceptance writes in the note, not
    only its text: another title or model is another content (CA-583-01)."""
    return digest(json.dumps([record.get(key) for key in (
        "number", "title", "route", "model", "sha256", "text")]))


def pending_digest(runtime: Path, project: Path, number: int) -> str | None:
    """What an approval of this proposal covers now, or None when it can't be approved."""
    try:
        record = get(runtime, project, number)
    except (OSError, ValueError):
        return None
    if record["status"] != "pending" or digest(record["text"]) != record.get("sha256"):
        return None
    return shown_digest(record)


def refuse(runtime: Path, project: Path, number: int) -> dict[str, Any]:
    record = get(runtime, project, number)
    if record["status"] != "pending":
        raise ValueError(f"la proposition {number} est déjà décidée")
    record.update(status="refused", decided_at=now())
    write_json(_path(runtime, project, number), record)
    return record


def _note_text(record: dict[str, Any]) -> str:
    return (
        f"<!-- Note acceptée par l'utilisateur depuis le chat. Texte écrit par un modèle "
        f"({record['route']}, {record['model']}), non vérifié. proposition {record['number']}, "
        f"sha256 {record['sha256']} -->\n\n{record['text']}\n"
    )


def accept(runtime: Path, project: Path, number: int, expected_sha256: str,
           shown: str | None = None) -> dict[str, Any]:
    """Add the proposal to the project notes. Only called after a valid approval phrase,
    with the digest of what was ``shown`` for it."""
    record = get(runtime, project, number)
    if record["status"] != "pending":
        raise ValueError(f"la proposition {number} est déjà décidée")
    if digest(record["text"]) != expected_sha256 or record.get("sha256") != expected_sha256 or (
            shown is not None and shown_digest(record) != shown):
        raise ValueError("la proposition a changé depuis le code: rien n'est accepté")
    notes = _folder(runtime, project, NOTES)
    notes.mkdir(parents=True, exist_ok=True)
    target = notes / f"note-{number:03d}.md"
    target.write_text(_note_text(record), encoding="utf-8")
    note = target.relative_to(confined(runtime, project)).as_posix()
    record.update(status="accepted", decided_at=now(), note=note)
    write_json(_path(runtime, project, number), record)
    return record


def accepted_notes(runtime: Path, project: Path, limit: int = 10) -> list[dict[str, Any]]:
    rows = [r for r in load_all(runtime, project) if r["status"] == "accepted"]
    return [
        {
            "number": r["number"],
            "title": r["title"],
            "file": r.get("note", ""),
            "excerpt": r["text"][:300],
        }
        for r in rows[-limit:]
    ]


def accepted_references(
    runtime: Path, project: Path, *, limit: int, include_excerpt: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    """Read traceable recent acceptances and count divergent note/proposal pairs."""
    if limit <= 0:
        return [], 0
    base = confined(runtime, project)
    notes = _folder(runtime, project, NOTES)
    selected = [row for row in load_all(runtime, project) if row["status"] == "accepted"][-limit:]
    references: list[dict[str, Any]] = []
    unverified = 0
    for record in selected:
        try:
            number = record["number"]
            if type(number) is not int:
                raise ValueError("numéro de proposition invalide")
            source = _path(runtime, project, number)
            note = notes / f"note-{number:03d}.md"
            relative = note.relative_to(base).as_posix()
            if (
                record.get("note") != relative or source.is_symlink() or note.is_symlink()
                or not note.is_file() or not source.is_file()
                or digest(record["text"]) != record.get("sha256")
                or not isinstance(record.get("title"), str)
            ):
                raise ValueError("note acceptée différente de la proposition")
            expected = _note_text(record).encode("utf-8")
            windows = expected.replace(b"\n", b"\r\n")
            if note.stat().st_size not in (len(expected), len(windows)):
                raise ValueError("taille de la note acceptée différente de la proposition")
            source_bytes = source.read_bytes()
            note_bytes = note.read_bytes()
            if json.loads(source_bytes) != record or note_bytes not in (expected, windows):
                raise ValueError("proposition ou note acceptée modifiée")
            references.append({
                "number": number, "title": record["title"], "accepted_at": record.get("decided_at"),
                "proposal_path": source.relative_to(base).as_posix(),
                "proposal_sha256": hashlib.sha256(source_bytes).hexdigest(),
                "note_path": relative, "note_sha256": hashlib.sha256(note_bytes).hexdigest(),
                **({"excerpt": record["text"][:300]} if include_excerpt else {}),
            })
        except (OSError, ValueError, KeyError, TypeError):
            unverified += 1
    return references, unverified
