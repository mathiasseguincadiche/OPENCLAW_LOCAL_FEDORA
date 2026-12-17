"""Check the end-of-generation contract against the real pinned OpenClaw Gateway.

Unit tests read recorded envelopes; this check proves those envelopes are what the
pinned binary really emits, and that the worker, the chat and the SSE transport handle
each end the same way, and that a structured answer is accepted as written (one
recognised fence at most) or refused without any repair call. It starts the real Gateway and a fake Ollama on loopback: no
model, GPU or external network is used. CI runs it with the approved candidate.

    check_termination_contract.py [--fixtures DIR | --record DIR]

``--fixtures`` (default: tests/fixtures/openclaw-envelopes) fails when a live envelope
differs from the recorded one; ``--record`` rewrites the minimal recorded envelopes.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clawfedora import atelier_chat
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
from clawfedora.project_worker import openclaw_runner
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
        type(self).requests.append(
            {"scenario": mode, "tool_results": tools_done, "repair": "format" in body}
        )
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
            env = openclaw_environment(runtime)
            with (runtime / "gateway.log").open("wb") as log:
                gateway = subprocess.Popen(
                    [cli, "gateway"], env=env, stdout=log, stderr=subprocess.STDOUT,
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
            runner = openclaw_runner(runtime, REPO)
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

            # 3. Plain text: strict by default, partial only for the free discussion.
            plain = openclaw_runner(runtime, REPO, plain_text=True)
            FakeOllama.scenario = "text"
            if plain("chef-operations", "Bonjour", str(uuid.uuid4())).get("finish_reason") != "stop":
                _fail("texte simple: fin normale non transmise")
            FakeOllama.scenario = "length_invalid"
            _expect_incomplete(
                lambda: plain("chef-operations", "Bonjour", str(uuid.uuid4())),
                "length", "texte strict tronqué",
            )
            discussion = openclaw_runner(runtime, REPO, plain_text=True, allow_truncated=True)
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
