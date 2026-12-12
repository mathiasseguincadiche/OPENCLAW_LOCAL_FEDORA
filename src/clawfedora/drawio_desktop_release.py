"""Read-only operator verification of the pinned upstream Draw.io Desktop RPM."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from clawfedora.storage import REPO_ROOT

MAX_RPM = 300_000_000


def verify_rpm(path: Path, lock: dict[str, Any]) -> dict[str, Any]:
    """Verify local bytes; never install, execute or extract the RPM."""
    asset = lock["asset"]
    tag = lock["tag"]
    if (
        lock.get("schema") != 1
        or lock.get("assessment") != "UPSTREAM_RELEASE_METADATA_ONLY"
        or lock.get("repository") != "jgraph/drawio-desktop"
        or lock.get("architecture") != "x86_64"
        or lock.get("format") != "rpm"
        or not isinstance(tag, str)
        or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag)
        or asset["name"] != f"drawio-x86_64-{tag[1:]}.rpm"
        or type(asset["size"]) is not int
        or not 0 < asset["size"] <= MAX_RPM
        or not re.fullmatch(r"[a-f0-9]{64}", asset["sha256"])
    ):
        raise ValueError("Draw.io Desktop : verrou de distribution invalide")
    if path.name != asset["name"]:
        raise ValueError("Draw.io Desktop : nom du RPM divergent")
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("Draw.io Desktop : chemin lié interdit")
    if not path.is_file():
        raise ValueError("Draw.io Desktop : fichier régulier requis")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != asset["size"]:
            raise ValueError("Draw.io Desktop : taille ou type de fichier divergent")
        digest = hashlib.sha256()
        remaining = asset["size"]
        while remaining:
            chunk = handle.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("Draw.io Desktop : lecture incomplète")
            digest.update(chunk)
            remaining -= len(chunk)
        after = os.fstat(handle.fileno())
        if handle.read(1) or (
            before.st_size, before.st_mtime_ns, before.st_ctime_ns
        ) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("Draw.io Desktop : fichier modifié pendant la lecture")
    if digest.hexdigest() != asset["sha256"]:
        raise ValueError("Draw.io Desktop : SHA-256 divergent")
    return {
        "assessment": "PINNED_RPM_BYTES_VERIFIED",
        "tag": tag, "asset": asset["name"], "sha256": digest.hexdigest(),
        "bytes": before.st_size, "signature_verification": "NOT_RUN",
        "installation": "NOT_RUN", "native_rendering": "NOT_TESTED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpm", type=Path)
    args = parser.parse_args()
    try:
        lock_path = REPO_ROOT / "config/drawio/desktop-release-lock.json"
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        report = verify_rpm(args.rpm.absolute(), lock)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"DRAWIO_DESKTOP_REFUSE: {exc}")
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
