"""G05-T6b: OpenClaw as the only daily interface, reversible, nothing deleted (T-25, T-27).

The real scripts run on a copy of the repository with stub system commands: nothing is
installed, started or changed on the host. The real candidate is in check_native_bascule.py.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import runpy
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from clawfedora import acceptance_campaign, atelier_chat, daily_surface, dashboard, relay
from clawfedora import fedora_acceptance as accept
from clawfedora.native_stream import APPROVAL as SSE_APPROVAL
from clawfedora.native_stream import MARKER as SSE_MARKER
from clawfedora.openclaw_config import build_openclaw_patch

ROOT = Path(__file__).resolve().parents[1]
CHEF = "chef-operations"
UNIT = "clawfedora-dashboard.service"


def _write_config(runtime: Path, *, mode: str = "on", chat: Any = False) -> None:
    gateway: dict[str, Any] = {"mode": "local", "bind": "loopback",
                               "auth": {"mode": "token", "token": "t" * 48},
                               "http": {"endpoints": {"chatCompletions": {"enabled": chat}}}}
    if mode == "on":
        gateway |= relay._enabled()
        gateway["auth"]["password"] = "p" * 64
    path = runtime / "state/openclaw/openclaw.json"
    path.write_text(json.dumps({"gateway": gateway}))
    path.chmod(0o600)


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    path = tmp_path / "runtime"
    for name in ("state/openclaw", "projects/alpha", "workspaces", "backups", "runtime/venv/bin"):
        (path / name).mkdir(parents=True)
    (path / "state").chmod(0o700)
    (path / ".openclaw-fedora-runtime").touch()
    (path / "projects/alpha/note.md").write_text("Projet synthétique\n")
    _write_config(path)
    return path


# ------------------------------------------------------------------------ the choice

def test_the_atelier_stays_the_default_and_the_choice_goes_both_ways(runtime: Path) -> None:
    assert daily_surface.native_only(runtime) is False
    daily_surface.set_native(runtime)
    daily_surface.set_native(runtime)
    marker = runtime / daily_surface.MARKER
    assert daily_surface.native_only(runtime) is True
    assert marker.stat().st_mode & 0o777 == 0o600 and marker.parent.stat().st_mode & 0o777 == 0o700
    daily_surface.set_atelier(runtime)
    daily_surface.set_atelier(runtime)
    assert daily_surface.native_only(runtime) is False


@pytest.mark.parametrize("alter", ["content", "empty", "shared", "link", "folder", "directory"])
def test_an_altered_choice_is_neither_one_nor_the_other(runtime: Path, tmp_path: Path,
                                                       alter: str) -> None:
    daily_surface.set_native(runtime)
    marker = runtime / daily_surface.MARKER
    outside = tmp_path / "dehors"
    outside.write_text(daily_surface.APPROVAL + "\n")
    outside.chmod(0o600)
    if alter in ("content", "empty"):
        marker.write_text("oui\n" if alter == "content" else "")
    elif alter == "shared":
        marker.chmod(0o644)
    elif alter == "folder":
        marker.parent.rename(tmp_path / "ailleurs")
        marker.parent.symlink_to(tmp_path / "ailleurs")
    else:
        marker.unlink()
        if alter == "link":
            marker.symlink_to(outside)
        else:
            marker.mkdir()
    with pytest.raises(ValueError, match="interface"):
        daily_surface.native_only(runtime)
    with pytest.raises(ValueError, match="interface"):
        daily_surface.set_native(runtime)
    if alter in ("content", "empty", "shared", "link"):  # the way back stays open
        daily_surface.set_atelier(runtime)
        assert daily_surface.native_only(runtime) is False
    assert outside.read_text() == daily_surface.APPROVAL + "\n"


def test_an_unmanaged_folder_is_never_marked(tmp_path: Path) -> None:
    (tmp_path / "state").mkdir()
    with pytest.raises(ValueError, match="géré"):
        daily_surface.set_native(tmp_path)
    assert not (tmp_path / daily_surface.MARKER.parent).exists()


# ------------------------------------------------------------ no parallel portal (T-27)

def _opt_in_sse(runtime: Path) -> None:
    path = runtime / SSE_MARKER
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_text(SSE_APPROVAL + "\n")
    path.chmod(0o600)


def test_the_http_chat_endpoint_closes_with_the_atelier(runtime: Path) -> None:
    def enabled() -> Any:
        patch = build_openclaw_patch(ROOT, runtime)
        return patch["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"]

    _opt_in_sse(runtime)
    assert enabled() is True
    daily_surface.set_native(runtime)
    assert enabled() is False
    (runtime / daily_surface.MARKER).write_text("autre\n")
    with pytest.raises(ValueError, match="interface"):
        enabled()


def test_the_atelier_never_serves_beside_openclaw(
        runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def started(*_args: Any) -> None:
        raise RuntimeError("Atelier démarré")

    monkeypatch.setattr(dashboard, "make_server", started)
    daily_surface.set_native(runtime)
    with pytest.raises(ValueError, match="bascule-disable"):
        dashboard.serve(ROOT, runtime)
    daily_surface.set_atelier(runtime)
    with pytest.raises(RuntimeError, match="démarré"):
        dashboard.serve(ROOT, runtime)


def test_an_atelier_already_open_elsewhere_stops_answering(runtime: Path) -> None:
    """Opened by hand on another port, it is not seen by the switch (audit of T6b)."""
    (runtime / "projects").mkdir(exist_ok=True)

    def ask(method: str) -> int:
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        try:
            client.request(method, "/discussions.html", headers={"Content-Length": "0"})
            return client.getresponse().status
        finally:
            client.close()

    with dashboard.make_server(ROOT, runtime, 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert ask("GET") == 200
            daily_surface.set_native(runtime)
            assert [ask("GET"), ask("POST")] == [410, 410]
            (runtime / daily_surface.MARKER).write_text("autre\n")
            assert ask("GET") == 410
            daily_surface.set_atelier(runtime)
            assert ask("GET") == 200
        finally:
            server.shutdown()
            thread.join(timeout=10)


def test_the_address_checked_is_the_daily_one() -> None:
    assert "http://{}:{}".format(*daily_surface.RELAY) == relay.DAILY_ORIGIN
    launcher = (ROOT / "scripts/linux/lib/bascule.sh").read_text(encoding="utf-8")
    assert re.findall(r"Exec=xdg-open (\S+)", launcher) == [relay.DAILY_ORIGIN]


def test_what_answers_is_observed(monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        monkeypatch.setattr(daily_surface, "ATELIER_PORT", port)
        monkeypatch.setattr(daily_surface, "RELAY", ("127.0.0.1", 9))
        assert daily_surface.native_checks() == {"openclaw-relay": False, "atelier-stopped": False}
    assert daily_surface.native_checks()["atelier-stopped"] is True


@pytest.mark.parametrize(("status", "reached"), [(200, True), (502, False), (302, False)])
def test_a_relay_that_misses_the_gateway_is_not_ready(
        monkeypatch: pytest.MonkeyPatch, status: int, reached: bool) -> None:
    class Relay(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args: Any) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Relay) as server:
        threading.Thread(target=server.handle_request, daemon=True).start()
        monkeypatch.setattr(daily_surface, "RELAY", ("127.0.0.1", server.server_port))
        assert daily_surface.native_checks()["openclaw-relay"] is reached


@pytest.mark.parametrize("answers", [True, False])
def test_reception_expects_the_chosen_interface(
        runtime: Path, monkeypatch: pytest.MonkeyPatch, answers: bool) -> None:
    daily_surface.set_native(runtime)
    asked: list[str] = []

    def command(args: list[str]) -> bool:
        asked.append(args[-1])
        return args[-1] != UNIT  # stopped and disabled: that is now the expected state

    checks = {"openclaw-relay": answers, "atelier-stopped": True}
    report = accept.readiness(ROOT, runtime, command=command, health=lambda _: False,
                              native=lambda: checks)
    assert report["precheck"] == ("READY_FOR_MANUAL_TESTS" if answers else "INCOMPLETE")
    assert UNIT not in asked and report["checks"]["loopback_health"] == checks

    smoke = runpy.run_path(str(ROOT / "scripts/validation/quick_smoke.py"))["report"]
    from clawfedora.lifecycle import HealthReport
    for name, value in {"require_storage": lambda *_: None, "native_checks": lambda: checks,
                        "local_ok": lambda _: False,
                        "collect_health": lambda *_, probe: HealthReport(())}.items():
        monkeypatch.setitem(smoke.__globals__, name, value)
    value = smoke(ROOT, runtime)
    assert value["interfaces"] == checks and value["daily_surface"] == "native"
    assert value["verdict"] == ("READY_FOR_FIRST_PROJECT" if answers else "REVIEW_REQUIRED")


@pytest.mark.parametrize("choice", ["native", "altered"])
def test_the_campaign_follows_the_choice(
        runtime: Path, monkeypatch: pytest.MonkeyPatch, choice: str) -> None:
    daily_surface.set_native(runtime)
    if choice == "altered":
        (runtime / daily_surface.MARKER).write_text("autre\n")
    monkeypatch.setattr(acceptance_campaign, "require_storage", lambda *_: None)
    monkeypatch.setattr(acceptance_campaign, "fixed_command", lambda args: args[-1] != UNIT)
    monkeypatch.setattr(acceptance_campaign, "_page", lambda _: False)
    monkeypatch.setattr(acceptance_campaign, "native_checks", lambda: {
        "openclaw-relay": True, "atelier-stopped": True})
    rows = {row["id"]: row["status"] for row in acceptance_campaign.campaign(
        ROOT, mode="inspect", runtime=runtime)["checks"]}
    if choice == "native":
        assert rows["daily-surface"] == rows["openclaw-relay"] == rows["atelier-stopped"] == "PASS"
        assert not any(name.startswith(("page-", "atelier-is")) for name in rows)
    else:
        assert rows["daily-surface"] == rows["atelier-is-active"] == rows["page-projects"] == "FAIL"


# ------------------------------------------------------------- the withdrawal, prepared

# Used by the Atelier alone: what a later withdrawal removes, after Mathias's decision.
ATELIER_ONLY = {
    "atelier_chat_stream", "atelier_setup", "chat_context", "chat_gateway",
    "chat_gateway_stream", "dashboard", "local_http", "notion_media", "notion_panel",
    "notion_rich", "operator_access",
}
# The only lines to change elsewhere on that day.
LAST_CALLERS = {"cli": {"dashboard", "operator_access"}, "atelier_chat": {"chat_gateway"}}


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module == "clawfedora":
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("clawfedora."):
            found.add(str(node.module).split(".")[1])
        elif isinstance(node, ast.Import):
            found |= {a.name.split(".")[1] for a in node.names if a.name.startswith("clawfedora.")}
    return found


def test_nothing_native_depends_on_what_the_withdrawal_removes() -> None:
    callers = {path.stem: _imports(path) & ATELIER_ONLY
               for path in (ROOT / "src/clawfedora").glob("*.py") if path.stem not in ATELIER_ONLY}
    assert {name: used for name, used in callers.items() if used} == LAST_CALLERS
    toolkit = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text(encoding="utf-8")
    assert not [name for name in ATELIER_ONLY if f"clawfedora.{name}" in toolkit]


def test_the_report_names_exactly_what_would_go() -> None:
    report = (ROOT / "docs/validation/G05_T6B_BASCULE.md").read_text(encoding="utf-8")
    line = next(row for row in report.splitlines() if row.startswith("| Modules à retirer"))
    assert set(re.findall(r"`([a-z_]+)\.py`", line)) == ATELIER_ONLY


# --------------------------------------------------------------- the scripts (T-23, T-25)

SYSTEMCTL = r'''
echo "systemctl $*" >> "$LOG"
[[ -z "${FAIL:-}" || "systemctl $*" != *"$FAIL"* ]] || exit 1
[[ "$1" == --user ]] && shift
verb="$1"; unit="${*: -1}"; now=0; [[ "$*" != *--now* ]] || now=1
file="$HOME/.config/systemd/user/$unit"
active="${UNITS:?}/${unit:?}.active"; enabled="${UNITS:?}/${unit:?}.enabled"
case "$verb" in
  show) if [[ "$*" == *LoadState* ]]; then [[ -e "$file" ]] && echo loaded || echo not-found
        else [[ -e "$active" ]] && echo active || echo inactive; fi ;;
  is-active) [[ -e "$active" ]] ;;
  is-enabled) [[ -e "$enabled" ]] ;;
  enable) touch "$enabled"; ((now == 0)) || touch "$active" ;;
  disable) unlink "$enabled"; ((now == 0)) || [[ ! -e "$active" ]] || unlink "$active" ;;
  start|restart) touch "$active" ;;
  stop) [[ ! -e "$active" ]] || unlink "$active" ;;
esac
'''


class Host:
    """The real scripts, the real archive, backup and check; false system commands."""

    def __init__(self, tmp: Path, runtime: Path):
        self.tmp, self.runtime, self.repo = tmp, runtime, tmp / "repo"
        self.home, self.units, self.log = tmp / "home", tmp / "units", tmp / "log"
        self.applications = self.home / ".local/share/applications"
        self.log.touch()
        self.units.mkdir()
        self.home.mkdir()
        ignore = shutil.ignore_patterns("__pycache__")
        for name in ("scripts", "src", "config"):
            shutil.copytree(ROOT / name, self.repo / name, ignore=ignore)
        with socket.create_server(("127.0.0.1", 0)) as server:
            self.port = server.getsockname()[1]
        self.edit("scripts/linux/lib/bascule.sh", "CLAW_ATELIER_PORT=18890",
                  f"CLAW_ATELIER_PORT={self.port}")
        storage = self.repo / "src/clawfedora/storage.py"  # no second disk in a test
        storage.write_text(re.sub(r"(def require_storage\(.*?\) -> None:\n)", r"\1    return\n",
                                  storage.read_text(), count=1, flags=re.S))
        helper = self.repo / "scripts/linux/lib/runtime.sh"
        helper.write_text(helper.read_text() + f"""
claw_runtime_root() {{ printf '%s\\n' {runtime}; }}
claw_require_storage() {{ :; }}
""")
        release = tmp / "os-release"
        release.write_text("ID=fedora\nVERSION_ID=45\n")
        for name in ("21_atelier.sh", "29_bascule.sh"):
            script = self.repo / "scripts/linux" / name
            text = script.read_text().replace("/etc/os-release", str(release))
            if os.geteuid() == 0:  # the scripts refuse root; the rest stays the same
                text = text.replace("((EUID != 0))", "((1))")
            script.write_text(text)
        # The day Mathias authorises the candidate; the real refusal has its own test.
        (self.repo / "scripts/validation/check_runtime_quarantine.py").write_text("")
        stubs = tmp / "stubs"
        stubs.mkdir()
        python = f'export PYTHONPATH={self.repo}/src\nexec {shlex.quote(sys.executable)} "$@"\n'
        for name, body in {
            "systemctl": SYSTEMCTL, "getenforce": 'echo "${SELINUX:-Enforcing}"\n',
            "curl": 'case "$*" in */healthz*) printf "%s" "${HEALTH:-200}";; '
                    '*) printf "%s" "${CODE:-401}";; esac\n',
            "sleep": "exit 0\n", "python3": python,
        }.items():
            self._script(stubs / name, body)
        self._script(runtime / "runtime/venv/bin/python", python)
        self.env = {"PATH": f"{stubs}:{os.environ['PATH']}", "HOME": str(self.home),
                    "LOG": str(self.log), "UNITS": str(self.units)}

    @staticmethod
    def _script(path: Path, body: str) -> None:
        path.write_text("#!/bin/bash\n" + body)
        path.chmod(0o755)

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.repo / name
        text = path.read_text()
        assert old in text, name
        path.write_text(text.replace(old, new, 1))

    def run(self, script: str, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.repo / "scripts/linux" / script), *args], capture_output=True,
            text=True, timeout=120, check=False, env=self.env | env, stdin=subprocess.DEVNULL)

    def state(self) -> dict[str, Any]:
        """What a person sees and what belongs to them, byte for byte."""
        data = {str(path.relative_to(self.runtime)): hashlib.sha256(path.read_bytes()).hexdigest()
                for name in ("state/atelier-chats", "projects", "workspaces", "state/openclaw")
                for path in sorted((self.runtime / name).rglob("*")) if path.is_file()}
        return {"surface": daily_surface.native_only(self.runtime), "data": data,
                "units": sorted(p.name for p in self.units.iterdir()),
                "launchers": sorted(p.name for p in self.applications.glob("*"))}


@pytest.fixture
def host(tmp_path: Path, runtime: Path) -> Host:
    made = Host(tmp_path, runtime)
    (made.units / "openclaw-gateway.service.active").touch()
    done = made.run("21_atelier.sh", "install", "--apply")
    assert done.returncode == 0, done.stderr
    document = atelier_chat.create(runtime, None, CHEF)
    atelier_chat._save(runtime, document | {"messages": [
        {"role": "user", "content": "Une question"}, {"role": "assistant", "content": "Oui"}]})
    return made


def test_the_switch_and_the_way_back_lose_nothing(host: Host) -> None:
    before = host.state()
    assert before["launchers"] == ["clawfedora-atelier.desktop"]
    done = host.run("29_bascule.sh", "enable", "--apply")
    assert done.returncode == 0, done.stdout + done.stderr
    after = host.state()
    assert after["surface"] is True and after["data"] == before["data"]
    assert after["units"] == ["openclaw-gateway.service.active"]
    assert after["launchers"] == ["clawfedora-openclaw.desktop"]
    archive = host.runtime / "state/atelier-archive"
    assert len(list(archive.glob("*.json"))) == len(list(archive.glob("*.md"))) == 1
    found = re.search(r"sauvegarde : (\S+)", done.stdout)
    assert found
    backup = Path(found[1])
    assert backup.is_file()
    status = host.run("29_bascule.sh", "status").stdout.splitlines()
    assert status == ["DAILY_SURFACE=native", "RELAY_GATEWAY=on", "ATELIER_SERVICE="]

    # Nothing else brings the Atelier back: neither its own commands nor a second switch.
    for script, action in (("21_atelier.sh", "install"), ("21_atelier.sh", "start"),
                           ("29_bascule.sh", "enable")):
        refused = host.run(script, action, "--apply")
        assert refused.returncode == 2, (script, action, refused.stdout)
    assert host.state() == after

    back = host.run("29_bascule.sh", "disable", "--apply")
    assert back.returncode == 0, back.stdout + back.stderr
    assert host.state() == before
    assert backup.is_file() and len(list(archive.glob("*.json"))) == 1  # kept


def test_without_apply_nothing_changes(host: Host) -> None:
    before, log = host.state(), host.log.read_text()
    for action in ("enable", "disable"):
        done = host.run("29_bascule.sh", action)
        assert done.returncode == 0 and "DRY_RUN=PASS" in done.stdout
    assert host.state() == before and host.log.read_text() == log


@pytest.mark.parametrize("args", [
    (), ("autre",), ("status", "--apply"), ("enable", "--force"), ("enable", "--apply", "x")])
def test_unknown_arguments_are_refused(args: tuple[str, ...]) -> None:
    done = subprocess.run(["bash", str(ROOT / "scripts/linux/29_bascule.sh"), *args],
                          capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 2 and "Usage: 29_bascule.sh" in done.stderr


@pytest.mark.parametrize("problem", [
    "fedora", "selinux", "candidate", "relay-off", "relay-silent", "gateway-unreached",
    "gateway-stopped", "sse", "chat-open", "chat-unknown", "busy"])
def test_every_refusal_leaves_the_atelier_as_it_was(host: Host, problem: str) -> None:
    env: dict[str, str] = {}
    lock = None
    if problem == "fedora":
        (host.tmp / "os-release").write_text("ID=fedora\nVERSION_ID=44\n")
    elif problem == "selinux":
        env["SELINUX"] = "Permissive"
    elif problem == "candidate":  # the real check, with the real policy of the repository
        shutil.copy(ROOT / "scripts/validation/check_runtime_quarantine.py",
                    host.repo / "scripts/validation")
    elif problem == "relay-off":
        _write_config(host.runtime, mode="off")
    elif problem == "relay-silent":
        env["CODE"] = "000"
    elif problem == "gateway-unreached":
        env["HEALTH"] = "502"
    elif problem == "gateway-stopped":
        (host.units / "openclaw-gateway.service.active").unlink()
    elif problem == "sse":
        _opt_in_sse(host.runtime)
    elif problem == "chat-open":
        _write_config(host.runtime, chat=True)
    elif problem == "chat-unknown":
        _write_config(host.runtime, chat=None)
    else:
        lock = subprocess.Popen(["flock", str(host.runtime / "state/worker.lock"), "sleep", "60"],
                                start_new_session=True)
        time.sleep(0.5)
    before = host.state()
    host.log.write_text("")
    try:
        done = host.run("29_bascule.sh", "enable", "--apply", **env)
    finally:
        if lock is not None:
            os.killpg(lock.pid, signal.SIGKILL)
            lock.wait()
    assert done.returncode != 0 and "BASCULE_RESULT=PASS" not in done.stdout
    assert host.state() == before
    assert not re.search(r"systemctl .*\b(stop|disable|start|enable)\b", host.log.read_text())
    assert not (host.runtime / "state/atelier-archive").exists()
    assert list((host.runtime / "backups").iterdir()) == []


@pytest.mark.parametrize("problem", ["stop", "port", "archive", "backup", "relay-lost"])
def test_a_failure_brings_the_atelier_back(host: Host, problem: str) -> None:
    env: dict[str, str] = {}
    listener = None
    if problem == "stop":
        env["FAIL"] = f"disable --now {UNIT}"
    elif problem == "port":
        listener = socket.create_server(("127.0.0.1", host.port))
    elif problem == "archive":  # a conversation nobody can read: never left behind
        path = host.runtime / "state/atelier-chats" / ("a" * 32 + ".json")
        path.write_text("{")
        path.chmod(0o600)
    elif problem == "backup":
        host.edit("scripts/linux/08_backup_restore.sh", "      run_ops backup\n", "      false\n")
    else:  # reached before the switch, lost during it
        host.edit("scripts/linux/lib/bascule.sh",
                  "  claw_relay_reaches_gateway || return 1\n", "  false || return 1\n")
    before = host.state()
    try:
        done = host.run("29_bascule.sh", "enable", "--apply", **env)
    finally:
        if listener is not None:
            listener.close()
    assert done.returncode == 1 and "état précédent rétabli" in done.stderr, done.stderr
    assert host.state() == before


def test_a_backup_that_misses_the_archive_stops_the_switch(host: Host) -> None:
    host.edit("src/clawfedora/atelier_history.py", "    ready = not problems", "    ready = False")
    before = host.state()
    done = host.run("29_bascule.sh", "enable", "--apply")
    assert done.returncode == 1 and "archive des discussions incomplète" in done.stderr
    assert host.state() == before


def test_an_interruption_brings_the_atelier_back(host: Host) -> None:
    host.edit("scripts/linux/lib/bascule.sh", "  claw_bascule_launcher || return 1\n",
              "  claw_bascule_launcher || return 1\n  touch \"$HOME/reached\"\n"
              "  /usr/bin/sleep 5\n")
    before = host.state()
    process = subprocess.Popen(
        ["bash", str(host.repo / "scripts/linux/29_bascule.sh"), "enable", "--apply"],
        env=host.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True)
    deadline = time.monotonic() + 60
    while not (host.home / "reached").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert daily_surface.native_only(host.runtime) is True
    process.send_signal(signal.SIGTERM)
    _out, err = process.communicate(timeout=60)
    assert process.returncode == 130 and "état précédent rétabli" in err
    assert host.state() == before


def test_a_failed_way_back_can_be_run_again(host: Host) -> None:
    before = host.state()
    assert host.run("29_bascule.sh", "enable", "--apply").returncode == 0
    failed = host.run("29_bascule.sh", "disable", "--apply", FAIL="enable --now")
    assert failed.returncode == 1 and "relancer" in failed.stderr
    # Until then OpenClaw still answers: its launcher is the last thing to go.
    assert "clawfedora-openclaw.desktop" in host.state()["launchers"]
    # An altered choice does not close it either.
    daily_surface.set_native(host.runtime)
    (host.runtime / daily_surface.MARKER).write_text("autre\n")
    assert host.run("21_atelier.sh", "start", "--apply").returncode == 2
    assert host.run("29_bascule.sh", "disable", "--apply").returncode == 0
    assert host.state() == before


def test_a_machine_without_the_atelier_can_switch(host: Host) -> None:
    for path in (host.home / ".config/systemd/user" / UNIT, host.units / f"{UNIT}.active",
                 host.units / f"{UNIT}.enabled", host.applications / "clawfedora-atelier.desktop"):
        path.unlink()
    shutil.rmtree(host.runtime / "state/atelier-chats")
    done = host.run("29_bascule.sh", "enable", "--apply")
    assert done.returncode == 0, done.stderr
    assert host.state()["launchers"] == ["clawfedora-openclaw.desktop"]


def test_an_installation_keeps_the_chosen_interface() -> None:
    text = (ROOT / "scripts/linux/06_install.sh").read_text(encoding="utf-8")
    choice = text[text.index('SURFACE="$(claw_daily_py state'):text.index("INSTALL_RESULT=PASS")]
    # The relay goes with an uninstallation, the choice stays with the data: say so.
    assert 'claw_relay_py state "$RUNTIME_ROOT"' in choice and "--action relay-enable" in choice
    assert re.search(r'== native \]\]; then\n(?:  [^\n]*\n)+else\n  bash "\$LINUX/21_atelier.sh" '
                     r"install --apply\nfi", choice)
    for surface, relayed, told in (("native", "off", True), ("native", "on", False),
                                   ("atelier", "off", False)):
        stubs = (f"claw_daily_py() {{ echo {surface}; }}; claw_relay_py() {{ echo {relayed}; }}\n"
                 "bash() { echo INSTALLE; }; RUNTIME_ROOT=x; LINUX=x\n")
        done = subprocess.run(["bash", "-euc", stubs + choice.rpartition("\n")[0]],
                              capture_output=True, text=True, timeout=30, check=False)
        assert done.returncode == 0 and ("relais inactif" in done.stderr) is told
        assert ("INSTALLE" in done.stdout) is (surface == "atelier")
    assert text.count("21_atelier.sh") == 1
    for name in ("09_repair.sh", "11_daily_profile.sh", "25_night_watch.sh"):
        assert "21_atelier.sh" not in (ROOT / "scripts/linux" / name).read_text(encoding="utf-8")
    uninstall = (ROOT / "scripts/linux/10_uninstall.sh").read_text(encoding="utf-8")
    assert "clawfedora-openclaw.desktop" in uninstall


@pytest.fixture(scope="module")
def check() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "scripts/validation"))
    return runpy.run_path(str(ROOT / "scripts/validation/check_native_bascule.py"))


@pytest.fixture
def evidence() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (ROOT / "docs/validation/evidence-g05-2026-12-21/bascule-report.json").read_text())
    return data


def test_the_evidence_supports_its_verdicts(check: dict[str, Any], evidence: dict[str, Any]
                                            ) -> None:
    assert check["verdicts"](evidence) == evidence["verdicts"]
    assert set(evidence["verdicts"].values()) == {"PASS"} and len(evidence["verdicts"]) == 9
    # The defect of T6a, measured beside its correction.
    assert evidence["native"]["terminal_refused_without_password"] is True
    text = json.dumps(evidence)
    assert "/home/" not in text and "$2a$" not in text


@pytest.mark.parametrize(("path", "value", "verdict"), [
    ("before.read", [200, 404], "atelier_served_before"),
    ("relay_on", False, "atelier_served_before"),
    ("switch.ready", ["READY", 1, 1], "history_archived_and_restorable"),
    ("native.terminal_answers", False, "browser_and_terminal_answer"),
    ("native.browser.daily", False, "browser_and_terminal_answer"),
    ("native.worker.ok", False, "worker_and_projects_kept"),
    ("native.http_chat", [200, 403], "no_other_portal"),
    ("native.atelier.page", 200, "no_other_portal"),
    ("crash.after_kill", False, "restart_and_kill_lose_nothing"),
    ("crash.asks_no_model", False, "restart_and_kill_lose_nothing"),
    ("restore.owned_changes", ["projects/x"], "backup_brings_the_same_choice_back"),
    ("restore.surface", False, "backup_brings_the_same_choice_back"),
    ("back.owned_changes", ["projects/x"], "way_back_loses_nothing"),
    ("back.atelier.conversations", [], "way_back_loses_nothing"),
    ("cleanup", [], "cleanup_complete"),
])
def test_each_verdict_can_fail(check: dict[str, Any], evidence: dict[str, Any], path: str,
                               value: Any, verdict: str) -> None:
    node: Any = evidence
    keys = path.split(".")
    for key in keys[:-1]:
        node = node[key]
    assert keys[-1] in node
    node[keys[-1]] = value
    assert check["verdicts"](evidence)[verdict] == "FAIL"
