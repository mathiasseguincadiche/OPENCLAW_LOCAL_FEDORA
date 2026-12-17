"""Hand a prompt to the OpenClaw CLI through a private file, never through argv.

The pinned OpenClaw reads ``--message-file`` once, in the CLI process, before the turn
is sent to the Gateway: strict UTF-8, at most 4 MiB, a blank file refused, and one
leading U+FEFF removed. Nothing else is changed.

Where the file lives. No environment variable is trusted: the location is the
standard per-user runtime directory ``/run/user/<uid>`` when it is a tmpfs mount
point (systemd-logind), else ``/tmp`` (sticky). Every component of the path, from
``/``, is opened without following links and must belong to root or to this user
and be writable by nobody else, unless sticky. Below it, a directory reserved to
this transport (``clawfedora-prompts``, this user, mode 0700) holds one directory per
call (random name, exclusive ``mkdir``, mode 0700) with one file (``O_EXCL |
O_NOFOLLOW``, mode 0600). All later operations go through directory descriptors,
never through a path resolved again.

Cleanup. The call directory is removed as soon as the CLI returns, and also when the
preparation itself is interrupted. A process stopped without running its cleanup
(SIGKILL, SIGTERM without a handler, power loss) may leave its directory: the next
call removes it, inside the reserved directory only, once its lock proves that no
live invocation holds it. Same-user processes and root can still read the file
while it exists; this removes the argv exposure, not every local observer.
"""

from __future__ import annotations

import errno
import fcntl
import logging
import os
import secrets
import stat
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

LOGGER = logging.getLogger(__name__)
MESSAGE_FILE_MAX_BYTES = 4_194_304  # the pinned CLI's own limit
MOUNTINFO = "/proc/self/mountinfo"
RUN_USER = "/run/user"
SHARED_TMP = "/tmp"
AREA = "clawfedora-prompts"
PREFIX = "call-"
MESSAGE_NAME = "message.txt"
# A call directory younger than this may still be between its mkdir and its lock.
STALE_AFTER_SECONDS = 60
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_NEW_FILE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


class PromptTransportError(ValueError):
    """The prompt could not be prepared safely: no inference is launched."""


def _code(exc: OSError) -> str:
    """The errno name only: a diagnostic never carries the prompt."""
    return errno.errorcode.get(exc.errno or 0, "OSError")


def _trusted(path: str) -> int:
    """Open ``path`` from ``/`` without following any link; refuse an unsafe component.

    Each component must be a real directory owned by root or by this user, and
    writable by no other account unless the sticky bit stops it renaming our entries.
    """
    if not os.path.isabs(path):
        raise OSError(errno.EINVAL, "chemin relatif")
    current = os.open("/", _DIRECTORY)
    try:
        for part in Path(path).parts[1:]:
            _check_component(current)
            following = os.open(part, _DIRECTORY, dir_fd=current)
            os.close(current)
            current = following
        _check_component(current)
    except BaseException:
        os.close(current)
        raise
    return current


def _check_component(descriptor: int) -> None:
    info = os.fstat(descriptor)
    if info.st_uid not in {0, os.geteuid()} or (
        info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX
    ):
        raise OSError(errno.EPERM, "composant non fiable")


def _tmpfs_mount(path: str) -> bool:
    """Whether ``path`` is itself a tmpfs mount point (memory only, gone at reboot)."""
    try:
        lines = Path(MOUNTINFO).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        fields = line.split(" ")
        if "-" in fields and fields[4] == path and fields[fields.index("-") + 1] == "tmpfs":
            return True
    return False


def _base() -> tuple[int, str, str]:
    """The trusted parent, as a descriptor, its path and the reserved area's name."""
    runtime = f"{RUN_USER}/{os.geteuid()}"
    if _tmpfs_mount(runtime):
        with suppress(OSError):
            descriptor = _trusted(runtime)
            info = os.fstat(descriptor)
            if info.st_uid == os.geteuid() and not info.st_mode & 0o077:
                return descriptor, runtime, AREA
            os.close(descriptor)
    with suppress(OSError):
        descriptor = _trusted(SHARED_TMP)
        if os.fstat(descriptor).st_mode & stat.S_ISVTX:
            return descriptor, SHARED_TMP, f"{AREA}-{os.geteuid()}"
        os.close(descriptor)
    raise PromptTransportError("transport du prompt : aucun répertoire temporaire fiable")


def reserved_area() -> tuple[int, Path]:
    """The directory reserved to this transport: created if needed, this user's, 0700.

    In /tmp another account may have taken the name first: then nothing is written
    and the call is refused (a denial of service, never a disclosure).
    """
    base, path, name = _base()
    try:
        with suppress(FileExistsError):
            os.mkdir(name, 0o700, dir_fd=base)
        area = os.open(name, _DIRECTORY, dir_fd=base)
    except OSError as exc:
        raise PromptTransportError(
            f"transport du prompt : répertoire réservé impossible ({_code(exc)})"
        ) from None
    finally:
        os.close(base)
    info = os.fstat(area)
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        os.close(area)
        raise PromptTransportError("transport du prompt : répertoire réservé non privé")
    os.fchmod(area, 0o700)  # owner bits a restrictive umask may have removed
    return area, Path(path) / name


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


def _remove(area: int, name: str, directory: int) -> None:
    with suppress(FileNotFoundError):
        os.unlink(MESSAGE_NAME, dir_fd=directory)
    os.rmdir(name, dir_fd=area)


def _leftover(directory: int) -> bool:
    """A call directory of a dead invocation: this user's, 0700, unlocked, our layout."""
    info = os.fstat(directory)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        return False
    if time.time() - info.st_ctime < STALE_AFTER_SECONDS:
        return False
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False  # held: an invocation is still using it
    names = os.listdir(directory)
    if any(name != MESSAGE_NAME for name in names):
        return False
    if names:
        child = os.stat(MESSAGE_NAME, dir_fd=directory, follow_symlinks=False)
        return stat.S_ISREG(child.st_mode) and child.st_uid == os.geteuid()
    return True


def remove_leftovers(area: int) -> int:
    """Remove dead call directories inside the reserved area; never anything else."""
    removed = 0
    for name in os.listdir(area):
        if not name.startswith(PREFIX):
            continue
        try:
            directory = os.open(name, _DIRECTORY, dir_fd=area)
        except OSError:
            continue  # vanished, not a directory, or a symbolic link
        try:
            if _leftover(directory):
                _remove(area, name, directory)
                removed += 1
        except OSError:
            pass
        finally:
            os.close(directory)
    return removed


def _prepare(area: int, name: str, data: bytes) -> int:
    """Create the call directory and its file; return the locked directory descriptor."""
    os.mkdir(name, 0o700, dir_fd=area)  # exclusive: an existing name is an error
    directory = -1
    try:
        directory = os.open(name, _DIRECTORY, dir_fd=area)
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.fchmod(directory, 0o700)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise OSError(errno.EPERM, "répertoire non privé")
        handle = os.open(MESSAGE_NAME, _NEW_FILE, 0o600, dir_fd=directory)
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
        return directory
    except BaseException:
        # Any interruption, KeyboardInterrupt included: remove what exists, then
        # re-raise the first error unchanged.
        if directory >= 0:
            with suppress(OSError):
                _remove(area, name, directory)
            os.close(directory)
        else:
            with suppress(OSError):
                os.rmdir(name, dir_fd=area)
        raise


@contextmanager
def message_file(prompt: str) -> Iterator[Path]:
    """Yield the path of a private file holding exactly ``prompt``, then remove it.

    Any failure before the yield raises PromptTransportError (an interruption is
    re-raised as is) and launches nothing. A cleanup failure is logged without any
    content and never replaces the error of the turn; the next call retries it.
    """
    data = _encoded(prompt)
    area, area_path = reserved_area()
    name = PREFIX + secrets.token_hex(16)
    try:
        remove_leftovers(area)
        try:
            directory = _prepare(area, name, data)
        except OSError as exc:
            raise PromptTransportError(
                f"transport du prompt : préparation impossible ({_code(exc)})"
            ) from None
        try:
            yield area_path / name / MESSAGE_NAME
        finally:
            try:
                _remove(area, name, directory)
            except OSError as exc:
                LOGGER.warning(
                    "transport du prompt : répertoire %s non supprimé (%s) ; nouvel essai "
                    "au prochain appel", area_path / name, _code(exc),
                )
            finally:
                os.close(directory)
    finally:
        os.close(area)
