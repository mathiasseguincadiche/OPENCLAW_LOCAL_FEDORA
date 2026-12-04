from __future__ import annotations

import copy
import runpy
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
        "node_modules/npm/node_modules/tar": {"version": "8.1.1", "inBundle": True},
        "node_modules/openclaw": {
            "version": "2026.12.1",
            "resolved": "https://registry.npmjs.org/openclaw/-/openclaw-2026.12.1.tgz",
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


@pytest.mark.parametrize("defect", ["application", "archive", "old-tar", "escaped-bundle"])
def test_candidate_lock_rejects_drift(defect: str) -> None:
    lock, original = fixture()
    packages = lock["packages"]
    if defect == "application":
        packages["node_modules/openclaw"]["version"] = "2026.12.2"
    elif defect == "archive":
        packages["node_modules/npm"]["integrity"] = "sha512-other"
    elif defect == "old-tar":
        packages["node_modules/npm/node_modules/tar"]["version"] = "7.5.22"
    else:
        packages["node_modules/npm/node_modules/tar"]["inBundle"] = False
    with pytest.raises(ValueError):
        probe["validate_lock"](lock, original)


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
@pytest.mark.parametrize("spec", ["github:example/repo", "file:../../secret.tgz", "https://example.test/x"])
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
