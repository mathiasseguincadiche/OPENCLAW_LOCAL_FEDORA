"""Generate and validate an experimental npm lock with traceable local inputs."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import runpy
import shutil
import tarfile
from pathlib import Path
from typing import Any

TAR_VERSION = "8.1.1"
TAR_INTEGRITY = (
    "sha512-PKbN6g5KthXDjceiEVoYuwBoa0rZmZL6McGUgGwypU/"
    "kS8YEiZdY4ySgvx1y0g/zS4JP9OR5vQMFnfKnf0FyiA=="
)
CONSUMERS = {
    "pacote": ("22.0.1", ("package.json", "lib/dir.js", "lib/fetcher.js")),
    "node-gyp": ("13.0.0", ("package.json", "lib/install.js")),
}


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def integrity(path: Path) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()


def local_spec(name: str, version: str) -> str:
    return f"file:rebuild-inputs/{name}-{version}.tgz"


def pack(tree: Path, target: Path, modes: dict[str, int]) -> None:
    """Create reproducible regular-file-only archives, preserving executable bits."""
    with (
        target.open("xb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for path in sorted(tree.rglob("*")):
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError("unexpected derived archive entry")
            if path.is_dir():
                continue
            name = "package/" + path.relative_to(tree).as_posix()
            entry = tarfile.TarInfo(name)
            entry.mode = modes[name] & 0o777
            entry.size = path.stat().st_size
            with path.open("rb") as stream:
                archive.addfile(entry, stream)


def prepare(root: Path, downloads: Path, evidence: Path) -> None:
    staging = runpy.run_path(str(Path(__file__).with_name("stage_npm_tar8_source.py")))
    unpacker = runpy.run_path(str(Path(__file__).with_name("prepare_npm_tar8_prototype.py")))
    staging["stage"](root, evidence)
    report = read_json(evidence / "report.json")
    original = staging["verify_lock"]((root / "package-lock.json").read_bytes())
    inputs = root / "rebuild-inputs"
    inputs.mkdir(mode=0o700)
    artifacts = {}
    manifest = read_json(root / "package.json")
    for name, (version, files) in CONSUMERS.items():
        locked = original["packages"][f"node_modules/{name}"]
        expected_url = f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"
        if locked["version"] != version or locked["resolved"] != expected_url:
            raise ValueError("unexpected upstream package identity")
        archive = downloads / f"{name}.tgz"
        tree = downloads / f"{name}-source"
        unpacker["unpack"](archive, tree, locked["integrity"], name, version)
        with tarfile.open(archive, "r:gz") as packed:
            modes = {item.name: item.mode for item in packed if item.isfile()}
        for rel in files:
            source_rel = f"node_modules/{name}/{rel}"
            change = next(item for item in report["changes"] if item["path"] == source_rel)
            if staging["sha256"]((tree / rel).read_bytes()) != change["before_sha256"]:
                raise ValueError("registry file differs from reviewed source")
            replacement = (root / source_rel).read_bytes()
            if staging["sha256"](replacement) != change["after_sha256"]:
                raise ValueError("staged source hash mismatch")
            (tree / rel).write_bytes(replacement)
        target = inputs / f"{name}-{version}.tgz"
        pack(tree, target, modes)
        artifacts[name] = {
            "version": version,
            "upstream_integrity": locked["integrity"],
            "derived_integrity": integrity(target),
            "spec": local_spec(name, version),
        }
        manifest["dependencies"][name] = local_spec(name, version)
    (root / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (evidence / "local-inputs.json").write_text(json.dumps(artifacts, indent=2) + "\n")
    shutil.copyfile(root / "package-lock.json", evidence / "original-lock.json")
    # Only the verified disposable source tree is affected.
    shutil.rmtree(root / "node_modules")


def validate(lock: dict[str, Any], inputs: dict[str, Any]) -> None:
    if lock["lockfileVersion"] != 3:
        raise ValueError("unexpected lock format")
    packages = lock["packages"]
    root = packages[""]
    if root["name"] != "npm" or root["version"] != "12.2.3":
        raise ValueError("unexpected lock root")
    for name, (version, _) in CONSUMERS.items():
        artifact = inputs[name]
        entry = packages[f"node_modules/{name}"]
        if (
            root["dependencies"][name] != local_spec(name, version)
            or entry["version"] != version
            or entry["resolved"] != artifact["spec"]
            or entry["integrity"] != artifact["derived_integrity"]
            or entry["dependencies"]["tar"] != TAR_VERSION
        ):
            raise ValueError(f"inconsistent derived package: {name}")
    if root["dependencies"]["tar"] != TAR_VERSION:
        raise ValueError("unexpected root tar declaration")
    if packages["workspaces/libnpmdiff"]["dependencies"]["tar"] != TAR_VERSION:
        raise ValueError("unexpected workspace tar declaration")
    for rel, entry in packages.items():
        for name in CONSUMERS:
            if rel.endswith("/node_modules/" + name):
                raise ValueError("unexpected nested copy of derived package")
        if (rel == "node_modules/tar" or rel.endswith("/node_modules/tar")) and (
            entry["version"] != TAR_VERSION
            or entry["integrity"] != TAR_INTEGRITY
            or entry["resolved"] != "https://registry.npmjs.org/tar/-/tar-8.1.1.tgz"
        ):
            raise ValueError("unexpected tar resolution")
        for group in ("dependencies", "optionalDependencies", "peerDependencies"):
            edge = entry.get(group, {}).get("tar")
            if edge is not None and edge != TAR_VERSION:
                raise ValueError(f"unreviewed tar edge: {rel}")
    if "node_modules/tar" not in packages:
        raise ValueError("missing tar resolution")
    if "init-package-json" in root["dependencies"] or any(
        rel.endswith(("node_modules/init-package-json", "node_modules/promzard"))
        for rel in packages
    ):
        raise ValueError("removed npm init dependencies are still locked")


def verify(root: Path, evidence: Path) -> None:
    lock = read_json(root / "package-lock.json")
    original = read_json(evidence / "original-lock.json")
    inputs = read_json(evidence / "local-inputs.json")
    validate(lock, inputs)
    before, after = original["packages"], lock["packages"]
    result = {
        "schema": 1,
        "assessment": "EXPERIMENTAL_LOCK_REGENERATED_REQUIRES_BUILD",
        "changed_entries": sorted(k for k in before.keys() & after.keys() if before[k] != after[k]),
        "added_entries": sorted(after.keys() - before.keys()),
        "removed_entries": sorted(before.keys() - after.keys()),
        "local_inputs": inputs,
        "lock_integrity": integrity(root / "package-lock.json"),
        "source_lock_regenerated": True,
        "rebuilt": False,
        "strict_audit": "NOT_RUN",
        "deployment_approved": False,
    }
    shutil.copyfile(root / "package-lock.json", evidence / "experimental-lock.json")
    shutil.copyfile(root / "package.json", evidence / "experimental-manifest.json")
    (evidence / "lock-report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--downloads", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.source.resolve(), args.downloads.resolve(), args.evidence.resolve())
    else:
        verify(args.source.resolve(), args.evidence.resolve())
