"""G05-T2b (CA-573-03): option C prototype, daily and admin identities, on the candidate.

Synthetic only, same harness as the G05-T2a/T2b checks (non-root account, approved
npm/tar8 candidate on PATH, scripted Ollama behind the production inference gate,
throwaway runtime). Two parts:

* ``loopback``: the candidate's native ``trusted-proxy`` mode with a proxy on the same
  host (loopback). Measured blocker: without ``allowLoopback`` a local proxy is refused;
  with it, any local process that sends the identity headers gets the identity it names,
  ``operator.admin`` included, without any secret.
* ``isolated`` (needs ``run_identity_netns.sh``, root, private namespaces): the only
  trusted proxy lives alone in its own network namespace (``px``, 10.77.0.2) and reaches
  the Gateway over a veth (10.77.0.1). The proxy is a TEST-ONLY stand-in
  (``native_probe/identity_proxy.py``): Basic authentication per identity port, client
  identity headers removed and set by the proxy. The production proxy is not chosen here.
  Checked: forged headers sent straight to the Gateway, missing or wrong credentials,
  the daily identity (scopes, refusals, admitted chat, forged admin header through the
  proxy), the admin identity, the loopback password path of the worker and CLI, the
  daily identity after a Gateway restart, and the real Control UI in Chromium for both
  identities (scopes after reload, no secret in browser storage, no device paired with
  ``operator.admin``, no external host).

Nothing is installed or changed on the host; no prompt, token or password is written.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import check_native_admission as admission
import check_native_surfaces as surfaces
import probe_native_surfaces as probe

from clawfedora import relay
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.core_config import root_contract
from clawfedora.lifecycle import model_plan

REPO = probe.REPO
AGENT = admission.AGENT
DAILY = relay.IDENTITIES["quotidien"]
ADMIN = ["operator.admin"]
ASKED = ["operator.admin", "operator.read", "operator.write", "operator.approvals",
         "operator.pairing", "operator.questions"]
VERSION = str(root_contract(REPO, "runtime_versions.yaml")["openclaw"]["version"])
UI = {"id": "openclaw-control-ui", "version": VERSION, "platform": "Linux x86_64",
      "mode": "webchat"}
BACKEND = {"id": "gateway-client", "version": "g05", "platform": "linux", "mode": "backend"}
HOST, PROXY = "10.77.0.1", "10.77.0.2"
DAILY_ORIGIN, ADMIN_ORIGIN = f"http://{PROXY}:18790", f"http://{PROXY}:18791"
FORGED = {"x-clawfedora-user": "admin", "x-forwarded-for": "10.9.9.9",
          "x-forwarded-proto": "http"}
ADMIN_ONLY = ("config.patch", "update.run", "device.pair.list")
# Read once: each Gateway profile replaces os.environ with its isolated environment.
PROXY_CONFIG = os.environ.get("G05_PROXY_CFG", "")


def _steps(nonce: str) -> list[dict[str, Any]]:
    return [{"method": "config.patch", "params": {"raw": "{}"}}, {"method": "update.run"},
            {"method": "device.pair.list"}, {"method": "sessions.list"},
            {"method": "chat.send", "params": {
                "sessionKey": f"agent:{AGENT}:g05-{uuid.uuid4().hex[:8]}",
                "message": f"Bonjour {nonce}", "idempotencyKey": str(uuid.uuid4())}}]


def _secret_env(password: str | None = None, authorization: str | None = None
                ) -> dict[str, str]:
    """Secrets reach the Node client through its environment only, never the plan file."""
    env = {}
    if password:
        env["G05_ID_PASSWORD"] = password
    if authorization:
        env["G05_ID_AUTHORIZATION"] = authorization
    return env


def _connect(gateway: probe.Probe, url: str, headers: dict[str, str], client: dict[str, Any],
             password: str | None = None, authorization: str | None = None
             ) -> dict[str, Any]:
    """One connection: hello scopes (or refusal) and the outcome of each step."""
    nonce = probe.new_nonce()
    rows = gateway.node("identity_client.mjs", {
        "url": url, "headers": headers, "client": client, "scopes": ASKED,
        "steps": _steps(nonce), "timeoutMs": 30000}, timeout=60,
        extra_env=_secret_env(password, authorization))
    time.sleep(4)  # chat.send starts its run after replying
    if any(r.get("label") == "chat.send" and r.get("ok") for r in rows):
        deadline = time.monotonic() + 20  # accepted: a loaded machine only takes longer
        while time.monotonic() < deadline and not any(
                chat.get("nonce") == nonce for chat in probe.FakeOllama.chats):
            time.sleep(0.5)
    hello = next((r for r in rows if r.get("kind") == "hello"), None)
    refused = next((r for r in rows if r.get("kind") in ("connect_error", "ws_error")), None)
    return {
        "hello_scopes": sorted(hello.get("scopes") or []) if hello else None,
        "refusal": {k: refused.get(k) for k in ("kind", "code", "details")} if refused else None,
        "close": next((r.get("code") for r in rows if r.get("kind") == "close"), None),
        "results": {str(r.get("label")): {"ok": r.get("ok"), "code": r.get("code"),
                                          "missing_scope": "missing scope" in
                                          str(r.get("message"))}
                    for r in rows if r.get("kind") == "res"},
        "inference": any(c.get("nonce") == nonce for c in probe.FakeOllama.chats),
    }


@contextlib.contextmanager
def _only_loopback_for_preflight(names: tuple[str, ...]) -> Iterator[None]:
    """The probe's preflight refuses any interface but lo; ``vh`` is the veth to the
    proxy namespace that run_identity_netns.sh created on purpose."""
    real = probe.socket.if_nameindex
    probe.socket.if_nameindex = lambda: [(i, n) for i, n in real() if n not in names]
    try:
        yield
    finally:
        probe.socket.if_nameindex = real


@contextlib.contextmanager
def _profile(cli: str, tool_dirs: list[str],
             gateway_patch: dict[str, Any]) -> Iterator[tuple[Path, dict[str, str], int, str]]:
    with tempfile.TemporaryDirectory(prefix="g05-id-") as temporary, \
            contextlib.ExitStack() as stack:
        runtime = Path(temporary)
        stack.enter_context(probe.inference_gate(runtime))
        env = probe.isolated_environment(runtime, tool_dirs)
        port, token = admission._profile(cli, runtime)
        path = runtime / "state/openclaw/openclaw.json"
        config = json.loads(path.read_text())
        config["gateway"].update(gateway_patch)
        path.write_text(json.dumps(config))
        os.environ.clear()
        os.environ.update(env)
        yield runtime, env, port, token


def _trusted_proxy_auth(password: str, *, allow_loopback: bool,
                        extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"mode": "trusted-proxy", "password": password,
            "identityScopes": {"admin": ADMIN, "quotidien": DAILY},
            "trustedProxy": {"userHeader": "x-clawfedora-user",
                             "allowUsers": ["quotidien", "admin"],
                             "allowLoopback": allow_loopback, **(extra or {})}}


def loopback(cli: str, tool_dirs: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for allow in (False, True):
        password = secrets.token_hex(24)
        patch = {"auth": _trusted_proxy_auth(password, allow_loopback=allow),
                 "trustedProxies": ["127.0.0.1"]}
        cleanup: dict[str, Any] = {}
        with _profile(cli, tool_dirs, patch) as (runtime, env, port, token), \
                probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            url = f"ws://127.0.0.1:{port}"
            result[f"allowLoopback={str(allow).lower()}"] = {
                "forged_admin_without_secret": _connect(gateway, url, FORGED, BACKEND),
                "forged_daily_without_secret": _connect(
                    gateway, url, {**FORGED, "x-clawfedora-user": "quotidien"}, BACKEND),
                "password_backend": _connect(gateway, url, {}, BACKEND, password),
            }
        result[f"cleanup_allowLoopback={str(allow).lower()}"] = cleanup
    return result


def _basic(route: dict[str, Any], password: str | None = None) -> str:
    raw = f'{route["user"]}:{password or route["password"]}'.encode()
    return "Basic " + base64.b64encode(raw).decode()


def _browser(gateway: probe.Probe, route: dict[str, Any], origin: str, playwright: str,
             secret_values: list[str]) -> dict[str, Any]:
    nonce = probe.new_nonce()
    plan = {"localHosts": [urlsplit(origin).hostname], "steps": [
                {"goto": origin + "/"}, {"wait": 12000},
                {"label": "config_patch", "rpc": "config.patch", "params": {"raw": "{}"}},
                {"label": "composer", "fill": "textarea", "value": f"Bonjour {nonce}",
                 "timeout": 8000},
                {"label": "send", "press": "textarea", "key": "Enter"}, {"wait": 8000},
                {"reload": 1}, {"wait": 10000},
                {"label": "config_patch_after_reload", "rpc": "config.patch",
                 "params": {"raw": "{}"}},
                {"label": "storage", "storage": 1}]}
    path = gateway.runtime / f"tmp/ui-{uuid.uuid4().hex}.json"
    path.write_text(json.dumps(plan))
    path.chmod(0o600)
    try:
        done = subprocess.run(
            ["node", str(probe.ASSETS / "ui_session.mjs"), str(path)],
            env={**gateway.env, **surfaces._browser_env(playwright),
                 "G05_SECRETS": ",".join(secret_values),
                 "G05_HTTP_USER": route["user"], "G05_HTTP_PASSWORD": route["password"]},
            cwd=AGENT_CWD, capture_output=True, text=True, timeout=240, check=False)
    finally:
        path.unlink()
    rows = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    steps = {r.get("label"): r for r in rows if r.get("kind") == "step"}
    storage = steps.get("storage", {}).get("storage") or {}
    return {
        "status": "RUN" if rows else "ERROR",
        "hellos": [sorted(r.get("scopes") or []) for r in rows if r.get("kind") == "hello"],
        "device_token_issued": any(r.get("deviceToken") for r in rows
                                   if r.get("kind") == "hello"),
        "config_patch": {k: (steps.get(k, {}).get("res") or {}).get("ok")
                         for k in ("config_patch", "config_patch_after_reload")},
        "config_patch_missing_scope": all(
            "missing scope" in str((steps.get(k, {}).get("res") or {}).get("message"))
            for k in ("config_patch", "config_patch_after_reload")),
        "inference": any(c.get("nonce") == nonce for c in probe.FakeOllama.chats),
        "secret_in_storage": any(item.get("hasShared") for area in storage.values()
                                 for item in area),
        "external_hosts": next((r.get("externalHosts") for r in rows
                                if r.get("kind") == "network"), None),
        "error": probe._short(probe._quiet(done.stderr), 200) if not rows else None,
    }


def _devices(gateway: probe.Probe, password: str) -> dict[str, Any]:
    """Paired devices, read over the loopback password path of the worker and CLI."""
    rows = gateway.node("identity_client.mjs", {
        "url": f"ws://127.0.0.1:{gateway.port}", "headers": {}, "client": BACKEND,
        "scopes": ASKED, "timeoutMs": 20000,
        "steps": [{"method": "device.pair.list", "countPaired": True}]}, timeout=40,
        extra_env=_secret_env(password))
    row = next((r for r in rows if r.get("kind") == "res"), {})
    return {"read": row.get("ok") is True, "paired": row.get("paired"),
            "paired_with_admin": row.get("pairedWithAdmin")}


def isolated(cli: str, tool_dirs: list[str], playwright: str | None) -> dict[str, Any]:
    config = json.loads(Path(PROXY_CONFIG).read_text())
    routes = {route["user"]: route for route in config["routes"]}
    daily, admin_route = routes["quotidien"], routes["admin"]
    password = secrets.token_hex(24)
    patch = {
        "bind": "custom", "customBindHost": HOST,
        "auth": _trusted_proxy_auth(password, allow_loopback=False, extra={
            "requiredHeaders": ["x-forwarded-proto"],
            # Pairing of the daily browser without a human step, with daily scopes only.
            "deviceAutoApprove": {"enabled": True, "scopes": DAILY}}),
        "trustedProxies": [PROXY],
    }
    result: dict[str, Any] = {}
    with _profile(cli, tool_dirs, patch) as (runtime, env, port, token):
        path = runtime / "state/openclaw/openclaw.json"
        full = json.loads(path.read_text())
        full["gateway"].setdefault("controlUi", {})["allowedOrigins"] = [DAILY_ORIGIN,
                                                                        ADMIN_ORIGIN]
        path.write_text(json.dumps(full))
        cleanup: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            time.sleep(3)
            daily_ws, admin_ws = f"ws://{PROXY}:18790", f"ws://{PROXY}:18791"
            d_origin, a_origin = {"Origin": DAILY_ORIGIN}, {"Origin": ADMIN_ORIGIN}
            result["connections"] = {
                "direct_veth_forged_admin": _connect(
                    gateway, f"ws://{HOST}:{port}", FORGED, BACKEND),
                "direct_veth_forged_admin_ui": _connect(
                    gateway, f"ws://{HOST}:{port}", {**FORGED, **a_origin}, UI),
                "direct_loopback_forged_admin": _connect(
                    gateway, f"ws://127.0.0.1:{port}", FORGED, BACKEND),
                "proxy_daily_without_credentials": _connect(gateway, daily_ws, d_origin, UI),
                "proxy_daily_with_admin_password": _connect(
                    gateway, daily_ws, d_origin, UI,
                    authorization=_basic(daily, admin_route["password"])),
                "proxy_daily": _connect(
                    gateway, daily_ws, d_origin, BACKEND, authorization=_basic(daily)),
                "proxy_daily_with_forged_admin_header": _connect(
                    gateway, daily_ws, {**d_origin, **FORGED}, BACKEND,
                    authorization=_basic(daily)),
                "proxy_admin": _connect(
                    gateway, admin_ws, a_origin, BACKEND, authorization=_basic(admin_route)),
                "loopback_password_backend": _connect(
                    gateway, f"ws://127.0.0.1:{port}", {}, BACKEND, password),
            }
            if playwright:
                secret_values = [password, admin_route["password"]]
                result["browser_daily"] = _browser(gateway, daily, DAILY_ORIGIN, playwright,
                                                   secret_values)
                result["devices_after_daily_browser"] = _devices(gateway, password)
                result["browser_admin"] = _browser(gateway, admin_route, ADMIN_ORIGIN,
                                                   playwright, [password])
            else:
                result["browser_daily"] = result["browser_admin"] = {"status": "NOT_RUN"}
        result["cleanup"] = cleanup
        restart: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, restart) as gateway:
            time.sleep(3)
            result["after_restart"] = {
                "proxy_daily": _connect(gateway, f"ws://{PROXY}:18790",
                                        {"Origin": DAILY_ORIGIN}, BACKEND,
                                        authorization=_basic(daily))}
        result["cleanup_after_restart"] = restart
    return result


def run(cli: str, identity: dict[str, Any], playwright: str | None, *,
        loopback_only: bool = False) -> dict[str, Any]:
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
    report: dict[str, Any] = {"candidate": identity, "proxy": "test-only stand-in"}
    try:
        report["loopback"] = loopback(cli, tool_dirs)
        report["isolated"] = (isolated(cli, tool_dirs, playwright)
                              if PROXY_CONFIG and not loopback_only else {"status": "NOT_RUN"})
    finally:
        server.shutdown()
    report["verdicts"] = verdicts(report)
    if not loopback_only and report["isolated"].get("status") == "NOT_RUN":
        report["verdicts"]["isolated_part_run"] = "FAIL"  # run_identity_netns.sh missing
    return report


def _refused(connection: dict[str, Any]) -> bool:
    return connection.get("hello_scopes") is None and not connection.get("inference")


def _admin_only_refused(connection: dict[str, Any]) -> bool:
    results = connection.get("results", {})
    return all(results.get(m, {}).get("ok") is False and results[m].get("missing_scope")
               for m in ADMIN_ONLY)


def _is_daily(connection: dict[str, Any]) -> bool:
    return (connection.get("hello_scopes") == sorted(DAILY) and _admin_only_refused(connection)
            and connection.get("results", {}).get("sessions.list", {}).get("ok") is True)


def verdicts(report: dict[str, Any]) -> dict[str, str]:
    def check(condition: bool) -> str:
        return "PASS" if condition else "FAIL"

    out: dict[str, str] = {}
    loop = report.get("loopback", {})
    closed, opened = loop.get("allowLoopback=false", {}), loop.get("allowLoopback=true", {})
    out["loopback_proxy_refused_by_default"] = check(
        bool(closed) and _refused(closed.get("forged_admin_without_secret", {}))
        and _refused(closed.get("forged_daily_without_secret", {})))
    forged = opened.get("forged_admin_without_secret", {})
    # Observed upstream blocker, not a ClawFedora control: PASS means it was reproduced.
    out["loopback_proxy_forgeable_observed"] = check(
        "operator.admin" in (forged.get("hello_scopes") or [])
        and forged.get("results", {}).get("config.patch", {}).get("ok") is True)
    iso = report.get("isolated", {})
    if iso.get("status") == "NOT_RUN":
        return out
    c = iso.get("connections", {})
    out["direct_forged_headers_refused"] = check(all(
        _refused(c.get(k, {})) for k in ("direct_veth_forged_admin",
                                         "direct_veth_forged_admin_ui",
                                         "direct_loopback_forged_admin")))
    out["proxy_requires_its_credentials"] = check(all(
        _refused(c.get(k, {})) for k in ("proxy_daily_without_credentials",
                                         "proxy_daily_with_admin_password")))
    out["daily_identity_without_admin"] = check(_is_daily(c.get("proxy_daily", {})))
    out["daily_chat_admitted_through_gate"] = check(
        c.get("proxy_daily", {}).get("inference") is True)
    out["forged_admin_header_through_proxy_stays_daily"] = check(
        _is_daily(c.get("proxy_daily_with_forged_admin_header", {})))
    admin_conn = c.get("proxy_admin", {})
    out["admin_identity_separate_and_effective"] = check(
        admin_conn.get("hello_scopes") == ["operator.admin"]
        and admin_conn.get("results", {}).get("config.patch", {}).get("ok") is True)
    backend = c.get("loopback_password_backend", {})
    out["worker_cli_password_path_kept"] = check(
        "operator.admin" in (backend.get("hello_scopes") or []) and backend.get("inference"))
    out["daily_identity_after_restart"] = check(
        _is_daily(iso.get("after_restart", {}).get("proxy_daily", {})))
    browser, admin_browser = iso.get("browser_daily", {}), iso.get("browser_admin", {})
    if browser.get("status") == "RUN":
        devices = iso.get("devices_after_daily_browser", {})
        out["browser_daily_without_admin"] = check(
            bool(browser.get("hellos"))
            and all(h == sorted(DAILY) for h in browser.get("hellos", []))
            and len(browser.get("hellos", [])) >= 2  # before and after reload
            and browser.get("config_patch_missing_scope") is True
            and browser.get("inference") is True
            and browser.get("secret_in_storage") is False
            and browser.get("external_hosts") == []
            and devices.get("read") is True and devices.get("paired_with_admin") == 0)
        out["browser_admin_identity"] = check(
            bool(admin_browser.get("hellos"))
            and all("operator.admin" in h for h in admin_browser.get("hellos", []))
            and admin_browser.get("config_patch", {}).get("config_patch") is True
            and admin_browser.get("external_hosts") == [])
    out["cleanup_complete"] = check(all(
        (cl.get("gateway") or {}).get("group_empty") is True
        and not cl.get("gateway_port_listeners_after_stop")
        for key, cl in {**loop, **iso}.items()
        if key.startswith("cleanup") and isinstance(cl, dict)))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--playwright", help="module Playwright (Control UI) ; omis : NOT_RUN")
    parser.add_argument("--loopback-only", action="store_true",
                        help="partie loopback seule (sans run_identity_netns.sh)")
    args = parser.parse_args()
    with _only_loopback_for_preflight(("vh",) if PROXY_CONFIG else ()):
        cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, args.playwright, loopback_only=args.loopback_only)
    text = json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    args.output.write_text(text)
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_IDENTITY=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
