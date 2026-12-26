"""GitHub and Notion tokens of the native conversations (G05-T5d, D-G05-T5D-01).

Each token is one private file in ``state/remote-tokens``. Only the detached process of an
operation that a person has just approved opens it, for the time of that operation
(``holding``). It is never put in an environment, an argument, a log or an answer: the
Gateway and the models do not receive it. This is not an isolation between two programs of
the same Unix account.

The Atelier and the command line keep their own way: the operator's environment variables.

``set`` types a token in a terminal, without echo. ``status`` never opens a file.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import os
import re
import stat
import sys
from collections.abc import Iterator
from pathlib import Path

FOLDER = Path("state/remote-tokens")
# File -> name by which the engines ask for it.
KINDS = {
    "github-lecture": "GITHUB_TOKEN", "github-ecriture": "GITHUB_TOKEN",
    "notion-lecture": "NOTION_API_TOKEN", "notion-ecriture": "NOTION_WRITE_TOKEN",
}
# No space nor line break: an HTTP library quotes a header it refuses.
_TOKEN = re.compile(r"[A-Za-z0-9_-]{20,255}")
_held: dict[str, str] = {}


def current(name: str) -> str:
    """The token of the running operation, else the operator's own environment."""
    return _held[name] if name in _held else os.environ.get(name, "").strip()


def clean(text: str) -> str:
    """A message without any token held now, whatever a server or a library put in it."""
    for value in filter(None, _held.values()):
        text = text.replace(value, "[jeton]")
    return text


def _folder(runtime: Path, *, create: bool = False) -> Path:
    folder = runtime / FOLDER
    if any(path.is_symlink() for path in (runtime, folder.parent, folder)):
        raise ValueError("jetons : dossier lié refusé")
    if create:
        folder.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with contextlib.suppress(FileExistsError):
            folder.mkdir(mode=0o700)
    info = os.stat(folder, follow_symlinks=False)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("jetons : dossier non privé (0700 requis)")
    return folder


def _private(info: os.stat_result) -> bool:
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o077 and info.st_nlink == 1)


def state(runtime: Path, kind: str) -> str:
    """``présent``, ``absent`` or ``refusé``, without opening the file."""
    try:
        info = os.stat(_folder(runtime) / kind, follow_symlinks=False)
    except FileNotFoundError:
        return "absent"
    except (OSError, ValueError):
        return "refusé (droits du dossier)"
    return "présent" if _private(info) else "refusé (droits du fichier)"


def _read(runtime: Path, kind: str) -> str | None:
    try:
        fd = os.open(_folder(runtime) / kind, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError(f"jeton {kind} illisible") from exc
    try:
        if not _private(os.fstat(fd)):
            raise ValueError(f"jeton {kind} refusé : fichier privé (0600) requis")
        raw = os.read(fd, 1000)
    finally:
        os.close(fd)
    value = raw.decode("ascii", "replace").removesuffix("\n")
    if _TOKEN.fullmatch(value) is None:
        raise ValueError(f"jeton {kind} mal formé")
    return value


@contextlib.contextmanager
def holding(runtime: Path, required: tuple[str, ...], optional: tuple[str, ...] = ()
            ) -> Iterator[None]:
    """Give the engines these tokens, and these only, until the end of the block."""
    found: dict[str, str] = dict.fromkeys(KINDS.values(), "")
    for kind in (*required, *optional):
        value = _read(runtime, kind)
        if value is None and kind in required:
            raise ValueError(f"jeton {kind} absent : enregistrez-le dans un terminal avec "
                             f"scripts/linux/27_remote_tokens.sh set {kind}")
        found[KINDS[kind]] = value or ""
    _held.update(found)
    try:
        yield
    finally:
        _held.clear()


def store(runtime: Path, kind: str, value: str) -> None:
    if kind not in KINDS:
        raise ValueError("nom de jeton inconnu")
    if _TOKEN.fullmatch(value) is None:
        raise ValueError("jeton mal formé : rien n'est enregistré")
    path = _folder(runtime, create=True) / kind
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(value + "\n")
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clawfedora-remote-tokens")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("status")
    for name in ("set", "remove"):
        actions.add_parser(name).add_argument("kind", choices=sorted(KINDS))
    args = parser.parse_args(argv)
    runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
    try:
        if args.action == "set":
            if not sys.stdin.isatty():
                raise ValueError("un terminal est requis : le jeton se tape, il ne se passe pas")
            store(runtime, args.kind, getpass.getpass(f"Jeton {args.kind} (rien ne s'affiche) : "))
        elif args.action == "remove":
            with contextlib.suppress(FileNotFoundError):
                (_folder(runtime) / args.kind).unlink(missing_ok=True)
        for kind in KINDS:
            print(f"{kind}: {state(runtime, kind)}")
    except (OSError, ValueError) as exc:
        print(f"Refusé : {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
