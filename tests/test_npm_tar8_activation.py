"""Verify the managed layout does not silently migrate a legacy installation."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "scripts/validation/activate_npm_tar8_candidate.py"))


def test_new_prefix_has_private_directories(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    probe["layout"](prefix)
    for path in (prefix, prefix / "bin", prefix / "lib", prefix / "releases"):
        assert path.is_dir()
        assert path.stat().st_mode & 0o077 == 0
    assert not (prefix / "current").exists()


def test_read_only_prefix_check_does_not_create_directories(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    probe["layout"](prefix, create=False)
    assert not prefix.exists()


def test_legacy_tree_is_preserved_and_refused(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    probe["layout"](prefix)
    legacy = prefix / "lib/node_modules"
    legacy.mkdir()
    marker = legacy / "legacy-marker"
    marker.write_text("unchanged")
    with pytest.raises(ValueError, match="legacy or foreign installation"):
        probe["layout"](prefix, create=False)
    assert marker.read_text() == "unchanged"


def test_foreign_cli_link_is_refused(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    probe["layout"](prefix)
    cli = prefix / "bin/openclaw"
    cli.symlink_to("/usr/bin/openclaw")
    with pytest.raises(ValueError, match="foreign link"):
        probe["layout"](prefix)
    assert cli.is_symlink()


def test_private_prefix_is_required(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    prefix.mkdir(mode=0o755)
    with pytest.raises(ValueError, match="private and user-owned"):
        probe["layout"](prefix)


def test_active_check_refuses_an_unactivated_prefix(tmp_path: Path) -> None:
    prefix = tmp_path / "managed"
    probe["layout"](prefix)
    with pytest.raises(ValueError, match="unapproved active link"):
        probe["verify_active"](prefix)
    assert not (prefix / "current").exists()
