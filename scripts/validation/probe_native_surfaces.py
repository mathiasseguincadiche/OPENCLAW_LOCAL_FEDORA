#!/usr/bin/env python3
"""G05-T1: probe the native surfaces of the pinned OpenClaw in a throwaway profile.

The Gateway runs on loopback in a temporary directory, with the configuration the
repository generates, a scripted fake Ollama and synthetic data only. It never reads
or writes the user's runtime, holds no real credential and performs no inference.

An observer plugin, loaded only into this temporary profile, records which hooks the
Gateway really emits. It blocks a turn only when the prompt carries one of the
synthetic G05-MARK-* markers, to measure the gate contract of before_agent_run;
it is not an admission gate and is never installed elsewhere (that belongs to G05-T2).
Refuses to start when port 11434 is taken, so it cannot run beside a real Ollama.

Output: one JSON report (stdout or --output) whose findings are observations of
this binary, never a qualification of the target machine.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clawfedora.agent_environment import AGENT_CWD
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import openclaw_environment, root_contract
from clawfedora.lifecycle import model_plan
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.project_worker import worker_lock
from clawfedora.version_lock import extract_openclaw_version

REPO = Path(__file__).resolve().parents[2]
OLLAMA_PORT = 11434
PLUGIN_ID = "g05-probe"
AGENT = "expert-recherche"
# Control UI keys whose upstream defaults open surfaces (T0 §5.1).
CONTROL_UI_KEYS = (
    "enabled", "automaticallyFetchFavicons", "communityInvite", "experimental",
    "allowedOrigins", "github",
)

# Observer by default. Three synthetic markers, present only in probe prompts, exercise
# the gate contract of before_agent_run: explicit block, thrown error, and a handler
# slower than the 15 s default budget (does the turn run, does the handler finish?).
PLUGIN_SOURCE = """\
import { appendFileSync } from "node:fs";
const record = (path, value) => appendFileSync(path, JSON.stringify(value) + "\\n");
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
export default {
  id: "g05-probe", name: "G05 probe",
  register(api) {
    const log = api.pluginConfig?.log;
    if (!log) return;
    for (const hook of ["before_agent_run", "agent_end", "before_tool_call"]) {
      api.on(hook, async (event, ctx) => {
        const text = hook === "before_agent_run" ? JSON.stringify(event ?? {}) : "";
        record(log, { hook, at: Date.now(), agentId: ctx?.agentId ?? null,
          sessionKey: ctx?.sessionKey ?? null, runId: ctx?.runId ?? null,
          success: event?.success ?? null });
        if (text.includes("G05-MARK-BLOCK")) {
          return { outcome: "block", reason: "g05-probe", message: "Bloqué par la sonde G05" };
        }
        if (text.includes("G05-MARK-THROW")) throw new Error("g05 probe failure");
        if (text.includes("G05-MARK-SLOW")) {
          await sleep(20000);
          record(log, { hook: "slow_handler_finished", at: Date.now() });
        }
      });
    }
  },
};
"""


class FakeOllama(BaseHTTPRequestHandler):
    """Minimal scripted Ollama: every chat request is counted, then answered briefly."""

    protocol_version = "HTTP/1.1"
    models: list[dict[str, Any]] = []
    version = ""
    chats: list[dict[str, Any]] = []
    lock_probe: Any = None

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, raw: bytes, kind: str = "application/json") -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/api/version":
            self._send(json.dumps({"version": self.version}).encode())
        else:
            self._send(json.dumps({"models": self.models}).encode())

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        if self.path != "/api/chat":
            self._send(b'{"capabilities":["completion","tools","vision","thinking"]}')
            return
        probe = type(self).lock_probe
        type(self).chats.append({
            "at": time.time(), "model": body.get("model"),
            "worker_lock_free": probe() if probe else None,
        })
        model = str(body.get("model"))
        frames = [
            {"model": model, "message": {"role": "assistant", "content": "ok"}, "done": False},
            {"model": model, "message": {"role": "assistant", "content": ""}, "done": True,
             "done_reason": "stop", "prompt_eval_count": 5, "eval_count": 1},
        ]
        self._send(b"".join(json.dumps(f).encode() + b"\n" for f in frames),
                   "application/x-ndjson")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _lock_is_free(runtime: Path) -> bool:
    try:
        with worker_lock(runtime):
            return True
    except ValueError:
        return False


class Probe:
    def __init__(self, cli: str, runtime: Path, env: dict[str, str], port: int, token: str):
        self.cli, self.runtime, self.env = cli, runtime, env
        self.port, self.token = port, token
        self.hooks = runtime / "hooks.jsonl"

    def call(self, method: str, params: dict[str, Any], timeout: int = 60) -> dict[str, Any]:
        result = subprocess.run(
            [self.cli, "gateway", "call", method, "--params", json.dumps(params), "--json",
             "--timeout", str(timeout * 1000)],
            env=self.env, cwd=AGENT_CWD, capture_output=True, text=True,
            timeout=timeout + 30, check=False,
        )
        try:
            payload: Any = json.loads(result.stdout) if result.stdout.strip() else None
        except json.JSONDecodeError:
            payload = None
        error = ""
        if result.returncode != 0:
            detail = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(detail, dict):
                error = f"{detail.get('code')}: {detail.get('message')}"
            else:
                error = _quiet(result.stderr) or _quiet(result.stdout)
        return {"ok": result.returncode == 0, "returncode": result.returncode,
                "payload": payload, "error": _short(error)}

    def http(self, path: str, body: dict[str, Any] | None, token: str | None,
             headers: dict[str, str] | None = None) -> dict[str, Any]:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            method="POST" if body is not None else "GET",
        )
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 loopback
                raw = response.read(4096)
                return {"status": response.status,
                        "type": response.headers.get("Content-Type", ""), "head": _short(raw)}
        except urllib.error.HTTPError as exc:
            return {"status": exc.code, "type": exc.headers.get("Content-Type", ""),
                    "head": _short(exc.read(512))}

    def hook_events(self) -> list[dict[str, Any]]:
        if not self.hooks.exists():
            return []
        return [json.loads(line) for line in self.hooks.read_text().splitlines() if line]

    def turn(self, label: str, action: Any, hold_lock: bool) -> dict[str, Any]:
        """Run one turn, optionally while the ClawFedora worker lock is held."""
        chats, hooks = len(FakeOllama.chats), len(self.hook_events())
        with contextlib.ExitStack() as stack:
            if hold_lock:
                stack.enter_context(worker_lock(self.runtime))
            outcome = action()
            deadline = time.monotonic() + 45
            while len(FakeOllama.chats) == chats and time.monotonic() < deadline:
                time.sleep(0.5)
            time.sleep(2)
        new_chats = FakeOllama.chats[chats:]
        events = self.hook_events()[hooks:]
        return {
            "path": label, "worker_lock_held_by_probe": hold_lock,
            "call_ok": bool(outcome.get("ok") or 200 <= int(outcome.get("status", 0)) < 300),
            "ollama_chat_requests": len(new_chats),
            "inference_while_worker_lock_held": hold_lock and bool(new_chats),
            "hooks_emitted": sorted({str(item["hook"]) for item in events}),
            "detail": outcome.get("error") or "",
        }


def _quiet(text: str) -> str:
    """Drop the Node security notice, reported once in the report header instead."""
    return "\n".join(line for line in text.splitlines() if "SECURITY WARNING" not in line)


def _short(value: Any, limit: int = 300) -> str:
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
    return " ".join(text.split())[:limit]


def _git_checkout(path: Path, *, commit: bool) -> Path:
    path.mkdir(parents=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(path.parent),
           "GIT_CONFIG_NOSYSTEM": "1"}
    run = [["git", "init", "-q", "-b", "main"]]
    if commit:
        (path / "README.md").write_text("Projet synthétique G05-T1\n")
        run += [["git", "add", "README.md"],
                ["git", "-c", "user.name=g05", "-c", "user.email=g05@example.invalid",
                 "commit", "-q", "-m", "init"]]
    for command in run:
        subprocess.run(command, cwd=path, env=env, check=True)
    return path


def _parallel_plugin(cli: str) -> Path:
    """The pinned search plugin of the same closure (the CI exports its path)."""
    configured = os.environ.get("OPENCLAW_SCHEMA_PARALLEL_PATH")
    # The CLI resolves to <node_modules>/openclaw/openclaw.mjs in every closure.
    path = Path(configured) if configured else (
        Path(cli).resolve().parents[1] / "@openclaw/parallel-plugin")
    if not (path / "package.json").is_file():
        raise SystemExit(f"plugin parallel introuvable : {path}")
    return path


@contextlib.contextmanager
def gateway(cli: str, runtime: Path) -> Iterator[Probe]:
    home = runtime / "home"
    home.mkdir()
    os.environ["HOME"] = str(home)
    state = runtime / "state/openclaw"
    state.mkdir(parents=True)
    deploy_workspaces(REPO, runtime)
    config = build_openclaw_patch(REPO, runtime)
    plugin = runtime / "plugin"
    plugin.mkdir()
    (plugin / "index.mjs").write_text(PLUGIN_SOURCE)
    (plugin / "package.json").write_text(json.dumps({
        "name": PLUGIN_ID, "version": "0.0.0", "type": "module", "private": True,
        "openclaw": {"extensions": ["./index.mjs"]}}))
    (plugin / "openclaw.plugin.json").write_text(json.dumps({
        "id": PLUGIN_ID, "name": "G05 probe", "version": "0.0.0",
        "activation": {"onStartup": True},
        "configSchema": {"type": "object", "additionalProperties": False,
                         "properties": {"log": {"type": "string"}}}}))
    # Synthetic profile only: the toolkit needs the installed runtime, so it is
    # replaced by the observer. Production configuration is never written here.
    allow = [name for name in config["plugins"]["allow"] if name != "clawfedora-toolkit"]
    config["plugins"]["allow"] = [*allow, PLUGIN_ID]
    config["plugins"]["load"] = {"paths": [str(_parallel_plugin(cli)), str(plugin)]}
    config["plugins"]["entries"] = {
        "memory-core": {"enabled": False},
        PLUGIN_ID: {"enabled": True, "hooks": {"allowConversationAccess": True},
                    "config": {"log": str(runtime / "hooks.jsonl")}},
    }
    port, token = _free_port(), secrets.token_hex(32)
    config["gateway"]["port"] = port
    config["gateway"]["auth"] = {"mode": "token", "token": token}
    config["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"] = True
    (state / "openclaw.json").write_text(json.dumps(config))
    env = openclaw_environment(runtime)
    process: subprocess.Popen[bytes] | None = None
    try:
        with (runtime / "gateway.log").open("wb") as log:
            process = subprocess.Popen([cli, "gateway"], env=env, cwd=AGENT_CWD,
                                       stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 120
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if time.monotonic() > deadline or process.poll() is not None:
                    tail = (runtime / "gateway.log").read_text(errors="replace")[-2000:]
                    raise SystemExit(f"Gateway non démarré\n{tail}") from None
                time.sleep(1)
        time.sleep(3)
        yield Probe(cli, runtime, env, port, token)
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()


def run(cli: str) -> dict[str, Any]:
    pins = root_contract(REPO, "runtime_versions.yaml")
    version = subprocess.run([cli, "--version"], capture_output=True, text=True, check=True)
    if extract_openclaw_version(version.stdout) != str(pins["openclaw"]["version"]):
        raise SystemExit("OpenClaw version differs from the repository pin")
    FakeOllama.version = str(pins["ollama"]["version"])
    FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + secrets.token_hex(32), "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)
    ]
    try:
        server = ThreadingHTTPServer(("127.0.0.1", OLLAMA_PORT), FakeOllama)
    except OSError:
        raise SystemExit("port 11434 occupé : lancer cette sonde sans Ollama actif") from None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    report: dict[str, Any] = {
        "schema": 1, "lot": "G05-T1", "openclaw": _short(version.stdout.splitlines()[0]),
        "node": _short(subprocess.run(["node", "--version"], capture_output=True,
                                      text=True, check=False).stdout),
        "node_security_notice": "SECURITY WARNING" in version.stderr,
        "inference": "FAKE_OLLAMA_SYNTHETIC", "physical_qualification": "NOT_RUN",
    }
    try:
        with tempfile.TemporaryDirectory(prefix="clawfedora-g05t1-") as temporary:
            runtime = Path(temporary)
            with gateway(cli, runtime) as probe:
                FakeOllama.lock_probe = lambda: _lock_is_free(runtime)
                report["effective_config"] = _effective(probe)
                report["control_ui"] = _control_ui(probe)
                report["admission_paths"] = _admission(probe)
                report["before_agent_run_gate"] = _gate(probe)
                report["auth"] = _auth(probe)
                report["projects"] = _projects(probe, runtime)
                report["model_selection"] = _models(probe)
                report["plugin"] = _plugin(probe)
    finally:
        server.shutdown()
    return report


def _effective(probe: Probe) -> dict[str, Any]:
    got = probe.call("config.get", {})
    payload = got.get("payload") or {}
    config = payload.get("config") or {}
    resolved = (payload.get("resolved") or {}).get("gateway") or {}
    control = resolved.get("controlUi") or {}
    cloud = config.get("cloudWorkers") or {}
    return {
        "config_get_ok": got["ok"],
        "listening": _listeners(probe.port),
        "control_ui_resolved": {key: control.get(key) for key in CONTROL_UI_KEYS
                                if key in control},
        "cloud_worker_profiles": sorted((cloud.get("profiles") or {}) if isinstance(
            cloud, dict) else []),
        "error": got["error"],
    }


def _listeners(port: int) -> list[str]:
    """Local addresses the Gateway listens on, read from /proc (no extra tool)."""
    found = []
    for table, family in (("/proc/net/tcp", 4), ("/proc/net/tcp6", 6)):
        with contextlib.suppress(OSError):
            for line in Path(table).read_text().splitlines()[1:]:
                fields = line.split()
                address, hexport = fields[1].rsplit(":", 1)
                if fields[3] == "0A" and int(hexport, 16) == port:
                    found.append(_address(address, family))
    return sorted(found)


def _address(raw: str, family: int) -> str:
    data = bytes.fromhex(raw)
    if family == 4:
        return socket.inet_ntop(socket.AF_INET, data[::-1])
    words = b"".join(data[i:i + 4][::-1] for i in range(0, 16, 4))
    return socket.inet_ntop(socket.AF_INET6, words)


def _control_ui(probe: Probe) -> dict[str, Any]:
    page = probe.http("/", None, None, {"Accept": "text/html"})
    return {"root_status": page["status"], "root_type": page["type"],
            "served_html": page["status"] == 200 and "html" in page["type"]}


def _admission(probe: Probe) -> list[dict[str, Any]]:
    rows = []
    for hold in (False, True):
        key = f"agent:{AGENT}:g05-probe-{'locked' if hold else 'free'}"
        rows.append(probe.turn("chat.send (WebSocket, Control UI/TUI)", lambda key=key: probe.call(
            "chat.send", {"sessionKey": key, "message": "Bonjour",
                          "idempotencyKey": str(uuid.uuid4())}), hold))
        rows.append(probe.turn("openclaw agent (CLI, chemin du worker)", lambda: _agent(probe),
                               hold))
        rows.append(probe.turn("/v1/chat/completions (HTTP)", lambda: probe.http(
            "/v1/chat/completions",
            {"model": f"openclaw/{AGENT}", "messages": [{"role": "user", "content": "Bonjour"}]},
            probe.token), hold))
    return rows


def _gate(probe: Probe) -> list[dict[str, Any]]:
    """Can before_agent_run stop a turn on each path, and how does it fail?"""
    rows = []
    for marker in ("BLOCK", "THROW", "SLOW"):
        text = f"Bonjour G05-MARK-{marker}"
        key = f"agent:{AGENT}:g05-gate-{marker.lower()}"
        row = probe.turn(f"chat.send + {marker}", lambda key=key, text=text: probe.call(
            "chat.send", {"sessionKey": key, "message": text,
                          "idempotencyKey": str(uuid.uuid4())}), False)
        row["marker"] = marker
        rows.append(row)
        row = probe.turn(f"openclaw agent + {marker}", lambda text=text: _agent(probe, text),
                         False)
        row["marker"] = marker
        rows.append(row)
    time.sleep(22)  # let a slow handler outlive its budget before reading the log
    finished = [e for e in probe.hook_events() if e["hook"] == "slow_handler_finished"]
    rows.append({"path": "slow handler", "finished_after_budget": len(finished)})
    return rows


def _agent(probe: Probe, text: str = "Bonjour") -> dict[str, Any]:
    message = probe.runtime / "message.txt"
    message.write_text(text)
    result = subprocess.run(
        [probe.cli, "agent", "--agent", AGENT, "--session-id", str(uuid.uuid4()),
         "--message-file", str(message), "--json", "--timeout", "60"],
        env=probe.env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=150, check=False)
    return {"ok": result.returncode == 0, "error": _short(_quiet(result.stderr))}


def _auth(probe: Probe) -> dict[str, Any]:
    body = {"tool": "session_status", "args": {}}
    return {
        "tools_invoke_without_token": probe.http("/tools/invoke", body, None)["status"],
        "tools_invoke_wrong_token": probe.http("/tools/invoke", body, "faux")["status"],
        "tools_invoke_with_token": probe.http("/tools/invoke", body, probe.token)["status"],
        "gateway_call_wrong_token": _wrong_token(probe),
        "chat_completions_without_token": probe.http(
            "/v1/chat/completions",
            {"model": f"openclaw/{AGENT}", "messages": [{"role": "user", "content": "x"}]},
            None)["status"],
    }


def _wrong_token(probe: Probe) -> dict[str, Any]:
    """With --url the CLI never falls back to config or environment credentials."""
    url = f"ws://127.0.0.1:{probe.port}"
    rows: dict[str, Any] = {}
    for label, token in (("wrong", "faux-jeton-g05"), ("right", probe.token)):
        result = subprocess.run(
            [probe.cli, "gateway", "call", "health", "--url", url, "--token", token,
             "--json", "--timeout", "15000"],
            env=probe.env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=60,
            check=False)
        rows[label] = {"ok": result.returncode == 0,
                       "error": _short(_quiet(result.stderr) or _quiet(result.stdout))}
    return rows


def _projects(probe: Probe, runtime: Path) -> dict[str, Any]:
    root = runtime / "synthetic-projects"
    git = _git_checkout(root / "depot-git", commit=True)
    empty = _git_checkout(root / "depot-sans-commit", commit=False)
    plain = root / "projet-metier"
    plain.mkdir()
    (plain / "project.json").write_text('{"id": "synthetique"}')
    results: dict[str, Any] = {}
    project_id: str | None = None
    for label, path in (("git_with_commit", git), ("git_without_commit", empty),
                        ("plain_directory", plain)):
        got = probe.call("projects.register", {"path": str(path), "name": label})
        results[f"register_{label}"] = {"ok": got["ok"], "error": got["error"]}
        if got["ok"] and isinstance(got["payload"], dict):
            data = got["payload"]
            inner = data.get("project") if isinstance(data.get("project"), dict) else data
            results[f"register_{label}"]["payload_keys"] = sorted(data)
            found = inner.get("projectId") or inner.get("id")
            project_id = str(found) if found else None
    names: list[str] = []
    projects: list[Any] = []
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        listed = probe.call("projects.list", {})
        payload = listed.get("payload") or {}
        results["list_keys"] = sorted(payload) if isinstance(payload, dict) else []
        projects = [item for key in ("projects", "registered", "registry")
                    for item in (payload.get(key) or [] if isinstance(payload, dict) else [])]
        names = sorted(f"{item.get('source')}:{item.get('displayName')}" for item in projects
                       if isinstance(item, dict))
        if any(name.endswith(":git_with_commit") for name in names):
            break
        time.sleep(2)
    results["listed"] = names
    added = probe.call("projects.add", {"path": str(plain), "name": "plain_via_add"})
    results["add_with_path"] = {"ok": added["ok"], "error": added["error"]}
    # Local clone source only: no network, no GitHub identity.
    added = probe.call("projects.add", {"gitUrl": f"file://{git}"})
    results["add_local_git_url"] = {"ok": added["ok"], "error": added["error"]}
    if project_id:
        session = probe.call("sessions.create", {"agentId": AGENT, "projectId": project_id})
        results["session_with_project"] = {"ok": session["ok"], "error": session["error"]}
        renamed = probe.call("projects.rename", {"projectId": project_id, "name": "renomme"})
        results["rename"] = {"ok": renamed["ok"], "error": renamed["error"]}
        observed = probe.call("projects.list", {"includeObserved": True})
        items = (observed.get("payload") or {}).get("projects") or []
        results["listed_with_observed"] = sorted(
            f"{item.get('source')}:{item.get('displayName')}" for item in items
            if isinstance(item, dict) and item.get("source") != "workspace")
        removed = probe.call("projects.remove", {"id": project_id})
        results["remove_after_session"] = {"ok": removed["ok"], "error": removed["error"]}
        results["checkout_kept"] = (git / ".git").is_dir()
    return results


def _models(probe: Probe) -> dict[str, Any]:
    """A model outside agents.defaults.modelPolicy, chosen by a native client."""
    created = probe.call("sessions.create", {"agentId": AGENT, "model": "ollama/hors-catalogue"})
    key = f"agent:{AGENT}:g05-probe-free"
    patched = probe.call("sessions.patch", {"key": key, "model": "ollama/hors-catalogue"})
    return {"create_with_unlisted_model": {"ok": created["ok"], "error": created["error"]},
            "patch_to_unlisted_model": {"ok": patched["ok"], "error": patched["error"]}}


def _plugin(probe: Probe) -> dict[str, Any]:
    events = probe.hook_events()
    return {"hooks_seen": sorted({str(item["hook"]) for item in events}),
            "events": len(events)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cli = shutil.which("openclaw")
    if not cli:
        raise SystemExit("OpenClaw CLI absent : installer d'abord le candidat approuvé")
    report = run(cli)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
