"""The offline image plan verifies a complete manifest, never claims a real build."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from clawfedora import drawio_renderer_image
from clawfedora.drawio_renderer_image import build_image, verify_payload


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


def test_offline_build_plan_and_simulated_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = tmp_path / "payload"
    payload.mkdir()
    lock = _fixture(payload)
    config = tmp_path / "config/drawio"
    config.mkdir(parents=True)
    (config / "desktop-release-lock.json").write_text(json.dumps(lock))
    recipe = tmp_path / "containers/drawio/Containerfile"
    recipe.parent.mkdir(parents=True)
    recipe.write_text("synthetic recipe, not executed")
    (tmp_path / ".openclaw-fedora-runtime").touch()
    monkeypatch.setattr(drawio_renderer_image, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(drawio_renderer_image.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(drawio_renderer_image, "require_storage", lambda _: None)
    monkeypatch.setattr(drawio_renderer_image.shutil, "which", lambda _: "/usr/bin/podman")
    monkeypatch.setattr(drawio_renderer_image, "_probe", lambda *_: None)
    calls: list[list[str]] = []

    def process(command: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        Path(command[command.index("--iidfile") + 1]).write_text("sha256:" + "b" * 64)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(drawio_renderer_image.subprocess, "run", process)
    base = "sha256:" + "a" * 64
    plan = build_image(tmp_path, base, payload)
    assert plan["status"] == "PLAN_ONLY" and not calls
    assert plan["approved"] is False
    built = build_image(tmp_path, base, payload, apply=True)
    assert built["status"] == "BUILT_NOT_QUALIFIED"
    assert built["image_id"] == "sha256:" + "b" * 64 and built["approved"] is False
    assert "--network=none" in calls[0] and "--pull=never" in calls[0]
