"""Prepare two disposable npm trees for an offline tar API experiment."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import shutil
import tarfile
from pathlib import Path

MAX_COMPRESSED = 16_000_000
MAX_EXPANDED = 64_000_000
MAX_MEMBERS = 30_000
NPM_HASH = (
    "sha512-ovmNRRe76Jvcp1E6iOePQ6H9Zr4XMOrqgfaeGNhtRvP3XSl2Lo/"
    "a9C1N5/jRlLLrsqCem/omgGdZHpZ5a6yn1Q=="
)
TAR_HASH = (
    "sha512-4XjYPYgLAbjmPxcXv/3CNUO3aNJ17yVhYGbGLlI7ZUn"
    "T9BU8Jy24Vs1+6IhLzx3DGPdTom1SNkuvvXblX4CH2w=="
)
SRI = re.compile(r"sha512-[A-Za-z0-9+/]{86}==\Z")


def unpack(archive: Path, target: Path, integrity: str, name: str, version: str) -> None:
    if SRI.fullmatch(integrity) is None:
        raise ValueError("invalid integrity")
    with archive.open("rb") as stream:
        raw = stream.read(MAX_COMPRESSED + 1)
    if not 0 < len(raw) <= MAX_COMPRESSED:
        raise ValueError("compressed size exceeded")
    actual = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
    if actual != integrity:
        raise ValueError("archive integrity mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        expanded = stream.read(MAX_EXPANDED + 1)
    if len(expanded) > MAX_EXPANDED:
        raise ValueError("expanded size exceeded")
    target.mkdir(mode=0o700)
    seen: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(expanded), mode="r:") as packed:
        for member in packed:
            parts = member.name.split("/")
            if (
                len(seen) >= MAX_MEMBERS or member.name in seen
                or len(member.name) > 1024 or parts[0] != "package"
                or any(part in {"", ".", ".."} for part in parts)
                or "\\" in member.name
                or not (member.isdir() or member.isfile())
            ):
                raise ValueError("unsafe archive entry")
            seen.add(member.name)
            dest = target.joinpath(*parts[1:])
            if member.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            if len(parts) < 2:
                raise ValueError("invalid root entry")
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = packed.extractfile(member)
            if data is None:
                raise ValueError("missing file")
            with data, dest.open("xb") as out:
                shutil.copyfileobj(data, out)
    manifest = json.loads((target / "package.json").read_bytes())
    if manifest.get("name") != name or manifest.get("version") != version:
        raise ValueError("archive identity mismatch")


def extraction_fixture(target: Path) -> None:
    """Create a benign local fixture with known bytes, metadata and an internal symlink."""
    files = {
        "package/package.json": json.dumps({
            "name": "clawfedora-extract-fixture",
            "version": "1.0.0",
            "bin": {"clawfedora-fixture": "cli.js"},
        }).encode(),
        "package/cli.js": b'#!/usr/bin/env node\nconsole.log("fixture");\n',
        "package/.gitignore": b"temporary.txt\n",
    }
    with (
        target.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.mode = 0o600
            entry.uid = entry.gid = 12345
            archive.addfile(entry, io.BytesIO(data))
        link = tarfile.TarInfo("package/forbidden-link")
        link.type = tarfile.SYMTYPE
        link.linkname = "cli.js"
        archive.addfile(link)


def header_fixture(target: Path) -> None:
    """Create a small synthetic header archive for offline node-gyp installation."""
    with (
        target.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for name, data in (
            ("node-v24.22.3/include/node/fixture.h", b"#define FIXTURE 1\n"),
            ("node-v24.22.3/include/node/config.gypi", b"{}\n"),
            ("node-v24.22.3/include/node/ignored.txt", b"not a header\n"),
        ):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.mode = 0o644
            archive.addfile(entry, io.BytesIO(data))


def prepare(root: Path, npm: Path, tar: Path, metadata: Path) -> None:
    # Refuse reuse, including existing symlinks. Only touch a new disposable root.
    if root.exists() or root.is_symlink():
        raise ValueError("experiment root already exists")
    info = json.loads(metadata.read_bytes())
    if info.get("name") != "tar" or info.get("version") != "8.1.12":
        raise ValueError("unexpected registry candidate")
    if info.get("dependencies") or info.get("optionalDependencies"):
        raise ValueError("candidate runtime dependencies require separate preparation")
    integrity = info["dist"]["integrity"]
    if integrity != TAR_HASH:
        raise ValueError("candidate registry integrity differs from reviewed pin")
    if info["dist"]["tarball"] != "https://registry.npmjs.org/tar/-/tar-8.1.12.tgz":
        raise ValueError("unexpected registry archive URL")
    root.mkdir(mode=0o700)
    baseline = root / "baseline"
    candidate = root / "candidate"
    unpack(npm, baseline, NPM_HASH, "npm", "12.2.3")
    old = json.loads((baseline / "node_modules/tar/package.json").read_bytes())
    if old.get("version") != "7.5.22":
        raise ValueError("unexpected baseline tar")
    shutil.copytree(baseline, candidate)
    new = root / "tar8"
    unpack(tar, new, integrity, "tar", "8.1.12")
    shutil.rmtree(candidate / "node_modules/tar")
    new.rename(candidate / "node_modules/tar")
    extraction_fixture(root / "independent-fixture.tgz")
    header_fixture(root / "node-header-fixture.tgz")
    report = {
        "npm_integrity_pinned": NPM_HASH,
        "tar_integrity_registry_observed": integrity,
        "baseline_tar": "7.5.22",
        "candidate_tar": "8.1.12",
        "prototype_only": True,
        "rebuild": False,
        "deployment_approved": False,
    }
    (root / "preparation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--npm", type=Path, required=True)
    parser.add_argument("--tar", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.root, args.npm, args.tar, args.metadata)


if __name__ == "__main__":
    main()
