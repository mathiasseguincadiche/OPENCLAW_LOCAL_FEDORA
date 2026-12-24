"""The Atelier's conversations, kept as a read-only archive (G05-T4b, R09, T-14).

``export`` copies each conversation of ``state/atelier-chats`` into
``state/atelier-archive``: the exact bytes (``<id>.json``) and a page to read
(``<id>.md``). Run again, it adds what is new and changes nothing else.

Nothing here deletes or rewrites a conversation, sends one to a model, resumes a turn or
carries an approval. A conversation is not imported into OpenClaw: its messages would
become the context of a role, under a project whose identity the Atelier did not record.

``check --backup ARCHIVE`` says whether the Atelier's history could be withdrawn later
(lot T6): every conversation archived whole, and the same bytes in a backup that has just
been restored in a throwaway folder. It withdraws nothing itself.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clawfedora import atelier_chat, chat_artifacts
from clawfedora.approval_view import _BLANK, exact
from clawfedora.lifecycle import restore_backup
from clawfedora.project_worker import worker_lock

SOURCE, ARCHIVE = "state/atelier-chats", "state/atelier-archive"
SUMS = "SHA256SUMS"
_SOURCE_NAME = re.compile(r"[0-9a-f]{32}\.json")
_PAGE_NAME = re.compile(r"[0-9a-f]{32}\.(?:json|md)")
# Written by the Atelier beside its conversations; neither is a conversation.
_COMPANION = re.compile(r"[0-9a-f]{32}(?:\.lock|\.json\.[0-9a-f]{16}\.tmp)")
_LEFTOVER = re.compile(r"\.[0-9a-f]{16}\.tmp")


def _private(folder: Path) -> Path:
    if any(path.is_symlink() for path in (folder.parent.parent, folder.parent, folder)):
        raise ValueError("dossier lié refusé")
    info = folder.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("dossier non privé (0700 requis)")
    return folder


def _bytes(path: Path) -> bytes:
    """A private regular file, read whole through a descriptor that follows no link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as reader:
        info = os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError("fichier non privé (0600 requis) ou irrégulier")
        return reader.read()


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _publish(path: Path, raw: bytes) -> None:
    temporary = path.with_name(f".{secrets.token_hex(8)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _date(value: Any) -> str:
    if type(value) is not int or not 0 <= value < 253_402_300_800:
        return "date inconnue"
    return datetime.fromtimestamp(value, UTC).strftime("%Y-%m-%d %H:%M UTC")


def _verbatim(text: str) -> list[str]:
    """The message in a code block: nothing in it is a link, an image or a title. What a
    screen would not show is named; the exact bytes stay in the ``.json``."""
    shown = "".join(char if char in "\n\t" or (char.isprintable() and char not in _BLANK)
                    else f"⟨U+{ord(char):04X}⟩" for char in text)
    fence = "`" * (max([2, *map(len, re.findall("`+", text))]) + 1)
    return [fence + "text", *shown.split("\n"), fence]


def page(document: dict[str, Any], digest: str) -> str:
    """One conversation to read; the same conversation always gives the same page."""
    project = document.get("project")
    out = [
        f"# {exact(str(document.get('title') or 'Sans titre')[:200])}", "",
        "> Archive en lecture seule d'une discussion de l'Atelier. Elle ne donne aucun ordre,",
        "> n'autorise rien et ne se reprend pas.", "",
        f"- Rôle : `{document['agent']}`",
        "- Projet noté par l'Atelier : " + (
            f"`{project}` (le nom seul : un projet recréé sous ce nom peut être un autre projet)"
            if project else "aucun"),
        f"- Créée : {_date(document.get('created'))} · modifiée : "
        f"{_date(document.get('updated'))}",
        f"- Original : `{document['id']}.json`, SHA-256 `{digest}`", ""]
    for number, message in enumerate(document["messages"], 1):
        who = "Vous" if message["role"] == "user" else "Réponse"
        out += [f"## {number}. {who}", "", *_verbatim(message["content"]), ""]
        if message.get("incomplete"):
            out += ["**Réponse incomplète** : le modèle a atteint sa limite de longueur.", ""]
        for item in message.get("artifacts", []):
            out.append(f"- Fichier `{item['name']}` · {item['size']} octets · SHA-256 "
                       f"`{item['sha256']}` (non copié ici : il reste dans l'espace du rôle)")
        if message.get("artifacts"):
            out.append("")
    abandoned = [record["intent"] for record in document.get("recoveries", [])]
    waiting = [document["pending"]] if document.get("pending") else []
    for title, intents in (("Demandes abandonnées après un arrêt incertain", abandoned),
                           ("Demande dont la fin est inconnue", waiting)):
        if intents:
            out += [f"## {title}", "", "Elles n'ont pas de réponse et ne sont jamais rejouées.", ""]
        for intent in intents:
            out += [f"{_date(intent['started'])} :", "", *_verbatim(intent["message"]), ""]
    return "\n".join(out)


def _continues(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """The archived conversation is the beginning of this one, not another or a longer one."""
    kept, now = old["messages"], new["messages"]
    gone, records = old.get("recoveries", []), new.get("recoveries", [])
    same = all(old.get(key) == new.get(key) for key in ("id", "agent", "project", "created"))
    return bool(same and now[:len(kept)] == kept and records[:len(gone)] == gone)


def _sums(folder: Path) -> dict[str, str]:
    path = folder / SUMS
    if not os.path.lexists(path):
        return {}
    found: dict[str, str] = {}
    for line in _bytes(path).decode("utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not _PAGE_NAME.fullmatch(name) \
                or name in found:
            raise ValueError("liste d'empreintes de l'archive invalide")
        found[name] = digest
    return found


def _sources(runtime: Path) -> tuple[list[str], list[str]]:
    """Every conversation, and every file that should not be there: none is passed over."""
    folder = runtime / SOURCE
    if not os.path.lexists(folder):
        return [], []
    names = sorted(os.listdir(_private(folder)))
    return ([name[:-5] for name in names if _SOURCE_NAME.fullmatch(name)],
            [name for name in names
             if not _SOURCE_NAME.fullmatch(name) and not _COMPANION.fullmatch(name)])


def _conversation(runtime: Path, ident: str) -> tuple[bytes, dict[str, Any]]:
    document = atelier_chat.read(runtime, ident)
    raw = _bytes(runtime / SOURCE / f"{ident}.json")
    if json.loads(raw) != document:
        raise ValueError("conversation modifiée pendant la lecture")
    return raw, document


def _archived(folder: Path, name: str, sums: dict[str, str]) -> bytes | None:
    """The archived original, or nothing yet; one that changed since is refused."""
    if not os.path.lexists(folder / name):
        if name in sums:
            raise ValueError("fichier disparu de l'archive")
        return None
    raw = _bytes(folder / name)
    if name in sums and _sha(raw) != sums[name]:
        raise ValueError("fichier modifié dans l'archive")
    return raw


@contextmanager
def _quiet(runtime: Path) -> Iterator[None]:
    """No conversation is being written, and no other export runs."""
    if not (runtime / ".openclaw-fedora-runtime").is_file():
        raise ValueError("runtime géré requis")
    with worker_lock(runtime, allow_gaming=True):
        yield


def export(runtime: Path) -> dict[str, Any]:
    """Archive every conversation; what cannot be is named, and nothing is replaced by less."""
    with _quiet(runtime):
        folder = runtime / ARCHIVE
        if not os.path.lexists(folder):
            folder.mkdir(mode=0o700)
        _private(folder)
        for name in os.listdir(folder):  # left by an interrupted export
            if _LEFTOVER.fullmatch(name):
                (folder / name).unlink()
        sums = _sums(folder)
        idents, strays = _sources(runtime)
        done: dict[str, list[str]] = {"added": [], "extended": [], "unchanged": []}
        refused = [{"file": name, "reason": "fichier inattendu"} for name in strays]
        for ident in idents:
            original, reading = f"{ident}.json", f"{ident}.md"
            try:
                raw, document = _conversation(runtime, ident)
                interrupted = os.path.lexists(folder / original) and _bytes(
                    folder / original) == raw
                kept = raw if interrupted else _archived(folder, original, sums)
                if kept is not None and kept != raw and not _continues(
                        json.loads(kept), document):
                    raise ValueError("l'archive contient une autre version, plus complète ou "
                                     "différente : elle est gardée")
                text = page(document, _sha(raw)).encode()
            except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
                reason = "lecture impossible" if isinstance(exc, OSError) else str(exc)
                refused.append({"file": original, "reason": reason[:200]})
                continue
            if kept != raw:
                _publish(folder / original, raw)
            if not os.path.lexists(folder / reading) or _bytes(folder / reading) != text:
                _publish(folder / reading, text)
            state = "added" if kept is None else "unchanged" if kept == raw else "extended"
            done[state].append(ident)
            sums[original], sums[reading] = _sha(raw), _sha(text)
        listing = "".join(f"{sums[name]}  {name}\n" for name in sorted(sums)).encode()
        if not os.path.lexists(folder / SUMS) or _bytes(folder / SUMS) != listing:
            _publish(folder / SUMS, listing)
        return {"verdict": "PARTIAL" if refused else "ARCHIVED", "conversations": len(idents),
                **{key: len(value) for key, value in done.items()}, "refused": refused,
                "archive": ARCHIVE, "deleted": 0}


def check(runtime: Path, backup: Path | None = None) -> dict[str, Any]:
    """Whether each conversation is in the archive and in a restored backup, byte for byte."""
    problems: list[str] = []
    missing_files = 0
    with _quiet(runtime):
        folder = runtime / ARCHIVE
        idents, strays = _sources(runtime)
        problems += [f"{name} : fichier inattendu" for name in strays]
        present = os.path.lexists(folder)
        sums = _sums(_private(folder)) if present else {}
        files = dict(sums)
        if present:
            known = {*sums, SUMS}
            problems += [f"{name} : fichier inattendu dans l'archive"
                         for name in sorted(os.listdir(folder)) if name not in known]
        for name in sorted(sums):
            try:
                _archived(folder, name, sums)
            except (OSError, ValueError) as exc:
                problems.append(f"{name} : "
                                + ("illisible" if isinstance(exc, OSError) else str(exc)))
        for ident in idents:
            name = f"{ident}.json"
            try:
                raw, document = _conversation(runtime, ident)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                problems.append(f"{name} : conversation illisible")
                continue
            files[f"source:{name}"] = _sha(raw)
            if sums.get(name) != _sha(raw):
                problems.append(f"{name} : absente de l'archive ou plus récente qu'elle")
            for message in document["messages"]:
                for item in message.get("artifacts", []):
                    try:
                        chat_artifacts.native_bytes(runtime, document["agent"], item)
                    except (OSError, ValueError, KeyError, TypeError):
                        missing_files += 1
        if not sums and idents:
            problems.append("aucune archive : lancer l'export")
        restored = None
        if backup is not None:
            with tempfile.TemporaryDirectory(prefix="clawfedora-history-") as temporary:
                target = Path(temporary) / "restored"
                restore_backup(backup, target)
                restored = True
                for name, digest in sorted(files.items()):
                    source, _, plain = name.rpartition(":")
                    path = target / (SOURCE if source else ARCHIVE) / plain
                    if not path.is_file() or _sha(path.read_bytes()) != digest:
                        restored = False
                        problems.append(f"{plain} : absent ou différent dans la sauvegarde "
                                        f"({'conversation' if source else 'archive'})")
    ready = not problems and restored is True
    return {"verdict": "READY" if ready else "NOT_READY", "conversations": len(idents),
            "archived": sum(name.endswith(".json") for name in sums),
            "backup": {None: "NOT_CHECKED", True: "RESTORED_IDENTICAL",
                       False: "DIFFERENT"}[restored],
            "files_not_found": missing_files, "problems": problems[:50],
            "problem_count": len(problems), "deleted": 0}
