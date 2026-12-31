from __future__ import annotations

import copy
import io
import json
import runpy
import shutil
import tarfile
from pathlib import Path
from typing import Any

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/qualify_npm_tar8_closure.py")
)


def fixture() -> tuple[dict[str, Any], dict[str, Any]]:
    packages = {
        "": {"dependencies": {**probe["PINS"], "npm": probe["SPEC"]}},
        "node_modules/npm": {
            "version": "12.2.3",
            "resolved": probe["SPEC"],
            "integrity": probe["ARCHIVE"],
        },
        "node_modules/npm/node_modules/tar": {"version": "8.2.3", "inBundle": True},
        "node_modules/openclaw": {
            "version": probe["PINS"]["openclaw"],
            "resolved": "https://registry.npmjs.org/openclaw/-/openclaw-test.tgz",
            "integrity": "sha512-test",
        },
    }
    lock = {"lockfileVersion": 3, "packages": packages}
    original = copy.deepcopy(lock)
    original["packages"]["node_modules/npm"]["version"] = "12.2.1"
    return lock, original


def test_candidate_lock() -> None:
    lock, original = fixture()
    probe["validate_lock"](lock, original)


@pytest.mark.parametrize("defect", ["application", "archive", "old-tar", "escaped-bundle", "glob"])
def test_candidate_lock_rejects_drift(defect: str) -> None:
    lock, original = fixture()
    packages = lock["packages"]
    if defect == "application":
        packages["node_modules/openclaw"]["version"] = "2026.12.2"
    elif defect == "archive":
        packages["node_modules/npm"]["integrity"] = "sha512-other"
    elif defect == "old-tar":
        packages["node_modules/npm/node_modules/tar"]["version"] = "7.5.22"
    elif defect == "glob":
        packages["node_modules/npm/node_modules/glob"] = {"version": "14.0.8", "inBundle": True}
    else:
        packages["node_modules/npm/node_modules/tar"]["inBundle"] = False
    with pytest.raises(ValueError):
        probe["validate_lock"](lock, original)


@pytest.mark.parametrize("name", ["cacache", "npm-packlist"])
def test_only_the_glob_range_of_a_reviewed_bundled_manifest_changes(name: str) -> None:
    raw = f'{{"name": "{name}", "dependencies": {{"glob": "^14.0.3", "ssri": "^13.0.0"}}}}'.encode()
    assert probe["glob_manifest"](raw, name) == raw.replace(b"^14.0.3", b"15.0.17")
    for refused in (raw.replace(b"^14.0.3", b"^14.0.4"), raw.replace(name.encode(), b"other"),
                    raw.replace(b'"ssri"', b'"devDependencies": {"glob": "^14.0.3"}, "ssri"')):
        with pytest.raises((ValueError, KeyError)):
            probe["glob_manifest"](refused, name)


def test_installed_bundle_bytes(tmp_path: Path) -> None:
    first, second = tmp_path / "installed", tmp_path / "reviewed"
    for root in (first, second):
        root.mkdir()
        (root / "file.js").write_text("same")
    probe["same_bundle"](first, second)
    (first / "file.js").write_text("changed")
    with pytest.raises(ValueError, match="differs"):
        probe["same_bundle"](first, second)


@pytest.mark.parametrize("spec", ["file:../../secret.tgz", "https://example.test/x", "git+ssh://x"])
def test_unapproved_dependency_protocol(spec: str) -> None:
    with pytest.raises(ValueError, match="unapproved dependency spec"):
        probe["check_specs"]({"dependencies": {"npm": spec}}, {"npm": probe["SPEC"]})


def test_reviewed_reference_and_registry_range() -> None:
    probe["check_specs"](
        {"dependencies": {"npm": probe["SPEC"], "glob": "^13.0.6"}},
        {"npm": probe["SPEC"]},
    )


def test_bundled_development_metadata_is_not_a_consumer_dependency() -> None:
    manifest = {
        "dependencies": {"glob": "^13.0.6"},
        "devDependencies": {"socksv5": "github:TooTallNate/socksv5#example"},
    }
    probe["check_specs"](manifest, {}, consumer=True)
    with pytest.raises(ValueError, match="socksv5"):
        probe["check_specs"](manifest, {})


@pytest.mark.parametrize("group", ["dependencies", "optionalDependencies", "peerDependencies"])
@pytest.mark.parametrize(
    "spec", ["github:example/repo", "file:../../secret.tgz", "https://example.test/x"],
)
def test_bundled_consumer_dependencies_remain_restricted(group: str, spec: str) -> None:
    with pytest.raises(ValueError, match="unapproved dependency spec"):
        probe["check_specs"]({group: {"unexpected": spec}}, {}, consumer=True)


def test_unchanged_openclaw_bundle_uses_pinned_parent() -> None:
    lock, original = fixture()
    key = "node_modules/openclaw/node_modules/acorn"
    for graph in (lock, original):
        graph["packages"][key] = {"version": "8.19.0", "inBundle": True}
    probe["validate_lock"](lock, original)


@pytest.mark.parametrize("key, extra", [
    ("node_modules/unknown/node_modules/acorn", {}),
    ("node_modules/openclaw/node_modules/acorn", {"resolved": "https://example.test/x"}),
    ("node_modules/openclaw/node_modules/acorn", {"integrity": "sha512-test"}),
])
def test_unapproved_bundle_origin_is_rejected(key: str, extra: dict[str, Any]) -> None:
    lock, original = fixture()
    for graph in (lock, original):
        graph["packages"][key] = {"version": "8.19.0", "inBundle": True, **extra}
    with pytest.raises(ValueError, match="unexpected application bundle origin"):
        probe["validate_lock"](lock, original)


# What the npm sources carry since glob 15; npm ignores it for a bundled package.
OVERRIDES = {"overrides": {name: {"glob": "$glob"} for name in probe["GLOB_EDGES"]}}


def test_portable_manifest_changes_only_two_bundled_specs() -> None:
    original = {
        "name": "npm", "version": "12.2.3",
        "dependencies": {**probe["BUNDLE_FILES"], "tar": "8.2.3"},
        "bundleDependencies": ["node-gyp", "pacote", "tar"],
        "other": {"retained": True}, **OVERRIDES,
    }
    expected = copy.deepcopy(original)
    del expected["overrides"]
    expected["dependencies"].update({"node-gyp": "13.0.0", "pacote": "22.0.1"})
    assert probe["portable_manifest"](copy.deepcopy(original)) == expected


@pytest.mark.parametrize("defect", ["version", "spec", "bundle", "overrides"])
def test_portable_manifest_rejects_unreviewed_input(defect: str) -> None:
    manifest = {
        "name": "npm", "version": "12.2.3",
        "dependencies": dict(probe["BUNDLE_FILES"]),
        "bundleDependencies": ["node-gyp", "pacote"], **copy.deepcopy(OVERRIDES),
    }
    if defect == "version":
        manifest["version"] = "12.2.4"
    elif defect == "spec":
        manifest["dependencies"]["pacote"] = "file:unreviewed.tgz"
    elif defect == "overrides":
        manifest["overrides"]["glob"] = "14.0.8"
    else:
        manifest["bundleDependencies"].remove("pacote")
    with pytest.raises(ValueError):
        probe["portable_manifest"](manifest)


def test_portable_archive_requires_original_pinned_bytes(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.tgz"
    baseline.write_bytes(b"not the audited archive")
    target = tmp_path / "portable.tgz"
    with pytest.raises(ValueError, match="audited npm archive"):
        probe["portable_archive"](baseline, target)
    assert not target.exists()


def test_portable_archive_preserves_payload_and_is_reproducible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = {
        "name": "npm", "version": "12.2.3",
        "dependencies": dict(probe["BUNDLE_FILES"]),
        "bundleDependencies": ["node-gyp", "pacote"], **OVERRIDES,
    }
    bundled = {f"package/node_modules/{name}/package.json": (name, json.dumps(
        {"name": name, "dependencies": {"glob": edge}}).encode())
        for name, edge in probe["GLOB_EDGES"].items()}
    baseline = tmp_path / "baseline.tgz"
    payload = {
        "package/package.json": json.dumps(manifest).encode(),
        "package/bin/npm-cli.js": b"unchanged executable",
        "package/rebuild-inputs/pacote-22.0.1.tgz": b"unchanged derived archive",
        **{path: raw for path, (_, raw) in bundled.items()},
    }
    with tarfile.open(baseline, "w:gz") as archive:
        for name, content in payload.items():
            member = tarfile.TarInfo(name)
            member.size = len(content)
            member.mode = 0o755 if name.endswith(".js") else 0o644
            archive.addfile(member, io.BytesIO(content))
    transform = probe["portable_archive"]
    digest = probe["helper"]("regenerate_npm_tar8_lock.py")["integrity"]
    monkeypatch.setitem(transform.__globals__, "ARCHIVE", digest(baseline))
    first, second = tmp_path / "first.tgz", tmp_path / "second.tgz"
    assert transform(baseline, first) == transform(baseline, second)
    assert first.read_bytes() == second.read_bytes()
    with tarfile.open(first, "r:gz") as archive:
        assert set(archive.getnames()) == set(payload)
        for name, content in payload.items():
            stream = archive.extractfile(name)
            assert stream is not None
            actual = stream.read()
            if name == "package/package.json":
                assert json.loads(actual) == probe["portable_manifest"](copy.deepcopy(manifest))
            elif name in bundled:
                assert actual == probe["glob_manifest"](content, bundled[name][0]) != content
            else:
                assert actual == content
        assert archive.getmember("package/bin/npm-cli.js").mode == 0o755


def bundle_with_bin(tmp_path: Path) -> tuple[Path, Path]:
    reviewed, installed = tmp_path / "reviewed", tmp_path / "installed"
    package = reviewed / "node_modules" / "@example" / "tool"
    package.mkdir(parents=True)
    (package / "package.json").write_text(json.dumps({
        "name": "@example/tool", "version": "1.0.0", "bin": {"tool": "cli.js"},
    }))
    (package / "cli.js").write_text("#!/usr/bin/env node\n")
    (package / "other.js").write_text("different content\n")
    shutil.copytree(reviewed, installed)
    (installed / "node_modules" / ".bin").mkdir()
    return reviewed, installed


def test_installed_bundle_accepts_declared_relative_bin_link(tmp_path: Path) -> None:
    reviewed, installed = bundle_with_bin(tmp_path)
    link = installed / "node_modules" / ".bin" / "tool"
    link.symlink_to("../@example/tool/cli.js")
    probe["same_bundle"](installed, reviewed)


@pytest.mark.parametrize("defect", [
    "wrong-target", "absolute", "escape", "undeclared-name", "outside-bin", "directory",
])
def test_installed_bundle_rejects_unapproved_link(tmp_path: Path, defect: str) -> None:
    reviewed, installed = bundle_with_bin(tmp_path)
    link = installed / "node_modules" / ".bin" / "tool"
    target = "../@example/tool/cli.js"
    if defect == "wrong-target":
        target = "../@example/tool/other.js"
    elif defect == "absolute":
        target = str(installed / "node_modules" / "@example" / "tool" / "cli.js")
    elif defect == "escape":
        target = "../../../../outside"
    elif defect == "undeclared-name":
        link = link.with_name("unexpected")
    elif defect == "outside-bin":
        link = installed / "unexpected"
    else:
        target = "../@example/tool"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="unapproved npm runtime link"):
        probe["same_bundle"](installed, reviewed)


def test_installed_bundle_rejects_modified_bin_bytes(tmp_path: Path) -> None:
    reviewed, installed = bundle_with_bin(tmp_path)
    (installed / "node_modules" / ".bin" / "tool").symlink_to("../@example/tool/cli.js")
    (installed / "node_modules" / "@example" / "tool" / "cli.js").write_text("modified")
    with pytest.raises(ValueError, match="differs"):
        probe["same_bundle"](installed, reviewed)


def test_reviewed_bundle_must_remain_link_free(tmp_path: Path) -> None:
    reviewed, installed = bundle_with_bin(tmp_path)
    (reviewed / "unexpected").symlink_to("node_modules/@example/tool/cli.js")
    with pytest.raises(ValueError, match="unapproved npm runtime link"):
        probe["same_bundle"](installed, reviewed)


def test_expected_archive_requires_qualified_portable_digest(tmp_path: Path) -> None:
    report = tmp_path / "portable-archive.json"
    data = {
        "baseline_integrity": probe["ARCHIVE"],
        "archive_integrity": probe["PORTABLE_ARCHIVE"],
    }
    report.write_text(json.dumps(data))
    assert probe["expected_archive"](tmp_path) == probe["PORTABLE_ARCHIVE"]
    data["archive_integrity"] = "sha512-" + "A" * 86 + "=="
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="invalid portable archive provenance"):
        probe["expected_archive"](tmp_path)
