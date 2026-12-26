"""Build and independently verify the portable npm candidate delivery inputs.

This is not a production installer. The pinned original production graph remains
the reference for all packages outside npm; the archive itself is the reference
for the rebuilt bundle. No supplied report authorizes deployment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import runpy
import shutil
import types
from pathlib import Path
from typing import Any


def load(name: str) -> types.SimpleNamespace:
    return types.SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name(name))))


closure = load("qualify_npm_tar8_closure.py")
audit = load("audit_npm_tar8_archive.py")
prototype = load("prepare_npm_tar8_prototype.py")

ARCHIVE_PATH = Path("rebuild-inputs/npm-12.2.3.tgz")
FILES = {Path("package.json"), Path("package-lock.json"), ARCHIVE_PATH}
ROOT = Path(__file__).resolve().parents[2]
# The reviewed digest has one home: the candidate policy.
QUALIFIED_LOCK_SHA256 = json.loads(
    (ROOT / "config/npm-tar8-candidate/policy.json").read_text())["candidate"]["lock_sha256"]


def check_files(source: Path) -> None:
    if source.is_symlink() or source.resolve() != source or not source.is_dir():
        raise ValueError("unapproved delivery root")
    found = set()
    for path in source.rglob("*"):
        rel = path.relative_to(source)
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"unapproved delivery entry: {rel}")
        if path.is_dir() and rel != ARCHIVE_PATH.parent:
            raise ValueError(f"unexpected delivery directory: {rel}")
        if path.is_file():
            found.add(rel)
    if found != FILES:
        raise ValueError("delivery must contain exactly the manifest, lock and pinned archive")


def verify(source: Path, reviewed: Path, evidence: Path) -> dict[str, Any]:
    check_files(source)
    original = closure.read(ROOT / "config/npm-runtime/package-lock.json")
    expected = closure.read(ROOT / "config/npm-runtime/package.json")
    expected["dependencies"]["npm"] = closure.SPEC
    expected["overrides"]["npm"] = "$npm"
    # The independently versioned policy inputs are byte-identical to the
    # delivered inputs; the original registry lock is only a comparison baseline.
    for filename in ("package.json", "package-lock.json"):
        if (source / filename).read_bytes() != (
            ROOT / "config/npm-tar8-candidate" / filename
        ).read_bytes():
            raise ValueError("delivery differs from versioned candidate inputs")
    manifest = closure.read(source / "package.json")
    if manifest != expected:
        raise ValueError("unexpected delivery manifest")
    lock_path = source / "package-lock.json"
    if hashlib.sha256(lock_path.read_bytes()).hexdigest() != QUALIFIED_LOCK_SHA256:
        raise ValueError("delivery lock differs from the qualified candidate lock")
    lock = closure.read(lock_path)
    closure.validate_lock(lock, original, closure.PORTABLE_ARCHIVE)
    prototype.unpack(
        source / ARCHIVE_PATH, reviewed, closure.PORTABLE_ARCHIVE, "npm", "12.2.3",
    )
    # Rebuild the archive inventory from pinned bytes, not a received report.
    npm = closure.NPM
    subtree = {
        key[len(npm) + 1:] if key != npm else "": entry
        for key, entry in lock["packages"].items()
        if key == npm or key.startswith(npm + "/")
    }
    rows = audit.inventory(reviewed, {"packages": subtree})
    for path in audit.package_paths(reviewed):
        closure.check_specs(closure.read(path), {}, consumer=True)
    evidence.mkdir(mode=0o700)
    closure.write(evidence / "portable-archive.json", {
        "baseline_integrity": closure.ARCHIVE,
        "archive_integrity": closure.PORTABLE_ARCHIVE,
        "manifest_versions": closure.PORTABLE_VERSIONS,
    })
    shutil.copyfile(source / "package-lock.json", evidence / "closure-lock.json")
    # Include every locked dependency, not just the current platform.
    locked = [
        {"path": key, "name": key.split("node_modules/")[-1], "version": entry["version"]}
        for key, entry in sorted(lock["packages"].items()) if key
    ]
    for row in locked:
        if not audit.NAME.fullmatch(row["name"]) or not audit.VERSION.fullmatch(row["version"]):
            raise ValueError("noncanonical delivery identity")
    closure.write(evidence / "closure-audit-request.json", audit.payload(locked))
    report = {
        "archive_integrity": closure.PORTABLE_ARCHIVE,
        "lock_sha256": hashlib.sha256((source / "package-lock.json").read_bytes()).hexdigest(),
        "archive_packages": len(rows),
        "locked_entries": len(locked),
        "delivery_verified": True,
        "deployment_approved": False,
    }
    closure.write(evidence / "delivery-verification.json", report)
    print(json.dumps(report, sort_keys=True))
    print("PINNED_RUNTIME_DELIVERY_VERIFICATION=PASS")
    return report


def export(source: Path, destination: Path) -> None:
    # Copy only the input data, never node_modules, caches, state or credentials.
    destination.mkdir(mode=0o700)
    (destination / ARCHIVE_PATH.parent).mkdir(mode=0o700)
    for rel in sorted(FILES):
        item = source / rel
        if not item.is_file() or item.is_symlink() or item.resolve() != item:
            raise ValueError(f"unapproved export input: {rel}")
        shutil.copyfile(item, destination / rel)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    # Do not silently normalize symlink input paths before verification.
    source = args.source.absolute()
    if args.mode == "export":
        export(source, args.destination.absolute())
    else:
        if args.evidence is None:
            parser.error("--evidence required")
        verify(source, args.destination.absolute(), args.evidence.absolute())


if __name__ == "__main__":
    main()
