"""Per-process, operator-only HTTP credential for dashboard actions (G02/C8).

Use the existing logind directory, not the project/runtime tree or a shared temp
fallback. There is deliberately no protection against code running as the same
UID; neither the local Gateway nor the toolkit receives this credential.
"""

from __future__ import annotations

import base64
import hmac
import os
import re
import secrets
import stat
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path

USERNAME = "atelier"
REALM = 'Basic realm="ClawFedora Atelier", charset="UTF-8"'
KEY_PATTERN = re.compile(r"[0-9a-f]{64}")
RUN_USER = Path("/run/user")


def new_key() -> str:
    return secrets.token_hex(32)


def authorization(key: str) -> str:
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("Clé opérateur invalide")
    return "Basic " + base64.b64encode(f"{USERNAME}:{key}".encode("ascii")).decode("ascii")


def authorized(values: Sequence[str], key: str) -> bool:
    if len(values) != 1:
        return False
    try:
        supplied = values[0].encode("ascii")
    except UnicodeEncodeError:
        return False
    scheme, separator, credentials = supplied.partition(b" ")
    if scheme.lower() != b"basic" or not separator:
        return False
    # Only the auth scheme is case-insensitive; preserve exact canonical
    # credential bytes and reject extra tokens, whitespace and malformed values.
    expected = authorization(key).encode("ascii").split(b" ", 1)[1]
    return hmac.compare_digest(credentials, expected)


def _name(port: int) -> str:
    if not 0 < port <= 65535:
        raise ValueError("Port Atelier invalide")
    return f"clawfedora-operator-{port}.key"


@contextmanager
def _directory() -> Iterator[int]:
    # Fixed UID path, never a caller-controlled XDG_RUNTIME_DIR, HOME or /tmp.
    uid = os.geteuid()
    directory = RUN_USER / str(uid)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(descriptor)
        if info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Répertoire de session logind non privé (0700 requis)")
        yield descriptor
    finally:
        os.close(descriptor)


def _read(descriptor: int, name: str) -> str:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                 dir_fd=descriptor)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                or info.st_size != 64):
            raise ValueError("Fichier de clé opérateur non privé ou invalide")
        raw = os.read(fd, 65)
        try:
            key = raw.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("Fichier de clé opérateur invalide") from exc
        if not KEY_PATTERN.fullmatch(key):
            raise ValueError("Fichier de clé opérateur invalide")
        return key
    finally:
        os.close(fd)


def read_key(port: int = 18890) -> str:
    """Explicit operator terminal or fixed loopback acceptance client only."""
    with _directory() as descriptor:
        return _read(descriptor, _name(port))


@contextmanager
def publish_key(port: int, key: str) -> Iterator[None]:
    """Rotate only after the dashboard has successfully bound its loopback port."""
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("Clé opérateur invalide")
    name = _name(port)
    with _directory() as descriptor:
        # A stale valid key can remain after an uncatchable stop; never follow/replace an
        # unexpected symlink, hard link, special file or non-private credential.
        with suppress(FileNotFoundError):
            _read(descriptor, name)
        temporary = f".{name}.{secrets.token_hex(16)}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o600, dir_fd=descriptor)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(key.encode("ascii"))
            os.replace(temporary, name, src_dir_fd=descriptor, dst_dir_fd=descriptor)
            yield
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=descriptor)
            # Never remove a credential replaced since startup.
            with suppress(OSError, ValueError):
                if hmac.compare_digest(_read(descriptor, name), key):
                    os.unlink(name, dir_fd=descriptor)
