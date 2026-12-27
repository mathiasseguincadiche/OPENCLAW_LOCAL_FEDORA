"""G02.5: exercise the Bash transaction with simulated systemd and file caps."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIB = str(ROOT / "scripts/linux/lib/runtime.sh")


def run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", 'source "$1"; shift;\n' + script, "bash", LIB, *args],
        capture_output=True, text=True, timeout=30, check=False,
    )


@pytest.mark.parametrize("state", ["loaded", "not-found", "masked", "error", ""])
def test_require_actual_loaded_unit(state: str) -> None:
    result = run('''
systemctl() {
  [[ "$1 $2 $3 $4 $5" == 'show ollama.service -p LoadState --value' ]] || return 5
  [[ "$STATE" != error ]] || return 1
  echo "$STATE"
}
STATE="$1"
claw_ollama_require_unit
''', state)
    assert (result.returncode == 0) == (state == "loaded")
    installer = (ROOT / "scripts/linux/06_install.sh").read_text()
    assert 'if ! claw_ollama_require_unit; then' in installer
    assert "INSTALL_RESULT=FAIL unité ollama.service" in installer


@pytest.mark.parametrize("path", ["/home/data", "/root/data", "/run/user/1000/data",
                                  "/tmp/data", "/var/tmp/data", "/data/IA/Openclaw",
                                  "/home-data/IA/Openclaw"])
def test_models_outside_hidden_namespaces(path: str) -> None:
    result = run('claw_ollama_check_model_path "$1"', path)
    assert (result.returncode == 0) == path.startswith(("/data/", "/home-data/"))


def test_indirect_models_path_is_refused(tmp_path: Path) -> None:
    link = tmp_path / "mount"
    link.symlink_to("/home/nonexistent")
    result = run('claw_ollama_check_model_path "$1"', str(link))
    assert result.returncode == 2 and "ProtectHome" in result.stderr


@pytest.mark.parametrize("ready", ["200", "302", "503", "network"])
def test_readiness_bounded_and_no_redirect(ready: str, tmp_path: Path) -> None:
    log = tmp_path / "probes"
    result = run('''
READY="$1"; LOG="$2"
curl() {
  echo "$*" >> "$LOG"
  [[ "$READY" != network ]] || return 7
  echo -n "$READY"
}
systemctl() { [[ "$*" == "is-active --quiet ollama.service" ]]; }
sleep() { :; }
claw_ollama_wait_ready
''', ready, str(log))
    probes = log.read_text().splitlines()
    assert len(probes) == (1 if ready == "200" else 15)
    assert (result.returncode == 0) == (ready == "200")
    assert all("--disable --noproxy *" in line and "--max-time 2" in line
               and "http://127.0.0.1:11434/api/version" in line for line in probes)


@pytest.mark.parametrize(("prior", "cap", "state", "failure"), [
    (True, True, "active", "none"),
    (False, False, "inactive", "none"),
    (True, True, "active", "drift"),
    (False, False, "inactive", "drift"),
    (True, True, "inactive", "restart"),
    (True, False, "active", "timeout"),
    (True, True, "active", "remove"),
    (True, True, "active", "restorecon"),
    (True, True, "active", "rollback"),
    (True, True, "active", "stop-failed"),
    (True, True, "active", "unit-failed"),
    (False, False, "inactive", "unit-failed"),
    (True, True, "active", "unit-failed-sticky"),
    (True, True, "active", "signals"),
])
def test_transaction_restores_configuration_and_state(
    tmp_path: Path, prior: bool, cap: bool, state: str, failure: str,
) -> None:
    drop = tmp_path / "openclaw-daily.conf"
    if prior:
        drop.write_text("OLD\n")
        drop.chmod(0o640)
    (tmp_path / "cap").write_text("legacy" if cap else "")
    (tmp_path / "state").write_text(state)
    result = run(r'''
DIR="$1"; DROP="$DIR/openclaw-daily.conf"; FAIL="$2"
getcap() {
  if [[ "$(cat "$DIR/cap")" == legacy ]]; then echo "$2 cap_perfmon=ep"; fi
}
sudo() {
  echo "$*" >> "$DIR/events"
  case "$1" in
    setcap)
      if [[ "$2" == -r ]]; then
        [[ "$FAIL" != remove ]] || return 1
        : > "$DIR/cap"
      else
        [[ "$2" == cap_perfmon+ep ]] || return 9
        [[ "$FAIL" != rollback ]] || return 1
        echo legacy > "$DIR/cap"
      fi ;;
    systemctl)
      shift
      # Second interruption while restoring: the rollback must ignore it.
      if [[ "$FAIL" == signals && "$1" == stop ]]; then kill -TERM "$BASHPID"; fi
      systemctl "$@" ;;
    restorecon) [[ "$FAIL" != restorecon ]] ;;
    *) command "$@" ;;
  esac
}
is_new() { [[ -f "$DROP" ]] && grep -q '^NEW$' "$DROP"; }
systemctl() {
  case "$1" in
    show) cat "$DIR/state" ;;
    daemon-reload) : ;;
    stop)
      [[ "$FAIL" != stop-failed ]] || return 1
      # Real systemd: stopping a failed unit leaves ActiveState=failed.
      [[ "$(cat "$DIR/state")" == failed ]] || echo inactive > "$DIR/state" ;;
    reset-failed)
      [[ "$FAIL" != unit-failed-sticky ]] || return 1
      if [[ "$(cat "$DIR/state")" == failed ]]; then echo inactive > "$DIR/state"; fi ;;
    restart)
      if is_new && [[ "$FAIL" == restart ]]; then return 1; fi
      if is_new && [[ "$FAIL" == unit-failed* ]]; then echo failed > "$DIR/state"; return 1; fi
      # First interruption while applying: exit 143 through the EXIT trap.
      if is_new && [[ "$FAIL" == signals ]]; then kill -TERM "$BASHPID"; fi
      echo active > "$DIR/state" ;;
    is-active) [[ "$(cat "$DIR/state")" == active ]] ;;
    *) return 9 ;;
  esac
}
claw_ollama_verify_service_hardening() {
  [[ "$FAIL" != drift && "$FAIL" != rollback && "$FAIL" != stop-failed ]]
}
curl() {
  if is_new && [[ "$FAIL" == timeout ]]; then echo -n 503; else echo -n 200; fi
}
sleep() { :; }
claw_ollama_apply_profile /usr/local/bin/ollama /data/IA/Openclaw "$DROP" <<'EOF'
NEW
EOF
''', str(tmp_path), failure)
    events = (tmp_path / "events").read_text()
    if failure == "none":
        assert result.returncode == 0, result.stderr
        assert drop.read_text() == "NEW\n"
        assert not (tmp_path / "cap").read_text()
        assert (tmp_path / "state").read_text().strip() == "active"
    elif failure in {"rollback", "stop-failed", "unit-failed-sticky"}:
        assert result.returncode == 2
        assert "retour arrière Ollama incomplet" in result.stderr
        assert list(tmp_path.glob(".claw-ollama.*"))
        if failure in {"stop-failed", "unit-failed-sticky"}:
            assert "setcap cap_perfmon+ep" not in events
        return
    else:
        assert result.returncode == (143 if failure == "signals" else 2), result.stderr
        assert "OLLAMA_ROLLBACK=PASS" in result.stderr
        if failure.startswith("unit-failed"):
            assert "systemctl reset-failed ollama.service" in events
        if prior:
            assert drop.read_text() == "OLD\n"
            assert drop.stat().st_mode & 0o777 == 0o640
        else:
            assert not drop.exists()
        assert (tmp_path / "cap").read_text().strip() == ("legacy" if cap else "")
        assert (tmp_path / "state").read_text().strip() == state
    if not cap:
        assert "setcap cap_perfmon+ep" not in events
    assert not list(tmp_path.glob(".claw-ollama.*"))


@pytest.mark.parametrize("load_state", ["not-found", "error", "masked", "loaded"])
def test_install_fails_explicitly_without_compatible_ollama(
    tmp_path: Path, load_state: str,
) -> None:
    import os
    import shutil

    if os.geteuid() == 0:
        pytest.skip("installateur réservé au compte utilisateur")
    repo = tmp_path / "repo"
    linux = repo / "scripts/linux"
    (linux / "lib").mkdir(parents=True)
    (repo / "scripts/validation").mkdir()
    shutil.copy2(ROOT / "scripts/linux/06_install.sh", linux)
    shutil.copy2(ROOT / "scripts/linux/lib/relay.sh", linux / "lib")  # loaded, never called
    # Copy the actual detection and version parsing; replace unrelated host
    # preparation with fixture-only no-ops.
    runtime = (ROOT / "scripts/linux/lib/runtime.sh").read_text()
    unit = runtime.split("claw_ollama_require_unit() {", 1)[1].split("\n}", 1)[0]
    version = runtime.split("claw_extract_ollama_version() {", 1)[1].split("\n}", 1)[0]
    (linux / "lib/runtime.sh").write_text(
        'claw_pin() { if [[ "$1" == ollama ]]; then echo 0.40.19; else echo 2026.12.7; fi; }\n'
        f'claw_runtime_root() {{ echo "{tmp_path}/runtime"; }}\n'
        'claw_require_storage() { :; }\nclaw_lock_worker() { :; }\n'
        'claw_require_own_gateway() { :; }\n'
        "claw_ollama_require_unit() {" + unit + "\n}\n"
        "claw_extract_ollama_version() {" + version + "\n}\n"
    )
    (repo / "scripts/validation/check_runtime_quarantine.py").touch()
    for name in ("19_preinstall_check.sh", "18_npm_closure.sh", "00_bootstrap.sh"):
        script = linux / name
        script.write_text("#!/bin/bash\nexit 0\n")
        script.chmod(0o755)
    configure = linux / "11_daily_profile.sh"
    configure.write_text('#!/bin/bash\necho "configured" >> "$TEST_LOG"; exit 2\n')
    configure.chmod(0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in {
        "ollama": 'echo "ollama version is 0.40.19"',
        "systemctl": '[[ "$LOAD_STATE" != error ]] || exit 1; echo "$LOAD_STATE"',
        "sudo": 'echo "unexpected sudo" >> "$TEST_LOG"; exit 99',
    }.items():
        executable = bindir / name
        executable.write_text("#!/bin/bash\n" + body + "\n")
        executable.chmod(0o755)
    log = tmp_path / "log"
    result = subprocess.run(
        ["bash", str(linux / "06_install.sh"), "--apply"],
        env={**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}",
             "LOAD_STATE": load_state, "TEST_LOG": str(log)},
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 2, result.stderr
    assert "INSTALL_RESULT=FAIL" in result.stderr
    if load_state == "loaded":
        assert "configuration/activation Ollama" in result.stderr
        assert log.read_text() == "configured\n"
    else:
        assert "unité ollama.service absente ou non chargée" in result.stderr
        assert not log.exists()
