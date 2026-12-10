"""Audit A13: installing from a Live USB session is refused explicitly."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIVE = "BOOT_IMAGE=/images/pxeboot/vmlinuz root=live:CDLABEL=Fedora-WS-Live-45 rd.live.image quiet"
INSTALLED = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=UUID=1234 ro rootflags=subvol=root rhgb quiet"


def _cmdline(tmp_path: Path, content: str) -> dict[str, str]:
    path = tmp_path / "cmdline"
    path.write_text(content + "\n", encoding="utf-8")
    return {**os.environ, "CLAW_PROC_CMDLINE": str(path)}


@pytest.mark.parametrize(
    ("content", "live"),
    [(LIVE, True), (INSTALLED, False),
     ("root=live:LABEL=x quiet", True), ("rd.live.imagefoo quiet", False)],
)
def test_runtime_library_detects_live_session(tmp_path: Path, content: str, live: bool) -> None:
    result = subprocess.run(
        ["bash", "-c", "source scripts/linux/lib/runtime.sh; claw_is_live_session"],
        cwd=ROOT, env=_cmdline(tmp_path, content), check=False,
    )
    assert (result.returncode == 0) is live


def test_bootstrap_apply_is_refused_in_live_session(tmp_path: Path) -> None:
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/linux/00_bootstrap.sh"), "--apply"],
        cwd=tmp_path, env=_cmdline(tmp_path, LIVE),
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "session Live USB détectée" in result.stderr
    assert "16_live_usb_preflight.sh" in result.stderr


def test_live_guard_runs_before_any_system_change() -> None:
    bootstrap = (ROOT / "scripts/linux/00_bootstrap.sh").read_text(encoding="utf-8")
    guard = bootstrap.index("if claw_is_live_session; then")
    for marker in ("as_root()", "command -v dnf5", "/etc/os-release"):
        assert guard < bootstrap.index(marker), marker
