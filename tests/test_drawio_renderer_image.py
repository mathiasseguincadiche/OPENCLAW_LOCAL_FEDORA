"""The offline image plan verifies a complete manifest, never claims a real build."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.drawio_renderer_image import verify_payload


def _fixture(payload: Path) -> dict[str, Any]:
    raw = b"synthetic rpm bytes"
    name = "drawio-x86_64-32.8.0.rpm"
    digest = hashlib.sha256(raw).hexdigest()
    (payload / name).write_bytes(raw)
    manifest = {"schema": 1, "files": {name: {"bytes": len(raw), "sha256": digest}}}
    (payload / "manifest.json").write_text(json.dumps(manifest))
    return {
        "schema": 1, "assessment": "UPSTREAM_RELEASE_METADATA_ONLY",
        "repository": "jgraph/drawio-desktop", "tag": "v32.8.0",
        "architecture": "x86_64", "format": "rpm",
        "asset": {"name": name, "size": len(raw), "sha256": digest},
    }


def test_complete_rpm_inventory_and_no_unlisted_files(tmp_path: Path) -> None:
    lock = _fixture(tmp_path)
    assert verify_payload(tmp_path, lock)["files"] == 1
    extra = tmp_path / "extra.rpm"
    extra.write_bytes(b"extra")
    with pytest.raises(ValueError, match="inventaire"):
        verify_payload(tmp_path, lock)
    extra.unlink()
    rpm = tmp_path / lock["asset"]["name"]
    rpm.write_bytes(b"x" * lock["asset"]["size"])
    with pytest.raises(ValueError, match="empreinte"):
        verify_payload(tmp_path, lock)
    rpm.unlink()
    rpm.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="lié"):
        verify_payload(tmp_path, lock)
