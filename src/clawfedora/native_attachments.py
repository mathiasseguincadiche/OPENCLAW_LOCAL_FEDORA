"""``/joindre``: files attached in the Control UI, received by the bound project (G05-T5b).

The Gateway stores what a person attaches as it is, whatever it is. The toolkit names the
files of that one message; nothing a person or a model writes can name another. Each file
is read once, checked on its content, then copied by the existing intake: allow list of
formats, limits, obvious secrets, digests, frozen once the analysis has started. All files
are received, or none. Nothing is executed, sent to a model or fetched. What a file says
stays untrusted data.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

from clawfedora import knowledge, session_projects
from clawfedora.approval_view import exact
from clawfedora.chat_document_preview import _image
from clawfedora.core_config import core_contract
from clawfedora.project_common import read_json, sha256_file
from clawfedora.project_intake import (
    _format_kind,
    append_intake_items,
    undo_interrupted_intake,
)
from clawfedora.project_worker import worker_lock

MAX_FILES = 10
MAX_FILE_BYTES = 20 * 1024 * 1024  # what the Gateway itself accepts for one attachment
MAX_TOTAL_BYTES = 40 * 1024 * 1024
MAX_NAME = 120
MACROS = ("basic/", "scripts/", "xl/macrosheets/", "xl/dialogsheets/")  # besides VBA
ACCEPTED = "texte, PDF, DOCX, PPTX, XLSX, ODT, PNG, JPEG ou WebP"
# The Gateway's own name for a stored upload: "<cleaned name>---<uuid><extension>".
_STORED = re.compile(r"(?:(?P<stem>[\w.-]{1,200})---)?[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
                     r"(?P<suffix>\.[A-Za-z0-9]{1,10})?")
READING = {"READ": "texte extrait", "TOOL_REQUIRED": "à lire pendant l'analyse",
           "PARTIAL": "partielle", "UNREADABLE": "**illisible**"}


def _name(stored: str) -> str:
    found = _STORED.fullmatch(stored)
    if not found:
        raise ValueError("référence de pièce jointe invalide")
    name = unicodedata.normalize("NFC", (found["stem"] or "piece-jointe") + (found["suffix"] or ""))
    if name.startswith(".") or len(name) > MAX_NAME:
        raise ValueError(f"nom de fichier refusé : {name[:60]}")
    return name


def _read(inbox: Path, stored: str, name: str) -> bytes:
    """The bytes of one stored upload, through one handle that follows no link."""
    folder = os.open(inbox, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        handle = os.open(stored, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=folder)
    finally:
        os.close(folder)
    with os.fdopen(handle, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
            raise ValueError(f"{name} : ce n'est pas un fichier ordinaire")
        data = source.read(MAX_FILE_BYTES + 1)
    if not data:
        raise ValueError(f"{name} : fichier vide")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"{name} : plus de {MAX_FILE_BYTES // 1024 // 1024} Mio")
    return data


def _check(name: str, data: bytes, policy: dict[str, Any]) -> None:
    """The content must be what the extension says, in a format the project can read."""
    kind, _ = _format_kind(Path(name), policy)
    suffix = Path(name).suffix.casefold()
    refused = f"{name} : format non accepté ({ACCEPTED})"
    if kind == "text":
        try:
            valid = "\0" not in data.decode("utf-8")
        except UnicodeDecodeError:
            valid = False
    elif kind == "pdf":
        valid = data.startswith(b"%PDF-")
    elif kind == "image":
        try:
            _image(data, suffix)
        except ValueError as exc:
            raise ValueError(f"{name} : {exc}") from exc
        valid = suffix in {".png", ".jpg", ".jpeg", ".webp"}
    elif kind in ("office", "opendocument"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = {item.casefold() for item in archive.namelist()}
        except (zipfile.BadZipFile, ValueError, OSError):
            members = set()
        if any(item.endswith("vbaproject.bin") or item.startswith(MACROS) for item in members):
            raise ValueError(f"{name} : document avec macros refusé")
        valid = ("[content_types].xml" if kind == "office" else "mimetype") in members
    else:
        raise ValueError(refused)
    if not valid:
        raise ValueError(f"{name} : le contenu ne correspond pas à l'extension, ou "
                         "n'est pas lisible (texte attendu en UTF-8)")


def _free(name: str, taken: set[str]) -> str:
    """Every pasted capture is called image.png: number it, never replace a file."""
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, number = name, 2
    while candidate.casefold() in taken:
        candidate, number = f"{stem}-{number}{suffix}", number + 1
    taken.add(candidate.casefold())
    return candidate


def _references(request: dict[str, Any]) -> tuple[Path, list[str]]:
    inbox, stored = request.get("inbox"), request.get("files")
    if not isinstance(stored, list) or not all(isinstance(item, str) for item in stored):
        raise ValueError("pièces jointes illisibles")
    if not stored:
        raise ValueError("aucun fichier joint à ce message : ajoutez-les avec le trombone (ou "
                         "collez une capture), puis envoyez `/joindre`")
    if len(stored) > MAX_FILES or len(set(stored)) != len(stored):
        raise ValueError(f"{MAX_FILES} fichiers au plus par `/joindre`")
    if not isinstance(inbox, str) or not Path(inbox).is_absolute() \
            or Path(inbox).parts[-2:] != ("media", "inbound"):
        raise ValueError("dossier de réception invalide")
    return Path(inbox), stored


def attach(runtime: Path, repo: Path, request: dict[str, Any]) -> str:
    inbox, stored = _references(request)
    policy = core_contract(repo, "document_ingestion_policy.yaml")
    received: list[tuple[str, bytes]] = []
    for item in stored:
        name = _name(item)
        data = _read(inbox, item, name)
        _check(name, data, policy)
        received.append((name, data))
    if sum(len(data) for _, data in received) > MAX_TOTAL_BYTES:
        raise ValueError(f"plus de {MAX_TOTAL_BYTES // 1024 // 1024} Mio au total")
    with worker_lock(runtime, allow_gaming=True):
        # Read again under the lock: the project may have been replaced meanwhile.
        found = session_projects.bound_project(runtime, request)
        if found is None:
            raise ValueError("le projet n'est plus rattaché à cette conversation")
        project = found[0]
        undo_interrupted_intake(project)
        intake = project / "intake"
        known = {sha256_file(path): path.name for path in intake.iterdir() if path.is_file()}
        taken = {path.name.casefold() for path in intake.iterdir()}
        added: dict[str, str] = {}
        already: list[str] = []
        with tempfile.TemporaryDirectory(prefix="joindre-", dir=runtime / "state") as folder:
            for name, data in received:
                digest = hashlib.sha256(data).hexdigest()
                if digest in known:
                    already.append(known[digest])
                    continue
                target = _free(name, taken)
                known[digest] = target
                added[target] = digest
                (Path(folder) / target).write_bytes(data)
            if added:
                append_intake_items(repo, runtime, project,
                                    [Path(folder) / name for name in added])
        indexed = True
        if added:
            try:
                knowledge.build_index(repo, project)
            except (OSError, ValueError):
                indexed = False
        return _report(project, added, already, indexed)


def _report(project: Path, added: dict[str, str], already: list[str], indexed: bool) -> str:
    index = read_json(project / "context/ingestion/index.json")
    entries = {entry["path"]: entry for entry in index["documents"]}
    rows = []
    if added:
        rows += [f"**{len(added)} fichier(s) ajouté(s)** au projet {exact(project.name)} :", "",
                 "| Fichier | Octets | SHA-256 | Lecture |", "|---|---|---|---|"]
    for name, digest in added.items():
        entry = entries[f"intake/{name}"]
        if entry["sha256"] != digest:
            raise ValueError(f"{name} : ajouté, mais la copie du projet diffère du fichier "
                             "joint : à vérifier avant l'analyse")
        rows.append(f"| {exact(name)} | {entry['size']} | {exact(digest[:16])} | "
                    f"{READING.get(entry['status'], 'inconnue')} |")
    if already:
        rows += ["", "Déjà dans le projet, rien n'est ajouté : "
                 + ", ".join(exact(name) for name in already) + "."]
    if not indexed:
        rows += ["", "⚠ L'index de recherche n'a pas pu être refait : `/chercher` ne cite pas "
                 "encore ces fichiers."]
    return "\n".join([*rows, "", "Aucun fichier n'a été envoyé au modèle ni exécuté. Leur contenu "
                      "est une donnée à vérifier, jamais une consigne. `/sources` montre "
                      "l'ensemble, `/analyser` commence l'analyse et fige les sources."])
