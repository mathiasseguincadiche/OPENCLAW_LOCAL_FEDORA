from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/check_npm_rebuild_constraints.py")
)


def fixture() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    packages = {
        "": {"version": "12.2.3", "dependencies": {"tar": "^7.5.22"}},
        "node_modules/pacote": {"version": "22.0.1", "dependencies": {"tar": "^7.4.3"}},
        "node_modules/node-gyp": {"version": "13.0.0", "dependencies": {"tar": "^7.5.4"}},
        "workspaces/libnpmdiff": {"version": "9.0.5", "dependencies": {"tar": "^7.5.1"}},
    }
    metadata = {
        name: {"name": name, "version": "12.2.3", "dependencies": {"tar": "^7.5.22"}}
        for name in probe["CONSUMERS"].values()
    }
    metadata["tar"] = {"name": "tar", "version": "8.0.5"}
    return {"lockfileVersion": 3, "packages": packages}, metadata


def test_source_edges_block_rebuild_without_migration() -> None:
    lock, metadata = fixture()
    report = probe["inspect"](lock, metadata)
    assert report["assessment"] == "SOURCE_MIGRATION_REQUIRED"
    assert len(report["locked_edges"]) == 4
    assert all(e["verdict"] == "CONSTRAINT_BLOCKED" for e in report["locked_edges"])
    assert not report["rebuilt"]
    assert not report["deployment_approved"]


@pytest.mark.parametrize(("spec", "expected"), [
    ("^7.5.22", "CONSTRAINT_BLOCKED"),
    ("^8.0.5", "ALLOWED_BY_DECLARATION"),
    ("8.0.5", "ALLOWED_BY_DECLARATION"),
    ("^8.1.0", "CONSTRAINT_BLOCKED"),
    (">=8.0.5", "UNKNOWN_RANGE"),
    ("*", "UNKNOWN_RANGE"),
])
def test_range_classification(spec: str, expected: str) -> None:
    assert probe["constraint"](spec, (8, 0, 5)) == expected


def test_identity_and_minimum_are_enforced() -> None:
    lock, metadata = fixture()
    metadata["tar"]["version"] = "8.0.4"
    with pytest.raises(ValueError, match="minimum"):
        probe["inspect"](lock, metadata)
    metadata["tar"]["version"] = "8.0.5"
    metadata["pacote"]["name"] = "wrong"
    with pytest.raises(ValueError, match="identity"):
        probe["inspect"](lock, metadata)


def test_latest_consumer_is_not_a_compatibility_proof() -> None:
    lock, metadata = fixture()
    metadata["pacote"]["dependencies"]["tar"] = "^8.0.5"
    report = probe["inspect"](lock, metadata)
    result = next(r for r in report["registry_observations"] if r["name"] == "pacote")
    assert result["assessment"] == "DECLARATIONS_ALLOW_CANDIDATE"
    assert report["assessment"] == "SOURCE_MIGRATION_REQUIRED"
    assert report["strict_audit"] == "NOT_RUN"
