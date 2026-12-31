from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/stage_npm_tar8_source.py")
)


def test_manifest_migration_preserves_other_bytes_and_fields() -> None:
    raw = b'{ "name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"} }\n'
    result = probe["migrate_manifest"](raw, ("npm", "12.2.3", "^7.5.22"))
    assert result == raw.replace(b"^7.5.22", b"8.2.3")
    assert json.loads(result)["dependencies"] == {"tar": "8.2.3"}


@pytest.mark.parametrize("data", [
    {"name": "other", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"}},
    {"name": "npm", "version": "12.2.4", "dependencies": {"tar": "^7.5.22"}},
    {"name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.23"}},
    {
        "name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"},
        "devDependencies": {"tar": "^7.5.22"},
    },
])
def test_manifest_migration_rejects_unexpected_or_ambiguous_source(data: dict) -> None:
    with pytest.raises(ValueError):
        probe["migrate_manifest"](json.dumps(data).encode(), ("npm", "12.2.3", "^7.5.22"))


def test_source_lock_refuses_unknown_blob() -> None:
    with pytest.raises(ValueError, match="source lock blob"):
        probe["verify_lock"](b'{"lockfileVersion":3}')


INIT_SOURCE = (
    "const { statSync } = require('node:fs')\n"
    "const initJson = require('init-package-json')\n"
    "const npa = require('npm-package-arg')\n"
    "  async template (path = process.cwd()) {\n"
    "    // no args, uses classic init-package-json boilerplate\n"
    "    try {\n"
    "      const data = await input.read(() => initJson(path, initFile, this.npm.config))\n"
    "      return data\n"
)


def test_npm_init_template_refuses_instead_of_loading_promzard() -> None:
    result = probe["migrate_npm_init"](INIT_SOURCE)
    assert "require('init-package-json')" not in result and "initJson" not in result
    assert "code: 'EUNSUPPORTED'" in result
    # Everything else, including `npm init <initializer>`, is left byte for byte.
    assert result.startswith("const { statSync } = require('node:fs')\nconst npa")
    assert result.endswith("      })\n      return data\n")


@pytest.mark.parametrize("source", [
    INIT_SOURCE.replace("const initJson = require('init-package-json')\n", ""),
    INIT_SOURCE + INIT_SOURCE,
    INIT_SOURCE + "const other = initJson\n",
])
def test_npm_init_migration_rejects_unexpected_source(source: str) -> None:
    with pytest.raises(ValueError):
        probe["migrate_npm_init"](source)


MANIFEST = (
    b'{\n  "name": "npm",\n  "dependencies": {\n'
    b'    "ini": "^7.0.0",\n    "init-package-json": "^9.0.0",\n    "is-cidr": "^7.0.0"\n'
    b'  },\n  "bundleDependencies": [\n'
    b'    "ini",\n    "init-package-json",\n    "is-cidr"\n  ]\n}\n'
)


def test_init_package_json_leaves_dependencies_and_bundle_only() -> None:
    result = probe["drop_init_package_json"](MANIFEST)
    data = json.loads(result)
    assert data["dependencies"] == {"ini": "^7.0.0", "is-cidr": "^7.0.0"}
    assert data["bundleDependencies"] == ["ini", "is-cidr"]
    assert result == MANIFEST.replace(b'    "init-package-json": "^9.0.0",\n', b"").replace(
        b'    "init-package-json",\n', b""
    )


@pytest.mark.parametrize("manifest", [
    MANIFEST.replace(b'"init-package-json": "^9.0.0"', b'"init-package-json": "^9.0.1"'),
    MANIFEST.replace(b'    "init-package-json",\n', b""),
    MANIFEST.replace(b'"is-cidr"\n  ]', b'"is-cidr",\n    "init-package-json"\n  ]'),
])
def test_init_package_json_removal_rejects_unexpected_manifest(manifest: bytes) -> None:
    with pytest.raises(ValueError):
        probe["drop_init_package_json"](manifest)


MATCHERS = b'{ "name": "npm", "dependencies": { "glob": "^13.0.6", "minimatch": "^10.2.5" } }\n'
EDGES = {"glob": ("^13.0.6", "15.0.17"), "minimatch": ("^10.2.5", "11.0.28")}


def test_matcher_migration_changes_only_the_reviewed_ranges() -> None:
    result = probe["migrate_matchers"](MATCHERS, EDGES)
    assert result == MATCHERS.replace(b"^13.0.6", b"15.0.17").replace(b"^10.2.5", b"11.0.28")
    assert probe["migrate_matchers"](MATCHERS, {}) == MATCHERS


@pytest.mark.parametrize("raw", [
    MATCHERS.replace(b"^10.2.5", b"^10.2.6"),
    MATCHERS.replace(b', "minimatch": "^10.2.5"', b""),
    MATCHERS.replace(b" }\n", b', "devDependencies": { "glob": "^13.0.6" } }\n'),
])
def test_matcher_migration_rejects_unexpected_or_ambiguous_source(raw: bytes) -> None:
    with pytest.raises(ValueError):
        probe["migrate_matchers"](raw, EDGES)


def test_glob_is_chosen_for_the_four_reviewed_packages_only() -> None:
    raw = b'{\n  "name": "npm",\n  "scripts": {\n    "x": "y"\n  }\n}\n'
    result = probe["add_overrides"](raw)
    four = ("@npmcli/map-workspaces", "@npmcli/package-json", "cacache", "npm-packlist")
    assert json.loads(result) == {**json.loads(raw), "overrides": {
        name: {"glob": "$glob"} for name in four}}
    for refused in (result, raw.replace(b"scripts", b"other")):
        with pytest.raises(ValueError, match="unexpected overrides"):
            probe["add_overrides"](refused)


def test_only_the_reviewed_lock_entries_are_resolved_again(monkeypatch: pytest.MonkeyPatch) -> None:
    refresh = probe["refresh_lock"]
    names = probe["REFRESHED"]
    packages = {name: {"version": "1.0.0"} for name in (*names, "node_modules/semver")}
    monkeypatch.setitem(refresh.__globals__, "verify_lock", json.loads)
    kept = json.loads(refresh(json.dumps({"packages": packages}).encode()))
    assert kept == {"packages": {"node_modules/semver": {"version": "1.0.0"}}}
    for change in ({"dev": True}, None):
        broken = dict(packages)
        if change is None:
            del broken[names[0]]
        else:
            broken[names[0]] = change
        with pytest.raises(ValueError, match="unexpected locked entry"):
            refresh(json.dumps({"packages": broken}).encode())
