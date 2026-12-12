"""D05b: deterministic isolation arguments and bounded PNG validation, not native execution."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from clawfedora.drawio_native_export import EXPORT_SCRIPT, _command, _image, _png


def test_native_export_command_never_uses_network_or_host_display(tmp_path: Path) -> None:
    image = "sha256:" + "a" * 64
    source, output = tmp_path / "input", tmp_path / "output"
    command = _command("/usr/bin/podman", image, "test-container", source, output, 2)
    for option in (
        "--pull=never", "--network=none", "--cap-drop=ALL", "--read-only",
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
