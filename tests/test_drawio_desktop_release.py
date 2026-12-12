"""A byte match does not attest package signatures, installation or native rendering."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.drawio_desktop_release import verify_rpm

ROOT = Path(__file__).resolve().parents[1]
NAME = "drawio-x86_64-32.8.0.rpm"


def _lock() -> dict[str, Any]:
    value: dict[str, Any] = json.loads(
        (ROOT / "config/drawio/desktop-release-lock.json").read_text(encoding="utf-8")
    )
    return value


def test_upstream_pin_matches_desktop_inventory_not_independent_core() -> None:
    lock = _lock()
    inventory = json.loads(
        (ROOT / "config/drawio/catalog-inventory.json").read_text(encoding="utf-8")
    )
    assert lock["tag"] == "v32.8.0"
    assert lock["release_id"] == 467451502
    assert lock["asset"]["name"] == NAME
    assert lock["asset"]["id"] == 826317232
    assert lock["asset"]["size"] == 112746604
    assert lock["asset"]["sha256"] == (
        "06218d0259b7e6a8cfc95c9d5be7518d63bb95ec097fc36354839f8ca3453594"
    )
    assert lock["core_submodule_commit"] == inventory["desktop_core_submodule_commit"]
    assert lock["installation"] == "NOT_RUN"
    assert lock["signature_verification"] == "NOT_RUN"


def _fixture(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    lock = _lock()
    data = b"synthetic bytes, not an actual rpm"
    path = tmp_path / NAME
    path.write_bytes(data)
    lock["asset"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    return path, lock


def test_byte_verification_is_read_only(tmp_path: Path) -> None:
    path, lock = _fixture(tmp_path)
    before = path.read_bytes()
    result = verify_rpm(path, lock)
    assert result["assessment"] == "PINNED_RPM_BYTES_VERIFIED"
    assert result["installation"] == result["signature_verification"] == "NOT_RUN"
    assert result["native_rendering"] == "NOT_TESTED"
    assert path.read_bytes() == before


def test_modified_truncated_and_linked_packages_are_refused(tmp_path: Path) -> None:
    path, lock = _fixture(tmp_path)
    data = path.read_bytes()
    path.write_bytes(b"x" * len(data))
    with pytest.raises(ValueError, match="SHA-256"):
        verify_rpm(path, lock)
    path.write_bytes(data[:-1])
    with pytest.raises(ValueError, match="taille"):
        verify_rpm(path, lock)
    path.unlink()
    outside = tmp_path / "outside"
    outside.write_bytes(data)
    path.symlink_to(outside)
    with pytest.raises(ValueError, match="lié"):
        verify_rpm(path, lock)


def test_wrong_release_architecture_or_filename_is_refused(tmp_path: Path) -> None:
    path, lock = _fixture(tmp_path)
    with pytest.raises(ValueError, match="nom"):
        verify_rpm(path.with_name("another.rpm"), lock)
    with pytest.raises(ValueError, match="verrou"):
        verify_rpm(path, {**lock, "architecture": "aarch64"})
    with pytest.raises(ValueError, match="verrou"):
        verify_rpm(path, {**lock, "tag": "latest"})
