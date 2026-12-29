"""Verify the frozen experimental lock and inspect a rebuilt npm runtime archive."""
from __future__ import annotations

import argparse
import json
import runpy
import tarfile
from pathlib import Path
from typing import Any

LOCK_INTEGRITY = (
    "sha512-mmWnlUvc0Yd3Cg2LKK8wGEao0eBLcBqSYuqs4QAYuy5Hl/9GjPBJxdwY9qQfQSkCL"
    "xEb+qjaIC2JwzoFVm0uVw=="
)
RUNTIME_PATHS = {
    "lib/utils/tar.js": "lib/utils/tar.js",
    "node_modules/pacote/lib/dir.js": "node_modules/pacote/lib/dir.js",
    "node_modules/pacote/lib/fetcher.js": "node_modules/pacote/lib/fetcher.js",
    "node_modules/node-gyp/lib/install.js": "node_modules/node-gyp/lib/install.js",
    "workspaces/libnpmdiff/lib/untar.js": "node_modules/libnpmdiff/lib/untar.js",
    "workspaces/libnpmdiff/lib/tarball.js": "node_modules/libnpmdiff/lib/tarball.js",
    "lib/commands/init.js": "lib/commands/init.js",
}
REMOVED = ("init-package-json", "promzard")


def helper(name: str) -> dict[str, Any]:
    return runpy.run_path(str(Path(__file__).with_name(name)))


def frozen_lock(root: Path, evidence: Path) -> None:
    lock = helper("regenerate_npm_tar8_lock.py")
    path = root / "package-lock.json"
    if lock["integrity"](path) != LOCK_INTEGRITY:
        raise ValueError("experimental lock differs from the reviewed regenerated lock")
    inputs = lock["read_json"](evidence / "local-inputs.json")
    lock["validate"](lock["read_json"](path), inputs)
    for artifact in inputs.values():
        local = root / artifact["spec"].removeprefix("file:")
        if lock["integrity"](local) != artifact["derived_integrity"]:
            raise ValueError("derived input integrity mismatch")


def inventory(root: Path) -> dict[str, str]:
    result = {}
    for manifest in sorted((root / "node_modules").rglob("package.json")):
        rel = manifest.relative_to(root).parts
        parent = rel[:-1]
        if len(parent) < 2:
            continue
        direct = parent[-2] == "node_modules"
        scoped = len(parent) >= 3 and parent[-3] == "node_modules" and parent[-2].startswith("@")
        if not (direct or scoped):
            continue
        data = json.loads(manifest.read_bytes())
        if data.get("name") == "tar":
            if data.get("version") != "8.1.12":
                raise ValueError("unexpected bundled tar version")
            result[manifest.relative_to(root).as_posix()] = data["version"]
    if result != {"node_modules/tar/package.json": "8.1.12"}:
        raise ValueError("unexpected bundled tar inventory")
    if any(p.name in REMOVED for p in (root / "node_modules").rglob("*") if p.is_dir()):
        raise ValueError("removed npm init dependency is still bundled")
    return result


def fixed_copies(root: Path) -> None:
    """The bundle holds the four fixed packages once each, at the reviewed versions."""
    paths = helper("audit_npm_tar8_archive.py")["package_paths"](root)[1:]
    helper("regenerate_npm_tar8_lock.py")["fixed_copies"](
        (path.parent.relative_to(root).as_posix(), json.loads(path.read_bytes())["version"])
        for path in paths
    )


def verify_runtime(root: Path, evidence: Path) -> None:
    stage = helper("stage_npm_tar8_source.py")
    report = json.loads((evidence / "report.json").read_bytes())
    changes = {item["path"]: item["after_sha256"] for item in report["changes"]}
    for original, runtime in RUNTIME_PATHS.items():
        path = root / runtime
        if stage["sha256"](path.read_bytes()) != changes[original]:
            raise ValueError(f"rebuilt source mismatch: {runtime}")
    inventory(root)
    fixed_copies(root)
    manifest = json.loads((root / "package.json").read_bytes())
    if (manifest["name"], manifest["version"]) != ("npm", "12.2.3"):
        raise ValueError("unexpected rebuilt npm identity")
    for name in ("npm-cli.js", "npx-cli.js"):
        if not (root / "bin" / name).is_file():
            raise ValueError(f"missing CLI: {name}")


def inspect_archive(archive: Path, target: Path, evidence: Path, *, portable: bool = False) -> None:
    lock = helper("regenerate_npm_tar8_lock.py")
    unpacker = helper("prepare_npm_tar8_prototype.py")
    digest = lock["integrity"](archive)
    unpacker["unpack"](archive, target, digest, "npm", "12.2.3")
    verify_runtime(target, evidence)
    manifest = lock["read_json"](target / "package.json")
    inputs = lock["read_json"](evidence / "local-inputs.json")
    for name, artifact in inputs.items():
        spec = artifact["spec"]
        declaration = artifact["version"] if portable else spec
        if (
            manifest["dependencies"][name] != declaration
            or name not in manifest["bundleDependencies"]
        ):
            raise ValueError("unexpected archive dependency declaration")
        if lock["integrity"](target / spec.removeprefix("file:")) != artifact["derived_integrity"]:
            raise ValueError("archive missing verified local input")
        installed = lock["read_json"](target / "node_modules" / name / "package.json")
        if (installed["version"] != artifact["version"]
                or installed["dependencies"]["tar"] != "8.1.12"):
            raise ValueError("archive derived consumer mismatch")
    with tarfile.open(archive, "r:gz") as packed:
        for name in ("npm-cli.js", "npx-cli.js"):
            entry = packed.getmember("package/bin/" + name)
            if not entry.isfile() or not entry.mode & 0o111:
                raise ValueError("CLI is not executable in archive")
    report = {
        "schema": 1,
        "assessment": "EXPERIMENTAL_RUNTIME_ARCHIVE_REQUIRES_SMOKE_AND_AUDIT",
        "archive_integrity": digest,
        "portable": portable,
        "archive_bytes": archive.stat().st_size,
        "tar_inventory": inventory(target),
        "source_lock_integrity": LOCK_INTEGRITY,
        "rebuilt": True,
        "registry_installability_qualified": False,
        "strict_audit": "NOT_RUN",
        "deployment_approved": False,
    }
    (evidence / "build-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("lock", "runtime", "archive", "portable-archive"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.mode == "lock":
        frozen_lock(args.source, args.evidence)
    elif args.mode == "runtime":
        verify_runtime(args.source, args.evidence)
    else:
        if args.archive is None:
            parser.error("--archive required")
        inspect_archive(
            args.archive, args.source, args.evidence, portable=args.mode == "portable-archive",
        )
