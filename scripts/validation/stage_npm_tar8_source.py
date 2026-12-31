"""Stage reviewed npm source changes without installing or publishing packages."""
from __future__ import annotations

import argparse
import hashlib
import json
import runpy
import subprocess
from pathlib import Path
from typing import Any

SOURCE = "cfd03796843cc9ae26c7034ab99bae6c002a4ba4"
LOCK_BLOB = "e0d7e033db33bd3e2f776f3cee54918cccaf2c83"
TAR = "8.2.3"
MANIFESTS = {
    "package.json": ("npm", "12.2.3", "^7.5.22"),
    "node_modules/pacote/package.json": ("pacote", "22.0.1", "^7.4.3"),
    "node_modules/node-gyp/package.json": ("node-gyp", "13.0.0", "^7.5.4"),
    "workspaces/libnpmdiff/package.json": ("libnpmdiff", "9.0.5", "^7.5.1"),
}
SOURCES = {
    "node_modules/pacote/lib/dir.js": "migrate_dir",
    "node_modules/pacote/lib/fetcher.js": "migrate_fetcher",
    "lib/utils/tar.js": "migrate_npm_tar",
    "node_modules/node-gyp/lib/install.js": "migrate_node_gyp",
    "workspaces/libnpmdiff/lib/untar.js": "migrate_diff_untar",
    "workspaces/libnpmdiff/lib/tarball.js": "migrate_diff_tarball",
    "lib/commands/init.js": "migrate_npm_init",
}
# 29 and 31 Dec 2026 advisories: the fixed glob and minimatch lines are majors that npm 12.2.3
# does not declare. Its own maintainers already moved cacache, map-workspaces,
# package-json, npm-packlist, ignore-walk and @tufjs/models to them; only these three
# manifests still name the old line. Exact versions, as for tar.
# 31 Dec 2026: no glob 14 fixes GHSA-ph72-6qx5-m2gq and GHSA-w4g8-mp59-hhc3. 15.0.17 is the
# last glob that accepts minimatch 11.0.28: from 11.0.29, `npm pack` adds ignored files.
MATCHERS = {
    "package.json": {"glob": ("^13.0.6", "15.0.17"), "minimatch": ("^10.2.5", "11.0.28")},
    "workspaces/arborist/package.json": {"minimatch": ("^10.0.3", "11.0.28")},
    "workspaces/libnpmdiff/package.json": {"minimatch": ("^10.0.3", "11.0.28")},
}
# These four npm packages call only glob() and globSync(), unchanged in glob 15, but still
# declare ^14. qualify_npm_tar8_closure.py corrects their manifests in the derived archive.
GLOB_CONSUMERS = ("@npmcli/map-workspaces", "@npmcli/package-json", "cacache", "npm-packlist")
OVERRIDES = {name: {"glob": "$glob"} for name in GLOB_CONSUMERS}
OVERRIDES_ANCHOR = b'  "scripts": {\n'
# Locked production entries to resolve again: the four fixed packages, and the npm
# packages that require them, so that npm walks those edges again.
REFRESHED = (
    "node_modules/@npmcli/map-workspaces",
    "node_modules/@npmcli/package-json",
    "node_modules/@npmcli/query",
    "node_modules/@tufjs/models",
    "node_modules/cacache",
    "node_modules/glob",
    "node_modules/minimatch",
    "node_modules/npm-packlist",
    "node_modules/npm-packlist/node_modules/ignore-walk",
    "node_modules/postcss-selector-parser",
    "node_modules/tuf-js",
)
# GHSA-fc4x-77cm-c82f (promzard <= 4.0.0, no fixed release): init-package-json is
# the only consumer of promzard and only the bare `npm init` template uses it.
# The derived npm bundles neither; `npm init <initializer>` is unchanged.
REMOVED = "init-package-json"
INIT_REQUIRE = "const initJson = require('init-package-json')\n"
INIT_TEMPLATE_CALL = (
    "      const data = await input.read(() => initJson(path, initFile, this.npm.config))\n"
)
INIT_TEMPLATE_REFUSAL = (
    "      const data = await input.read(() => {\n"
    "        // ClawFedora derived npm: init-package-json and promzard are not bundled.\n"
    "        throw Object.assign(new Error(\n"
    "          'npm init without an initializer is unavailable in this npm build' +\n"
    "          '\\nUse `npm init <initializer>` or write package.json directly.'\n"
    "        ), { code: 'EUNSUPPORTED' })\n"
    "      })\n"
)


def migrate_manifest(raw: bytes, identity: tuple[str, str, str]) -> bytes:
    name, version, old = identity
    data = json.loads(raw)
    if (data.get("name"), data.get("version")) != (name, version):
        raise ValueError("unexpected source manifest identity")
    if data["dependencies"].get("tar") != old:
        raise ValueError("unexpected tar dependency")
    anchor = f'"tar": "{old}"'.encode()
    if raw.count(anchor) != 1:
        raise ValueError("ambiguous tar declaration")
    result = raw.replace(anchor, f'"tar": "{TAR}"'.encode(), 1)
    data["dependencies"]["tar"] = TAR
    if json.loads(result) != data:
        raise ValueError("unintended manifest change")
    return result


def migrate_matchers(raw: bytes, edges: dict[str, tuple[str, str]]) -> bytes:
    data = json.loads(raw)
    result = raw
    for name, (old, new) in edges.items():
        if data["dependencies"].get(name) != old:
            raise ValueError(f"unexpected {name} dependency")
        anchor = f'"{name}": "{old}"'.encode()
        if result.count(anchor) != 1:
            raise ValueError(f"ambiguous {name} declaration")
        result = result.replace(anchor, f'"{name}": "{new}"'.encode(), 1)
        data["dependencies"][name] = new
    if json.loads(result) != data:
        raise ValueError("unintended manifest change")
    return result


def add_overrides(raw: bytes) -> bytes:
    data = json.loads(raw)
    if "overrides" in data or raw.count(OVERRIDES_ANCHOR) != 1:
        raise ValueError("unexpected overrides or scripts declaration")
    block = json.dumps({"overrides": OVERRIDES}, indent=2)[2:-2].encode()
    result = raw.replace(OVERRIDES_ANCHOR, block + b",\n" + OVERRIDES_ANCHOR, 1)
    if json.loads(result) != {**data, "overrides": OVERRIDES}:
        raise ValueError("unintended manifest change")
    return result


def refresh_lock(raw: bytes) -> bytes:
    """Forget only the reviewed entries, so npm resolves them again."""
    lock = verify_lock(raw)
    for rel in REFRESHED:
        entry = lock["packages"].pop(rel, None)
        if entry is None or entry.get("dev"):
            raise ValueError(f"unexpected locked entry: {rel}")
    return (json.dumps(lock, indent=2) + "\n").encode()


def migrate_npm_init(source: str) -> str:
    for old, new in ((INIT_REQUIRE, ""), (INIT_TEMPLATE_CALL, INIT_TEMPLATE_REFUSAL)):
        if source.count(old) != 1:
            raise ValueError("unexpected npm init source anchor")
        source = source.replace(old, new, 1)
    if "initJson" in source or f"require('{REMOVED}')" in source:
        raise ValueError("npm init still references the removed package")
    return source


def drop_init_package_json(raw: bytes) -> bytes:
    data = json.loads(raw)
    bundled = data["bundleDependencies"]
    if data["dependencies"].get(REMOVED) != "^9.0.0" or bundled.count(REMOVED) != 1:
        raise ValueError("unexpected init-package-json declaration")
    result = raw
    for anchor in (f'    "{REMOVED}": "^9.0.0",\n', f'    "{REMOVED}",\n'):
        if result.count(anchor.encode()) != 1:
            raise ValueError("ambiguous init-package-json declaration")
        result = result.replace(anchor.encode(), b"", 1)
    del data["dependencies"][REMOVED]
    bundled.remove(REMOVED)
    if json.loads(result) != data:
        raise ValueError("unintended manifest change")
    return result


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], timeout=60, stderr=subprocess.PIPE
    )


def verify_lock(raw: bytes) -> dict[str, Any]:
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
    if blob.hexdigest() != LOCK_BLOB:
        raise ValueError("unexpected source lock blob")
    lock = json.loads(raw)
    if lock["lockfileVersion"] != 3:
        raise ValueError("unexpected source lock version")
    return lock


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def stage(root: Path, evidence: Path) -> None:
    if evidence.exists() or evidence.is_symlink():
        raise ValueError("evidence directory must not exist")
    if git(root, "rev-parse", "HEAD").decode().strip() != SOURCE:
        raise ValueError("unexpected upstream commit")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("source tree must be clean")
    raw_lock = (root / "package-lock.json").read_bytes()
    lock = verify_lock(raw_lock)
    migrations = runpy.run_path(str(Path(__file__).with_name("adapt_pacote_tar8_prototype.py")))
    migrations["migrate_npm_init"] = migrate_npm_init
    changes: dict[str, tuple[bytes, bytes]] = {}
    for rel in sorted({*MANIFESTS, *MATCHERS}):
        path = root / rel
        if not path.is_file() or path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError("unexpected manifest path")
        old = path.read_bytes()
        new = migrate_manifest(old, MANIFESTS[rel]) if rel in MANIFESTS else old
        new = migrate_matchers(new, MATCHERS.get(rel, {}))
        changes[rel] = old, (
            add_overrides(drop_init_package_json(new)) if rel == "package.json" else new)
    for rel, function in SOURCES.items():
        path = root / rel
        if not path.is_file() or path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError("unexpected source path")
        old = path.read_bytes()
        changes[rel] = old, migrations[function](old.decode()).encode()
    for rel, (_, new) in changes.items():
        (root / rel).write_bytes(new)
    changed = set(git(root, "diff", "--name-only").decode().splitlines())
    if changed != set(changes) or (root / "package-lock.json").read_bytes() != raw_lock:
        raise ValueError("unexpected source diff")
    git(root, "diff", "--check")
    evidence.mkdir(mode=0o700)
    (evidence / "source-migration.patch").write_bytes(git(root, "diff", "--binary"))
    report = {
        "schema": 1,
        "source_commit": SOURCE,
        "source_lock_blob": LOCK_BLOB,
        "target_tar": TAR,
        "removed_bundle": [REMOVED],
        "refreshed_lock_entries": list(REFRESHED),
        "changes": [
            {"path": rel, "before_sha256": sha256(old), "after_sha256": sha256(new)}
            for rel, (old, new) in sorted(changes.items())
        ],
        "original_tar_edges": [
            {"path": rel or ".", "range": entry["dependencies"]["tar"]}
            for rel, entry in sorted(lock["packages"].items())
            if "tar" in entry.get("dependencies", {})
        ],
        "assessment": "SOURCE_MIGRATED_LOCK_REGENERATION_REQUIRED",
        "source_lock_regenerated": False,
        "rebuilt": False,
        "strict_audit": "NOT_RUN",
        "deployment_approved": False,
    }
    (evidence / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    stage(args.source.resolve(), args.evidence.resolve())
