"""Check the end-of-generation contract against the real pinned OpenClaw Gateway.

Unit tests read recorded envelopes; this check proves those envelopes are what the
pinned binary really emits, and that the worker, the chat and the SSE transport handle
each end the same way, and that a structured answer is accepted as written (one
recognised fence at most) or refused without any repair call. It starts the real
Gateway and a fake Ollama on loopback: no model, GPU or external network is used.
CI runs it with the approved candidate.

    check_termination_contract.py [--fixtures DIR | --record DIR]

``--fixtures`` (default: tests/fixtures/openclaw-envelopes) fails when a live envelope
differs from the recorded one; ``--record`` rewrites the minimal recorded envelopes.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clawfedora import atelier_chat
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import openclaw_environment, root_contract
from clawfedora.lifecycle import model_plan
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.openclaw_reply import (
    IncompleteGeneration,
    assert_agent_success,
    parse_agent_output,
    termination,
)
from clawfedora.project_worker import openclaw_runner, worker_lock
from clawfedora.stream_transport import (
    GenerationTruncated,
    StreamingRefused,
    gateway_local_deltas,
)
from clawfedora.structured_response import task_schema
from clawfedora.version_lock import extract_openclaw_version

REPO = Path(__file__).resolve().parents[2]
OLLAMA_PORT = 11434  # the worker preflight uses this fixed endpoint
FINAL = '{"files": {"a.md": "ok"}, "summary": "fini"}'
# The wording would have selected another contract before G01-2: the contract is now
# the caller's (CONTRACT), whatever the prompt says.
TASK_PROMPT = 'Retour pédagogique\n{"task": {"acceptance_criteria": ["a", "b"]}}'
EXPECTED = {"files": {"a.md": "ok"}, "summary": "fini"}
CONTRACT = task_schema(["a.md"])
# Structured answers ending normally but not valid as written: always refused, never
# repaired by a second model call (G01-2). Scenario -> provider requests of the turn.
REFUSED = {
    "syntax_stop": 1, "fenced_invalid": 1, "off_schema": 1, "duplicate": 1,
    "two_objects": 1, "tool_then_invalid": 2,
}
# G01-3: a fictitious sentinel prompt that must reach the model intact and never appear
# in any process argv or environment. Unicode, tabs, quotes, backslashes, an embedded
# JSON block and significant outer spaces and newlines.
SENTINEL = "sentinelle-g013-7f3a9c"
TRANSPORT_PROMPT = (
    f"  Consigne {SENTINEL} : é à ü ß 漢字 🚀\n\tindentation\t \n"
    '```json\n{"clé": [1, "\\n"], "q": "\\"", "chemin": "C:\\\\x\\\\y.md"}\n```\n'
    "Fin « citée » avec espaces   \n\n"
)


def _frame(model: str, content: str = "", *, done: bool = False, reason: str | None = None,
           tool_calls: list[dict[str, Any]] | None = None, thinking: str | None = None) -> bytes:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    if thinking:
        message["thinking"] = thinking
    value: dict[str, Any] = {"model": model, "message": message, "done": done}
    if done:
        value.update(done_reason=reason, prompt_eval_count=10, eval_count=50)
    return (json.dumps(value) + "\n").encode()


def _read(path: str) -> dict[str, Any]:
    return {"function": {"name": "read", "arguments": {"path": path}}}


class FakeOllama(BaseHTTPRequestHandler):
    """Scripted Ollama: one scenario at a time, tool results read from the request."""

    protocol_version = "HTTP/1.1"
    scenario = "text"
    requests: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = []
    version = ""
    # Called while the CLI waits for this provider request (G01-3 transport check).
    observe: Callable[[], dict[str, Any]] | None = None
    observed: list[dict[str, Any]] = []
    expected = b""

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, raw: bytes, kind: str = "application/json", status: int = 200,
              close: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        else:
            self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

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
        model = str(body.get("model"))
        messages = body.get("messages", [])
        tools_done = sum(1 for item in messages if item.get("role") == "tool")
        mode = type(self).scenario
        users = [item.get("content") for item in messages if item.get("role") == "user"
                 and SENTINEL in str(item.get("content"))]
        type(self).requests.append(
            {"scenario": mode, "tool_results": tools_done, "repair": "format" in body,
             "user": users[-1] if users else None}
        )
        observe = type(self).observe
        if observe is not None:
            type(self).observed.append(observe())
        if "format" in body:  # a schema-constrained repair call: answered, counted, refused
            raw = json.dumps({"model": model, "done": True, "done_reason": "stop",
                              "message": {"role": "assistant", "content": FINAL}}).encode()
            self._send(raw)
            return
        frames = self._frames(mode, model, tools_done)
        if frames is None:
            return
        self._send(b"".join(frames), "application/x-ndjson")

    def _frames(self, mode: str, model: str, tools_done: int) -> list[bytes] | None:
        f = _frame
        final = [f(model, FINAL), f(model, done=True, reason="stop")]
        call = [f(model, tool_calls=[_read("AGENTS.md")]), f(model, done=True, reason="stop")]
        table: dict[str, Callable[[], list[bytes] | None]] = {
            "text": lambda: [f(model, "Bonjour, "), f(model, "voici la réponse."),
                             f(model, done=True, reason="stop")],
            "json": lambda: final,
            "syntax_stop": lambda: [f(model, "Voici le JSON : " + FINAL),
                                    f(model, done=True, reason="stop")],
            "fenced": lambda: [f(model, "```json\n" + FINAL + "\n```"),
                               f(model, done=True, reason="stop")],
            "fenced_invalid": lambda: [f(model, '```json\n{"files": {"a.md": "ok"}\n```'),
                                       f(model, done=True, reason="stop")],
            "off_schema": lambda: [f(model, FINAL[:-1] + ', "approved": true}'),
                                   f(model, done=True, reason="stop")],
            "duplicate": lambda: [f(model, FINAL[:-1] + ', "summary": "autre"}'),
                                  f(model, done=True, reason="stop")],
            "two_objects": lambda: [f(model, FINAL + "\n" + FINAL),
                                    f(model, done=True, reason="stop")],
            "tool_then_invalid": lambda: call if tools_done == 0 else [
                f(model, "Voici le JSON : " + FINAL), f(model, done=True, reason="stop"),
            ],
            "length_valid": lambda: [f(model, FINAL), f(model, done=True, reason="length")],
            "length_invalid": lambda: [f(model, '{"files": {"a.md": "début'),
                                       f(model, done=True, reason="length")],
            "tool": lambda: call if tools_done == 0 else final,
            "tools_parallel": lambda: [
                f(model, tool_calls=[_read("AGENTS.md"), _read("TOOLS.md")]),
                f(model, done=True, reason="stop"),
            ] if tools_done == 0 else final,
            "tools_sequence": lambda: [
                f(model, tool_calls=[_read("AGENTS.md" if tools_done == 0 else "TOOLS.md")]),
                f(model, done=True, reason="stop"),
            ] if tools_done < 2 else final,
            "tool_then_length": lambda: call if tools_done == 0 else [
                f(model, '{"files": {"a.md": "début'), f(model, done=True, reason="length"),
            ],
            "tool_call_length": lambda: [f(model, tool_calls=[_read("AGENTS.md")]),
                                         f(model, done=True, reason="length")],
            "thinking": lambda: [f(model, thinking="Je vérifie."), *final],
            "thinking_length": lambda: [f(model, thinking="Je vérifie longuement."),
                                        f(model, done=True, reason="length")],
            "empty": lambda: [f(model, done=True, reason="stop")],
        }
        if mode == "slow":
            time.sleep(12)
            return final
        if mode in {"drop", "tool_then_drop"} and (mode == "drop" or tools_done):
            self._send(f(model, '{"files": {"a.md": "partiel'), "application/x-ndjson",
                       close=True)
            return None
        if mode == "tool_then_drop":
            return call
        return table[mode]()


def minimal(envelope: dict[str, Any]) -> dict[str, Any]:
    """Only the fields the contract reads: no id, path, prompt, duration or token."""
    out: dict[str, Any] = {
        key: envelope[key] for key in ("ok", "status", "summary") if key in envelope
    }
    error = envelope.get("error")
    if isinstance(error, dict):
        out["error"] = {"type": error.get("type")}
    result = envelope.get("result")
    if isinstance(result, dict):
        meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
        kept: dict[str, Any] = {
            key: meta[key]
            for key in ("stopReason", "aborted", "replayInvalid", "livenessState",
                        "finalAssistantVisibleText")
            if key in meta
        }
        if isinstance(meta.get("completion"), dict):
            kept["completion"] = {
                key: meta["completion"].get(key) for key in ("stopReason", "finishReason")
            }
        if isinstance(meta.get("terminalReply"), dict):
            kept["terminalReply"] = {"disposition": meta["terminalReply"].get("disposition")}
        if isinstance(meta.get("error"), dict):
            kept["error"] = {"kind": meta["error"].get("kind")}
        agent = meta.get("agentMeta") if isinstance(meta.get("agentMeta"), dict) else {}
        kept["agentMeta"] = {key: agent.get(key) for key in ("provider", "model") if key in agent}
        out["result"] = {
            "payloads": [
                {key: item[key] for key in ("text", "isError") if key in item}
                for item in result.get("payloads") or []
                if isinstance(item, dict)
            ],
            "meta": kept,
        }
    return out


# Scenario -> (agent, CLI timeout, expected classification by the contract).
ENVELOPES: dict[str, tuple[str, int, str]] = {
    "text": ("expert-recherche", 90, "stop"),
    "json": ("expert-recherche", 90, "stop"),
    "tool": ("expert-recherche", 90, "stop"),
    "tools_parallel": ("expert-recherche", 90, "stop"),
    "tools_sequence": ("expert-recherche", 90, "stop"),
    "thinking": ("ingenieur-devops", 90, "stop"),
    "length_valid": ("expert-recherche", 90, "length"),
    "length_invalid": ("expert-recherche", 90, "length"),
    "tool_then_length": ("expert-recherche", 90, "length"),
    "tool_call_length": ("expert-recherche", 90, "error"),
    "thinking_length": ("ingenieur-devops", 90, "error"),
    "empty": ("expert-recherche", 90, "error"),
    "drop": ("expert-recherche", 20, "error"),
    "tool_then_drop": ("expert-recherche", 20, "error"),
    # Last: after a Gateway timeout, the pinned OpenClaw was observed to stop honouring
    # the --timeout of the next failing turn (about 90 s instead of 20 s).
    "slow": ("expert-recherche", 5, "timeout"),
}


# Scenario -> tool executions the runtime must record. A tool call cut by the output
# limit is never executed, and an interruption after a tool never executes it again,
# even though OpenClaw retries the provider request several times.
TOOL_RUNS = {
    "tool": 1, "tools_parallel": 2, "tools_sequence": 2, "tool_then_length": 1,
    "tool_call_length": 0, "tool_then_drop": 1,
}


def tool_runs(state: Path, agent: str, session: str) -> int:
    """Tool results the runtime itself recorded in the session transcript.

    This is OpenClaw's execution record (one ``toolResult`` per executed call), not a
    reading of what was sent to the provider. A schema change fails the check.
    """
    database = state / "agents" / agent / "agent/openclaw-agent.sqlite"
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        row = connection.execute(
            "SELECT count(*) FROM transcript_events "
            "WHERE session_id = ? AND message_role = 'toolResult'",
            (session,),
        ).fetchone()
    return int(row[0])


def classify(returncode: int, stdout: str) -> tuple[str, dict[str, Any] | None]:
    """The same parsing and checks as the worker runner, on one CLI result."""
    try:
        envelope = parse_agent_output(returncode, stdout)
        finish = termination(envelope)
        assert_agent_success(envelope, "ollama")
        return finish, envelope
    except IncompleteGeneration as exc:
        try:
            raw = json.loads(stdout)
        except json.JSONDecodeError:
            raw = None
        return exc.reason, raw if isinstance(raw, dict) else None


class Launches:
    """What the worker really passes to the pinned binary: argv, environment, file."""

    commands: list[list[str]] = []
    environments: list[dict[str, str]] = []
    timeout: int | None = None


def watched(original: Callable[..., Any]) -> Callable[..., Any]:
    def run(command: list[str], **kwargs: Any) -> Any:
        if command[1] == "agent":
            Launches.commands.append(list(command))
            Launches.environments.append(dict(kwargs.get("env") or {}))
            if Launches.timeout is not None:
                kwargs["timeout"] = Launches.timeout
        return original(command, **kwargs)
    return run


def message_path(command: list[str]) -> Path:
    return Path(command[command.index("--message-file") + 1])


def in_flight() -> dict[str, Any]:
    """While the CLI waits for the provider: /proc of every process, and the file.

    OpenClaw rewrites its own process title, so /proc no longer shows the CLI argv
    once it runs: the argv given to exec is checked from Launches instead.
    """
    marker = SENTINEL.encode()
    seen: dict[str, Any] = {"proc_leak": False}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                raw = (entry / "cmdline").read_bytes() + (entry / "environ").read_bytes()
            except OSError:
                continue
            seen["proc_leak"] = seen["proc_leak"] or marker in raw
    path = message_path(Launches.commands[-1])
    try:
        info, parent, area = path.lstat(), path.parent.lstat(), path.parent.parent.lstat()
        seen.update(
            exact=path.read_bytes() == FakeOllama.expected,
            file_mode=oct(info.st_mode & 0o777), dir_mode=oct(parent.st_mode & 0o777),
            owner=info.st_uid == os.geteuid() == parent.st_uid == area.st_uid,
            # The call directory sits in the area reserved to the transport, also 0700.
            reserved=path.parent.parent.name.startswith("clawfedora-prompts")
            and area.st_mode & 0o777 == 0o700,
        )
    except OSError:
        seen["missing"] = True
    return seen


def _fail(message: str) -> None:
    raise SystemExit("TERMINATION_CONTRACT=FAIL " + message)


def _expect_incomplete(action: Callable[[], Any], reason: str, label: str) -> None:
    try:
        action()
    except IncompleteGeneration as exc:
        if exc.reason != reason:
            _fail(f"{label}: raison {exc.reason} au lieu de {reason}")
        return
    _fail(f"{label}: génération incomplète acceptée")


def _leftover(directories: list[str]) -> bool:
    return any(Path(item).exists() for item in directories)


def _model_view(user: str) -> str:
    """The user message without its per-turn parts (timestamp, session key)."""
    return re.sub(r"session=\S+", "session=", re.sub(r"^\[[^\]]*\]", "", user))


def reference_turns(cli: str, env: dict[str, str], runtime: Path) -> None:
    """The model sees the same message whether the CLI got it by argv or by file.

    Run once with fictitious data only: this is the one place --message is used.
    """
    message = runtime / "reference-message.txt"
    message.write_bytes(TRANSPORT_PROMPT.encode("utf-8"))
    FakeOllama.scenario = "json"
    views = []
    for flag in (["--message", TRANSPORT_PROMPT], ["--message-file", str(message)]):
        before = len(FakeOllama.requests)
        subprocess.run([cli, "agent", "--agent", "expert-recherche", "--session-id",
                        str(uuid.uuid4()), *flag, "--json", "--timeout", "90"],
                       env=env, capture_output=True, text=True, timeout=200, check=False)
        users = [item["user"] for item in FakeOllama.requests[before:] if item["user"]]
        if not users:
            _fail(f"référence {flag[0]}: aucun message reçu")
        views.append(_model_view(users[0]))
    if views[0] != views[1] or TRANSPORT_PROMPT.strip() not in views[1]:
        _fail("référence: --message-file ne transmet pas le même message que --message")
    trimmed = TRANSPORT_PROMPT not in views[1]
    # The old transport could not carry a prompt over the kernel's 128 KiB argument limit.
    try:
        subprocess.run([cli, "agent", "--agent", "expert-recherche", "--message",
                        "x" * 200_000, "--json"], env=env, capture_output=True, timeout=60,
                       check=False)
        _fail("référence: argument de 200 000 octets accepté par le noyau")
    except OSError as exc:
        if exc.errno != errno.E2BIG:
            raise
    print(f"  reference: --message-file == --message for the model, outer spaces trimmed "
          f"by the Gateway in both cases: {trimmed}")


def _launch_clean(label: str, prompt: str) -> None:
    command, env = Launches.commands[-1], Launches.environments[-1]
    if any("fictitious-credential-g0201" in value for value in env.values()):
        _fail(f"{label}: jeton opérateur transmis au CLI")
    if (
        "--message" in command or SENTINEL in " ".join(command)
        or any(SENTINEL in value for value in env.values())
    ):
        _fail(f"{label}: prompt dans argv ou l'environnement du CLI")
    if message_path(command).parent.exists():
        _fail(f"{label}: fichier de message laissé après le tour")
    del prompt


def transport(runner: Callable[..., dict[str, Any]], state: Path) -> None:
    """G01-3 on the real binary: the worker hands the prompt through a private file."""
    from clawfedora import project_worker

    original = project_worker.subprocess.run
    project_worker.subprocess.run = watched(original)
    FakeOllama.observe = in_flight
    # Large but inside the current 32k-token context: the budgets are unchanged, and the
    # Gateway itself refuses a prompt that does not fit, without any model call.
    large = TRANSPORT_PROMPT + ("Donnée volumineuse autorisée. " * 2000)
    cases = (
        ("json", "stop", TRANSPORT_PROMPT), ("tool", "stop", TRANSPORT_PROMPT),
        ("json", "stop", large), ("length_invalid", "length", TRANSPORT_PROMPT),
        ("syntax_stop", "invalid", TRANSPORT_PROMPT), ("drop", "error", TRANSPORT_PROMPT),
    )
    try:
        for scenario, outcome, prompt in cases:
            FakeOllama.scenario = scenario
            FakeOllama.expected = prompt.encode("utf-8")
            before, seen_before = len(FakeOllama.requests), len(FakeOllama.observed)
            session, label = str(uuid.uuid4()), f"transport {scenario} {len(prompt)}"
            try:
                result: Any = runner("expert-recherche", prompt, session, schema=CONTRACT)
                got = "stop" if result == EXPECTED else "altered"
            except IncompleteGeneration as exc:
                got = exc.reason
            except ValueError:
                got = "invalid"
            if got != outcome:
                _fail(f"{label}: {got}, attendu {outcome}")
            requests = FakeOllama.requests[before:]
            seen = FakeOllama.observed[seen_before:]
            # The Gateway trims the outer whitespace and adds its own context, as it
            # always did with --message (see the reference turns).
            if not requests or any(
                item["user"] is None or prompt.strip() not in item["user"] for item in requests
            ):
                _fail(f"{label}: prompt absent ou altéré avant le modèle")
            if not seen or any(
                item["proc_leak"] or item.get("missing") or not item["exact"]
                or item["file_mode"] != "0o600" or item["dir_mode"] != "0o700"
                or not item["owner"] or not item["reserved"]
                for item in seen
            ):
                _fail(f"{label}: fichier absent, altéré ou ouvert, ou fuite /proc "
                      f"{[sorted(item.items()) for item in seen]}")
            _launch_clean(label, prompt)
            if scenario == "tool" and tool_runs(state, "expert-recherche", session) != 1:
                _fail("transport tool: outil absent ou rejoué")
        print(f"  transport: {len(cases)} worker turns (one of {len(large.encode())} bytes) "
              "through a private 0600 file, exact content, no argv/env/proc leak, "
              "no leftover")
    finally:
        FakeOllama.observe = None
        project_worker.subprocess.run = original


def worker_timeout(runner: Callable[..., dict[str, Any]]) -> None:
    """The worker kills a CLI that outlives its limit: uncertain, nothing left behind.

    The real limit is 630 s; it is lowered to 4 s here, the only change. Run last, as
    the Gateway turn keeps going after the CLI is gone.
    """
    from clawfedora import project_worker

    original = project_worker.subprocess.run
    project_worker.subprocess.run = watched(original)
    Launches.timeout = 4
    FakeOllama.scenario = "slow"
    try:
        runner("expert-recherche", TRANSPORT_PROMPT, str(uuid.uuid4()), schema=CONTRACT)
    except IncompleteGeneration as exc:
        if exc.reason != "timeout" or SENTINEL in "".join(traceback.format_exception(exc)):
            _fail(f"worker timeout: raison {exc.reason} ou prompt dans l'erreur")
    else:
        _fail("worker timeout: tour arrêté accepté")
    finally:
        Launches.timeout = None
        project_worker.subprocess.run = original
    _launch_clean("worker timeout", TRANSPORT_PROMPT)
    print("  worker timeout: uncertain end, message file removed, prompt not in the error")


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fixtures", type=Path, default=REPO / "tests/fixtures/openclaw-envelopes")
    group.add_argument("--record", type=Path)
    args = parser.parse_args()

    cli = shutil.which("openclaw")
    if not cli:
        raise SystemExit("OpenClaw CLI absent: install the approved candidate first")
    pins = root_contract(REPO, "runtime_versions.yaml")
    version = subprocess.run([cli, "--version"], capture_output=True, text=True, check=True)
    pin = str(pins["openclaw"]["version"])
    if extract_openclaw_version(version.stdout) != pin:
        raise SystemExit("OpenClaw version differs from the repository pin")

    plan = model_plan(REPO)
    identities = {
        str(item["runtime_id"]): "sha256:" + secrets.token_hex(32) for item in plan
    }
    FakeOllama.version = str(pins["ollama"]["version"])
    FakeOllama.models = [
        {"name": name, "model": name, "digest": digest, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for name, digest in identities.items()
    ]
    try:
        server = ThreadingHTTPServer(("127.0.0.1", OLLAMA_PORT), FakeOllama)
    except OSError:
        raise SystemExit("port 11434 occupé : lancer ce contrôle sans Ollama actif") from None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    gateway: subprocess.Popen[bytes] | None = None
    recorded: dict[str, dict[str, Any]] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="clawfedora-termination-") as temporary:
            runtime = Path(temporary)
            home = runtime / "home"
            home.mkdir()
            os.environ["HOME"] = str(home)  # openclaw_environment() inherits it
            state = runtime / "state/openclaw"
            state.mkdir(parents=True)
            deploy_workspaces(REPO, runtime)
            config = build_openclaw_patch(REPO, runtime)
            # The toolkit plugin needs the installed runtime; built-in tools suffice here.
            config["plugins"] = {
                key: value for key, value in config["plugins"].items()
                if key not in {"load", "entries"}
            }
            config["plugins"]["entries"] = {}
            # Without the toolkit no turn is admitted, so the inference gate would refuse
            # them all: this check measures termination, the gate is checked elsewhere.
            config["models"]["providers"]["ollama"]["baseUrl"] = (
                f"http://127.0.0.1:{OLLAMA_PORT}")
            probe = socket.socket()
            probe.bind(("127.0.0.1", 0))
            gateway_port = probe.getsockname()[1]
            probe.close()
            token = secrets.token_hex(32)
            config["gateway"]["port"] = gateway_port
            config["gateway"]["auth"] = {"mode": "token", "token": token}
            config["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"] = True
            (state / "openclaw.json").write_text(json.dumps(config))
            (runtime / "state/model-identities.json").write_text(json.dumps({"models": {
                name: {"digest": digest, "quantization_level": "Q4_K_M"}
                for name, digest in identities.items()
            }}))
            # Fictitious operator credentials are present in the parent, not the
            # managed Gateway or worker subprocess. CI must not hide telemetry.
            for name in ("GITHUB_TOKEN", "NOTION_API_TOKEN", "NOTION_WRITE_TOKEN",
                         "UNREVIEWED_FUTURE_TOKEN", "PARALLEL_API_KEY"):
                os.environ[name] = "fictitious-credential-g0201"
            env = openclaw_environment(runtime)
            if any("fictitious-credential-g0201" in value for value in env.values()):
                _fail("Gateway : jeton de l’opérateur dans son environnement")
            with (runtime / "gateway.log").open("wb") as log:
                gateway = subprocess.Popen(
                    [cli, "gateway"], env=env, cwd=AGENT_CWD, stdout=log, stderr=subprocess.STDOUT,
                )
            deadline = time.monotonic() + 120
            while True:
                try:
                    socket.create_connection(("127.0.0.1", gateway_port), timeout=1).close()
                    break
                except OSError:
                    if time.monotonic() > deadline or gateway.poll() is not None:
                        _fail("Gateway non démarré")
                    time.sleep(1)
            time.sleep(3)
            if b"fictitious-credential-g0201" in Path(f"/proc/{gateway.pid}/environ").read_bytes():
                _fail("Gateway : jeton de l’opérateur observé dans /proc")
            print("AGENT_ENVIRONMENT=PASS gateway_secret_inheritance=false")

            # 1. Raw envelopes of the pinned binary, classified by the worker's own code.
            message = runtime / "message.txt"
            message.write_text("Rends uniquement JSON.")
            for scenario, (agent, timeout, expected) in ENVELOPES.items():
                FakeOllama.scenario = scenario
                before = len(FakeOllama.requests)
                thinking = ["--thinking", "low"] if agent == "ingenieur-devops" else []
                session = str(uuid.uuid4())
                result = subprocess.run(
                    [cli, "agent", "--agent", agent, "--session-id", session,
                     "--message-file", str(message), *thinking, "--json",
                     "--timeout", str(timeout)],
                    env=env, capture_output=True, text=True, timeout=timeout + 120, check=False,
                )
                observed, envelope = classify(result.returncode, result.stdout)
                if observed != expected:
                    _fail(f"{scenario}: classé {observed}, attendu {expected}")
                requests = FakeOllama.requests[before:]
                if any(item["repair"] for item in requests):
                    _fail(f"{scenario}: réparation JSON appelée")
                if scenario in TOOL_RUNS:
                    runs = tool_runs(state, agent, session)
                    if runs != TOOL_RUNS[scenario]:
                        _fail(f"{scenario}: {runs} exécution(s) d'outil, "
                              f"attendu {TOOL_RUNS[scenario]}")
                    if scenario == "tool_then_drop":
                        print(f"  tool_then_drop: {len(requests)} requêtes fournisseur, "
                              f"{runs} exécution d'outil")
                if envelope is None:
                    _fail(f"{scenario}: aucune enveloppe JSON")
                recorded[scenario] = {
                    "openclaw": pin, "agent": agent, "returncode": result.returncode,
                    "expected": expected, "envelope": minimal(envelope or {}),
                }
                print(f"  {scenario}: {observed} (code {result.returncode})")

            # 2. The real worker runner: structured work never takes a partial answer.
            # Like every production caller, a worker turn runs under the worker lock:
            # the runner issues its admission ticket only to the lock holder (G05-T2a).
            def locked(base: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
                def call(*args: Any, **kwargs: Any) -> dict[str, Any]:
                    with worker_lock(runtime):
                        return base(*args, **kwargs)
                return call

            runner = locked(openclaw_runner(runtime, REPO))
            for scenario, agent in (
                ("json", "expert-recherche"), ("tool", "expert-recherche"),
                ("tools_parallel", "expert-recherche"), ("tools_sequence", "expert-recherche"),
                ("thinking", "ingenieur-devops"),
            ):
                FakeOllama.scenario = scenario
                if runner(agent, TASK_PROMPT, str(uuid.uuid4()), schema=CONTRACT) != EXPECTED:
                    _fail(f"worker {scenario}: réponse complète refusée ou altérée")
            for scenario in ("length_valid", "length_invalid", "tool_then_length"):
                FakeOllama.scenario = scenario
                before = len(FakeOllama.requests)
                _expect_incomplete(
                    lambda: runner("expert-recherche", TASK_PROMPT, str(uuid.uuid4()),
                                   schema=CONTRACT),
                    "length", f"worker {scenario}",
                )
                if any(item["repair"] for item in FakeOllama.requests[before:]):
                    _fail(f"worker {scenario}: réparation d'une génération tronquée")
            FakeOllama.scenario = "empty"
            _expect_incomplete(
                lambda: runner("expert-recherche", TASK_PROMPT, str(uuid.uuid4()), schema=CONTRACT),
                "error", "worker empty",
            )
            # An interruption after a tool: never a result and never a length end (the
            # worker then blocks the task as an uncertain execution); the tool ran once.
            FakeOllama.scenario = "tool_then_drop"
            session = str(uuid.uuid4())
            _expect_incomplete(
                lambda: runner("expert-recherche", TASK_PROMPT, session, schema=CONTRACT),
                "error", "worker tool_then_drop",
            )
            if tool_runs(state, "expert-recherche", session) != 1:
                _fail("worker tool_then_drop: outil absent ou rejoué")
            # One recognised Markdown fence is removed; the content is unchanged.
            FakeOllama.scenario = "fenced"
            if runner("expert-recherche", TASK_PROMPT, str(uuid.uuid4()),
                      schema=CONTRACT) != EXPECTED:
                _fail("worker fenced: objet complet dans une enveloppe reconnue refusé")
            # A normal end with an answer not valid as written: refused, no second model
            # call, nothing produced; after a tool, the tool ran exactly once.
            for scenario, provider_calls in REFUSED.items():
                FakeOllama.scenario = scenario
                before = len(FakeOllama.requests)
                session = str(uuid.uuid4())
                try:
                    runner("expert-recherche", TASK_PROMPT, session, schema=CONTRACT)
                except IncompleteGeneration:
                    _fail(f"worker {scenario}: fin normale classée incomplète")
                except ValueError:
                    pass
                else:
                    _fail(f"worker {scenario}: réponse invalide acceptée")
                requests = FakeOllama.requests[before:]
                if any(item["repair"] for item in requests):
                    _fail(f"worker {scenario}: réparation générative appelée")
                if len(requests) != provider_calls:
                    _fail(f"worker {scenario}: {len(requests)} appel(s) au modèle, "
                          f"attendu {provider_calls}")
                if scenario == "tool_then_invalid" and tool_runs(
                    state, "expert-recherche", session,
                ) != 1:
                    _fail("worker tool_then_invalid: outil absent ou rejoué")
            print(f"  structured: fenced accepted, {len(REFUSED)} invalid answers refused "
                  "without any repair call")
            reference_turns(cli, env, runtime)
            transport(runner, state)

            # 3. Plain text: strict by default, partial only for the free discussion.
            plain = locked(openclaw_runner(runtime, REPO, plain_text=True))
            FakeOllama.scenario = "text"
            if plain("chef-operations", "Bonjour", str(uuid.uuid4())).get("finish_reason") != "stop":
                _fail("texte simple: fin normale non transmise")
            FakeOllama.scenario = "length_invalid"
            _expect_incomplete(
                lambda: plain("chef-operations", "Bonjour", str(uuid.uuid4())),
                "length", "texte strict tronqué",
            )
            discussion = locked(
                openclaw_runner(runtime, REPO, plain_text=True, allow_truncated=True)
            )
            reply = discussion("chef-operations", "Bonjour", str(uuid.uuid4()))
            if reply.get("finish_reason") != "length" or not reply.get("text"):
                _fail("discussion tronquée: état incomplet non transmis")

            # 4. The Atelier chat end to end (bridge + runner + storage).
            chat = atelier_chat.create(runtime, None, "chef-operations")
            FakeOllama.scenario = "text"
            stored = atelier_chat.send(REPO, runtime, chat["id"], "Bonjour")["messages"][-1]
            if "incomplete" in stored or "Réponse incomplète" in stored["content"]:
                _fail("chat normal marqué incomplet")
            FakeOllama.scenario = "length_invalid"
            stored = atelier_chat.send(REPO, runtime, chat["id"], "Encore")["messages"][-1]
            if stored.get("incomplete") != "length" or "Réponse incomplète" not in stored[
                "content"
            ]:
                _fail("chat tronqué: stockage sans état incomplet")
            if atelier_chat.read(runtime, chat["id"]).get("pending") is not None:
                _fail("chat tronqué: intention laissée en suspens")

            # 5. The Gateway SSE transport.
            def stream(role: str) -> str:
                return "".join(gateway_local_deltas(
                    role, "Bonjour", str(uuid.uuid4()), operator_token=token,
                    port=gateway_port,
                ))
            FakeOllama.scenario = "text"
            if stream("chef-operations") != "Bonjour, voici la réponse.":
                _fail("SSE normal altéré")
            FakeOllama.scenario = "length_invalid"
            try:
                stream("chef-operations")
                _fail("SSE tronqué accepté")
            except GenerationTruncated:
                pass
            FakeOllama.scenario = "empty"
            try:
                stream("chef-operations")
                _fail("SSE vide accepté")
            except GenerationTruncated:
                _fail("SSE en erreur présenté comme simple troncature")
            except StreamingRefused:
                pass

            # 6. Last (see "slow" above): the worker stops a CLI that outlives its limit.
            worker_timeout(runner)
    finally:
        if gateway is not None:
            gateway.terminate()
            try:
                gateway.wait(30)
            except subprocess.TimeoutExpired:
                gateway.kill()
        server.shutdown()

    if args.record is not None:
        args.record.mkdir(parents=True, exist_ok=True)
        for scenario, value in recorded.items():
            (args.record / f"{scenario}.json").write_text(
                json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
            )
    else:
        for scenario, value in recorded.items():
            path = args.fixtures / f"{scenario}.json"
            if not path.is_file() or json.loads(path.read_text()) != json.loads(
                json.dumps(value, ensure_ascii=False)
            ):
                _fail(f"{scenario}: enveloppe réelle différente de la fixture {path.name}")
    print(f"TERMINATION_CONTRACT=PASS version={pin} scenarios={len(recorded)}")


if __name__ == "__main__":
    sys.exit(main())
