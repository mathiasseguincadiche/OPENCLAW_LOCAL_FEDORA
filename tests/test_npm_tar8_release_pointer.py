"""Exercise the actual candidate pointer transaction without touching user state."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "scripts/validation/npm_tar8_release_pointer.py"))
FIRST = "candidate-" + "a" * 32
SECOND = "candidate-" + "b" * 32


def prefix(tmp_path: Path) -> Path:
    root = tmp_path / "prefix"
    root.mkdir(mode=0o700)
    releases = root / "releases"
    releases.mkdir(mode=0o700)
    for name in (FIRST, SECOND):
        candidate = releases / name
        candidate.mkdir(mode=0o700)
        (candidate / "verified").write_text("yes")
    return root


def validate(path: Path) -> None:
    if (path / "verified").read_text() != "yes":
        raise ValueError("unverified release")


def fail(path: Path) -> None:
    raise RuntimeError("health failed")


def test_atomic_activation_and_rollback(tmp_path: Path) -> None:
    root = prefix(tmp_path)
    probe["activate"](root, FIRST, validate, validate)
    assert probe["current"](root) == FIRST
    with pytest.raises(RuntimeError, match="health failed"):
        probe["activate"](root, SECOND, validate, fail)
    assert probe["current"](root) == FIRST
    probe["activate"](root, SECOND, validate, validate)
    assert probe["current"](root) == SECOND


def test_initial_failure_removes_pointer(tmp_path: Path) -> None:
    root = prefix(tmp_path)
    with pytest.raises(RuntimeError):
        probe["activate"](root, FIRST, validate, fail)
    assert probe["current"](root) is None


def test_invalid_previous_blocks_activation(tmp_path: Path) -> None:
    root = prefix(tmp_path)
    probe["activate"](root, FIRST, validate, validate)
    (root / "releases" / FIRST / "verified").write_text("no")
    with pytest.raises(ValueError, match="unverified"):
        probe["activate"](root, SECOND, validate, validate)
    assert probe["current"](root) == FIRST


@pytest.mark.parametrize("target", ["/tmp", "../legacy", "releases/legacy"])
def test_foreign_current_link_is_refused(tmp_path: Path, target: str) -> None:
    root = prefix(tmp_path)
    (root / "current").symlink_to(target)
    with pytest.raises(ValueError, match="unapproved current"):
        probe["activate"](root, FIRST, validate, validate)


def test_release_symlink_is_refused(tmp_path: Path) -> None:
    root = prefix(tmp_path)
    target = root / "releases" / SECOND
    (target / "verified").unlink()
    target.rmdir()
    target.symlink_to(FIRST)
    with pytest.raises(ValueError, match="unapproved release directory"):
        probe["activate"](root, SECOND, validate, validate)
