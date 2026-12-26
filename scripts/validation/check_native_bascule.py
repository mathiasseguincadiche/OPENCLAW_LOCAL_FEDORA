"""G05-T6b on the pinned candidate: from the Atelier to OpenClaw alone, and back.

Synthetic only, run by ``run_relay_netns.sh`` with the production relay and a real Caddy, as
in T6a. In order: the real Atelier serving its conversations; the switch, with the archive,
the backup and the check that ``29_bascule.sh`` runs; the two daily surfaces (relay and
terminal) alone; a restart, a killed Gateway, a restored backup; the way back, with the same
Atelier. The shell script itself, systemd, SELinux and Fedora are not covered here: the
script is run with false system commands by ``tests/test_daily_surface.py``.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_dialogues as dialogues  # noqa: E402
import check_native_identity as identity  # noqa: E402
import check_native_projects as projects  # noqa: E402
import check_native_relay as relayed  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import atelier_history, daily_surface, relay  # noqa: E402
from clawfedora.lifecycle import create_backup, restore_backup  # noqa: E402
from clawfedora.native_stream import MARKER  # noqa: E402
from clawfedora.openclaw_config import build_openclaw_patch  # noqa: E402
from clawfedora.project_worker import worker_lock  # noqa: E402

CHEF = dialogues.CHEF
TALK, BOUND = f"agent:{CHEF}:terminal", f"agent:{CHEF}:t6b-projet"
OWNED = (atelier_history.SOURCE, "projects", "workspaces")
# The key goes to /run/user, absent here: everything else is the served Atelier.
SERVE = """
import contextlib, sys
from pathlib import Path
from clawfedora import dashboard, operator_access
operator_access.publish_key = lambda *_: contextlib.nullcontext()
dashboard.serve(Path(sys.argv[1]), Path(sys.argv[2]))
"""


def _content(path: Path) -> bytes:
    """A database is copied through SQLite by the backup: same rows, other bytes."""
    if path.suffix != ".sqlite":
        return path.read_bytes()
    with contextlib.closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as base:
        return "\n".join(base.iterdump()).encode()


def _files(runtime: Path, *names: str) -> dict[str, str]:
    return {str(p.relative_to(runtime)): hashlib.sha256(_content(p)).hexdigest()
            for name in names for p in sorted((runtime / name).rglob("*"))
            if p.is_file() and not p.is_symlink() and p.suffix != ".lock"}


def _get(path: str) -> Any:
    client = http.client.HTTPConnection("127.0.0.1", daily_surface.ATELIER_PORT, timeout=10)
    try:
        client.request("GET", path)
        answer = client.getresponse()
        return answer.status, answer.read()
    except OSError as exc:
        return type(exc).__name__, b""
    finally:
        client.close()


@contextlib.contextmanager
def _atelier(runtime: Path) -> Iterator[subprocess.Popen[str]]:
    process = subprocess.Popen(
        [sys.executable, "-c", SERVE, str(probe.REPO), str(runtime)], text=True,
        env={**os.environ, "PYTHONPATH": str(probe.REPO / "src")}, start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        dialogues.until(lambda: process.poll() is not None or _get("/health")[0] == 200, 30)
        yield process
    finally:
        probe.stop_process_group(process)


def _atelier_view(runtime: Path) -> dict[str, Any]:
    """The Atelier as a person opens it: its page, its conversations, its projects."""
    with _atelier(runtime) as process:
        status, raw = _get("/api/chats")
        listed = json.loads(raw) if status == 200 else {}
        rows = listed if isinstance(listed, list) else listed.get("chats", [])
        idents = sorted(str(row["id"]) for row in rows)
        return {"running": process.poll() is None, "page": _get("/discussions.html")[0],
                "conversations": idents,
                "read": [_get(f"/api/chat?id={ident}")[0] for ident in idents]}


def _refused_start(runtime: Path) -> dict[str, Any]:
    with _atelier(runtime) as process:
        code = process.poll()
        error = process.stderr.read() if code is not None and process.stderr else ""
        return {"exit": code, "told": "bascule-disable" in error, "page": _get("/")[0]}


def _relay_on(cli: str, runtime: Path, env: dict[str, str], port: int, token: str) -> bool:
    """The activation of T6a, checked by check_native_relay.py; here only the way in."""
    (runtime / MARKER).unlink()
    patch = {"gateway": {"http": build_openclaw_patch(probe.REPO, runtime)["gateway"]["http"]}}
    good = relayed._switch(cli, runtime, env, patch)
    good &= relayed._switch(cli, runtime, env, relay.patch_on(runtime))
    good &= relayed._switch(cli, runtime, env, relay.patch_password(runtime))
    with probe.gateway(cli, runtime, env, port, token, {}):
        asked = relayed._cli(cli, env, "gateway", "call", "clawfedora.pair", "--json")
        request = relay.pairing_request(asked.stdout)
    return good and relayed._cli(cli, env, "devices", "approve", request, "--json"
                                 ).returncode == 0


def _ask(tui: dialogues.Terminal, text: str) -> str:
    nonce = probe.new_nonce()
    mark = tui.type(f"{text} {nonce}")
    return nonce if tui.wait(f"G05 réponse {nonce}", since=mark) else ""


def _conversation(gateway: probe.Probe) -> list[list[str]]:
    answer = gateway.call("chat.history", {"sessionKey": TALK, "limit": 200})
    return dialogues._texts((answer.get("payload") or {}).get("messages") or [])


@contextlib.contextmanager
def _terminal(gateway: probe.Probe, key: str) -> Iterator[dialogues.Terminal]:
    """The daily conversation through the very command of ``26_terminal.sh``; it knows no
    other, so the one bound to a project gets the same variable here."""
    if key == TALK:
        cli = gateway.runtime.parent / f"{gateway.runtime.name}-terminal"
        cli.write_text("#!/bin/sh\nexec " + shlex.join([
            sys.executable, "-m", "clawfedora.relay", "terminal", str(gateway.runtime),
            "--openclaw", gateway.cli, "--agent", CHEF]) + "\n")
        cli.chmod(0o700)
        env = {**gateway.env, "PYTHONPATH": str(probe.REPO / "src")}
    else:
        cli = Path(gateway.cli)
        env = {**gateway.env, "OPENCLAW_GATEWAY_PASSWORD": relay.local_password(gateway.runtime)}
    opened = probe.Probe(str(cli), gateway.runtime, env, gateway.port, "", None)
    with dialogues.terminal(opened, "--session", key) as tui:
        tui.wait("gateway connected", budget=30)
        yield tui


def _daily(gateway: probe.Probe, runtime: Path, authorization: str) -> dict[str, Any]:
    """Both daily surfaces, and nothing beside them."""
    out: dict[str, Any] = {"checks": daily_surface.native_checks()}
    connected = identity._connect(
        gateway, f"ws://{relayed.DAILY_IP}:18790", {"Origin": relay.DAILY_ORIGIN},
        identity.BACKEND, authorization=authorization)
    out["browser"] = {"daily": identity._is_daily(connected), "answers": connected["inference"]}
    dialogues._free(runtime)
    # Without it the TUI is refused until the worker has run: the defect corrected in T6b.
    with dialogues.terminal(gateway, "--session", TALK) as tui:
        out["terminal_refused_without_password"] = tui.wait("unauthorized", budget=15)
    with _terminal(gateway, TALK) as tui:
        out["terminal_answers"] = bool(_ask(tui, "Question"))
    dialogues._free(runtime)
    out["worker"] = relayed._worker_turn(gateway, runtime)
    dialogues._free(runtime)
    out["http_chat"] = [
        gateway.http("/v1/chat/completions", {"model": "openclaw", "messages": [
            {"role": "user", "content": "x"}]}, relayed._config(runtime)["gateway"]["auth"][
                "password"]).get("status"),
        relayed._http("quotidien", "/v1/chat/completions", method="POST",
                      headers={"Origin": relay.DAILY_ORIGIN, "Authorization": authorization})]
    out["atelier"] = _refused_start(runtime)
    return out


def _project(gateway: probe.Probe, text: str, *expected: str) -> bool:
    with _terminal(gateway, BOUND) as tui:
        return tui.wait(*expected, since=tui.type(text))


def _scenario(report: dict[str, Any], cli: str, tool_dirs: list[str], daily: str) -> None:
    with identity._profile(cli, tool_dirs, {}) as (runtime, env, port, token):
        projects._projects({}, runtime)
        dialogues._atelier_chats(runtime)
        report["relay_on"] = _relay_on(cli, runtime, env, port, token)
        owned = _files(runtime, *OWNED)
        report["before"] = _atelier_view(runtime)

        switch: dict[str, Any] = {}
        daily_surface.precheck(runtime)
        switch["surface_before"] = daily_surface.native_only(runtime)
        outside = runtime.parent / f"{runtime.name}-sauvegardes"
        outside.mkdir(mode=0o700)
        try:
            switch["export"] = atelier_history.export(runtime)["verdict"]
            with worker_lock(runtime):
                first = create_backup(runtime, outside)
            checked = atelier_history.check(runtime, first)
            switch["ready"] = [checked["verdict"], checked["conversations"], checked["files"]]
            daily_surface.set_native(runtime)
            report["switch"] = switch

            cleanup: dict[str, Any] = {}
            with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
                time.sleep(3)
                report["native"] = _daily(gateway, runtime, daily)
                report["native"]["project"] = _project(gateway, "/projet alpha-synth",
                                                       "alpha-synth")
                said = _conversation(gateway)
            report["cleanup"] = [cleanup]

            asked = len(probe.FakeOllama.chats)
            crash: dict[str, Any] = {}
            with probe.gateway(cli, runtime, env, port, token, cleanup := {}) as gateway:
                time.sleep(3)
                crash["after_restart"] = bool(said) and _conversation(gateway) == said
                assert gateway.process is not None
                os.killpg(gateway.process.pid, signal.SIGKILL)
                gateway.process.wait(timeout=20)
                crash["relay_tells"] = daily_surface.native_checks()["openclaw-relay"] is False
            report["cleanup"].append(cleanup)
            crash["surface"] = daily_surface.native_only(runtime)
            with probe.gateway(cli, runtime, env, port, token, cleanup := {}) as gateway:
                time.sleep(3)
                crash["after_kill"] = _conversation(gateway) == said
                crash["asks_no_model"] = len(probe.FakeOllama.chats) == asked
                crash["project"] = _project(gateway, "/projet", "alpha-synth")
                with _terminal(gateway, TALK) as tui:
                    crash["answers"] = bool(_ask(tui, "Encore"))
                dialogues._free(runtime)
                said = _conversation(gateway)
                with worker_lock(runtime):
                    second = create_backup(runtime, outside)
            report["cleanup"].append(cleanup)
            report["crash"] = crash

            restored = restore_backup(second, outside / "restauration")
            back: dict[str, Any] = {
                "surface": daily_surface.native_only(restored),
                "archive_whole": _files(restored, atelier_history.ARCHIVE)
                == _files(runtime, atelier_history.ARCHIVE) != {}}
            dialogues._swap(runtime, restored)
            with probe.gateway(cli, runtime, env, port, token, cleanup := {}) as gateway:
                time.sleep(3)
                back["conversation"] = _conversation(gateway) == said
                back["checks"] = daily_surface.native_checks()
            report["cleanup"].append(cleanup)
            back["owned_changes"] = relayed._changed(owned, _files(runtime, *OWNED))
            report["restore"] = back

            daily_surface.set_atelier(runtime)
            after: dict[str, Any] = {"atelier": _atelier_view(runtime)}
            after["owned_changes"] = relayed._changed(owned, _files(runtime, *OWNED))
            after["archive_kept"] = atelier_history.export(runtime)["unchanged"]
            with probe.gateway(cli, runtime, env, port, token, cleanup := {}) as gateway:
                time.sleep(3)
                after["conversation_kept"] = _conversation(gateway) == said
            report["cleanup"].append(cleanup)
            report["back"] = after
        finally:
            shutil.rmtree(outside, ignore_errors=True)
            (runtime.parent / f"{runtime.name}-terminal").unlink(missing_ok=True)


def verdicts(r: dict[str, Any]) -> dict[str, str]:
    before, switch, native = r["before"], r["switch"], r["native"]
    crash, restore, back = r["crash"], r["restore"], r["back"]
    good = {"openclaw-relay": True, "atelier-stopped": True}
    checks = {
        "atelier_served_before": r["relay_on"] and before["running"] and before["page"] == 200
        and len(before["conversations"]) == 2 and before["read"] == [200, 200],
        "history_archived_and_restorable": switch["surface_before"] is False
        and switch["export"] == "ARCHIVED" and switch["ready"] == ["READY", 2, 1],
        "browser_and_terminal_answer": native["checks"] == good
        and native["browser"] == {"daily": True, "answers": True}
        and native["terminal_answers"],
        "worker_and_projects_kept": native["worker"] == {"ok": True, "inference": True}
        and native["project"],
        "no_other_portal": native["atelier"]["exit"] not in (0, None)
        and native["atelier"]["told"] and native["atelier"]["page"] == "ConnectionRefusedError"
        and native["http_chat"] == [404, 403],
        "restart_and_kill_lose_nothing": all(crash[k] for k in (
            "after_restart", "relay_tells", "surface", "after_kill", "asks_no_model", "project",
            "answers")),
        "backup_brings_the_same_choice_back": restore["surface"] and restore["archive_whole"]
        and restore["conversation"] and restore["checks"] == good and restore["owned_changes"] == [],
        "way_back_loses_nothing": back["atelier"] == before and back["owned_changes"] == []
        and back["archive_kept"] == 2 and back["conversation_kept"],
        "cleanup_complete": len(r["cleanup"]) == 5 and all(
            (c.get("gateway") or {}).get("group_empty") is True
            and not c.get("gateway_port_listeners_after_stop") for c in r["cleanup"]),
    }
    return {name: "PASS" if value else "FAIL" for name, value in checks.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with identity._only_loopback_for_preflight((relayed.LINK,)):
        cli, candidate = probe.preflight(shutil.which("openclaw"))
    passwords = json.loads(Path(relayed.PASSWORDS_FILE).read_text())
    server = dialogues._profile_server()
    node = shutil.which("node") or "/usr/bin/node"
    report: dict[str, Any] = {
        "candidate": candidate,
        "scope": "synthetic conversations and projects, scripted Ollama, throwaway runtime"}
    try:
        _scenario(report, cli, [str(Path(cli).parent), str(Path(node).parent)],
                  relayed._basic("quotidien", passwords["quotidien"]))
    finally:
        server.shutdown()
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1,
                                          sort_keys=True) + "\n")
    report["verdicts"] = verdicts(report)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_BASCULE=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
