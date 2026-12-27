"""A02: uninstall stops the *managed* Gateway and proves it before removing anything.

Every scenario runs the real ``claw_uninstall_gateway`` from scripts/linux/lib/runtime.sh
with a temporary HOME and stub ``systemctl``/``openclaw`` commands: nothing on the host is
stopped, installed or removed.
"""

from __future__ import annotations

import os
import shlex
import socket
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_SH = ROOT / "scripts/linux/lib/runtime.sh"

SYSTEMCTL = """#!/usr/bin/env bash
echo "systemctl $*" >> "$FAKE_LOG"
case "$2" in
  show)
    [[ "${FAKE_BUS:-up}" == up ]] || exit 1
    own="$HOME/.config/systemd/user/openclaw-gateway.service"
    path="${FAKE_FRAGMENT:-}"
    [[ -n "$path" || ! ( -e "$own" || -L "$own" ) ]] || path="$own"
    echo "LoadState=$([[ -n "$path" ]] && echo loaded || echo not-found)"
    echo "FragmentPath=$path" ;;
  stop) exit "${FAKE_STOP_RC:-0}" ;;
  is-active) [[ "${FAKE_ACTIVE:-0}" == 1 ]] ;;
  disable) exit "${FAKE_DISABLE_RC:-0}" ;;
  *) exit 0 ;;
esac
"""
OPENCLAW = """#!/usr/bin/env bash
echo "openclaw $*|${OPENCLAW_STATE_DIR:-}|${OPENCLAW_CONFIG_PATH:-unset}" >> __LOG__
"""


def _executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


@contextmanager
def _port(listening: bool) -> Iterator[int]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
        if listening:
            sock.listen(4)
            yield port
            return
    yield port  # closed: nothing listens there any more


@pytest.fixture
def host(tmp_path: Path) -> dict[str, Path]:
    home = tmp_path / "home"
    stubs = tmp_path / "stubs"
    _executable(stubs / "systemctl", SYSTEMCTL)
    return {"home": home, "stubs": stubs, "log": tmp_path / "calls.log",
            "state": tmp_path / "data/IA/Openclaw/state/openclaw"}


def _run(host: dict[str, Path], port: int, **fake: str) -> subprocess.CompletedProcess[str]:
    _executable(host["home"] / ".openclaw/bin/openclaw",
                OPENCLAW.replace("__LOG__", shlex.quote(str(host["log"]))))
    host["log"].touch()
    env = {
        # A fresh terminal: ~/.openclaw/bin is NOT on the PATH.
        "PATH": f"{host['stubs']}:/usr/bin:/bin",
        "HOME": str(host["home"]),
        "FAKE_LOG": str(host["log"]),
        # Another OpenClaw instance (default state) that must not be targeted.
        "OPENCLAW_STATE_DIR": str(host["home"] / ".openclaw"),
        "OPENCLAW_CONFIG_PATH": str(host["home"] / "elsewhere.json"),
        "CLAW_GATEWAY_STOP_WAIT": "1",
        **fake,
    }
    script = 'source "$1"; claw_uninstall_gateway "$2" "$3"'
    return subprocess.run(
        ["bash", "-c", script, "bash", str(RUNTIME_SH), str(host["state"]), str(port)],
        capture_output=True, text=True, env=env, timeout=30, check=False,
    )


def _calls(host: dict[str, Path]) -> list[str]:
    return host["log"].read_text().splitlines()


def _unit(host: dict[str, Path], text: str | None = None) -> Path:
    unit = host["home"] / ".config/systemd/user/openclaw-gateway.service"
    unit.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        text = subprocess.run(
            ["bash", "-c", f"source {RUNTIME_SH}; claw_gateway_unit"],
            capture_output=True, text=True, check=True).stdout
    unit.write_text(text)
    return unit


def test_the_managed_unit_and_its_complement_are_removed(host: dict[str, Path]) -> None:
    unit = _unit(host)
    drop_in = host["home"] / ".config/systemd/user/openclaw-gateway.service.d/openclaw-daily.conf"
    drop_in.parent.mkdir(parents=True)
    drop_in.write_text("[Service]\n")
    with _port(listening=False) as port:
        result = _run(host, port)
    assert result.returncode == 0, result.stderr
    calls = _calls(host)
    stop = calls.index("systemctl --user stop openclaw-gateway.service")
    disable = calls.index("systemctl --user disable openclaw-gateway.service")
    assert stop < disable < calls.index("systemctl --user daemon-reload")
    # The CLI refuses every service command for a state outside ~/.openclaw: never called.
    assert not any(call.startswith("openclaw") for call in calls)
    assert not unit.exists() and not drop_in.parent.exists()
    assert "GATEWAY_STOP=CONFIRMED" in result.stdout
    assert "GATEWAY_UNINSTALL=PASS" in result.stdout


@pytest.mark.parametrize(
    ("fake", "reason"),
    [({"FAKE_ACTIVE": "1"}, "encore actif"), ({"FAKE_STOP_RC": "1"}, "refusé par systemd")],
)
def test_unconfirmed_stop_removes_nothing(
    host: dict[str, Path], fake: dict[str, str], reason: str
) -> None:
    unit = _unit(host)
    with _port(listening=False) as port:
        result = _run(host, port, **fake)
    assert result.returncode == 2 and unit.exists()
    assert reason in result.stderr
    assert not any("disable" in call for call in _calls(host))


def test_port_still_answering_blocks_the_uninstall(host: dict[str, Path]) -> None:
    _unit(host)
    with _port(listening=True) as port:
        result = _run(host, port)
    assert result.returncode == 2
    assert f"port {port} répond encore" in result.stderr
    assert not any("disable" in call for call in _calls(host))


def test_a_refused_disable_keeps_the_definition(host: dict[str, Path]) -> None:
    unit = _unit(host)
    with _port(listening=False) as port:
        result = _run(host, port, FAKE_DISABLE_RC="1")
    assert result.returncode == 2
    assert "données intactes" in result.stderr and unit.exists()


READ_ONLY = ("systemctl --user show ", "systemctl --user is-active ")


def _only_read(host: dict[str, Path]) -> bool:
    return all(call.startswith(READ_ONLY) for call in _calls(host))


def _foreign(host: dict[str, Path], kind: str) -> tuple[Path, dict[str, str]]:
    if kind == "elsewhere":
        unit = host["home"].parent / "usr/lib/systemd/user/openclaw-gateway.service"
        unit.parent.mkdir(parents=True)
        unit.write_text("[Service]\nExecStart=/usr/bin/true\n")
        return unit, {"FAKE_FRAGMENT": str(unit)}
    if kind == "over-ours":
        _unit(host)
        return _foreign(host, "elsewhere")
    unit = _unit(host, "[Service]\nExecStart=/usr/bin/true\n")
    if kind == "masked":
        unit.unlink()
        unit.symlink_to("/dev/null")
    elif kind == "linked":
        ours = _unit(host).rename(host["home"] / "copie.service")
        unit.symlink_to(ours)
    return unit, {}


@pytest.mark.parametrize("kind", ["plain", "masked", "linked", "elsewhere", "over-ours"])
def test_a_unit_of_another_installation_is_left_alone(
    host: dict[str, Path], kind: str,
) -> None:
    unit, fake = _foreign(host, kind)
    drop_in = host["home"] / ".config/systemd/user/openclaw-gateway.service.d/openclaw-daily.conf"
    drop_in.parent.mkdir(parents=True)
    drop_in.write_text("[Service]\n")
    before = os.readlink(unit) if unit.is_symlink() else unit.read_text()
    with _port(listening=True) as port:  # its Gateway keeps running
        result = _run(host, port, FAKE_ACTIVE="1", **fake)
    assert result.returncode == 2
    assert "n'a pas été écrit par ClawFedora" in result.stderr
    assert "Rien n'a été changé" in result.stderr and "09-entretenir.md" in result.stderr
    assert _only_read(host), _calls(host)
    assert before == (os.readlink(unit) if unit.is_symlink() else unit.read_text())
    assert drop_in.exists()


def test_an_owner_nobody_can_tell_is_refused(host: dict[str, Path]) -> None:
    unit = _unit(host)
    with _port(listening=False) as port:
        result = _run(host, port, FAKE_BUS="down")
    assert result.returncode == 2 and "systemd ne répond pas" in result.stderr
    assert _only_read(host) and unit.exists()


def test_a_second_uninstall_finds_nothing_to_do(host: dict[str, Path]) -> None:
    _unit(host)
    with _port(listening=False) as port:
        assert _run(host, port).returncode == 0
        host["log"].write_text("")
        again = _run(host, port)
    assert again.returncode == 0, again.stderr
    assert "GATEWAY_STOP=ABSENT" in again.stdout and _only_read(host)


def test_nothing_installed_is_a_clean_no_op(host: dict[str, Path]) -> None:
    with _port(listening=False) as port:
        result = _run(host, port)
    assert result.returncode == 0, result.stderr
    assert "GATEWAY_STOP=ABSENT" in result.stdout
    assert not any(call.startswith("openclaw") for call in _calls(host))


def test_unknown_listener_without_any_managed_gateway_is_refused(host: dict[str, Path]) -> None:
    with _port(listening=True) as port:
        result = _run(host, port)
    assert result.returncode == 2


def test_uninstall_script_proves_the_stop_before_the_first_deletion() -> None:
    text = (ROOT / "scripts/linux/10_uninstall.sh").read_text(encoding="utf-8")
    assert "gateway stop || true" not in text
    assert "gateway uninstall || true" not in text
    assert "command -v openclaw" not in text
    lock = text.index("claw_lock_worker\n")
    stop = text.index('claw_uninstall_gateway "$STATE_ROOT"')
    gate = text.index("claw_retire_units clawfedora-inference-gate.service")
    first_removal = text.index("rm -f")
    assert stop < text.index('25_night_watch.sh" remove --apply') < gate < first_removal
    cleanup = text.index("cleanup --apply")
    assert lock < stop < first_removal < cleanup
    assert os.access(ROOT / "scripts/linux/10_uninstall.sh", os.X_OK)


@pytest.mark.parametrize("state", ["", "relative/state/openclaw", "/tmp/unmanaged"])
def test_invalid_state_refused_before_any_gateway_command(
    host: dict[str, Path], state: str,
) -> None:
    _executable(host["home"] / ".openclaw/bin/openclaw", OPENCLAW)
    host["log"].touch()
    env = {
        "PATH": f"{host['stubs']}:/usr/bin:/bin",
        "HOME": str(host["home"]),
        "FAKE_LOG": str(host["log"]),
    }
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; claw_uninstall_gateway "$2"',
         "bash", str(RUNTIME_SH), state],
        env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "état Gateway absolu géré requis" in result.stderr
    assert not _calls(host)


# The whole script, with a synthetic runtime: only the commands that touch the host are stubs.
UNINSTALL = """
set -e

source "$REPO/scripts/linux/lib/runtime.sh"
source "$REPO/scripts/linux/lib/relay.sh"
say() { echo "$*" >> "$FAKE_LOG"; }
claw_runtime_root() { echo "$RUNTIME"; }
claw_lock_worker() { say lock; }
claw_retire_webui() { say retire-webui; }
claw_retire_units() { say "retire $*"; }
claw_relay_present() { [[ "$RELAY" == 1 ]]; }
claw_relay_disable() { say relay-disable; }
claw_port_listening() { [[ "${PORT_OPEN:-0}" == 1 ]]; }
claw_python() { echo "$STUBS/python"; }
source <(sed -e '/^source /d' -e '/^REPO_ROOT=/s|=.*|="$REPO"|' "$REPO/scripts/linux/10_uninstall.sh")
"""


def _uninstall(host: dict[str, Path], **env: str) -> subprocess.CompletedProcess[str]:
    runtime = host["home"].parent / "data"
    (runtime / "projects").mkdir(parents=True, exist_ok=True)
    (runtime / "projects/note.md").write_text("synthétique")
    _executable(host["stubs"] / "python", '#!/bin/bash\necho "python $*" >> "$FAKE_LOG"\n')
    host["log"].write_text("")
    return subprocess.run(
        ["bash", "-c", UNINSTALL, "bash", "--apply"], capture_output=True, text=True,
        timeout=60, check=False,
        env={"PATH": f"{host['stubs']}:/usr/bin:/bin", "HOME": str(host["home"]),
             "FAKE_LOG": str(host["log"]), "REPO": str(ROOT), "RUNTIME": str(runtime),
             "STUBS": str(host["stubs"]), "RELAY": "0", "CLAW_GATEWAY_STOP_WAIT": "1", **env})


@pytest.mark.parametrize("relay", ["0", "1"])
def test_the_whole_uninstall_stops_before_anything_for_a_foreign_gateway(
    host: dict[str, Path], relay: str,
) -> None:
    unit, _ = _foreign(host, "plain")
    result = _uninstall(host, RELAY=relay, FAKE_ACTIVE="1", PORT_OPEN="1")
    assert result.returncode == 2
    assert "UNINSTALL_RESULT=FAIL" in result.stderr and "Rien n'a été changé" in result.stderr
    assert all(call == "lock" or call.startswith(READ_ONLY) for call in _calls(host)), _calls(host)
    assert unit.exists() and (host["home"].parent / "data/projects/note.md").exists()


def test_a_gateway_started_by_hand_stops_the_uninstall_before_anything(
    host: dict[str, Path],
) -> None:
    result = _uninstall(host, RELAY="1", PORT_OPEN="1")
    assert result.returncode == 2 and "sans service OpenClaw géré" in result.stderr
    assert "relay-disable" not in _calls(host) and "retire-webui" not in _calls(host)


@pytest.mark.parametrize("relay", ["0", "1"])
def test_the_whole_uninstall_of_our_gateway(host: dict[str, Path], relay: str) -> None:
    unit = _unit(host)
    result = _uninstall(host, RELAY=relay)
    assert result.returncode == 0, result.stderr
    calls = _calls(host)
    assert ("relay-disable" in calls) == (relay == "1")
    if relay == "1":
        assert calls.index("relay-disable") < calls.index(
            "systemctl --user stop openclaw-gateway.service")
    assert not unit.exists() and any("cleanup --apply" in call for call in calls)
    assert _uninstall(host).returncode == 0  # and again


@pytest.mark.parametrize("fake", [{"FAKE_STOP_RC": "1"}, {"FAKE_DISABLE_RC": "1"}])
def test_an_interrupted_uninstall_keeps_the_data(
    host: dict[str, Path], fake: dict[str, str],
) -> None:
    unit = _unit(host)
    result = _uninstall(host, **fake)
    assert result.returncode == 2 and "données intactes" in result.stderr
    assert unit.exists() and (host["home"].parent / "data/projects/note.md").exists()
    assert not any("cleanup" in call for call in _calls(host))


@pytest.mark.parametrize(("script", "effect"), [
    ("06_install.sh", 'DELIVERY="'),
    ("09_repair.sh", '08_backup_restore.sh" backup'),
    ("10_uninstall.sh", "claw_retire_webui ||"),
    ("11_daily_profile.sh", 'case "$ACTION" in\n  configure-ollama)'),
    ("12_upgrade.sh", "finish()"),
    ("17_web_access.sh", "systemctl --user stop"),
    ("18_npm_closure.sh", 'OUTPUT="$(bash'),
    ("28_relay.sh", "claw_relay_disable"),
])
def test_every_command_that_drives_the_gateway_checks_its_owner_first(
    script: str, effect: str,
) -> None:
    text = (ROOT / "scripts/linux" / script).read_text(encoding="utf-8")
    text = text.replace("claw_gateway_can_be_uninstalled", "claw_require_own_gateway")
    assert text.index("claw_require_own_gateway") < text.index(effect)
