"""G05-T2a: the common admission of the real toolkit, measured on the staged candidate.

Synthetic only. Run in a loopback-only network namespace, under a non-root account,
with the approved npm/tar8 candidate on PATH (same preconditions as the G05-T1 probe,
whose harness it reuses). A throwaway runtime receives the *real* toolkit with its
``before_agent_run`` / ``agent_end`` hooks and the production plugin configuration
(``allowConversationAccess`` for the toolkit only); a scripted Ollama answers on the
pinned port with the pinned version. Nothing of the operator's runtime is read or
written, no model or GPU is used.

Each turn carries a nonce; the fake Ollama records, at the moment a model request
arrives, which process holds ``state/worker.lock`` (from /proc/locks). A refused turn
must leave no model request at all.

CA-572 adds the adversarial cases: a native request that reuses all but one field of
a pending worker ticket, a killed CLI client, a killed admission helper, an Atelier
SSE client that disconnects, and a Gateway stopped mid-turn. An end that OpenClaw
never attests must keep every new turn, worker job, maintenance lock and the gaming
profile refused until the operator's recovery, which is refused while the Gateway
lives and never replays a turn.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.agent_environment import AGENT_CWD  # noqa: E402
from clawfedora.agents import deploy_workspaces  # noqa: E402
from clawfedora.inference_gate import DRAIN_S  # noqa: E402
from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.native_admission import (  # noqa: E402
    inflight,
    issue_ticket,
    lock_holder,
    recover,
)
from clawfedora.native_stream import APPROVAL, MARKER, native_source  # noqa: E402
from clawfedora.openclaw_config import build_openclaw_patch  # noqa: E402
from clawfedora.project_worker import openclaw_runner, worker_lock  # noqa: E402
from clawfedora.stream_transport import GATEWAY_PORT  # noqa: E402

REPO = probe.REPO
AGENT = "chef-operations"
# Long enough to outlast the new Gateway's start and its refused turns.
KEEP_ALIVE_S = 600.0


def DECISIONS(runtime: Path) -> Path:  # noqa: N802
    return runtime / "admission-decisions.jsonl"


def REQUESTS(runtime: Path) -> Path:  # noqa: N802
    return runtime / "admission-requests.jsonl"


# What the recorder keeps of each request the plugin sends: identities, the prompt
# digest and the Gateway's origin fields (never a prompt, never a token).
REQUEST_FIELDS = ("op", "agentId", "sessionKey", "sessionId", "runId", "modelProviderId",
                  "modelId", "promptSha256", "channel", "messageProvider", "channelId",
                  "chatId", "senderId", "trigger")


def _requests(runtime: Path) -> list[dict[str, Any]]:
    rows = []
    for row in _decisions(runtime, REQUESTS(runtime)):
        rows.append({key: row.get(key) for key in REQUEST_FIELDS})
    return rows


def _decisions(runtime: Path, path: Path | None = None) -> list[dict[str, Any]]:
    path = path or DECISIONS(runtime)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        with contextlib.suppress(ValueError):
            rows.append(json.loads(line))
    return rows


def _profile(cli: str, runtime: Path) -> tuple[int, str]:
    """Production configuration and real toolkit, in a throwaway runtime."""
    state = runtime / "state/openclaw"
    state.mkdir(parents=True, exist_ok=True)
    deploy_workspaces(REPO, runtime)
    toolkit = runtime / "runtime/extensions/clawfedora-toolkit"
    shutil.copytree(REPO / "plugins/clawfedora-toolkit", toolkit)
    toolkit.chmod(0o750)
    for asset in toolkit.iterdir():
        asset.chmod(0o640)
    # The hook runs runtime/venv/bin/python -m clawfedora.native_admission. Here that
    # path is a recorder around this interpreter: it copies each decision line the
    # helper returns to the plugin, so every refusal is attributed, never assumed,
    # and each request line the plugin sends (admit, renew, end), so the surface
    # fields and the end's context are observed, not inferred.
    interpreter = runtime / "runtime/venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    # exec keeps the helper's own pid and parent (the Gateway), as in production.
    interpreter.write_text(
        "#!/bin/bash\n"
        f"exec < <(tee -a {shlex.quote(str(REQUESTS(runtime)))})\n"
        f"exec > >(tee -a {shlex.quote(str(DECISIONS(runtime)))})\n"
        f"exec {shlex.quote(sys.executable)} \"$@\"\n"
    )
    interpreter.chmod(0o700)
    config = build_openclaw_patch(REPO, runtime)
    config["plugins"]["load"]["paths"][0] = str(probe._parallel_plugin(cli))
    # The Atelier SSE source accepts only the fixed loopback port (free in the netns).
    port, token = GATEWAY_PORT, secrets.token_hex(32)
    config["gateway"]["port"] = port
    config["gateway"]["auth"] = {"mode": "token", "token": token}
    config["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"] = True
    # Written directly here; on a workstation ``openclaw setup`` stamps this marker, without
    # which the first start erases the skill-workshop entry (check_openclaw_schema.py).
    config["meta"] = {"migrations": {"skillWorkshopPlugin": True}}
    path = state / "openclaw.json"
    path.write_text(json.dumps(config))
    path.chmod(0o600)
    # Adopted identities of the scripted models, the SSE opt-in and the runtime marker.
    (runtime / "state/model-identities.json").write_text(json.dumps({"models": {
        item["name"]: {"digest": item["digest"], "quantization_level": "Q4_K_M"}
        for item in probe.FakeOllama.models
    }}))
    marker = runtime / MARKER
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(APPROVAL + "\n")
    marker.chmod(0o600)
    (runtime / ".openclaw-fedora-runtime").write_text("g05-t2a\n")
    return port, token


def _cli_command(gateway: probe.Probe, text: str, *, local: bool = False,
                 session: str | None = None) -> list[str]:
    message = gateway.runtime / f"tmp/message-{uuid.uuid4().hex}.txt"
    message.write_text(text)
    return [gateway.cli, "agent", *(["--local"] if local else []), "--agent", AGENT,
            "--session-id", session or str(uuid.uuid4()), "--message-file", str(message),
            "--json", "--timeout", "60"]


def _cli_turn(gateway: probe.Probe, text: str, *, local: bool = False,
              session: str | None = None) -> dict[str, Any]:
    result = subprocess.run(
        _cli_command(gateway, text, local=local, session=session),
        env=gateway.env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=180,
        check=False)
    return {"ok": result.returncode == 0, "returncode": result.returncode,
            "error": probe._quiet(result.stdout + "\n" + result.stderr)}


def _http_turn(gateway: probe.Probe, text: str) -> dict[str, Any]:
    return gateway.http("/v1/chat/completions", {
        "model": f"openclaw/{AGENT}", "user": f"g05-{uuid.uuid4().hex[:8]}",
        "messages": [{"role": "user", "content": text}]}, gateway.token)


def _chat_send(gateway: probe.Probe, text: str, key: str | None = None) -> dict[str, Any]:
    return gateway.call("chat.send", {
        "sessionKey": key or f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
        "message": text, "idempotencyKey": str(uuid.uuid4())})


def _http_user_turn(gateway: probe.Probe, text: str, user: str) -> dict[str, Any]:
    return gateway.http("/v1/chat/completions", {
        "model": f"openclaw/{AGENT}", "user": user,
        "messages": [{"role": "user", "content": text}]}, gateway.token)


def _turn_records(runtime: Path) -> int:
    return sum(1 for _p, r in inflight(runtime) if (r or {}).get("kind") != "upstream")


def _upstream_records(runtime: Path) -> int:
    return sum(1 for _p, r in inflight(runtime) if (r or {}).get("kind") == "upstream")


def _upstream_states(runtime: Path) -> list[str]:
    return sorted(str((r or {}).get("state")) for _p, r in inflight(runtime)
                  if (r or {}).get("kind") == "upstream")


def _until(predicate: Any, budget: float) -> float | None:
    start = time.monotonic()
    while time.monotonic() < start + budget:
        if predicate():
            return round(time.monotonic() - start, 2)
        time.sleep(0.2)
    return None


def _model_request(nonce: str, before: int) -> Any:
    return lambda: any(c.get("nonce") == nonce for c in probe.FakeOllama.chats[before:])


def _outcome(message: str) -> str:
    return "uncertain" if "incertaine" in message else (
        "busy" if "actif" in message else "other")


def _growth(nonce: str, before: int, pause: float = 2.0) -> int:
    """Chunks the fake Ollama still sent for this turn during ``pause`` seconds."""
    def sent() -> int:
        return sum(int(c.get("chunks_sent", 0)) for c in probe.FakeOllama.chats[before:]
                   if c.get("nonce") == nonce)

    start = sent()
    time.sleep(pause)
    return sent() - start


def _guards(runtime: Path) -> dict[str, str]:
    """What each entry point answers now: free, busy, uncertain (or other)."""
    from clawfedora.project_worker import maintenance_lock

    answers: dict[str, str] = {}
    for name, guard in (
        ("worker_lock", lambda: worker_lock(runtime, allow_gaming=True)),
        ("maintenance_lock", lambda: maintenance_lock(runtime, inherited_fd=999)),
    ):
        try:
            with guard():
                answers[name] = "free"
        except ValueError as exc:
            answers[name] = _outcome(str(exc))
    # claw_lock_worker, used by every maintenance script and by the gaming profile.
    script = (f"source {shlex.quote(str(REPO / 'scripts/linux/lib/runtime.sh'))}\n"
              f"claw_runtime_root() {{ printf '%s' {shlex.quote(str(runtime))}; }}\n"
              "claw_require_storage() { return 0; }\nclaw_lock_worker\n")
    shell = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                           timeout=30, check=False)
    answers["shell_claw_lock_worker"] = "free" if shell.returncode == 0 else _outcome(shell.stderr)
    return answers


def _wait_free(runtime: Path, budget: float = 20) -> float | None:
    start = time.monotonic()
    while time.monotonic() < start + budget:
        if lock_holder(runtime) is None:
            return round(time.monotonic() - start, 2)
        time.sleep(0.2)
    return None


def _turn(runtime: Path, label: str, run: Any, *, wait: float = 12,
          nonce: str | None = None) -> dict[str, Any]:
    """Run one turn and report the model requests it really caused."""
    nonce = nonce or probe.new_nonce()
    before = len(probe.FakeOllama.chats)
    log = runtime / "gateway.log"
    offset = log.stat().st_size if log.exists() else 0
    decided = len(_decisions(runtime))
    asked = len(_requests(runtime))
    started = time.monotonic()
    try:
        outcome = run(nonce)
    except Exception as exc:  # reported, never hidden: a refusal may raise
        outcome = {"ok": False, "error": probe._short(f"{type(exc).__name__}: {exc}", 240)}
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if any(c.get("nonce") == nonce for c in probe.FakeOllama.chats[before:]):
            break
        time.sleep(0.3)
    time.sleep(1.0)
    chats = [c for c in probe.FakeOllama.chats[before:] if c.get("nonce") == nonce]
    error = str(outcome.get("error") or outcome.get("head") or "")
    with log.open("rb") as reader:
        reader.seek(offset)
        logged = reader.read().decode("utf-8", errors="replace")
    shown = "Tour refusé par ClawFedora" in error or "clawfedora-admission" in error
    in_log = "Tour refusé par ClawFedora" in logged or "clawfedora-admission" in logged
    decisions = _decisions(runtime)[decided:]
    refused_by_hook = any(item.get("decision") == "refused" for item in decisions)
    return {
        "path": label,
        "ok": bool(outcome.get("ok")),
        "status": outcome.get("status"),
        "admission_message": shown,
        "admission_refusal_in_gateway_log": in_log,
        # Decisions the helper returned to the plugin during this turn, in order.
        "admission_decisions": [item.get("decision") for item in decisions],
        "admission_reasons": sorted({probe._short(item.get("message", ""), 90)
                                     for item in decisions if item.get("message")}),
        # Requests the plugin sent to the helper during this turn (no prompt).
        "admission_requests": _requests(runtime)[asked:],
        # Who refused: our hook (message or Gateway log), OpenClaw itself, or nobody.
        "refused_by": None if outcome.get("ok") and chats else
        "clawfedora-hook" if refused_by_hook else "openclaw" if not chats else None,
        "model_requests": len(chats),
        "holders_at_model_request": sorted({str(c.get("worker_lock_free")) for c in chats}),
        "elapsed_s": round(time.monotonic() - started, 2),
        "returncode": outcome.get("returncode"),
        "error": probe._short(error, 240) if not outcome.get("ok") else "",
    }


def run(cli: str, identity: dict[str, Any]) -> dict[str, Any]:
    pins = probe.root_contract(REPO, "runtime_versions.yaml")
    probe.FakeOllama.version = str(pins["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + secrets.token_hex(32), "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)
    ]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), probe.FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    node = shutil.which("node")
    tool_dirs = [str(Path(cli).parent), str(Path(node).parent) if node else "/usr/bin"]
    report: dict[str, Any] = {"candidate": identity, "turns": [], "checks": {}}
    me = str(os.getpid())
    cleanup: dict[str, Any] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="g05-t2a-") as temporary, \
                contextlib.ExitStack() as stack:
            runtime = Path(temporary)
            # G05-T2b (CA-573-01): the Gateway reaches the fake Ollama only through the
            # production inference gate, so every turn below also exercises it.
            stack.enter_context(probe.inference_gate(runtime))
            env = probe.isolated_environment(runtime, tool_dirs)
            port, token = _profile(cli, runtime)
            # The worker runner and SSE source build their environment from this
            # process (agent_environment): make it the same isolated one.
            os.environ.clear()
            os.environ.update(env)
            # At each model request: which PID holds the worker lock (None = free).
            probe.FakeOllama.lock_probe = lambda: lock_holder(runtime)  # type: ignore[assignment,return-value]
            turns = report["turns"]
            with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
                report["checks"]["gateway_health"] = gateway.call("health", {})["ok"]
                runner = openclaw_runner(runtime, REPO, plain_text=True)
                sse = native_source(runtime, REPO)

                # 1. A worker holds the lock: native turns refused, worker turns admitted.
                with worker_lock(runtime):
                    turns.append(_turn(runtime, "locked/cli-gateway",
                                       lambda n: _cli_turn(gateway, f"CLI {n}")))
                    turns.append(_turn(runtime, "locked/http",
                                       lambda n: _http_turn(gateway, f"HTTP {n}")))
                    turns.append(_turn(runtime, "locked/chat.send",
                                       lambda n: _chat_send(gateway, f"Chat {n}")))
                    turns.append(_turn(runtime, "locked/worker-runner-ticket", lambda n: {
                        "ok": bool(runner(AGENT, f"Worker {n}", str(uuid.uuid4()))["text"])}))
                    turns.append(_turn(runtime, "locked/atelier-sse-ticket", lambda n: {
                        "ok": bool("".join(sse(AGENT, f"SSE {n}", str(uuid.uuid4()))))}))

                # 2. Lock free: native turns admitted, each holding the lock itself.
                for label, action in (
                    ("free/cli-gateway", lambda n: _cli_turn(gateway, f"CLI {n}")),
                    ("free/http", lambda n: _http_turn(gateway, f"HTTP {n}")),
                    ("free/chat.send", lambda n: _chat_send(gateway, f"Chat {n}")),
                ):
                    row = _turn(runtime, label, action)
                    row["lock_released_after_s"] = _wait_free(runtime)
                    turns.append(row)

                # 3. Concurrency: during a slow native turn, a second native turn and any
                # worker job (vision, maintenance, project task) are refused (T-06).
                slow: dict[str, Any] = {}
                nonce = probe.new_nonce()
                before = len(probe.FakeOllama.chats)
                thread = threading.Thread(target=lambda: slow.update(_http_turn(
                    gateway, f"Lent {nonce} {probe.STREAM_MARKER}")))
                thread.start()
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and not any(
                    c.get("nonce") == nonce for c in probe.FakeOllama.chats[before:]
                ):
                    time.sleep(0.2)
                holder = lock_holder(runtime)
                try:
                    with worker_lock(runtime, allow_gaming=True):
                        worker_refused = False
                except ValueError:
                    worker_refused = True
                # An embedded run (--local) is a separate process: refused while busy.
                embedded = _turn(runtime, "busy/local-embedded-cli",
                                 lambda n: _cli_turn(gateway, f"Local {n}", local=True), wait=3)
                # A second Gateway turn is queued by OpenClaw itself (maxConcurrent 1):
                # its admission is asked only after the first ends, with a fresh lock.
                second = _turn(runtime, "busy/second-gateway-queued",
                               lambda n: _cli_turn(gateway, f"Second {n}"), wait=20)
                thread.join(60)
                slow_chats = [c for c in probe.FakeOllama.chats[before:]
                              if c.get("nonce") == nonce]
                report["checks"]["concurrency"] = {
                    "slow_turn_ok": bool(slow.get("ok")),
                    "slow_turn_holder_is_helper": holder is not None and str(holder) != me,
                    "slow_turn_holder": str(holder),
                    "slow_turn_model_requests": len(slow_chats),
                    "worker_job_refused_during_turn": worker_refused,
                    "lock_released_after_s": _wait_free(runtime),
                }
                turns.extend((embedded, second))

                # 4. Gaming mode refuses native turns, like the Atelier chat.
                gaming = runtime / "state/gaming-mode"
                gaming.write_text("")
                turns.append(_turn(runtime, "gaming/cli-gateway",
                                   lambda n: _cli_turn(gateway, f"Jeu {n}"), wait=4))
                gaming.unlink()

                # 5. CA-572-02: a native request reusing all but one field of a pending
                # worker ticket never consumes it; the worker's exact request still does.
                ticket_nonce = probe.new_nonce()
                session, text = str(uuid.uuid4()), f"Ticket {ticket_nonce}"
                adversarial: dict[str, Any] = {}
                with worker_lock(runtime), issue_ticket(
                    runtime, AGENT, surface="cli",
                    session_key=f"agent:{AGENT}:explicit:{session}",
                    session_id=session, prompt=text,
                ) as ticket:
                    # CA-572-05: while the ticket waits, no Gateway surface a native
                    # client can query (sessions.list) knows the worker's session.
                    listed = gateway.call("sessions.list", {})
                    adversarial["sessions_list_ok"] = bool(listed.get("ok"))
                    adversarial["pending_session_listed"] = session in json.dumps(
                        listed.get("payload"))
                    for label, action in (
                        # chat.send with the worker's exact key: Gateway-drawn session id.
                        ("ticket/chat.send-same-key", lambda _n: _chat_send(
                            gateway, text, key=f"agent:{AGENT}:explicit:{session}")),
                        # The HTTP route for the same session string and prompt.
                        ("ticket/http-same-session", lambda _n: _http_user_turn(
                            gateway, text, session)),
                        # The CLI with the same prompt, another session id.
                        ("ticket/cli-same-prompt", lambda _n: _cli_turn(gateway, text)),
                        # The CLI with the same session id, another prompt.
                        ("ticket/cli-same-session", lambda n: _cli_turn(
                            gateway, f"Autre {n}", session=session)),
                    ):
                        row = _turn(runtime, label, action, wait=4, nonce=ticket_nonce)
                        row["ticket_still_pending"] = ticket.exists()
                        turns.append(row)
                    adversarial["ticket_pending_after_near_misses"] = ticket.exists()
                    exact = _turn(runtime, "ticket/worker-exact", lambda _n: _cli_turn(
                        gateway, text, session=session), nonce=ticket_nonce)
                    exact["ticket_consumed"] = not ticket.exists()
                    turns.append(exact)
                adversarial["settled_after_worker_turn"] = inflight(runtime) == []
                report["checks"]["adversarial_ticket"] = adversarial

                # 5b. CA-572-05: chat.send may name the OpenAI HTTP route's session key.
                # With an HTTP worker ticket pending, a chat.send carrying that exact
                # key and the exact prompt is attributed to another surface by the
                # Gateway's own hook fields: refused (busy lock), ticket untouched.
                http_nonce = probe.new_nonce()
                http_session, http_text = str(uuid.uuid4()), f"Ticket HTTP {http_nonce}"
                http_key = f"agent:{AGENT}:openai-user:clawfedora-{http_session}"
                surface: dict[str, Any] = {}
                with worker_lock(runtime), issue_ticket(
                    runtime, AGENT, surface="http", session_key=http_key, session_id=None,
                    prompt=http_text,
                ) as ticket:
                    row = _turn(runtime, "ticket/chat.send-exact-http-key",
                                lambda _n: _chat_send(gateway, http_text, key=http_key),
                                wait=4, nonce=http_nonce)
                    row["ticket_still_pending"] = ticket.exists()
                    asked = row["admission_requests"]
                    # The near miss is exact on everything a ticket bound before
                    # CA-572-05: agent, key and prompt digest (no session id for HTTP).
                    digest = json.loads(ticket.read_text())["prompt_sha256"]
                    row["same_key_and_prompt_as_ticket"] = bool(asked) and all(
                        item["sessionKey"] == http_key and item["promptSha256"] in digest
                        and item["agentId"] == AGENT for item in asked)
                    turns.append(row)
                    exact = _turn(runtime, "ticket/worker-http-exact",
                                  lambda _n: _http_user_turn(
                                      gateway, http_text, f"clawfedora-{http_session}"),
                                  nonce=http_nonce)
                    exact["ticket_consumed"] = not ticket.exists()
                    turns.append(exact)
                surface["settled_after_worker_turn"] = inflight(runtime) == []
                report["checks"]["surface_binding"] = surface

                # 6. CA-572-01: the CLI client is killed mid-turn. The accepted run goes on
                # in the Gateway, and so does its exclusivity, until agent_end.
                nonce, before = probe.new_nonce(), len(probe.FakeOllama.chats)
                client = subprocess.Popen(
                    _cli_command(gateway, f"Client {nonce} {probe.STREAM_MARKER}"),
                    env=gateway.env, cwd=AGENT_CWD, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL)
                _until(_model_request(nonce, before), 20)
                client.kill()
                client.wait(10)
                killed_client = {
                    "holder_after_kill_is_helper": lock_holder(runtime) not in (None, int(me)),
                    "guards_while_running": _guards(runtime),
                    "released_after_s": _until(
                        lambda: lock_holder(runtime) is None and not inflight(runtime), 40),
                }
                killed_client["run_completed_in_gateway"] = any(
                    c.get("nonce") == nonce and not c.get("interrupted")
                    and c.get("chunks_sent", 0) > 40 for c in probe.FakeOllama.chats[before:])
                report["checks"]["killed_cli_client"] = killed_client

                # 7. CA-572-01: the admission helper is killed after admission. The lock
                # goes with it, the in-flight record does not: everything waits for the
                # attested end; recovery is refused while the Gateway lives.
                nonce, before = probe.new_nonce(), len(probe.FakeOllama.chats)
                slow = {}
                thread = threading.Thread(target=lambda: slow.update(_http_turn(
                    gateway, f"Assistant {nonce} {probe.STREAM_MARKER}")))
                thread.start()
                _until(_model_request(nonce, before), 20)
                helper = lock_holder(runtime)
                if helper is not None and helper != int(me):
                    os.kill(helper, signal.SIGKILL)
                _until(lambda: lock_holder(runtime) is None, 5)
                killed: dict[str, Any] = {
                    "helper_killed": helper is not None and helper != int(me),
                    "lock_free_after_kill": lock_holder(runtime) is None,
                    # G05-T2b (CA-573-05): the turn's generation still runs upstream,
                    # so the gate's own record sits next to the turn record.
                    "records_after_kill": _turn_records(runtime),
                    "upstream_records_after_kill": _upstream_records(runtime),
                    "guards_after_kill": _guards(runtime),
                }
                # A new worker turn (project task, Atelier chat) stops before any CLI.
                def worker_turn(n: str) -> dict[str, Any]:
                    with worker_lock(runtime):
                        return {"ok": bool(runner(AGENT, f"Pendant {n}", str(uuid.uuid4())))}

                blocked = _turn(runtime, "helper-killed/worker-turn", worker_turn, wait=2)
                turns.append(blocked)
                killed["worker_turn_refused_uncertain"] = (
                    not blocked["ok"] and blocked["model_requests"] == 0
                    and "incertaine" in blocked["error"])
                # A native Gateway turn sent now is queued by OpenClaw behind the running
                # one (maxConcurrent 1): its admission is asked only after that run ends.
                try:
                    recover(runtime)
                    killed["recovery_refused_while_gateway_alive"] = False
                except ValueError as exc:
                    killed["recovery_refused_while_gateway_alive"] = "toujours actif" in str(exc)
                thread.join(60)
                killed["settled_by_agent_end_after_s"] = _until(lambda: not inflight(runtime), 40)
                killed["guards_after_end"] = _guards(runtime)
                report["checks"]["killed_helper"] = killed

                # 8. CA-572-01: the Atelier SSE client disconnects mid-answer (worker lock
                # and HTTP ticket held by this process, as in chat_gateway).
                nonce, before = probe.new_nonce(), len(probe.FakeOllama.chats)
                started = time.monotonic()
                with worker_lock(runtime):
                    stream = sse(AGENT, f"SSE {nonce} {probe.STREAM_MARKER}", str(uuid.uuid4()))
                    first = next(stream, "")
                    stream.close()  # closing settles: waits for the attested end
                sse_cut = {
                    "first_delta": bool(first),
                    "close_returned_after_s": round(time.monotonic() - started, 2),
                    "records_after_close": _turn_records(runtime),
                    "upstream_chunks_growth_after_close": _growth(nonce, before),
                }
                sse_cut["guards_after_close"] = (_guards(runtime) if _turn_records(runtime)
                                                 else {})
                # G05-T2b (CA-573-05): the gate drains the cut generation (unload, then
                # attestation). While its record is there, every entry point refuses; a
                # record still present after the reading was present during it.
                draining = _upstream_records(runtime) > 0
                guards = _guards(runtime) if draining else {}
                sse_cut["guards_while_upstream_drains"] = (
                    guards if draining and _upstream_records(runtime) else None)
                sse_cut["upstream_settled_after_s"] = _until(
                    lambda: _upstream_records(runtime) == 0, 100)
                sse_cut["run_interrupted_upstream"] = any(
                    c.get("nonce") == nonce and c.get("interrupted")
                    for c in probe.FakeOllama.chats[before:])
                report["checks"]["sse_disconnect"] = sse_cut

                # 9. The Gateway is stopped (SIGTERM to its process group, as systemd
                # stops its unit) during a native turn: observed, not assumed.
                nonce, before = probe.new_nonce(), len(probe.FakeOllama.chats)

                def cut() -> None:
                    with contextlib.suppress(OSError, ValueError):  # the Gateway goes away
                        _http_turn(gateway, f"Coupure {nonce} {probe.STREAM_MARKER}")

                threading.Thread(target=cut, daemon=True).start()
                _until(_model_request(nonce, before), 20)
                report["checks"]["gateway_stop"] = {
                    "held_during_turn": lock_holder(runtime) is not None,
                }
                stop_nonce, stop_before = nonce, before
            stop = report["checks"]["gateway_stop"]
            stop["lock_free_after_stop_s"] = _wait_free(runtime)
            stop["records_after_stop"] = len(inflight(runtime))
            stop["guards_after_stop"] = _guards(runtime)
            stop["upstream_chunks_growth_after_stop"] = _growth(stop_nonce, stop_before)

            # 10. CA-572-01: the Gateway crashes (SIGKILL to its process group) during a
            # native turn: no agent_end. A new Gateway on the same runtime refuses every
            # turn until recovery; recovery archives the run and replays nothing.
            crash: dict[str, Any] = {}
            # Ollama keeps a model loaded for keep_alive after its last request (3 min
            # in production): recovery must wait for its unloading (CA-572-06).
            probe.FakeOllama.keep_alive = KEEP_ALIVE_S
            # G05-T2b (CA-573-05): the inference gate asks Ollama to unload the model of
            # the interrupted request; here Ollama keeps it loaded (worst case: the stop
            # cannot be attested), so the gate's own record stays and the T2a recovery
            # remains the way out, refused while the model is loaded (CA-572-06).
            probe.FakeOllama.honour_unload = False
            with probe.gateway(cli, runtime, env, port, token, {}) as gateway:
                nonce, before = probe.new_nonce(), len(probe.FakeOllama.chats)

                def doomed() -> None:
                    with contextlib.suppress(OSError, ValueError):
                        _http_turn(gateway, f"Panne {nonce} {probe.STREAM_MARKER}")

                threading.Thread(target=doomed, daemon=True).start()
                _until(_model_request(nonce, before), 20)
                crash["held_during_turn"] = lock_holder(runtime) is not None
                assert gateway.process is not None
                os.killpg(gateway.process.pid, signal.SIGKILL)
                gateway.process.wait(10)
            crash["lock_free_after_crash_s"] = _wait_free(runtime)
            # Turn records (CA-572-01) apart from the gate's upstream records (CA-573-05).
            crash["records_after_crash"] = _turn_records(runtime)
            crash["upstream_records_after_crash"] = _upstream_records(runtime)
            crash["guards_after_crash"] = _guards(runtime)
            with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
                for label, action in (
                    ("crash/new-gateway-cli", lambda n: _cli_turn(gateway, f"Après {n}")),
                    ("crash/new-gateway-chat.send",
                     lambda n: _chat_send(gateway, f"Après {n}")),
                ):
                    turns.append(_turn(runtime, label, action, wait=4))
                requests_before = len(probe.FakeOllama.chats)
                # The crashed Gateway (the recorded owner) is gone, but Ollama still has
                # the run's model loaded: refused, the record stays (CA-572-06).
                crash["models_loaded_at_first_recovery"] = len(probe.FakeOllama.loaded())
                # CA-573-08: the gate (alive, in front of Ollama) still drains the cut
                # request and holds its record's lease: refused whatever /api/ps says.
                crash["upstream_states_at_first_recovery"] = _upstream_states(runtime)
                try:
                    recover(runtime)
                    crash["recovery_refused_while_gate_drains"] = False
                except ValueError as exc:
                    crash["recovery_refused_while_gate_drains"] = (
                        "tient encore une requête amont" in str(exc))
                # The gate gives up (no attested stop): its record turns uncertain, the
                # lease is released, and only the T2a recovery may settle it now.
                crash["gate_gave_up_after_s"] = _until(
                    lambda: _upstream_states(runtime) == ["uncertain"], DRAIN_S + 30)
                try:
                    recover(runtime)
                    crash["recovery_refused_while_model_loaded"] = False
                except ValueError as exc:
                    crash["recovery_refused_while_model_loaded"] = "modèle chargé" in str(exc)
                crash["records_after_refused_recovery"] = _turn_records(runtime)
                crash["upstream_records_after_refused_recovery"] = _upstream_records(runtime)
                # The operator restarts Ollama (simulated: the fake unloads its models,
                # as keep_alive's expiry would). Recovery then proceeds even though a
                # new Gateway runs; nothing is replayed.
                probe.FakeOllama.restart()
                probe.FakeOllama.keep_alive = 0.0
                probe.FakeOllama.honour_unload = True
                crash["ollama_restart_simulated"] = True
                crash["models_loaded_after_restart"] = len(probe.FakeOllama.loaded())
                try:
                    recovered_entries = recover(runtime)
                    crash["recovered_runs"] = sum(
                        1 for e in recovered_entries
                        if (e.get("record") or {}).get("kind") != "upstream")
                    crash["recovered_upstream"] = len(recovered_entries) - crash["recovered_runs"]
                    crash["recovery_attestation"] = sorted(
                        {str(e.get("inference", {}).get("ollama")) for e in recovered_entries})
                except ValueError as exc:
                    crash["recovered_runs"] = 0
                    crash["recovery_error"] = probe._short(str(exc), 160)
                time.sleep(2)
                crash["model_requests_after_recovery"] = (
                    len(probe.FakeOllama.chats) - requests_before)
                crash["records_after_recovery"] = len(inflight(runtime))
                crash["guards_after_recovery"] = _guards(runtime)
                row = _turn(runtime, "crash/after-recovery-cli",
                            lambda n: _cli_turn(gateway, f"Repris {n}"))
                row["lock_released_after_s"] = _wait_free(runtime)
                turns.append(row)
            report["checks"]["gateway_crash"] = crash
            report["checks"]["end_correlation"] = _end_correlation(runtime)
            report["checks"]["tickets_left"] = len(list(
                (runtime / "state/admission").glob("[0-9a-f]*.json"))) if (
                runtime / "state/admission").is_dir() else 0
    finally:
        server.shutdown()
    report["cleanup"] = {key: value for key, value in cleanup.items()
                         if key != "gateway" or isinstance(value, dict)}
    report["inference_gate"] = {
        "model_requests": len(probe.FakeOllama.chats),
        "model_requests_without_lock_holder": sum(
            1 for c in probe.FakeOllama.chats if c.get("worker_lock_free") is None),
        "forwarded": sum(1 for d in probe.GATE_DECISIONS if d.get("decision") == "forwarded"),
        "refused": sorted({str(d.get("reason")) for d in probe.GATE_DECISIONS
                           if d.get("decision") == "refused"}),
        # CA-573-05: how each forwarded generation ended (completed, attested stop...).
        "upstream_ends": dict(sorted(Counter(
            str(d.get("outcome")) for d in probe.GATE_DECISIONS
            if d.get("decision") == "upstream_end").items())),
        "max_concurrent_generations": probe.FakeOllama.max_active,
        # Second counter-audit: does each forwarded generation carry its admitted turn's
        # own message (digest)? Measured, not enforced.
        "forwarded_bound_to_turn_prompt": dict(sorted(Counter(
            str(d.get("bound")) for d in probe.GATE_DECISIONS
            if d.get("decision") == "forwarded").items())),
        # CA-573-06: who sent each generation that reached Ollama.
        "generation_senders": sorted({",".join(p["by"]) for p in probe.FakeOllama.peers
                                      if p["method"] == "POST" and p["route"] == "/api/chat"}),
    }
    report["verdicts"] = verdicts(report, me)
    return report


def _end_correlation(runtime: Path) -> dict[str, Any]:
    """CA-572-04 on the candidate: every end the plugin sent repeats its run's context.

    For each run admitted then ended, the end request (built from agent_end's own
    context) must equal the admit request on every field but ``op``.
    """
    admits: dict[str, dict[str, Any]] = {}
    ends: dict[str, list[dict[str, Any]]] = {}
    for row in _requests(runtime):
        run = str(row.get("runId"))
        if row.get("op") == "admit":
            admits.setdefault(run, row)
        elif row.get("op") == "end":
            ends.setdefault(run, []).append(row)
    pairs = [(admits[run], end) for run, items in ends.items() if run in admits
             for end in items]
    same = [all(end.get(k) == admit.get(k) for k in REQUEST_FIELDS if k != "op")
            for admit, end in pairs]
    surfaces = sorted({"cli" if not admit.get("channel") else
                       "http" if admit.get("chatId") == "webchat" else "chat.send"
                       for admit, _ in pairs})
    return {"ends": len(pairs), "ends_with_admitted_context": sum(same),
            "ends_without_admit": sum(len(v) for k, v in ends.items() if k not in admits),
            "surfaces": surfaces}


def _all_refused(guards: Any, *, busy: bool = False) -> bool:
    """Every entry point refused: as busy (helper holds the lock) or as uncertain."""
    expected = "busy" if busy else "uncertain"
    return isinstance(guards, dict) and bool(guards) and all(
        value == expected for value in guards.values())


def verdicts(report: dict[str, Any], me: str) -> dict[str, str]:
    rows = {row["path"]: row for row in report["turns"]}

    def refused(path: str) -> bool:
        # chat.send acknowledges the RPC before the run starts: its refusal shows as
        # no model request (and the hook's decision), never as a failed call.
        row = rows.get(path, {})
        return row.get("model_requests") == 0 and not (
            row.get("ok") and not path.endswith("chat.send") and "chat.send-" not in path
        )

    def admitted(path: str, holder_is_me: bool) -> bool:
        row = rows.get(path, {})
        holders = row.get("holders_at_model_request", [])
        expected = (holders == [me]) if holder_is_me else (
            bool(holders) and me not in holders and "None" not in holders)
        decision = "internal" if holder_is_me else "native"
        return (bool(row.get("ok")) and row.get("model_requests", 0) >= 1 and expected
                and decision in row.get("admission_decisions", []))

    checks = report["checks"]
    gate = report.get("inference_gate", {})
    result = {
        # CA-573-01: every model request went through the gate, each one while an
        # admitted turn held the worker lock.
        "inference_gate_forwards_only_admitted_turns": bool(
            gate.get("model_requests")
            and gate.get("forwarded") == gate.get("model_requests")
            and gate.get("model_requests_without_lock_holder") == 0),
        # CA-573-04/05/06: one generation at a time, every one sent by the gate (this
        # harness process), none by the Gateway or another process directly.
        "inference_gate_one_generation_at_a_time_through_the_gate": bool(
            gate.get("model_requests")
            and gate.get("max_concurrent_generations") == 1
            and gate.get("generation_senders") == ["harness"]),
        "R01_native_refused_while_worker_holds_lock": all(
            refused(p) and rows.get(p, {}).get("refused_by") == "clawfedora-hook"
            for p in ("locked/cli-gateway", "locked/http", "locked/chat.send")),
        "worker_turns_admitted_by_ticket": all(admitted(p, True) for p in (
            "locked/worker-runner-ticket", "locked/atelier-sse-ticket")),
        "native_turns_admitted_holding_lock": all(admitted(p, False) for p in (
            "free/cli-gateway", "free/http", "free/chat.send")),
        "lock_released_at_attested_end": all(
            rows.get(p, {}).get("lock_released_after_s") is not None
            for p in ("free/cli-gateway", "free/http", "free/chat.send")),
        # OpenClaw itself refuses an embedded run while the Gateway owns the state
        # ("refused_by": "openclaw"); the hook's own busy refusal is measured by the
        # unit tests and by check_prompt_size (embedded run, worker lock held).
        "concurrency_no_overlap": refused("busy/local-embedded-cli") and bool(
            checks.get("concurrency", {}).get("worker_job_refused_during_turn")
            and checks["concurrency"].get("slow_turn_holder_is_helper")
            and checks["concurrency"].get("lock_released_after_s") is not None),
        # Serialised, never concurrent: admitted later under its own, new lock holder.
        "queued_gateway_turn_serialised": admitted("busy/second-gateway-queued", False)
        and checks.get("concurrency", {}).get("slow_turn_holder")
        not in rows.get("busy/second-gateway-queued", {}).get("holders_at_model_request", []),
        "gaming_mode_refused": refused("gaming/cli-gateway")
        and rows.get("gaming/cli-gateway", {}).get("refused_by") == "clawfedora-hook",
        "worker_turns_settled_by_agent_end": all(admitted(p, True) for p in (
            "locked/worker-runner-ticket", "locked/atelier-sse-ticket")),
        # CA-572-02: near misses refused by the busy lock, ticket left untouched; the
        # worker's exact request then consumes it.
        "ticket_not_consumed_by_native_requests": all(
            refused(p) and rows.get(p, {}).get("ticket_still_pending")
            for p in ("ticket/chat.send-same-key", "ticket/http-same-session",
                      "ticket/cli-same-prompt", "ticket/cli-same-session"))
        and admitted("ticket/worker-exact", True)
        and bool(rows.get("ticket/worker-exact", {}).get("ticket_consumed"))
        and bool(checks.get("adversarial_ticket", {}).get("settled_after_worker_turn")),
        # CA-572-05: the Gateway's surface fields keep a chat.send that names the HTTP
        # ticket's exact key, with the exact prompt, from consuming it; no surface a
        # native client can query lists the pending worker session.
        "ticket_bound_to_its_surface": refused("ticket/chat.send-exact-http-key")
        and rows.get("ticket/chat.send-exact-http-key", {}).get("refused_by")
        == "clawfedora-hook"
        and bool(rows.get("ticket/chat.send-exact-http-key", {}).get("ticket_still_pending"))
        and bool(rows.get("ticket/chat.send-exact-http-key", {}).get(
            "same_key_and_prompt_as_ticket"))
        and admitted("ticket/worker-http-exact", True)
        and bool(rows.get("ticket/worker-http-exact", {}).get("ticket_consumed"))
        and bool(checks.get("surface_binding", {}).get("settled_after_worker_turn"))
        and bool(checks.get("adversarial_ticket", {}).get("sessions_list_ok"))
        and checks.get("adversarial_ticket", {}).get("pending_session_listed") is False,
        # CA-572-04: each attested end repeated its run's full admitted context.
        "agent_end_correlated_to_admitted_run": bool(
            checks.get("end_correlation", {}).get("ends", 0) >= 5
            and checks["end_correlation"].get("ends_with_admitted_context")
            == checks["end_correlation"].get("ends")
            and checks["end_correlation"].get("ends_without_admit") == 0
            and set(checks["end_correlation"].get("surfaces", []))
            >= {"cli", "http", "chat.send"}),
        "killed_cli_client_exclusive_until_agent_end": bool(
            checks.get("killed_cli_client", {}).get("holder_after_kill_is_helper")
            and _all_refused(checks["killed_cli_client"].get("guards_while_running"), busy=True)
            and checks["killed_cli_client"].get("released_after_s") is not None),
        "killed_helper_blocks_until_attested_end": bool(
            checks.get("killed_helper", {}).get("helper_killed")
            and checks["killed_helper"].get("lock_free_after_kill")
            and checks["killed_helper"].get("records_after_kill") == 1
            and checks["killed_helper"].get("upstream_records_after_kill") in (0, 1)
            and _all_refused(checks["killed_helper"].get("guards_after_kill"))
            and checks["killed_helper"].get("worker_turn_refused_uncertain")
            and checks["killed_helper"].get("recovery_refused_while_gateway_alive")
            and checks["killed_helper"].get("settled_by_agent_end_after_s") is not None
            and set(checks["killed_helper"].get("guards_after_end", {"x": "?"}).values())
            == {"free"}),
        # Either OpenClaw attests the end of the cut run (record removed) or the record
        # stays and every entry point refuses: never a silent release.
        "sse_disconnect_settled_or_blocking": bool(
            checks.get("sse_disconnect", {}).get("first_delta")
            and (checks["sse_disconnect"].get("records_after_close") == 0
                 or _all_refused(checks["sse_disconnect"].get("guards_after_close")))
            and (checks["sse_disconnect"].get("guards_while_upstream_drains") is None
                 or _all_refused(checks["sse_disconnect"]["guards_while_upstream_drains"]))
            and checks["sse_disconnect"].get("upstream_settled_after_s") is not None),
        # A graceful stop: OpenClaw attests the end (record removed) or it blocks.
        "gateway_stop_settled_or_blocking": bool(
            checks.get("gateway_stop", {}).get("held_during_turn")
            and checks["gateway_stop"].get("lock_free_after_stop_s") is not None
            and (checks["gateway_stop"].get("records_after_stop") == 0
                 or _all_refused(checks["gateway_stop"].get("guards_after_stop")))),
        "gateway_crash_blocks_until_recovery": bool(
            checks.get("gateway_crash", {}).get("held_during_turn")
            and checks["gateway_crash"].get("lock_free_after_crash_s") is not None
            and checks["gateway_crash"].get("records_after_crash") == 1
            and _all_refused(checks["gateway_crash"].get("guards_after_crash"))
            and all(refused(p) and rows.get(p, {}).get("refused_by") == "clawfedora-hook"
                    and any("incertaine" in reason for reason in
                            rows.get(p, {}).get("admission_reasons", []))
                    for p in ("crash/new-gateway-cli", "crash/new-gateway-chat.send"))
            and checks["gateway_crash"].get("recovery_refused_while_gate_drains")
            and checks["gateway_crash"].get("upstream_states_at_first_recovery") == ["draining"]
            and checks["gateway_crash"].get("gate_gave_up_after_s") is not None
            and checks["gateway_crash"].get("recovery_refused_while_model_loaded")
            and checks["gateway_crash"].get("models_loaded_at_first_recovery", 0) >= 1
            and checks["gateway_crash"].get("records_after_refused_recovery") == 1
            and checks["gateway_crash"].get("upstream_records_after_refused_recovery") == 1
            and checks["gateway_crash"].get("models_loaded_after_restart") == 0
            and checks["gateway_crash"].get("recovered_runs") == 1
            and checks["gateway_crash"].get("recovery_attestation") == ["idle"]
            and checks["gateway_crash"].get("model_requests_after_recovery") == 0
            and checks["gateway_crash"].get("records_after_recovery") == 0
            and set(checks["gateway_crash"].get("guards_after_recovery", {"x": "?"}).values())
            == {"free"}
            and admitted("crash/after-recovery-cli", False)),
        "no_ticket_left": checks.get("tickets_left") == 0,
    }
    return {name: "PASS" if ok else "FAIL" for name, ok in result.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    try:
        report = run(cli, identity)
    except Exception:
        # Diagnosis of an aborted run: the gate's last decisions (no prompt, no answer).
        for decision in probe.GATE_DECISIONS[-20:]:
            print(json.dumps(decision, ensure_ascii=False, sort_keys=True), file=sys.stderr)
        raise
    text = json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    args.output.write_text(text)
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_ADMISSION=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
