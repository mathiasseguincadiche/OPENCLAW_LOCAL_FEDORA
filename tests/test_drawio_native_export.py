"""D05b: deterministic isolation arguments and bounded PNG validation, not native execution."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

# Loaded before ``shutil.which`` is replaced below: pypdf looks for its own decoder only once, and
# would keep our fake podman for the whole session, whatever the order of the tests.
import pypdf.filters  # noqa: F401
import pytest
from PIL import Image
from pypdf import PdfWriter

from clawfedora import drawio_native_export
from clawfedora.drawio_native_export import (
    EXPORT_SCRIPT,
    _command,
    _image,
    _png,
    export_native,
    export_png,
)


def test_native_export_command_never_uses_network_or_host_display(tmp_path: Path) -> None:
    image = "sha256:" + "a" * 64
    source, output = tmp_path / "input", tmp_path / "output"
    command = _command("/usr/bin/podman", image, "test-container", source, output, 2)
    for option in (
        "--pull=never", "--network=none", "--cap-drop=ALL", "--read-only",
        "--remote=false", "--http-proxy=false", "--image-volume=ignore",
        "--security-opt=no-new-privileges", "--userns=keep-id", "--log-driver=none",
    ):
        assert option in command
    assert command[-4:] == ["-ec", EXPORT_SCRIPT, "export", "2"]
    assert f"{source}:/input:ro,Z" in command
    assert f"{output}:/output:rw,Z" in command
    assert "--no-sandbox" not in EXPORT_SCRIPT
    assert "rpm -V drawio" in EXPORT_SCRIPT
    assert "--disable-update" in EXPORT_SCRIPT
    assert "DISPLAY" not in command
    for invalid in ("latest", "drawio:32.8.0", "sha256:" + "G" * 64):
        with pytest.raises(ValueError):
            _image(invalid)
    with pytest.raises(ValueError):
        _command("podman", image, "test", source, output, True)


def test_native_png_is_bounded_and_decoded(tmp_path: Path) -> None:
    path = tmp_path / "view.png"
    Image.new("RGB", (20, 15), "white").save(path)
    raw, dimensions = _png(path)
    assert raw == path.read_bytes()
    assert dimensions == {"width": 20, "height": 15}
    path.write_bytes(raw[:24])
    with pytest.raises((OSError, ValueError, SyntaxError)):
        _png(path)
    path.unlink()
    path.symlink_to(tmp_path / "other.png")
    with pytest.raises(ValueError):
        _png(path)


@pytest.mark.parametrize("kind", ["png", "svg", "pdf"])
def test_export_persists_only_checked_private_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    """Fake the container process; this cannot establish native rendering."""
    (tmp_path / ".openclaw-fedora-runtime").touch()
    rpm = tmp_path / "fixture.rpm"
    rpm.write_bytes(b"synthetic rpm")
    candidate = {
        "drawio": '<mxfile><diagram clawfedoraNativeCandidate="1"/></mxfile>',
        "state": "NATIVE_SOURCE_CANDIDATE_NOT_RENDERED",
    }
    monkeypatch.setattr(drawio_native_export.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(drawio_native_export, "require_storage", lambda _: None)
    monkeypatch.setattr(drawio_native_export.shutil, "which", lambda _: "/usr/bin/podman")
    monkeypatch.setattr(drawio_native_export, "_probe", lambda *_: None)
    monkeypatch.setattr(drawio_native_export, "verify_rpm", lambda *_: {"sha256": "a" * 64})
    monkeypatch.setattr(drawio_native_export, "prepare_candidate", lambda *_: candidate)
    calls: list[list[str]] = []

    def process(command: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        if "run" in command:
            target = next(value for value in command if value.endswith(":/output:rw,Z"))
            output = Path(target.split(":")[0]) / f"view.{kind}"
            if kind == "png":
                Image.new("RGB", (20, 15), "white").save(output)
            elif kind == "svg":
                output.write_text(
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 15">'
                    '<path d="M 0 0 L 10 10"/></svg>'
                )
            else:
                writer = PdfWriter()
                writer.add_blank_page(width=20, height=15)
                writer.write(output)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(drawio_native_export.subprocess, "run", process)
    if kind == "png":
        result = export_png(tmp_path, {}, [], tmp_path, rpm, "sha256:" + "b" * 64, 1)
    else:
        result = export_native(tmp_path, {}, [], tmp_path, rpm, "sha256:" + "b" * 64, 1,
                               kind=kind)
    output = tmp_path / result["output"]
    assert sorted(p.name for p in output.iterdir()) == [
        "candidate.drawio", "receipt.json", f"view.{kind}",
    ]
    receipt = json.loads((output / "receipt.json").read_text())
    assert receipt["native_rendering"] == f"{kind.upper()}_PRODUCED_NOT_VISUALLY_QUALIFIED"
    assert receipt["format"] == kind
    assert type(receipt["container_elapsed_ms"]) is int
    assert receipt["container_elapsed_ms"] >= 0
    assert receipt["publication"] == "NOT_AUTHORIZED"
    assert "rm" in calls[-1]
    assert output.stat().st_mode & 0o077 == 0
    assert (output / f"view.{kind}").stat().st_mode & 0o222 == 0
