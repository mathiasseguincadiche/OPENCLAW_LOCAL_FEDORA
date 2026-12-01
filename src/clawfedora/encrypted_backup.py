"""Operator-only encrypted copies of existing backups using the optional age CLI."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from clawfedora.lifecycle import restore_backup


def _regular(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("fichier absent ou lié")


def _new_output(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError("destination déjà présente")
    if not path.parent.is_dir():
        raise ValueError("répertoire de destination absent")


def _age(source: Path, output: Path, arguments: list[str]) -> None:
    executable = shutil.which("age")
    if executable is None:
        raise ValueError("age absent ; installation opérateur requise")
    with source.open("rb") as incoming, output.open("xb") as outgoing:
        output.chmod(0o600)
        result = subprocess.run(
            [executable, *arguments],
            stdin=incoming,
            stdout=outgoing,
            stderr=subprocess.DEVNULL,
            timeout=900,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("age a refusé la transformation")
        outgoing.flush()
        os.fsync(outgoing.fileno())
    if not output.stat().st_size:
        raise ValueError("sortie age vide")


def encrypt_copy(archive: Path, output: Path, recipient: str) -> Path:
    """Verify an immutable private copy before encryption; never replace the original."""
    _regular(archive)
    _new_output(output)
    if not re.fullmatch(r"age1[0-9a-z]{58}", recipient):
        raise ValueError("destinataire age natif requis")
    if not output.name.endswith(".tar.gz.age"):
        raise ValueError("extension .tar.gz.age requise")
    # Keep plaintext staging next to the original, not on the external destination.
    with tempfile.TemporaryDirectory(prefix=".clawfedora-encrypt-", dir=archive.parent) as tmp:
        snapshot = Path(tmp) / "backup.tar.gz"
        shutil.copyfile(archive, snapshot)
        snapshot.chmod(0o600)
        restore_backup(snapshot, Path(tmp) / "verified")
        with tempfile.TemporaryDirectory(
            prefix=".clawfedora-encrypted-", dir=output.parent
        ) as encrypted_dir:
            pending = Path(encrypted_dir) / "ciphertext"
            _age(snapshot, pending, ["--encrypt", "--recipient", recipient])
            # Atomic publication without replacement, on a filesystem supporting hard links.
            os.link(pending, output)
    return output


def restore_encrypted(archive: Path, identity: Path, destination: Path) -> Path:
    """Decrypt privately, then use the same verified restore path as plain archives."""
    _regular(archive)
    _regular(identity)
    if identity.stat().st_mode & 0o077:
        raise ValueError("identité age non privée")
    if identity.stat().st_size > 8192:
        raise ValueError("identité age hors limites")
    keys = [
        line.strip()
        for line in identity.read_text(encoding="ascii").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if len(keys) != 1 or re.fullmatch(r"AGE-SECRET-KEY-1[0-9A-Z]{58}", keys[0]) is None:
        raise ValueError("identité age native unique requise")
    if destination.is_symlink() or (
        destination.exists() and (not destination.is_dir() or any(destination.iterdir()))
    ):
        raise ValueError("destination doit être vide et non liée")
    if not destination.parent.is_dir():
        raise ValueError("répertoire de destination absent")
    with tempfile.TemporaryDirectory(
        prefix=".clawfedora-decrypt-", dir=destination.parent
    ) as tmp:
        plaintext = Path(tmp) / "backup.tar.gz"
        _age(archive, plaintext, ["--decrypt", "--identity", str(identity.resolve())])
        return restore_backup(plaintext, destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copies chiffrées de sauvegardes (opérateur)")
    sub = parser.add_subparsers(dest="action", required=True)
    encrypt = sub.add_parser("encrypt")
    encrypt.add_argument("archive", type=Path)
    encrypt.add_argument("output", type=Path)
    encrypt.add_argument("--recipient", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("archive", type=Path)
    restore.add_argument("destination", type=Path)
    restore.add_argument("--identity", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "encrypt":
            encrypt_copy(args.archive, args.output, args.recipient)
            print("ENCRYPTED_COPY=CREATED")
        else:
            restore_encrypted(args.archive, args.identity, args.destination)
            print("ENCRYPTED_RESTORE=VERIFIED")
    except (ValueError, OSError, subprocess.TimeoutExpired):
        # Do not publish paths, identities or external diagnostic output.
        print("ENCRYPTED_BACKUP=REFUSED")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
