"""Qualify a disposable OpenClaw closure using the audited local npm archive."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
NPM = "node_modules/npm"
SPEC = "file:rebuild-inputs/npm-12.2.3.tgz"
ARCHIVE = (
    "sha512-IzDb6sFtHiIONVDynmmU23m7hkubscCT1wupUkI5MT7jrr9cpNOjNrU"
    "6chR9eOQAXyWUmoQ3swdz5pDWcfGYdw=="
)
# Exact portable archive of the npm derived without promzard (G-SEC-1, 22 Dec 2026) and
# with the fixed tar, glob, minimatch and postcss-selector-parser (31 Dec 2026). Changes
# require a new review.
PORTABLE_ARCHIVE = (
    "sha512-GapIYAnsZi1WQSs9OXcuIStJlE23Z//mekycj1Gkm9zJFQp8lFzc4tX"
    "teJ5u4evTt7+61UCkKRGOsSF2xXEyQA=="
)
# The npm sources choose glob 15 through an override (stage_npm_tar8_source.py), which npm does
# not apply to bundled packages. The derived archive therefore states it where it is used:
# these four manifests change by this one value, and the override leaves npm's own manifest.
GLOB = "15.0.17"
GLOB_EDGES = {
    "@npmcli/map-workspaces": "^14.0.5",
    "@npmcli/package-json": "^14.0.3",
    "cacache": "^14.0.3",
    "npm-packlist": "^14.0.3",
}


def openclaw_version(root: Path = REPO) -> str:
    """The only place that states the version: config/runtime_versions.yaml."""
    text = (root / "config/runtime_versions.yaml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^openclaw:\n  version: "(20\d{2}\.\d{1,2}\.\d{1,3})"$', text)
    if match is None:
        raise ValueError("exact OpenClaw version missing")
    return match[1]


# OpenClaw and its Parallel plugin always advance together.
PINS = {"openclaw": openclaw_version(), "@openclaw/parallel-plugin": openclaw_version()}


def helper(name: str) -> dict[str, Any]:
    return runpy.run_path(str(Path(__file__).with_name(name)))


def read(path: Path) -> dict[str, Any]:
    return helper("audit_npm_tar8_archive.py")["read_object"](path)


def write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


# Non-root file references are needed only for the already audited local bundle.
# Fail closed on new dependency protocols before enabling them in disposable CI.
RANGE = re.compile(r"[0-9A-Za-z.*~^<>=|+ -]+\Z")
GROUPS = ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies")
BUNDLE_FILES = {
    "node-gyp": "file:rebuild-inputs/node-gyp-13.0.0.tgz",
    "pacote": "file:rebuild-inputs/pacote-22.0.1.tgz",
}


PORTABLE_VERSIONS = {"node-gyp": "13.0.0", "pacote": "22.0.1"}


def portable_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    if (manifest["name"], manifest["version"]) != ("npm", "12.2.3"):
        raise ValueError("unexpected baseline npm identity")
    deps = manifest["dependencies"]
    bundled = manifest["bundleDependencies"]
    for name, spec in BUNDLE_FILES.items():
        if deps[name] != spec or name not in bundled:
            raise ValueError("unexpected baseline bundle declaration")
        deps[name] = PORTABLE_VERSIONS[name]
    if manifest.pop("overrides", None) != {name: {"glob": "$glob"} for name in GLOB_EDGES}:
        raise ValueError("unexpected baseline overrides")
    return manifest


def glob_manifest(raw: bytes, name: str) -> bytes:
    data = json.loads(raw)
    anchor = f'"glob": "{GLOB_EDGES[name]}"'.encode()
    if data["name"] != name or raw.count(anchor) != 1:
        raise ValueError(f"unexpected bundled manifest: {name}")
    data["dependencies"]["glob"] = GLOB
    result = raw.replace(anchor, f'"glob": "{GLOB}"'.encode())
    if json.loads(result) != data:
        raise ValueError("unintended manifest change")
    return result


def portable_archive(baseline: Path, target: Path) -> str:
    digest = helper("regenerate_npm_tar8_lock.py")["integrity"]
    if digest(baseline) != ARCHIVE:
        raise ValueError("baseline differs from the audited npm archive")
    seen = set()
    edges = {f"package/node_modules/{name}/package.json": name for name in GLOB_EDGES}
    with (
        tarfile.open(baseline, "r:gz") as source,
        target.open("xb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as output,
    ):
        for member in source:
            if member.name in seen or not (member.isfile() or member.isdir()):
                raise ValueError("unexpected baseline archive member")
            seen.add(member.name)
            if member.isdir():
                output.addfile(member)
                continue
            stream = source.extractfile(member)
            if stream is None:
                raise ValueError("missing baseline archive content")
            if member.name == "package/package.json" or member.name in edges:
                content = (
                    glob_manifest(stream.read(), edges[member.name]) if member.name in edges
                    else (json.dumps(portable_manifest(json.load(stream)), indent=2) + "\n").encode()
                )
                member.size = len(content)
                member.pax_headers.pop("size", None)
                output.addfile(member, io.BytesIO(content))
            else:
                output.addfile(member, stream)
            stream.close()
    if not {"package/package.json", *edges} <= seen:
        raise ValueError("missing baseline manifest")
    return digest(target)


def expected_archive(evidence: Path) -> str:
    report = read(evidence / "portable-archive.json")
    candidate = report["archive_integrity"]
    if (
        report["baseline_integrity"] != ARCHIVE
        or candidate != PORTABLE_ARCHIVE
    ):
        raise ValueError("invalid portable archive provenance")
    return candidate


def check_specs(
    manifest: dict[str, Any], allowed: dict[str, str], *, consumer: bool = False,
) -> None:
    # Installed dependencies do not resolve their own devDependencies.
    # Keep checking all groups for the application manifest and lock.
    groups = GROUPS[:-1] if consumer else GROUPS
    for group in groups:
        for name, spec in manifest.get(group, {}).items():
            if not isinstance(spec, str):
                raise ValueError(f"invalid dependency spec: {name}")
            if allowed.get(name) == spec:
                continue
            if not RANGE.fullmatch(spec):
                raise ValueError(f"unapproved dependency spec: {name} ({group})")


def preflight(root: Path, reviewed: Path, evidence: Path) -> None:
    original = read(REPO / "config/npm-runtime/package-lock.json")
    manifest = read(root / "package.json")
    expected = read(REPO / "config/npm-runtime/package.json")
    expected["dependencies"]["npm"] = SPEC
    expected["overrides"]["npm"] = "$npm"
    if manifest != expected or read(root / "package-lock.json") != original:
        raise ValueError("unapproved disposable graph input")
    check_specs(manifest, {"npm": SPEC})
    for key, entry in original["packages"].items():
        check_specs(entry, {})
        if key and not entry.get("inBundle") and (
            not entry.get("resolved", "").startswith("https://registry.npmjs.org/")
            or not entry.get("integrity", "").startswith("sha512-")
        ):
            raise ValueError("unapproved source lock origin")
    audit = helper("audit_npm_tar8_archive.py")
    digest = helper("regenerate_npm_tar8_lock.py")["integrity"]
    if digest(root / SPEC.removeprefix("file:")) != expected_archive(evidence):
        raise ValueError("local npm archive changed")
    for path in audit["package_paths"](reviewed):
        check_specs(read(path), {}, consumer=True)
    inputs = read(evidence / "local-inputs.json")
    for name, spec in BUNDLE_FILES.items():
        local = reviewed / spec.removeprefix("file:")
        if (
            local.is_symlink()
            or local.resolve() != local
            or inputs[name]["spec"] != spec
            or digest(local) != inputs[name]["derived_integrity"]
        ):
            raise ValueError("unapproved derived archive")
    print("CLOSURE_LOCAL_REFERENCE_PREFLIGHT=PASS")


def prepare(root: Path, archive: Path, evidence: Path, baseline: Path) -> None:
    integrity = helper("regenerate_npm_tar8_lock.py")["integrity"]
    report = read(evidence / "strict-archive-audit.json")
    expected = expected_archive(evidence)
    with tempfile.TemporaryDirectory() as directory:
        if portable_archive(baseline, Path(directory) / "expected.tgz") != expected:
            raise ValueError("portable archive is not the deterministic pinned derivation")
    if (
        integrity(archive) != expected
        or report["archive_integrity"] != expected
        or report["strict_audit"] != "PASS"
        or report["exceptions_applied"] != 0
    ):
        raise ValueError("portable archive differs from strict audit")
    manifest = read(REPO / "config/npm-runtime/package.json")
    if manifest["dependencies"] != PINS or manifest["overrides"]["npm"] != "12.2.1":
        raise ValueError("production manifest changed; review candidate")
    root.mkdir(mode=0o700)
    inputs = root / "rebuild-inputs"
    inputs.mkdir(mode=0o700)
    shutil.copyfile(archive, inputs / "npm-12.2.3.tgz")
    shutil.copyfile(REPO / "config/npm-runtime/package-lock.json", root / "package-lock.json")
    manifest["dependencies"]["npm"] = SPEC
    manifest["overrides"]["npm"] = "$npm"
    write(root / "package.json", manifest)


def outside_bundle(packages: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in packages.items() if k and k != NPM and not k.startswith(NPM + "/")}


def validate_lock(lock: dict[str, Any], original: dict[str, Any], archive: str = ARCHIVE) -> None:
    if lock["lockfileVersion"] != 3:
        raise ValueError("unexpected lock format")
    packages = lock["packages"]
    if packages[""]["dependencies"] != {**PINS, "npm": SPEC}:
        raise ValueError("unexpected experimental root dependencies")
    if outside_bundle(packages) != outside_bundle(original["packages"]):
        raise ValueError("unexpected changes outside npm bundle; review graph diff")
    npm = packages[NPM]
    if (npm["version"], npm["resolved"], npm["integrity"]) != ("12.2.3", SPEC, archive):
        raise ValueError("local npm archive not selected")
    tar_paths = []
    for key, entry in packages.items():
        allowed = {"npm": SPEC} if not key else {}
        check_specs(entry, allowed)
        if not key:
            continue
        name = key.split("node_modules/")[-1]
        if name == "npm" and key != NPM:
            raise ValueError("unexpected nested npm copy")
        if name == "tar":
            tar_paths.append(key)
            if entry["version"] != "8.2.3" or entry.get("inBundle") is not True:
                raise ValueError("unexpected tar resolution")
        if name == "glob" and (key, entry["version"]) != (NPM + "/node_modules/glob", GLOB):
            raise ValueError("unexpected glob copy")
        if key.startswith(NPM + "/") and entry.get("inBundle") is not True:
            raise ValueError("npm dependency escaped audited bundle")
        if key != NPM and not key.startswith(NPM + "/"):
            if entry.get("inBundle") is True:
                # The unchanged OpenClaw archive is integrity-pinned as a whole.
                # Its bundled children have no independent registry tarball.
                parent = packages.get("node_modules/openclaw", {})
                if (
                    not key.startswith("node_modules/openclaw/node_modules/")
                    or parent.get("version") != PINS["openclaw"]
                    or not parent.get("resolved", "").startswith("https://registry.npmjs.org/")
                    or not parent.get("integrity", "").startswith("sha512-")
                    or "resolved" in entry
                    or "integrity" in entry
                ):
                    raise ValueError("unexpected application bundle origin")
            elif (
                not entry.get("resolved", "").startswith("https://registry.npmjs.org/")
                or not entry.get("integrity", "").startswith("sha512-")
            ):
                raise ValueError("unexpected non-registry application dependency")
    if tar_paths != [NPM + "/node_modules/tar"]:
        raise ValueError("expected exactly one bundled tar")


def lock_evidence(root: Path, evidence: Path) -> None:
    original = read(REPO / "config/npm-runtime/package-lock.json")
    lock = read(root / "package-lock.json")
    before, after = original["packages"], lock["packages"]
    write(evidence / "closure-lock-diff.json", {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": sorted(k for k in before.keys() & after.keys() if before[k] != after[k]),
    })
    validate_lock(lock, original, expected_archive(evidence))
    shutil.copyfile(root / "package-lock.json", evidence / "closure-lock.json")
    shutil.copyfile(root / "package.json", evidence / "closure-manifest.json")
    print("EXPERIMENTAL_CLOSURE_LOCK=PASS")


def declared_bin_links(reviewed: Path) -> dict[Path, set[Path]]:
    # Only the audited package manifests can authorize generated executable links.
    allowed: dict[Path, set[Path]] = {}
    audit = helper("audit_npm_tar8_archive.py")
    for manifest in audit["package_paths"](reviewed):
        if manifest == reviewed / "package.json":
            continue
        if manifest.is_symlink() or manifest.resolve() != manifest:
            raise ValueError("linked reviewed manifest")
        package = read(manifest)
        bins = package.get("bin", {})
        if isinstance(bins, str):
            bins = {package["name"].rsplit("/", 1)[-1]: bins}
        if isinstance(bins, list):
            bins = {Path(value).name: value for value in bins}
        if not isinstance(bins, dict):
            raise ValueError("unexpected audited bin declaration")
        parent = manifest.parent
        modules = parent.parent
        if modules.name.startswith("@"):
            modules = modules.parent
        if modules.name != "node_modules":
            raise ValueError("unexpected audited package location")
        for name, value in bins.items():
            if (
                not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", name)
                or name in (".", "..") or not isinstance(value, str)
            ):
                raise ValueError("unexpected audited executable declaration")
            target = parent / value
            if (
                Path(value).is_absolute() or ".." in Path(value).parts
                or not target.resolve().is_relative_to(parent)
            ):
                raise ValueError("audited executable escapes its package")
            # npm does not create links for an absent declared executable.
            if not target.is_file():
                continue
            if target.is_symlink() or target.resolve() != target:
                raise ValueError("linked audited executable")
            link = (modules / ".bin" / name).relative_to(reviewed)
            allowed.setdefault(link, set()).add(target.relative_to(reviewed))
    return allowed


def same_bundle(installed: Path, reviewed: Path) -> None:
    # The archive itself must remain link-free. npm ci may create only the
    # conventional .bin symlinks justified by those already audited manifests.
    def files(root: Path, allowed: dict[Path, set[Path]]) -> dict[str, str]:
        result = {}
        if root.is_symlink() or root.resolve() != root or not root.is_dir():
            raise ValueError("unexpected npm runtime root")
        for file in sorted(root.rglob("*")):
            rel = file.relative_to(root)
            if file.is_symlink():
                candidates = allowed.get(rel, set())
                raw = os.readlink(file)
                if Path(raw).is_absolute() or not any(
                    raw == os.path.relpath(root / target, file.parent)
                    and file.resolve() == root / target
                    and (root / target).is_file()
                    and not (root / target).is_symlink()
                    for target in candidates
                ):
                    raise ValueError(f"unapproved npm runtime link: {rel} -> {raw}")
                continue
            if not (file.is_file() or file.is_dir()):
                raise ValueError(f"unexpected special npm runtime entry: {rel}")
            if file.is_file():
                with file.open("rb") as stream:
                    result[rel.as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
        return result

    reference = files(reviewed, {})
    if files(installed, declared_bin_links(reviewed)) != reference:
        raise ValueError("installed npm differs from audited archive")
    print("CLOSURE_BUNDLE_BYTES_AND_BIN_LINKS=PASS")


def verify_installed(root: Path, reviewed: Path, evidence: Path) -> None:
    audit = helper("audit_npm_tar8_archive.py")
    lock = read(root / "package-lock.json")
    original = read(REPO / "config/npm-runtime/package-lock.json")
    validate_lock(lock, original, expected_archive(evidence))
    if (root / "package-lock.json").read_bytes() != (evidence / "closure-lock.json").read_bytes():
        raise ValueError("npm ci modified the experimental lock")
    same_bundle(root / NPM, reviewed)
    rows = []
    actual = set()
    for path in audit["package_paths"](root):
        if path == root / "package.json":
            continue
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("linked installed manifest")
        key = path.parent.relative_to(root).as_posix()
        entry = lock["packages"][key]
        data = read(path)
        name = key.split("node_modules/")[-1]
        if data["name"] != name or data["version"] != entry["version"]:
            raise ValueError(f"installed identity mismatch: {key}")
        actual.add(key)
        rows.append({"path": key, "name": name, "version": data["version"]})
    for key, entry in lock["packages"].items():
        if not key:
            continue
        optional = any(entry.get(flag) for flag in ("optional", "dev", "devOptional"))
        if key not in actual and not optional:
            raise ValueError(f"missing required package: {key}")
    # Include every locked version, even optional packages for another platform.
    locked_rows = [
        {"path": key, "name": key.split("node_modules/")[-1], "version": entry["version"]}
        for key, entry in sorted(lock["packages"].items()) if key
    ]
    for row in locked_rows:
        if (
            not audit["NAME"].fullmatch(row["name"])
            or not audit["VERSION"].fullmatch(row["version"])
        ):
            raise ValueError("noncanonical locked identity")
    write(evidence / "closure-installed-inventory.json", rows)
    write(evidence / "closure-locked-inventory.json", locked_rows)
    write(evidence / "closure-audit-request.json", audit["payload"](locked_rows))
    print(f"CLOSURE_INVENTORY installed={len(rows)} locked={len(locked_rows)}")


def assess(evidence: Path) -> int:
    audit = helper("audit_npm_tar8_archive.py")
    report = audit["assess"](
        read(evidence / "closure-audit-response.json"),
        read(evidence / "closure-audit-request.json"),
    )
    report["assessment"] = (
        "STRICT_CLOSURE_AUDIT_PASS" if report["strict_audit"] == "PASS"
        else "STRICT_CLOSURE_AUDIT_BLOCKED"
    )
    report["archive_integrity"] = expected_archive(evidence)
    write(evidence / "strict-closure-audit.json", report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["strict_audit"] == "PASS" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("portable", "prepare", "preflight", "lock", "installed", "assess"),
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--reviewed", type=Path)
    args = parser.parse_args()
    root, evidence = args.source.resolve(), args.evidence.resolve()
    if args.mode == "portable":
        if args.archive is None or args.baseline is None:
            parser.error("--archive and --baseline required")
        audit = read(evidence / "strict-archive-audit.json")
        if (
            audit["archive_integrity"] != ARCHIVE
            or audit["strict_audit"] != "PASS"
            or audit["exceptions_applied"] != 0
        ):
            raise ValueError("baseline strict audit required")
        candidate = portable_archive(args.baseline, args.archive)
        if candidate != PORTABLE_ARCHIVE:
            raise ValueError("portable archive differs from qualified PR 416")
        with tempfile.TemporaryDirectory() as directory:
            if portable_archive(args.baseline, Path(directory) / "repeat.tgz") != candidate:
                raise ValueError("portable derivation not reproducible")
        write(evidence / "portable-archive.json", {
            "baseline_integrity": ARCHIVE, "archive_integrity": candidate,
            "manifest_versions": PORTABLE_VERSIONS,
        })
        print(f"PORTABLE_ARCHIVE_REPRODUCIBILITY=PASS {candidate}")
    elif args.mode == "prepare":
        if args.archive is None or args.baseline is None:
            parser.error("--archive and --baseline required")
        prepare(root, args.archive, evidence, args.baseline)
    elif args.mode == "preflight":
        if args.reviewed is None:
            parser.error("--reviewed required")
        preflight(root, args.reviewed.resolve(), evidence)
    elif args.mode == "lock":
        lock_evidence(root, evidence)
    elif args.mode == "installed":
        if args.reviewed is None:
            parser.error("--reviewed required")
        verify_installed(root, args.reviewed.resolve(), evidence)
    else:
        return assess(evidence)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
