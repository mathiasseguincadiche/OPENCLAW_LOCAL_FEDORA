"""Create and verify a reproducible ZIP of the three exact candidate inputs."""
from __future__ import annotations

import argparse
import base64
import hashlib
import runpy
import zipfile
from pathlib import Path

policy = runpy.run_path(str(Path(__file__).with_name("check_npm_tar8_policy.py")))
FILES = {
    "package.json": policy["digests"]()["package.json"],
    "package-lock.json": policy["digests"]()["package-lock.json"],
}
ARCHIVE = "rebuild-inputs/npm-12.2.3.tgz"
ARCHIVE_SRI = policy["closure"]["PORTABLE_ARCHIVE"]
ALL = set(FILES) | {ARCHIVE}


def check(name: str, data: bytes) -> None:
    if name == ARCHIVE:
        sri = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
        if sri != ARCHIVE_SRI:
            raise ValueError("archive digest mismatch")
    elif name not in FILES or hashlib.sha256(data).hexdigest() != FILES[name]:
        raise ValueError("candidate digest mismatch")


def verify_zip(path: Path) -> str:
    with zipfile.ZipFile(path) as packed:
        entries = packed.infolist()
        if len(entries) != len(ALL) or {e.filename for e in entries} != ALL:
            raise ValueError("unexpected ZIP contents")
        for entry in entries:
            if entry.file_size > 16_000_000 or entry.is_dir():
                raise ValueError("unexpected ZIP size or directory")
            check(entry.filename, packed.read(entry))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pack(source: Path, destination: Path) -> str:
    policy["checked"]()
    found = set()
    for path in source.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("unexpected delivery entry")
        if path.is_file():
            found.add(path.relative_to(source).as_posix())
    if found != ALL:
        raise ValueError("unexpected delivery contents")
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as packed:
        for name in sorted(ALL):
            path = source / name
            if path.resolve() != path or path.stat().st_size > 16_000_000:
                raise ValueError("unexpected candidate path or size")
            data = path.read_bytes()
            check(name, data)
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            packed.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    return verify_zip(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pack", "verify"))
    parser.add_argument("zip", type=Path)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.mode == "pack":
        if args.source is None:
            parser.error("--source required")
        digest = pack(args.source.absolute(), args.zip)
    else:
        policy["checked"]()
        digest = verify_zip(args.zip)
    print(f"{digest}  {args.zip.name}")


if __name__ == "__main__":
    main()
