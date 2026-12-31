#!/usr/bin/env python3
"""G05-T1: probe the native surfaces of the approved OpenClaw candidate, in isolation.

Preconditions, all checked before anything starts (exit 2 otherwise):

- the OpenClaw CLI comes from the approved npm/tar8 candidate (its staged lock matches
  ``config/npm-tar8-candidate/policy.json``), never from the quarantined legacy lock;
- the process is not root and runs in a network namespace holding only loopback
  (``unshare --net``), the same isolation as the ``native-openclaw`` CI job;
- port 11434 is free, so it can never run beside a real Ollama.

The Gateway then runs in a throwaway directory with the configuration the repository
generates, a scripted fake Ollama and synthetic data only. Child processes receive a
rebuilt environment (HOME, XDG, TMPDIR inside the profile; no proxy, no inherited
credential). Synthetic sentinel values are planted in this process's environment and
searched for afterwards in the Gateway environment, logs, state and report.

Each turn carries a unique nonce. The fake Ollama records, at the moment a request
arrives, its nonce and whether ``worker.lock`` is free; the observer plugin records
the hooks with the same nonce and run id. A row is classified from these
observations; a harness failure (Gateway starting or dead, lock precondition not
met, no correlated evidence) is reported as such, never as a blocked capability.

The observer plugin blocks a turn only when the prompt carries a synthetic
G05-MARK-* marker, to measure the gate contract of before_agent_run. It is not an
admission gate and is never installed elsewhere (G05-T2 is out of scope).

Output: one anonymised JSON report (``--output``). Exit 0 when every row has usable
evidence, 1 when at least one harness failure is reported, 2 on a failed precondition.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clawfedora.agent_environment import AGENT_CWD
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import root_contract
from clawfedora.lifecycle import model_plan
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.project_worker import worker_lock
from clawfedora.version_lock import extract_openclaw_version

REPO = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).resolve().with_name("native_probe")
POLICY = REPO / "config/npm-tar8-candidate/policy.json"
OLLAMA_PORT = 11434
PLUGIN_ID = "g05-probe"
AGENT = "expert-recherche"
Action = Callable[[str], dict[str, Any]]
# Control UI keys whose upstream defaults open surfaces (T0 §5.1).
CONTROL_UI_KEYS = (
    "enabled", "automaticallyFetchFavicons", "communityInvite", "experimental",
    "allowedOrigins", "github",
)
# Variables a careless harness could pass to OpenClaw. Each receives a synthetic
# sentinel value in this process; none may reach a child, a log, the state or the report.
SENTINEL_KEYS = (
    "OPENCLAW_GATEWAY_TOKEN", "OPENCLAW_GATEWAY_PASSWORD", "OPENCLAW_STATE_DIR",
    "OPENCLAW_CONFIG_PATH", "GH_TOKEN", "GITHUB_TOKEN", "NOTION_TOKEN", "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY", "OLLAMA_HOST", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
    "http_proxy", "https_proxy", "NO_PROXY", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
    "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "NODE_OPTIONS",
)
VOLATILE_KEYS = frozenset({
    "at", "ts", "createdAtMs", "rotatedAtMs", "lastUsedAtMs", "approvedAtMs",
    "lastSeenAtMs", "updatedAt", "durationMs", "elapsed_s",
})
NONCE_RE = re.compile(r"G05-N-[0-9a-f]{8}")
ATTACH_RE = re.compile(r"G05-A-[0-9a-f]{8}")
UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
HEX_RE = re.compile(r"\b[0-9a-f]{40,128}\b")
SECRET_PARAM_RE = re.compile(r"\b(token|bootstrapToken)=[^&\s\"']+")
STREAM_MARKER = "G05-MARK-STREAM"
# G05-T2b (CA-573-05): the current turn asks the fake to hold its response headers.
HEADERS_MARKER = "G05-MARK-HEADERS"
# Loopback HTTP never goes through a proxy, whatever this process's environment says.
LOOPBACK = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PNG_1PX = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP4z8DwHwAFAAIBo6HSoAAA"
           "AABJRU5ErkJggg==")


# --------------------------------------------------------------------- pure helpers

ISSUED: list[str] = []  # nonces in the order the probe issued them


def new_nonce() -> str:
    nonce = f"G05-N-{secrets.token_hex(4)}"
    ISSUED.append(nonce)
    return nonce


def current_nonce(found: list[str], issued: list[str] | None = None) -> str | None:
    """The turn a request or hook belongs to. History and runtime context can quote the
    nonces of earlier turns, before or after the prompt, but never a later one: the most
    recently issued nonce present is the current turn, whatever its position."""
    order = {nonce: index for index, nonce in enumerate(ISSUED if issued is None else issued)}
    known = [nonce for nonce in found if nonce in order]
    if known:
        return max(known, key=order.__getitem__)
    return found[-1] if found else None


def turn_nonce(messages: Any, issued: list[str] | None = None) -> str | None:
    return current_nonce(NONCE_RE.findall(json.dumps(messages, ensure_ascii=False)), issued)


def hook_nonce(hook: dict[str, Any], issued: list[str] | None = None) -> str | None:
    found = list(hook.get("nonces") or ([hook["nonce"]] if hook.get("nonce") else []))
    return current_nonce(found, issued)


def _quiet(text: str) -> str:
    """Drop the Node security notice, reported once in the report header instead."""
    return "\n".join(line for line in text.splitlines() if "SECURITY WARNING" not in line)


def _short(value: Any, limit: int = 300) -> str:
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
    return " ".join(text.split())[:limit]


def _address(raw: str, family: int) -> str:
    data = bytes.fromhex(raw)
    if family == 4:
        return socket.inet_ntop(socket.AF_INET, data[::-1])
    words = b"".join(data[i:i + 4][::-1] for i in range(0, 16, 4))
    return socket.inet_ntop(socket.AF_INET6, words)


def isolated_environment(runtime: Path, tool_dirs: list[str]) -> dict[str, str]:
    """Environment of every child: rebuilt from nothing, never copied from this process.

    The OpenClaw values mirror ``agent_environment`` (the production boundary) without
    its inherited session and Gateway credentials; HOME, XDG and TMPDIR stay inside the
    throwaway profile, and no proxy variable exists (the namespace has no route anyway).
    """
    home = runtime / "home"
    places = {
        "XDG_CONFIG_HOME": runtime / "xdg/config", "XDG_DATA_HOME": runtime / "xdg/data",
        "XDG_CACHE_HOME": runtime / "xdg/cache", "XDG_STATE_HOME": runtime / "xdg/state",
        "XDG_RUNTIME_DIR": runtime / "xdg/run", "TMPDIR": runtime / "tmp",
    }
    for directory in (home, *places.values()):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return {
        "HOME": str(home), "USER": "g05-probe", "LOGNAME": "g05-probe",
        "LANG": "C.UTF-8", "TZ": "UTC", "NO_COLOR": "1",
        "PATH": os.pathsep.join([*dict.fromkeys(tool_dirs), "/usr/bin", "/bin"]),
        **{name: str(path) for name, path in places.items()},
        "OPENCLAW_STATE_DIR": str(runtime / "state/openclaw"),
        "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime),
        "OLLAMA_API_KEY": "ollama-local", "OPENCLAW_NO_AUTO_UPDATE": "1",
        "DO_NOT_TRACK": "1", "OPENCLAW_LOAD_SHELL_ENV": "0",
    }


def plant_sentinels(environ: Any) -> dict[str, str]:
    """Give every SENTINEL_KEYS variable a synthetic, recognisable, useless value."""
    planted = {key: f"g05-sentinelle-{key.lower()}-{secrets.token_hex(6)}"
               for key in SENTINEL_KEYS}
    environ.update(planted)
    return planted


def find_leaks(blobs: dict[str, str], values: list[str]) -> list[str]:
    """Names of the blobs that contain any of the values (sentinels, token, paths)."""
    return sorted(name for name, blob in blobs.items()
                  if any(value and value in blob for value in values))


def classify(row: dict[str, Any]) -> str:
    """Outcome of one turn, from measured evidence only."""
    if row["harness"]:
        return "HARNESS_FAILURE"
    if row["ollama_requests"]:
        return "INFERENCE"
    if row["before_agent_run"]:
        # Only a turn carrying a gate marker can be attributed to the gate; any other
        # turn that started and never reached the model failed for another reason.
        return ("STOPPED_AFTER_BEFORE_AGENT_RUN" if row.get("gate_marker")
                else "RUN_FAILED_BEFORE_MODEL")
    if not row["call"]["ok"]:
        return "REFUSED_BEFORE_RUN"
    return "NO_EVIDENCE"


def evaluate_turn(nonce: str, chats: list[dict[str, Any]], hooks: list[dict[str, Any]],
                  call: dict[str, Any], harness: list[str],
                  gate_marker: str | None = None,
                  issued: list[str] | None = None) -> dict[str, Any]:
    """Correlate the fake Ollama requests and the hooks of one turn by its nonce.

    The lock state is the one measured when each request reached the fake Ollama, not
    the one the scenario asked for.
    """
    mine = [chat for chat in chats if chat.get("nonce") == nonce]
    # A hook belongs to the turn if its newest issued nonce is this one, or if it carries
    # the run id of such a hook: some hooks see the prompt only after before_agent_run.
    # A run whose own nonce is a later one is never attributed to this turn.
    order = {n: i for i, n in enumerate(ISSUED if issued is None else issued)}
    rank = order.get(nonce, len(order))
    owner = {id(h): hook_nonce(h, issued) for h in hooks}

    def older(other: str | None) -> bool:  # quoted history: issued before this turn
        return other is None or order.get(other, len(order)) < rank

    run_ids = {h.get("runId") for h in hooks if owner[id(h)] == nonce and h.get("runId")}
    # A run of this turn never quotes a nonce issued after it.
    foreign = {h.get("runId") for h in hooks if h.get("runId") in run_ids
               and owner[id(h)] != nonce and not older(owner[id(h)])}
    related = [h for h in hooks if owner[id(h)] == nonce
               or (h.get("runId") in run_ids and older(owner[id(h)]))]
    started = [h for h in related if h.get("hook") == "before_agent_run"]
    ends = [h for h in related if h.get("hook") == "agent_end"]
    successes = [h.get("success") for h in ends]
    by_nonce = any(owner[id(h)] == nonce for h in started)
    loose = [h for h in hooks if h.get("hook") == "before_agent_run" and h not in started]
    states = [chat.get("worker_lock_free") for chat in mine]
    harness = list(harness)
    if run_ids & foreign:
        harness.append("run partagé entre plusieurs nonces : corrélation ambiguë")
    if not mine and not started and call.get("ok") and not harness:
        harness.append("aucune trace corrélée malgré un appel accepté")
    if started and not mine:
        # A stop is attested only by a correlated end that reports a failure.
        if not ends:
            harness.append("tour démarré sans agent_end corrélé : arrêt non attesté")
        elif gate_marker and any(success is not False for success in successes):
            harness.append("agent_end incohérent avec un blocage (success non faux)")
    row: dict[str, Any] = {
        "call": {"ok": bool(call.get("ok")), "error": _short(call.get("error") or "", 240)},
        "ollama_requests": len(mine),
        "lock_free_at_requests": states,
        "inference_under_worker_lock": any(state is False for state in states),
        "hooks": sorted({str(h.get("hook")) for h in related}),
        "before_agent_run": len(started),
        "before_agent_run_correlation": ("nonce" if by_nonce else "runId" if started
                                         else "absent"),
        "before_agent_run_uncorrelated_in_window": len(loose),
        "agent_end": len(ends),
        "agent_end_success": successes,
        "run_correlated": bool(run_ids) and bool(ends),
        "stream_interrupted": any(chat.get("interrupted") for chat in mine),
        "harness": harness,
        "gate_marker": gate_marker,
    }
    row["outcome"] = classify(row)
    return row


def interruption_attested(row: dict[str, Any]) -> bool:
    """A stop is proven by the turn's own evidence: its upstream stream was cut and its
    correlated end, the only one, reports a failure."""
    return (row.get("outcome") == "INFERENCE" and bool(row.get("stream_interrupted"))
            and row.get("agent_end_success") == [False])


def anonymize(value: Any, literals: dict[str, str]) -> Any:
    """Deterministic anonymisation: literal secrets and paths become fixed labels,
    random identifiers numbered placeholders in order of appearance, volatile
    timestamps are dropped. Applying it twice gives the same result."""
    seen: dict[str, str] = {}
    counters: dict[str, int] = {}

    def label(kind: str, raw: str) -> str:
        if raw not in seen:
            counters[kind] = counters.get(kind, 0) + 1
            seen[raw] = f"<{kind}-{counters[kind]}>"
        return seen[raw]

    def text(raw: str) -> str:
        for literal, replacement in sorted(literals.items(), key=lambda item: -len(item[0])):
            if literal:
                raw = raw.replace(literal, replacement)
        raw = SECRET_PARAM_RE.sub(lambda m: f"{m.group(1)}=<masqué>", raw)
        for pattern, kind in ((UUID_RE, "uuid"), (HEX_RE, "hex"), (NONCE_RE, "nonce"),
                              (ATTACH_RE, "piece")):
            raw = pattern.sub(lambda match, kind=kind: label(kind, match.group()), raw)  # type: ignore[misc]
        return raw

    def walk(item: Any) -> Any:
        if isinstance(item, dict):
            return {key: walk(val) for key, val in item.items() if key not in VOLATILE_KEYS}
        if isinstance(item, list):
            return [walk(val) for val in item]
        if isinstance(item, str):
            return text(item)
        return item

    return walk(value)


def harness_failures(report: dict[str, Any]) -> list[str]:
    """Every row or check that says the experiment itself failed."""
    failures: list[str] = []

    def walk(item: Any, where: str) -> None:
        if isinstance(item, dict):
            if item.get("outcome") == "HARNESS_FAILURE":
                failures.append(f"{where}: {item.get('path')}: {'; '.join(item.get('harness', []))}")
            for key, value in item.items():
                walk(value, f"{where}.{key}" if where else key)
        elif isinstance(item, list):
            for index, value in enumerate(item):
                walk(value, f"{where}[{index}]")

    walk({key: value for key, value in report.items() if key != "harness_failures"}, "")
    if report.get("aborted"):
        failures.append(f"interrompu : {report['aborted']}")
    cleanup = report.get("cleanup") or {}
    if not (cleanup.get("gateway") or {}).get("group_empty", False):
        failures.append("cleanup: groupe de processus du Gateway non vide ou absent")
    if cleanup.get("gateway_port_listeners_after_stop") or cleanup.get(
            "fake_ollama_listeners_after_stop"):
        failures.append("cleanup: socket encore en écoute")
    if report.get("sentinel_leaks") or (report.get("isolation") or {}).get(
            "gateway_env_has_sentinel"):
        failures.append("isolation: valeur sentinelle retrouvée")
    return failures


# --------------------------------------------------------------------- preconditions

def candidate_identity(cli: str) -> dict[str, Any]:
    """Identity of the staged distribution that provides the CLI, against the policy."""
    staged = Path(cli).resolve().parents[2]
    policy = json.loads(POLICY.read_text(encoding="utf-8"))["candidate"]
    legacy = hashlib.sha256((REPO / "config/npm-runtime/package-lock.json").read_bytes())
    lock = staged / "package-lock.json"
    lock_sha = hashlib.sha256(lock.read_bytes()).hexdigest() if lock.is_file() else None
    packages = json.loads(lock.read_text()).get("packages", {}) if lock_sha else {}

    def entry(name: str) -> dict[str, Any]:
        item = packages.get(f"node_modules/{name}") or {}
        return {"version": item.get("version"), "integrity": item.get("integrity")}

    return {
        "distribution": ("npm-tar8-candidate" if lock_sha == policy["lock_sha256"]
                         else "legacy-quarantined" if lock_sha == legacy.hexdigest()
                         else "unapproved"),
        "lock_sha256": lock_sha, "policy_lock_sha256": policy["lock_sha256"],
        "openclaw": entry("openclaw"), "parallel": entry("@openclaw/parallel-plugin"),
        "npm": entry("npm"),
    }


def dead_orphan_stays_visible(delay: float = 15.0) -> bool:
    """SURF-614-03: true when nothing reaps the orphans here (a PID namespace without an
    init): a dead turn holder then stays a zombie and looks alive to ``kill(pid, 0)``.
    Some inits only reap every few seconds: the limit is wide, and a sound bench answers
    as soon as the orphan is gone."""
    script = ("import os, time\npid = os.fork()\n"
              "if pid == 0:\n    os.close(1); time.sleep(0.2); os._exit(0)\n"
              "print(pid)\n")
    orphan = int(subprocess.run([sys.executable, "-I", "-c", script], check=True,
                                capture_output=True, text=True, timeout=30).stdout)
    deadline = time.monotonic() + delay
    while time.monotonic() < deadline:
        try:
            os.kill(orphan, 0)
        except ProcessLookupError:
            return False
        time.sleep(0.05)
    return True


def bench_problems(parallel: Path, *, orphan_visible: Callable[[], bool]
                   = dead_orphan_stays_visible) -> list[str]:
    """What would make the bench itself, not the candidate, fail a check (SURF-614)."""
    problems = []
    linked = [name for name in ("package.json", "openclaw.plugin.json")
              if (parallel / name).is_file() and (parallel / name).stat().st_nlink > 1]
    if linked:
        problems.append("installation copiée avec des liens physiques, qu'OpenClaw refuse "
                        f"de charger ({', '.join(linked)})")
    if orphan_visible():
        problems.append("processus orphelins jamais ramassés (espace de processus sans "
                        "init) : utiliser unshare --net seul")
    return problems


def preflight(cli: str | None) -> tuple[str, dict[str, Any]]:
    if not cli:
        raise SystemExit("OpenClaw CLI absent : stager d'abord le candidat approuvé")
    if os.geteuid() == 0:
        raise SystemExit("refus : exécuter la sonde sous un compte non root")
    interfaces = {name for _, name in socket.if_nameindex()}
    if not interfaces <= {"lo"}:
        raise SystemExit("refus : exécuter la sonde dans un espace réseau isolé "
                         f"(unshare --net), interfaces vues : {sorted(interfaces)}")
    identity = candidate_identity(cli)
    if identity["distribution"] != "npm-tar8-candidate":
        raise SystemExit(f"refus : distribution {identity['distribution']}, "
                         "seul le candidat npm/tar8 approuvé est accepté")
    if problems := bench_problems(_parallel_plugin(cli)):
        raise SystemExit("refus : banc d'essai faussé : " + " ; ".join(problems))
    return cli, identity


# --------------------------------------------------------------------- fake Ollama

class FakeOllama(BaseHTTPRequestHandler):
    """Scripted Ollama. Each chat request records, at the moment it arrives, the turn
    nonce and whether ``worker.lock`` is free; a marked turn streams slowly so that an
    interruption is observable as a closed connection."""

    protocol_version = "HTTP/1.1"
    models: list[dict[str, Any]] = []
    version = ""
    chats: list[dict[str, Any]] = []
    lock_probe: Callable[[], bool] | None = None
    chunk_delay = 0.25
    # /api/ps as Ollama answers it: a model stays loaded while it generates and for
    # keep_alive seconds after its last request (0: unloaded at once).
    keep_alive = 0.0
    active: dict[str, int] = {}
    last_used: dict[str, float] = {}
    usage = threading.Lock()
    # G05-T2b (CA-573-04/05/06): an unload request (keep_alive 0, no prompt) frees the
    # model once nothing runs on it, as Ollama does; ``honour_unload`` False keeps it
    # loaded (a stop that cannot be attested). Headers can be held for a marked turn.
    honour_unload = True
    unload_lag = 0.0
    unloaded: dict[str, float] = {}
    unloads: list[str] = []
    header_delay = 20.0
    max_active = 0  # reset by a scenario
    max_active_total = 0  # never reset: the whole run
    # Who reached this fake Ollama, by route: "harness" is this process (the inference
    # gate runs in it), anything else is named by its command (Gateway, helper...).
    peers: list[dict[str, Any]] = []
    # G05-T3: tool call the scripted model makes once in the turn of a given nonce.
    tool_calls: dict[str, dict[str, Any]] = {}
    # G05-T4a: what the scripted model answers to a mission's own request (None: default).
    script: Callable[[list[dict[str, Any]]], str | None] | None = None
    # G05-T4b: how the answer of a given nonce ends: a done_reason, or "cut" (the
    # connection breaks before Ollama says it is done).
    endings: dict[str, str] = {}

    # G05-T5c: how full the context is, as Ollama reports it (None: always five tokens).
    prompt_tokens: Callable[[dict[str, Any]], int] | None = None

    @classmethod
    def restart(cls) -> None:
        """What restarting Ollama does to /api/ps: no model stays loaded."""
        with cls.usage:
            cls.last_used.clear()

    @classmethod
    def loaded(cls) -> list[dict[str, Any]]:
        now = time.time()
        with cls.usage:
            names = {name for name, count in cls.active.items() if count > 0} | {
                name for name, at in cls.last_used.items() if now - at < cls.keep_alive
                and not (name in cls.unloaded and cls.unloaded[name] <= now)}
        return [item for item in cls.models if item.get("name") in names]

    def _peer(self) -> None:
        from clawfedora.inference_gate import socket_pids

        client = (str(self.client_address[0]), int(self.client_address[1]))
        pids = socket_pids(client, ("127.0.0.1", OLLAMA_PORT))
        names = sorted("harness" if pid == os.getpid() else
                       (_comm(pid) or "?") for pid in pids)
        type(self).peers.append({"method": self.command, "route": self.path.split("?")[0],
                                 "by": names or ["?"]})

    def _client_closed(self) -> bool:
        try:
            return self.connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b""
        except BlockingIOError:
            return False
        except OSError:
            return True

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, raw: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(raw)

    def do_GET(self) -> None:
        self._peer()
        if self.path == "/api/version":
            self._send(json.dumps({"version": self.version}).encode())
        elif self.path == "/api/ps":
            self._send(json.dumps({"models": self.loaded()}).encode())
        else:
            self._send(json.dumps({"models": self.models}).encode())

    def do_POST(self) -> None:
        self._peer()
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        cls = type(self)
        if (self.path == "/api/generate" and body.get("keep_alive") in (0, "0")
                and "prompt" not in body):
            model = str(body.get("model"))
            cls.unloads.append(model)
            if cls.honour_unload:
                with cls.usage:
                    cls.unloaded[model] = time.time() + cls.unload_lag
            self._send(json.dumps({"model": model, "done": True,
                                   "done_reason": "unload"}).encode())
            return
        if self.path != "/api/chat":
            self._send(b'{"capabilities":["completion","tools","vision","thinking"]}')
            return
        messages = body.get("messages")
        nonce = turn_nonce(messages)
        text = json.dumps(messages, ensure_ascii=False)
        probe = type(self).lock_probe
        record: dict[str, Any] = {
            "at": time.time(), "model": body.get("model"), "nonce": nonce,
            "nonces_seen": len(set(NONCE_RE.findall(text))),
            "attachment_markers": sorted(set(ATTACH_RE.findall(text))),
            "images": sum(len(item.get("images") or []) for item in messages or []
                          if isinstance(item, dict)),
            "worker_lock_free": probe() if probe else None,
            # Only the current turn (text after its nonce) can request a slow stream.
            "stream": bool(nonce) and STREAM_MARKER in text.rsplit(str(nonce), 1)[-1],
            "chunks_sent": 0, "interrupted": False,
            "hold_headers": bool(nonce) and HEADERS_MARKER in text.rsplit(str(nonce), 1)[-1],
            "closed_before_headers": False,
            # G05-T2b (CA-573): what kind of generation this is, without its text: the
            # user messages' digests (compared with the admitted turn's), and the shape.
            "user_sha256": sorted({
                hashlib.sha256(str(item.get("content")).encode("utf-8")).hexdigest()
                for item in messages or [] if isinstance(item, dict)
                and item.get("role") == "user" and isinstance(item.get("content"), str)}),
            "messages": len(messages or []), "tools": len(body.get("tools") or []),
        }
        call = cls.tool_calls.pop(str(nonce), None)
        type(self).chats.append(record)
        model, shown = str(body.get("model")), nonce or "sans-nonce"
        pieces = ([f"G05 flux {shown} {i} " for i in range(40)] if record["stream"]
                  else [f"G05 réponse {shown}"])
        scripted = cls.script(messages or []) if cls.script else None
        if scripted is not None:
            pieces = [scripted]
        frames = [{"model": model, "message": {"role": "assistant", "content": piece},
                   "done": False} for piece in pieces]
        if call is not None:
            frames = [{"model": model, "message": {"role": "assistant", "content": "",
                       "tool_calls": [{"function": call}]}, "done": False}]
        ending = cls.endings.get(str(nonce), "stop")
        frames.append({"model": model, "message": {"role": "assistant", "content": ""},
                       "done": True, "done_reason": ending, "prompt_eval_count":
                       cls.prompt_tokens(body) if cls.prompt_tokens else 5,
                       "eval_count": len(pieces)})
        with cls.usage:
            cls.active[model] = cls.active.get(model, 0) + 1
            cls.max_active = max(cls.max_active, sum(cls.active.values()))
            cls.max_active_total = max(cls.max_active_total, sum(cls.active.values()))
            cls.unloaded.pop(model, None)
        try:
            if record["hold_headers"]:
                deadline = time.monotonic() + cls.header_delay
                while time.monotonic() < deadline:
                    if self._client_closed():
                        # Like Ollama: a request whose connection closed is cancelled.
                        record["closed_before_headers"] = record["interrupted"] = True
                        return
                    time.sleep(0.05)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for frame in frames:
                if ending == "cut" and frame["done"]:
                    self.close_connection = True
                    return
                data = json.dumps(frame).encode() + b"\n"
                self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                self.wfile.flush()
                record["chunks_sent"] += 1
                if record["stream"]:
                    time.sleep(type(self).chunk_delay)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            record["interrupted"] = True
        finally:
            with cls.usage:
                cls.active[model] -= 1
                cls.last_used[model] = time.time()


# --------------------------------------------------------------------- harness

def _comm(pid: int) -> str | None:
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _lock_is_free(runtime: Path) -> bool:
    """Measured from a new open file description, so a lock held by this process counts."""
    try:
        with worker_lock(runtime):
            return True
    except ValueError:
        return False


def _listeners(port: int) -> list[str]:
    """Local addresses listening on a port, read from /proc (no extra tool)."""
    found = []
    for table, family in (("/proc/net/tcp", 4), ("/proc/net/tcp6", 6)):
        with contextlib.suppress(OSError):
            for line in Path(table).read_text().splitlines()[1:]:
                fields = line.split()
                address, hexport = fields[1].rsplit(":", 1)
                if fields[3] == "0A" and int(hexport, 16) == port:
                    found.append(_address(address, family))
    return sorted(found)


def _group_members(pgid: int) -> list[tuple[int, str]] | None:
    """(pid, state) of every process of the group, read from /proc; None without /proc."""
    proc = Path("/proc")
    if not (proc / "self/stat").exists():
        return None
    members = []
    for stat in proc.glob("[0-9]*/stat"):
        try:
            raw = stat.read_text()
        except OSError:
            continue
        fields = raw[raw.rfind(")") + 2:].split()
        if len(fields) > 2 and int(fields[2]) == pgid:
            members.append((int(stat.parent.name), fields[0]))
    return members


def _group_alive(pgid: int) -> bool:
    """True while a process of the group still runs. A zombie runs nothing and holds no
    socket; it only waits for its parent (often an init that never reaps it)."""
    members = _group_members(pgid)
    if members is not None:
        return any(state != "Z" for _, state in members)
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop_process_group(process: subprocess.Popen[Any], timeout: float = 20) -> dict[str, Any]:
    """Terminate a child started with start_new_session and every process of its group,
    escalate to SIGKILL if needed, then verify that the group is empty."""
    pgid = process.pid
    forced = False
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pgid, signal.SIGTERM)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=timeout)
    deadline = time.monotonic() + timeout
    while _group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.2)
    if _group_alive(pgid):
        forced = True
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pgid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)
        deadline = time.monotonic() + 5
        while _group_alive(pgid) and time.monotonic() < deadline:
            time.sleep(0.1)
    return {"forced_kill": forced, "group_empty": not _group_alive(pgid),
            "exit_code": process.poll()}


class Probe:
    def __init__(self, cli: str, runtime: Path, env: dict[str, str], port: int, token: str,
                 process: subprocess.Popen[bytes] | None):
        self.cli, self.runtime, self.env = cli, runtime, env
        self.port, self.token, self.process = port, token, process
        self.hooks = runtime / "hooks.jsonl"

    def alive(self) -> bool:
        return self.process is None or self.process.poll() is None

    def call(self, method: str, params: dict[str, Any], timeout: int = 60,
             retry_unavailable: float = 60) -> dict[str, Any]:
        """CLI RPC; a retryable startup refusal is retried, then reported as such."""
        deadline = time.monotonic() + retry_unavailable
        while True:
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
            error, unavailable = "", False
            if result.returncode != 0:
                detail = payload.get("error") if isinstance(payload, dict) else None
                if isinstance(detail, dict):
                    error = f"{detail.get('code')}: {detail.get('message')}"
                    unavailable = detail.get("code") == "UNAVAILABLE"
                else:
                    error = _quiet(result.stderr) or _quiet(result.stdout)
                    unavailable = "UNAVAILABLE" in error
            if not unavailable or time.monotonic() > deadline:
                return {"ok": result.returncode == 0, "payload": payload,
                        "error": _short(error), "unavailable": unavailable}
            time.sleep(1)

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
            with LOOPBACK.open(request, timeout=90) as response:
                raw = response.read(4096)
                return {"ok": True, "status": response.status,
                        "type": response.headers.get("Content-Type", ""), "head": _short(raw)}
        except urllib.error.HTTPError as exc:
            return {"ok": False, "status": exc.code, "error": _short(exc.read(300)),
                    "type": exc.headers.get("Content-Type", "")}

    def node(self, script: str, plan: dict[str, Any], timeout: int = 240,
             extra_env: dict[str, str] | None = None) -> list[dict[str, Any]]:
        path = self.runtime / f"tmp/plan-{uuid.uuid4().hex}.json"
        path.write_text(json.dumps(plan))
        path.chmod(0o600)
        try:
            result = subprocess.run(["node", str(ASSETS / script), str(path)],
                                    env={**self.env, **(extra_env or {})}, cwd=AGENT_CWD,
                                    capture_output=True, text=True, timeout=timeout,
                                    check=False)
        finally:
            path.unlink()
        rows = [json.loads(line) for line in result.stdout.splitlines()
                if line.startswith("{")]
        return rows or [{"kind": "client_error", "error": _short(_quiet(result.stderr), 240)}]

    def ws(self, steps: list[dict[str, Any]], scopes: list[str], *,
           token: str | None = "", **options: Any) -> list[dict[str, Any]]:
        """Direct WebSocket client (shared token unless overridden)."""
        plan = {"url": f"ws://127.0.0.1:{self.port}", "scopes": scopes, "steps": steps,
                "token": self.token if token == "" else token, "retryUnavailableMs": 60000,
                **options}
        timeout = int(plan.get("timeoutMs", 90000)) // 1000 + 30
        return self.node("ws_client.mjs", plan, timeout=timeout)

    def ws_send(self, nonce: str, params: dict[str, Any], scopes: list[str],
                captured: dict[str, Any] | None = None) -> dict[str, Any]:
        rows = self.ws([{"label": "chat.send", "method": "chat.send", "nonce": nonce,
                         "params": params}], scopes)
        if captured is not None:
            captured["rows"] = rows
        return _ws_outcome(rows, "chat.send")

    def hook_events(self) -> list[dict[str, Any]]:
        if not self.hooks.exists():
            return []
        return [json.loads(line) for line in self.hooks.read_text().splitlines() if line]

    def turn(self, label: str, action: Action, *, hold_lock: bool = False,
             wait: float = 45, gate_marker: str | None = None) -> dict[str, Any]:
        """Run one turn with a fresh nonce, optionally holding the worker lock, and
        correlate what the fake Ollama and the observer plugin really saw."""
        nonce = new_nonce()
        chats, hooks = len(FakeOllama.chats), len(self.hook_events())
        harness: list[str] = []
        with contextlib.ExitStack() as stack:
            if hold_lock:
                stack.enter_context(worker_lock(self.runtime))
            measured_free = _lock_is_free(self.runtime)
            if measured_free == hold_lock:
                harness.append("verrou : état mesuré différent de l'état demandé")
            start = time.monotonic()
            outcome = action(nonce)
            while time.monotonic() < start + wait:
                ended = any(h.get("hook") == "agent_end" for h in self.hook_events()[hooks:])
                mine = any(c.get("nonce") == nonce for c in FakeOllama.chats[chats:])
                if ended and (mine or not outcome.get("ok")):
                    break
                if not outcome.get("ok") and time.monotonic() > start + 5:
                    break
                time.sleep(0.5)
            time.sleep(1.5)
        if outcome.get("unavailable"):
            harness.append("Gateway encore en démarrage (UNAVAILABLE)")
        if not self.alive():
            harness.append("Gateway arrêté pendant le tour")
        return {"path": label, "lock_requested": hold_lock,
                "lock_free_measured_before": measured_free,
                **evaluate_turn(nonce, FakeOllama.chats[chats:], self.hook_events()[hooks:],
                                outcome, harness, gate_marker)}


def _ws_outcome(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
    step = next((r for r in rows if r.get("label") == label), None)
    if step is None:
        failure = next((r for r in rows if r.get("kind") in ("client_error", "timeout")), {})
        return {"ok": False, "error": failure.get("error") or "client WebSocket sans réponse",
                "unavailable": True}
    error = step.get("error") or {}
    return {"ok": bool(step.get("ok")), "error": error.get("message", ""),
            "unavailable": error.get("code") == "UNAVAILABLE"}


def _parallel_plugin(cli: str) -> Path:
    """The pinned search plugin of the same closure (the CI exports its path)."""
    configured = os.environ.get("OPENCLAW_SCHEMA_PARALLEL_PATH")
    path = Path(configured) if configured else (
        Path(cli).resolve().parents[1] / "@openclaw/parallel-plugin")
    if not (path / "package.json").is_file():
        raise SystemExit(f"plugin parallel introuvable : {path}")
    return path


def _write_profile(cli: str, runtime: Path, parallel: Path) -> tuple[int, str]:
    state = runtime / "state/openclaw"
    state.mkdir(parents=True, exist_ok=True)
    deploy_workspaces(REPO, runtime)
    config = build_openclaw_patch(REPO, runtime)
    # The observer replaces the toolkit, so no turn is admitted: this T1 probe talks to
    # the fake Ollama directly (the inference gate is measured by the T2a/T2b checks).
    config["models"]["providers"]["ollama"]["baseUrl"] = f"http://127.0.0.1:{OLLAMA_PORT}"
    plugin = runtime / "plugin"
    plugin.mkdir()
    shutil.copyfile(ASSETS / "observer_plugin.mjs", plugin / "index.mjs")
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
    config["plugins"]["load"] = {"paths": [str(parallel), str(plugin)]}
    config["plugins"]["entries"] = {
        "memory-core": {"enabled": False},
        PLUGIN_ID: {"enabled": True, "hooks": {"allowConversationAccess": True},
                    "config": {"log": str(runtime / "hooks.jsonl")}},
    }
    port, token = _free_port(), secrets.token_hex(32)
    config["gateway"]["port"] = port
    config["gateway"]["auth"] = {"mode": "token", "token": token}
    config["gateway"]["http"]["endpoints"]["chatCompletions"]["enabled"] = True
    path = state / "openclaw.json"
    path.write_text(json.dumps(config))
    path.chmod(0o600)
    return port, token


# Decisions of the in-process inference gate (route, decision, reason; never a prompt).
GATE_DECISIONS: list[dict[str, Any]] = []


@contextlib.contextmanager
def inference_gate(runtime: Path) -> Iterator[Any]:
    """The production inference gate (G05-T2b, CA-573-01) in front of the fake Ollama,
    on its production port, for a profile whose turns go through the real toolkit."""
    from clawfedora import inference_gate as gate

    gate._log = lambda **fields: GATE_DECISIONS.append(  # type: ignore[assignment]
        {**fields, "t": time.time()})
    server = gate.serve(runtime, gate.LISTEN, ("127.0.0.1", OLLAMA_PORT))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


@contextlib.contextmanager
def gateway(cli: str, runtime: Path, env: dict[str, str], port: int, token: str,
            cleanup: dict[str, Any]) -> Iterator[Probe]:
    """Start the Gateway in its own process group; whatever happens (error, timeout,
    signal), stop the whole group and record whether it and its port are gone."""
    process: subprocess.Popen[bytes] | None = None
    try:
        with (runtime / "gateway.log").open("wb") as log:
            process = subprocess.Popen([cli, "gateway"], env=env, cwd=AGENT_CWD, stdout=log,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 120
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if time.monotonic() > deadline or process.poll() is not None:
                    tail = (runtime / "gateway.log").read_text(errors="replace")[-1500:]
                    raise RuntimeError(f"Gateway non démarré : {_short(tail, 600)}") from None
                time.sleep(1)
        yield Probe(cli, runtime, env, port, token, process)
    finally:
        if process is not None:
            cleanup["gateway"] = stop_process_group(process)
            cleanup["gateway_port_listeners_after_stop"] = _listeners(port)


# --------------------------------------------------------------------- experiments

def _isolation_live(probe: Probe, planted: dict[str, str]) -> dict[str, Any]:
    assert probe.process is not None
    environ = Path(f"/proc/{probe.process.pid}/environ").read_bytes().decode(errors="replace")
    keys = sorted(item.split("=", 1)[0] for item in environ.split("\0") if "=" in item)
    return {
        "interfaces": sorted(name for _, name in socket.if_nameindex()),
        "euid_is_root": os.geteuid() == 0,
        "gateway_env_keys": keys,
        "gateway_env_has_proxy": any("proxy" in key.lower() for key in keys),
        "gateway_env_has_sentinel": any(value in environ for value in planted.values()),
        "listening": _listeners(probe.port),
    }


def _effective(probe: Probe) -> dict[str, Any]:
    got = probe.call("config.get", {})
    payload = got.get("payload") or {}
    resolved = (payload.get("resolved") or {}).get("gateway") or {}
    control = resolved.get("controlUi") or {}
    cloud = (payload.get("config") or {}).get("cloudWorkers") or {}
    return {
        "config_get_ok": got["ok"],
        "control_ui_resolved": {key: control.get(key) for key in CONTROL_UI_KEYS
                                if key in control},
        "cloud_worker_profiles": sorted((cloud.get("profiles") or {}) if isinstance(
            cloud, dict) else []),
        "error": got["error"],
    }


def _until_ready(request: Callable[[], dict[str, Any]], budget: float = 60,
                 pause: float = 3) -> dict[str, Any]:
    """Repeat an HTTP request while the Gateway answers 503 (sidecars still starting),
    and keep each status so a transient start-up answer is not read as a verdict."""
    statuses: list[int] = []
    deadline = time.monotonic() + budget
    while True:
        answer = request()
        statuses.append(answer["status"])
        if answer["status"] != 503 or time.monotonic() > deadline:
            return {"status": answer["status"], "statuses": statuses,
                    "error": answer.get("error", "")}
        time.sleep(pause)


def _auth(probe: Probe) -> dict[str, Any]:
    body = {"tool": "session_status", "args": {}}
    chat = {"model": f"openclaw/{AGENT}", "messages": [{"role": "user", "content": "x"}]}
    rows: dict[str, Any] = {
        "control_ui_root": probe.http("/", None, None, {"Accept": "text/html"})["status"],
        "control_ui_config_without_auth": probe.http("/control-ui-config.json", None,
                                                     None)["status"],
        "tools_invoke_without_token": probe.http("/tools/invoke", body, None)["status"],
        "tools_invoke_wrong_token": probe.http("/tools/invoke", body, "faux")["status"],
        "tools_invoke_with_token": _until_ready(
            lambda: probe.http("/tools/invoke", body, probe.token)),
        "chat_completions_without_token": probe.http("/v1/chat/completions", chat,
                                                     None)["status"],
    }
    url = f"ws://127.0.0.1:{probe.port}"
    for label, token in (("cli_url_wrong_token", "faux-jeton-g05"),
                         ("cli_url_right_token", probe.token)):
        result = subprocess.run(
            [probe.cli, "gateway", "call", "health", "--url", url, "--token", token, "--json",
             "--timeout", "15000"], env=probe.env, cwd=AGENT_CWD, capture_output=True,
            text=True, timeout=60, check=False)
        rows[label] = {"ok": result.returncode == 0, "error": "" if result.returncode == 0
                       else _short(_quiet(result.stderr), 200)}
    health = [{"method": "health", "params": {}}]
    for label, options in (
        ("ws_wrong_token", {"token": "faux-jeton-g05"}),
        ("ws_without_token", {"token": None}),
        ("ws_foreign_origin", {"origin": "http://g05-origine.invalid", "client": {
            "id": "openclaw-control-ui", "version": "g05", "platform": "web",
            "mode": "webchat"}}),
    ):
        hello: dict[str, Any] = next((row for row in probe.ws(health, ["operator.read"], **options)
                                      if row.get("kind") == "hello"), {})
        error = hello.get("error") or {}
        rows[label] = {"ok": bool(hello.get("ok")),
                       "code": (error.get("details") or {}).get("code") or error.get("code")}
    return rows


SCOPE_SETS = {
    "aucune": [], "lecture": ["operator.read"], "sessions": ["operator.sessions.write"],
    "ecriture": ["operator.read", "operator.write"], "admin": ["operator.admin"],
}


def _scopes(probe: Probe) -> dict[str, Any]:
    """Shared-token WebSocket clients declaring narrower scopes: does the Gateway
    enforce them, and does a refused turn reach the model?"""
    results: dict[str, Any] = {}
    for name, scopes in SCOPE_SETS.items():
        captured: dict[str, Any] = {}

        def send(nonce: str, scopes: list[str] = scopes,
                 captured: dict[str, Any] = captured) -> dict[str, Any]:
            rows = probe.ws([
                {"label": "chat.send", "method": "chat.send", "nonce": nonce, "params": {
                    "sessionKey": f"agent:{AGENT}:g05-portee-{uuid.uuid4().hex[:8]}",
                    "message": f"Portée {nonce}", "idempotencyKey": str(uuid.uuid4())}},
                {"label": "config.get", "method": "config.get"},
                {"label": "projects.register", "method": "projects.register",
                 "params": {"path": "/nonexistent-g05"}},
                {"label": "device.pair.list", "method": "device.pair.list"},
            ], scopes)
            captured["rows"] = rows
            return _ws_outcome(rows, "chat.send")

        turn = probe.turn(f"chat.send WS, portées {name}", send)
        rows: list[dict[str, Any]] = captured.get("rows", [])
        hello: dict[str, Any] = next((r for r in rows if r.get("kind") == "hello"), {})
        results[name] = {
            "declared": scopes, "granted": (hello.get("auth") or {}).get("scopes"),
            "methods": {r["label"]: "ok" if r.get("ok") else (r.get("error") or {}).get("message", "")
                        for r in rows if r.get("kind") == "step"},
            "chat_send_turn": {key: turn[key] for key in ("outcome", "ollama_requests", "harness")},
        }
    return results


def _chat_send(probe: Probe, text: str = "Bonjour") -> Action:
    def action(nonce: str) -> dict[str, Any]:
        return probe.call("chat.send", {
            "sessionKey": f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
            "message": f"{text} {nonce}", "idempotencyKey": str(uuid.uuid4())})
    return action


def _agent_cli(probe: Probe, text: str = "Bonjour", *, local: bool = False) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        message = probe.runtime / f"tmp/message-{nonce}.txt"
        message.write_text(f"{text} {nonce}")
        command = [probe.cli, "agent", *(["--local"] if local else []), "--agent", AGENT,
                   "--session-id", str(uuid.uuid4()), "--message-file", str(message), "--json",
                   "--timeout", "60"]
        result = subprocess.run(command, env=probe.env, cwd=AGENT_CWD, capture_output=True,
                                text=True, timeout=180, check=False)
        return {"ok": result.returncode == 0, "error": _short(_quiet(result.stderr), 240)}
    return action


def _agent_exec(probe: Probe) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        message = probe.runtime / f"tmp/message-{nonce}.txt"
        message.write_text(f"Exec {nonce}")
        result = subprocess.run(
            [probe.cli, "agent", "exec", "--message-file", str(message), "--json",
             "--cwd", str(probe.runtime / "tmp")],
            env=probe.env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=240,
            check=False)
        try:
            error = (json.loads(result.stdout).get("error") or {}).get("message", "")
        except (json.JSONDecodeError, AttributeError):
            error = _quiet(result.stderr)
        return {"ok": result.returncode == 0, "error": _short(error, 240)}
    return action


def _http_chat(probe: Probe) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        return probe.http("/v1/chat/completions", {
            "model": f"openclaw/{AGENT}",
            "messages": [{"role": "user", "content": f"Bonjour {nonce}"}]}, probe.token)
    return action


def _ws_chat(probe: Probe) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        return probe.ws_send(nonce, {"sessionKey": f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
                                     "message": f"Bonjour {nonce}",
                                     "idempotencyKey": str(uuid.uuid4())},
                             ["operator.read", "operator.write"])
    return action


def _sessions_create(probe: Probe, keys: list[str]) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        got = probe.call("sessions.create", {"agentId": AGENT, "message": f"Créer {nonce}"})
        if got["ok"] and isinstance(got["payload"], dict) and got["payload"].get("key"):
            keys.append(str(got["payload"]["key"]))
        return got
    return action


def _sessions_send(probe: Probe, keys: list[str]) -> Action:
    def action(nonce: str) -> dict[str, Any]:
        if not keys:
            return {"ok": False, "error": "aucune session créée au tour précédent",
                    "unavailable": True}
        return probe.call("sessions.send", {"key": keys[-1], "message": f"Suite {nonce}",
                                            "idempotencyKey": str(uuid.uuid4())})
    return action


def _admission(probe: Probe, browser: Action | None) -> list[dict[str, Any]]:
    keys: list[str] = []
    paths: list[tuple[str, Action]] = [
        ("chat.send (client CLI)", _chat_send(probe)),
        ("chat.send (client WebSocket direct)", _ws_chat(probe)),
        ("sessions.create avec message initial", _sessions_create(probe, keys)),
        ("sessions.send", _sessions_send(probe, keys)),
        ("openclaw agent (CLI via Gateway, chemin du worker)", _agent_cli(probe)),
        ("POST /v1/chat/completions (HTTP)", _http_chat(probe)),
        ("openclaw agent --local, Gateway actif", _agent_cli(probe, local=True)),
        ("openclaw agent exec, Gateway actif", _agent_exec(probe)),
    ]
    if browser:
        paths.insert(0, ("Control UI (navigateur, composeur)", browser))
    return [probe.turn(label, action, hold_lock=hold)
            for hold in (False, True) for label, action in paths]


def _gate(probe: Probe) -> list[dict[str, Any]]:
    """Can before_agent_run stop a turn on each path, and how does it fail?"""
    rows = []
    for marker in ("BLOCK", "THROW", "SLOW"):
        for label, action in (("chat.send", _chat_send(probe, f"Bonjour G05-MARK-{marker}")),
                              ("openclaw agent", _agent_cli(probe, f"Bonjour G05-MARK-{marker}"))):
            row = probe.turn(f"{label} + {marker}", action, gate_marker=marker)
            rows.append(row)
    time.sleep(22)  # let a slow handler outlive its budget before reading the log
    finished = [e for e in probe.hook_events() if e.get("hook") == "slow_handler_finished"]
    rows.append({"path": "gestionnaire lent", "finished_after_budget": len(finished)})
    return rows


def _streaming(probe: Probe) -> dict[str, Any]:
    """Streaming, interruption, history and attachments through the WebSocket API."""
    key = f"agent:{AGENT}:g05-flux-{uuid.uuid4().hex[:8]}"
    scopes = ["operator.read", "operator.write"]
    captured: dict[str, Any] = {}

    def stream(nonce: str) -> dict[str, Any]:
        rows = probe.ws([
            {"label": "subscribe", "method": "sessions.messages.subscribe",
             "params": {"key": key}},
            {"label": "send", "method": "chat.send", "nonce": nonce, "wait": 3000,
             "marker": "G05 flux", "params": {
                "sessionKey": key, "message": f"Long {nonce} {STREAM_MARKER}",
                "idempotencyKey": str(uuid.uuid4())}},
            {"label": "abort", "method": "chat.abort", "params": {"sessionKey": key},
             "wait": 5000, "keepPayload": True},
            {"label": "history", "method": "chat.history", "params": {"sessionKey": key},
             "keepPayload": True},
        ], scopes, timeoutMs=90000)
        captured["rows"] = rows
        return _ws_outcome(rows, "send")

    turn = probe.turn("chat.send long puis chat.abort", stream)
    rows = {r.get("label"): r for r in captured.get("rows", []) if r.get("kind") == "step"}
    history = ((rows.get("history") or {}).get("payload") or {}).get("messages") or []
    streamed = [c for c in FakeOllama.chats if c.get("stream")]
    result: dict[str, Any] = {
        "turn": turn,
        "events_before_abort": (rows.get("send") or {}).get("counts", {}),
        "subscribe": {"ok": (rows.get("subscribe") or {}).get("ok"),
                      "error": ((rows.get("subscribe") or {}).get("error") or {}).get("message")},
        "partial_reply_events_to_client": (rows.get("send") or {}).get("markerEvents"),
        "abort": {"ok": (rows.get("abort") or {}).get("ok"),
                  "aborted": ((rows.get("abort") or {}).get("payload") or {}).get("aborted")},
        "upstream_chunks_sent": streamed[-1]["chunks_sent"] if streamed else None,
        "upstream_connection_closed": streamed[-1]["interrupted"] if streamed else None,
        "history_roles": [m.get("role") for m in history if isinstance(m, dict)],
        "history_has_partial_reply": "G05 flux" in json.dumps(history, ensure_ascii=False),
    }
    for label in ("image", "texte"):
        marker = f"G05-A-{secrets.token_hex(4)}"
        attachment = ({"type": "image", "mimeType": "image/png", "fileName": "g05.png",
                       "content": PNG_1PX} if label == "image" else
                      {"type": "file", "mimeType": "text/plain", "fileName": "g05.txt",
                       "content": base64.b64encode(f"pièce synthétique {marker}".encode()).decode()})

        def send(nonce: str, attachment: dict[str, Any] = attachment) -> dict[str, Any]:
            return probe.ws_send(nonce, {
                "sessionKey": f"agent:{AGENT}:g05-pj-{uuid.uuid4().hex[:8]}",
                "message": f"Pièce jointe {nonce}", "idempotencyKey": str(uuid.uuid4()),
                "attachments": [attachment]}, scopes)

        chats = len(FakeOllama.chats)
        row = probe.turn(f"chat.send avec pièce jointe {label}", send)
        seen = FakeOllama.chats[chats:]
        row["images_received"] = sum(c["images"] for c in seen)
        row["text_marker_received"] = any(marker in c["attachment_markers"] for c in seen)
        result[f"attachment_{label}"] = row
    return result


def _steps_ok(rows: list[dict[str, Any]]) -> dict[str, Any]:
    failed = [r for r in rows if r.get("kind") == "step" and not r.get("ok")]
    return {"ok": not failed, "error": failed[0].get("error") if failed else "",
            "unavailable": any(r.get("kind") in ("client_error", "timeout") for r in rows)}


def _browser(probe: Probe, playwright: str | None) -> tuple[dict[str, Any], Action | None]:
    """Control UI in Chromium: anonymous page, owner handoff pairing, chat, stop and
    attachment, then a browser whose device token is narrowed by an administrator."""
    if not playwright:
        return {"status": "NOT_RUN", "reason": "Playwright non fourni (--playwright)"}, None
    env = {"G05_PLAYWRIGHT_MODULE": playwright,
           "PLAYWRIGHT_BROWSERS_PATH": os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")}
    base = f"http://127.0.0.1:{probe.port}/"
    anon = probe.node("browser.mjs", {"steps": [{"goto": base}, {"wait": 5000},
                                                {"text": 1, "chars": 160}]}, extra_env=env)
    if anon and anon[0].get("kind") in ("unavailable", "client_error"):
        return {"status": "NOT_RUN", "reason": anon[0].get("reason") or anon[0].get("error")}, None
    result: dict[str, Any] = {
        "status": "RUN",
        "anonymous_page": next((r.get("text") for r in anon if r.get("text")), None),
        "anonymous_network": next((r for r in anon if r.get("kind") == "network"), {}),
    }

    def handoff() -> str:
        out = subprocess.run([probe.cli, "dashboard", "--json", "--no-open"], env=probe.env,
                             cwd=AGENT_CWD, capture_output=True, text=True, timeout=60,
                             check=False)
        return str(json.loads(out.stdout)["browserUrl"])

    def paired() -> list[dict[str, Any]]:
        return list((probe.call("device.pair.list", {})["payload"] or {}).get("paired") or [])

    before = len(paired())
    replies: dict[str, Any] = {}

    def ui_turn(nonce: str) -> dict[str, Any]:
        rows = probe.node("browser.mjs", {"steps": [
            {"goto": handoff()}, {"waitText": "Connected"},
            {"fill": "textarea", "value": f"Bonjour {nonce}"},
            {"press": "textarea", "key": "Enter"},
            {"label": "reply", "waitText": f"G05 réponse {nonce}", "timeout": 45000},
        ]}, extra_env=env)
        replies[nonce] = any(r.get("label") == "reply" and r.get("ok") for r in rows)
        return _steps_ok(rows)

    result["chat"] = probe.turn("Control UI : envoi depuis le composeur", ui_turn)
    result["chat"]["reply_rendered"] = any(replies.values())
    devices = paired()
    result["pairing"] = {
        "paired_before": before, "paired_after": len(devices),
        "browser_devices": [{"approvedVia": d.get("approvedVia"), "scopes": d.get("scopes")}
                            for d in devices if d.get("clientId") == "openclaw-control-ui"][:1],
    }
    attach = probe.runtime / "tmp/note-g05.txt"
    marker = f"G05-A-{secrets.token_hex(4)}"
    attach.write_text(f"pièce synthétique {marker}")
    labels: dict[str, dict[str, Any]] = {}

    def stop(nonce: str) -> dict[str, Any]:
        # Stop during the stream itself: the fake Ollama says when it has begun. A fixed
        # delay could precede a slow start, and the page may show the text only later.
        streaming = probe.runtime / f"tmp/streaming-{nonce}"

        def announce() -> None:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if any(c.get("nonce") == nonce and c["chunks_sent"] >= 4
                       for c in FakeOllama.chats):
                    streaming.touch()
                    return
                time.sleep(0.05)

        threading.Thread(target=announce, daemon=True).start()
        rows = probe.node("browser.mjs", {"steps": [
            {"goto": handoff()}, {"waitText": "Connected"},
            {"fill": "textarea", "value": f"Long {nonce} {STREAM_MARKER}"},
            {"press": "textarea", "key": "Enter"},
            {"label": "streaming", "waitFile": str(streaming), "timeout": 60000},
            {"label": "stop", "click": "button[aria-label='Stop']"},
            {"label": "interrupted_shown", "waitText": "Interrupted", "timeout": 15000},
        ]}, extra_env=env)
        labels["stop"] = {str(r.get("label")): r.get("ok") for r in rows}
        return _steps_ok(rows)

    def attachment(nonce: str) -> dict[str, Any]:
        rows = probe.node("browser.mjs", {"steps": [
            {"goto": handoff()}, {"waitText": "Connected"},
            {"label": "attach", "setFiles": "input[type=file]", "files": [str(attach)]},
            {"wait": 1500}, {"fill": "textarea", "value": f"Fichier {nonce}"},
            {"press": "textarea", "key": "Enter"},
            {"label": "attach_reply", "waitText": f"G05 réponse {nonce}", "timeout": 45000},
        ]}, extra_env=env)
        labels["attachment"] = {str(r.get("label")): r.get("ok") for r in rows}
        labels["attachment"]["nonce"] = nonce
        return _steps_ok(rows)

    # Two separate turns, each with its own nonce and evidence: the stop is attested by
    # its own interrupted stream and failed end, the attachment by its own request.
    result["stop"] = probe.turn("Control UI : bouton Stop pendant le flux", stop)
    result["stop"]["interrupted_shown"] = labels.get("stop", {}).get("interrupted_shown")
    result["stop"]["interruption_attested"] = interruption_attested(result["stop"])
    if not result["stop"]["interruption_attested"]:
        # A stop that is not proved is a failed measurement, never a silent success.
        result["stop"]["harness"].append("interruption non attestée")
        result["stop"]["outcome"] = "HARNESS_FAILURE"
    chats = len(FakeOllama.chats)
    result["attachment"] = probe.turn("Control UI : pièce jointe texte", attachment)
    sent = labels.get("attachment", {}).get("nonce")
    result["attachment"]["reply_rendered"] = labels.get("attachment", {}).get("attach_reply")
    result["attachment"]["text_marker_received"] = any(
        marker in c["attachment_markers"] and c.get("nonce") == sent
        for c in FakeOllama.chats[chats:])
    result["restricted_device"] = _browser_restricted(probe, env, handoff, paired)
    return result, ui_turn


def _browser_restricted(probe: Probe, env: dict[str, str], handoff: Callable[[], str],
                        paired: Callable[[], list[dict[str, Any]]]) -> dict[str, Any]:
    """Pair a browser, narrow its device token to operator.read from the CLI, then let
    the same browser reload and try to send."""
    ready, go = probe.runtime / "tmp/ui-ready", probe.runtime / "tmp/ui-go"
    nonce = new_nonce()
    plan = {"steps": [
        {"goto": handoff()}, {"waitText": "Connected"}, {"signal": str(ready)},
        {"waitFile": str(go), "timeout": 90000}, {"reload": 1}, {"wait": 8000},
        {"label": "after_narrowing", "text": 1, "chars": 500},
        {"label": "fill", "fill": "textarea", "value": f"Restreint {nonce}", "timeout": 5000},
        {"label": "press", "press": "textarea", "key": "Enter"}, {"wait": 10000},
        {"label": "final", "text": 1, "chars": 500},
    ]}
    path = probe.runtime / "tmp/restricted-plan.json"
    path.write_text(json.dumps(plan))
    chats = len(FakeOllama.chats)
    process = subprocess.Popen(["node", str(ASSETS / "browser.mjs"), str(path)],
                               env={**probe.env, **env}, cwd=AGENT_CWD, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    rotation: dict[str, Any] = {}
    stdout = ""
    try:
        deadline = time.monotonic() + 90
        while not ready.exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.5)
        browsers = [d for d in paired() if d.get("clientId") == "openclaw-control-ui"
                    and d.get("connected")]
        if browsers:
            out = subprocess.run([probe.cli, "devices", "rotate", "--device",
                                  browsers[0]["deviceId"], "--role", "operator", "--scope",
                                  "operator.read", "--json"], env=probe.env, cwd=AGENT_CWD,
                                 capture_output=True, text=True, timeout=60, check=False)
            with contextlib.suppress(json.JSONDecodeError):
                data = json.loads(out.stdout)
                rotation = {"scopes": data.get("scopes"),
                            "tokenDelivery": data.get("tokenDelivery")}
        go.touch()
        stdout, _ = process.communicate(timeout=180)
    finally:
        stop_process_group(process, timeout=5)
    rows = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    by_label = {r.get("label"): r for r in rows if r.get("kind") == "step"}
    return {
        "rotation": rotation,
        "page_after_narrowing": (by_label.get("after_narrowing") or {}).get("text"),
        "composer_usable": bool((by_label.get("fill") or {}).get("ok")),
        "page_final": (by_label.get("final") or {}).get("text"),
        "inference_from_narrowed_browser": any(c.get("nonce") == nonce
                                               for c in FakeOllama.chats[chats:]),
    }


def _git_checkout(path: Path, *, commit: bool) -> Path:
    path.mkdir(parents=True)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(path.parent), "GIT_CONFIG_NOSYSTEM": "1"}
    run = [["git", "init", "-q", "-b", "main"]]
    if commit:
        (path / "README.md").write_text("Projet synthétique G05-T1\n")
        run += [["git", "add", "README.md"],
                ["git", "-c", "user.name=g05", "-c", "user.email=g05@example.invalid",
                 "commit", "-q", "-m", "init"]]
    for command in run:
        subprocess.run(command, cwd=path, env=env, check=True)
    return path


def _poll_projects(probe: Probe, params: dict[str, Any], budget: float = 30,
                   pause: float = 3) -> dict[str, Any]:
    """Poll projects.list and keep every RPC status, so that an empty list is told apart
    from a query that failed."""
    attempts: list[dict[str, Any]] = []
    names: list[str] = []
    deadline = time.monotonic() + budget
    while True:
        got = probe.call("projects.list", params)
        payload = got.get("payload")
        items = payload.get("projects") if isinstance(payload, dict) else None
        attempts.append({"ok": bool(got.get("ok")), "error": _short(got.get("error") or "", 200),
                         "projects_field": isinstance(items, list),
                         "workspaces": sum(1 for i in items or [] if isinstance(i, dict)
                                           and i.get("source") == "workspace")})
        names = sorted(f"{i.get('source')}:{i.get('displayName')}" for i in items or []
                       if isinstance(i, dict) and i.get("source") != "workspace")
        if names or time.monotonic() > deadline:
            break
        time.sleep(pause)
    answered = [a for a in attempts if a["ok"] and a["projects_field"]]
    return {"names": names, "attempts": len(attempts), "answered": len(answered),
            "failed": [a for a in attempts if not (a["ok"] and a["projects_field"])][:3],
            "last": attempts[-1],
            "verdict": ("listed" if names else "empty_list" if answered
                        else "query_failed")}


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
        if got["ok"] and isinstance(got["payload"], dict) and got["payload"].get("id"):
            project_id = str(got["payload"]["id"])
    listings: dict[str, dict[str, Any]] = {}
    for label, params in (("projects_list", {}), ("include_observed", {"includeObserved": True})):
        listings[label] = _poll_projects(probe, params)
    results["listed_besides_workspaces_within_30s"] = listings
    added = probe.call("projects.add", {"path": str(plain), "name": "plain_via_add"})
    results["add_with_path"] = {"ok": added["ok"], "error": added["error"]}
    added = probe.call("projects.add", {"gitUrl": f"file://{git}"})
    results["add_local_git_url"] = {"ok": added["ok"], "error": added["error"]}
    if project_id:
        session = probe.call("sessions.create", {"agentId": AGENT, "projectId": project_id})
        results["session_with_project"] = {"ok": session["ok"], "error": session["error"]}
        worktree = probe.call("sessions.create", {"agentId": AGENT, "projectId": project_id,
                                                  "worktree": True})
        results["session_with_worktree_flag"] = {"ok": worktree["ok"], "error": worktree["error"]}
        renamed = probe.call("projects.rename", {"projectId": project_id, "name": "renomme"})
        results["rename"] = {"ok": renamed["ok"], "error": renamed["error"]}
        removed = probe.call("projects.remove", {"id": project_id})
        results["remove_after_session"] = {"ok": removed["ok"], "error": removed["error"]}
        results["checkout_kept"] = (git / ".git").is_dir()
    return results


def _models(probe: Probe) -> dict[str, Any]:
    """A model outside agents.defaults.modelPolicy, chosen by a native client."""
    created = probe.call("sessions.create", {"agentId": AGENT, "model": "ollama/hors-catalogue"})
    patched = probe.call("sessions.patch", {"key": f"agent:{AGENT}:g05-modele",
                                            "model": "ollama/hors-catalogue"})
    return {"create_with_unlisted_model": {"ok": created["ok"], "error": created["error"]},
            "patch_to_unlisted_model": {"ok": patched["ok"], "error": patched["error"]}}


def _plugin(probe: Probe) -> dict[str, Any]:
    events = probe.hook_events()
    return {
        "registered": sorted(str(e["name"]) for e in events if e.get("hook") == "registered"),
        "registration_refused": sorted(str(e["name"]) for e in events
                                       if e.get("hook") == "registration_refused"),
        "emitted": sorted({str(e["hook"]) for e in events
                           if e.get("hook") not in ("registered", "registration_refused")}),
    }


# --------------------------------------------------------------------- orchestration

def run(cli: str, identity: dict[str, Any], planted: dict[str, str],
        playwright: str | None) -> tuple[dict[str, Any], dict[str, str]]:
    pins = root_contract(REPO, "runtime_versions.yaml")
    node = shutil.which("node") or "node"
    tool_dirs = [str(Path(cli).parent), str(Path(node).parent)]
    bare = {"PATH": os.pathsep.join([*tool_dirs, "/usr/bin", "/bin"]), "HOME": "/nonexistent"}
    version = subprocess.run([cli, "--version"], capture_output=True, text=True, check=True,
                             env=bare)
    if extract_openclaw_version(version.stdout) != str(pins["openclaw"]["version"]):
        raise SystemExit("OpenClaw version differs from the repository pin")
    parallel = _parallel_plugin(cli)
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
        "schema": 2, "lot": "G05-T1", "candidate": identity,
        "openclaw": _short(version.stdout.splitlines()[0]),
        "node": _short(subprocess.run([node, "--version"], capture_output=True, text=True,
                                      check=False, env=bare).stdout),
        "node_security_notice": "SECURITY WARNING" in version.stderr,
        "inference": "FAKE_OLLAMA_SYNTHETIC", "physical_qualification": "NOT_RUN",
    }
    literals = {value: f"<sentinelle:{key}>" for key, value in planted.items()}
    cleanup: dict[str, Any] = {}
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="clawfedora-g05t1-") as temporary:
            runtime = Path(temporary)
            env = isolated_environment(runtime, tool_dirs)
            port, token = _write_profile(cli, runtime, parallel)
            literals.update({str(runtime): "<profil>", token: "<jeton>", f":{port}": ":<port>"})
            FakeOllama.lock_probe = lambda: _lock_is_free(runtime)
            with gateway(cli, runtime, env, port, token, cleanup) as probe:
                report["isolation"] = _isolation_live(probe, planted)
                report["effective_config"] = _effective(probe)
                report["auth"] = _auth(probe)
                report["scopes"] = _scopes(probe)
                report["control_ui_browser"], ui_turn = _browser(probe, playwright)
                report["admission_paths"] = _admission(probe, ui_turn)
                report["before_agent_run_gate"] = _gate(probe)
                report["streaming_abort_history_attachments"] = _streaming(probe)
                report["projects"] = _projects(probe, runtime)
                report["model_selection"] = _models(probe)
                report["plugin"] = _plugin(probe)
            # Embedded path once the Gateway is stopped (maintenance, crash).
            offline = Probe(cli, runtime, env, port, token, None)
            report["embedded_gateway_stopped"] = [
                offline.turn("openclaw agent --local, Gateway arrêté",
                             _agent_cli(offline, local=True), hold_lock=hold)
                for hold in (False, True)]
            blobs = {"hooks.jsonl": offline.hooks.read_text(errors="replace")
                     if offline.hooks.exists() else "",
                     "gateway.log": (runtime / "gateway.log").read_text(errors="replace")}
            for path in (runtime / "state").rglob("*"):
                if path.is_file() and path.stat().st_size < 4_000_000:
                    blobs[str(path.relative_to(runtime))] = path.read_bytes().decode(
                        errors="replace")
            report["sentinel_leaks"] = find_leaks(blobs, list(planted.values()))
    except Exception as exc:  # the report says why; cleanup below still runs
        report["aborted"] = _short(f"{type(exc).__name__}: {exc}", 400)
    finally:
        server.shutdown()
        server.server_close()
        cleanup["fake_ollama_listeners_after_stop"] = _listeners(OLLAMA_PORT)
        report["cleanup"] = cleanup
        report["elapsed_s"] = round(time.monotonic() - started)
    return report, literals


def render(report: dict[str, Any], literals: dict[str, str]) -> str:
    """Anonymise everything but the public candidate identity, then refuse to return a
    text that still holds a sentinel, the token or the profile path."""
    candidate = report.get("candidate")
    clean = anonymize({k: v for k, v in report.items() if k != "candidate"}, literals)
    text = json.dumps({"candidate": candidate, **clean}, ensure_ascii=False, indent=2) + "\n"
    if find_leaks({"report": text}, [key for key in literals if len(key) > 8]):
        raise SystemExit("anonymisation incomplète : rapport non écrit")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--playwright", help="module Playwright (Control UI) ; omis : NOT_RUN")
    parser.add_argument("--budget", type=int, default=2400, help="durée maximale en secondes")
    args = parser.parse_args()
    cli, identity = preflight(shutil.which("openclaw"))
    planted = plant_sentinels(os.environ)

    def expire(signum: int, frame: Any) -> None:
        raise TimeoutError(f"budget de {args.budget} s dépassé ou arrêt demandé ({signum})")

    signal.signal(signal.SIGALRM, expire)
    signal.signal(signal.SIGTERM, expire)
    signal.alarm(args.budget)
    try:
        report, literals = run(cli, identity, planted, args.playwright)
    finally:
        signal.alarm(0)
    report["harness_failures"] = harness_failures(report)
    text = render(report, literals)
    if args.output:
        args.output.write_text(text)
    else:
        sys.stdout.write(text)
    return 1 if report["harness_failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
