"""Inventory published npm archives without installation, execution or disk extraction."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import re
import tarfile
from pathlib import Path
from typing import Any

MAX_COMPRESSED = 256 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
MAX_MEMBERS = 100_000
MAX_TEXT = 32 * 1024 * 1024
MAX_MANIFEST = 256 * 1024
TEXT_SUFFIXES = {
    ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx",
    ".json", ".sh", ".bash", ".ps1", ".cmd",
}
TARGETS = {
    "openclaw": "node_modules/openclaw",
    "@openclaw/parallel-plugin": "node_modules/@openclaw/parallel-plugin",
}
TOKENS = {
    "npm": re.compile(rb"(?<![A-Za-z0-9_])npm(?![A-Za-z0-9_])", re.I),
    "npx": re.compile(rb"(?<![A-Za-z0-9_])npx(?![A-Za-z0-9_])", re.I),
    "npm_package_path": re.compile(rb"npm[/\\]package\.json", re.I),
    "npm_cli_path": re.compile(rb"(?:npm|npx)-cli\.js", re.I),
}
TAR_MANIFEST = re.compile(r"package/(?:[^/]+/)*node_modules/tar/package\.json\Z")
NPM_MANIFEST = re.compile(r"package/(?:[^/]+/)*node_modules/npm/package\.json\Z")
INTEGRITY = re.compile(r"sha512-[A-Za-z0-9+/]{86}==\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")


class BoundedReader:
    def __init__(self, stream: Any) -> None:
        self.stream = stream
        self.total = 0

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            raise ValueError("unbounded read refused")
        data = self.stream.read(min(size, MAX_EXPANDED - self.total + 1))
        self.total += len(data)
        if self.total > MAX_EXPANDED:
            raise ValueError("expanded budget exceeded")
        return data


def manifest(data: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    obj = json.loads(data, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("manifest must be an object")
    return obj


def inspect(path: Path, name: str, version: str, integrity: str) -> dict[str, Any]:
    if name not in TARGETS or VERSION.fullmatch(version) is None:
        raise ValueError("unknown package or version")
    if INTEGRITY.fullmatch(integrity) is None:
        raise ValueError("invalid integrity")
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular archive required")
    if not 0 < path.stat().st_size <= MAX_COMPRESSED:
        raise ValueError("compressed budget exceeded")
    seen: set[str] = set()
    references: list[dict[str, Any]] = []
    copies: list[dict[str, str]] = []
    skipped: list[str] = []
    root: dict[str, Any] | None = None
    scanned = 0
    with path.open("rb") as raw:
        digest = hashlib.sha512()
        size = 0
        while chunk := raw.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_COMPRESSED:
                raise ValueError("compressed budget exceeded")
            digest.update(chunk)
        actual = "sha512-" + base64.b64encode(digest.digest()).decode("ascii")
        if actual != integrity:
            raise ValueError("archive integrity mismatch")
        raw.seek(0)
        with gzip.GzipFile(fileobj=raw) as compressed:
            reader = BoundedReader(compressed)
            with tarfile.open(fileobj=reader, mode="r|") as archive:
                for member in archive:
                    entry = member.name
                    if (
                        len(seen) >= MAX_MEMBERS or entry in seen or len(entry) > 1024
                        or entry.split("/")[0] != "package"
                        or any(part in {"", ".", ".."} for part in entry.split("/"))
                        or "\\" in entry
                    ):
                        raise ValueError("noncanonical or duplicate archive entry")
                    seen.add(entry)
                    is_root = entry == "package/package.json"
                    is_npm = NPM_MANIFEST.fullmatch(entry) is not None
                    is_tar = TAR_MANIFEST.fullmatch(entry) is not None
                    is_manifest = is_root or is_npm or is_tar
                    if member.isdir() and not is_manifest:
                        continue
                    if not member.isfile():
                        if is_manifest:
                            raise ValueError("nonregular package manifest")
                        skipped.append(entry)
                        continue
                    if is_manifest and not 0 < member.size <= MAX_MANIFEST:
                        raise ValueError("manifest budget exceeded")
                    if not is_manifest and (
                        Path(entry).suffix.lower() not in TEXT_SUFFIXES
                        or member.size > MAX_TEXT
                    ):
                        skipped.append(entry)
                        continue
                    handle = archive.extractfile(member)
                    if handle is None:
                        raise ValueError("missing regular file")
                    with handle:
                        data = handle.read(member.size + 1)
                    if len(data) != member.size:
                        raise ValueError("truncated member")
                    scanned += 1
                    if is_manifest:
                        info = manifest(data)
                        if is_root:
                            if info.get("name") != name or info.get("version") != version:
                                raise ValueError("package identity mismatch")
                            root = info
                        else:
                            expected = "npm" if is_npm else "tar"
                            found = info.get("version")
                            if (
                                info.get("name") != expected or not isinstance(found, str)
                                or VERSION.fullmatch(found) is None
                            ):
                                raise ValueError("bundled package identity mismatch")
                            copies.append({"path": entry, "name": expected, "version": found})
                    counts = {
                        key: sum(1 for _ in pattern.finditer(data))
                        for key, pattern in TOKENS.items()
                    }
                    if any(counts.values()):
                        references.append({"path": entry, "matches": counts})
            # Consume remaining compressed data and validate the gzip trailer within budget.
            while reader.read(1024 * 1024):
                pass
    if root is None:
        raise ValueError("root manifest missing")
    declarations: dict[str, dict[str, Any]] = {}
    for key in ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies"):
        deps = root.get(key, {})
        if not isinstance(deps, dict):
            raise ValueError("dependency declarations must be an object")
        declarations[key] = {dep: deps[dep] for dep in ("npm", "npx", "tar") if dep in deps}
    return {
        "schema": 1,
        "package": name,
        "version": version,
        "archive_integrity": actual,
        "assessment": "INVENTORY_ONLY_REQUIRES_REVIEW",
        "members_inspected": len(seen),
        "text_members_scanned": scanned,
        "reference_files": references,
        "unscanned_members": skipped,
        "declared_dependencies": declarations,
        "bundled_npm_tar_manifests": copies,
        "archive_extracted": False,
        "package_executed": False,
        "compatibility_tested": False,
        "deployment_approved": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--package", choices=sorted(TARGETS), required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        lock = manifest(args.lock.read_bytes())
        pin = lock["packages"][TARGETS[args.package]]
        report = inspect(args.archive, args.package, pin["version"], pin["integrity"])
        args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    except (OSError, EOFError, ValueError, TypeError, KeyError, tarfile.TarError, RecursionError):
        print("PUBLISHED_ARCHIVE_INVENTORY=REFUSED")
        return 2
    print(json.dumps({
        "package": report["package"],
        "assessment": report["assessment"],
        "members_inspected": report["members_inspected"],
        "reference_files": len(report["reference_files"]),
        "unscanned_members": len(report["unscanned_members"]),
        "declared_dependencies": report["declared_dependencies"],
        "bundled_npm_tar_manifests": report["bundled_npm_tar_manifests"],
        "deployment_approved": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
