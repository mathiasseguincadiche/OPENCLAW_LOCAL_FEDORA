"""G05-T6b: which interface is used every day, the Atelier (default) or OpenClaw alone.

``native`` means that the Control UI, through the local relay, and the terminal are the only
daily surfaces: the Atelier does not start and the Gateway's HTTP chat endpoint stays closed.
``atelier`` is the former state. Going from one to the other deletes no data: the
conversations, their archive and the Atelier's code all stay. ``scripts/linux/29_bascule.sh``
is the only caller that changes it.

The marker is a choice, not a proof: ``native_checks`` observes what really answers.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import stat
import sys
from http.client import HTTPConnection, HTTPException
from pathlib import Path

MARKER = Path("state/daily-surface/native-only.enabled")
APPROVAL = "openclaw-only-v1"
ATELIER_PORT = 18890
RELAY = ("10.77.0.2", 18790)  # the daily address of config/relay; kept equal by a test


def _folder(runtime: Path) -> Path:
    folder = runtime / MARKER.parent
    if any(path.is_symlink() for path in (runtime, folder.parent, folder)):
        raise ValueError("choix de l'interface dans un dossier lié")
    return folder


def native_only(runtime: Path) -> bool:
    """Read the private marker; an altered one is refused, never read as either choice."""
    _folder(runtime)
    try:
        fd = os.open(runtime / MARKER, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise ValueError("choix de l'interface illisible ou lié") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError("choix de l'interface non privé ou invalide")
        value = os.read(fd, 129)
    finally:
        os.close(fd)
    if value != (APPROVAL + "\n").encode():
        raise ValueError("choix de l'interface non reconnu")
    return True


def set_native(runtime: Path) -> None:
    marker = runtime / ".openclaw-fedora-runtime"
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("runtime géré requis")
    if native_only(runtime):
        return
    folder = _folder(runtime)
    folder.mkdir(mode=0o700, exist_ok=True)
    folder.chmod(0o700)
    fd = os.open(runtime / MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(APPROVAL + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def set_atelier(runtime: Path) -> None:
    """The way back stays open even with an altered marker: only that one entry goes."""
    _folder(runtime)
    (runtime / MARKER).unlink(missing_ok=True)


def _relay_answers() -> bool:
    """``/healthz`` through the relay's daily address: the Gateway is reached, no more."""
    client = HTTPConnection(*RELAY, timeout=5)  # no proxy setting, no redirect followed
    try:
        client.request("GET", "/healthz")
        return client.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        client.close()


def _atelier_listens() -> bool:
    try:
        socket.create_connection(("127.0.0.1", ATELIER_PORT), timeout=3).close()
    except OSError:
        return False
    return True


def native_checks() -> dict[str, bool]:
    """What the reception commands look at when OpenClaw is the only daily interface."""
    return {"openclaw-relay": _relay_answers(), "atelier-stopped": not _atelier_listens()}


def precheck(runtime: Path) -> None:
    """Every refusal that the configuration can tell, before anything is changed."""
    from clawfedora.native_stream import _private_config, opted_in
    from clawfedora.relay import state

    if native_only(runtime):
        raise ValueError("OpenClaw est déjà la seule interface quotidienne")
    if opted_in(runtime):
        raise ValueError("le streaming de l'Atelier est activé ; le retirer d'abord "
                         "(docs/STREAMING_SSE_PREPARATION.md)")
    config = _private_config(runtime)
    if state(config) != "on":
        raise ValueError("le relais du navigateur n'est pas activé : "
                         "./menu.sh --action relay-enable")
    chat = config["gateway"].get("http", {}).get("endpoints", {}).get("chatCompletions", {})
    if chat.get("enabled") is not False:
        raise ValueError("l'API de discussion du Gateway n'est pas fermée : "
                         "./menu.sh --action configure-openclaw")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("state", "precheck", "native", "atelier", "ready"))
    parser.add_argument("runtime", type=Path, nargs="?")
    args = parser.parse_args(argv)
    try:
        if args.action == "ready":  # the answer of ``atelier-history check``, on stdin
            if json.load(sys.stdin).get("verdict") != "READY":
                raise ValueError("archive des discussions incomplète")
            return 0
        if args.runtime is None:
            parser.error("dossier du runtime requis")
        if args.action == "state":
            print("native" if native_only(args.runtime) else "atelier")
        elif args.action == "precheck":
            precheck(args.runtime)
        elif args.action == "native":
            set_native(args.runtime)
        else:
            set_atelier(args.runtime)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"DAILY_SURFACE=REFUSED : {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
