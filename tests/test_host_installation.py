"""Defects found by installing on a real, isolated systemd (2026-12-26): each one stopped
the installation of Fedora although every test and every sandbox series was green."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINUX = ROOT / "scripts/linux"
RUNTIME_SH = LINUX / "lib/runtime.sh"
GUIDES = ("docs/INSTALLATION_SIMPLE_FEDORA45.md", "docs/fiches/01-installer.md")


def _bash(script: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False,
                          timeout=60, env={"PATH": os.environ["PATH"], **env})


def test_the_gateway_unit_alone_starts_nothing(tmp_path: Path) -> None:
    unit = _bash(f"source {RUNTIME_SH}; claw_gateway_unit", HOME=str(tmp_path)).stdout
    assert re.findall("^ExecStart=.*$", unit, re.M) == ["ExecStart=/usr/bin/false"]
    assert "WantedBy=default.target" in unit
    daily = (LINUX / "11_daily_profile.sh").read_text(encoding="utf-8")
    # Written after its complement, which resets the command and adds the guards.
    assert daily.index("ExecStart=\nExecStart=/usr/bin/python3") < daily.index(
        'claw_gateway_unit > "$GATEWAY_UNIT"')


@pytest.mark.parametrize(("content", "managed"), [
    ("# Géré par ClawFedora (11_daily_profile.sh)\n[Unit]\n", True),
    ("[Unit]\n", False),
    ("", False),
])
def test_only_our_own_unit_is_replaced(tmp_path: Path, content: str, managed: bool) -> None:
    unit = tmp_path / "openclaw-gateway.service"
    unit.write_text(content, encoding="utf-8")
    link = tmp_path / "lien.service"
    link.symlink_to(unit)
    call = f"source {RUNTIME_SH}; claw_gateway_unit_managed "
    assert (_bash(call + str(unit), HOME=str(tmp_path)).returncode == 0) is managed
    assert _bash(call + str(link), HOME=str(tmp_path)).returncode != 0


def test_no_script_asks_openclaw_to_manage_its_service() -> None:
    """Refused upstream when the state is outside ~/.openclaw, which is always our case."""
    for script in [*LINUX.glob("*.sh"), *LINUX.glob("lib/*.sh")]:
        text = script.read_text(encoding="utf-8")
        assert not re.search(r"gateway (install|uninstall|start|stop|restart)\b(?! OpenClaw)",
                             "\n".join(line for line in text.splitlines()
                                       if not line.lstrip().startswith(("#", "echo", "6.")))
                             ), script.name


@pytest.mark.skipif(shutil.which("zstd") is None, reason="zstd absent")
def test_ollama_stays_usable_when_the_terminal_hides_its_files(tmp_path: Path) -> None:
    """The reception notebook asks for umask 077; sudo keeps it, and only root could then
    run Ollama. The very command of the installer is replayed, without sudo."""
    source, target = tmp_path / "source", tmp_path / "local"
    for folder in (source / "bin", target / "bin"):
        folder.mkdir(parents=True)
    (source / "bin/ollama").write_text("#!/bin/sh\n")
    (source / "bin/ollama").chmod(0o755)
    (source / "bin").chmod(0o700)
    (target / "bin").chmod(0o755)
    archive = tmp_path / "ollama.tar.zst"
    subprocess.run(["tar", "--zstd", "-cf", archive, "-C", source, "bin"], check=True)
    text = (LINUX / "15_verified_installer.sh").read_text(encoding="utf-8")
    block = text[text.index("  umask 022\n"):text.index('  TOOL="/usr/local/bin/ollama"')]
    assert "sudo tar" in block
    done = _bash("umask 077; sudo() { \"$@\"; }; ARCHIVE=" + shlex.quote(str(archive)) + "\n"
                 + block.replace("/usr/local", shlex.quote(str(target))))
    assert done.returncode == 0, done.stderr
    assert (target / "bin").stat().st_mode & 0o777 == 0o755
    assert (target / "bin/ollama").stat().st_mode & 0o777 == 0o755


def test_system_packages_ignore_a_strict_terminal() -> None:
    bootstrap = (LINUX / "00_bootstrap.sh").read_text(encoding="utf-8")
    assert bootstrap.index("\numask 022\n") < bootstrap.index('as_root "${DNF[@]}" install')
    assert "(umask 022; sudo dnf install -y caddy)" in (
        LINUX / "28_relay.sh").read_text(encoding="utf-8")


@pytest.mark.parametrize("guide", GUIDES)
def test_the_guide_gives_the_whole_folder_to_the_account(guide: str) -> None:
    """``install -d`` only applies the owner to the folders it names; the precheck then
    refused /data/IA/Openclaw, left to root."""
    text = (ROOT / guide).read_text(encoding="utf-8")
    command = next(line for line in text.splitlines()
                   if "install -d" in line and "Openclaw/sources" in line)
    assert "/data/IA/Openclaw /data/IA/Openclaw/sources" in command


def test_no_guide_leaves_a_strict_umask_in_the_terminal() -> None:
    for path in (ROOT / "docs").rglob("*.md"):
        assert not re.search(r"^umask 077$", path.read_text(encoding="utf-8"), re.M), path
