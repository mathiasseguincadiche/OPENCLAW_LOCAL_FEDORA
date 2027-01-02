"""Local, deterministic change dossiers for documentary consequences (G11-2)."""
from __future__ import annotations

import contextlib
import copy
import difflib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import tempfile
import time
import unicodedata
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, TypeGuard

from clawfedora import (
    document_impact,
    document_signals,
    github_document_coherence,
    github_refresh,
    source_connectors,
)
from clawfedora.document_states import FolderState, State, differences
from clawfedora.project_common import (
    PROJECT_ID_RE,
    aggregate_records,
    assert_no_symlinks,
    now,
    read_json,
    serialize_json,
    write_json,
)

SCHEMA = 1
STATE_SCHEMA = 1
CHANGES = Path("context/changes")
MAP = Path("context/documentary-map.json")
STATE = Path("context/change-state.json")
SNAPSHOTS = Path("context/change-snapshots")
MAX_DOSSIERS = 100
MAX_ITEMS = 200
MAX_REASONS = 1000
MAX_CHANGES = 5000
MAX_GROUPED = 20
# The native helper answers in at most 32 000 bytes: past this, a cut is said, never silent.
MAX_TEXT_BYTES = 24_000
MAX_FILE_BYTES = 16_000_000
FULL = "trop volumineux pour être relu"
REGISTER = "suites.json"
RESTORE_FAILED = "restauration : "
NOT_APPROVED = ("aucune approbation connue ne porte sur la livraison présente sur le disque : "
                "remettre les fichiers approuvés, ou rouvrir le projet par une révision approuvée "
                "puis valider la nouvelle livraison")
ROW_INVALID = "état de dépôt invalide"
LOCK_TAKEN = "verrou du dossier de changement déjà pris"
# Independent project errors have two places. Past that, they share one that never leaves alone.
MAX_CAUSES = 2
TOO_MANY = "trop de causes distinctes pour être vérifiées une à une : "
IDENTIFIER = re.compile(r"chg-[a-z0-9][a-z0-9-]{0,80}")
HEX64 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# The form of a date; the calendar says the rest: see ``_is_date``.
DATE = re.compile(r"\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?"
                  r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", re.ASCII)
# The words written in each field, by this version and by every earlier one.
MARK = re.compile(r"NOT_CHECKED(?:_AFTER_RESTORE|_AFTER_IMPORT)?")
NEVER_READ = re.compile(rf"NEVER_CHECKED|{MARK.pattern}")
SNAPSHOT = re.compile(r"INITIAL_SNAPSHOT_ONLY|LOCAL_SNAPSHOT_(?:KNOWN|AFTER_RESTORE|AFTER_IMPORT)")
PAST = re.compile(r"NEVER_CHECKED_BEFORE_G11_2")
ORIGINS = {"livraison", "actualisation", "demande"}
# What is written for each followed repository: a type, a format, or names with their fingerprint.
REFERENCE_SHAPE = dict.fromkeys(
    ("commit", "delivery", "aggregate_sha256", "repository_commit", "snapshot"), str)
ROW_SHAPE: dict[str, Any] = {
    "last_analysis": {
        "analysis_id": HEX64, "dossier_id": IDENTIFIER,
        "base": REFERENCE_SHAPE, "target": REFERENCE_SHAPE,
        "base_content_sha256": HEX64, "target_content_sha256": HEX64, "rules_sha256": HEX64,
        "at": DATE, "complete": bool, "rules": (github_document_coherence.KEY, HEX64),
    },
    "pending": {
        "kind": str, "base": REFERENCE_SHAPE, "target": REFERENCE_SHAPE,
        "opened_by": re.compile("|".join(sorted(ORIGINS))),
        "created_at": DATE, "rules_sha256": HEX64, "package_manifest": str, "recalculate": bool,
        "uncommitted": int,
    },
    "last_error": {"at": DATE, "reason": str, "target": REFERENCE_SHAPE},
    "baseline": {"commit": COMMIT, "known": COMMIT, "past": PAST},
    "remote": {
        "github": {"at": DATE, "commit": COMMIT, "state": SNAPSHOT, "remote_confirmed": bool},
        "notion": MARK, "local_analysis": DATE,
    },
    "context_stale": bool,
}
# What a whole last analysis says. ``rules`` came later: an older one has none.
LAST_NEEDS = ("analysis_id", "base", "target", "base_content_sha256", "target_content_sha256",
              "rules_sha256", "at", "complete")
UNREADABLE = ("enregistrement illisible ou incohérent dans l'état du projet, conservé tel quel : "
              "remettre les fichiers du projet depuis une sauvegarde")
CARRIED = "lue avant la restauration ou l'import"
RESTORED = "sauvegarde restaurée, peut-être plus ancienne que la destination"
LEVELS = {"mineur", "normal", "structurant"}
STATES = {
    "A_EXAMINER", "A_ACTUALISER", "PROPOSE", "VERIFIE", "SANS_OBJET",
    "DIFFERENCE_VOULUE", "REPORTE", "NON_VERIFIABLE", "ACCEPTE_NON_VERIFIE",
}
OPEN_STATES = {"A_EXAMINER", "A_ACTUALISER", "PROPOSE", "REPORTE", "NON_VERIFIABLE"}
ORDINARY_CLOSED = {"VERIFIE", "SANS_OBJET", "DIFFERENCE_VOULUE"}
CLOSED_STATES = {"CLOS", "CLOS_AVEC_RESERVES", "ABANDONNE"}
# What forbids any closure, exceptional or not: the analysis itself is not up to date.
ANALYSIS_BLOCKERS = {
    "ANALYSE_EN_ATTENTE": "une analyse reste à terminer",
    "ANALYSE_EN_ERREUR": "la dernière analyse a échoué",
    "ANALYSE_PROJET_EN_ERREUR": "l'analyse du projet a échoué",
    "CONTEXTE_A_RECALCULER": "le contexte vient d'une restauration ou d'un import",
    "REGLES_MODIFIEES": "la carte documentaire a changé depuis la dernière analyse",
    "CARTE_ILLISIBLE": "la carte documentaire est illisible",
    "REFERENCE_NON_ANALYSEE": "un commit plus récent est connu et n'a pas été analysé",
    "REFERENCE_ILLISIBLE": "la dernière référence connue est illisible",
}
UNLOCATED = "DELIVERY_LOCATION_UNKNOWN"
CHECKED = {str(MAP), ROW_INVALID, LOCK_TAKEN}  # and a named dossier: see ``_repaired``
OWN_PLACE = {"delivery", RESTORE_FAILED}  # one of each at most: both leave by themselves
FULL_ERROR = re.compile(rf"({IDENTIFIER.pattern})\.json {FULL} : rien n'a été écrit"
                        r"(?: ; réduire l'écart analysé, clore ou abandonner ce dossier)?"
                        rf"|JSON illisible: ({IDENTIFIER.pattern})\.json")
# What the reading of the private map says, and nothing else does: first its own words, then those
# of earlier versions.
MAP_ERROR = re.compile(
    rf"(?:JSON illisible|JSON privé absent, lié ou trop volumineux|objet JSON requis): "
    rf"{re.escape(MAP.name)}|{re.escape(MAP.name)} : .+|carte documentaire invalide"
    r"|carte documentaire plus récente refusée sans modification"
    r"|correspondance des livrables invalide"
    r"|un livrable mappé doit être dans deliverables ou diagrams", re.DOTALL)
ITEM_IDENTIFIER = re.compile(r"i-[0-9]{2,4}")
TRANSITIONS = {
    "A_EXAMINER": {"A_ACTUALISER", "SANS_OBJET", "DIFFERENCE_VOULUE", "REPORTE",
                   "VERIFIE", "NON_VERIFIABLE"},
    "A_ACTUALISER": {"PROPOSE"},
    "PROPOSE": {"A_ACTUALISER", "A_EXAMINER", "VERIFIE"},
    "NON_VERIFIABLE": {"A_EXAMINER", "ACCEPTE_NON_VERIFIE"},
    "REPORTE": {"A_EXAMINER"},
}


class ChangeError(ValueError):
    """A change dossier operation was refused without hiding its cause."""


class FullError(ChangeError):
    """A private file that could not be read again: refused, and the previous one is intact."""


class SchemaError(ChangeError):
    """A dossier or exchange format is unsupported or invalid."""


class SuiteError(SchemaError):
    """The files of one full dossier are missing, or do not go together. ``main_lost``: even the
    dossier itself cannot be read, so its repository is unknown and nothing of it can be ended."""

    def __init__(self, identifier: str, repository: Any = None, *, main_lost: bool = False) -> None:
        super().__init__(f"{identifier} : " + (
            "son fichier principal manque ou est illisible, mais il est encore connu ici. "
            "Rien n'est supposé : remettre ensemble les fichiers de ce dossier depuis une sauvegarde"
            if main_lost else
            "ses derniers états, gardés à côté, manquent ou ne correspondent pas. "
            "Rien n'est supposé : remettre ensemble les fichiers de ce dossier depuis une "
            f"sauvegarde, ou `/changement abandonner {identifier} raison`"))
        self.identifier, self.repository, self.main_lost = identifier, repository, main_lost


class ClosureError(ChangeError):
    """The computed state of a dossier forbids its closure."""


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SchemaError("clé JSON en double")
    return result


def _read(path: Path, *, maximum: int = MAX_FILE_BYTES) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > maximum:
        raise SchemaError(f"JSON privé absent, lié ou trop volumineux: {path.name}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SchemaError(f"JSON illisible: {path.name}") from exc
    if not isinstance(value, dict):
        raise SchemaError(f"objet JSON requis: {path.name}")
    return value


def _schema(value: dict[str, Any]) -> int | None:
    """A number as it is written here. For Python, ``true`` and ``1.0`` equal 1: not for a file."""
    schema = value.get("schema")
    return schema if type(schema) is int else None


def _digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _relative(value: Any, *, label: str = "chemin") -> str:
    if not isinstance(value, str) or not value or len(value) > 240 or "\\" in value:
        raise SchemaError(f"{label} relatif requis")
    path = Path(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")):
        raise SchemaError(f"{label} hors périmètre")
    return value


def _identifier(value: Any) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise SchemaError("identifiant de dossier invalide")
    return value


def _folder(project: Path, *, create: bool = False) -> Path:
    context = project / "context"
    folder = project / CHANGES
    if project.is_symlink() or context.is_symlink() or folder.is_symlink():
        raise ChangeError("dossier de changement lié refusé")
    if create:
        context.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.mkdir(exist_ok=True, mode=0o700)
    return folder


@contextlib.contextmanager
def _lock(project: Path, *, create: bool = False) -> Iterator[None]:
    folder = _folder(project, create=create)
    try:
        fd = os.open(folder / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except FileNotFoundError as exc:
        raise ChangeError("aucun dossier de changement dans ce projet") from exc
    try:
        deadline = time.monotonic() + 1.0
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as exc:
                if time.monotonic() >= deadline:
                    raise ChangeError(LOCK_TAKEN) from exc
                time.sleep(0.01)
        yield
    finally:
        os.close(fd)


def _too_large(value: dict[str, Any]) -> bool:
    """Whether an open dossier could not be read again. The notices of a cut never decide alone."""
    silent = {**value, "coverage": {**(value.get("coverage") or {}), "limitations": []}}
    return len(serialize_json(silent)) > MAX_FILE_BYTES


def _delta(old: Any, new: Any) -> dict[str, Any]:
    """What makes ``new`` out of ``old``, without repeating what did not change."""
    if isinstance(old, dict) and isinstance(new, dict):
        return {"set": {key: new[key] for key in new if key not in old},
                "drop": [key for key in old if key not in new],
                "in": {key: _delta(old[key], new[key]) for key in new
                       if key in old and old[key] != new[key]}}
    if isinstance(old, list) and isinstance(new, list) and len(new) >= len(old):
        return {"at": {str(place): _delta(old[place], new[place]) for place in range(len(old))
                       if old[place] != new[place]}, "more": new[len(old):]}
    return {"is": new}


def _patched(old: Any, change: dict[str, Any]) -> Any:
    if "is" in change:
        return change["is"]
    if "more" in change:
        rows = [*old, *change["more"]]
        for place, inside in change["at"].items():
            rows[int(place)] = _patched(old[int(place)], inside)
        return rows
    return {**{key: _patched(value, change["in"][key]) if key in change["in"] else value
               for key, value in old.items() if key not in change["drop"]}, **change["set"]}


def _beside(path: Path) -> Path:
    """Where a full dossier keeps its last states. An earlier version ignores this name."""
    return path.with_name(f"suite-{path.name}")


def _register(folder: Path) -> tuple[bytes, dict[str, Any]]:
    """Which last states go with which full dossier: neither file can prove it alone. An entry
    names the pair of fingerprints in force, and while a write is under way the pair to come.
    Unreadable, it proves nothing: a dossier with a file beside it is then refused."""
    try:
        raw = (folder / REGISTER).read_bytes()
    except FileNotFoundError:
        return b"", {}
    try:
        value = _read(folder / REGISTER)
    except (OSError, ValueError):
        return raw, {}
    entries = value.get("dossiers")
    return raw, entries if _schema(value) == 1 and isinstance(entries, dict) else {}


def _is_digest(value: Any) -> bool:
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _is_pair(pair: Any) -> bool:
    """Two fingerprints as the register writes them; a dossier alone has no second one."""
    return isinstance(pair, list) and len(pair) == 2 and _is_digest(pair[0]) \
        and (pair[1] is None or _is_digest(pair[1]))


def _established_repository(entry: Any, value: dict[str, Any]) -> str | None:
    """The repository of a dossier whose pair of files disagrees, when the register still vouches
    for this very content. Readable is not enough: nothing may be set aside on its word alone.
    The pair to come only counts when it was announced from a registered one."""
    vouched = []
    for key in ("now", "next"):
        pair = entry.get(key) if isinstance(entry, dict) else None
        if pair is None or not _is_pair(pair):
            break
        vouched.append(pair[0])
    if _digest(value) not in vouched:
        return None
    source = value.get("source")
    declared = source.get("repository") if isinstance(source, dict) else None
    try:
        return declared if isinstance(declared, str) \
            and source_connectors._safe_repo(declared) == declared else None
    except ValueError:
        return None


def _pair_in_force(path: Path, entry: Any, value: dict[str, Any],
                   note: dict[str, Any] | None) -> list[str | None]:
    """The registered pair these two files are. Contents are compared, not their layout."""
    there = [_digest(value), None if note is None else _digest(note)]
    now_, next_ = (entry.get("now"), entry.get("next")) if isinstance(entry, dict) else (None, None)
    if there in (now_, next_):
        return there
    if next_ == [there[0], None]:  # written whole again: what is left beside is already in it
        return [there[0], None]
    raise SuiteError(path.stem, _established_repository(entry, value))


def _read_beside(path: Path, entry: Any, value: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return _read(_beside(path)) if os.path.lexists(_beside(path)) else None
    except (OSError, ValueError) as exc:
        raise SuiteError(path.stem, _established_repository(entry, value)) from exc


def _joined_with(value: dict[str, Any], note: dict[str, Any] | None) -> dict[str, Any]:
    """The dossier with its last states, whose shape is only trusted once it was applied."""
    if note is None:
        return value
    if _schema(note) != 1 or note.get("dossier") != _digest(value):
        raise SchemaError("suite de dossier incompatible")
    try:
        result: dict[str, Any] = _patched(value, note["change"])
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise SchemaError("suite de dossier illisible") from exc
    return result


def _files_now(path: Path) -> list[tuple[int, int, int] | None]:
    """Each write replaces a whole file: another one never has the same identity."""
    found: list[tuple[int, int, int] | None] = []
    for file in (path, _beside(path), path.parent / REGISTER):
        try:
            seen = file.lstat()
        except FileNotFoundError:
            found.append(None)
        else:
            found.append((seen.st_ino, seen.st_mtime_ns, seen.st_size))
    return found


def _read_main(path: Path, known: bool) -> dict[str, Any]:
    """``known``: what is kept beside it proves that this dossier exists."""
    try:
        return _read(path)
    except (OSError, ValueError) as exc:
        if known:
            raise SuiteError(path.stem, main_lost=True) from exc
        raise


def _read_whole(path: Path) -> dict[str, Any]:
    """A dossier and its last states. Missing, older or foreign ones are refused, never guessed."""
    while True:
        files = _files_now(path)
        _raw, entries = _register(path.parent)
        known = path.stem in entries or os.path.lexists(_beside(path))
        try:
            value = _read_main(path, known)
            if not known:
                return value
            entry = entries.get(path.stem)
            note = _read_beside(path, entry, value)
            pair = _pair_in_force(path, entry, value, note)
            return _joined_with(value, note if pair[1] else None)
        except SuiteError:
            if _files_now(path) == files:
                raise  # nobody was writing meanwhile: the files really disagree


def _identifiers(folder: Path) -> list[str]:
    """Every dossier that a file proves: its own, its last states, or their register."""
    kept = {path.stem.removeprefix("suite-") for path in folder.glob("suite-chg-*.json")}
    return sorted({path.stem for path in folder.glob("chg-*.json")
                   if not path.name.endswith(".schema-0.json")}
                  | {name for name in kept | set(_register(folder)[1])
                     if IDENTIFIER.fullmatch(name)})


def _write_register(folder: Path, entries: dict[str, Any]) -> None:
    if entries:
        write_json(folder / REGISTER, {"schema": 1, "dossiers": entries}, mode=0o600)
    else:
        (folder / REGISTER).unlink(missing_ok=True)


def _write_dossier(path: Path, value: dict[str, Any], *, mode: int, compact: bool,
                   beside: bool, repair: bool = False) -> None:
    """The dossier whole, or only its change beside it. Announced, written, then confirmed: after
    an interruption, the files are the pair before or the pair after, never something else."""
    raw, entries = _register(path.parent)
    if not beside and path.stem not in entries and not os.path.lexists(_beside(path)):
        return write_json(path, value, mode=mode, compact=compact)
    old = _read_main(path, True)
    entry = entries.get(path.stem)
    if repair:
        in_force = entry.get("now") if isinstance(entry, dict) else None
        _keep_apart(path.parent / REGISTER, raw if raw and not entries else b"")
        if os.path.lexists(_beside(path)):
            _keep_apart(_beside(path), _beside(path).read_bytes())
    elif entry is None and not os.path.lexists(_beside(path)):
        in_force = [_digest(old), None]
    else:
        in_force = _pair_in_force(path, entry, old, _read_beside(path, entry, old))
    change = _delta(old, value)
    note = {"schema": 1, "dossier": _digest(old), "change": change}
    if beside and (len(serialize_json(note)) > MAX_FILE_BYTES
                   or _digest(_patched(old, change)) != _digest(value)):
        raise FullError(f"{path.name} {FULL} : rien n'a été écrit")
    to_come = [_digest(old), _digest(note)] if beside else [_digest(value), None]
    _write_register(path.parent, {**entries, path.stem: {"now": in_force, "next": to_come}})
    if beside:
        write_json(_beside(path), note, mode=0o600)
        entries[path.stem] = {"now": to_come}
    else:
        write_json(path, value, mode=mode, compact=compact)
        _beside(path).unlink(missing_ok=True)
        entries.pop(path.stem, None)
    _write_register(path.parent, entries)


def _keep_apart(path: Path, raw: bytes) -> None:
    """A file that cannot be trusted any more is kept as it is, under a name nobody reads."""
    kept = path.with_name(f"ecart-{hashlib.sha256(raw).hexdigest()[:12]}-{path.name}")
    if raw and not kept.exists():
        fd = os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())


def _confirm_register(project: Path) -> None:
    """After an interruption: only the pair that is there stays accepted."""
    if not (project / CHANGES / REGISTER).is_file():
        return
    with _lock(project):
        _raw, entries = _register(project / CHANGES)
        settled = dict(entries)
        for name, entry in entries.items():
            if not isinstance(entry, dict) or "next" not in entry:
                continue
            with contextlib.suppress(OSError, ValueError):  # said by the status of the project
                path = dossier_path(project, name)
                value = _read(path)
                pair = _pair_in_force(path, entry, value, _read_beside(path, entry, value))
                settled[name] = {"now": pair}
                if pair[1] is None:
                    _beside(path).unlink(missing_ok=True)
                    del settled[name]
        if settled != entries:
            _write_register(project / CHANGES, settled)


def _write(path: Path, value: dict[str, Any], *, mode: int = 0o600,
           required: bool = False, repair: bool = False) -> None:
    """Every private file written here is read again with the same limit: refused before it.

    The layout alone takes a quarter of a large dossier. Without it, a full one can still say
    what was left out. ``required`` is for what must never be lost (a warning, what was read, an
    interruption, the end of a dossier), never for a new decision or a new sending: with no room
    left at all, it is kept beside the dossier, so that a full one never blocks its project.
    ``repair``: a person ends a dossier whose last states are lost; what is left is kept apart.
    """
    dossier = path.parent.name == CHANGES.name and not path.name.endswith(".schema-0.json")
    compact = len(serialize_json(value)) > MAX_FILE_BYTES
    if compact:
        fits = len(serialize_json(value, compact=True)) <= MAX_FILE_BYTES
        if dossier and required and not fits:
            return _write_dossier(path, value, mode=mode, compact=False, beside=True, repair=repair)
        if not dossier or not fits or value.get("closed") is None and not required \
                and _too_large(value):
            raise FullError(f"{path.name} {FULL} : rien n'a été écrit"
                            + (" ; réduire l'écart analysé, clore ou abandonner ce dossier"
                               if dossier else ""))
    if dossier:
        return _write_dossier(path, value, mode=mode, compact=compact, beside=False, repair=repair)
    write_json(path, value, mode=mode, compact=compact)


def _reference(value: Any, *, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not value:
        raise SchemaError(f"référence {label} invalide")
    result = copy.deepcopy(value)
    for key in ("commit", "delivery", "aggregate_sha256", "repository_commit"):
        if key in result and (not isinstance(result[key], str)
                              or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", result[key])):
            raise SchemaError(f"référence {label}.{key} invalide")
    if "snapshot" in result:
        _relative(result["snapshot"], label="instantané")
    if not any(key in result for key in ("commit", "delivery", "aggregate_sha256")):
        raise SchemaError(f"référence {label} sans commit ni empreinte")
    return result


def _reference_commit(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    return value.get("commit") or value.get("repository_commit")


def _same_commit_reference(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if left == right:
        return True
    left_commit = _reference_commit(left)
    return left_commit is not None and left_commit == _reference_commit(right)


def _valid_joined(value: Any) -> None:
    if not isinstance(value, dict) or any(
            digest is not None and not HEX64.fullmatch(str(digest)) for digest in value.values()):
        raise SchemaError("sources jointes invalides")
    for path in value:
        _relative(path, label="source jointe")


def _decision(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or value.get("state") not in STATES:
        raise SchemaError("décision invalide")
    if not isinstance(value.get("at"), str) or not isinstance(value.get("context"), dict):
        raise SchemaError("décision sans date ou contexte")
    _valid_joined(value["context"].get("joined", {}))
    if value["state"] in {"SANS_OBJET", "DIFFERENCE_VOULUE", "NON_VERIFIABLE",
                          "ACCEPTE_NON_VERIFIE"} and not str(value.get("note", "")).strip():
        raise SchemaError("cette décision exige une justification")
    if value["state"] == "REPORTE":
        _date(value.get("until"))
        if not str(value.get("note", "")).strip():
            raise SchemaError("un report exige une date et une raison")
    if "proof" in value and value["proof"] is not None:
        _relative(value["proof"], label="preuve")
    if value.get("proposal") is not None:
        proposal = value["proposal"]
        if value["state"] != "PROPOSE" or not isinstance(proposal, dict) or not value.get("proof") \
                or not isinstance(value.get("mission"), str) \
                or not isinstance(proposal.get("files"), list) or not proposal["files"]:
            raise SchemaError("proposition de mission invalide")
        for row in proposal["files"]:
            if not isinstance(row, dict) or not HEX64.fullmatch(str(row.get("sha256"))):
                raise SchemaError("fichier proposé invalide")
            _relative(row.get("path"), label="fichier proposé")
            if row.get("destination") is not None:
                _relative(row["destination"], label="destination proposée")
        if proposal.get("replacement") not in {"POSSIBLE", "A_RELIRE", "REPORT_HUMAIN"}:
            raise SchemaError("remplacement proposé inconnu")
        _valid_joined(proposal.get("joined"))  # absent: nothing would say when it is obsolete
        _valid_joined(proposal.get("earlier_joined", {}))
    return copy.deepcopy(value)


def _validate_missions(value: Any) -> None:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise SchemaError("missions du dossier invalides")
    for row in value:
        if (row.get("state") not in {"ACTIVE", "COLLECTEE", "ABANDONNEE"}
                or row.get("type") not in {"mise-a-jour", "controle"}
                or not PROJECT_ID_RE.fullmatch(str(row.get("id")))
                or not HEX64.fullmatch(str(row.get("request_sha256")))
                or not isinstance(row.get("items"), list)
                or not isinstance(row.get("results"), dict)):
            raise SchemaError("mission du dossier invalide")
    if len({row["id"] for row in value}) != len(value):
        raise SchemaError("mission répétée dans le dossier")


def _date(value: Any) -> str:
    if not isinstance(value, str):
        raise SchemaError("date ISO requise")
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError as exc:
        raise SchemaError("date ISO invalide") from exc


def _validate_item(value: Any, *, position: int) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SchemaError("conséquence invalide")
    identifier = value.get("id")
    if not isinstance(identifier, str) or not ITEM_IDENTIFIER.fullmatch(identifier):
        raise SchemaError("identifiant de conséquence invalide")
    _relative(value.get("target"), label="document")
    reasons = value.get("reasons")
    if not isinstance(reasons, list) or not reasons:
        raise SchemaError("motifs de conséquence invalides")
    if len(reasons) > MAX_REASONS:
        raise SchemaError(f"motifs de conséquence invalides : plus de {MAX_REASONS}")
    for reason in reasons:
        if not isinstance(reason, dict) or reason.get("kind") not in {
                "CONTRADICTION", "OBSERVED", "DECLARED", "COMPUTED", "SUGGESTED", "NOT_CHECKED"}:
            raise SchemaError("nature de motif invalide")
        _relative(reason.get("source"), label="source du motif")
    _decision(value.get("decision"))
    observed = value.get("observed_context")
    if observed is not None and not isinstance(observed, dict):
        raise SchemaError("contexte observé invalide")
    _valid_joined((observed or {}).get("joined", {}))
    invalidations = value.get("invalidations", [])
    if not isinstance(invalidations, list) or any(not isinstance(row, dict) for row in invalidations):
        raise SchemaError("invalidations invalides")
    destinations = value.get("destinations", [])
    if not isinstance(destinations, list) or any(not isinstance(row, dict) for row in destinations):
        raise SchemaError("destinations invalides")
    from clawfedora import change_publications

    for destination in destinations:
        if not isinstance(destination.get("to"), str) or not destination["to"]:
            raise SchemaError("destination invalide")
        if destination.get("receipt") is not None:
            _relative(destination["receipt"], label="reçu")
        if destination.get("kind") is not None:  # without one: written before G11-4A
            if not change_publications.tracked(destination):
                raise SchemaError("nature de destination inconnue")
            change_publications.validate_row(destination)
            for name in change_publications._DATES:  # a reading is recent or not by these
                if destination.get(name) is not None and not _is_date(destination[name]):
                    raise SchemaError(f"date de destination invalide : {name}")
    if len({destination["to"] for destination in destinations}) != len(destinations):
        raise SchemaError("destination répétée")
    if value.get("availability") not in (None, "A_EXAMINER", "NON_VERIFIABLE"):
        raise SchemaError("disponibilité de conséquence invalide")
    if not isinstance(value.get("queue", "NOW"), str):
        raise SchemaError("file de lecture invalide")
    return copy.deepcopy(value)


def validate_dossier(value: Any, *, project_id: str | None = None) -> dict[str, Any]:
    try:
        return _validated(value, project_id)
    except TypeError as exc:  # a list where a word is expected, for instance
        raise SchemaError("champ du dossier d'un type inattendu") from exc


def _validated(value: Any, project_id: str | None) -> dict[str, Any]:
    if not isinstance(value, dict) or _schema(value) != SCHEMA:
        raise SchemaError("version de schéma de dossier non comprise")
    _identifier(value.get("id"))
    if project_id is not None and value.get("project_id") != project_id:
        raise SchemaError("dossier rattaché à un autre projet")
    if not isinstance(value.get("project_id"), str) or not value["project_id"]:
        raise SchemaError("projet du dossier invalide")
    if not isinstance(value.get("title"), str) or not value["title"].strip():
        raise SchemaError("titre du dossier invalide")
    if value.get("level") not in LEVELS or value.get("opened_by") not in ORIGINS:
        raise SchemaError("niveau ou origine du dossier invalide")
    source = value.get("source")
    if not isinstance(source, dict):
        raise SchemaError("source du dossier invalide")
    try:
        repository = source_connectors._safe_repo(str(source.get("repository", "")))
    except (ValueError, TypeError) as exc:
        raise SchemaError("dépôt du dossier invalide") from exc
    if repository != source.get("repository"):
        raise SchemaError("dépôt du dossier non canonique")
    _reference(source.get("base"), label="base")
    _reference(source.get("target"), label="cible")
    changes = value.get("changes")
    if not isinstance(changes, list) or len(changes) > MAX_CHANGES:
        raise SchemaError("changements du dossier invalides")
    for change in changes:
        if not isinstance(change, dict):
            raise SchemaError("changement invalide")
        _relative(change.get("path"))
        if change.get("change") not in {"added", "modified", "removed"}:
            raise SchemaError("nature de changement invalide")
    coverage = value.get("coverage")
    if not isinstance(coverage, dict) or type(coverage.get("read")) is not int:
        raise SchemaError("couverture d'analyse invalide")
    if not isinstance(coverage.get("not_read"), list):
        raise SchemaError("documents non lus invalides")
    items = value.get("items")
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise SchemaError("nombre de conséquences invalide")
    seen_items: set[str] = set()
    seen_targets: set[str] = set()
    for position, raw in enumerate(items, 1):
        item = _validate_item(raw, position=position)
        if item["id"] in seen_items or item["target"] in seen_targets:
            raise SchemaError("conséquence ou document répété")
        seen_items.add(item["id"])
        seen_targets.add(item["target"])
    history = value.get("history")
    if not isinstance(history, list) or any(not isinstance(row, dict) for row in history):
        raise SchemaError("historique du dossier invalide")
    _validate_missions(value.get("missions", []))
    analyses = value.get("analyses", [])
    if not isinstance(analyses, list) or any(not isinstance(row, dict) for row in analyses):
        raise SchemaError("analyses du dossier invalides")
    closed = value.get("closed")
    if closed is not None:
        if not isinstance(closed, dict) or closed.get("state") not in CLOSED_STATES:
            raise SchemaError("clôture invalide")
        if not isinstance(closed.get("at"), str) or not str(closed.get("note", "")).strip():
            raise SchemaError("clôture sans date ou motif")
        if closed.get("proof") is not None:
            _relative(closed["proof"], label="preuve de clôture")
        if closed.get("proof_sha256") is not None and (
                not isinstance(closed["proof_sha256"], str)
                or not HEX64.fullmatch(closed["proof_sha256"])):
            raise SchemaError("empreinte de preuve de clôture invalide")
        if closed.get("proof_binding") is not None and not isinstance(closed["proof_binding"], dict):
            raise SchemaError("liaison de preuve de clôture invalide")
        if closed.get("proof_verification") is not None and not isinstance(
                closed["proof_verification"], str):
            raise SchemaError("nature de preuve de clôture invalide")
    return copy.deepcopy(value)


def dossier_path(project: Path, identifier: str) -> Path:
    return _folder(project) / f"{_identifier(identifier)}.json"


def load_dossier(project: Path, identifier: str) -> dict[str, Any]:
    from clawfedora import change_publications

    value = _stored(project, identifier)
    restore = _restore_id(project)
    if restore is not None and value.get("closed") is None and value.get("restored") != restore:
        # Not marked yet on disk: said all the same, and kept by the next write.
        change_publications.unsettle(value, RESTORED)
        value["restored"] = restore
    return value


def _stored(project: Path, identifier: str) -> dict[str, Any]:
    path = dossier_path(project, identifier)
    value = _read_whole(path)
    if (_schema(value) or 0) > SCHEMA:
        raise SchemaError("version de schéma plus récente refusée sans modification")
    if _schema(value) == 0:
        value = _migrate(value, project)
    return validate_dossier(value, project_id=project.name)


def _restore_id(project: Path) -> str | None:
    try:
        return _restore_of(_load_state(project))
    except SchemaError:
        return "inconnue"  # the state proves nothing: no reading is recent


def _restore_of(state: dict[str, Any]) -> str | None:
    """Which restore this copy comes from. Never a date: a dossier proves that it was marked for
    this restore by carrying its number, and a clock can say nothing about it."""
    if (restore := state.get("restore_id")) is not None:
        return restore if isinstance(restore, str) and restore else "inconnue"
    if _mark(state) is None:
        return "inconnue"
    return "version-anterieure" if _restore_unfinished(state) else None


def _says(error: Any) -> TypeGuard[dict[str, Any]]:
    """A project error as it is written here, whatever it keeps behind it."""
    return isinstance(error, dict) and error.get("scope") in (None, "delivery") \
        and isinstance(error.get("reason"), str) and bool(error["reason"].strip())


def _cause(error: dict[str, Any]) -> str:
    """What a readable project error is about, when its own words say it exactly."""
    reason = str(error["reason"])
    if error.get("scope") == "delivery":
        return "delivery"
    for start in (RESTORE_FAILED, TOO_MANY):
        if reason.startswith(start):
            return start
    return str(MAP) if MAP_ERROR.fullmatch(reason) else _full_dossier(error) or reason


def _causes(state: dict[str, Any]) -> tuple[list[dict[str, Any]], Any]:
    """Each project error by itself, as many as are written here, and what is left behind them:
    something nobody can read."""
    found: list[dict[str, Any]] = []
    error = state.get("project_error")
    while _says(error):
        names = [_cause(row) for row in found]
        if _cause(error) in names if _cause(error) in OWN_PLACE else sum(
                name not in OWN_PLACE for name in names) == MAX_CAUSES:
            break
        found.append({key: value for key, value in error.items() if key != "before"})
        error = error.get("before")
    return found, error


def _keep_causes(state: dict[str, Any], causes: list[dict[str, Any]], unread: Any) -> None:
    error = unread
    for cause in reversed(causes):
        error = {**cause, **({} if error is None else {"before": error})}
    state["project_error"] = error


def _project_errors(state: dict[str, Any]) -> list[dict[str, Any]]:
    """The project errors, one behind the other. What cannot be read is still an error: it is
    said without its content, and it never passes for a delivery that will be done again."""
    causes, error = _causes(state)
    rows = [{"at": cause.get("at") if _is_date(cause.get("at")) else None,
             "scope": cause.get("scope"), "reason": cause["reason"]} for cause in causes]
    if error is not None:
        reason = error.get("reason") if isinstance(error, dict) and not _says(error) else None
        told = isinstance(reason, str) and reason.strip()
        rows.append({"at": None, "scope": None,
                     "reason": f"{reason} ({UNREADABLE})" if told else UNREADABLE})
        if isinstance(error, dict) and not _says(error):
            rows.extend({"at": None, "scope": row.get("scope"), "reason": row["reason"]}
                        for row in _causes({"project_error": error.get("before")})[0][:1])
    if _marks_unreadable(state):
        rows.append({"at": None, "scope": None, "reason": UNREADABLE})
    return rows


def _delivery_error(state: dict[str, Any]) -> bool:
    return any(cause.get("scope") == "delivery" for cause in _causes(state)[0])


def _delivered(project: Path) -> Any:
    """The fingerprint of the delivery on disk now; ``None`` when its manifest is refused."""
    try:
        package = read_json(project / "deliverables/package_manifest.json")
        _package_records(package)
        return package["aggregate_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _delivery_due(project: Path, state: dict[str, Any], repository: str) -> bool:
    """Whether a refused delivery is still to be done again. Behind something nobody can read its
    error stays where it is: then, only until the delivery on disk is the one analysed."""
    if read_json(project / "project.json").get("status") != "COMPLETE":
        return False
    if _delivery_error(state):
        return True
    _causes_read, error = _causes(state)
    while isinstance(error, dict):
        if _says(error) and error.get("scope") == "delivery":
            last = _repo_state(state, repository).get("last_analysis") or {}
            return bool(_delivered(project) != (last.get("target") or {}).get("delivery"))
        error = error.get("before")
    return False


def _is_date(value: Any) -> bool:
    """A moment that exists, past or to come: the clock of this machine has no say in it."""
    if not isinstance(value, str) or not DATE.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _written(value: Any, shape: Any) -> Any:
    """Only what is written here, as it is written; anything else is refused."""
    if value is None:
        return None
    if isinstance(shape, re.Pattern):
        if not isinstance(value, str) or not shape.fullmatch(value) \
                or shape is DATE and not _is_date(value):
            raise SchemaError(ROW_INVALID)
        return value
    if isinstance(shape, tuple):  # every name and every fingerprint counts, or none does
        if not isinstance(value, dict) or any(
                row is None or _written(row, kind) != row
                for pair in value.items() for row, kind in zip(pair, shape, strict=True)):
            raise SchemaError(ROW_INVALID)
        return dict(value)
    if not isinstance(shape, dict):
        if type(value) is not shape:
            raise SchemaError(ROW_INVALID)
        return value
    if not isinstance(value, dict):
        raise SchemaError(ROW_INVALID)
    known = {key: _written(value[key], kind) for key, kind in shape.items() if key in value}
    if value and not known:
        raise SchemaError(ROW_INVALID)
    return known


def _read_row(row: Any) -> dict[str, Any] | None:
    """What is followed for a repository, without what nobody writes there; ``None`` when a part of
    it is malformed. Every reader asks this, so none trusts what another refuses."""
    try:
        if not isinstance(row, dict):
            return None
        # Before a first look, GitHub is a word and not yet a reading.
        remote = row.get("remote")
        word = isinstance(remote, dict) and isinstance(remote.get("github"), str)
        shape = ROW_SHAPE if not word else \
            ROW_SHAPE | {"remote": ROW_SHAPE["remote"] | {"github": NEVER_READ}}
        found: dict[str, Any] = _written(row, shape)
        last, pending, error = (found.get(key) for key in (
            "last_analysis", "pending", "last_error"))
        for part in (last, pending, error):
            for key in ("base", "target"):
                if part is not None and part.get(key) is not None:
                    _reference(part[key], label=key)
        if pending is not None and (pending.get("kind") not in {"delivery", "reference"}
                                    or not pending.get("base") or not pending.get("target")):
            return None
        if last is not None and not last.get("target"):
            return None
        if error is not None and not str(error.get("reason") or "").strip():
            return None
    except SchemaError:
        return None
    return found


def _sound_row(row: Any) -> TypeGuard[dict[str, Any]]:
    return _read_row(row) is not None


def _remote(row: dict[str, Any]) -> dict[str, Any]:
    """What is known of the remote copies. Empty, ``null`` and absent all say: nothing yet."""
    return {key: value for key, value in (row.get("remote") or {}).items() if value is not None}


def _mark(state: dict[str, Any]) -> str | None:
    """What was known of the destinations when this copy arrived. ``None``: nobody writes that,
    which is never the same as a mark that is not there."""
    marker = state.get("destination_freshness")
    if marker is None:
        return "NOT_CHECKED"
    return marker if isinstance(marker, str) and MARK.fullmatch(marker) else None


def _marks_unreadable(state: dict[str, Any]) -> bool:
    before, restore = state.get("closed_before"), state.get("restore_id")
    return _mark(state) is None \
        or restore is not None and not (isinstance(restore, str) and restore) \
        or before is not None and not (isinstance(before, list) and all(
            isinstance(row, str) and IDENTIFIER.fullmatch(row) for row in before))


def _restore_failed(error: Any) -> bool:
    return isinstance(error, dict) and error.get("scope") is None \
        and str(error.get("reason", "")).startswith(RESTORE_FAILED)


def _restore_unfinished(state: dict[str, Any]) -> bool:
    """``closed_before`` is written last. Another error may have taken the place of the one that
    said the marking had failed, in an earlier version."""
    return any(map(_restore_failed, _causes(state)[0])) or (
        state.get("destination_freshness") == "NOT_CHECKED_AFTER_RESTORE"
        and "closed_before" not in state)


def _closed_before(state: dict[str, Any], dossiers: list[dict[str, Any]]) -> list[str] | None:
    """Closed dossiers whose readings belong to the past: before this restore or import."""
    if _marks_unreadable(state):
        return None
    if (restore := _restore_of(state)) is not None:
        return [row["id"] for row in dossiers
                if row.get("closed") is not None and row.get("restored") != restore]
    before: list[str] | None = state.get("closed_before")
    return [] if before is None and _mark(state) == "NOT_CHECKED" else before


def _migrate(value: dict[str, Any], project: Path) -> dict[str, Any]:
    if not isinstance(value.get("id"), str) or value.get("project_id") != project.name:
        raise SchemaError("ancien dossier incompatible")
    migrated = {
        "schema": SCHEMA,
        "id": value["id"],
        "project_id": project.name,
        "title": value.get("title") or value["id"],
        "level": value.get("level") if value.get("level") in LEVELS else "normal",
        "source": value.get("source"),
        "opened_by": value.get("opened_by") if value.get("opened_by") in ORIGINS else "demande",
        "changes": value.get("changes") or [],
        "coverage": value.get("coverage") or {"read": 0, "not_read": []},
        "items": value.get("items") or [],
        "history": value.get("history") or [],
        "analyses": value.get("analyses") or [],
        "closed": value.get("closed"),
    }
    return validate_dossier(migrated, project_id=project.name)


def _write_migration_original(project: Path, identifier: str, raw: dict[str, Any]) -> None:
    original = _folder(project) / f"{identifier}.schema-0.json"
    if original.exists():
        if _read(original) != raw:
            raise SchemaError("original de migration déjà présent et différent")
        return
    _write(original, raw, mode=0o400)


def list_dossiers(project: Path, *, repository: str | None = None,
                  include_closed: bool = True,
                  apart: list[SuiteError] | None = None) -> list[dict[str, Any]]:
    """``apart`` receives the dossiers whose last states are lost: the others stay usable. A caller
    that needs all of them to be right does not give it, and is refused."""
    folder = _folder(project)
    if not folder.is_dir():
        return []
    rows = []
    for identifier in _identifiers(folder):
        try:
            value = load_dossier(project, identifier)
        except SuiteError as exc:
            if repository is not None and exc.repository not in {None, repository}:
                continue
            if apart is None:
                raise
            apart.append(exc)
            continue
        if repository is not None and value["source"]["repository"] != repository:
            continue
        if not include_closed and value.get("closed") is not None:
            continue
        rows.append(value)
    if len(rows) > MAX_DOSSIERS:
        raise ChangeError(f"plus de {MAX_DOSSIERS} dossiers : aucune coupe silencieuse")
    return rows


def _others_apart(project: Path, identifier: str) -> list[dict[str, Any]]:
    """The readable dossiers; the one asked for says itself when its last states are lost."""
    apart: list[SuiteError] = []
    rows = list_dossiers(project, apart=apart)
    for lost in apart:
        if lost.identifier == identifier:
            raise lost
    return rows


def _history(dossier: dict[str, Any], action: str, *, item: str | None = None,
             previous: Any = None, **details: Any) -> None:
    dossier.setdefault("history", []).append({
        "at": now(), "by": details.pop("by", "operator"), "action": action,
        "item": item, "previous": copy.deepcopy(previous), **details,
    })


def _save_new_dossier(project: Path, dossier: dict[str, Any]) -> None:
    identifier = _identifier(dossier.get("id"))
    folder = _folder(project, create=True)
    existing = list_dossiers(project, apart=[])
    if (restore := _restore_id(project)) is not None:
        dossier["restored"] = restore  # what it carries from an older one is already marked
    if len(existing) >= MAX_DOSSIERS and not (folder / f"{identifier}.json").exists():
        raise ChangeError(f"limite de {MAX_DOSSIERS} dossiers atteinte")
    _write(folder / f"{identifier}.json", validate_dossier(dossier, project_id=project.name))


def save_dossier(project: Path, dossier: dict[str, Any], *,
                 expected_sha256: str | None = None) -> dict[str, Any]:
    identifier = _identifier(dossier.get("id"))
    with _lock(project, create=True):
        path = dossier_path(project, identifier)
        if path.exists():
            current, _ = _load_for_update(project, identifier, expected_sha256)
            if dossier.get("schema") == 0:
                raw = _read(path)
                _write_migration_original(project, identifier, raw)
                dossier = _migrate(dossier, project)
            else:
                dossier = validate_dossier(dossier, project_id=project.name)
            if current.get("closed") is not None:
                raise ChangeError("dossier clos en lecture seule")
        else:
            if dossier.get("schema") == 0:
                _write_migration_original(project, identifier, copy.deepcopy(dossier))
                dossier = _migrate(dossier, project)
            else:
                dossier = validate_dossier(dossier, project_id=project.name)
            if len(list_dossiers(project, apart=[])) >= MAX_DOSSIERS:
                raise ChangeError(f"limite de {MAX_DOSSIERS} dossiers atteinte")
        _write(path, dossier)
        return dossier


def _load_for_update(project: Path, identifier: str,
                     expected_sha256: str | None) -> tuple[dict[str, Any], str]:
    path = dossier_path(project, identifier)
    if not path.is_file():
        load_dossier(project, identifier)  # refused, and says what is missing
    raw = path.read_bytes()
    if _beside(path).is_file():
        raw += _beside(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ChangeError("dossier modifié pendant la lecture : recommencer")
    value = load_dossier(project, identifier)
    if value.get("closed") is not None:
        raise ChangeError("dossier clos en lecture seule")
    return value, digest


def effective_state(item: dict[str, Any], *, at: datetime | None = None) -> str:
    undecided = str(item.get("availability") or "A_EXAMINER")
    decision = item.get("decision")
    if item.get("invalidations") or not isinstance(decision, dict):
        return undecided
    state = str(decision["state"])
    if state == "REPORTE":
        current = (at or datetime.now(UTC)).date().isoformat()
        if _date(decision.get("until")) <= current:
            return undecided
    return state


def compare_context(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    differences: list[dict[str, Any]] = []

    def walk(old: Any, new: Any, path: str) -> None:
        if path in {"scope", "joined"} or old == new:  # ``joined_differences`` reads the second
            return
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(old.keys() | new.keys()):
                walk(old.get(key), new.get(key), f"{path}.{key}" if path else key)
            return
        if isinstance(old, list) and isinstance(new, list):
            if old != new:
                differences.append({"field": path, "before": old, "after": new})
            return
        differences.append({"field": path, "before": old, "after": new})

    walk(before, after, "")
    return differences


def joined_differences(joined: dict[str, Any], after: State, missing: dict[str, str],
                       ) -> list[dict[str, Any]]:
    """What moved among the files a person joined to a mission. The impact engine knows no link to
    them: without this, a text would outlive the sources it was written from."""
    differences = []
    for path, before in sorted(joined.items()):
        now_there = after.identity(path)
        if now_there == before:
            continue
        found: str | None = now_there
        if found is None and path in missing:
            found = f"indisponible ({missing[path]})"
        elif found is None and (place := next(
                (name for name in sorted(after.sizes) if after.identity(name) == before), None)):
            found = f"déplacé vers {place}"
        differences.append({"field": f"sources.{path}", "before": before, "after": found})
    return differences


def mission_texts(dossier: dict[str, Any], item: dict[str, Any], after: State) -> dict[str, str]:
    """Files written by the same mission as this line, and audited with it: the arrival of these
    very texts, now or later, is not a change of its sources. Path -> fingerprint of the text."""
    decision = item.get("decision") or {}
    mission = decision.get("mission")
    if not mission or decision["state"] not in {"PROPOSE", "VERIFIE"}:
        return {}
    joined = (decision.get("proposal") or {}).get("joined") or {}
    found = {}
    for other in dossier["items"]:
        theirs = other.get("decision") or {}
        if theirs.get("mission") != mission:
            continue
        pending = theirs["state"] == "PROPOSE"
        texts = {row["destination"]: row["sha256"] for row in theirs["proposal"]["files"]
                 if row.get("destination")} if pending else {
            row["path"]: row["expected_sha256"] for row in other.get("destinations", [])
            if row.get("kind") == "github" and row.get("expected_sha256")}
        for path, sha256 in texts.items():
            current = after.identity(path)
            before = {joined.get(path), theirs["context"].get("document")
                      if path == other["target"] else None} - {None}
            if path != item["target"] and (current == sha256 or pending and current in before):
                found[str(path)] = str(sha256)
    return found


def follow_joined(joined: dict[str, Any], after: State, missing: dict[str, str],
                  texts: dict[str, str], target: str) -> dict[str, Any]:
    """The joined files as they are now. One that only changed place is followed there."""
    followed: dict[str, Any] = {}
    for path, before in joined.items():
        current: str | None = texts.get(path) or after.identity(path)
        if current is None and before is not None and path not in missing:
            places = [name for name in after.sizes
                      if name != target and after.identity(name) == before]
            if len(places) == 1:
                path, current = places[0], before
        followed[path] = current
    return dict(sorted(followed.items()))


def _with_joined(context: dict[str, Any], joined: dict[str, Any]) -> dict[str, Any]:
    """``joined`` is written only when a person joined something: other fingerprints stay."""
    plain = {key: value for key, value in context.items() if key != "joined"}
    return {**plain, "joined": dict(sorted(joined.items()))} if joined else plain


def _joined_in_force(item: dict[str, Any], state: str) -> dict[str, Any]:
    """What a line still depends on when a proposal is left. A text sent somewhere keeps its
    sources; one that went nowhere leaves those of the document in place."""
    current: dict[str, Any] = (item.get("observed_context") or {}).get("joined") or {}
    decision = item.get("decision") or {}
    if decision.get("state") != "PROPOSE":
        return current
    proposal = decision.get("proposal") or {}
    earlier = proposal.get("earlier_joined") or {}
    wanted = {row.get("destination"): row["sha256"] for row in proposal.get("files", [])}
    sent = any(row.get("state") not in {"PREPAREE", "ECHEC", "REFUSEE"} and (
        wanted.get(row.get("path")) == row.get("expected_sha256") if row.get("kind") == "github"
        else bool(row.get("receipt"))) for row in item.get("destinations", []))
    if not sent:
        return dict(earlier)
    return current if state == "VERIFIE" else {**earlier, **current}


def _strict_item(item: dict[str, Any]) -> bool:
    return any(reason.get("strict") is True for reason in item.get("reasons", []))


def closure_status(dossier: dict[str, Any], *, at: datetime | None = None,
                   analysis_blockers: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    from clawfedora import change_publications

    counts = Counter(effective_state(item, at=at) for item in dossier.get("items", []))
    blockers: list[dict[str, Any]] = copy.deepcopy(analysis_blockers or [])
    for item in dossier.get("items", []):
        state = effective_state(item, at=at)
        if state in OPEN_STATES:
            blockers.append({"item": item["id"], "state": state, "target": item["target"]})
        if item.get("invalidations"):
            blockers.append({"item": item["id"], "state": "DECISION_PERIMEE",
                             "target": item["target"]})
        if _strict_item(item) and state != "VERIFIE":
            blockers.append({"item": item["id"], "state": "EXIGENCE_STRICTE",
                             "target": item["target"]})
        for destination in item.get("destinations", []):
            if why := change_publications.blocker(state, destination, item["target"]):
                blockers.append({"item": item["id"], "state": why,
                                 "target": destination.get("to")})
    coverage = dossier.get("coverage", {})
    closed = dossier.get("closed")
    if coverage.get("analysis_complete") is False:
        blockers.append({"item": None, "state": "ANALYSE_INCOMPLETE", "target": None})
    reserves = [item["id"] for item in dossier.get("items", [])
                if effective_state(item, at=at) == "ACCEPTE_NON_VERIFIE"]
    closure_possible = None if blockers else (
        "CLOS_AVEC_RESERVES" if reserves else "CLOS"
    )
    if closed is not None:
        reserves = list(closed.get("reserves", reserves))
        computed = str(closed["state"])
        closure_possible = None
    else:
        computed = "OUVERT"
    destinations = [destination for item in dossier.get("items", [])
                    for destination in item.get("destinations", [])]
    if closed is None and any(
            destination.get("state") == "VERIFIEE" for destination in destinations) and any(
            destination.get("state") != "VERIFIEE" for destination in destinations):
        computed = "PUBLIE_EN_PARTIE"
    fully_verified = bool(
        closed is not None and closed.get("state") == "CLOS" and not blockers
        and not reserves and dossier.get("items")
        and counts.get("VERIFIE") == len(dossier["items"])
        and coverage.get("analysis_complete") is not False
        and all(destination.get("state") == "VERIFIEE" and not destination.get("recheck")
                for destination in destinations)
    )
    # A closed dossier is a dated proof: no new closure is possible, whatever came later.
    closable = closed is None and not blockers
    return {
        "state": computed,
        "closure_possible": closure_possible,
        "closable": closable,
        "counts": dict(sorted(counts.items())),
        "blockers": blockers,
        "reserves": reserves,
        "can_close": closable,
        "audit_required": closed is None and dossier.get("level") == "structurant",
        "with_reserves": bool(reserves),
        "not_read": len(coverage.get("not_read", [])),
        "fully_verified": fully_verified,
    }


def _known_commit(project: Path, repository: str, initial: str) -> str:
    """Newest commit in the local ledger; no snapshot is read, no network."""
    revisions = github_refresh._read_registry(project, repository, initial)["revisions"]
    return str(revisions[-1]["commit"] if revisions else initial)


def _staleness(project: Path, repository: str, row: dict[str, Any],
               dossier: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """What changed since the last analysis: the private map, or a newer known commit."""
    last = row.get("last_analysis")
    if not isinstance(last, dict):
        records = (dossier or {}).get("analyses") or []
        last = records[-1] if records else {}
    found: list[dict[str, Any]] = []

    def add(state: str, **details: Any) -> None:
        found.append({"item": None, "state": state, "target": None,
                      "repository": repository, **details})

    if last:
        try:
            _rules, digest = _documentary_inputs(project, None)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            add("CARTE_ILLISIBLE", reason=_error_text(project, exc))
        else:
            if digest != last.get("rules_sha256"):
                add("REGLES_MODIFIEES")
    known = _reference_commit(last.get("target")) or (row.get("baseline") or {}).get("known")
    if known is None:
        return found
    try:
        linked = _repositories(project).get(repository)
        latest = _known_commit(project, repository, linked[1]) if linked else known
    except (OSError, ValueError, KeyError, TypeError) as exc:
        add("REFERENCE_ILLISIBLE", reason=_error_text(project, exc))
    else:
        if latest != known:
            add("REFERENCE_NON_ANALYSEE", target={"commit": latest})
    return found


def _analysis_blockers(project: Path, dossier: dict[str, Any],
                       state: dict[str, Any]) -> list[dict[str, Any]]:
    repository = dossier["source"]["repository"]
    row = _read_row(state.get("repositories", {}).get(repository, {}))
    blockers: list[dict[str, Any]] = []
    if row is None:
        row = {"last_error": {"reason": UNREADABLE}}
    if isinstance(row.get("pending"), dict):
        blockers.append({
            "item": None, "state": "ANALYSE_EN_ATTENTE",
            "target": row["pending"].get("target"), "repository": repository,
        })
    if isinstance(row.get("last_error"), dict):
        blockers.append({
            "item": None, "state": "ANALYSE_EN_ERREUR",
            "target": row["last_error"].get("target"), "repository": repository,
            "reason": row["last_error"].get("reason"),
        })
    if row.get("context_stale") is True:
        blockers.append({
            "item": None, "state": "CONTEXTE_A_RECALCULER",
            "target": None, "repository": repository,
        })
    blockers.extend(_staleness(project, repository, row, dossier))
    repositories = state.get("repositories", {})
    project_error = next((error for error in _project_errors(state) if error["scope"] != "delivery"
                          or set(repositories) == {repository}), None)
    if project_error is not None:
        blockers.append({
            "item": None, "state": "ANALYSE_PROJET_EN_ERREUR",
            "target": None, "repository": repository,
            "reason": project_error["reason"],
        })
    return blockers


def _project_closure(project: Path, dossier: dict[str, Any],
                     state: dict[str, Any] | None = None) -> dict[str, Any]:
    if dossier.get("closed") is not None:
        return closure_status(dossier)
    return closure_status(
        dossier, analysis_blockers=_analysis_blockers(
            project, dossier, _load_state(project) if state is None else state,
        ),
    )


def _refuse_analysis(blockers: list[dict[str, Any]]) -> None:
    found = {str(row["state"]): row for row in blockers if row["state"] in ANALYSIS_BLOCKERS}
    if found:
        raise ClosureError("clôture refusée : " + ", ".join(
            f"{code} ({row.get('reason') or ANALYSIS_BLOCKERS[code]})"
            for code, row in found.items()
        ) + ". Relancer `/changement " + (
            "reprendre` : une erreur du projet n'est levée qu'une fois sa cause vérifiée. Puis "
            if "ANALYSE_PROJET_EN_ERREUR" in found else "analyser`, puis ")
            + "relire les lignes rouvertes.")


def _audit_binding(project: Path, dossier: dict[str, Any]) -> dict[str, Any]:
    content = {key: copy.deepcopy(dossier[key]) for key in (
        "id", "project_id", "title", "level", "source", "opened_by", "changes",
        "coverage", "items", "analyses",
    )}
    return {
        "schema": 1,
        "kind": "clawfedora-change-audit",
        "project_id": project.name,
        "dossier_id": dossier["id"],
        "repository": dossier["source"]["repository"],
        "target": copy.deepcopy(dossier["source"]["target"]),
        "content_sha256": _digest(content),
    }


def _verify_audit_proof(project: Path, dossier: dict[str, Any],
                        reference: str | None) -> tuple[str, dict[str, Any]]:
    """The verdict of this project, or of the control mission this dossier asked for."""
    from clawfedora import change_missions

    root: Path | None = project
    if reference != change_missions.REVIEW:
        root = change_missions.control_root(project, dossier, reference or "")
    if root is None:
        raise ClosureError(
            f"preuve d'audit indépendant requise : {change_missions.REVIEW}, liée au projet, au "
            f"dossier et à sa référence ; `/changement audit {dossier['id']}` la prépare"
        )
    binding = _audit_binding(project, dossier)
    digest, report = _sealed_review(root)
    if report.get("change_dossier") != binding:
        raise ClosureError(
            "preuve d'audit indépendant non liée à ce projet, à ce dossier et à cette référence"
        )
    return digest, binding


def _sealed_review(project: Path) -> tuple[str, dict[str, Any]]:
    """A favourable independent verdict whose files are still exactly those it judged."""
    expected = "evidence/review_report.json"
    path = project / expected
    root = project.resolve()
    resolved = path.resolve()
    current = project
    for part in Path(expected).parts:
        current = current / part
        if current.is_symlink():
            raise ClosureError("preuve d'audit indépendant : lien symbolique refusé")
    if root not in resolved.parents or not resolved.is_file():
        raise ClosureError("preuve d'audit indépendant absente ou vide")
    try:
        raw = resolved.read_bytes()
    except OSError as exc:
        raise ClosureError("preuve d'audit indépendant impossible à lire") from exc
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise ClosureError("preuve d'audit indépendant vide ou trop volumineuse")
    try:
        report = json.loads(raw)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ClosureError("preuve d'audit indépendant illisible") from exc
    if not isinstance(report, dict):
        raise ClosureError("preuve d'audit indépendant illisible")
    if report.get("verdict") != "PASS" or report.get("reviewer") != "auditeur-qualite":
        raise ClosureError("preuve d'audit indépendant absente, en échec ou non indépendante")
    from clawfedora import project_engine
    from clawfedora.project_common import sha256_file
    try:
        inventory = project_engine.audited_inventory(project)
    except (OSError, ValueError) as exc:
        raise ClosureError("inventaire de la preuve d'audit impossible à vérifier") from exc
    if report.get("sealed_inventory") != inventory:
        raise ClosureError("preuve d'audit indépendant périmée : inventaire scellé divergent")
    proof_hashes = report.get("proof_hashes")
    if not isinstance(proof_hashes, dict):
        raise ClosureError("preuves scellées de l'audit indépendant invalides")
    for relative, digest in proof_hashes.items():
        if not isinstance(relative, str) or not isinstance(digest, str):
            raise ClosureError("preuves scellées de l'audit indépendant invalides")
        candidate = project / _relative(relative, label="preuve scellée")
        resolved_proof = candidate.resolve()
        current = project
        linked = False
        for part in Path(relative).parts:
            current = current / part
            linked = linked or current.is_symlink()
        if root not in resolved_proof.parents or linked or not candidate.is_file() \
                or sha256_file(candidate) != digest:
            raise ClosureError("preuve scellée de l'audit indépendant absente ou périmée")
    return hashlib.sha256(raw).hexdigest(), report


def _decide_item(dossier: dict[str, Any], item_id: str, state: str, note: str, *,
                 until: str | None, proof: str | None, by: str, at: datetime | None) -> None:
    item = next((row for row in dossier["items"] if row["id"] == item_id), None)
    if item is None:
        raise ChangeError(f"conséquence inconnue : {item_id}")
    today = (at or datetime.now(UTC)).date().isoformat()
    current = effective_state(item, at=at)
    previous = copy.deepcopy(item.get("decision"))
    if state == "A_EXAMINER" and isinstance(previous, dict) and previous["state"] == "REPORTE":
        current = "REPORTE"
        if _date(previous.get("until")) > today:
            raise ChangeError("un report reste fermé jusqu'à son échéance")
    if current == "NON_VERIFIABLE" and state == "A_EXAMINER" \
            and item.get("availability") != "A_EXAMINER":
        raise ChangeError("le retour à A_EXAMINER exige une source redevenue lisible")
    allowed = TRANSITIONS.get(current, set())
    if state not in allowed:
        raise ChangeError(
            f"transition interdite: {current} -> {state} ; possibles : "
            + (", ".join(sorted(allowed - {"PROPOSE"})) or "aucune avant une nouvelle analyse")
        )
    if state == "PROPOSE":
        raise ChangeError(
            "PROPOSE ne se déclare pas : seule une mission livrée et auditée l'enregistre "
            f"(`/changement mission {dossier['id']} {item_id}`)"
        )
    if current == "PROPOSE" and state == "VERIFIE":
        from clawfedora import change_publications

        if missing := change_publications.published(item, dossier["source"]["repository"]):
            raise ChangeError(
                "VERIFIE depuis PROPOSE exige que chaque destination soit relue identique "
                "(G11-4A) : " + " ; ".join(missing[:5]))
    if state == "ACCEPTE_NON_VERIFIE" and _strict_item(item):
        raise ChangeError("une exigence stricte interdit ACCEPTE_NON_VERIFIE")
    if state == "REPORTE" and until is None:
        raise ChangeError("un report exige une échéance")
    if until is not None and _date(until) <= today:
        raise ChangeError("l'échéance d'un report doit être future")
    observed = item.get("observed_context")
    if not isinstance(observed, dict):
        raise ChangeError("analyser la conséquence avant de prendre une décision")
    if state == "VERIFIE" and "document" in observed and observed["document"] is None:
        raise ChangeError("document absent ou non lu : VERIFIE est impossible")
    invalidations = copy.deepcopy(item.get("invalidations", []))
    observed = item["observed_context"] = _with_joined(observed, _joined_in_force(item, state))
    decision = {
        "state": state, "at": now(), "by": by, "note": note,
        "proof": proof, "context": copy.deepcopy(observed),
    }
    if state == "VERIFIE" and isinstance(previous, dict) and previous.get("mission"):
        decision["mission"] = previous["mission"]
    if until is not None:
        decision["until"] = _date(until)
    _decision(decision)
    item["decision"] = decision
    item["invalidations"] = []
    if state in {"NON_VERIFIABLE", "ACCEPTE_NON_VERIFIE"}:
        item["availability"] = "NON_VERIFIABLE"
    _history(dossier, "classer", item=item_id, previous={
        "decision": previous, "invalidations": invalidations,
    }, state=state, note=note)


def _groupable(item: dict[str, Any], state: str) -> bool:
    """Same decision again on a reopened line, or clues only: never a declared relation."""
    decision = item.get("decision")
    if item.get("invalidations") and isinstance(decision, dict) and decision["state"] == state:
        return True
    return all(reason["kind"] in {"COMPUTED", "SUGGESTED"} for reason in item["reasons"])


def decide(project: Path, identifier: str, item_id: str | list[str], state: str, note: str, *,
           until: str | None = None, proof: str | None = None, by: str = "operator",
           expected_sha256: str | None = None, at: datetime | None = None) -> dict[str, Any]:
    """Classify one line, or several named lines with one reason (contract §15): all or none."""
    if state not in STATES or state == "A_EXAMINER" and not note.strip():
        raise ChangeError("état de décision invalide ; états : " + ", ".join(sorted(STATES)))
    if not note.strip() and state != "VERIFIE":
        raise ChangeError("une justification écrite est requise")
    names = [item_id] if isinstance(item_id, str) else item_id
    with _lock(project):
        dossier, _ = _load_for_update(project, identifier, expected_sha256)
        if len(names) > 1:
            if len(names) > MAX_GROUPED or len(set(names)) != len(names):
                raise ChangeError(f"au plus {MAX_GROUPED} conséquences différentes ensemble")
            if not note.strip():
                raise ChangeError("plusieurs lignes ensemble exigent une raison")
            if dossier["level"] == "structurant":
                raise ChangeError("un changement structurant se classe ligne par ligne")
            alone = [item["id"] for item in dossier["items"]
                     if item["id"] in names and not _groupable(item, state)]
            if alone:
                raise ChangeError(
                    "à classer séparément : " + ", ".join(alone) + " ; seuls des indices calculés "
                    "ou des décisions à reconduire à l'identique se classent ensemble"
                )
        for name in names:
            _decide_item(dossier, name, state, note.strip(), until=until, proof=proof, by=by, at=at)
        _write(dossier_path(project, identifier), validate_dossier(dossier, project_id=project.name))
        return dossier


def detach(project: Path, identifier: str, item_id: str, path: str, note: str) -> None:
    """A person says that a joined file no longer serves this document: only a written reason
    ends a dependency, never a refresh or a publication."""
    from clawfedora import change_publications

    if not note.strip():
        raise ChangeError("détacher une source exige une raison")
    with _lock(project):
        dossier, _raw = _load_for_update(project, identifier, None)
        item = next((row for row in dossier["items"] if row["id"] == item_id), None)
        joined = ((item or {}).get("observed_context") or {}).get("joined") or {}
        if item is None or path not in joined:
            raise ChangeError(f"{path} n'est pas une source jointe suivie par {item_id}")
        decision = item.get("decision") or {}
        if decision.get("state") == "PROPOSE":
            raise ChangeError("la proposition en cours a été écrite avec cette source : classe "
                              "d'abord la ligne")
        known, before = joined[path], change_publications.basis_sha256(item)
        for context in (item["observed_context"], decision.get("context") or {}):
            context.get("joined", {}).pop(path, None)
            if not context.get("joined", True):
                del context["joined"]
        for row in item.get("destinations", []):
            if row.get("basis_sha256") == before:
                row["basis_sha256"] = change_publications.basis_sha256(item)
        _history(dossier, "detacher", item=item_id, source=path, previous=known,
                 note=note.strip())
        _write(dossier_path(project, identifier), validate_dossier(dossier, project_id=project.name))


def set_level(project: Path, identifier: str, level: str, note: str) -> dict[str, Any]:
    """A person raises the level freely; lowering it takes a written reason."""
    order = ["mineur", "normal", "structurant"]
    if level not in order:
        raise ChangeError("niveau inconnu ; niveaux : " + ", ".join(order))
    with _lock(project):
        dossier, _ = _load_for_update(project, identifier, None)
        previous = dossier["level"]
        if previous == level:
            raise ChangeError(f"le niveau est déjà {level}")
        if order.index(level) < order.index(previous) and not note.strip():
            raise ChangeError("abaisser le niveau exige une raison")
        if level == "mineur" and dossier["items"]:
            raise ChangeError("un dossier avec des conséquences ne peut pas être mineur")
        dossier["level"] = level
        _history(dossier, "niveau", previous=previous, level=level, note=note.strip())
        _write(dossier_path(project, identifier), validate_dossier(dossier, project_id=project.name))
        return dossier


def close_dossier(project: Path, identifier: str, note: str, *, by: str = "operator",
                  proof: str | None = None, with_reserves: bool = False,
                  exception_authorized: bool = False,
                  expected_sha256: str | None = None) -> dict[str, Any]:
    if not note.strip():
        raise ChangeError("la clôture exige un motif")
    with _lock(project):
        dossier, _ = _load_for_update(project, identifier, expected_sha256)
        status = _project_closure(project, dossier)
        exceptional = exception_authorized and bool(status["blockers"])
        _refuse_analysis(status["blockers"])
        if exceptional and (not proof or any(
                blocker["state"] != "NON_VERIFIABLE" or blocker.get("item") is None
                for blocker in status["blockers"])):
            raise ClosureError(
                "exception refusée : preuve requise ; seules les sources non vérifiables "
                "sont concernées"
            )
        if status["blockers"] and not exceptional:
            raise ClosureError("clôture refusée : " + ", ".join(dict.fromkeys(
                " ".join(str(value) for value in (blocker["item"], blocker["state"]) if value)
                for blocker in status["blockers"])))
        reserve_items = list(status["reserves"])
        if exceptional:
            reserve_items.extend(blocker["item"] for blocker in status["blockers"])
        reserves = bool(reserve_items)
        if reserves != with_reserves:
            raise ClosureError(
                "le type de clôture ne correspond pas aux réserves calculées : "
                + ("utiliser `clore ID avec-reserves raison`" if reserves
                   else "aucune réserve, retirer `avec-reserves`")
            )
        proof_sha256 = None
        proof_binding = None
        proof_verification = "NOT_REQUIRED_DECLARED_REFERENCE" if proof else None
        if exceptional or dossier["level"] == "structurant":
            proof_sha256, proof_binding = _verify_audit_proof(project, dossier, proof)
            proof_verification = "VERIFIED_INDEPENDENT_AUDIT"
        previous = copy.deepcopy(dossier.get("closed"))
        dossier["closed"] = {
            "state": "CLOS_AVEC_RESERVES" if reserves else "CLOS",
            "at": now(), "by": by, "note": note.strip(), "proof": proof,
            "proof_sha256": proof_sha256, "proof_binding": proof_binding,
            "proof_verification": proof_verification,
            "counts": status["counts"], "reserves": reserve_items,
            "not_read": status["not_read"], "exception": exceptional,
        }
        _history(dossier, "clore", previous=previous, state=dossier["closed"]["state"],
                 note=note.strip(), by=by)
        # The map is a file a person edits: look again just before the proof is written.
        _refuse_analysis(_analysis_blockers(project, dossier, _load_state(project)))
        _write(dossier_path(project, identifier),
               validate_dossier(dossier, project_id=project.name), required=True)
        return dossier


def abandon_dossier(project: Path, identifier: str, note: str, *,
                    expected_sha256: str | None = None) -> dict[str, Any]:
    if not note.strip():
        raise ChangeError("l'abandon exige un motif")
    from clawfedora import change_publications

    with _lock(project):
        repair = False
        try:
            dossier, _ = _load_for_update(project, identifier, expected_sha256)
        except SuiteError as exc:
            dossier, repair = _without_suite(project, identifier, exc), True
        left = change_publications.left_open(dossier)
        dossier["closed"] = {"state": "ABANDONNE", "at": now(), "by": "operator",
                             "note": note.strip(), "propositions_kept": True,
                             **({"destinations_open": left} if left else {})}
        _history(dossier, "abandonner", previous=None, note=note.strip(), destinations_open=left)
        _write(dossier_path(project, identifier),
               validate_dossier(dossier, project_id=project.name), required=True, repair=repair)
        return dossier


def _doubt(project: Path, dossier: dict[str, Any]) -> str | None:
    """Why what the project already keeps does not let this dossier end under the repository it
    names: no proof is asked for, but one that says otherwise, or cannot be read, is enough."""
    repository = dossier["source"]["repository"]
    try:
        rows = _load_state(project)["repositories"]
    except (OSError, ValueError, TypeError):
        return "l'état de suivi du projet est illisible"
    for name, row in rows.items():
        if not _sound_row(row):
            return f"l'état de suivi du projet est incohérent pour {name}"
        last = row.get("last_analysis")
        if last is not None and ("dossier_id" not in last or any(
                last.get(key) in (None, "") for key in LAST_NEEDS)):
            return f"la dernière analyse de {name} est incomplète"
        if name != repository and last is not None and last["dossier_id"] == dossier["id"]:
            return f"la dernière analyse de {name} a écrit ce dossier"
    if repository not in rows:
        return "le projet ne suit pas le dépôt que son fichier principal indique"
    own = rows[repository].get("last_analysis")
    target = dossier["source"]["target"]
    commit = _reference_commit(target)
    if own is not None and own["dossier_id"] == dossier["id"]:
        if _same_commit_reference(own["target"], target) or any(
                row.get("id") == own["analysis_id"] for row in dossier.get("analyses", [])):
            return None
        if len(rows) > 1 and None in (commit, _reference_commit(own["target"])):
            return f"la dernière analyse de {repository} porte sur une autre livraison"
    shared = [name for name in rows
              if name != repository and commit is not None and _knows(project, name, commit)]
    return None if not shared else (
        "aucune dernière analyse ne dit à quel dépôt il appartient, et son commit est aussi connu "
        "pour " + ", ".join(shared))


def _knows(project: Path, repository: str, commit: str) -> bool:
    """A copy of this commit is kept for this repository. Forks share commits and a copy may have
    been changed since: this raises a doubt, it never says whose dossier it is."""
    with contextlib.suppress(OSError, ValueError):
        if github_refresh._initial(project, repository)[1] == commit:
            return True
    return (github_refresh._directory(project, repository) / commit).is_dir()


def _without_suite(project: Path, identifier: str, lost: SuiteError) -> dict[str, Any]:
    """What a person can still end when its last states are lost: nothing in it is called proven."""
    from clawfedora import change_publications

    if lost.main_lost:
        raise lost
    dossier = validate_dossier(_read(dossier_path(project, identifier)), project_id=project.name)
    if dossier.get("closed") is not None:
        raise lost
    if lost.repository is None and (doubt := _doubt(project, dossier)):
        raise ChangeError(
            f"{identifier} : abandon refusé, {doubt}. Le dépôt de ce dossier n'est pas établi. "
            "Rien n'a été modifié : remettre ensemble les fichiers du projet depuis une "
            "sauvegarde") from lost
    change_publications.unsettle(dossier, "derniers états du dossier perdus : à vérifier à la main")
    _history(dossier, "derniers-etats-perdus", by="reprise", reason=str(lost))
    return dossier


def _empty_state(project: Path) -> dict[str, Any]:
    return {"schema": STATE_SCHEMA, "project_id": project.name, "repositories": {},
            "destination_freshness": "NOT_CHECKED", "project_error": None}


def _load_state(project: Path) -> dict[str, Any]:
    path = project / STATE
    if not path.exists():
        return _empty_state(project)
    value = _read(path)
    schema = _schema(value)
    if schema is None:
        raise SchemaError("état de suivi sans numéro de schéma valide, refusé sans modification")
    if schema > STATE_SCHEMA:
        raise SchemaError("état de suivi plus récent refusé sans modification")
    if schema != STATE_SCHEMA or value.get("project_id") != project.name:
        raise SchemaError("état de suivi incompatible")
    if not isinstance(value.get("repositories"), dict):
        raise SchemaError("registre des dépôts invalide")
    return value


def _repo_state(state: dict[str, Any], repository: str) -> dict[str, Any]:
    rows: dict[str, Any] = state.setdefault("repositories", {})
    row = rows.setdefault(repository, {
        "last_analysis": None, "pending": None, "last_error": None,
        "remote": {"github": "NEVER_CHECKED", "notion": "NOT_CHECKED"},
    })
    if not _sound_row(row):
        raise SchemaError(ROW_INVALID)
    return row


def _is_mission(project: Path) -> bool:
    """An update mission serves the dossier of another project: it never opens its own."""
    from clawfedora import change_missions

    return change_missions.load(project) is not None


def _repositories(project: Path) -> dict[str, tuple[Path, str]]:
    found: dict[str, tuple[Path, str]] = {}
    if _is_mission(project):
        return found
    intake = project / "intake"
    if not intake.is_dir():
        return found
    for item in sorted(intake.iterdir()):
        provenance = item / ".source-provenance.json"
        if not item.is_dir() or item.is_symlink() or not provenance.is_file():
            continue
        value = read_json(provenance)
        if value.get("provider") != "github":
            continue
        repository = source_connectors._safe_repo(str(value.get("repository", "")))
        commit = source_connectors._safe_sha(str(value.get("commit", "")))
        if repository in found:
            raise ChangeError("dépôt importé plusieurs fois : référence ambiguë")
        found[repository] = (item, commit)
    return found


def status(project: Path) -> dict[str, Any]:
    if not (project / CHANGES).is_dir():
        return _status_locked(project)
    with _lock(project):
        return _status_locked(project)


def _covers(item: dict[str, Any], dossier: dict[str, Any], gap: dict[str, Any]) -> bool:
    """This line is about that accepted gap: it recalls it, or holds every one of its reasons."""
    link = item.get("reserve_from") or {}
    if (link.get("dossier"), link.get("item")) == (dossier["id"], gap["id"]):
        return True
    return bool(item["target"] == gap["target"]
                and {_reason_identity(reason) for reason in gap["reasons"]}
                <= {_reason_identity(reason) for reason in item["reasons"]})


def _reserve_rows(dossiers: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Accepted gaps still open: only a later closed VERIFIE lifts one, a new reserve replaces it."""
    live: list[tuple[dict[str, Any], dict[str, Any]]] = []
    rows = sorted(dossiers, key=lambda row: (row.get("closed") is None, str(
        (row.get("closed") or {}).get("at", "")), row["id"]))
    for dossier in rows:
        closed = dossier.get("closed") or {}
        if closed.get("state") == "ABANDONNE":
            continue
        found = []
        for item in dossier["items"]:
            state = effective_state(item)
            reserve = item["id"] in closed.get("reserves", []) or state == "ACCEPTE_NON_VERIFIE"
            if reserve or closed and state == "VERIFIE":
                live = [(older, gap) for older, gap in live
                        if older["source"]["repository"] != dossier["source"]["repository"]
                        or not _covers(item, older, gap)]
            if reserve:
                found.append((dossier, item))
        live += found
    return live


def _live_reserves(dossiers: list[dict[str, Any]]) -> list[str]:
    return sorted(f"{dossier['id']} / {item['id']}" for dossier, item in _reserve_rows(dossiers))


def _full_notice(project: Path, dossier: dict[str, Any]) -> list[str]:
    if dossier.get("closed") is not None or not _beside(
            dossier_path(project, dossier["id"])).exists():
        return []
    return ["Dossier plein : ses derniers états sont gardés à côté. Il n'accepte plus de décision "
            f"ni d'envoi ; `/changement abandonner {dossier['id']} raison` le termine, sans rien "
            "effacer."]


def _status_locked(project: Path) -> dict[str, Any]:
    from clawfedora import change_missions, change_publications

    state = _load_state(project)
    apart: list[SuiteError] = []
    # What still needs a person comes first, then the most recent closed dossiers.
    dossiers = sorted(list_dossiers(project, apart=apart), key=lambda row: str(
        (row.get("closed") or {}).get("at", "")), reverse=True)
    dossiers.sort(key=lambda row: row.get("closed") is not None)
    open_rows = [row for row in dossiers if row.get("closed") is None]
    summaries = []
    for dossier in dossiers:
        closure = _project_closure(project, dossier, state)
        next_item = None if dossier.get("closed") else next(
            (item for item in dossier["items"] if effective_state(item) in OPEN_STATES
             and effective_state(item) not in {"A_ACTUALISER", "PROPOSE"}), None)
        summaries.append({
            "id": dossier["id"], "title": dossier["title"], "level": dossier["level"],
            "repository": dossier["source"]["repository"], "closed": dossier.get("closed"),
            "state": closure["state"], "closure_possible": closure["closure_possible"],
            "closable": closure["closable"], "counts": closure["counts"],
            "blockers": len(closure["blockers"]), "reserves": closure["reserves"],
            "analysis_blockers": [str(row.get("reason") or ANALYSIS_BLOCKERS[row["state"]])
                                  for row in closure["blockers"]
                                  if row["state"] in ANALYSIS_BLOCKERS],
            "analysis_complete": dossier["coverage"].get("analysis_complete") is not False,
            "commit": _reference_commit(dossier["source"]["target"]),
            "changed_files": len(dossier["changes"]),
            "changed_first": [row["path"] for row in dossier["changes"][:3]],
            "items": len(dossier["items"]),
            "contradictions": sum(
                effective_state(item) in OPEN_STATES and any(
                    reason["kind"] == "CONTRADICTION" for reason in item["reasons"])
                for item in dossier["items"]),
            "uncommitted": dossier["coverage"].get("uncommitted"),
            "read": dossier["coverage"]["read"], "not_read": closure["not_read"],
            "audit_required": closure["audit_required"],
            "fully_verified": closure["fully_verified"],
            "missions": [*change_missions.level_proposal(dossier),
                         *change_missions.mission_rows(project, dossier),
                         *change_publications.summary(dossier),
                         *_full_notice(project, dossier),
                         *change_missions.next_steps(dossier)],
            "next_action": ({"item": next_item["id"], "target": next_item["target"]}
                            if next_item else None),
        })
    pending = []
    errors: list[dict[str, Any]] = [
        {"repository": row.repository, "dossier": row.identifier, "reason": str(row)}
        for row in apart]
    stale: list[dict[str, Any]] = []
    analysed = False
    complete = read_json(project / "project.json").get("status") == "COMPLETE"
    errors.extend({"repository": None, **error} for error in _project_errors(state)
                  if complete or error["scope"] != "delivery")
    read = {name: _read_row(row) for name, row in state["repositories"].items()}
    errors.extend({"repository": name, "reason": UNREADABLE}
                  for name, row in read.items() if row is None)
    repositories: dict[str, dict[str, Any]] = {name: row or {} for name, row in read.items()}
    for repository, row in repositories.items():
        pending_row = row.get("pending")
        if pending_row and (complete or pending_row.get("kind") != "delivery"):
            pending.append({"repository": repository, **pending_row})
        error = row.get("last_error")
        if error and (complete or not (error.get("target") or {}).get("delivery")):
            errors.append({"repository": repository, **error})
        analysed = analysed or isinstance(row.get("last_analysis"), dict)
        stale.extend(_staleness(project, repository, row))
        if row.get("context_stale") is True and any(
                dossier["source"]["repository"] == repository for dossier in open_rows):
            stale.append({"item": None, "state": "CONTEXTE_A_RECALCULER", "target": None,
                          "repository": repository})
    reserves = _live_reserves(dossiers)
    # A known source left unread by the latest analysis: never a plain "closed".
    latest: dict[str, dict[str, Any]] = {}
    for dossier in dossiers:
        latest.setdefault(dossier["source"]["repository"], dossier)
    unread = any(row["coverage"].get("sources_unavailable") for row in latest.values())
    abandoned = any((row["closed"] or {}).get("state") == "ABANDONNE" for row in summaries)
    if pending or errors or stale:
        global_state = "ANALYSE_DUE"
    elif open_rows:
        global_state = "OUVERT"
    elif not dossiers and not analysed:
        global_state = "INCONNU"
    elif reserves:
        global_state = "CLOS_AVEC_RESERVES"
    elif abandoned or unread:
        global_state = "PARTIEL"
    else:
        global_state = "CLOS"
    fully_verified = bool(
        dossiers and global_state == "CLOS" and all(row["fully_verified"] for row in summaries)
    )
    before = _closed_before(state, dossiers)
    seen = change_publications.readings(dossiers, before)
    unknown = [row.identifier for row in apart]
    return {
        "project_id": project.name,
        "state": global_state,
        "fully_verified": fully_verified,
        "reserves": reserves,
        "dossiers": summaries,
        "open_count": len(open_rows),
        "pending": pending,
        "errors": errors,
        "stale": stale,
        "destination_freshness": _freshness(_mark(state), seen, unknown),
        "destinations_read": seen["read"],
        "destinations_unread": seen["unread"],
        "destinations_unknown": unknown,
        "notion_read": {repository: _notion_read(change_publications.readings(
            [row for row in dossiers if row["source"]["repository"] == repository], before),
            [row.identifier for row in apart if row.repository in {None, repository}])
            for repository in repositories},
        "repositories": repositories,
    }


SINCE = {"_AFTER_RESTORE": " depuis la restauration", "_AFTER_IMPORT": " depuis l'import"}


def _freshness(marker: str | None, seen: dict[str, Any], unknown: list[str]) -> str:
    """Said for the whole project, so only as good as its least known destination. ``READ`` means
    read again, not conform: each line keeps its own state. ``unknown``: dossiers that cannot be
    read, whose destinations nobody can name."""
    if marker is None:
        return "UNKNOWN"
    if not seen["read"]:
        return marker
    since = next((suffix for suffix in SINCE if marker.endswith(suffix)), "")
    return ("PARTLY_READ" if seen["unread"] or unknown else "READ") + since


def _notion_read(seen: dict[str, Any], unknown: list[str]) -> dict[str, Any] | None:
    if "notion" not in seen["read"]:
        return None
    return {"last_read": seen["read"]["notion"],
            "unread": sum(place.startswith("notion:") for place in seen["unread"]),
            **({"unknown": unknown} if unknown else {})}


def destinations_text(report: dict[str, Any]) -> str:
    """What this PC last read of the followed destinations, never a promise about now."""
    freshness = str(report.get("destination_freshness", "NOT_CHECKED"))
    read, unread = report.get("destinations_read") or {}, report.get("destinations_unread") or []
    since = next((text for suffix, text in SINCE.items() if freshness.endswith(suffix)), "")
    missing = "" if not unread else (
        f" ; {len(unread)} pas encore relue(s){since} : " + ", ".join(unread[:3])
        + (", …" if len(unread) > 3 else ""))
    if unknown := report.get("destinations_unknown"):
        missing += " ; état inconnu pour les destinations de " + ", ".join(unknown[:3]) + (
            ", …" if len(unknown) > 3 else "")
    if not read:
        return freshness + missing
    return f"dernière relecture{since}, " + ", ".join(
        f"{name} le {read[key][:16]} UTC"
        for key, name in (("github", "GitHub"), ("notion", "Notion")) if key in read) + (
        missing + " ; elles ne sont pas surveillées")


def _short(commit: Any) -> str:
    return str(commit)[:12] if commit else "inconnu"


def _render_open(row: dict[str, Any]) -> list[str]:
    left = sum(value for key, value in row["counts"].items() if key in OPEN_STATES)
    lines = [
        f"Changement : {row['title']} (`{row['id']}`) · {row['state']} · niveau {row['level']}",
        f"Fichiers modifiés : {row['changed_files']} ({', '.join(row['changed_first'])}"
        + (", …" if row["changed_files"] > 3 else "") + ")",
        f"Conséquences repérées : {row['items']} · traitées : {row['items'] - left} · "
        f"restantes : {left}",
        ", ".join(f"{key}={value}" for key, value in row["counts"].items())
        or "aucune conséquence",
        f"Documents lus : {row['read']} · non lus : {row['not_read']}"
        + (f" (`/changement non-lus {row['id']}`)" if row["not_read"] else ""),
    ]
    if row["contradictions"]:
        lines.append(f"Contradictions démontrées à traiter : {row['contradictions']}")
    if row["reserves"]:
        lines.append("Réserves non vérifiées : " + ", ".join(row["reserves"]))
    if row["closure_possible"]:
        lines.append(f"Clôture possible, mais non enregistrée : {row['closure_possible']}.")
        suffix = " avec-reserves" if row["closure_possible"] == "CLOS_AVEC_RESERVES" else ""
        lines.append(f"Prochaine action : `/changement clore {row['id']}{suffix} raison`.")
    elif row["blockers"]:
        lines.append(f"Clôture impossible : {row['blockers']} élément(s) à traiter.")
    if row["audit_required"]:
        lines.append("Changement structurant : la clôture exige un audit indépendant lié à ce "
                     f"dossier (`/changement audit {row['id']}`, une fois les lignes traitées).")
    lines.extend(row["missions"])
    lines.extend(f"Analyse à refaire : {reason} (`/changement analyser`)."
                 for reason in row["analysis_blockers"])
    if not row["analysis_complete"]:
        lines.append("Analyse incomplète : une règle de la carte n'a pas pu être appliquée "
                     f"(`/changement non-lus {row['id']}`).")
    if row["next_action"]:
        lines.append(f"Prochaine action : examiner {row['next_action']['target']} "
                     f"(`/changement detail {row['id']} {row['next_action']['item']}`).")
    return lines


def render_status(project: Path) -> str:
    from clawfedora import change_missions

    if (request := change_missions.load(project)) is not None:
        return _bounded_text(change_missions.render(project, request))
    report = status(project)
    closed = [row for row in report["dossiers"] if row["closed"] is not None]
    at_commit = (f" au commit {_short(closed[0]['commit'])}"
                 if report["state"].startswith("CLOS") and closed else "")
    lines = [
        f"Projet : {project.name}",
        f"État global : {report['state']}{at_commit} · intégralement vérifié : "
        + ("oui" if report["fully_verified"] else "non"),
    ]
    if report["reserves"]:
        lines.append("Réserves au niveau du projet : " + ", ".join(report["reserves"]))
    due = [str(row.get("reason") or ("analyse interrompue" if row.get("kind") else None)
               or ANALYSIS_BLOCKERS.get(str(row.get("state")), "référence non analysée"))
           for row in [*report["pending"], *report["errors"], *report["stale"]]]
    if due:
        lines.append("Analyse locale à reprendre (`/changement reprendre`) : "
                     + " ; ".join(dict.fromkeys(due)))
    if not report["dossiers"]:
        lines.append("Aucun dossier de changement. " + (
            "La dernière analyse n'a repéré aucune conséquence."
            if any(row.get("last_analysis") for row in report["repositories"].values())
            else "Historique antérieur à G11-2 : jamais contrôlé."))
    for row in report["dossiers"]:
        if row["closed"] is None:
            lines.extend(["", *_render_open(row)])
    if closed:
        lines += ["", "Dossiers clos, du plus récent au plus ancien :"]
    for row in closed[:5]:
        counts = ", ".join(f"{key}={value}" for key, value in row["counts"].items())
        lines.append(f"- {row['title']} (`{row['id']}`) · {row['state']} le "
                     f"{str(row['closed']['at'])[:10]} · {counts or 'aucune conséquence'}"
                     + (" · réserves : " + ", ".join(row["reserves"]) if row["reserves"] else ""))
    if len(closed) > 5:
        lines.append(f"- et {len(closed) - 5} dossier(s) clos plus ancien(s), conservé(s).")
    lines.append("")
    for repository, row in report["repositories"].items():
        seen = report["notion_read"][repository]
        notion = "non contrôlé." if seen is None else (
            f"dernier bloc suivi relu le {seen['last_read'][:16]} UTC"
            + (f", {seen['unread']} autre(s) pas encore relu(s)" if seen["unread"] else "")
            + (", d'autres peut-être : un dossier est illisible." if seen.get("unknown") else "."))
        github = _remote(row).get("github", "NEVER_CHECKED")
        if isinstance(github, dict):
            old = "" if github.get("remote_confirmed") is not False else \
                ", copie d'avant la reprise, pas encore reconfirmée"
            lines.append(f"Dernier état GitHub connu pour {repository} : {github.get('at')} "
                         f"(`{_short(github.get('commit'))}`{old}). Notion : {notion}")
        else:
            lines.append(f"Dernier état GitHub connu pour {repository} : {github}. "
                         f"Notion : {notion}")
    uncommitted = next((row["uncommitted"]["count"] for row in report["dossiers"]
                        if isinstance(row["uncommitted"], dict)), None)
    lines.append("Modifications non commitées : " + (
        "non comptées, aucun clone n'est déclaré." if uncommitted is None
        else f"{uncommitted}, hors analyse."))
    lines.append("Destinations distantes : " + destinations_text(report)
                 + " ; une restauration locale ne confirme ni GitHub ni Notion.")
    return _bounded_text("\n".join(lines))


def render_status_safely(project: Path) -> str:
    """For /projet: an unreadable dossier is said there, it never hides the project."""
    try:
        return render_status(project)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return ("Dossier de changement illisible : " + _error_text(project, exc)
                + ". Rien n'a été modifié ; les autres fonctions du projet restent disponibles.")


def _bounded_text(text: str) -> str:
    if len(json.dumps(text).encode()) <= MAX_TEXT_BYTES:
        return text
    lines = text.split("\n")
    kept: list[str] = []
    size = 0
    for line in lines:
        size += len(json.dumps(line).encode())
        if size > MAX_TEXT_BYTES - 400:
            break
        kept.append(line)
    return "\n".join([*kept, f"Affichage coupé : {len(lines) - len(kept)} ligne(s) de plus dans "
                      "`context/changes/` du projet."])


def mentor_status(project: Path) -> dict[str, Any]:
    from clawfedora import change_missions, change_publications

    try:
        if (request := change_missions.load(project)) is not None:
            return change_missions.view(project, request)
        report = status(project)
        dossiers = []
        for summary in report["dossiers"][:3]:
            dossier = load_dossier(project, summary["id"])
            items = []
            ordered = sorted(dossier["items"],
                             key=lambda row: effective_state(row) not in OPEN_STATES)
            for item in ordered[:10]:
                decision = item.get("decision")
                items.append({
                    "id": item["id"], "target": item["target"],
                    "state": effective_state(item),
                    "reasons": [{key: reason.get(key) for key in (
                        "kind", "source", "code", "reason", "rule", "strict",
                    )} for reason in item["reasons"][:10]],
                    "decision": None if not isinstance(decision, dict) else {
                        key: decision.get(key) for key in ("state", "at", "by", "note", "until")
                    },
                    "invalidations": copy.deepcopy(item.get("invalidations", [])[-3:]),
                    "destinations": change_publications.view(dossier, item),
                })
            dossiers.append({
                "id": summary["id"], "title": summary["title"], "state": summary["state"],
                "closure_possible": summary["closure_possible"],
                "closable": summary["closable"], "counts": summary["counts"],
                "next_action": summary["next_action"], "missions": summary["missions"][:10],
                "blockers": _project_closure(project, dossier)["blockers"][:20],
                "reserves": summary["reserves"], "fully_verified": summary["fully_verified"],
                "items": items,
                "items_truncated": len(dossier["items"]) > len(items),
                "not_read": copy.deepcopy(dossier["coverage"].get("not_read", [])[:20]),
            })
        repositories = {}
        for repository, row in report["repositories"].items():
            github = _remote(row).get("github", "NEVER_CHECKED")
            repositories[repository] = {
                "github": github if isinstance(github, str) else {
                    key: github.get(key) for key in ("at", "commit", "state")
                },
                "notion": report["notion_read"][repository]
                or _remote(row).get("notion", "NOT_CHECKED"),
            }
        return {
            "state": report["state"], "open_count": report["open_count"],
            "fully_verified": report["fully_verified"], "reserves": report["reserves"],
            "pending": copy.deepcopy(report["pending"]), "errors": copy.deepcopy(report["errors"]),
            "stale": copy.deepcopy(report["stale"]),
            "destination_freshness": report["destination_freshness"],
            "destinations_read": report["destinations_read"],
            "destinations_unread": report["destinations_unread"][:20],
            "destinations_unknown": report["destinations_unknown"][:20],
            "dossiers": dossiers, "dossiers_truncated": len(report["dossiers"]) > len(dossiers),
            "repositories": repositories,
            "scope": "COMPUTED_LOCALLY_WITHOUT_MODEL_ONLINE_OR_REMOTE_VERIFICATION",
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"state": "UNVERIFIED", "reason": _error_text(project, exc), "dossiers": []}


def _command_options(words: list[str]) -> tuple[str, str | None, str | None, bool]:
    note: list[str] = []
    until = proof = None
    exception = False
    index = 0
    while index < len(words):
        word = words[index]
        if word in {"--until", "--proof"}:
            if index + 1 >= len(words):
                raise ChangeError(f"valeur requise après {word}")
            if word == "--until":
                until = words[index + 1]
            else:
                proof = words[index + 1]
            index += 2
            continue
        if word == "--exception":
            exception = True
        else:
            note.append(word)
        index += 1
    return " ".join(note), until, proof, exception


def _words(args: str) -> list[str]:
    """Only double quotes group words: a French reason is full of apostrophes."""
    lexer = shlex.shlex(args.strip(), posix=True)
    lexer.whitespace_split = True
    lexer.commenters = lexer.escape = ""
    lexer.quotes = '"'
    try:
        return list(lexer)
    except ValueError as exc:
        raise ChangeError("guillemet double sans fin dans la commande") from exc


def _state_name(word: str) -> str:
    plain = unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode()
    return plain.upper().replace("-", "_")


def _file_argument(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ChangeError("donner le chemin complet du fichier, par exemple ~/Documents/export.json")
    return path


RESULTS = {
    "ANALYSED": "Analyse terminée", "UNCHANGED": "Analyse terminée, aucune conséquence repérée",
    "DUPLICATE": "Déjà analysé : rien n'a changé", "DUPLICATE_RECOVERED": "Déjà analysé, repris",
    "REFERENCE_COMPLETED": "Contenu identique : référence complétée",
    "BASELINE_ONLY": "Point de départ enregistré", "ERROR": "Analyse impossible",
    "NOT_VALIDATED": "Livraison non validée",
}


def command(project: Path, args: str = "", *, repo_root: Path | None = None) -> str:
    from clawfedora import change_missions, change_publications

    words = _words(args)
    action = words[0].lower() if words else "etat"
    if _is_mission(project) and action not in {"etat", "status", "reprendre"}:
        raise ChangeError("conversation d'une mission : les décisions se prennent dans celle du "
                          "projet de référence ; ici, `/changement` montre l'état")
    if action in change_missions.ACTIONS:
        return _bounded_text(change_missions.command(project, action, words[1:]))
    if action in change_publications.ACTIONS:
        note, until, _proof, _exception = _command_options(words[1:])
        return _bounded_text(change_publications.command(
            project, action, note.split(), until=until))
    if action in {"etat", "status"}:
        return render_status(project)
    if action == "analyser":
        result = analyse_project(
            project, words[1] if len(words) > 1 else None, repo_root=repo_root
        )
        code = str(result.get("status"))
        label = f"{RESULTS.get(code, code)} ({code})"
        if result.get("dossier_id"):
            label += f" · dossier `{result['dossier_id']}`"
        if result.get("reason"):
            label += f" · {result['reason']}"
        return label
    if action == "reprendre":
        catch_up_safely(project, repo_root)
        return render_status(project)
    if action == "liste":
        try:
            page = int(words[1]) if len(words) > 1 else 1
        except ValueError as exc:
            raise ChangeError("page invalide") from exc
        if page < 1:
            raise ChangeError("page invalide")
        context = _lock(project) if (project / CHANGES).is_dir() else contextlib.nullcontext()
        apart: list[SuiteError] = []
        with context:
            rows = [(dossier["id"], item)
                    for dossier in list_dossiers(project, include_closed=False, apart=apart)
                    for item in dossier["items"]]
        rows.sort(key=lambda row: (row[0], row[1]["id"], row[1]["target"]))
        selected = rows[(page - 1) * 20:page * 20]
        lines = [
            f"{identifier} / {item['id']} · {effective_state(item)} · {item['target']}"
            for identifier, item in selected
        ]
        lines.append(f"Page {page} · {len(rows)} conséquence(s) au total")
        lines.extend(str(lost) for lost in apart)
        return _bounded_text("\n".join(lines))
    if action in {"detail", "motifs", "non-lus", "reserves", "cloture"}:
        return _bounded_text(_inspection(project, action, words[1:]))
    if action == "decider" and len(words) >= 4:
        identifier, state = words[1], _state_name(words[3])
        names = [name for name in words[2].split(",") if name]
        note, until, proof, _exception = _command_options(words[4:])
        dossier = next((row for row in _others_apart(project, identifier)
                        if row["id"] == identifier and row.get("closed") is None), None)
        if dossier is None:
            raise ChangeError("dossier ouvert inconnu")
        decide(project, identifier, names, state, note, until=until, proof=proof)
        return f"Décision {state} enregistrée pour {identifier} / {', '.join(names)}."
    if action == "detacher" and len(words) >= 5:
        detach(project, words[1], words[2], words[3], " ".join(words[4:]))
        return (f"{words[3]} n'est plus suivi pour {words[1]} / {words[2]}. Une ligne déjà à "
                "réexaminer le reste : c'est à toi de la classer.")
    if action == "niveau" and len(words) >= 3:
        level = set_level(project, words[1], _state_name(words[2]).lower(), " ".join(words[3:]))
        return f"Niveau {level['level']} enregistré pour {words[1]}." + (
            f" Sa clôture exige un audit indépendant (`/changement audit {words[1]}`)."
            if level["level"] == "structurant" else "")
    if action == "clore" and len(words) >= 3:
        identifier = words[1]
        with_reserves = words[2] == "avec-reserves"
        note, _until, proof, exception = _command_options(words[3 if with_reserves else 2:])
        dossier = close_dossier(project, identifier, note, with_reserves=with_reserves, proof=proof,
                                exception_authorized=exception)
        return _closure_text(dossier)
    if action == "abandonner" and len(words) >= 3:
        left = abandon_dossier(project, words[1], " ".join(words[2:]))["closed"].get(
            "destinations_open")
        return "Dossier abandonné, propositions conservées." + (
            " Rien n'est annulé à distance, à toi de regarder : " + " ; ".join(left)
            if left else "")
    if action == "exporter" and len(words) == 2:
        result = export_project(project, _file_argument(words[1]))
        digest = result["payload_sha256"]
        return f"Export privé vérifié : {result['dossiers']} dossier(s), SHA-256 {digest}"
    if action == "importer" and len(words) == 2:
        result = import_project(project, _file_argument(words[1]))
        return (f"Import vérifié : {result['dossiers']} dossier(s). Contexte à recalculer ; "
                "destinations distantes non contrôlées.")
    raise ChangeError(
        "usage: /changement [etat|analyser [DÉPÔT]|reprendre|liste [page]|detail ID ITEM|"
        "motifs ID ITEM|non-lus ID|reserves ID|cloture ID|"
        "decider ID ITEM[,ITEM…] ETAT [--until DATE] [--proof CHEMIN] raison|"
        "detacher ID ITEM CHEMIN raison|niveau ID mineur|normal|structurant [raison]|"
        "mission ID [ITEM[,ITEM…]] [avec CHEMIN[,CHEMIN…]] [livraison]|missions [ID]|"
        "proposition ID ITEM|abandonner-mission ID MISSION raison|audit ID|"
        "destinations ID [ITEM]|destination ID ITEM N refuser|conforme raison|"
        "divergence ID ITEM|trancher ID ITEM reference|besoin|technique|garder|reporter "
        "[--until DATE] raison|"
        "clore ID [avec-reserves] [--exception] [--proof CHEMIN] raison|"
        "abandonner ID raison|exporter FICHIER|importer FICHIER]"
    )


def _closure_text(dossier: dict[str, Any]) -> str:
    closed = dossier["closed"]
    counts = ", ".join(f"{key}={value}" for key, value in closed["counts"].items())
    commit = _short(_reference_commit(dossier["source"]["target"]))
    if closed["state"] == "CLOS_AVEC_RESERVES":
        text = (f"Dossier clos avec {len(closed['reserves'])} conséquence(s) non vérifiée(s) : "
                + ", ".join(closed["reserves"]) + f". Commit {commit}")
    else:
        text = f"Dossier clos. Conséquences repérées traitées au commit {commit}"
    return (f"{text} ({counts or 'aucune conséquence'}). "
            f"Documents non lus : {closed['not_read']}.")


def _reference_text(reference: dict[str, Any]) -> str:
    commit = _reference_commit(reference)
    delivery = reference.get("delivery")
    parts = [f"commit {_short(commit)}"] if commit else []
    if delivery:
        parts.insert(0, f"livraison {_short(delivery)}")
    return " sur ".join(parts) or "référence locale"


def _difference_text(row: dict[str, Any]) -> str:
    def shown(value: Any) -> str:
        if value is None:
            return "absent"
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        return _short(text) if HEX64.fullmatch(text) or re.fullmatch(r"[0-9a-f]{40}", text) \
            else text[:160]

    field = str(row.get("field"))
    if field == "reasons":
        return "les raisons d'impact ont changé"
    if all(isinstance(row.get(key), str) and HEX64.fullmatch(row[key])
           for key in ("before", "after")) and not field.startswith("rules."):
        return ("texte du document" if field == "document"
                else f"`{field.removeprefix('sources.')}`") + " : contenu modifié"
    label = {"document": "texte du document", "availability": "disponibilité",
             "until": "échéance"}.get(field, field.removeprefix("sources.").replace(
                 "rules.", "règle "))
    return f"{label} : {shown(row.get('before'))} → {shown(row.get('after'))}"


REASON_KINDS = {
    "CONTRADICTION": "contradiction démontrée", "OBSERVED": "lien lu dans un fichier",
    "DECLARED": "règle de ta carte", "COMPUTED": "indice calculé",
    "SUGGESTED": "suggestion", "NOT_CHECKED": "non contrôlé",
}


def _inspection(project: Path, action: str, args: list[str]) -> str:
    with _lock(project):
        return _inspection_locked(project, action, args)


def _inspection_locked(project: Path, action: str, args: list[str]) -> str:
    from clawfedora import change_publications

    if not args:
        raise ChangeError("identifiant du dossier requis")
    dossier = next((row for row in _others_apart(project, args[0]) if row["id"] == args[0]), None)
    if dossier is None:
        raise ChangeError("dossier inconnu")
    if action == "non-lus":
        rows = [f"{row.get('path')} · {row.get('reason')}" for row in
                dossier["coverage"]["not_read"]]
        rows += [f"règle `{row.get('id')}` · {row.get('document')} · {row.get('reason')}"
                 for row in (dossier["coverage"].get("contract") or {}).get("errors", [])]
        return "\n".join(rows) or "Aucun document non lu recensé."
    if action == "reserves":
        closure = _project_closure(project, dossier)
        return "\n".join(closure["reserves"]) or "Aucune réserve acceptée."
    if action == "cloture":
        closure = _project_closure(project, dossier)
        return json.dumps(closure, ensure_ascii=False, indent=2)
    if len(args) != 2:
        raise ChangeError("identifiant du dossier et de la conséquence requis")
    item = next((row for row in dossier["items"] if row["id"] == args[1]), None)
    if item is None:
        raise ChangeError("conséquence inconnue")
    if action == "motifs":
        return json.dumps(item["reasons"], ensure_ascii=False, indent=2)
    decision = item.get("decision")
    proof_lines = []
    if isinstance(decision, dict) and decision.get("proof"):
        proof_lines.append(
            f"Verdict de l'Auditeur : {decision['proof']} · valable pour le commit "
            f"{decision['commit']} (`/changement proposition {dossier['id']} {item['id']}`)"
            if decision.get("proposal") else
            "Pièce justificative déclarée : " + str(decision["proof"])
            + " · référence humaine, contenu non certifié par une décision ordinaire"
        )
    closed = dossier.get("closed")
    if isinstance(closed, dict) and closed.get("proof"):
        proof_lines.append(
            "Preuve de clôture : " + str(closed.get("proof_verification") or "NON_VERIFIEE")
            + " · " + str(closed["proof"])
            + (" · SHA-256 " + str(closed["proof_sha256"])
               if closed.get("proof_sha256") else "")
        )
    source = dossier["source"]
    state = effective_state(item)
    reasons = item["reasons"]
    lines = [
        f"Document : {item['target']}",
        f"État : {state}",
        "",
        f"1. Changement analysé : de {_reference_text(source['base'])} à "
        f"{_reference_text(source['target'])} · dépôt {source['repository']} · "
        f"{len(dossier['changes'])} fichier(s) modifié(s)",
        "2. Pourquoi :",
        *[f"   - {reason.get('reason') or reason.get('code')} "
          f"[{REASON_KINDS[reason['kind']]}]"
          + (" — règle retirée de la carte depuis" if reason.get("rule_state") == "REMOVED"
             else " — exigence stricte" if reason.get("strict") else "")
          for reason in reasons[:10]],
    ]
    if len(reasons) > 10:
        lines.append(f"   - et {len(reasons) - 10} autre(s) motif(s) : "
                     f"`/changement motifs {dossier['id']} {item['id']}`")
    files = sorted({str(reason["source"]) for reason in reasons})
    lines.append("3. Preuves : " + ", ".join(f"`{path}`" for path in files[:10])
                 + (f" et {len(files) - 10} autre(s)" if len(files) > 10 else "")
                 + " · motifs de repérage, pas un audit technique")
    if joined := (item.get("observed_context") or {}).get("joined"):
        lines.append("   Sources jointes suivies : " + ", ".join(
            f"`{path}`" for path in list(joined)[:10])
            + (f" et {len(joined) - 10} autre(s)" if len(joined) > 10 else "")
            + f" · l'une ne sert plus : `/changement detacher {dossier['id']} {item['id']} "
              "CHEMIN raison`")
    if isinstance(decision, dict):
        lines.append(f"4. Décision enregistrée : {decision['state']} le "
                     f"{str(decision['at'])[:10]}"
                     + (f" · {decision['note']}" if decision.get("note") else "")
                     + (f" · échéance {decision['until']}" if decision.get("until") else ""))
    else:
        lines.append("4. Décision enregistrée : aucune")
    for invalidation in item.get("invalidations", []):
        lines.append("   Décision périmée : " + "; ".join(
            _difference_text(row) for row in invalidation.get("differences", [])[:8]))
    if item.get("destinations"):
        lines.append(f"   Destinations : {len(item['destinations'])}, "
                     f"`/changement destinations {dossier['id']} {item['id']}`")
    for request in item.get("requests", []):
        lines.append(f"   Demande notée le {str(request['at'])[:10]} ({request['kind']}) : "
                     f"{request['note']}")
    unread = len(dossier["coverage"].get("not_read", []))
    lines.append(f"5. Limites : {unread} document(s) non lu(s) dans cette analyse"
                 + (f" (`/changement non-lus {dossier['id']}`)" if unread else "")
                 + " ; GitHub et Notion ne sont pas relus en direct")
    current = "NON_VERIFIABLE" if state == "NON_VERIFIABLE" else state
    allowed = [] if dossier.get("closed") else sorted(
        TRANSITIONS.get(current, set()) - {"PROPOSE"}
        - ({"VERIFIE"} if current == "PROPOSE" and change_publications.published(
            item, source["repository"]) else set()))
    if _strict_item(item):
        allowed = [name for name in allowed if name != "ACCEPTE_NON_VERIFIE"]
    if state == "NON_VERIFIABLE" and item.get("availability") != "A_EXAMINER":
        allowed = [name for name in allowed if name != "A_EXAMINER"]
    lines.append("6. Vérification : " + (
        "dossier clos, consultation seule" if dossier.get("closed") else
        f"préparer la mise à jour (`/changement mission {dossier['id']} {item['id']}`)"
        if state == "A_ACTUALISER" else
        "relire le document sur la référence d'arrivée, puis "
        + (f"`/changement decider {dossier['id']} {item['id']} ÉTAT raison` ; états possibles : "
           + ", ".join(allowed) if allowed else "attendre l'échéance ou une nouvelle analyse")))
    return "\n".join([*lines, *proof_lines])


def _folder_state(root: Path) -> FolderState:
    assert_no_symlinks(root, label="instantané à analyser")
    state = FolderState(root)
    state.sizes.pop(".source-provenance.json", None)
    state.refused.pop(".source-provenance.json", None)
    return state


def _content_digest(state: State) -> str:
    return _digest({path: state.identity(path) for path in sorted(state.sizes)})


def _content_sha(state: State, path: str) -> str | None:
    if path not in state.sizes or state.sizes[path] > document_impact.MAX_DOC_BYTES:
        return None
    raw = state.read(path, document_impact.MAX_DOC_BYTES)
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def _text(state: State, path: str) -> str | None:
    if path not in state.sizes or state.sizes[path] > document_impact.MAX_DOC_BYTES:
        return None
    raw = state.read(path, document_impact.MAX_DOC_BYTES)
    if raw is None:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _private_map(project: Path) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    """The private map, wholly checked. A refusal always names it: its cause can be found again."""
    try:
        return _read_map(project)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        text = _error_text(project, exc)
        raise SchemaError(text if MAP_ERROR.fullmatch(text) else f"{MAP.name} : {text}") from exc


def _read_map(project: Path) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    path = project / MAP
    if not path.exists():
        return [], {}, {"schema": 1, "checks": []}
    raw = _read(path)
    if (_schema(raw) or 0) > SCHEMA:
        raise SchemaError("carte documentaire plus récente refusée sans modification")
    if _schema(raw) != 1 or not isinstance(raw.get("checks"), list) or len(raw["checks"]) > 40:
        raise SchemaError("carte documentaire invalide")
    rules = github_document_coherence._rules({"schema": 1, "checks": raw["checks"]}) \
        if raw["checks"] else []
    delivered = raw.get("delivery_paths", {})
    if not isinstance(delivered, dict):
        raise SchemaError("correspondance des livrables invalide")
    mapping: dict[str, str] = {}
    for package, repository in delivered.items():
        package_path = _relative(package, label="livrable")
        if not package_path.startswith(("deliverables/", "diagrams/")):
            raise SchemaError("un livrable mappé doit être dans deliverables ou diagrams")
        mapping[package_path] = _relative(repository, label="destination du livrable")
    return rules, mapping, raw


def _documentary_inputs(project: Path, rules: list[dict[str, Any]] | None,
                        ) -> tuple[list[dict[str, Any]], str]:
    private_rules, mapping, _raw = _private_map(project)
    effective = private_rules if rules is None else rules
    return effective, _digest({"rules": effective, "delivery_paths": mapping})


def _reason(evidence: dict[str, Any]) -> dict[str, Any]:
    result = {
        "kind": evidence["impact"],
        "source": evidence["change"],
        "code": evidence["code"],
        "reason": evidence["reason"],
        "weight": evidence.get("weight"),
        "lines": evidence.get("lines", []),
    }
    for key in ("rule", "strict", "value", "expected", "old_path", "new_path", "observations",
                "commits"):
        if key in evidence:
            result[key] = copy.deepcopy(evidence[key])
    return result


def _reason_identity(reason: dict[str, Any]) -> str:
    text = str(reason.get("reason", ""))
    text = re.sub(r"\b\d+ commits? sur \d+\b", "statistique omise", text)
    text = re.sub(r"\blignes? \d+(?:, \d+)*\b", "ligne omise", text)
    return ":".join(str(reason.get(key)) for key in (
        "kind", "source", "code", "rule", "value", "expected", "old_path", "new_path"
    )) + ":" + text


def _merge_reasons(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = {_reason_identity(reason): copy.deepcopy(reason) for reason in old}
    for reason in new:
        merged[_reason_identity(reason)] = copy.deepcopy(reason)
    return [merged[key] for key in sorted(merged)]


def _fit_subjects(target: str, old: list[dict[str, Any]], new: list[dict[str, Any]],
                  limitations: list[str]) -> list[dict[str, Any]]:
    """New reasons without the comparisons by subject that no longer fit, and it is said.

    Stored and established reasons count first. Alone too many, they stay refused as before.
    """
    stored = {_reason_identity(reason) for reason in old}
    subjects = [index for index, reason in enumerate(new)
                if reason["code"] == document_impact.SUBJECT
                and _reason_identity(reason) not in stored]
    firm = [reason for index, reason in enumerate(new) if index not in subjects]
    room = max(0, MAX_REASONS - len(_merge_reasons(old, firm) if old else firm))
    if left := set(subjects[room:]):
        limitations.append(f"{len(left)} motif(s) au sujet proche non ajouté(s) à `{target}` : "
                           f"limite de {MAX_REASONS} motifs atteinte")
    return [reason for index, reason in enumerate(new) if index not in left]


def _version_values(after: State, rules: list[dict[str, Any]]) -> dict[str, Any]:
    files = [{"path": path, "git_blob": path} for path in after.sizes]
    audit = document_impact._ContractAudit(
        {"files": files}, lambda path: after.read(path, document_impact.MAX_DOC_BYTES)
    )
    values: dict[str, Any] = {}
    for rule in rules:
        if rule.get("kind") != "version":
            continue
        compared = audit.compare(rule)
        values[rule["id"]] = {
            "authority": compared.get("authority", {}),
            "declarations": {row.get("path"): row for row in compared.get("declarations", [])},
        }
    return values


def _build_context(target: str, reasons: list[dict[str, Any]], after: State,
                   rules: list[dict[str, Any]], versions: dict[str, Any],
                   document_hashes: dict[str, str] | None = None) -> dict[str, Any]:
    by_id = {rule["id"]: rule for rule in rules}
    sources: dict[str, Any] = {}
    used_rules: dict[str, str] = {}
    value_only: set[str] = set()
    for reason in reasons:
        rule_id = str(reason.get("rule"))
        rule = by_id.get(rule_id)
        if rule is None:
            continue
        used_rules[rule_id] = _digest(rule)
        if rule.get("kind") != "version":
            continue
        observed = versions.get(rule_id, {})
        authority = observed.get("authority", {})
        sources[rule_id] = authority.get("value") or (
            "NOT_CHECKED:" + str(authority.get("status", "unknown")))
        declaration = observed.get("declarations", {}).get(target)
        if declaration is not None:
            sources[f"{rule_id}:document"] = declaration.get("value") or (
                "NOT_CHECKED:" + str(declaration.get("status", "unknown")))
        if rule.get("depends_on") == "value":
            value_only.add(rule["authority"]["path"])
    for reason in reasons:
        # A file keeps its fingerprint, unless a person declared that only its value counts.
        if (source := str(reason["source"])) not in value_only:
            sources[source] = after.identity(source)
    document = (document_hashes or {}).get(target) or _content_sha(after, target)
    return {
        "document": document,
        "sources": sources,
        "rules": used_rules,
        "reasons": sorted({_reason_identity(reason) for reason in reasons}),
        "scope": {"target": target},
    }


def _impact_groups(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in report["impacts"]:
        groups[row["path"]] = {
            "reasons": [_reason(evidence) for evidence in row["evidence"]],
            "queue": row["queue"],
            "document_state": row["document_state"],
            "document_sha256": row.get("document_sha256"),
        }
    return groups


def _supplement_reason(group: dict[str, Any], reason: dict[str, Any]) -> None:
    reasons = group.setdefault("reasons", [])
    if all(_reason_identity(existing) != _reason_identity(reason) for existing in reasons):
        reasons.append(reason)


def _supplement_groups(groups: dict[str, dict[str, Any]], before: State, after: State) -> None:
    changed = differences(before, after)
    documents = [path for path, kind in changed.items()
                 if kind == "MODIFIED" and document_signals.is_document(path)
                 and document_signals.suffix(path) not in document_signals.GRAPHIC_DOCS
                 and not document_signals.is_historical(path)]
    for target in documents:
        old_text, new_text = _text(before, target), _text(after, target)
        if old_text is None or new_text is None:
            continue
        old_document = document_signals.Document(target, old_text, "text")
        new_document = document_signals.Document(target, new_text, "text")
        old_links, new_links = document_impact._links(target, old_text), document_impact._links(
            target, new_text
        )
        for source in changed:
            if source == target:
                continue
            old_cited = bool(old_document.find(source)) or source in old_links
            new_cited = bool(new_document.find(source)) or source in new_links
            if old_cited == new_cited:
                continue
            code = "DEPENDENCY_ADDED" if new_cited else "DEPENDENCY_REMOVED"
            reason = (f"nouvelle citation de `{source}` à examiner" if new_cited else
                      f"citation précédente de `{source}` retirée : dépendance à réexaminer")
            group = groups.setdefault(target, {
                "reasons": [], "queue": "NOW", "document_state": "READ",
                "document_sha256": _content_sha(after, target),
            })
            _supplement_reason(group, {
                "kind": "OBSERVED", "source": source, "code": code, "reason": reason,
                "weight": "MEDIUM", "lines": [],
            })
    for target, group in groups.items():
        if changed.get(target) != "MODIFIED":
            continue
        _supplement_reason(group, {
            "kind": "OBSERVED", "source": target, "code": "DOCUMENT_MODIFIED",
            "reason": "le document concerné a également été modifié dans cette référence",
            "weight": "MEDIUM", "lines": [],
        })


def _refresh_rules(reasons: list[dict[str, Any]], rules: list[dict[str, Any]]) -> None:
    """A stored reason follows its rule as it is now: strict or not, still there or not."""
    by_id = {rule["id"]: rule for rule in rules}
    for reason in reasons:
        if reason.get("rule") is None:
            continue
        rule = by_id.get(str(reason["rule"]))
        reason.pop("rule_state", None)
        if rule is None:
            reason["rule_state"] = "REMOVED"
        if "strict" in reason or rule is not None and "strict" in rule:
            reason["strict"] = bool(rule is not None and rule.get("strict"))


def _unlocated_only(item: dict[str, Any]) -> bool:
    return all(reason.get("code") == UNLOCATED for reason in item["reasons"])


def _add_rule_groups(groups: dict[str, dict[str, Any]], report: dict[str, Any],
                     changed_rules: set[str]) -> None:
    """Reasons that a new or modified rule gives to the changes this dossier already holds."""
    for target, found in _impact_groups(report).items():
        reasons = [row for row in found["reasons"] if row.get("rule") in changed_rules]
        if not reasons:
            continue
        group = groups.setdefault(target, {**found, "reasons": []})
        for reason in reasons:
            _supplement_reason(group, reason)


def _availability(target: str, after: State, group: dict[str, Any] | None,
                  deleted: set[str]) -> str:
    if target in deleted:
        return "A_EXAMINER"  # known to be gone: a person can say so, there is nothing to wait for
    if group is not None:
        readable = group["document_state"] in {"READ", "NO_VISIBLE_TEXT"}
        return "A_EXAMINER" if readable else "NON_VERIFIABLE"
    if target not in after.sizes:
        return "NON_VERIFIABLE"
    if document_signals.suffix(target) in document_signals.BINARY_DOCS:
        return "NON_VERIFIABLE"
    return "A_EXAMINER" if _content_sha(after, target) is not None else "NON_VERIFIABLE"


def _change_rows(before: State, after: State) -> list[dict[str, Any]]:
    rows = []
    for path, kind in differences(before, after).items():
        rows.append({
            "path": path,
            "change": kind.lower(),
            "before_sha256": before.identity(path),
            "after_sha256": after.identity(path),
        })
    return rows


def _merge_changes(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = {row["path"]: copy.deepcopy(row) for row in old}
    for row in new:
        rows[row["path"]] = copy.deepcopy(row)
    return [rows[path] for path in sorted(rows)]


def _coverage(report: dict[str, Any], *, uncommitted: int | None = None,
              unlocated: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    contract = report["coverage"]["contract"]
    complete = contract.get("state") != "INVALID" and not contract.get("errors")
    return {
        "read": report["documents_scanned"],
        "not_read": copy.deepcopy(report["documents_not_read"]),
        "git_history": report["coverage"]["history"]["state"],
        "notion": "not_checked",
        "contract": copy.deepcopy(contract),
        "limitations": copy.deepcopy(report["limitations"]),
        "analysis_complete": complete,
        "sources_unavailable": [
            row for row in report["documents_not_read"]
            if row.get("state") in {"NOT_AVAILABLE", "READ_ERROR", "NOT_FOUND"}
        ],
        "uncommitted": ({"count": uncommitted, "excluded": True} if uncommitted is not None
                        else "NOT_EVALUATED_NO_CLONE_DECLARED"),
        "unlocated_deliveries": copy.deepcopy(unlocated or []),
    }


def _minor_change(before: State, after: State) -> bool:
    changed = differences(before, after)
    if len(changed) != 1:
        return False
    path, kind = next(iter(changed.items()))
    if kind != "MODIFIED" or not document_signals.is_document(path):
        return False
    if document_signals.suffix(path) in document_signals.GRAPHIC_DOCS:
        return False
    old, new = _text(before, path), _text(after, path)
    if old is None or new is None:
        return False
    if document_impact._links(path, old) != document_impact._links(path, new):
        return False
    old_marks = [line for line in old.splitlines() if line.startswith("#")]
    new_marks = [line for line in new.splitlines() if line.startswith("#")]
    if old_marks != new_marks or document_signals.code_spans(old) != document_signals.code_spans(new):
        return False
    if re.findall(r"(?<![\w.])v?\d+(?:\.\d+)+", old) != re.findall(
            r"(?<![\w.])v?\d+(?:\.\d+)+", new):
        return False
    old_words = re.findall(r"[\w]+", old, re.UNICODE)
    new_words = re.findall(r"[\w]+", new, re.UNICODE)
    if len(old_words) != len(new_words):
        return False
    differences_found = 0
    for left, right in zip(old_words, new_words, strict=True):
        if left == right:
            continue
        if any(character.isdigit() for character in left + right):
            return False
        short, long = sorted((left.casefold(), right.casefold()), key=len)
        # "activé" and "désactivé", "visible" and "invisible": a prefix turns the meaning over.
        if long.endswith(short) and len(long) - len(short) >= 2:
            return False
        if difflib.SequenceMatcher(None, short, long).ratio() < 0.75:
            return False
        differences_found += 1
    return 0 < differences_found <= 2


def _new_dossier(project: Path, repository: str, base: dict[str, Any], target: dict[str, Any],
                 opened_by: str, title: str, level: str, analysis_id: str) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "id": f"chg-{now()[:10]}-{analysis_id[:12]}",
        "project_id": project.name,
        "title": title,
        "level": level,
        "source": {"repository": repository, "base": copy.deepcopy(base),
                   "target": copy.deepcopy(target)},
        "opened_by": opened_by,
        "changes": [],
        "coverage": {"read": 0, "not_read": [], "analysis_complete": False},
        "items": [],
        "history": [],
        "analyses": [],
        "closed": None,
    }


def _analysis_record(analysis_id: str, base: dict[str, Any], target: dict[str, Any],
                     base_digest: str, target_digest: str, rules_digest: str,
                     report: dict[str, Any], complete: bool,
                     rules: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": analysis_id, "at": now(), "base": copy.deepcopy(base), "target": copy.deepcopy(target),
        "base_content_sha256": base_digest, "target_content_sha256": target_digest,
        "rules_sha256": rules_digest, "report_sha256": _digest(report), "complete": complete,
        "rules": {rule["id"]: _digest(rule) for rule in rules},
    }


def _last_from_record(record: dict[str, Any], dossier_id: str | None) -> dict[str, Any]:
    return {
        "analysis_id": record["id"], "dossier_id": dossier_id,
        "base": record["base"], "target": record["target"],
        "base_content_sha256": record["base_content_sha256"],
        "target_content_sha256": record["target_content_sha256"],
        "rules_sha256": record["rules_sha256"], "at": record["at"],
        "complete": record["complete"], "rules": copy.deepcopy(record.get("rules")),
    }


def _recover_analysis(project: Path, state: dict[str, Any], repository: str,
                      analysis_id: str, *, recalculate: bool = False) -> dict[str, Any] | None:
    for dossier in list_dossiers(project, repository=repository):
        record = next(
            (row for row in dossier.get("analyses", []) if row.get("id") == analysis_id), None
        )
        if record is None:
            continue
        row = _repo_state(state, repository)
        last = None
        with contextlib.suppress(KeyError):  # a part of it is missing
            last = _last_from_record(record, dossier["id"])
        if last is None or not _sound_row({"last_analysis": last}):
            continue  # changed by hand: this analysis is done again, never taken from there
        row["last_analysis"] = last
        row["pending"] = None
        row["last_error"] = None
        if recalculate:
            row["context_stale"] = False
        _delivery_answered(project, state, last["target"])
        _write(project / STATE, state)
        return {"status": "DUPLICATE_RECOVERED", "dossier_id": dossier["id"],
                "analysis_id": analysis_id}
    return None


def _complete_reference(project: Path, state: dict[str, Any], repository: str,
                        record: dict[str, Any], dossier_id: str | None) -> dict[str, Any]:
    row = _repo_state(state, repository)
    previous_reference = (row.get("last_analysis") or {}).get("target", {})
    dossier = load_dossier(project, dossier_id) if dossier_id is not None else None
    if dossier is not None and dossier.get("closed") is not None:
        dossier = None  # a closed proof is never rewritten: only the project's marker moves on
    if dossier is not None:
        previous_reference = dossier["source"]["target"]
    record = copy.deepcopy(record)
    record["target"] = {**previous_reference, **record["target"]}
    if dossier is not None and dossier_id is not None:
        previous = copy.deepcopy(dossier["source"]["target"])
        dossier["source"]["target"] = copy.deepcopy(record["target"])
        dossier.setdefault("analyses", []).append(record)
        _history(dossier, "reference-completee", previous=previous,
                 analysis_id=record["id"], by="analysis")
        _write(dossier_path(project, dossier_id), validate_dossier(dossier, project_id=project.name))
    row["last_analysis"] = _last_from_record(record, dossier_id)
    row["pending"] = None
    row["last_error"] = None
    _delivery_answered(project, state, record["target"])
    _write(project / STATE, state)
    return {"status": "REFERENCE_COMPLETED", "dossier_id": dossier_id,
            "analysis_id": record["id"]}


def _move_context(context: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    moved = copy.deepcopy(context)
    sources = moved.get("sources", {})
    if old in sources and new not in sources:
        sources[new] = sources.pop(old)
    moved["reasons"] = [value.replace(f":{old}:", f":{new}:") for value in moved.get("reasons", [])]
    if moved.get("scope", {}).get("target") == old:
        moved["scope"]["target"] = new
    return moved


def _next_item_id(items: list[dict[str, Any]]) -> str:
    numbers = [int(item["id"].split("-")[1]) for item in items]
    return f"i-{max(numbers, default=0) + 1:02d}"


def _without_subjects(groups: dict[str, dict[str, Any]], items: list[dict[str, Any]],
                      ) -> tuple[dict[str, dict[str, Any]], int]:
    """The same groups without any comparison by subject, and how many new ones are left out."""
    stored = {(item["target"], _reason_identity(reason)) for item in items
              for reason in item["reasons"]}
    kept, left = {}, 0
    for target, group in groups.items():
        firm = [reason for reason in group["reasons"] if reason["code"] != document_impact.SUBJECT]
        left += sum(reason["code"] == document_impact.SUBJECT
                    and (target, _reason_identity(reason)) not in stored
                    for reason in group["reasons"])
        if firm:
            kept[target] = {**group, "reasons": firm}
    return kept, left


def _reconcile_items(dossier: dict[str, Any], groups: dict[str, dict[str, Any]], after: State,
                     rules: list[dict[str, Any]], versions: dict[str, Any], analysis_id: str,
                     report: dict[str, Any], document_hashes: dict[str, str] | None = None,
                     carried: list[dict[str, Any]] | None = None,
                     missing: dict[str, str] | None = None,
                     committed: State | None = None,
                     inherited: dict[str, dict[str, Any]] | None = None) -> None:
    from clawfedora import change_publications

    commit = _reference_commit(dossier["source"]["target"])
    items = dossier.setdefault("items", [])
    for row in carried or []:
        items.append(copy.deepcopy(row))
    moves = {move["from"]: move for move in report.get("moves", [])
             if move.get("certainty") == "CERTAIN" and move.get("to")}
    unread = {str(row.get("path")) for row in dossier["coverage"].get("not_read", [])
              if row.get("state") != "NOT_FOUND"}
    deleted = {row["path"] for row in dossier["changes"] if row["change"] == "removed"
               and row["path"] not in after.sizes and row["path"] not in after.refused
               and row["path"] not in unread}
    for item in items:
        old_target = item["target"]
        move = moves.get(old_target)
        if move is not None:
            new_target = str(move["to"])
            if _content_sha(after, new_target) == item.get("observed_context", {}).get("document"):
                item["target"] = new_target
                item["reasons"] = [
                    {**reason, "source": new_target} if reason.get("source") == old_target
                    else reason for reason in item["reasons"]
                ]
                item["move_context"] = {"from": old_target, "to": new_target}
                _history(dossier, "deplacer", item=item["id"], previous=old_target,
                         target=new_target, by="analysis")
        group = groups.get(item["target"])
        if group is None and _unlocated_only(item):
            continue  # a delivered file without a place in the repository: no commit speaks of it
        fresh = _fit_subjects(item["target"], item["reasons"], group["reasons"],
                              dossier["coverage"]["limitations"]) if group else []
        if not fresh:
            group = None  # nothing kept from this analysis: the line stays as without it
        previous_availability = item.get("availability")
        item["reasons"] = _merge_reasons(item["reasons"], fresh)
        _refresh_rules(item["reasons"], rules)
        if group:
            item["queue"] = group["queue"]
        item["availability"] = _availability(item["target"], after, group, deleted)
        observed = _build_context(item["target"], item["reasons"], after, rules, versions,
                                  document_hashes)
        decision = item.get("decision")
        state = decision["state"] if isinstance(decision, dict) else None
        proposed = ((decision or {}).get("proposal") or {}).get("joined") or {}
        texts = mission_texts(dossier, item, after)
        observed = item["observed_context"] = _with_joined(observed, follow_joined(
            (item.get("observed_context") or {}).get("joined") or proposed, after, missing or {},
            texts, item["target"]))
        move_context = item.pop("move_context", None)
        came_back = change_publications.observe(dossier, item, committed, commit)
        change_publications.outdated(item, [])
        if not isinstance(decision, dict):
            continue
        before_context = copy.deepcopy(decision.get("context", {}))
        if move_context:
            before_context = _move_context(
                before_context, move_context["from"], move_context["to"]
            )
        changes = compare_context(before_context, observed)
        if state != "A_ACTUALISER":  # already waiting for a new text, with sources to choose
            joined = proposed if state == "PROPOSE" else before_context.get("joined") or {}
            changes += joined_differences(
                {path: value for path, value in joined.items() if path not in texts},
                after, missing or {})
        # Said unreadable by a person while the file is here: only a real return reopens it.
        if previous_availability == "NON_VERIFIABLE" and item["availability"] == "A_EXAMINER" \
                and before_context.get("document") is None:
            changes.append({"field": "availability", "before": "NON_VERIFIABLE",
                            "after": "A_EXAMINER"})
        if decision.get("state") == "REPORTE" and effective_state(item) == "A_EXAMINER":
            changes.append({"field": "until", "before": decision.get("until"),
                            "after": "échéance atteinte"})
        if came_back and changes and not item.get("invalidations"):
            changes = change_publications.accept_return(dossier, item, observed, changes)
        if changes and not item.get("invalidations"):
            change_publications.outdated(item, changes)
            invalidation = {"at": now(), "analysis_id": analysis_id, "differences": changes}
            item["invalidations"] = [invalidation]
            _history(dossier, "perimer", item=item["id"], previous=copy.deepcopy(decision),
                     differences=changes, by="analysis")
    known = {item["target"] for item in items}
    new = [target for target in groups if target not in known]
    # A page designated by its subject only never makes the whole dossier too large.
    alone = [target for target in new if all(
        reason["code"] == document_impact.SUBJECT for reason in groups[target]["reasons"])]
    room = max(0, MAX_ITEMS - len(items) - len(new) + len(alone))
    if left := set(alone[room:]):
        dossier["coverage"]["limitations"].append(
            f"{len(left)} page(s) au sujet proche non ajoutée(s) : dossier déjà plein")
    for target in new:
        if target in left:
            continue
        group = groups[target]
        reasons = _fit_subjects(target, [], group["reasons"], dossier["coverage"]["limitations"])
        items.append({
            "id": _next_item_id(items),
            "target": target,
            "reasons": reasons,
            "decision": None,
            "observed_context": _with_joined(
                _build_context(target, reasons, after, rules, versions, document_hashes),
                follow_joined((inherited or {}).get(target, {}), after, missing or {}, {}, target)),
            "invalidations": [],
            "destinations": [],
            "availability": _availability(target, after, group, deleted),
            "queue": group["queue"],
        })
    if len(items) > MAX_ITEMS:
        raise ChangeError(f"plus de {MAX_ITEMS} conséquences : dossier refusé sans coupe muette")


def _destination_same_content(old: dict[str, Any], new: dict[str, Any]) -> bool:
    keys = ("proposal_sha256", "content_sha256")
    return all(old.get(key) == new.get(key) for key in keys if key in old or key in new)


def _reconcile_destinations(dossier: dict[str, Any], item: dict[str, Any],
                            updates: dict[str, list[dict[str, Any]]], analysis_id: str) -> None:
    if item["target"] not in updates:
        return
    current = updates[item["target"]]
    if not isinstance(current, list) or any(not isinstance(row, dict) for row in current):
        raise SchemaError("destinations observées invalides")
    for row in current:
        if not isinstance(row.get("to"), str) or not row["to"]:
            raise SchemaError("destination observée invalide")
        if row.get("receipt") is not None:
            _relative(row["receipt"], label="reçu")
    previous = copy.deepcopy(item.get("destinations", []))
    by_target = {str(row["to"]): row for row in current}
    if len(by_target) != len(current):
        raise SchemaError("destination observée répétée")
    merged = []
    changed = False
    for old in previous:
        target = str(old["to"])
        new = by_target.get(target)
        if new is None:
            old["state"] = "NON_VERIFIEE"
            old["invalidations"] = [*old.get("invalidations", []), {
                "at": now(), "analysis_id": analysis_id, "reason": "DESTINATION_REMOVED",
            }]
            changed = True
        elif not _destination_same_content(old, new):
            old["previous_proposal_sha256"] = old.get("proposal_sha256")
            old["proposal_sha256"] = new.get("proposal_sha256")
            old["content_sha256"] = new.get("content_sha256")
            old["state"] = "NON_VERIFIEE"
            old["invalidations"] = [*old.get("invalidations", []), {
                "at": now(), "analysis_id": analysis_id, "reason": "DESTINATION_CHANGED",
            }]
            changed = True
        else:
            old["state"] = new.get("state", old.get("state", "NON_VERIFIEE"))
            old["receipt"] = new.get("receipt", old.get("receipt"))
        merged.append(old)
    known = {str(row["to"]) for row in previous}
    for new in current:
        if new["to"] in known:
            continue
        merged.append({**copy.deepcopy(new), "state": "NON_VERIFIEE", "invalidations": [{
            "at": now(), "analysis_id": analysis_id, "reason": "DESTINATION_ADDED",
        }]})
        changed = True
    item["destinations"] = merged
    decision = item.get("decision")
    if changed and isinstance(decision, dict) and decision.get("state") == "PROPOSE" \
            and not item.get("invalidations"):
        item["invalidations"] = [{
            "at": now(), "analysis_id": analysis_id,
            "differences": [{"field": "destinations", "before": "PROPOSE",
                             "after": "NON_VERIFIEE"}],
        }]
    if changed:
        _history(dossier, "destination-perimee", item=item["id"], analysis_id=analysis_id,
                 destinations=copy.deepcopy(merged), by="analysis")


def _inherited_joined(project: Path, repository: str,
                      moves: dict[str, str]) -> dict[str, dict[str, Any]]:
    """The joined files each document still depended on in its last closed dossier: a new line
    for the same document, opened for another reason, does not forget them."""
    closed = [row for row in list_dossiers(project, repository=repository) if row.get("closed")]
    closed.sort(key=lambda row: (str(row["closed"].get("at", "")), row["id"]))
    found: dict[str, dict[str, Any]] = {}
    for dossier in closed:
        for item in dossier["items"]:
            if isinstance(item.get("decision"), dict):
                found[item["target"]] = item["decision"]["context"].get("joined") or {}
    return {**found, **{new: found[old] for old, new in moves.items()
                        if old in found and new not in found}}


def _carried_items(project: Path, repository: str, after: State,
                   rules: list[dict[str, Any]], versions: dict[str, Any],
                   analysis_id: str,
                   moves: dict[str, str] | None = None,
                   missing: dict[str, str] | None = None) -> list[dict[str, Any]]:
    from clawfedora import change_publications

    carried: list[dict[str, Any]] = []
    closed = [row for row in list_dossiers(project, repository=repository) if row.get("closed")]
    closed.sort(key=lambda row: (str(row["closed"].get("at", "")), row["id"]))
    past = _closed_before(_load_state(project), closed) or []
    for dossier in closed:
        if dossier["id"] in past:  # its readings are older than this copy: they stay so here
            change_publications.unsettle({**dossier, "closed": None}, CARRIED)
    latest: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    places: dict[tuple[str, str], str] = {}
    for dossier in closed:
        for item in dossier["items"]:
            for link in (item.get("carried_from"), item.get("reserve_from")):
                if not link:
                    continue
                origin_key = (link["dossier"], link["item"])
                old = places.get(origin_key, item["target"])
                if old != item["target"]:
                    latest.pop(old, None)  # its document moved here: the old path has no line left
                places[origin_key] = item["target"]
            places[(dossier["id"], item["id"])] = item["target"]
        for item in dossier["items"]:
            if isinstance(item.get("decision"), dict) and not _unlocated_only(item):
                latest[item["target"]] = (dossier, item)
    # A gap nobody verified is recalled where its document is now, whatever was decided since.
    gaps: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for origin, gap in _reserve_rows(closed):
        found = [item["target"] for row in closed for item in row["items"]
                 if _covers(item, origin, gap)]
        gaps[found[-1]] = (origin, gap)  # at least its own line
    for target, (dossier, previous) in latest.items():
        decision = copy.deepcopy(previous["decision"])
        recalled = gaps.get(target)
        reasons = copy.deepcopy(previous["reasons"])
        if recalled is not None and recalled[1]["target"] == target:
            reasons = _merge_reasons(recalled[1]["reasons"], reasons)
        moved_to = (moves or {}).get(target) if recalled is not None else None
        if moved_to is not None and moved_to not in latest:
            # An open gap follows its document: at the old path, nobody could verify it any more.
            reasons = [{**reason, "source": moved_to} if reason.get("source") == target
                       else reason for reason in reasons]
            decision["context"] = _move_context(decision.get("context", {}), target, moved_to)
            target = moved_to
        else:
            moved_to = None
        _refresh_rules(reasons, rules)
        joined = decision.get("context", {}).get("joined") or {}
        observed = _with_joined(_build_context(target, reasons, after, rules, versions),
                                follow_joined(joined, after, missing or {}, {}, target))
        differences_found = compare_context(decision.get("context", {}), observed) \
            + joined_differences(joined, after, missing or {})
        state = decision["state"]
        link = {} if recalled is None else {"reserve_from": {
            "dossier": recalled[0]["id"], "item": recalled[1]["id"],
            "changed": bool(differences_found or moved_to)}}
        accepted = state == "ACCEPTE_NON_VERIFIE" \
            or previous["id"] in dossier["closed"].get("reserves", [])
        if accepted and not link:
            continue  # lifted since, or recalled where its document moved
        if accepted or link and not differences_found and state != "DIFFERENCE_VOULUE":
            carried.append({
                "id": _next_item_id(carried), "target": target,
                "reasons": reasons, "decision": None,
                "observed_context": observed, "invalidations": [], "destinations": [],
                "availability": previous.get("availability", "NON_VERIFIABLE"),
                "queue": previous.get("queue", "NOW"), **link,
            })
        elif differences_found:
            carried.append({
                "id": _next_item_id(carried), "target": target,
                "reasons": reasons,
                "decision": copy.deepcopy(decision), "observed_context": observed,
                "invalidations": [{"at": now(), "analysis_id": analysis_id,
                                   "differences": differences_found}],
                "destinations": copy.deepcopy(previous.get("destinations", [])),
                "availability": previous.get("availability", "A_EXAMINER"),
                "queue": previous.get("queue", "NOW"),
                "carried_from": {"dossier": dossier["id"], "item": previous["id"]}, **link,
            })
        elif state == "DIFFERENCE_VOULUE":
            carried.append({
                "id": _next_item_id(carried), "target": target,
                "reasons": reasons,
                "decision": copy.deepcopy(decision), "observed_context": observed,
                "invalidations": [], "destinations": copy.deepcopy(previous.get("destinations", [])),
                "availability": previous.get("availability", "A_EXAMINER"),
                "queue": previous.get("queue", "NOW"),
                "carried_from": {"dossier": dossier["id"], "item": previous["id"]}, **link,
            })
    return carried


def _store_snapshot(project: Path, analysis_id: str, after: State,
                    missing: dict[str, str] | None) -> str:
    root = getattr(after, "root", None)
    if not isinstance(root, Path):
        raise ChangeError("un instantané de livraison exige un dossier source")
    relative = (SNAPSHOTS / analysis_id).as_posix()
    destination = project / relative
    manifest_path = destination / "manifest.json"
    files = destination / "files"
    if manifest_path.exists():
        manifest = _read(manifest_path)
        actual = _content_digest(_folder_state(files))
        if manifest.get("analysis_id") != analysis_id or manifest.get("digest") != actual:
            raise ChangeError("instantané de livraison existant divergent")
        return (Path(relative) / "files").as_posix()
    snapshot_root = project / SNAPSHOTS
    if snapshot_root.is_symlink():
        raise ChangeError("dossier d'instantanés lié refusé")
    snapshot_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix=".change-snapshot-", dir=snapshot_root) as staging:
        staged = Path(staging) / "snapshot"
        shutil.copytree(root, staged / "files")
        digest = _content_digest(_folder_state(staged / "files"))
        if digest != _content_digest(after):
            raise ChangeError("copie de livraison différente du contenu analysé")
        _write(staged / "manifest.json", {
            "schema": 1, "analysis_id": analysis_id, "digest": digest,
            "created_at": now(), "portable": True,
            "excluded_files": [{"path": path, "reason": reason}
                               for path, reason in sorted((missing or {}).items())],
        })
        if destination.exists():
            raise ChangeError("instantané de livraison déjà présent")
        staged.rename(destination)
    return (Path(relative) / "files").as_posix()


def analyse_states(project: Path, repository: str, base: dict[str, Any], target: dict[str, Any],
                   before: State, after: State, *, opened_by: str = "demande",
                   title: str | None = None, level: str | None = None,
                   rules: list[dict[str, Any]] | None = None,
                   history: dict[str, Any] | None = None, missing: dict[str, str] | None = None,
                   uncommitted: int | None = None,
                   unlocated: list[dict[str, Any]] | None = None,
                   document_hashes: dict[str, str] | None = None,
                   recalculate: bool = False,
                   destination_updates: dict[str, list[dict[str, Any]]] | None = None,
                   origin: Callable[[dict[str, Any]], State] | None = None,
                   answers: dict[str, Any] | None = None) -> dict[str, Any]:
    from clawfedora import change_publications

    repository = source_connectors._safe_repo(repository)
    base = _reference(base, label="base")
    target = _reference(target, label="cible")
    if opened_by not in ORIGINS:
        raise ChangeError("origine d'analyse invalide")
    if uncommitted is not None and (type(uncommitted) is not int or uncommitted < 0):
        raise ChangeError("nombre de modifications non commitées invalide")
    rules, rules_digest = _documentary_inputs(project, rules)
    destination_digest = (_digest(destination_updates)
                          if destination_updates is not None else None)
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        if answers is not None and row.get("pending") != answers:
            # Another look ended it, or prepared a newer one: that one is not lost for this one.
            return {"status": "NO_PENDING", "repository": repository}
        base_digest, target_digest = _content_digest(before), _content_digest(after)
        snapshot = None
        if "delivery" in target and "snapshot" not in target:
            preliminary = _digest({
                "base": base, "target": target, "base_content": base_digest,
                "target_content": target_digest, "rules": rules_digest, "engine": 3,
                "recalculate": recalculate,
                "destinations": destination_digest,
            })
            snapshot = _store_snapshot(project, preliminary, after, missing)
            target = {**target, "snapshot": snapshot}
        analysis_id = _digest({
            "base": base, "target": target, "base_content": base_digest,
            "target_content": target_digest, "rules": rules_digest, "engine": 3,
            "recalculate": recalculate,
            "destinations": destination_digest,
        })
        last = row.get("last_analysis")
        if not recalculate and isinstance(last, dict) and last.get("analysis_id") == analysis_id:
            if row.get("pending") or row.get("last_error") or state.get("project_error"):
                row["pending"] = None
                row["last_error"] = None
                _delivery_answered(project, state, target)
                _write(project / STATE, state)
                return {"status": "DUPLICATE_RECOVERED", "dossier_id": last.get("dossier_id"),
                        "analysis_id": analysis_id}
            return {"status": "DUPLICATE", "dossier_id": last.get("dossier_id"),
                    "analysis_id": analysis_id}
        recovered = _recover_analysis(
            project, state, repository, analysis_id, recalculate=recalculate
        )
        if recovered is not None:
            return recovered
        # Another delivery is not the last one again: its files without a place are not in this
        # content, and only its own analysis says what they are.
        if not recalculate and isinstance(last, dict) and all((
                target.get("delivery") in (None, (last.get("target") or {}).get("delivery")),
                last.get("target_content_sha256") == target_digest,
                last.get("rules_sha256") == rules_digest,
                last.get("base_content_sha256") == base_digest
                or last.get("target_content_sha256") == base_digest,
        )):
            record = _analysis_record(
                analysis_id, base, target, base_digest, target_digest, rules_digest,
                {"duplicate": True}, bool(last.get("complete")), [])
            record["rules"] = last.get("rules")
            return _complete_reference(project, state, repository, record,
                                       last.get("dossier_id"))
        report = document_impact.analyse(
            after, before=before, rules=rules, history=history, missing=missing
        )
        # From here on, "rules" also holds the repository's own contract, as the engine read it.
        applied, _summary = document_impact.load_rules(after, rules)
        groups = _impact_groups(report)
        _supplement_groups(groups, before, after)
        for path, group in groups.items():
            if group.get("document_sha256") and document_hashes is not None:
                document_hashes.setdefault(path, group["document_sha256"])
        for delivery in unlocated or []:
            path = str(delivery["path"])
            groups[path] = {
                "reasons": [{
                    "kind": "NOT_CHECKED", "source": path, "code": UNLOCATED,
                    "reason": "fichier livré sans emplacement connu dans le dépôt : "
                              "emplacement à préciser",
                    "weight": "NOT_CHECKED", "lines": [],
                }],
                "queue": "NOW", "document_state": "NOT_CHECKED",
                "document_sha256": delivery.get("sha256"),
            }
        coverage = _coverage(report, uncommitted=uncommitted, unlocated=unlocated)
        actual_changes = _change_rows(before, after)
        minor = _minor_change(before, after)
        open_rows = list_dossiers(project, repository=repository, include_closed=False)
        if len(open_rows) > 1:
            raise ChangeError("plusieurs dossiers ouverts pour le même projet et le même dépôt")
        certain = {move["from"]: str(move["to"]) for move in report.get("moves", [])
                   if move.get("certainty") == "CERTAIN" and move.get("to")}
        carried = [] if open_rows else _carried_items(
            project, repository, after, applied, _version_values(after, applied), analysis_id,
            certain, missing,
        )
        if open_rows and origin is not None and isinstance(last, dict):
            known = last.get("rules") or {}
            changed_rules = {rule["id"] for rule in applied if known.get(rule["id"]) != _digest(rule)}
            if changed_rules:
                try:
                    start = origin(open_rows[0]["source"]["base"])
                    _add_rule_groups(groups, document_impact.analyse(
                        after, before=start, rules=rules, missing=missing), changed_rules)
                except (OSError, ValueError) as exc:
                    coverage["limitations"].append(
                        "règle modifiée appliquée au dernier écart seulement, départ du dossier "
                        "non relu : " + _error_text(project, exc))
        committed = change_publications.committed(project, repository, target,
                                                  row.get("remote"))
        returned = change_publications.own_returns(open_rows[0], committed, after) \
            if open_rows else set()
        quieted = change_publications.quiet(groups, returned) if returned else []
        # A known gap that has not moved is only recalled: alone, it opens no dossier.
        moved = any(row["invalidations"] or (row.get("reserve_from") or {}).get("changed")
                    for row in carried)
        if not open_rows and not groups and not moved and not minor:
            record = _analysis_record(analysis_id, base, target, base_digest, target_digest,
                                      rules_digest, report, coverage["analysis_complete"],
                                      applied)
            row["last_analysis"] = _last_from_record(record, None)
            row["pending"] = None
            row["last_error"] = None
            if recalculate:
                row["context_stale"] = False
            _delivery_answered(project, state, target)
            _write(project / STATE, state)
            return {"status": "UNCHANGED", "analysis_id": analysis_id,
                    "coverage": coverage}

        def write_up(opened: dict[str, Any] | None, groups: dict[str, dict[str, Any]],
                     coverage: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
            if opened is not None:
                dossier = opened
                previous_target = copy.deepcopy(dossier["source"]["target"])
                dossier["source"]["target"] = copy.deepcopy(target)
            else:
                dossier = _new_dossier(
                    project, repository, base, target, opened_by,
                    title or "Changement analysé localement",
                    level or ("mineur" if minor and not groups else "normal"), analysis_id,
                )
                previous_target = copy.deepcopy(base)
            dossier["changes"] = _merge_changes(dossier.get("changes", []), actual_changes)
            dossier["coverage"] = coverage
            _reconcile_items(
                dossier, groups, after, applied, _version_values(after, applied), analysis_id,
                report, document_hashes, carried, missing, committed,
                _inherited_joined(project, repository, certain),
            )
            if quieted:
                _history(dossier, "retour-de-publication", by="analysis", analysis_id=analysis_id,
                         documents=sorted(returned), clues_not_reopened=quieted[:MAX_GROUPED],
                         clues_count=len(quieted))
            if destination_updates is not None:
                for item in dossier["items"]:
                    _reconcile_destinations(dossier, item, destination_updates, analysis_id)
            if level is not None:
                if level not in LEVELS:
                    raise ChangeError("niveau de changement invalide")
                dossier["level"] = level
            record = _analysis_record(analysis_id, base, target, base_digest, target_digest,
                                      rules_digest, report, coverage["analysis_complete"],
                                      applied)
            dossier.setdefault("analyses", []).append(record)
            _history(dossier, "analyser", previous=previous_target, analysis_id=analysis_id,
                     complete=coverage["analysis_complete"], by="analysis")
            if minor and not dossier["items"] and not open_rows:
                dossier["level"] = "mineur"
                dossier["closed"] = {
                    "state": "CLOS", "at": now(), "by": "analysis",
                    "note": "Correction mineure : aucune conséquence repérée",
                    "counts": {}, "reserves": [], "not_read": len(coverage["not_read"]),
                    "exception": False,
                }
                _history(dossier, "clore", previous=None, state="CLOS",
                         note=dossier["closed"]["note"], by="analysis")
            return dossier, record

        stored = open_rows[0]["items"] if open_rows else carried
        firm_groups, left = _without_subjects(groups, stored)
        said = coverage
        coverage = copy.deepcopy(said)
        dossier, record = write_up(open_rows[0] if open_rows else None, groups, coverage)
        if left and _too_large(dossier):
            # The comparisons by subject only take the room left: once more, without them.
            coverage = said
            coverage["limitations"].append(
                f"{left} motif(s) au sujet proche non ajouté(s) : dossier trop volumineux")
            dossier, record = write_up(load_dossier(project, open_rows[0]["id"])
                                       if open_rows else None, firm_groups, coverage)
        validate_dossier(dossier, project_id=project.name)
        if open_rows:
            _write(dossier_path(project, dossier["id"]), dossier)
        else:
            _save_new_dossier(project, dossier)
        row["last_analysis"] = _last_from_record(record, dossier["id"])
        row["pending"] = None
        row["last_error"] = None
        if recalculate:
            row["context_stale"] = False
        _delivery_answered(project, state, target)
        row["remote"] = {**_remote(row), "local_analysis": now(), "notion": "NOT_CHECKED"}
        _write(project / STATE, state)
        return {
            "status": "ANALYSED", "dossier_id": dossier["id"], "analysis_id": analysis_id,
            "items": len(dossier["items"]), "coverage": coverage,
            "closure": _project_closure(project, dossier, state),
        }


def _latest_reference(project: Path, repository: str) -> dict[str, str]:
    _initial_dir, initial = github_refresh._initial(project, repository)
    current = next((row for row in github_refresh.inspect(project)
                    if row["repository"] == repository), None)
    return {"commit": str(current["current_commit"] if current else initial)}


def _current_reference(project: Path, repository: str, last: Any) -> dict[str, Any]:
    """Newest known state. A delivery analysed on this same commit is newer than the commit."""
    latest = _latest_reference(project, repository)
    target = last.get("target") if isinstance(last, dict) else None
    if isinstance(target, dict) and "snapshot" in target \
            and _reference_commit(target) == latest["commit"]:
        with contextlib.suppress(OSError, ValueError):
            _snapshot_for_ref(project, repository, target)
            return copy.deepcopy(target)
    return latest


def _analysis_base(project: Path, repository: str, row: dict[str, Any]) -> dict[str, Any]:
    """Where the next analysis starts: never after a change that no analysis has seen."""
    if isinstance(row.get("last_analysis"), dict):
        return copy.deepcopy(dict(row["last_analysis"]["target"]))
    if isinstance(row.get("pending"), dict):
        return copy.deepcopy(dict(row["pending"]["base"]))
    known = (row.get("baseline") or {}).get("known")
    return {"commit": known} if known else _latest_reference(project, repository)


def _snapshot_for_ref(project: Path, repository: str, reference: dict[str, Any]) -> FolderState:
    if "commit" in reference:
        commit = source_connectors._safe_sha(str(reference["commit"]))
        initial_dir, initial = github_refresh._initial(project, repository)
        if commit == initial:
            return _folder_state(initial_dir)
        root, _hashes = github_refresh._snapshot(project, repository, commit)
        return _folder_state(root)
    if "snapshot" in reference:
        root = project / _relative(reference["snapshot"], label="instantané")
        manifest = _read(root.parent / "manifest.json")
        state = _folder_state(root)
        if manifest.get("digest") != _content_digest(state):
            raise ChangeError("instantané local modifié depuis son analyse")
        return state
    raise ChangeError("référence sans instantané local exploitable")


def _missing(root: Path) -> dict[str, str]:
    provenance = root / ".source-provenance.json"
    manifest = root.parent / "manifest.json"
    path = provenance if provenance.is_file() else manifest
    if not path.is_file():
        return {}
    value = read_json(path)
    source = value.get("source")
    if not isinstance(source, dict):
        source = value
    rows = source.get("excluded_files", [])
    if not isinstance(rows, list):
        return {}
    return {str(row["path"]): str(row.get("reason", "exclu de la copie"))
            for row in rows if isinstance(row, dict) and "path" in row}


def prepare_reference(project: Path, repository: str, target: dict[str, Any], *,
                      base: dict[str, Any] | None = None,
                      opened_by: str = "actualisation",
                      uncommitted: int | None = None) -> dict[str, Any]:
    repository = source_connectors._safe_repo(repository)
    target = _reference(target, label="cible")
    if opened_by not in ORIGINS:
        raise ChangeError("origine de référence invalide")
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        _rules, rules_digest = _documentary_inputs(project, None)
        last = row.get("last_analysis")
        if base is None:
            base = _analysis_base(project, repository, row)
        base = _reference(base, label="base")
        same_reference = isinstance(last, dict) and _same_commit_reference(
            last.get("target", {}), target,
        )
        same_base = isinstance(last, dict) and (
            _same_commit_reference(last.get("base", {}), base)
            or _same_commit_reference(last.get("target", {}), base)
        )
        if row.get("last_error") and same_reference and isinstance(last, dict) \
                and last.get("rules_sha256") == rules_digest \
                and _same_commit_reference(last.get("target", {}), base):
            base = copy.deepcopy(last["base"])
            same_base = True
        existing = row.get("pending")
        if isinstance(existing, dict) and existing.get("kind") == "delivery":
            return {"status": "PENDING", "pending": existing}  # first: this commit is known
        if isinstance(existing, dict) and existing.get("kind") == "reference" \
                and existing.get("base") == base and existing.get("target") == target \
                and existing.get("opened_by") == opened_by \
                and existing.get("rules_sha256") == rules_digest \
                and existing.get("uncommitted") == uncommitted:
            return {"status": "PENDING", "pending": existing}
        if same_reference and same_base and not existing and isinstance(last, dict) \
                and last.get("rules_sha256") == rules_digest and not row.get("last_error"):
            return {"status": "DUPLICATE", "target": target}
        pending = {
            "kind": "reference", "base": base, "target": target, "opened_by": opened_by,
            "created_at": now(), "rules_sha256": rules_digest,
            **({"uncommitted": uncommitted} if uncommitted is not None else {}),
        }
        row["pending"] = pending
        row["last_error"] = None
        if not same_reference:
            row["remote"] = {**_remote(row), "github": {
                "at": now(), "commit": target.get("commit"), "state": "LOCAL_SNAPSHOT_KNOWN",
            }}
        _write(project / STATE, state)
        return {"status": "PREPARED", "pending": pending}


def _error_text(project: Path, error: BaseException) -> str:
    text = str(error) or type(error).__name__
    text = text.replace(str(project), "<projet>")
    text = text.replace(tempfile.gettempdir(), "<temp>")
    return text[:1000]


def _record_error(project: Path, repository: str, reason: str) -> None:
    reason = reason.replace(str(project), "<projet>").replace(tempfile.gettempdir(), "<temp>")
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        pending = row.get("pending")
        row["last_error"] = {
            "at": now(), "reason": reason[:1000],
            "target": copy.deepcopy(pending.get("target")) if isinstance(pending, dict) else None,
        }
        _write(project / STATE, state)


def _full_dossier(error: Any) -> str | None:
    """The dossier an error is about, when it says exactly that this one was full, or unreadable."""
    found = FULL_ERROR.fullmatch(str(error.get("reason", ""))) \
        if isinstance(error, dict) and error.get("scope") is None else None
    return found[1] or found[2] if found else None


def _record_project_error(project: Path, reason: str, *, scope: str | None = None,
                          restore: str | None = None) -> None:
    with _lock(project, create=True):
        state = _load_state(project)
        if restore is not None:
            _announce_restore(state, restore)
        causes, unread = _causes(state)
        new: dict[str, Any] = {  # its own number: two may have the same words and the same time
            "at": now(), "scope": scope, "occurrence": uuid.uuid4().hex,
            "reason": reason.replace(str(project), "<projet>").replace(
                tempfile.gettempdir(), "<temp>"
            )[:1000],
        }
        # The same cause is said once, where it is, as it was last met: no check made before removes
        # it. Another one never takes its place: it comes before, or shares the place of another
        # independent one when none is left. What nobody can read takes one of these places. A
        # delivery and a restore keep their own: it is how they are done again.
        known = next((row for row in causes if _cause(row) == _cause(new)), None)
        free = [row for row in causes if _cause(row) not in OWN_PLACE]
        shared = None
        if known is not None:
            causes = [new if row is known else row for row in causes]
        elif _cause(new) not in OWN_PLACE and len(free) >= MAX_CAUSES - (unread is not None):
            shared = next((row for row in free if _cause(row) == TOO_MANY), free[0])
        if known is None:
            causes = [new if shared is None else _sharing(new, shared),
                      *(row for row in causes if row is not shared)]
        _keep_causes(state, causes, unread)
        _write(project / STATE, state)


def _sharing(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """Two causes in one place. Nothing says any more when each is repaired: it never leaves here."""
    said = str(old["reason"]).removeprefix(TOO_MANY)
    text = TOO_MANY + (said if new["reason"] in said else f"{new['reason']} ; {said}")
    return {**new, "reason": text if len(text) <= 1000 else text[:998] + " …"}


def _clear_delivery_error(state: dict[str, Any]) -> None:
    causes, unread = _causes(state)
    _keep_causes(state, [row for row in causes if row.get("scope") != "delivery"], unread)


def _delivery_answered(project: Path, state: dict[str, Any], target: dict[str, Any]) -> None:
    """An analysis answers for the delivery it has read, if that one is still on disk. A commit, a
    context made again or an older delivery say nothing of the one that was refused."""
    if _delivery_error(state) and target.get("delivery") is not None \
            and target["delivery"] == _delivered(project):
        _clear_delivery_error(state)


def _package_records(package: dict[str, Any]) -> list[dict[str, Any]]:
    if package.get("schema_version") != "1.0.0":
        raise ChangeError("version du manifeste de livraison non comprise")
    records = package.get("files")
    if not isinstance(records, list):
        raise ChangeError("inventaire de livraison invalide")
    seen: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            raise ChangeError("fichier livré invalide")
        path = _relative(record.get("path"), label="fichier livré")
        if path in seen:
            raise ChangeError(f"fichier livré répété: {path}")
        seen.add(path)
        if not isinstance(record.get("sha256"), str) or not HEX64.fullmatch(record["sha256"]):
            raise ChangeError("empreinte de fichier livré invalide")
        if type(record.get("size")) is not int or record["size"] < 0:
            raise ChangeError("taille de fichier livré invalide")
    aggregate = package.get("aggregate_sha256")
    if not isinstance(aggregate, str) or not HEX64.fullmatch(aggregate):
        raise ChangeError("empreinte aggregate_sha256 de livraison invalide")
    if aggregate_records(records) != aggregate:
        raise ChangeError("empreinte aggregate_sha256 divergente de l'inventaire")
    return records


def _delivery_after(
    project: Path, repository: str, pending: dict[str, Any], root: Path,
) -> tuple[FolderState, list[dict[str, Any]], dict[str, str], dict[str, str]]:
    """The files of the delivery that was prepared, on the commit it was prepared on. Nothing else
    is ever read in its name: an analysis is the proof of what its reference says."""
    prepared = pending["target"]
    current = _snapshot_for_ref(project, repository, {"commit": prepared["repository_commit"]})
    missing = _missing(current.root)
    assert_no_symlinks(current.root, label="base de livraison")
    shutil.copytree(current.root, root, dirs_exist_ok=True)
    _rules, mapping, _raw = _private_map(project)
    package_relative = _relative(pending["package_manifest"], label="manifeste de livraison")
    package = read_json(project / package_relative)
    records = _package_records(package)
    if package["aggregate_sha256"] != prepared["delivery"]:
        raise ChangeError("la livraison sur le disque n'est plus celle qui a été préparée : "
                          "remettre ses fichiers, ou faire valider la nouvelle livraison")
    unlocated: list[dict[str, Any]] = []
    hashes: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ChangeError("fichier livré invalide")
        package_path = _relative(record.get("path"), label="fichier livré")
        expected = record.get("sha256")
        if not isinstance(expected, str) or not HEX64.fullmatch(expected):
            raise ChangeError("empreinte de fichier livré invalide")
        source = project / package_path
        if source.is_symlink() or not source.is_file():
            raise ChangeError(f"fichier livré absent ou lié: {package_path}")
        raw = source.read_bytes()  # once: what is checked is what is analysed
        if hashlib.sha256(raw).hexdigest() != expected or len(raw) != record["size"]:
            raise ChangeError(f"fichier livré modifié depuis le paquet: {package_path}")
        destination = mapping.get(package_path)
        if destination is None:
            unlocated.append({"path": package_path, "sha256": expected,
                              "reason": "emplacement à préciser"})
            hashes[package_path] = expected
            continue
        target = root / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        target.write_bytes(raw)
    return _folder_state(root), unlocated, hashes, missing


def process_pending(project: Path, repository: str, *, raise_errors: bool = False) -> dict[str, Any]:
    repository = source_connectors._safe_repo(repository)
    try:
        with _lock(project, create=True):
            state = _load_state(project)
            row = _repo_state(state, repository)
            pending = copy.deepcopy(row.get("pending"))
        if not isinstance(pending, dict):
            return {"status": "NO_PENDING", "repository": repository}
        if pending.get("kind") == "delivery" and read_json(
                project / "project.json").get("status") != "COMPLETE":
            return {"status": "NOT_VALIDATED", "repository": repository,
                    "reason": "livraison non validée : aucune analyse"}
        base = _reference(pending["base"], label="base")
        target = _reference(pending["target"], label="cible")
        before = _snapshot_for_ref(project, repository, base)

        def origin(reference: dict[str, Any]) -> State:
            return _snapshot_for_ref(project, repository, reference)

        if pending.get("kind") == "delivery":
            with tempfile.TemporaryDirectory(prefix="clawfedora-delivery-") as temporary:
                after, unlocated, hashes, missing = _delivery_after(
                    project, repository, pending, Path(temporary) / "files"
                )
                result = analyse_states(
                    project, repository, base, target, before, after,
                    opened_by=str(pending.get("opened_by", "livraison")),
                    title="Livraison validée", missing=missing,
                    uncommitted=pending.get("uncommitted"), unlocated=unlocated,
                    document_hashes=hashes, recalculate=bool(pending.get("recalculate")),
                    destination_updates=pending.get("destination_updates"), origin=origin,
                    answers=pending,
                )
        else:
            after = _snapshot_for_ref(project, repository, target)
            result = analyse_states(
                project, repository, base, target, before, after,
                opened_by=str(pending.get("opened_by", "actualisation")),
                title="Actualisation de référence", missing=_missing(Path(after.root)),
                uncommitted=pending.get("uncommitted"),
                recalculate=bool(pending.get("recalculate")),
                destination_updates=pending.get("destination_updates"), origin=origin,
                answers=pending,
            )
        return result
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = _error_text(project, exc)
        try:
            _record_error(project, repository, reason)
        except (OSError, ValueError) as state_exc:
            reason += f" ; état d'erreur non enregistré: {state_exc}"
        if raise_errors:
            raise
        return {"status": "ERROR", "repository": repository, "reason": reason[:1200]}


def _known_delivery(project: Path, row: dict[str, Any], package: dict[str, Any]) -> bool:
    """Whether a person already approved this very delivery. A refusal, a good manifest or the
    status of the project say nothing of it. It is the one that waits, or the last one analysed;
    or else its files are those sealed by both audits, which the final approval demanded, and
    which nothing can write again once the project is complete."""
    if package["aggregate_sha256"] in {
            ((row.get(name) or {}).get("target") or {}).get("delivery")
            for name in ("pending", "last_analysis")}:
        return True
    if read_json(project / "project.json").get("status") != "COMPLETE":
        return False
    files = {record["path"]: record["sha256"] for record in package["files"]}
    for kind in ("validation", "review"):
        path = project / "evidence" / f"{kind}_report.json"
        report = read_json(path) if path.is_file() else {}
        sealed = report.get("sealed_inventory")
        if report.get("verdict") != "PASS" or not isinstance(sealed, dict) or files != {
                name: digest for name, digest in sealed.items()
                if name.startswith("deliverables/")}:
            return False
    return True


def prepare_delivery(repo_root: Path | None, project: Path, *,
                     resumed: bool = False) -> dict[str, Any]:
    """Called by the final approval of a person; ``resumed``, by a look where nobody approves."""
    repositories = _repositories(project)
    if len(repositories) != 1:
        raise ChangeError("la livraison exige un unique dépôt GitHub lié sans ambiguïté")
    repository = next(iter(repositories))
    with _lock(project, create=True):  # read there: no refusal written meanwhile is removed
        if repo_root is None:
            package_path = project / "deliverables/package_manifest.json"
        else:
            from clawfedora import project_engine
            package_path = project_engine._artifact(repo_root, project, "package_manifest")
        if not package_path.is_file():
            raise ChangeError("manifeste de livraison absent : deliverables/package_manifest.json")
        package = read_json(package_path)
        _package_records(package)
        aggregate = package["aggregate_sha256"]
        state = _load_state(project)
        row = _repo_state(state, repository)
        if resumed and not _known_delivery(project, row, package):
            raise ChangeError(NOT_APPROVED)
        _rules, rules_digest = _documentary_inputs(project, None)
        last = row.get("last_analysis")
        latest = _latest_reference(project, repository)
        target = {"delivery": aggregate, "repository_commit": latest["commit"]}
        base = _reference(_analysis_base(project, repository, row), label="base")
        if isinstance(last, dict) and (row.get("last_error") or state.get("project_error")) \
                and last.get("target", {}).get("delivery") == aggregate \
                and (last.get("target", {}).get("commit")
                     or last.get("target", {}).get("repository_commit")) == latest["commit"] \
                and last.get("rules_sha256") == rules_digest:
            base = _reference(last["base"], label="base")
        existing = row.get("pending")
        if isinstance(existing, dict) and existing.get("kind") == "delivery" \
                and existing.get("base") == base and existing.get("target") == target \
                and existing.get("rules_sha256") == rules_digest \
                and existing.get("package_manifest") == package_path.relative_to(project).as_posix():
            return {"status": "PENDING", "pending": existing}
        if isinstance(last, dict) and last.get("target", {}).get("delivery") == aggregate \
                and (last.get("target", {}).get("commit")
                     or last.get("target", {}).get("repository_commit")) == latest["commit"] \
                and last.get("rules_sha256") == rules_digest and not existing \
                and not row.get("last_error") and state.get("project_error") is None:
            return {"status": "DUPLICATE", "target": target}
        pending = {
            "kind": "delivery", "base": base, "target": target,
            "opened_by": "livraison", "created_at": now(), "rules_sha256": rules_digest,
            "package_manifest": package_path.relative_to(project).as_posix(),
        }
        row["pending"] = pending
        row["last_error"] = None
        _clear_delivery_error(state)  # the only one this delivery answers
        _write(project / STATE, state)
        return {"status": "PREPARED", "pending": pending}


def prepare_delivery_safely(repo_root: Path | None, project: Path, *,
                            resumed: bool = False) -> dict[str, Any]:
    try:
        if not _repositories(project):
            return {"status": "NOT_APPLICABLE", "reason": "aucun dépôt GitHub lié à ce projet"}
        return prepare_delivery(repo_root, project, resumed=resumed)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = _error_text(project, exc)
        with contextlib.suppress(OSError, ValueError):
            _record_project_error(project, reason, scope="delivery")
            repositories = _repositories(project)
            if len(repositories) == 1:
                _record_error(project, next(iter(repositories)), reason)
        return {"status": "ERROR", "reason": reason[:1000]}


def _replace_delivery(project: Path, state: dict[str, Any], repository: str,
                      repo_root: Path | None) -> None:
    """A delivery refused after the one that waits is prepared again, and takes its place, if a
    person approved that very one. Any other files leave the one that waits where it is."""
    pending = _repo_state(state, repository).get("pending") or {}
    if pending.get("kind") == "delivery" and _delivery_error(state):
        prepare_delivery_safely(repo_root, project, resumed=True)


def process_delivery_safely(repo_root: Path | None, project: Path) -> dict[str, Any]:
    from clawfedora import change_missions

    try:
        if _is_mission(project):
            return {"status": "MISSION", "mission": change_missions.follow(project, repo_root)}
        repositories = _repositories(project)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = _error_text(project, exc)
        with contextlib.suppress(OSError, ValueError):
            _record_project_error(project, reason, scope="delivery")
        return {"status": "DELIVERY_ANALYSIS", "results": [
            {"status": "ERROR", "reason": reason},
        ]}
    results = [process_pending(project, repository) for repository in repositories]
    return {"status": "DELIVERY_ANALYSIS", "results": results}


def _initialize(project: Path) -> None:
    with _lock(project, create=True):
        state = _load_state(project)
        changed = False
        for repository, (directory, commit) in _repositories(project).items():
            if repository in state["repositories"]:
                continue
            provenance = read_json(directory / ".source-provenance.json")
            state["repositories"][repository] = {
                "last_analysis": None, "pending": None, "last_error": None,
                "baseline": {"commit": commit, "past": "NEVER_CHECKED_BEFORE_G11_2",
                             "known": _known_commit(project, repository, commit)},
                "remote": {"github": {
                    "at": provenance.get("captured_at"), "commit": commit,
                    "state": "INITIAL_SNAPSHOT_ONLY",
                }, "notion": "NOT_CHECKED"},
            }
            changed = True
        if changed:
            _write(project / STATE, state)


def _cancel_unvalidated(project: Path, repository: str) -> bool:
    if read_json(project / "project.json").get("status") == "COMPLETE":
        return False
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        pending = row.get("pending")
        if not isinstance(pending, dict) or pending.get("kind") != "delivery":
            return False
        row["pending"] = None
        row["last_error"] = None
        _clear_delivery_error(state)
        _write(project / STATE, state)
        return True


def prepare_context_recalculation(project: Path, repository: str) -> dict[str, Any]:
    repository = source_connectors._safe_repo(repository)
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        open_rows = list_dossiers(project, repository=repository, include_closed=False)
        if not open_rows:
            row["context_stale"] = False
            _write(project / STATE, state)
            return {"status": "NOT_NEEDED", "repository": repository}
        waiting = row.get("pending")
        if isinstance(waiting, dict) and waiting.get("kind") == "delivery":
            return {"status": "PENDING", "repository": repository, "pending": waiting}
        last = row.get("last_analysis")
        target = _current_reference(project, repository, last)
        base = (last or {}).get("base") or open_rows[0]["source"]["base"]
        try:
            _snapshot_for_ref(project, repository, _reference(base, label="base"))
        except (OSError, ValueError):
            base = target  # not carried by an export: contexts are still recomputed
        pending = {
            "kind": "reference", "base": _reference(base, label="base"),
            "target": target, "opened_by": "demande", "created_at": now(),
            "recalculate": True,
        }
        row["pending"] = pending
        row["last_error"] = None
        _write(project / STATE, state)
        return {"status": "PREPARED", "repository": repository, "pending": pending}


def _delivery_moved(project: Path, last: dict[str, Any]) -> bool:
    """The delivery already analysed is still the one on disk, but the local map has changed."""
    target = last["target"]
    if "delivery" not in target or "commit" in target:
        return False
    if read_json(project / "project.json").get("status") != "COMPLETE":
        return False
    package = project / "deliverables/package_manifest.json"
    return (package.is_file() and len(_repositories(project)) == 1
            and read_json(package).get("aggregate_sha256") == target["delivery"]
            and _documentary_inputs(project, None)[1] != last.get("rules_sha256"))


def _prepare_known(project: Path, repository: str, last: dict[str, Any],
                   repo_root: Path | None) -> dict[str, Any]:
    if _reference_commit(last["target"]) == _latest_reference(project, repository)["commit"] \
            and _delivery_moved(project, last):
        return prepare_delivery(repo_root, project, resumed=True)
    return prepare_reference(project, repository, _current_reference(project, repository, last),
                             base=last["target"], opened_by="demande")


def _baseline_only(project: Path, repository: str) -> dict[str, Any]:
    """First look at an older project; a commit seen since then is analysed, not skipped."""
    with _lock(project, create=True):
        state = _load_state(project)
        row = _repo_state(state, repository)
        latest = _latest_reference(project, repository)
        known = (row.get("baseline") or {}).get("known")
        if known is None or known == latest["commit"]:
            if row.get("last_error"):
                row["last_error"] = None
                _write(project / STATE, state)
            return {"status": "BASELINE_ONLY", "repository": repository, "reference": latest,
                    "reason": "aucune comparaison rétroactive sur un projet antérieur à G11-2"}
    prepare_reference(project, repository, latest, base={"commit": known})
    return process_pending(project, repository)


def catch_up(project: Path, repo_root: Path | None = None) -> dict[str, Any]:
    repositories = _repositories(project)
    if not repositories and not (project / STATE).exists() and not (project / CHANGES).exists():
        return {"status": "CATCH_UP", "results": []}
    _initialize(project)
    results = []
    for repository, (_directory, initial) in repositories.items():
        if _cancel_unvalidated(project, repository):
            results.append({"status": "NOT_VALIDATED", "repository": repository,
                            "reason": "intention de livraison annulée sans analyse"})
            continue
        state = _load_state(project)
        row = _repo_state(state, repository)
        if row.get("pending"):
            _replace_delivery(project, state, repository, repo_root)
            results.append(process_pending(project, repository))
            state = _load_state(project)
            row = _repo_state(state, repository)
            last = row.get("last_analysis")
            # A commit recorded while this analysis was waiting is looked at now, not next time.
            if row.get("pending") or not isinstance(last, dict) or _reference_commit(
                    last["target"]) == _known_commit(project, repository, initial) \
                    and not _delivery_due(project, state, repository):
                continue
        if row.get("context_stale"):
            prepared = prepare_context_recalculation(project, repository)
            results.append(process_pending(project, repository)
                           if prepared["status"] in {"PREPARED", "PENDING"} else prepared)
            state = _load_state(project)
            if _repo_state(state, repository).get("pending") \
                    or not _delivery_due(project, state, repository):
                continue
        if _delivery_due(project, state, repository):
            prepared = prepare_delivery_safely(repo_root, project, resumed=True)
            results.append(process_pending(project, repository)
                           if prepared["status"] in {"PREPARED", "PENDING"} else prepared)
            continue
        last = row.get("last_analysis")
        if not isinstance(last, dict):
            results.append(_baseline_only(project, repository))
            continue
        prepared = _prepare_known(project, repository, last, repo_root)
        results.append(process_pending(project, repository)
                       if prepared["status"] in {"PREPARED", "PENDING"} else {
                           "status": "UP_TO_DATE_LOCAL_REFERENCE", "repository": repository,
                       })
    return {"status": "CATCH_UP", "results": results}


def analyse_project(project: Path, repository: str | None = None, *,
                    repo_root: Path | None = None) -> dict[str, Any]:
    repositories = _repositories(project)
    if repository is None:
        if len(repositories) != 1:
            raise ChangeError("préciser le dépôt à analyser parmi: " + ", ".join(repositories)
                              if repositories else "aucun dépôt GitHub n'est lié à ce projet")
        repository = next(iter(repositories))
    if repository not in repositories:
        raise ChangeError("dépôt non lié à ce projet")
    _initialize(project)
    if _cancel_unvalidated(project, repository):
        return {"status": "NOT_VALIDATED", "repository": repository,
                "reason": "livraison non validée : aucune analyse"}
    state = _load_state(project)
    row = _repo_state(state, repository)
    if row.get("pending"):
        _replace_delivery(project, state, repository, repo_root)
        return process_pending(project, repository)
    if row.get("context_stale"):
        prepared = prepare_context_recalculation(project, repository)
        if prepared["status"] != "NOT_NEEDED":
            return process_pending(project, repository)
    manifest = read_json(project / "project.json")
    error = row.get("last_error") or {}
    delivery_error = _delivery_error(state) or bool(
        (error.get("target") or {}).get("delivery")
    )
    if manifest.get("status") == "COMPLETE" and delivery_error:
        prepared = prepare_delivery(repo_root, project, resumed=True)
    else:
        last = row.get("last_analysis")
        if not isinstance(last, dict):
            return _baseline_only(project, repository)
        prepared = _prepare_known(project, repository, last, repo_root)
    if prepared["status"] == "DUPLICATE":
        return {**prepared, "repository": repository}
    return process_pending(project, repository)


def _assert_portable(value: Any, *, project: Path, key: str = "") -> None:
    if isinstance(value, dict):
        for name, item in value.items():
            _assert_portable(item, project=project, key=str(name))
        return
    if isinstance(value, list):
        for item in value:
            _assert_portable(item, project=project, key=key)
        return
    if not isinstance(value, str):
        return
    portable_key = key in {
        "path", "target", "source", "proof", "receipt", "snapshot", "package_manifest",
        "document", "old_path", "new_path", "to", "locator",
    }
    if portable_key and value.startswith("/"):
        raise SchemaError(f"chemin absolu interdit dans un échange portable: {key}")
    # A document or a reason may well quote /etc or /var: only a personal folder is refused.
    if str(project) in value or "/workspace/" in value or re.search(
            r"(?:^|[\s\"'(`])/(?:home|Users|root|tmp)/", value):
        raise SchemaError("chemin propre à une machine interdit dans un échange portable"
                          + (f" (champ {key})" if key else ""))


def _write_new_private(path: Path, value: dict[str, Any]) -> None:
    encoded = serialize_json(value)
    if len(encoded) > MAX_FILE_BYTES:
        raise ChangeError("export trop volumineux pour être relu : rien n'a été écrit")
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise ChangeError("dossier de destination absent ou lié")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def export_project(project: Path, destination: Path) -> dict[str, Any]:
    with _lock(project, create=True):
        repositories = sorted(_repositories(project))
        _rules, _mapping, documentary_map = _private_map(project)
        dossiers = list_dossiers(project)
        state = _load_state(project)
        payload = {
            "schema": 1,
            "kind": "clawfedora-change-export",
            "privacy": "PRIVATE",
            "project_id": project.name,
            "repositories": repositories,
            "exported_at": now(),
            "documentary_map": documentary_map,
            "dossiers": dossiers,
            "state": state,
        }
        _assert_portable(payload, project=project)
        envelope = {**payload, "payload_sha256": _digest(payload)}
        _write_new_private(destination, envelope)
    verified = _read(destination)
    digest = verified.pop("payload_sha256", None)
    if digest != _digest(verified):
        destination.unlink(missing_ok=True)
        raise SchemaError("export relu avec une empreinte divergente")
    return {"status": "EXPORTED", "path": str(destination), "payload_sha256": digest,
            "dossiers": len(dossiers), "privacy": "PRIVATE"}


def _validate_import_map(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or _schema(raw) != 1 or not isinstance(raw.get("checks"), list):
        raise SchemaError("carte documentaire d'import invalide")
    if len(raw["checks"]) > 40:
        raise SchemaError("trop de règles documentaires importées")
    if raw["checks"]:
        github_document_coherence._rules({"schema": 1, "checks": raw["checks"]})
    delivered = raw.get("delivery_paths", {})
    if not isinstance(delivered, dict):
        raise SchemaError("correspondance de livraison importée invalide")
    for package, repository in delivered.items():
        package_path = _relative(package, label="livrable importé")
        if not package_path.startswith(("deliverables/", "diagrams/")):
            raise SchemaError("livrable importé hors périmètre")
        _relative(repository, label="destination importée")
    return copy.deepcopy(raw)


def import_project(project: Path, source: Path) -> dict[str, Any]:
    from clawfedora import change_publications

    envelope = _read(source)
    if (_schema(envelope) or 0) > SCHEMA:
        raise SchemaError("format d'export plus récent refusé sans modification")
    if _schema(envelope) != 1 or envelope.get("kind") != "clawfedora-change-export" \
            or envelope.get("privacy") != "PRIVATE":
        raise SchemaError("format d'export incompatible")
    digest = envelope.pop("payload_sha256", None)
    if digest != _digest(envelope):
        raise SchemaError("empreinte de l'export invalide")
    _assert_portable(envelope, project=project)
    current_repositories = sorted(_repositories(project))
    exported_repositories = envelope.get("repositories")
    if (not current_repositories or not isinstance(exported_repositories, list)
            or any(not isinstance(row, str) for row in exported_repositories)
            or sorted(exported_repositories) != current_repositories):
        raise ChangeError("import refusé : le dépôt du projet est différent")
    raw_dossiers = envelope.get("dossiers")
    if not isinstance(raw_dossiers, list) or len(raw_dossiers) > MAX_DOSSIERS:
        raise SchemaError("liste de dossiers importée invalide")
    dossiers = []
    dossiers_by_id: dict[str, dict[str, Any]] = {}
    for raw in raw_dossiers:
        value = validate_dossier(raw, project_id=envelope.get("project_id"))
        value["project_id"] = project.name
        closed = value.get("closed")
        if isinstance(closed, dict) and (
                closed.get("proof_verification") == "VERIFIED_INDEPENDENT_AUDIT"):
            closed["proof_original_verification"] = closed["proof_verification"]
            closed["proof_verification"] = "PORTED_NOT_RECHECKED_AFTER_IMPORT"
        change_publications.unsettle(value, "dossier importé : l'état distant n'est pas connu ici")
        value = validate_dossier(value, project_id=project.name)
        if value["id"] in dossiers_by_id or value["source"]["repository"] not in current_repositories:
            raise SchemaError("dossier dupliqué ou rattaché à un autre dépôt")
        dossiers.append(value)
        dossiers_by_id[value["id"]] = value
    documentary_map = _validate_import_map(envelope.get("documentary_map"))
    imported_state = copy.deepcopy(envelope.get("state"))
    if not isinstance(imported_state, dict) or _schema(imported_state) != STATE_SCHEMA:
        raise SchemaError("état de suivi importé invalide")
    imported_state["project_id"] = project.name
    imported_state["destination_freshness"] = "NOT_CHECKED_AFTER_IMPORT"
    imported_state["closed_before"] = [
        dossier["id"] for dossier in dossiers if dossier.get("closed") is not None]
    imported_state["project_error"] = None
    imported_state.pop("restore_id", None)
    repositories = imported_state.get("repositories")
    if not isinstance(repositories, dict) or set(repositories) != set(current_repositories):
        raise SchemaError("dépôts de l'état importé différents du projet")
    for repository, row in repositories.items():
        if source_connectors._safe_repo(repository) != repository or not isinstance(row, dict):
            raise SchemaError("état de dépôt importé invalide")
        last = row.get("last_analysis")
        if last is not None:
            if not isinstance(last, dict):
                raise SchemaError("dernière analyse importée invalide")
            _reference(last.get("base"), label="base importée")
            _reference(last.get("target"), label="cible importée")
            linked = dossiers_by_id.get(str(last.get("dossier_id")))
            if last.get("dossier_id") is not None and (
                    linked is None or linked["source"]["repository"] != repository):
                raise SchemaError("dernière analyse rattachée à un autre dossier ou dépôt")
        pending = row.get("pending")
        if pending is not None:
            if not isinstance(pending, dict) or pending.get("kind") not in {"delivery", "reference"}:
                raise SchemaError("analyse en attente importée invalide")
            _reference(pending.get("base"), label="base en attente")
            _reference(pending.get("target"), label="cible en attente")
        if not _sound_row(row):
            raise SchemaError("état de dépôt importé invalide")
        row["pending"] = None
        if isinstance(pending, dict) and last is None and pending["base"].get("commit"):
            row["baseline"] = {**(row.get("baseline") or {}), "known": pending["base"]["commit"]}
        if isinstance(pending, dict):
            row["last_error"] = {
                "at": now(), "reason": "analyse importée interrompue à reprendre",
                "target": copy.deepcopy(pending.get("target")),
            }
        row["context_stale"] = True
        if isinstance((row.get("remote") or {}).get("github"), dict):
            row["remote"]["github"] |= {
                "state": "LOCAL_SNAPSHOT_AFTER_IMPORT", "remote_confirmed": False}
        if isinstance(row.get("remote"), dict):
            row["remote"]["notion"] = "NOT_CHECKED_AFTER_IMPORT"
    with _lock(project, create=True):
        _folder(project)
        if list_dossiers(project) or (project / MAP).exists() or (project / STATE).exists():
            raise ChangeError("import refusé dans un contexte qui contient déjà des changements")
        created: list[Path] = []
        try:
            if documentary_map.get("checks") or documentary_map.get("delivery_paths"):
                path = project / MAP
                _write(path, documentary_map)
                created.append(path)
            for dossier in dossiers:
                path = dossier_path(project, dossier["id"])
                _write(path, dossier, mode=0o400 if dossier.get("closed") else 0o600)
                created.append(path)
            _write(project / STATE, imported_state)
            created.append(project / STATE)
        except BaseException:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            raise
    for dossier in dossiers:
        load_dossier(project, dossier["id"])
    return {
        "status": "IMPORTED", "dossiers": len(dossiers),
        "context_recalculation_due": True,
        "destination_freshness": "NOT_CHECKED_AFTER_IMPORT",
        "closed_read_only": sum(dossier.get("closed") is not None for dossier in dossiers),
        "remote_writes": False,
    }


def _announce_restore(state: dict[str, Any], restore: str) -> None:
    """From this write on, no reading is recent before its dossier says so for this restore."""
    state["restore_id"] = restore
    state["destination_freshness"] = "NOT_CHECKED_AFTER_RESTORE"
    state.pop("closed_before", None)


def _mark_restored(project: Path, restore: str | None = None, *, finish: bool = False) -> None:
    """``finish``: the marking of the last restore was interrupted, this is not a new one."""
    held = _lock(project) if (project / CHANGES).is_dir() else contextlib.nullcontext()
    with held:
        state = _load_state(project)
        known = _restore_of(state) if finish else None
        if known is None or state.get("destination_freshness") != "NOT_CHECKED_AFTER_RESTORE":
            _forget_remote(state)
        _announce_restore(state, known or restore or uuid.uuid4().hex)
        _write(project / STATE, state)
        apart: list[SuiteError] = []  # marked when they can be read again
        for dossier in list_dossiers(project, include_closed=False, apart=apart):
            if dossier["items"] != _stored(project, dossier["id"])["items"]:
                _write(dossier_path(project, dossier["id"]),
                       validate_dossier(dossier, project_id=project.name), required=True)
        state["closed_before"] = _closed_before(state, list_dossiers(project, apart=apart))
        causes, unread = _causes(state)
        _keep_causes(state, [row for row in causes if not _restore_failed(row)], unread)
        _write(project / STATE, state)


def _forget_remote(state: dict[str, Any]) -> None:
    for repository, row in state["repositories"].items():
        source_connectors._safe_repo(repository)
        if not isinstance(row, dict):
            raise SchemaError("état de dépôt restauré invalide")
        row["context_stale"] = True
        remote = row["remote"] = {} if row.get("remote") is None else row["remote"]
        if not isinstance(remote, dict):
            raise SchemaError("fraîcheur distante restaurée invalide")
        github = remote.get("github")
        if isinstance(github, dict):
            github["state"] = "LOCAL_SNAPSHOT_AFTER_RESTORE"
            github["remote_confirmed"] = False
        else:
            remote["github"] = "NOT_CHECKED_AFTER_RESTORE"
        remote["notion"] = "NOT_CHECKED_AFTER_RESTORE"


def after_restore(runtime_root: Path) -> int:
    """Mark every restored project. One unreadable state never blocks the whole restore."""
    marked = 0
    projects = runtime_root / "projects"
    if not projects.is_dir():
        return 0
    for manifest in sorted(projects.glob("*/project.json")):
        project = manifest.parent
        if not (project / STATE).is_file() and not (project / CHANGES).is_dir():
            continue
        restore = uuid.uuid4().hex
        try:
            _mark_restored(project, restore)
            marked += 1
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # Left byte for byte. A state no reader accepts is refused at each use; one that
            # still loads gets a project error, which forbids any closure. A disk that cannot
            # even keep this error stops the restore: nothing would say that it is unfinished.
            with contextlib.suppress(ValueError):
                _record_project_error(project, RESTORE_FAILED + _error_text(project, exc),
                                      restore=restore)
    return marked


def _finish_restore(project: Path) -> None:
    """A marking that failed is tried again; its error leaves only once every dossier is marked."""
    if not _restore_unfinished(_load_state(project)):
        return
    try:
        _mark_restored(project, finish=True)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ChangeError(RESTORE_FAILED + _error_text(project, exc)) from exc


def _repaired(project: Path, state: dict[str, Any], error: dict[str, Any],
              failures: list[str]) -> bool:
    """Whether the very thing this error is about was just looked at again, and is right. Each
    cause has its own check; an error whose cause is not known exactly never passes one."""
    rows = {name: _read_row(row) for name, row in state["repositories"].items()}
    if any(row is None for row in rows.values()):
        return False
    said = [*failures, *(str((row.get("last_error") or {}).get("reason", ""))
                         for row in rows.values() if row)]
    cause = _cause(error)
    if identifier := _full_dossier(error):
        # It is read whole, and nothing was refused for it during this look: an earlier version let
        # one full dossier stop all the others.
        if not dossier_path(project, identifier).is_file() \
                or any(f"{identifier}.json" in row for row in said):
            return False
        load_dossier(project, identifier)
        return True
    if cause not in CHECKED or any(MAP.name in row for row in said):
        return False
    if cause == str(MAP) and not (project / MAP).is_file():
        return False  # a map that went away is not a map that was repaired
    _rules, digest = _documentary_inputs(project, None)
    linked = _repositories(project)
    for name in linked:  # and the last analysis of each one was made with this map
        row = rows.get(name)
        if not row or row.get("pending") or row.get("last_error") or (
                row.get("last_analysis") or {"rules_sha256": digest})["rules_sha256"] != digest:
            return False
    return bool(linked)


def _clear_full_error(project: Path, seen: Any, failures: list[str]) -> None:
    """After a look that went to its end. Only an error seen before it can leave, if it is still
    exactly the same and if its own cause is checked now, under the lock that removes it."""
    before, _unread = _causes({"project_error": seen})
    if not any(_full_dossier(row) or _cause(row) in CHECKED for row in before):
        return
    with _lock(project):
        state = _load_state(project)
        causes, unread = _causes(state)
        left = [row for row in causes
                if row not in before or not _repaired(project, state, row, failures)]
        if left != causes:
            _keep_causes(state, left, unread)
            _write(project / STATE, state)


def catch_up_safely(project: Path, repo_root: Path | None = None) -> dict[str, Any]:
    from clawfedora import change_missions, change_publications

    try:
        if _is_mission(project):
            return {"status": "MISSION", "results": [change_missions.follow(project, repo_root)]}
        _confirm_register(project)
        _finish_restore(project)
        seen = _load_state(project).get("project_error")
        publications = change_publications.recover(project)
        result = catch_up(project, repo_root)
        missions = change_missions.collect_pending(project)
        _clear_full_error(project, seen, [*publications, *(
            str(row.get("reason", "")) for row in [*result["results"], *missions])])
        lost: list[SuiteError] = []
        list_dossiers(project, apart=lost)
        return {**result, **({"incoherent": [str(row) for row in lost]} if lost else {}),
                **({"publications": publications} if publications else {}),
                **({"missions": missions} if missions else {})}
    except SuiteError as exc:  # the files say it at each look: kept, it would outlive a repair
        return {"status": "ERROR", "reason": str(exc)}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = _error_text(project, exc)
        with contextlib.suppress(OSError, ValueError):
            _record_project_error(project, reason,
                                  scope="delivery" if reason == NOT_APPROVED else None)
        return {"status": "ERROR", "reason": reason}


def refresh_analysis_safely(project: Path, repository: str, base: dict[str, Any],
                            target: dict[str, Any]) -> dict[str, Any]:
    """Analyse a commit just recorded, from the last state that was really analysed."""
    try:
        if (project / STATE).exists():
            _cancel_unvalidated(project, repository)
            row = _repo_state(_load_state(project), repository)
            if row.get("pending"):
                first = process_pending(project, repository)
                row = _repo_state(_load_state(project), repository)
                if (row.get("pending") or {}).get("kind") == "delivery":
                    return first  # kept as is; the new commit is known and will follow
                if first["status"] != "ERROR" and _same_commit_reference(
                        (row.get("last_analysis") or {}).get("target", {}), target):
                    return first
            if row.get("last_analysis") or row.get("pending") or (
                    row.get("baseline") or {}).get("known"):
                base = _analysis_base(project, repository, row)
        prepared = prepare_reference(project, repository, target, base=base)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = _error_text(project, exc)
        with contextlib.suppress(OSError, ValueError):
            _record_error(project, repository, reason)
        return {"status": "ERROR", "reason": reason}
    if prepared["status"] == "DUPLICATE":
        return {**prepared, "repository": repository}
    return process_pending(project, repository)


def delivery_text(preparation: dict[str, Any], analysis: dict[str, Any]) -> str:
    if analysis.get("status") == "MISSION":
        from clawfedora import change_missions

        return change_missions.delivery_text(analysis["mission"])
    if preparation.get("status") == "NOT_APPLICABLE":
        return " Aucun dépôt GitHub n'est lié : pas d'analyse documentaire."
    results = analysis.get("results", [])
    errors = [row for row in results if row.get("status") == "ERROR"]
    if preparation.get("status") == "ERROR" and not results:
        return " Livraison réussie ; analyse non réalisée : " + str(preparation.get("reason")) \
            + " `/reprise` affichera la reprise."
    if errors:
        return " Livraison réussie ; analyse à reprendre : " + str(errors[0].get("reason"))
    analysed = next((row for row in results if row.get("status") == "ANALYSED"), None)
    if analysed:
        return f" Analyse locale terminée : dossier `{analysed.get('dossier_id')}`."
    completed = next((row for row in results if row.get("status") == "REFERENCE_COMPLETED"), None)
    if completed:
        return " Référence identique complétée, sans second dossier."
    if any(row.get("status") == "UNCHANGED" for row in results):
        return " Référence enregistrée, aucun dossier inutile."
    if any(row.get("status") == "ERROR" for row in results) or preparation.get("status") == "ERROR":
        return " Livraison réussie ; analyse à reprendre : " + str(preparation.get("reason"))
    return " Livraison réussie ; analyse locale enregistrée."
