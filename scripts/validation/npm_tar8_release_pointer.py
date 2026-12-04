"""Atomic candidate pointer transaction, restricted to a private staging prefix.

This module never selects the legacy installation or changes quarantine policy.
The caller supplies a validation callback; an unhealthy previous release is
not an eligible rollback target.
"""
from __future__ import annotations

import fcntl
import os
import re
import stat
import uuid
from collections.abc import Callable
from pathlib import Path

NAME = re.compile(r"candidate-[0-9a-f]{32}\Z")


def private_dir(path: Path) -> None:
    if path.resolve() != path or not path.is_dir() or path.is_symlink():
        raise ValueError("unapproved release directory")
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("release directory must be private and user-owned")


def release_path(prefix: Path, name: str) -> Path:
    if not NAME.fullmatch(name):
        raise ValueError("unapproved release name")
    private_dir(prefix)
    private_dir(prefix / "releases")
    target = prefix / "releases" / name
    private_dir(target)
    return target


def current(prefix: Path) -> str | None:
    pointer = prefix / "current"
    if not pointer.is_symlink():
        if pointer.exists():
            raise ValueError("unexpected current entry")
        return None
    raw = os.readlink(pointer)
    name = raw.removeprefix("releases/")
    if raw != f"releases/{name}" or not NAME.fullmatch(name):
        raise ValueError("unapproved current pointer")
    release_path(prefix, name)
    return name


def point(prefix: Path, name: str | None) -> None:
    current(prefix)
    pointer = prefix / "current"
    if name is None:
        pointer.unlink(missing_ok=True)
        return
    release_path(prefix, name)
    temporary = prefix / f".next-{uuid.uuid4().hex}"
    temporary.symlink_to(f"releases/{name}")
    try:
        os.replace(temporary, pointer)
    finally:
        temporary.unlink(missing_ok=True)


def activate(
    prefix: Path, name: str, validate: Callable[[Path], None],
    health: Callable[[Path], None],
) -> None:
    """Validate both candidates and restore the old pointer on health failure.

    Serialize cooperating transactions. An invalid previous release
    blocks the transition; no unchecked legacy path can become current.
    """
    private_dir(prefix)
    fd = os.open(prefix / ".transaction.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError("unapproved transaction lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        target = release_path(prefix, name)
        old = current(prefix)
        validate(target)
        if old is not None:
            validate(release_path(prefix, old))
        point(prefix, name)
        try:
            health(prefix / "current")
        except BaseException:
            point(prefix, old)
            raise
    finally:
        os.close(fd)
