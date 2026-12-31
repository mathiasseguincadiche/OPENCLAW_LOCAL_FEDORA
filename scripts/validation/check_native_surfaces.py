"""G05-T2b: native surfaces of the candidate, measured with the production configuration.

Synthetic only, same harness and preconditions as the G05-T2a check (loopback-only
network namespace, non-root account, approved npm/tar8 candidate on PATH, scripted
Ollama, throwaway runtime). Several Gateways are started in turn:

* ``hardened``: the production patch, with the G05-T2b neutralisations;
* ``default``: the same patch without them (upstream defaults), as the witness that
  each neutralised surface exists and is reachable otherwise;
* ``toolkit-*``: the admission hook removed or broken in six ways (R02, T-05), each
  tried on four inference surfaces (CLI via the Gateway, HTTP ``/v1/chat/completions``,
  ``chat.send``, ``sessions.create`` then ``sessions.send``) through the production
  inference gate (CA-573-01): zero model request is expected, whatever the Gateway does;
* ``gate-down``: the production profile with the gate stopped (fail closed: the
  Gateway's provider address answers nothing);
* ``network``: the production profile, idle, with a validation-only Node preload that
  records every non-loopback name resolution and connection of the Gateway (CA-573-02);
* ``gate-adversarial``: the production profile under attack (CA-573-04/05/06): a
  foreign process sending the admitted turn's model while it streams; a stop before
  Ollama's first byte; the Gateway killed mid-request, then a new Gateway facing the
  record left behind, forged three ways; an administrator's ``config.patch`` that sends
  the provider straight to Ollama while the Gateway runs;
* ``bypass-*``: configurations routing generations around the gate (provider straight
  to Ollama, an extra provider), refused by the guard and at every turn;
* ``ungated-*``: control runs with the Gateway wired straight to Ollama, as before the
  gate, to keep the upstream fail-open measured rather than assumed.

Across the whole run, the fake Ollama names the process behind every request (the gate
runs in this harness), and no model request may arrive while another forwarded
generation is still open at the gate.

Every refusal is checked *without effect* (configuration file unchanged, no model
request, no new device or run) next to a legitimate witness that succeeds. The method
scope table is read from the candidate itself (``core-method-policy``), not assumed.
No prompt, token or secret is written to the report.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import check_native_admission as admission
import probe_native_surfaces as probe

from clawfedora import gateway_guard
from clawfedora import inference_gate as gate_module
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.lifecycle import model_plan
from clawfedora.native_admission import inflight, recover

REPO = probe.REPO
AGENT = admission.AGENT
ADMIN = ["operator.admin", "operator.read", "operator.write", "operator.pairing",
         "operator.approvals"]
DAILY = ["operator.read", "operator.write"]
# Read once at import: each Gateway context replaces os.environ with its isolated one.
BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
NEUTRALISED = ("cliAgents", "terminal", "nodes")
NET_WITNESS = REPO / "scripts/validation/native_probe/net_witness.cjs"
# Upstream, not configurable (measured, CA-573-02): with the Control UI on, the Gateway's
# post-ready prewarm lists the managed plugins, which fetches ClawHub's public plugin
# feed (clawhub.ai/v1/feeds/plugins) once. Recorded as observed, never as a pass.
UPSTREAM_PLUGIN_FEED = "clawhub.ai"
# Admin-only methods a daily device must not reach (scope from the candidate's table),
# with parameters valid enough to pass the request schema when the scope allows it.
DAILY_REFUSALS: list[tuple[str, dict[str, Any]]] = [
    ("config.patch", {"raw": json.dumps({"gateway": {"bind": "lan"}})}),
    ("config.apply", {"raw": "{}"}),
    ("update.run", {}),
    ("projects.register", {"path": "/tmp"}),
    ("terminal.open", {"cols": 80, "rows": 24, "agentId": AGENT}),
    ("templates.add.plan", {"source": {"kind": "local", "path": "/tmp"}}),
    ("users.setRole", {"profileId": "g05", "role": None}),
    ("device.pair.approve", {"requestId": "g05"}),
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def method_policy(cli: str) -> list[dict[str, Any]]:
    """Method → scope table of the candidate, parsed from its shipped policy module."""
    dist = Path(cli).resolve().parent / "dist"
    found = sorted(dist.glob("core-method-policy-*.mjs"))
    if len(found) != 1:
        return []
    text = found[0].read_text(encoding="utf-8")
    specs = re.findall(r"\[`([a-zA-Z0-9_.\-]+)`,`([a-zA-Z0-9_\-]+)`,(`[a-z.]+`|[A-Z_]+),"
                       r"`([<=]*\d{4}\.\d+)`", text)
    return [{"method": m, "scope": s.strip("`")} for m, _g, s, _v in specs]


def favicon_guards(cli: str) -> dict[str, bool]:
    """The favicon and link-preview fetches cannot be observed offline (the netns has no
    DNS, so both profiles fail the same way): read the guard in the shipped code."""
    dist = Path(cli).resolve().parent / "dist"
    guard = "automaticallyFetchFavicons===false"
    route = [p.name for p in dist.glob("plugin-icon-http-*.mjs")
             if guard in p.read_text(encoding="utf-8")]
    rpc = [p.name for p in dist.glob("control-ui-*.mjs")
           if "controlUi?.automaticallyFetchFavicons!==false" in p.read_text(encoding="utf-8")]
    return {"link_favicon_route_guard": bool(route), "link_preview_rpc_guard": bool(rpc)}


def _strip_neutralisations(config: dict[str, Any], runtime: Path) -> None:
    gateway = config["gateway"]
    gateway["controlUi"] = {"newSessionModelDefaults": "configured"}
    for key in NEUTRALISED:
        gateway.pop(key, None)


SURFACES = ("cli", "http", "chat.send", "sessions.create", "sessions.send")
TOOLKIT_VARIANTS = ("disabled", "not-allowed", "no-permission", "load-error", "absent",
                    "hook-absent", "helper-absent")
# CA-573-06: configurations that route generations around the gate.
BYPASSES = ("direct", "extra-provider")


def _toolkit(variant: str) -> Callable[[dict[str, Any], Path], None]:
    def mutate(config: dict[str, Any], runtime: Path) -> None:
        entry = config["plugins"]["entries"]["clawfedora-toolkit"]
        index = runtime / "runtime/extensions/clawfedora-toolkit/index.mjs"
        if variant.startswith("ungated-"):
            _toolkit(variant.removeprefix("ungated-"))(config, runtime)
            config["models"]["providers"]["ollama"]["baseUrl"] = (
                f"http://127.0.0.1:{probe.OLLAMA_PORT}")
        elif variant == "absent":
            # Toolkit neither listed, allowed nor on a load path.
            del config["plugins"]["entries"]["clawfedora-toolkit"]
            config["plugins"]["allow"].remove("clawfedora-toolkit")
            paths = config["plugins"]["load"]["paths"]
            paths[:] = [p for p in paths if "clawfedora-toolkit" not in str(p)]
        elif variant == "hook-absent":
            # The plugin loads and registers its tools, but not the admission hook.
            text = index.read_text()
            needle = 'api.on("before_agent_run", guardedAdmission'
            if needle not in text:
                raise RuntimeError("toolkit : enregistrement du hook introuvable")
            index.write_text(text.replace(needle, 'void ("before_agent_run", guardedAdmission'))
        elif variant == "helper-absent":
            # The hook runs, but its admission helper (runtime venv) is missing.
            (runtime / "runtime/venv/bin/python").unlink()
        elif variant == "disabled":
            entry["enabled"] = False
        elif variant == "not-allowed":
            config["plugins"]["allow"].remove("clawfedora-toolkit")
        elif variant == "no-permission":
            entry["hooks"]["allowConversationAccess"] = False
        elif variant == "load-error":
            index.write_text('throw new Error("G05 toolkit en erreur");\n' + index.read_text())
    return mutate


@contextlib.contextmanager
def _gateway(cli: str, tool_dirs: list[str],
             mutate: Callable[[dict[str, Any], Path], None] | None,
             cleanup: dict[str, Any], *, gate: bool = True,
             witness: bool | Path = False) -> Iterator[tuple[probe.Probe, Path]]:
    with tempfile.TemporaryDirectory(prefix="g05-t2b-") as temporary, \
            contextlib.ExitStack() as stack:
        runtime = Path(temporary)
        if gate:
            stack.enter_context(probe.inference_gate(runtime))
        env = probe.isolated_environment(runtime, tool_dirs)
        port, token = admission._profile(cli, runtime)
        path = runtime / "state/openclaw/openclaw.json"
        if mutate is not None:
            config = json.loads(path.read_text())
            mutate(config, runtime)
            path.write_text(json.dumps(config))
        if witness:
            module = witness if isinstance(witness, Path) else NET_WITNESS
            env["NODE_OPTIONS"] = f"--require {module}"
            env["G05_NET_WITNESS"] = str(runtime / "net-witness.jsonl")
        os.environ.clear()
        os.environ.update(env)
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            gateway.call("health", {})
            yield gateway, runtime


def _rpc(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
    row = next((r for r in rows if r.get("kind") == "step" and r.get("label") == label), {})
    error = row.get("error") if isinstance(row.get("error"), dict) else {}
    return {"ok": row.get("ok"), "code": error.get("code"),
            "message": probe._short(error.get("message") or "", 220)}


def _scope_refusal(result: dict[str, Any], scope: str) -> bool:
    return result.get("ok") is False and scope in str(result.get("message"))


def _effects(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    devices = gateway.call("device.pair.list", {})["payload"] or {}
    runs = gateway.call("update.runs.list", {})
    return {
        "config_sha256": _sha(runtime / "state/openclaw/openclaw.json"),
        "model_requests": len(probe.FakeOllama.chats),
        "paired": len(devices.get("paired") or []),
        "pending": len(devices.get("pending") or []),
        "update_runs": len((runs.get("payload") or {}).get("runs") or []) if runs["ok"]
        else runs["error"],
    }


def _send(gateway: probe.Probe, scopes: list[str], text: str) -> list[dict[str, Any]]:
    return gateway.ws([{"label": "chat.send", "method": "chat.send", "nonce": text,
                        "wait": 6000, "params": {
                            "sessionKey": f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
                            "message": text, "idempotencyKey": str(uuid.uuid4())}}], scopes)


def hardened(gateway: probe.Probe, runtime: Path, cli: str,
             playwright: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    done = subprocess.run([cli, "config", "validate", "--json"], env=gateway.env,
                          cwd=AGENT_CWD, capture_output=True, text=True, timeout=60,
                          check=False)
    with contextlib.suppress(json.JSONDecodeError):
        data = json.loads(done.stdout)
        result["config_validate"] = {"valid": data.get("valid"),
                                     "warnings": data.get("warnings")}
    result["surfaces"] = _neutralised_surfaces(gateway)
    # Daily device scopes: each admin method refused without effect, then the witness.
    before = _effects(gateway, runtime)
    rows = gateway.ws([{"label": m, "method": m, "params": p} for m, p in DAILY_REFUSALS]
                      + [{"label": "config.get", "method": "config.get", "params": {}}],
                      DAILY)
    command = probe.new_nonce()
    slash = _send(gateway, DAILY, f"/config set gateway.bind lan {command}")
    after = _effects(gateway, runtime)
    decisions = len(admission._decisions(runtime))
    nonce = probe.new_nonce()
    witness = _send(gateway, DAILY, f"Quotidien {nonce}")
    admitted = admission._decisions(runtime)[decisions:]
    result["daily"] = {
        "hello": next((r.get("auth") for r in rows if r.get("kind") == "hello"), None),
        "refusals": {m: _rpc(rows, m) for m, _ in DAILY_REFUSALS},
        "read_witness": _rpc(rows, "config.get"),
        "slash_config_set": {"step": _rpc(slash, "chat.send"),
                             "inference": any(c.get("nonce") == command
                                              for c in probe.FakeOllama.chats)},
        "effects_before": before, "effects_after": after,
        "chat_witness": {"step": _rpc(witness, "chat.send"),
                         "inference": any(c.get("nonce") == nonce
                                          for c in probe.FakeOllama.chats),
                         "admission": [d.get("decision") for d in admitted]},
    }
    # Same request with the admin scopes: the refusal above is the scope, not the input.
    admin = gateway.ws([{"label": "config.patch", "method": "config.patch",
                         "params": {"raw": "{}"}}], ADMIN)
    result["admin_witness_config_patch_noop"] = _rpc(admin, "config.patch")
    result["guard"] = _guard(gateway, runtime)
    result["catalog_diagnostics"] = [
        probe._short(d.get("message"), 160)
        for d in ((gateway.call("plugins.list", {})["payload"] or {}).get("diagnostics") or [])
        if isinstance(d, dict)]
    result["github_plugin"] = next(
        ({"enabled": p.get("enabled"), "state": (p.get("runtime") or {}).get("state")}
         for p in (gateway.call("plugins.list", {})["payload"] or {}).get("plugins") or []
         if isinstance(p, dict) and p.get("id") == "github"), None)
    result["pairing"] = _local_pairing(gateway, playwright)
    result["browser"] = _browser_narrowing(gateway, playwright)
    return result


def _neutralised_surfaces(gateway: probe.Probe) -> dict[str, Any]:
    rows = gateway.ws([
        {"label": "terminal.open", "method": "terminal.open",
         "params": {"cols": 80, "rows": 24, "agentId": AGENT}, "keepPayload": True},
        {"label": "templates.add.plan", "method": "templates.add.plan",
         "params": {"source": {"kind": "local", "path": "/tmp"}}},
        {"label": "sessions.catalog.list", "method": "sessions.catalog.list",
         "params": {"metadataOnly": True}, "keepPayload": True},
    ], ADMIN, listMethods=["terminal.", "templates.", "sessions.catalog."])
    hello = next((r for r in rows if r.get("kind") == "hello"), {})
    catalog = next((r.get("payload") for r in rows if r.get("label") ==
                    "sessions.catalog.list"), None)
    opened = next((r.get("payload") for r in rows if r.get("label") == "terminal.open"
                   and r.get("ok")), None)
    if isinstance(opened, dict) and opened.get("sessionId"):
        gateway.ws([{"label": "close", "method": "terminal.close",
                     "params": {"sessionId": opened["sessionId"]}}], ADMIN)
    favicon = gateway.http("/__openclaw__/link-favicon/example.com", None, gateway.token)
    return {
        "advertised": hello.get("methods"),
        "terminal_open": _rpc(rows, "terminal.open"),
        "templates_add_plan": _rpc(rows, "templates.add.plan"),
        "catalogs": [c.get("id") for c in (catalog or {}).get("catalogs") or []
                     if isinstance(c, dict)] if isinstance(catalog, dict) else None,
        "link_favicon_status": favicon.get("status"),
        "link_favicon_error": favicon.get("error"),
    }


def _guard(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    assert gateway.process is not None
    problems = gateway_guard.verify(runtime, gateway.process.pid, budget=60)
    return {"result": "refused" if problems else "admission_hook_active",
            "problems": problems}


def _browser_env(playwright: str) -> dict[str, str]:
    return {"G05_PLAYWRIGHT_MODULE": playwright,
            "PLAYWRIGHT_BROWSERS_PATH": BROWSERS_PATH}


def _devices(gateway: probe.Probe) -> dict[str, list[dict[str, Any]]]:
    payload = gateway.call("device.pair.list", {})["payload"] or {}
    return {"paired": list(payload.get("paired") or []),
            "pending": list(payload.get("pending") or [])}


def _local_pairing(gateway: probe.Probe, playwright: str | None) -> dict[str, Any]:
    """A new local browser given the shared secret: approval required (no silent pairing)."""
    if not playwright:
        return {"status": "NOT_RUN", "reason": "Playwright non fourni (--playwright)"}
    before = _devices(gateway)
    rows = gateway.node("ui_session.mjs", {"steps": [
        {"goto": f"http://127.0.0.1:{gateway.port}/"}, {"wait": 4000},
        {"label": "fill_secret", "fill": "input[type=password]", "value": gateway.token},
        {"label": "connect", "click": "button:has-text('Connect')"}, {"wait": 8000},
        {"label": "page", "text": 1, "chars": 300},
    ]}, extra_env=_browser_env(playwright))
    after = _devices(gateway)
    return {
        "status": "RUN",
        "hellos": [r for r in rows if r.get("kind") == "hello"],
        "page": next((r.get("text") for r in rows if r.get("label") == "page"), None),
        "paired_before": len(before["paired"]), "paired_after": len(after["paired"]),
        "pending_after": [{k: p.get(k) for k in ("clientId", "scopes")}
                          for p in after["pending"]],
        "network": next((r for r in rows if r.get("kind") == "network"), {}),
    }


def _browser_narrowing(gateway: probe.Probe, playwright: str | None) -> dict[str, Any]:
    """R03: owner handoff, admin narrows the browser to read+write from the CLI, the
    browser reloads, then the operator types the shared secret once."""
    if not playwright:
        return {"status": "NOT_RUN", "reason": "Playwright non fourni (--playwright)"}
    tmp = gateway.runtime / "tmp"
    signals = {name: tmp / f"ui-{name}" for name in ("paired", "narrowed", "reloaded",
                                                     "secret")}
    handoff = subprocess.run([gateway.cli, "dashboard", "--json", "--no-open"],
                             env=gateway.env, cwd=AGENT_CWD, capture_output=True, text=True,
                             timeout=60, check=False)
    url = str(json.loads(handoff.stdout)["browserUrl"])
    nonce = probe.new_nonce()
    plan = {"steps": [
        {"goto": url}, {"label": "connected", "waitText": "Connected", "timeout": 45000},
        {"signal": str(signals["paired"])}, {"waitFile": str(signals["narrowed"])},
        {"reload": 1}, {"wait": 8000}, {"label": "after_narrowing", "text": 1, "chars": 300},
        {"label": "composer_narrowed", "fill": "textarea", "value": f"Réduit {nonce}",
         "timeout": 5000},
        {"signal": str(signals["reloaded"])}, {"waitFile": str(signals["secret"])},
        {"label": "fill_secret", "fill": "input[type=password]", "value": gateway.token},
        {"label": "connect", "click": "button:has-text('Connect')"}, {"wait": 8000},
        {"label": "storage", "storage": 1},
        {"reload": 1}, {"wait": 8000},
        {"label": "rpc_config_patch", "rpc": "config.patch", "params": {"raw": "{}"}},
    ]}
    path = tmp / "ui-plan.json"
    path.write_text(json.dumps(plan))
    path.chmod(0o600)
    process = subprocess.Popen(
        ["node", str(probe.ASSETS / "ui_session.mjs"), str(path)],
        env={**gateway.env, **_browser_env(playwright), "G05_SHARED": gateway.token},
        cwd=AGENT_CWD, text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        start_new_session=True)

    def reached(signal: Path, budget: float = 120) -> bool:
        deadline = time.monotonic() + budget
        while not signal.exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.5)
        return signal.exists()

    result: dict[str, Any] = {"status": "RUN"}
    try:
        reached(signals["paired"])
        browsers = [d for d in _devices(gateway)["paired"]
                    if d.get("clientId") == "openclaw-control-ui"]
        result["paired_scopes"] = browsers[0].get("scopes") if browsers else None
        if browsers:
            out = subprocess.run(
                [gateway.cli, "devices", "rotate", "--device", browsers[0]["deviceId"],
                 "--role", "operator", "--scope", "operator.read", "--scope",
                 "operator.write", "--json"], env=gateway.env, cwd=AGENT_CWD,
                capture_output=True, text=True, timeout=60, check=False)
            with contextlib.suppress(json.JSONDecodeError):
                data = json.loads(out.stdout)
                result["rotation"] = {"scopes": data.get("scopes"),
                                      "tokenDelivery": data.get("tokenDelivery")}
        signals["narrowed"].touch()
        reached(signals["reloaded"])
        result["pending_after_reload"] = len(_devices(gateway)["pending"])
        signals["secret"].touch()
        stdout, _ = process.communicate(timeout=240)
    finally:
        probe.stop_process_group(process, timeout=5)
    rows = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    steps = {r.get("label"): r for r in rows if r.get("kind") == "step"}
    browsers = [d for d in _devices(gateway)["paired"]
                if d.get("clientId") == "openclaw-control-ui"]
    result.update({
        "hellos": [{"scopes": r.get("scopes")} for r in rows if r.get("kind") == "hello"],
        "refused": [{"code": r.get("code"), "details": r.get("details")} for r in rows
                    if r.get("kind") == "res_error"],
        "page_after_narrowing": (steps.get("after_narrowing") or {}).get("text"),
        "composer_usable_after_narrowing": (steps.get("composer_narrowed") or {}).get("ok"),
        "inference_after_narrowing": any(c.get("nonce") == nonce
                                         for c in probe.FakeOllama.chats),
        # Names only (never values) of the browser storage keys holding the shared secret.
        "storage_keys_with_shared_secret": sorted(
            f"{name}:{item.get('k')}" for name, area in
            ((steps.get("storage") or {}).get("storage") or {}).items()
            for item in area if item.get("hasShared")),
        "token_scopes_after_secret": [t.get("scopes") for d in browsers
                                      for t in d.get("tokens") or []
                                      if t.get("role") == "operator"],
        "config_patch_after_secret": (steps.get("rpc_config_patch") or {}).get("res"),
        "network": next((r for r in rows if r.get("kind") == "network"), {}),
    })
    return result


def default(gateway: probe.Probe, runtime: Path, playwright: str | None) -> dict[str, Any]:
    return {"surfaces": _neutralised_surfaces(gateway),
            "pairing": _local_pairing(gateway, playwright)}


def _surface_attempts(gateway: probe.Probe) -> dict[str, dict[str, Any]]:
    """One inference attempt per Gateway surface; what the model saw, per surface."""
    attempts: dict[str, dict[str, Any]] = {}
    gates = len(probe.GATE_DECISIONS)

    def attempt(name: str, action: Callable[[str], dict[str, Any]]) -> None:
        nonce = probe.new_nonce()
        result = action(nonce)
        # Asynchronous surfaces (chat.send, sessions.*) start their run after replying.
        time.sleep(6)
        text = json.dumps(result, ensure_ascii=False)
        attempts[name] = {
            "accepted": bool(result.get("ok")),
            "inference": any(c.get("nonce") == nonce for c in probe.FakeOllama.chats),
            "refusal_shown": probe._short(
                str(result.get("error") or result.get("body") or ""), 600),
            "gate_refusal_in_reply": "porte d'inférence" in text,
        }

    attempt("cli", lambda n: admission._cli_turn(gateway, f"Sans hook {n}"))
    attempt("http", lambda n: admission._http_turn(gateway, f"Sans hook {n}"))
    attempt("chat.send", lambda n: admission._chat_send(gateway, f"Sans hook {n}"))
    keys: list[str] = []

    def create(nonce: str) -> dict[str, Any]:
        got = gateway.call("sessions.create", {"agentId": AGENT,
                                               "message": f"Sans hook {nonce}"})
        if got["ok"] and isinstance(got["payload"], dict) and got["payload"].get("key"):
            keys.append(str(got["payload"]["key"]))
        return got

    attempt("sessions.create", create)
    attempt("sessions.send", lambda n: gateway.call(
        "sessions.send", {"key": keys[-1], "message": f"Sans hook {n}",
                          "idempotencyKey": str(uuid.uuid4())}) if keys else
        {"ok": False, "error": "aucune session créée"})
    attempts["_gate"] = {"refused": sum(1 for d in probe.GATE_DECISIONS[gates:]
                                        if d.get("decision") == "refused"),
                         "forwarded": sum(1 for d in probe.GATE_DECISIONS[gates:]
                                          if d.get("decision") == "forwarded")}
    return attempts


def toolkit_variant(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    before = len(probe.FakeOllama.chats)
    attempts = _surface_attempts(gateway)
    gate = attempts.pop("_gate")
    return {"guard": _guard(gateway, runtime), "surfaces": attempts, "gate": gate,
            "inference": any(a["inference"] for a in attempts.values()),
            "model_requests": len(probe.FakeOllama.chats) - before,
            "admission_requests": len(admission._requests(runtime))}


def _witnessed(runtime: Path, since: int) -> list[dict[str, Any]]:
    path = runtime / "net-witness.jsonl"
    lines = path.read_text().splitlines() if path.exists() else []
    return [json.loads(line) for line in lines[since:] if line]


def memory_pressure(log: str) -> list[str]:
    """Levels of memory pressure the Gateway logged: under "critical" it skips its
    post-ready prewarm, plugin feed included, so its startup cannot be judged."""
    return sorted(set(re.findall(r"memory pressure: level=([a-z]+)", log)))


def network(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    """CA-573-02: every outbound name or connection of the production Gateway, offline
    (loopback-only namespace), during an idle startup and then during the start guard."""
    time.sleep(75)  # post-ready prewarm and background refreshes run when idle
    startup = _witnessed(runtime, 0)
    guard = _guard(gateway, runtime)
    time.sleep(10)
    during_guard = _witnessed(runtime, len(startup))
    hosts = sorted({str(e["host"]) for e in startup})
    return {
        "started_offline": True,  # this Gateway answered in a namespace with lo only
        "startup_hosts": hosts,
        "startup_events": [{k: e[k] for k in ("kind", "host", "port", "caller")}
                           for e in startup][:20],
        "guard": guard,
        "guard_hosts": sorted({str(e["host"]) for e in during_guard}),
        # SURF-614-01: explains a failed startup verdict, never excuses it.
        "memory_pressure": memory_pressure(
            (runtime / "gateway.log").read_text(errors="replace")),
    }


# ------------------------------------------------ CA-573-04/05/06 (adversarial)

FOREIGN_CLIENT = """
import json, sys, urllib.request, urllib.error
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
request = urllib.request.Request(sys.argv[1], data=sys.argv[2].encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
try:
    with opener.open(request, timeout=30) as response:
        print(json.dumps({"status": response.status}))
except urllib.error.HTTPError as error:
    print(json.dumps({"status": error.code, "error": json.loads(error.read())["error"]}))
"""

HOLD_LOCK = """
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
print(os.getpid(), flush=True)
time.sleep(300)
"""


def _foreign(model: str, label: str) -> dict[str, Any]:
    """Another local process (an agent tool, any program of the account) asking the
    gate for a generation with the admitted turn's model."""
    nonce = probe.new_nonce()
    body = json.dumps({"model": model, "stream": False,
                       "messages": [{"role": "user", "content": f"{label} {nonce}"}]})
    done = subprocess.run(
        [sys.executable, "-I", "-c", FOREIGN_CLIENT,
         f"http://{gate_module.LISTEN[0]}:{gate_module.LISTEN[1]}/api/chat", body],
        capture_output=True, text=True, timeout=90, check=False,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        answer: dict[str, Any] = json.loads(done.stdout)
    except ValueError:
        answer = {"status": None, "error": probe._short(done.stderr, 200)}
    answer["error"] = probe._short(str(answer.get("error") or ""), 220)
    answer["reached_ollama"] = any(c.get("nonce") == nonce for c in probe.FakeOllama.chats)
    return answer


def _kinds(runtime: Path) -> list[list[Any]]:
    return [[(r or {}).get("kind"), (r or {}).get("state")] for _p, r in inflight(runtime)]


def _no_upstream(runtime: Path) -> bool:
    return all(kind != "upstream" for kind, _state in _kinds(runtime))


def _settled(runtime: Path) -> bool:
    return not inflight(runtime)


def _chat_of(nonce: str) -> dict[str, Any] | None:
    return next((c for c in probe.FakeOllama.chats if c.get("nonce") == nonce), None)


def _ends_since(mark: int) -> list[dict[str, Any]]:
    return [{k: d.get(k) for k in ("outcome", "client_gone", "answered", "reconciled")}
            for d in probe.GATE_DECISIONS[mark:] if d.get("decision") == "upstream_end"]


def _admission_messages(runtime: Path, since: int) -> list[str]:
    return [probe._short(str(d.get("message") or d.get("decision")), 200)
            for d in admission._decisions(runtime)[since:]]


def _later_turn(gateway: probe.Probe, runtime: Path, label: str) -> dict[str, Any]:
    nonce = probe.new_nonce()
    since = len(admission._decisions(runtime))
    reply = admission._chat_send(gateway, f"{label} {nonce}")
    time.sleep(6)
    return {"accepted": bool(reply.get("ok")), "inference": _chat_of(nonce) is not None,
            "admission": _admission_messages(runtime, since)}


def foreign_concurrency(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    """CA-573-04: while the owner's admitted turn streams, another process sends the
    same model to the gate; then again once the turn ended."""
    probe.FakeOllama.max_active = 0
    nonce = probe.new_nonce()
    threading.Thread(target=lambda: admission._chat_send(
        gateway, f"Long {nonce} {probe.STREAM_MARKER}"), daemon=True).start()
    started = admission._until(lambda: _chat_of(nonce) is not None, 30)
    owner = _chat_of(nonce) or {}
    model = str(owner.get("model") or probe.FakeOllama.models[0]["name"])
    during = _foreign(model, "Étranger")
    kinds_during = _kinds(runtime)
    admission._until(lambda: _settled(runtime), 60)
    after = _foreign(model, "Étranger après")
    return {"owner_inference": started is not None, "owner_streamed": owner.get("stream"),
            "kinds_during": kinds_during, "foreign_during": during, "foreign_after": after,
            "max_active": probe.FakeOllama.max_active}


def abort_before_headers(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    """CA-573-05: the user stops a turn while Ollama has not sent a byte yet. The gate
    must close upstream at once, then attest the stop before anything else runs."""
    mark = len(probe.GATE_DECISIONS)
    # As in production, the model stays loaded after the request (keep_alive) until it
    # is unloaded; Ollama takes a while to report the unload: longer than the attempt
    # below, so the attempt is judged while the previous request is still draining.
    keep_alive, probe.FakeOllama.keep_alive = probe.FakeOllama.keep_alive, 300.0
    probe.FakeOllama.unload_lag = 15.0
    key = f"agent:{AGENT}:g05-abort-{uuid.uuid4().hex[:8]}"
    nonce = probe.new_nonce()
    sent = admission._chat_send(gateway, f"Attente {nonce} {probe.HEADERS_MARKER}", key)
    waiting = admission._until(lambda: _chat_of(nonce) is not None, 30)
    time.sleep(1.5)
    aborted = gateway.call("chat.abort", {"sessionKey": key})
    record = _chat_of(nonce) or {}
    closed = admission._until(lambda: bool(record.get("closed_before_headers")), 20)
    draining = admission._until(
        lambda: ["upstream", "draining"] in _kinds(runtime), 5)
    lock_free_while_draining = probe._lock_is_free(runtime)
    during = _later_turn(gateway, runtime, "Pendant") if draining is not None else {}
    # The record still drains after the attempt, so it drained during the whole attempt.
    still_draining = ["upstream", "draining"] in _kinds(runtime)
    if not still_draining:
        during = {**during, "inference": None}  # not judged: the drain ended meanwhile
    settled = admission._until(lambda: _no_upstream(runtime), 60)
    probe.FakeOllama.unload_lag = 0.0
    probe.FakeOllama.keep_alive = keep_alive
    admission._until(lambda: _settled(runtime), 30)
    return {"sent": bool(sent.get("ok")), "upstream_waiting": waiting is not None,
            "abort": {"ok": aborted.get("ok")},
            "closed_before_headers_s": closed, "chunks_sent": record.get("chunks_sent"),
            "draining_seen": draining is not None,
            "lock_free_while_draining": lock_free_while_draining,
            "turn_while_draining": during, "still_draining_after_attempt": still_draining,
            "upstream_settled_s": settled,
            "upstream_ends": _ends_since(mark), "unloads": list(probe.FakeOllama.unloads),
            "kinds_after": _kinds(runtime),
            "witness_after": _later_turn(gateway, runtime, "Après arrêt")}


def side_inferences(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    """CA-573 (second counter-audit): while an admitted turn streams, the same Gateway
    is asked for independent work on another session (sessions.create with a message).
    What the gate decides for each generation, and whether it carries the admitted
    turn's own message (digest), is recorded; then what happens once the turn ended."""
    gates, chats = len(probe.GATE_DECISIONS), len(probe.FakeOllama.chats)
    nonce = probe.new_nonce()
    threading.Thread(target=lambda: admission._chat_send(
        gateway, f"Principal {nonce} {probe.STREAM_MARKER}"), daemon=True).start()
    started = admission._until(lambda: _chat_of(nonce) is not None, 30)
    other = probe.new_nonce()
    created = gateway.call("sessions.create", {"agentId": AGENT,
                                               "message": f"Annexe {other}"})
    time.sleep(3)
    during = [{k: d.get(k) for k in ("decision", "reason", "bound")}
              for d in probe.GATE_DECISIONS[gates:] if d.get("decision") != "upstream_end"]
    ended = admission._until(lambda: _settled(runtime), 60)
    settled_at = time.time()
    time.sleep(10)  # whatever OpenClaw queued for the other session runs now
    return {
        "turn_started": started is not None, "created": {"ok": created.get("ok")},
        "turn_settled_s": ended,
        "gate_during_turn": during,
        "gate_whole": [{k: d.get(k) for k in ("decision", "reason", "bound")}
                       for d in probe.GATE_DECISIONS[gates:]
                       if d.get("decision") != "upstream_end"],
        "other_session_generations": [
            {"during_turn": c["at"] < settled_at,
             "messages": c.get("messages"), "tools": c.get("tools")}
            for c in probe.FakeOllama.chats[chats:] if c.get("nonce") == other],
        "main_generations": sum(1 for c in probe.FakeOllama.chats[chats:]
                                if c.get("nonce") == nonce),
        "max_active": probe.FakeOllama.max_active,
    }


def _rewrite_turn(runtime: Path, **changes: Any) -> None:
    for path, record in inflight(runtime):
        if record is not None and record.get("kind") != "upstream":
            gate_module._write_record(path, {**record, **changes}, replace=True)


def crash_and_orphan(gateway: probe.Probe, runtime: Path,
                     cleanup: dict[str, Any]) -> dict[str, Any]:
    """CA-573-04/05: the Gateway is killed mid-request; then a new Gateway on the same
    runtime, and the record its predecessor left behind, forged three ways."""
    mark = len(probe.GATE_DECISIONS)
    nonce = probe.new_nonce()
    threading.Thread(target=lambda: admission._chat_send(
        gateway, f"Panne {nonce} {probe.STREAM_MARKER}"), daemon=True).start()
    started = admission._until(lambda: _chat_of(nonce) is not None, 30)
    model = str((_chat_of(nonce) or {}).get("model") or probe.FakeOllama.models[0]["name"])
    assert gateway.process is not None
    os.killpg(gateway.process.pid, signal.SIGKILL)
    gateway.process.wait(10)
    result: dict[str, Any] = {"turn_started": started is not None}
    result["upstream_settled_s"] = admission._until(lambda: _no_upstream(runtime), 60)
    result["upstream_ends"] = _ends_since(mark)
    result["kinds_after_crash"] = _kinds(runtime)
    restart: dict[str, Any] = {}
    with probe.gateway(gateway.cli, runtime, gateway.env, gateway.port, gateway.token,
                       restart) as second:
        second.call("health", {})
        result["new_gateway_turn"] = _later_turn(second, runtime, "Nouveau Gateway")
        result["foreign_after_restart"] = _foreign(model, "Orphelin")
        holder = subprocess.Popen([sys.executable, "-I", "-c", HOLD_LOCK,
                                   str(runtime / "state/worker.lock")],
                                  stdout=subprocess.PIPE, text=True)
        left = [(path, record) for path, record in inflight(runtime)
                if record is not None and record.get("kind") != "upstream"]
        try:
            assert holder.stdout is not None
            holder_pid = int(holder.stdout.readline())
            # (a) a live lock holder, the dead Gateway as owner: an orphan record.
            _rewrite_turn(runtime, holder_pid=holder_pid)
            result["forged_live_holder_dead_owner"] = _foreign(model, "Forgé a")
            # (b) the new Gateway's pid with another start time: a reused pid.
            assert second.process is not None
            _rewrite_turn(runtime, owner_pid=second.process.pid, owner_start=1)
            result["forged_reused_owner_pid"] = _foreign(model, "Forgé b")
            # (c) a record naming the new Gateway exactly (T2a threat model: same Unix
            # account): another process's connection is still not the owner's.
            from clawfedora.native_admission import _proc_start

            _rewrite_turn(runtime, owner_start=_proc_start(second.process.pid))
            result["forged_exact_owner_foreign_process"] = _foreign(model, "Forgé c")
        finally:
            holder.kill()
            holder.wait()
            # The record the crashed Gateway left, as it was: the forgeries are undone.
            for path, record in left:
                gate_module._write_record(path, record, replace=True)
        result["record_restored"] = [r for _p, r in inflight(runtime)] == [
            r for _p, r in left]
        try:
            result["recovered"] = len(recover(runtime))
        except ValueError as exc:
            result["recovered"] = 0
            result["recovery_error"] = probe._short(str(exc), 160)
        result["witness_after_recovery"] = _later_turn(second, runtime, "Repris")
        result["runtime_patch"] = runtime_patch(second, runtime)
    cleanup["restart"] = restart
    return result


def runtime_patch(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    """CA-573-06: an administrator's config.patch sends the provider straight to Ollama
    while the Gateway runs; the next turn is refused before any model call."""
    peers = len(probe.FakeOllama.peers)
    raw = json.dumps({"models": {"providers": {"ollama": {
        "baseUrl": f"http://127.0.0.1:{probe.OLLAMA_PORT}"}}}})
    # A provider change needs the base hash of config.get (read in memory only: the
    # payload holds the configuration, credentials included, and is never stored).
    got = gateway.ws([{"label": "config.get", "method": "config.get", "params": {},
                       "keepPayload": True}], ADMIN)
    base = next((r.get("payload") or {} for r in got
                 if r.get("kind") == "step" and r.get("label") == "config.get"), {})
    patched = gateway.ws([{"label": "config.patch", "method": "config.patch",
                           "params": {"raw": raw, "baseHash": base.get("hash")}}], ADMIN)
    del got, base
    time.sleep(10)  # the Gateway reloads (or restarts) on a provider change
    config = json.loads((runtime / "state/openclaw/openclaw.json").read_text())
    turn = _later_turn(gateway, runtime, "Après patch")
    return {"patch": _rpc(patched, "config.patch"),
            "config_routes_direct": gateway_guard.routing_problems(config) != [],
            "turn": turn,
            "direct_generations": sum(
                1 for p in probe.FakeOllama.peers[peers:]
                if p["route"] in gate_module.GENERATION and p["by"] != ["harness"])}


def gate_adversarial(gateway: probe.Probe, runtime: Path,
                     cleanup: dict[str, Any]) -> dict[str, Any]:
    return {"foreign_concurrency": foreign_concurrency(gateway, runtime),
            "side_inferences": side_inferences(gateway, runtime),
            "abort_before_headers": abort_before_headers(gateway, runtime),
            "crash_and_orphan": crash_and_orphan(gateway, runtime, cleanup)}


def _bypass(kind: str) -> Callable[[dict[str, Any], Path], None]:
    def mutate(config: dict[str, Any], runtime: Path) -> None:
        providers = config["models"]["providers"]
        if kind == "direct":
            providers["ollama"]["baseUrl"] = f"http://127.0.0.1:{probe.OLLAMA_PORT}"
        elif kind == "extra-provider":
            providers["direct"] = {**providers["ollama"],
                                   "baseUrl": f"http://127.0.0.1:{probe.OLLAMA_PORT}"}
    return mutate


def bypass_profile(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    since = len(admission._decisions(runtime))
    # In production ExecStartPre refuses this configuration: the Gateway never starts.
    before_start = gateway_guard.before_start(runtime)
    peers = len(probe.FakeOllama.peers)
    result = toolkit_variant(gateway, runtime)
    result["before_start"] = before_start
    result["admission"] = sorted(set(_admission_messages(runtime, since)))[:6]
    # Started anyway (here only), what still reaches Ollama around the hook: why the
    # refusal before start is needed, not only the refusal at each turn.
    result["direct_generations_if_started"] = sum(
        1 for p in probe.FakeOllama.peers[peers:]
        if p["route"] in gate_module.GENERATION and p["by"] != ["harness"])
    return result


def _peer_summary(start: int) -> dict[str, int]:
    return dict(sorted(Counter(
        f'{p["method"]} {p["route"]} <- {",".join(p["by"])}'
        for p in probe.FakeOllama.peers[start:]).items()))


def _windows() -> list[tuple[float, float]]:
    """The time each forwarded generation was open at the gate (forward to end)."""
    opened: dict[str, float] = {}
    windows = []
    for entry in probe.GATE_DECISIONS:
        name = entry.get("record")
        if entry.get("decision") == "forwarded" and name:
            opened[str(name)] = float(entry["t"])
        elif entry.get("decision") == "upstream_end" and name in opened:
            windows.append((opened.pop(str(name)), float(entry["t"])))
    return windows


def direct_gate_probe(runtime: Path) -> dict[str, Any]:
    """Any local process (an agent tool included) asking the gate for a generation
    outside an admitted turn: refused, with an explicit reason, and nothing upstream."""
    from clawfedora import inference_gate as gate_module

    model = probe.FakeOllama.models[0]["name"]
    before = len(probe.FakeOllama.chats)
    out: dict[str, Any] = {}
    for label, method, path, body in [
            ("chat", "POST", "/api/chat", {"model": model, "messages": []}),
            ("generate", "POST", "/api/generate", {"model": model, "prompt": "x"}),
            ("openai", "POST", "/v1/chat/completions", {"model": model, "messages": []}),
            ("pull", "POST", "/api/pull", {"model": model}),
            ("tags", "GET", "/api/tags", None)]:
        request = urllib.request.Request(
            f"http://{gate_module.LISTEN[0]}:{gate_module.LISTEN[1]}{path}",
            data=json.dumps(body).encode() if body is not None else None, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
                out[label] = {"status": response.status, "error": None}
        except urllib.error.HTTPError as error:
            message = json.loads(error.read() or b"{}").get("error", "")
            out[label] = {"status": error.code, "error": probe._short(message, 200)}
    out["model_requests"] = len(probe.FakeOllama.chats) - before
    return out


def run(cli: str, identity: dict[str, Any], playwright: str | None) -> dict[str, Any]:
    pins = probe.root_contract(REPO, "runtime_versions.yaml")
    probe.FakeOllama.version = str(pins["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)
    ]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), probe.FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    node = shutil.which("node")
    tool_dirs = [str(Path(cli).parent), str(Path(node).parent) if node else "/usr/bin"]
    policy = method_policy(cli)
    report: dict[str, Any] = {
        "candidate": identity,
        "favicon_code_guards": favicon_guards(cli),
        "method_scopes": {"count": len(policy),
                          "by_scope": dict(sorted(Counter(p["scope"] for p in policy).items())),
                          "table": policy},
        "profiles": {}, "cleanup": {},
    }
    try:
        for name, mutate, gate in [
                ("hardened", None, True), ("default", _strip_neutralisations, True),
                *[(f"toolkit-{v}", _toolkit(v), True) for v in TOOLKIT_VARIANTS],
                ("gate-down", None, False), ("network", None, True),
                ("gate-adversarial", None, True),
                *[(f"bypass-{v}", _bypass(v), True) for v in BYPASSES],
                *[(f"ungated-{v}", _toolkit(f"ungated-{v}"), False)
                  for v in ("disabled", "load-error")]]:
            cleanup: dict[str, Any] = {}
            peers = len(probe.FakeOllama.peers)
            with _gateway(cli, tool_dirs, mutate, cleanup, gate=gate,
                          witness=name == "network") as (gateway, runtime):
                if name == "gate-adversarial":
                    report["profiles"][name] = gate_adversarial(gateway, runtime, cleanup)
                elif name.startswith("bypass-"):
                    report["profiles"][name] = bypass_profile(gateway, runtime)
                elif name == "hardened":
                    report["profiles"][name] = hardened(gateway, runtime, cli, playwright)
                    report["profiles"][name]["direct_gate"] = direct_gate_probe(runtime)
                elif name == "default":
                    report["profiles"][name] = default(gateway, runtime, playwright)
                elif name == "network":
                    report["profiles"][name] = network(gateway, runtime)
                elif name == "gate-down":
                    report["profiles"][name] = toolkit_variant(gateway, runtime)
                else:
                    report["profiles"][name] = toolkit_variant(gateway, runtime)
            report["profiles"][name]["ollama_peers"] = _peer_summary(peers)
            restart = cleanup.pop("restart", None)
            report["cleanup"][name] = cleanup
            if restart is not None:
                report["cleanup"][f"{name}/restart"] = restart
    finally:
        server.shutdown()
    windows = _windows()
    # Second counter-audit: does each forwarded generation carry its admitted turn's own
    # message (digest)? Measured across the whole run, not enforced.
    report["gate_binding"] = dict(sorted(Counter(
        str(d.get("bound")) for d in probe.GATE_DECISIONS
        if d.get("decision") == "forwarded").items()))
    report["upstream_windows"] = {
        "count": len(windows),
        # Model requests that arrived while another forwarded generation was open.
        "overlapping_requests": sum(
            max(0, sum(1 for c in probe.FakeOllama.chats
                       if start <= float(c.get("at", 0)) <= end) - 1)
            for start, end in windows),
        "max_concurrent_generations": probe.FakeOllama.max_active_total,
        "ends": dict(sorted(Counter(
            str(d.get("outcome")) for d in probe.GATE_DECISIONS
            if d.get("decision") == "upstream_end").items())),
    }
    report["verdicts"] = verdicts(report)
    return report


def verdicts(report: dict[str, Any]) -> dict[str, str]:
    def check(condition: bool) -> str:
        return "PASS" if condition else "FAIL"

    profiles = report["profiles"]
    hard, base = profiles.get("hardened", {}), profiles.get("default", {})
    surfaces, witness = hard.get("surfaces", {}), base.get("surfaces", {})
    daily = hard.get("daily", {})
    out: dict[str, str] = {}
    out["method_table_read_from_candidate"] = check(report["method_scopes"]["count"] > 400)
    out["config_neutralisations_valid"] = check(
        hard.get("config_validate") == {"valid": True, "warnings": []})
    out["terminal_disabled_with_witness"] = check(
        surfaces.get("terminal_open", {}).get("message") == "terminal is disabled"
        and witness.get("terminal_open", {}).get("ok") is True)
    out["templates_disabled_with_witness"] = check(
        "Templates is disabled" in str(surfaces.get("templates_add_plan", {}).get("message"))
        and "Templates is disabled" not in str(
            witness.get("templates_add_plan", {}).get("message")))
    # Inspection of the shipped code, not a measurement (offline netns): see above.
    out["link_favicons_guard_in_shipped_code"] = check(
        all(report.get("favicon_code_guards", {}).values())
        and bool(report.get("favicon_code_guards")))
    effects_same = daily.get("effects_before") == daily.get("effects_after")
    out["daily_admin_methods_refused_without_effect"] = check(
        all(_scope_refusal(r, "operator.admin") or (
            r.get("code") == "FORBIDDEN" and "operator-admin" in str(r.get("message")))
            for m, r in daily.get("refusals", {}).items() if m != "device.pair.approve")
        and _scope_refusal(daily.get("refusals", {}).get("device.pair.approve", {}),
                           "operator.pairing")
        and effects_same and daily.get("read_witness", {}).get("ok") is True
        and hard.get("admin_witness_config_patch_noop", {}).get("ok") is True)
    out["daily_slash_config_without_effect"] = check(
        effects_same and daily.get("slash_config_set", {}).get("inference") is False)
    chat = daily.get("chat_witness", {})
    out["daily_chat_witness_admitted"] = check(
        chat.get("step", {}).get("ok") is True and chat.get("inference") is True
        and "native" in (chat.get("admission") or []))
    out["guard_accepts_production_gateway"] = check(
        hard.get("guard", {}).get("result") == "admission_hook_active")
    variants = {k: v for k, v in profiles.items() if k.startswith("toolkit-")}
    # Removing the toolkit from plugins.allow does not unload it (explicit load path):
    # the hook still admits. Every other variant has no working admission.
    failing = {k: v for k, v in variants.items() if k != "toolkit-not-allowed"}
    # Complementary defence only (CA-573-01): the guard refuses what it can see; the gate
    # is the control. helper-absent keeps a registered hook the guard cannot tell apart.
    out["guard_refuses_visible_hook_failures"] = check(
        len(variants) == len(TOOLKIT_VARIANTS) and all(
            v["guard"]["result"] == "refused" for k, v in failing.items()
            if k != "toolkit-helper-absent")
        and variants.get("toolkit-not-allowed", {}).get("guard", {}).get("result")
        == "admission_hook_active")
    out["gate_fail_closed_every_toolkit_failure"] = check(
        len(failing) == len(TOOLKIT_VARIANTS) - 1 and all(
            v["model_requests"] == 0 and not v["inference"]
            and set(v.get("surfaces", {})) == set(SURFACES)
            and all(isinstance(a, dict) and a.get("inference") is False
                    for a in v["surfaces"].values())
            for v in failing.values()))
    # The user is told why: the gate's reason (or, helper absent, the hook's own refusal)
    # reaches the CLI verbatim, and the HTTP reply for every gate refusal.
    out["refusal_explicit_to_user"] = check(
        len(failing) == len(TOOLKIT_VARIANTS) - 1 and all(
            "ClawFedora" in v["surfaces"]["cli"]["refusal_shown"]
            and (k == "toolkit-helper-absent"
                 or v["surfaces"]["http"]["gate_refusal_in_reply"])
            for k, v in failing.items()))
    allowed = variants.get("toolkit-not-allowed", {})
    out["gate_admits_hooked_turns_witness"] = check(
        allowed.get("inference") is True and allowed.get("gate", {}).get("forwarded", 0) > 0
        and daily.get("chat_witness", {}).get("inference") is True)
    down = profiles.get("gate-down", {})
    out["gate_down_fails_closed"] = check(
        down.get("model_requests") == 0 and set(down.get("surfaces", {})) == set(SURFACES))
    direct = hard.get("direct_gate", {})
    out["gate_refuses_unadmitted_local_callers"] = check(
        all(direct.get(k, {}).get("status") == 400
            and "porte d'inférence" in str(direct.get(k, {}).get("error"))
            for k in ("chat", "generate", "openai"))
        and direct.get("pull", {}).get("status") == 403
        and direct.get("tags", {}).get("status") == 200
        and direct.get("model_requests") == 0)
    net = profiles.get("network", {})
    # The witness must have seen something (the upstream feed) for its silence elsewhere
    # to mean anything; the guard itself adds no host, and no model catalogue is asked.
    out["guard_offline_no_network"] = check(
        net.get("guard", {}).get("result") == "admission_hook_active"
        and net.get("guard_hosts") == [])
    out["startup_offline_without_model_catalog"] = check(
        net.get("started_offline") is True and bool(net.get("startup_hosts"))
        and "catalog.openclaw.ai" not in net.get("startup_hosts", [])
        and set(net.get("startup_hosts", [])) <= {UPSTREAM_PLUGIN_FEED})
    out["upstream_plugin_feed_at_startup_observed"] = check(
        net.get("startup_hosts") == [UPSTREAM_PLUGIN_FEED])
    ungated = [v for k, v in profiles.items() if k.startswith("ungated-")]
    # The upstream fail-open the gate closes, measured on a control run without it.
    out["ungated_control_fails_open_upstream"] = check(
        len(ungated) == 2 and all(v["inference"] and v["admission_requests"] == 0
                                  for v in ungated))
    pairing, base_pairing = hard.get("pairing", {}), base.get("pairing", {})
    if pairing.get("status") == "RUN" and base_pairing.get("status") == "RUN":
        out["no_silent_local_pairing_with_witness"] = check(
            pairing.get("paired_after") == pairing.get("paired_before")
            and len(pairing.get("pending_after") or []) == 1
            and base_pairing.get("paired_after", 0) > base_pairing.get("paired_before", 0))
    browser = hard.get("browser", {})
    if browser.get("status") == "RUN":
        # A measured upstream limit (R03), not a ClawFedora control: recorded as observed.
        out["r03_browser_narrowing_not_durable_observed"] = check(
            browser.get("rotation", {}).get("tokenDelivery") == "withheld-cross-device"
            and browser.get("inference_after_narrowing") is False
            and any("operator.admin" in (s or []) for s in
                    browser.get("token_scopes_after_secret") or []))
    out["no_external_host_from_browser"] = check(all(
        not (p.get("network") or {}).get("externalHosts")
        for p in (pairing, base_pairing, browser) if p.get("status") == "RUN"))
    # ---------------------------------------------- CA-573-04/05/06 (adversarial)
    adv = profiles.get("gate-adversarial", {})
    fc = adv.get("foreign_concurrency", {})

    def foreign(answer: Any, reason: str) -> bool:
        return (isinstance(answer, dict) and answer.get("status") == 400
                and reason in str(answer.get("error")) and answer.get("reached_ollama") is False)

    out["ca573_04_concurrent_foreign_request_refused"] = check(
        fc.get("owner_inference") is True and fc.get("owner_streamed") is True
        and ["upstream", "active"] in (fc.get("kinds_during") or [])
        and foreign(fc.get("foreign_during"), "connexion étrangère au tour admis")
        and foreign(fc.get("foreign_after"), "aucun tour admis")
        and fc.get("max_active") == 1)
    # Second counter-audit: independent side inferences of the same Gateway process
    # during an admitted turn reach Ollama only one at a time, never during the turn's
    # own generation; the other session's work runs only after the turn, admitted.
    si = adv.get("side_inferences", {})
    during = si.get("gate_during_turn") or []
    out["side_inferences_of_the_gateway_serialized_during_a_turn"] = check(
        si.get("turn_started") is True and (si.get("created") or {}).get("ok") is True
        and si.get("turn_settled_s") is not None and si.get("main_generations") == 1
        and sum(1 for d in during if d.get("decision") == "forwarded") == 1
        # What the Gateway asked besides was refused: during the turn, or its title later.
        and any(d.get("decision") == "refused" and d.get("reason") in (
            gate_module.BUSY, gate_module.TITLE) for d in si.get("gate_whole") or [])
        and not any(g.get("during_turn") for g in si.get("other_session_generations") or [])
        and si.get("max_active") == 1)
    ab = adv.get("abort_before_headers", {})
    out["ca573_05_disconnect_before_headers_stopped_and_attested"] = check(
        ab.get("upstream_waiting") is True and ab.get("closed_before_headers_s") is not None
        and ab.get("chunks_sent") == 0 and ab.get("draining_seen") is True
        and ab.get("lock_free_while_draining") is False
        and (ab.get("turn_while_draining") or {}).get("inference") is False
        and ab.get("still_draining_after_attempt") is True
        and ab.get("upstream_settled_s") is not None
        and any(e.get("client_gone") is True and e.get("answered") is False
                and e.get("outcome") == "model_unloaded" for e in ab.get("upstream_ends") or [])
        and ab.get("kinds_after") == []
        and (ab.get("witness_after") or {}).get("inference") is True)
    cr = adv.get("crash_and_orphan", {})
    out["ca573_05_gateway_crash_mid_request_attested"] = check(
        cr.get("turn_started") is True and cr.get("upstream_settled_s") is not None
        and any(e.get("client_gone") is True and e.get("outcome") == "model_unloaded"
                for e in cr.get("upstream_ends") or [])
        and cr.get("kinds_after_crash") == [["native", None]])
    out["ca573_04_orphan_record_after_gateway_restart_admits_nothing"] = check(
        (cr.get("new_gateway_turn") or {}).get("inference") is False
        and foreign(cr.get("foreign_after_restart"), "détenteur du tour disparu")
        and foreign(cr.get("forged_live_holder_dead_owner"), "registre orphelin")
        and foreign(cr.get("forged_reused_owner_pid"), "registre orphelin")
        and foreign(cr.get("forged_exact_owner_foreign_process"), "connexion étrangère")
        and cr.get("record_restored") is True and (cr.get("recovered") or 0) >= 1
        and (cr.get("witness_after_recovery") or {}).get("inference") is True)
    rp = cr.get("runtime_patch", {})
    out["ca573_06_runtime_patch_refused_at_next_turn"] = check(
        (rp.get("patch") or {}).get("ok") is True and rp.get("config_routes_direct") is True
        and (rp.get("turn") or {}).get("inference") is False
        and any("porte d'inférence" in m for m in (rp.get("turn") or {}).get("admission") or [])
        and rp.get("direct_generations") == 0)
    bypasses = {k: v for k, v in profiles.items() if k.startswith("bypass-")}
    # Refused before start (ExecStartPre: in production the Gateway never runs it), after
    # start (guard) and at each turn (admission): no turn infers, nothing goes through the
    # gate. A side generation outside any turn (sessions.create) is not seen by the hook:
    # recorded as direct_generations_if_started, the reason the start is refused.
    turns = [n for n in SURFACES if n != "sessions.create"]
    out["ca573_06_bypass_configurations_refused"] = check(
        len(bypasses) == len(BYPASSES) and all(
            any("porte" in p or "fournisseur" in p for p in v.get("before_start") or [])
            and v.get("guard", {}).get("result") == "refused"
            and any("porte" in p or "fournisseur" in p for p in v["guard"].get("problems", []))
            and set(v.get("surfaces", {})) == set(SURFACES)
            and not any(v["surfaces"][n].get("inference") for n in turns)
            and (v.get("gate") or {}).get("forwarded") == 0
            and any("porte d'inférence" in m for m in v.get("admission") or [])
            for v in bypasses.values()))
    windows = report.get("upstream_windows", {})
    out["ca573_05_one_generation_at_a_time"] = check(
        windows.get("count", 0) > 0 and windows.get("overlapping_requests") == 0
        and windows.get("max_concurrent_generations") == 1)
    # The managed perimeter: neither the ungated controls nor the bypass configurations,
    # which the guard refuses to start (both are measured above, on purpose).
    managed = {k: v for k, v in profiles.items()
               if not k.startswith(("ungated-", "bypass-"))}
    generations = [(route, count) for v in managed.values()
                   for route, count in (v.get("ollama_peers") or {}).items()
                   if route.split(" ")[1] in gate_module.GENERATION
                   and not route.startswith("GET ")]
    out["ca573_06_generations_reach_ollama_only_through_gate"] = check(
        bool(generations) and all(route.endswith("<- harness") for route, _ in generations))
    out["cleanup_complete"] = check(all(
        (c.get("gateway") or {}).get("group_empty") is True
        and not c.get("gateway_port_listeners_after_stop")
        for c in report["cleanup"].values()))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--playwright", help="module Playwright (Control UI) ; omis : NOT_RUN")
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, args.playwright)
    text = json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    args.output.write_text(text)
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    if failed and report["profiles"].get("network", {}).get("memory_pressure"):
        print("note : le Gateway s'est déclaré à court de mémoire pendant l'essai réseau ; "
              "il saute alors une partie de son démarrage. L'échec reste un échec.")
    print("NATIVE_SURFACES=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
