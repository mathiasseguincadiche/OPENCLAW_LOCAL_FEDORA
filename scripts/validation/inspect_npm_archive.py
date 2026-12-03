"""Inspect pinned npm archive bytes without extraction or JavaScript execution."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
from typing import Any

MAX_COMPRESSED = 16_000_000
MAX_EXPANDED = 64_000_000
MAX_MEMBERS = 30_000
MAX_MANIFEST = 256_000
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
INTEGRITY = re.compile(r"sha512-[A-Za-z0-9+/]{86}==\Z")
TAR_MANIFEST = re.compile(r"package/(?:[^/]+/)*node_modules/tar/package\.json\Z")
DIRECT_TAR = "package/node_modules/tar/package.json"
MIN_REVIEWABLE = (8, 0, 5)


def _json(raw: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("manifest JSON dupliqué")
            result[key] = value
        return result

    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("manifest JSON invalide")
    return obj


def _version(value: object) -> tuple[int, ...]:
    if not isinstance(value, str) or VERSION.fullmatch(value) is None:
        raise ValueError("version stable canonique requise")
    return tuple(int(part) for part in value.split("."))


def inspect(raw: bytes, version: str, integrity: str) -> dict[str, Any]:
    _version(version)
    if not isinstance(integrity, str) or INTEGRITY.fullmatch(integrity) is None:
        raise ValueError("intégrité SHA-512 requise")
    if not 0 < len(raw) <= MAX_COMPRESSED:
        raise ValueError("archive compressée hors limites")
    computed = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii")
    if computed != integrity:
        raise ValueError("intégrité archive divergente")
    # Hash first. Decompression has a hard output budget; no extract/extractall.
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        expanded = stream.read(MAX_EXPANDED + 1)
    if len(expanded) > MAX_EXPANDED:
        raise ValueError("archive décompressée hors limites")

    manifests: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(expanded), mode="r:") as archive:
        for member in archive:
            name = member.name
            if (
                len(seen) >= MAX_MEMBERS or name in seen or len(name) > 1024
                or name.split("/")[0] != "package"
                or any(part in {"", ".", ".."} for part in name.split("/"))
                or "\\" in name
            ):
                raise ValueError("entrée archive non canonique ou dupliquée")
            seen.add(name)
            # Other members are never materialized or followed.
            if name != "package/package.json" and TAR_MANIFEST.fullmatch(name) is None:
                continue
            if not member.isfile() or not 0 < member.size <= MAX_MANIFEST:
                raise ValueError("manifest archive non régulier ou hors limites")
            handle = archive.extractfile(member)
            if handle is None:
                raise ValueError("manifest archive absent")
            with handle:
                manifests[name] = _json(handle.read(MAX_MANIFEST + 1))

    npm = manifests.pop("package/package.json", {})
    if npm.get("name") != "npm" or npm.get("version") != version:
        raise ValueError("identité npm divergente")
    dependencies = npm.get("dependencies")
    bundled = npm.get("bundleDependencies", npm.get("bundledDependencies"))
    if (
        not isinstance(dependencies, dict) or not isinstance(dependencies.get("tar"), str)
        or not isinstance(bundled, list) or "tar" not in bundled
        or DIRECT_TAR not in manifests
    ):
        raise ValueError("copie tar directe absente ou non déclarée : revue requise")
    copies = []
    reviewable = True
    for name, metadata in sorted(manifests.items()):
        if metadata.get("name") != "tar":
            raise ValueError("identité tar divergente")
        tar_version = _version(metadata.get("version"))
        reviewable = reviewable and tar_version >= MIN_REVIEWABLE
        copies.append({"path": name, "version": metadata["version"]})
    return {
        "schema": 1,
        "npm_version": version,
        "archive_integrity": computed,
        "tar_dependency": dependencies["tar"],
        "tar_copies": copies,
        "assessment": "CANDIDATE_REQUIRES_AUDIT" if reviewable else "BLOCKED_TAR_VERSION",
        "members_inspected": len(seen),
        "archive_extracted": False,
        "package_executed": False,
        "strict_audit": "NOT_RUN",
        "deployment_approved": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--integrity", required=True)
    args = parser.parse_args(argv)
    try:
        if args.archive.is_symlink() or not args.archive.is_file():
            raise ValueError("archive régulière non liée requise")
        with args.archive.open("rb") as stream:
            raw = stream.read(MAX_COMPRESSED + 1)
        report = inspect(raw, args.version, args.integrity)
    except (OSError, EOFError, ValueError, tarfile.TarError, RecursionError):
        print("NPM_ARCHIVE_INSPECTION=REFUSED")
        return 2
    print(json.dumps(report, sort_keys=True))
    # A successful inspection can establish BLOCKED, never authorize deployment.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
