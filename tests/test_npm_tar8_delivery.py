"""Fail-closed delivery input checks without accessing a registry."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "scripts/validation/prepare_npm_tar8_delivery.py"))


def inputs(root: Path) -> Path:
    root.mkdir()
    for path in probe["FILES"]:
        target = root / path
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(b"fixture")
    return root


def test_delivery_export_copies_only_fixed_input_files(tmp_path: Path) -> None:
    source = inputs(tmp_path / "source")
    (source / "private-state.json").write_text("never exported")
    dest = tmp_path / "delivery"
    probe["export"](source, dest)
    probe["check_files"](dest)
    assert not (dest / "private-state.json").exists()


@pytest.mark.parametrize("defect", ["missing", "extra", "symlink", "directory"])
def test_delivery_rejects_unexpected_entries(tmp_path: Path, defect: str) -> None:
    source = inputs(tmp_path / "source")
    path = source / "package.json"
    if defect == "missing":
        path.unlink()
    elif defect == "extra":
        (source / "unexpected.json").write_text("{}")
    elif defect == "symlink":
        path.unlink()
        path.symlink_to("package-lock.json")
    else:
        (source / "node_modules").mkdir()
    with pytest.raises(ValueError):
        probe["check_files"](source)


def test_delivery_rejects_linked_export_input(tmp_path: Path) -> None:
    source = inputs(tmp_path / "source")
    path = source / "package.json"
    path.unlink()
    path.symlink_to("package-lock.json")
    with pytest.raises(ValueError, match="unapproved export input"):
        probe["export"](source, tmp_path / "delivery")
