from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/verify_npm_tar8_rebuild.py")
)


def write_tar(root: Path, rel: str, version: str) -> None:
    manifest = root / rel / "package.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"name": "tar", "version": version}))


def test_runtime_inventory_accepts_only_expected_tar(tmp_path: Path) -> None:
    write_tar(tmp_path, "node_modules/tar", "8.1.1")
    assert probe["inventory"](tmp_path) == {"node_modules/tar/package.json": "8.1.1"}


@pytest.mark.parametrize("version", ["7.5.22", "8.0.5", "8.1.1"])
def test_runtime_inventory_refuses_nested_tar(tmp_path: Path, version: str) -> None:
    write_tar(tmp_path, "node_modules/tar", "8.1.1")
    write_tar(tmp_path, "node_modules/example/node_modules/tar", version)
    with pytest.raises(ValueError, match="tar"):
        probe["inventory"](tmp_path)


@pytest.mark.parametrize("rel", [
    "node_modules/promzard", "node_modules/init-package-json",
    "node_modules/example/node_modules/promzard",
])
def test_runtime_inventory_refuses_removed_npm_init_dependencies(tmp_path: Path, rel: str) -> None:
    write_tar(tmp_path, "node_modules/tar", "8.1.1")
    (tmp_path / rel).mkdir(parents=True)
    with pytest.raises(ValueError, match="removed npm init"):
        probe["inventory"](tmp_path)


def test_runtime_inventory_refuses_missing_tar(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inventory"):
        probe["inventory"](tmp_path)


def test_frozen_lock_refuses_unknown_bytes(tmp_path: Path) -> None:
    (tmp_path / "package-lock.json").write_text("{}")
    with pytest.raises(ValueError, match="reviewed regenerated lock"):
        probe["frozen_lock"](tmp_path, tmp_path)
