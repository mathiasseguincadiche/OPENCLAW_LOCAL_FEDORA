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
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.agent_environment import AGENT_CWD  # noqa: E402
from clawfedora.agents import deploy_workspaces  # noqa: E402
from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.native_admission import lock_holder  # noqa: E402
from clawfedora.native_stream import APPROVAL, MARKER, native_source  # noqa: E402
from clawfedora.openclaw_config import build_openclaw_patch  # noqa: E402
from clawfedora.project_worker import openclaw_runner, worker_lock  # noqa: E402
from clawfedora.stream_transport import GATEWAY_PORT  # noqa: E402

REPO = probe.REPO
AGENT = "chef-operations"


def DECISIONS(runtime: Path) -> Path:  # noqa: N802
    return runtime / "admission-decisions.jsonl"


def _decisions(runtime: Path) -> list[dict[str, Any]]:
    path = DECISIONS(runtime)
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
    # helper returns to the plugin, so every refusal is attributed, never assumed.
    interpreter = runtime / "runtime/venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.write_text(
        "#!/bin/bash\n"
        f"{shlex.quote(sys.executable)} \"$@\" | tee -a {shlex.quote(str(DECISIONS(runtime)))}\n"
        "exit \"${PIPESTATUS[0]}\"\n"
    )
    interpreter.chmod(0o700)
    config = build_openclaw_patch(REPO, runtime)
    config["plugins"]["load"]["paths"][0] = str(probe._parallel_plugin(cli))
    # The Atelier SSE source accepts only the fixed loopback port (free in the netns).
    port, token = GATEWAY_PORT, secrets.token_hex(32)
    config["gateway"]["port"] = port
    config["gateway"]["auth"] = {"mode": "token", "token": token}
    config["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"] = True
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


def _cli_turn(gateway: probe.Probe, text: str, *, local: bool = False) -> dict[str, Any]:
    message = gateway.runtime / f"tmp/message-{uuid.uuid4().hex}.txt"
    message.write_text(text)
    result = subprocess.run(
        [gateway.cli, "agent", *(["--local"] if local else []), "--agent", AGENT,
         "--session-id", str(uuid.uuid4()), "--message-file", str(message), "--json",
         "--timeout", "60"],
        env=gateway.env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=180,
        check=False)
    return {"ok": result.returncode == 0, "returncode": result.returncode,
            "error": probe._quiet(result.stdout + "\n" + result.stderr)}


def _http_turn(gateway: probe.Probe, text: str) -> dict[str, Any]:
    return gateway.http("/v1/chat/completions", {
        "model": f"openclaw/{AGENT}", "user": f"g05-{uuid.uuid4().hex[:8]}",
        "messages": [{"role": "user", "content": text}]}, gateway.token)


def _chat_send(gateway: probe.Probe, text: str) -> dict[str, Any]:
    return gateway.call("chat.send", {
        "sessionKey": f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
        "message": text, "idempotencyKey": str(uuid.uuid4())})


def _wait_free(runtime: Path, budget: float = 20) -> float | None:
    start = time.monotonic()
    while time.monotonic() < start + budget:
        if lock_holder(runtime) is None:
            return round(time.monotonic() - start, 2)
        time.sleep(0.2)
    return None


def _turn(runtime: Path, label: str, run: Any, *, wait: float = 12) -> dict[str, Any]:
    """Run one turn and report the model requests it really caused."""
    nonce = probe.new_nonce()
    before = len(probe.FakeOllama.chats)
    log = runtime / "gateway.log"
    offset = log.stat().st_size if log.exists() else 0
    decided = len(_decisions(runtime))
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
        with tempfile.TemporaryDirectory(prefix="g05-t2a-") as temporary:
            runtime = Path(temporary)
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

                # 5. Uncertain end: the Gateway stops during a native turn (its process
                # group, as systemd stops its unit). The helper goes with it, so the lock
                # is released: the recovery procedure is a Gateway restart.
                nonce = probe.new_nonce()
                before = len(probe.FakeOllama.chats)
                def cut() -> None:
                    with contextlib.suppress(OSError, ValueError):  # the Gateway goes away
                        _http_turn(gateway, f"Coupure {nonce} {probe.STREAM_MARKER}")

                threading.Thread(target=cut, daemon=True).start()
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and not any(
                    c.get("nonce") == nonce for c in probe.FakeOllama.chats[before:]
                ):
                    time.sleep(0.2)
                report["checks"]["gateway_stop"] = {
                    "held_during_turn": lock_holder(runtime) is not None,
                }
            report["checks"]["gateway_stop"]["lock_released_after_stop_s"] = _wait_free(runtime)
            report["checks"]["tickets_left"] = len(list(
                (runtime / "state/admission").glob("*.json"))) if (
                runtime / "state/admission").is_dir() else 0
    finally:
        server.shutdown()
    report["cleanup"] = {key: value for key, value in cleanup.items()
                         if key != "gateway" or isinstance(value, dict)}
    report["verdicts"] = verdicts(report, me)
    return report


def verdicts(report: dict[str, Any], me: str) -> dict[str, str]:
    rows = {row["path"]: row for row in report["turns"]}

    def refused(path: str) -> bool:
        row = rows.get(path, {})
        return row.get("model_requests") == 0 and not (
            row.get("ok") and path != "locked/chat.send"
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
    result = {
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
        "uncertain_end_released_by_gateway_stop": bool(
            checks.get("gateway_stop", {}).get("held_during_turn")
            and checks["gateway_stop"].get("lock_released_after_stop_s") is not None),
        "no_ticket_left": checks.get("tickets_left") == 0,
    }
    return {name: "PASS" if ok else "FAIL" for name, ok in result.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity)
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
