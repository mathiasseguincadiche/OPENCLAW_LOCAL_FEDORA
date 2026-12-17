"""Hand a prompt to the OpenClaw CLI through a private file, never through argv.

The pinned OpenClaw reads ``--message-file`` once, in the CLI process, before the turn
is sent to the Gateway: strict UTF-8, at most 4 MiB, a blank file refused, and one
leading U+FEFF removed. Nothing else is changed. Each call gets its own directory
(``mkdtemp``: unpredictable name, exclusive creation, mode 0700) holding one file
created with ``O_EXCL | O_NOFOLLOW`` and mode 0600. The directory is locked for as
long as it is in use and removed afterwards.

The directory lives under a verified ``XDG_RUNTIME_DIR`` (per-user tmpfs, never
backed up), else under ``/tmp`` (sticky). A process stopped without running its
cleanup (SIGKILL, SIGTERM without a handler, power loss) leaves its directory
behind: the next call removes it, and only it, once its lock proves that no live
invocation holds it. Same-user processes and root can still read the file while it
exists; this removes the argv exposure, not every local observer.
"""

from __future__ import annotations

import errno
import fcntl
import logging
import os
import stat
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

LOGGER = logging.getLogger(__name__)
MESSAGE_FILE_MAX_BYTES = 4_194_304  # the pinned CLI's own limit
PREFIX = "clawfedora-prompt-"
MESSAGE_NAME = "message.txt"
# A directory younger than this may still be between mkdtemp and its lock.
STALE_AFTER_SECONDS = 60
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


class PromptTransportError(ValueError):
    """The prompt could not be prepared safely: no inference is launched."""


def _code(exc: OSError) -> str:
    """The errno name only: a diagnostic never carries the prompt."""
    return errno.errorcode.get(exc.errno or 0, "OSError")


def _private_base(candidate: str) -> bool:
    """A directory owned by this user and closed to everyone else."""
    try:
        info = os.lstat(candidate)
    except OSError:
        return False
    return (
        os.path.isabs(candidate)
        and stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and not info.st_mode & 0o077
    )


def _sticky_base(candidate: str) -> bool:
    """A shared temporary directory where nobody can rename another user's entry."""
    try:
        info = os.lstat(candidate)
    except OSError:
        return False
    return (
        stat.S_ISDIR(info.st_mode)
        and bool(info.st_mode & stat.S_ISVTX)
        and info.st_uid in {0, os.geteuid()}
    )


def base_directory() -> str:
    """The verified parent of the per-call directories; never trusted blindly."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if runtime and _private_base(runtime):
        return runtime
    if _sticky_base("/tmp") or _private_base("/tmp"):
        return "/tmp"
    raise PromptTransportError("transport du prompt : aucun répertoire temporaire privé sûr")


def _encoded(prompt: str) -> bytes:
    if not isinstance(prompt, str) or not prompt.strip():
        raise PromptTransportError("transport du prompt : prompt vide refusé par OpenClaw")
    if prompt.startswith("\ufeff"):
        # OpenClaw would silently drop it: refused rather than altered.
        raise PromptTransportError("transport du prompt : U+FEFF initial non conservé")
    try:
        data = prompt.encode("utf-8")
    except UnicodeEncodeError:
        raise PromptTransportError("transport du prompt : texte non encodable en UTF-8") from None
    if len(data) > MESSAGE_FILE_MAX_BYTES:
        raise PromptTransportError("transport du prompt : plus de 4 Mio refusés par OpenClaw")
    return data


def _remove(directory: int, path: str) -> None:
    with suppress(FileNotFoundError):
        os.unlink(MESSAGE_NAME, dir_fd=directory)
    os.rmdir(path)


def _owned_leftover(directory: int, info: os.stat_result) -> bool:
    """Only this module's layout, owned by this user, with no live holder."""
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        return False
    if time.time() - info.st_ctime < STALE_AFTER_SECONDS:
        return False
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False  # held: another invocation is still using it
    names = os.listdir(directory)
    if any(name != MESSAGE_NAME for name in names):
        return False
    if names:
        child = os.stat(MESSAGE_NAME, dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(child.st_mode) or child.st_uid != os.geteuid():
            return False
    return True


def remove_leftovers(base: str) -> int:
    """Remove directories of dead invocations of this module; never anything else."""
    removed = 0
    try:
        entries = [entry.name for entry in os.scandir(base) if entry.name.startswith(PREFIX)]
    except OSError:
        return 0
    for name in entries:
        path = os.path.join(base, name)
        try:
            directory = os.open(path, _DIRECTORY_FLAGS)
        except OSError:
            continue  # vanished, not a directory, or a symbolic link
        try:
            if _owned_leftover(directory, os.fstat(directory)):
                _remove(directory, path)
                removed += 1
        except OSError:
            pass
        finally:
            os.close(directory)
    return removed


@contextmanager
def message_file(prompt: str) -> Iterator[Path]:
    """Yield the path of a private file holding exactly ``prompt``, then remove it.

    Any failure before the yield raises PromptTransportError and launches nothing.
    A cleanup failure is logged without any content and never replaces the error
    of the turn: the directory stays private and the next call retries.
    """
    data = _encoded(prompt)
    base = base_directory()
    remove_leftovers(base)
    try:
        path = tempfile.mkdtemp(prefix=PREFIX, dir=base)
    except OSError as exc:
        raise PromptTransportError(
            f"transport du prompt : répertoire privé impossible ({_code(exc)})"
        ) from None
    directory = -1
    try:
        directory = os.open(path, _DIRECTORY_FLAGS)
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.fchmod(directory, 0o700)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise OSError(errno.EPERM, "répertoire non privé")
        handle = os.open(MESSAGE_NAME, _FILE_FLAGS, 0o600, dir_fd=directory)
        try:
            os.fchmod(handle, 0o600)
            view = memoryview(data)
            while view:
                view = view[os.write(handle, view):]
            written = os.fstat(handle)
        finally:
            os.close(handle)
        if written.st_size != len(data) or stat.S_IMODE(written.st_mode) != 0o600:
            raise OSError(errno.EIO, "fichier incomplet ou non privé")
    except OSError as exc:
        # Partial resources are removed when possible; the error stays the first one.
        if directory >= 0:
            with suppress(OSError):
                _remove(directory, path)
            os.close(directory)
        else:
            with suppress(OSError):
                os.rmdir(path)
        raise PromptTransportError(
            f"transport du prompt : préparation impossible ({_code(exc)})"
        ) from None
    try:
        yield Path(path) / MESSAGE_NAME
    finally:
        try:
            _remove(directory, path)
        except OSError as exc:
            LOGGER.warning(
                "transport du prompt : répertoire %s non supprimé (%s) ; nouvel essai au "
                "prochain appel", path, _code(exc),
            )
        finally:
            os.close(directory)
