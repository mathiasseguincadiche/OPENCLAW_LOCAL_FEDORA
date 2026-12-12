"""Operator-only offline intake of reviewed, pinned Draw.io XML collections.

Cached bytes are inert: this module neither loads libraries into Draw.io nor runs them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path, PurePosixPath
from typing import Any

from clawfedora.storage import REPO_ROOT, load_settings, require_storage

MAX_LIBRARY = 32_000_000
MAX_TOTAL = 150_000_000
MAX_SELECTION = 200_000
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA1 = re.compile(r"[0-9a-f]{40}")


def _unlinked(path: Path) -> None:
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("catalogue : chemin lié interdit")


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _read(path: Path, limit: int) -> bytes:
    _unlinked(path)
    try:
        expected = path.lstat()
    except FileNotFoundError as exc:
        raise ValueError("catalogue : fichier régulier borné requis") from exc
    if not stat.S_ISREG(expected.st_mode) or expected.st_size > limit:
        raise ValueError("catalogue : fichier régulier borné requis")
    # Reject a final-component symlink or FIFO substituted between lstat and open.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or _file_identity(before) != _file_identity(expected):
            raise ValueError("catalogue : fichier remplacé avant lecture")
        value = handle.read(before.st_size + 1)
        after = os.fstat(handle.fileno())
        _unlinked(path)
        if (len(value) != before.st_size
                or _file_identity(before) != _file_identity(after)
                or _file_identity(before) != _file_identity(path.lstat())):
            raise ValueError("catalogue : fichier modifié pendant lecture")
    return value


def _object(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("catalogue : objet JSON requis")
    return value


def _canonical(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _relative(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"libs/[A-Za-z0-9_./-]+\.xml", value):
        raise ValueError("catalogue : chemin de bibliothèque invalide")
    path = PurePosixPath(value)
    if str(path) != value or ".." in path.parts:
        raise ValueError("catalogue : chemin non canonique")
    return value


def _review_text(value: Any, limit: int) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= limit or not value.isprintable():
        raise ValueError("catalogue : justification de droits requise")
    if value != value.strip():
        raise ValueError("catalogue : justification non canonique")
    return value


def prepare(
    inventory_bytes: bytes, selection_bytes: bytes, source: Path,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Bind the operator's rights review to the exact upstream and local bytes."""
    inventory = _object(inventory_bytes)
    selection = _object(selection_bytes)
    if inventory.get("assessment") != "UPSTREAM_TREE_INVENTORY_ONLY":
        raise ValueError("catalogue : inventaire D01 requis")
    commit = next(item["commit"] for item in inventory["sources"]
                  if item["repository"] == "jgraph/drawio-libs")
    if (
        set(selection) != {"schema", "inventory_sha256", "commit", "libraries"}
        or selection["schema"] != 1 or selection["inventory_sha256"] != _sha(inventory_bytes)
        or selection["commit"] != commit or not SHA1.fullmatch(commit)
    ):
        raise ValueError("catalogue : sélection non liée à l'inventaire")
    entries = selection["libraries"]
    known = {item["path"]: item for item in inventory["complementary_libraries"]}
    if not isinstance(entries, list) or not 1 <= len(entries) <= len(known):
        raise ValueError("catalogue : liste de bibliothèques invalide")
    _unlinked(source)
    if not source.is_dir():
        raise ValueError("catalogue : dossier source absent")
    contents: dict[str, bytes] = {}
    records: list[dict[str, Any]] = []
    total = 0
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {
            "path", "sha256", "license", "rights_reference", "notice", "scope",
        }:
            raise ValueError("catalogue : revue de droits incomplète")
        path = _relative(entry["path"])
        if path not in known or path in contents or entry["scope"] != "local_consultation":
            raise ValueError("catalogue : bibliothèque ou portée non autorisée")
        expected = known[path]
        size = expected["bytes"]
        if type(size) is not int or not 0 < size <= MAX_LIBRARY or total + size > MAX_TOTAL:
            raise ValueError("catalogue : budget de stockage dépassé")
        if not isinstance(entry["sha256"], str) or not SHA256.fullmatch(entry["sha256"]):
            raise ValueError("catalogue : SHA-256 requis")
        for field in ("license", "rights_reference", "notice"):
            _review_text(entry[field], 1000)
        if entry["license"].casefold() in {"unknown", "pending", "inconnue", "non résolue"}:
            raise ValueError("catalogue : droits non résolus")
        value = _read(source / path, size)
        blob = hashlib.sha1(f"blob {len(value)}\0".encode() + value,
                            usedforsecurity=False).hexdigest()
        if (
            len(value) != size or blob != expected["git_blob_sha1"]
            or _sha(value) != entry["sha256"]
        ):
            raise ValueError("catalogue : empreinte ou taille divergente")
        total += size
        contents[path] = value
        records.append({**entry, "bytes": size, "git_blob_sha1": blob})
    receipt = {
        "schema": 1, "assessment": "OFFLINE_CACHE_BYTES_VERIFIED",
        "inventory_sha256": _sha(inventory_bytes), "commit": commit,
        "rights_review": "OPERATOR_DECLARED_NOT_LEGALLY_CERTIFIED",
        "activation": "NOT_AUTHORIZED", "native_rendering": "NOT_TESTED",
        "libraries": sorted(records, key=lambda record: record["path"]), "total_bytes": total,
    }
    return receipt, contents


def store(cache: Path, receipt: dict[str, Any], contents: dict[str, bytes]) -> Path:
    """Create a new immutable-by-convention revision, never overwrite a prior one."""
    _unlinked(cache)
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    raw = _canonical(receipt)
    target = cache / _sha(raw)
    target.mkdir(mode=0o700)
    try:
        for path, value in contents.items():
            dest = target / _relative(path)
            dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            dest.write_bytes(value)
            dest.chmod(0o400)
        manifest = target / "receipt.json"
        manifest.write_bytes(raw)
        manifest.chmod(0o400)
    except OSError:
        shutil.rmtree(target)
        raise
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--install", action="store_true", help="copier les octets après revue")
    args = parser.parse_args()
    try:
        inventory = _read(REPO_ROOT / "config/drawio/catalog-inventory.json", MAX_SELECTION)
        selection = _read(args.selection.absolute(), MAX_SELECTION)
        receipt, contents = prepare(inventory, selection, args.source.absolute())
        if args.install:
            if os.geteuid() == 0:
                raise ValueError("catalogue : opérateur non root requis")
            runtime = load_settings().runtime_root
            require_storage(runtime)
            marker = runtime / ".openclaw-fedora-runtime"
            _unlinked(marker)
            if not marker.is_file():
                raise ValueError("catalogue : runtime géré requis")
            cache = runtime / "runtime" / "drawio-catalog"
            _unlinked(cache)
            if cache.exists() and cache.stat().st_dev != runtime.stat().st_dev:
                raise ValueError("catalogue : cache sur un autre volume")
            target = store(cache, receipt, contents)
            print(f"CACHE_CREATED={target}")
        else:
            print("CACHE_PREVIEW_ONLY")
        print(_canonical(receipt).decode(), end="")
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as exc:
        print(f"CATALOGUE_REFUSE: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
