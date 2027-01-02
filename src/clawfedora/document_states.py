"""Read-only project states for the impact engine: trees, moves and commit history.

A state is a folder or one Git revision. Nothing is written, checked out or fetched.
"""
from __future__ import annotations

import difflib
import hashlib
import os
import subprocess
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from clawfedora import github_document_inventory as inv

MAX_FILES = 20_000
MAX_HISTORY = 500
MAX_COMMIT_FILES = 25
MAX_COMPARED = 200_000
MAX_SIMILAR = 400
SIMILAR = 0.6
PRUNED = {".git", "node_modules", ".venv", "__pycache__", ".mypy_cache", ".pytest_cache",
          ".ruff_cache"}
Move = dict[str, Any]


class State(Protocol):
    """Paths, sizes and identities of one project state."""

    sizes: dict[str, int]
    folders: set[str]
    refused: dict[str, str]
    pruned: list[str]

    def load(self, paths: list[str]) -> None: ...

    def read(self, path: str, limit: int) -> bytes | None: ...

    def identity(self, path: str) -> str | None: ...


class FolderState:
    """A snapshot folder. Links are never followed."""

    def __init__(self, root: Path) -> None:
        if not root.is_dir() or root.is_symlink():
            raise ValueError("dossier de projet non lié requis")
        self.root = root.resolve(strict=True)
        self.sizes: dict[str, int] = {}
        # Seen as such, even empty or closed: no file is needed to know that a folder exists.
        self.folders: set[str] = set()
        self.refused: dict[str, str] = {}
        self.pruned: list[str] = []
        self._identities: dict[str, str | None] = {}
        opened: set[str] = set()
        for folder, names, files in os.walk(self.root, followlinks=False):
            self._enter(folder, names, files)
            opened.add(Path(folder).relative_to(self.root).as_posix())
        if not opened or "." in self.refused:
            raise ValueError("dossier de projet illisible")
        # Announced by its parent, never opened.
        self.refused.update(dict.fromkeys(self.folders - opened, "READ_ERROR"))

    def _enter(self, folder: str, names: list[str], files: list[str]) -> None:
        try:
            base = Path(folder)
            for name in sorted(names):
                relative = (base / name).relative_to(self.root).as_posix()
                if name in PRUNED:
                    self.pruned.append(relative)
                elif (base / name).is_symlink():
                    self.refused[relative] = "SYMLINK"
            names[:] = sorted(n for n in names if n not in PRUNED)
            for name in sorted(files):
                path = base / name
                relative = path.relative_to(self.root).as_posix()
                if any(0xD800 <= ord(char) <= 0xDFFF for char in relative):
                    self.refused[ascii(relative)[1:-1]] = "UNSUPPORTED_PATH"
                    continue
                if path.is_symlink():
                    self.refused[relative] = "SYMLINK"
                    continue
                try:
                    if path.is_file():
                        self.sizes[relative] = path.stat().st_size
                    else:
                        self.refused[relative] = "READ_ERROR"
                except OSError:
                    self.refused[relative] = "READ_ERROR"
                if len(self.sizes) > MAX_FILES:
                    raise ValueError(f"plus de {MAX_FILES} fichiers : limiter le snapshot")
        except OSError:
            # Its names can be listed, not what they are.
            self.refused[base.relative_to(self.root).as_posix()] = "READ_ERROR"
            names[:] = []
        found = {(base / n).relative_to(self.root).as_posix() for n in names}
        self.folders |= {n for n in found if self.refused.get(n) != "SYMLINK"}

    def load(self, paths: list[str]) -> None:
        """Files are opened one by one: nothing to prepare."""

    def read(self, path: str, limit: int) -> bytes | None:
        if path not in self.sizes:
            return None
        try:
            with (self.root / path).open("rb") as stream:
                return stream.read(limit)
        except OSError:
            return None

    def identity(self, path: str) -> str | None:
        if path not in self._identities:
            digest = None
            if path in self.sizes:
                try:
                    with (self.root / path).open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                except OSError:
                    pass
            self._identities[path] = digest
        return self._identities[path]


class GitState:
    """One exact commit, read from the local object store."""

    def __init__(self, root: Path, commit: str) -> None:
        _, entries = inv._local_tree(root, commit)
        self.root, self.commit = root.resolve(strict=True), commit
        self.sizes: dict[str, int] = {}
        self.folders = {entry["path"] for entry in entries if entry["type"] == "tree"}
        self.refused: dict[str, str] = {}
        self.pruned: list[str] = []
        self._blobs: dict[str, str] = {}
        self._loaded: dict[str, bytes] = {}
        for entry in entries:
            path, mode = entry["path"], entry["mode"]
            if entry["type"] == "tree":
                continue
            if mode not in ("100644", "100755"):
                self.refused[path] = "SYMLINK" if mode == "120000" else "SUBMODULE"
            elif any(0xD800 <= ord(char) <= 0xDFFF for char in path):
                self.refused[ascii(path)[1:-1]] = "UNSUPPORTED_PATH"
            else:
                self._blobs[path] = entry["sha"]
        if len(self._blobs) > MAX_FILES:
            raise ValueError(f"plus de {MAX_FILES} fichiers : limiter le périmètre")
        self.sizes = self._sizes()

    def _batch(self, option: str, names: list[str]) -> bytes:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
        try:
            done = subprocess.run(
                ["git", "--no-replace-objects", "-C", str(self.root), "cat-file", option],
                input="".join(f"{name}\n" for name in names).encode(),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=60,
                check=True)
        except (OSError, subprocess.SubprocessError):
            raise inv.InventoryError("lecture Git locale impossible") from None
        return done.stdout

    def _sizes(self) -> dict[str, int]:
        blobs = sorted(set(self._blobs.values()))
        known: dict[str, int] = {}
        for line in self._batch("--batch-check", blobs).decode("ascii").splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[1] == "blob":
                known[parts[0]] = int(parts[2])
        for path, blob in self._blobs.items():
            if blob not in known:
                self.refused[path] = "CONTENT_UNAVAILABLE"
        return {path: known[blob] for path, blob in self._blobs.items() if blob in known}

    def load(self, paths: list[str]) -> None:
        """One Git process for many files."""
        names = sorted({self._blobs[p] for p in paths if p in self.sizes} - self._loaded.keys())
        raw, offset = self._batch("--batch", names) if names else b"", 0
        for name in names:
            end = raw.index(b"\n", offset)
            size = int(raw[offset:end].split()[2])
            self._loaded[name] = raw[end + 1:end + 1 + size]
            offset = end + size + 2

    def read(self, path: str, limit: int) -> bytes | None:
        if path not in self.sizes:
            return None
        self.load([path])
        return self._loaded[self._blobs[path]][:limit]

    def identity(self, path: str) -> str | None:
        return self._blobs.get(path)


def git_history(root: Path, commit: str) -> dict[str, Any]:
    """File lists of the commits reachable from ``commit``: never a later one."""
    shallow = inv._local_git(root, "rev-parse", "--is-shallow-repository").strip() != b"false"
    raw = inv._local_git(
        root, "log", "--no-merges", "--no-renames", "--name-only", "-z",
        f"--max-count={MAX_HISTORY + 1}", "--format=%x01", commit, "--")
    commits = [[name for name in block.decode("utf-8", "replace").replace("\n", "").split("\0")
                if name] for block in raw.split(b"\x01")[1:]]
    limited = len(commits) > MAX_HISTORY
    return {"state": "PARTIAL" if shallow or limited else "COMPLETE",
            "commits": commits[:MAX_HISTORY]}


def differences(before: State, after: State) -> dict[str, str]:
    """ADDED, MODIFIED or REMOVED, by path. Identical content is not a change."""
    result: dict[str, str] = {}
    for path in sorted(before.sizes.keys() | after.sizes.keys()):
        if path not in before.sizes:
            result[path] = "ADDED"
        elif path not in after.sizes:
            # Still there but unreadable: its removal is not proven.
            if path not in after.refused:
                result[path] = "REMOVED"
        elif (before.sizes[path] != after.sizes[path]
              or before.identity(path) != after.identity(path)):
            result[path] = "MODIFIED"
    return result


def _similarity(old: bytes, new: bytes) -> float:
    try:
        left, right = old.decode("utf-8").splitlines(), new.decode("utf-8").splitlines()
    except UnicodeError:
        return 0.0
    return difflib.SequenceMatcher(None, left, right, autojunk=False).ratio()


def moves(before: State, after: State, changes: dict[str, str]) -> list[Move]:
    """Same content, one candidate each side: CERTAIN. Anything else stays a proposal."""
    removed = [p for p, kind in changes.items() if kind == "REMOVED"]
    added = [p for p, kind in changes.items() if kind == "ADDED"]
    found: list[Move] = []
    if not removed or not added:
        return found
    sources, targets = defaultdict(list), defaultdict(list)
    for path in removed:
        if before.sizes[path]:
            sources[before.identity(path)].append(path)
    for path in added:
        targets[after.identity(path)].append(path)
    # The same content kept elsewhere makes a copy as likely as a move.
    kept = {after.identity(p) for p in after.sizes if p not in changes} if sources else set()
    left_old, left_new = set(removed), set(added)
    for identity, olds in sorted(sources.items(), key=lambda item: item[1]):
        news = targets.get(identity, [])
        if not news:
            continue
        if len(olds) == len(news) == 1 and identity not in kept:
            found.append({"from": olds[0], "to": news[0], "certainty": "CERTAIN",
                          "reason": "contenu identique"})
        else:
            # Same name on both sides separates files with equal content in a moved folder.
            for old in olds:
                same = [n for n in news if PurePosixPath(n).name == PurePosixPath(old).name]
                found.append({"from": old, "to": same[0] if len(same) == 1 else None,
                              "candidates": sorted(news), "certainty": "AMBIGUOUS",
                              "reason": "plusieurs fichiers ont ce contenu"})
        left_old -= set(olds)
        left_new -= set(news)
    pairs = [(o, n) for o in sorted(left_old) for n in sorted(left_new)
             if PurePosixPath(o).suffix == PurePosixPath(n).suffix
             and 0 < before.sizes[o] <= MAX_COMPARED and 0 < after.sizes[n] <= MAX_COMPARED
             and min(before.sizes[o], after.sizes[n]) * 2 >= max(before.sizes[o], after.sizes[n])]
    if len(pairs) > MAX_SIMILAR:
        pairs = [(o, n) for o, n in pairs
                 if PurePosixPath(o).name == PurePosixPath(n).name][:MAX_SIMILAR]
    scores = {(o, n): _similarity(before.read(o, MAX_COMPARED) or b"",
                                  after.read(n, MAX_COMPARED) or b"") for o, n in pairs}
    for old in sorted(left_old):
        good = sorted(((s, n) for (o, n), s in scores.items() if o == old and s >= SIMILAR),
                      reverse=True)
        if good:
            found.append({"from": old, "to": good[0][1] if len(good) == 1 else None,
                          "candidates": sorted(n for _, n in good), "certainty": "PROBABLE",
                          "reason": f"contenu voisin à {round(good[0][0] * 100)} %"})
    return sorted(found, key=lambda move: str(move["from"]))
