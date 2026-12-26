"""G05-T6a: the production relay (real Caddy) and the Gateway switch, on the candidate.

Synthetic only, same harness as the G05-T2b identity check, run by ``run_relay_netns.sh``:
the real ``config/relay`` files, a real Caddy in its namespace, the real candidate, its real
CLI applying the patches of ``clawfedora.relay``. In order: token mode, ``patch-on``, the
two identities, forged requests, the worker and CLI path, the Control UI in Chromium,
``patch-off``, token mode again. Not covered: systemd units, SELinux, firewalld and the
Caddy package of Fedora 45. No password, token or hash is written to the report.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import check_native_admission as admission
import check_native_identity as identity
import probe_native_surfaces as probe

from clawfedora import relay
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.lifecycle import model_plan
from clawfedora.native_stream import MARKER

LINK, HOST, DAILY_IP, ADMIN_IP = "clawrelay0", "10.77.0.1", "10.77.0.2", "10.77.0.3"
PORTS = {"quotidien": (DAILY_IP, 18790), "admin": (ADMIN_IP, 18791)}
ORIGINS = {"quotidien": relay.DAILY_ORIGIN, "admin": relay.ADMIN_ORIGIN}
# Read once: each profile replaces os.environ with its isolated environment.
PASSWORDS_FILE = os.environ.get("G05_RELAY_PASSWORDS", "")
CADDY_LOG = os.environ.get("G05_RELAY_LOG", "")
# Everything a client might say to choose its identity or its rights.
FORGED = {**identity.FORGED, "x-openclaw-scopes": "operator.admin", "x-real-ip": "127.0.0.1",
          "forwarded": "for=127.0.0.1", "x-occ-identity": "oce:admin"}


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def _http(user: str, path: str = "/", *, headers: dict[str, str] | None = None,
          method: str = "GET", password: str | None = None) -> int | str:
    host, port = PORTS[user]
    sent = dict(headers or {})
    if password is not None:
        sent["Authorization"] = _basic(user, password)
    connection = http.client.HTTPConnection(host, port, timeout=20)
    try:
        connection.request(method, path, body=b"{}" if method == "POST" else None, headers=sent)
        return connection.getresponse().status
    except OSError as exc:
        return type(exc).__name__
    finally:
        connection.close()


def _health(user: str) -> list[Any]:
    """What 28_relay.sh asks, without a password: the Gateway is reached, nothing more."""
    host, port = PORTS[user]
    connection = http.client.HTTPConnection(host, port, timeout=20)
    try:
        connection.request("GET", "/healthz?detail=1", headers=FORGED)
        answer = connection.getresponse()
        return [answer.status, answer.read(4096).decode(errors="replace")]
    except OSError as exc:
        return [type(exc).__name__, ""]
    finally:
        connection.close()


def _open(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), timeout=3).close()
    except OSError:
        return False
    return True


def _config(runtime: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((runtime / "state/openclaw/openclaw.json").read_text())
    return data


def _cli(cli: str, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([cli, *args], env=env, cwd=AGENT_CWD, capture_output=True, text=True,
                          timeout=90, check=False)


def _switch(cli: str, runtime: Path, env: dict[str, str], patch: dict[str, Any]) -> bool:
    """As 28_relay.sh does: the secret goes through the CLI's standard input."""
    done = subprocess.run([cli, "config", "patch", "--stdin"], input=json.dumps(patch),
                          env=env, cwd=AGENT_CWD, capture_output=True, text=True,
                          timeout=90, check=False)
    return done.returncode == 0


def _cli_health(gateway: probe.Probe) -> bool:
    """No credential given: the CLI takes it from the private configuration."""
    return _cli(gateway.cli, gateway.env, "gateway", "call", "health", "--json").returncode == 0


def _worker_turn(gateway: probe.Probe, runtime: Path) -> dict[str, Any]:
    nonce = probe.new_nonce()
    with admission.worker_lock(runtime):
        runner = admission.openclaw_runner(runtime, probe.REPO, plain_text=True)
        reply = runner(admission.AGENT, f"Worker {nonce}", str(uuid.uuid4()))
    return {"ok": bool(reply["text"]),
            "inference": any(c.get("nonce") == nonce for c in probe.FakeOllama.chats)}


def _changed(before: Any, after: Any, path: str = "") -> list[str]:
    """Paths whose value differs, never the values."""
    if isinstance(before, dict) and isinstance(after, dict):
        return [found for key in sorted({*before, *after})
                for found in _changed(before.get(key), after.get(key), f"{path}.{key}")]
    return [] if before == after else [path.lstrip(".")]


def run(cli: str, candidate: dict[str, Any], playwright: str | None) -> dict[str, Any]:
    pins = probe.root_contract(probe.REPO, "runtime_versions.yaml")
    probe.FakeOllama.version = str(pins["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(probe.REPO)]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), probe.FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    node = shutil.which("node")
    tool_dirs = [str(Path(cli).parent), str(Path(node).parent) if node else "/usr/bin"]
    passwords: dict[str, str] = json.loads(Path(PASSWORDS_FILE).read_text())
    report: dict[str, Any] = {"candidate": candidate}
    try:
        _scenario(report, cli, tool_dirs, passwords, playwright)
    finally:
        server.shutdown()
    report["verdicts"] = verdicts(report)
    return report


def _credential(gateway: probe.Probe, store: Path, tries: list[dict[str, Any]],
                passwords: dict[str, str]) -> dict[str, Any]:
    """The personal credential that a browser keeps, presented where ``tries`` say."""
    rows = gateway.node("device_credential.mjs", {
        "store": str(store), "client": identity.UI, "scopes": identity.ASKED, "tries": tries},
        timeout=150, extra_env={f"G05_{user.upper()}": _basic(user, value)
                                for user, value in passwords.items()})
    return {str(row.pop("label", "error")): row for row in rows}


def _scenario(report: dict[str, Any], cli: str, tool_dirs: list[str],
              passwords: dict[str, str], playwright: str | None) -> None:
    daily_ws = f"ws://{DAILY_IP}:18790"
    admin_ws = f"ws://{ADMIN_IP}:18791"
    daily, admin = (_basic(user, passwords[user]) for user in ("quotidien", "admin"))
    d_origin, a_origin = {"Origin": relay.DAILY_ORIGIN}, {"Origin": relay.ADMIN_ORIGIN}
    with identity._profile(cli, tool_dirs, {}) as (runtime, env, port, token):
        (runtime / MARKER).unlink()  # the relay refuses the Atelier's streaming opt-in
        before = _config(runtime)
        url = f"ws://127.0.0.1:{port}"
        phase: dict[str, Any] = {"state": relay.state(before)}
        cleanup: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            time.sleep(3)
            # The relay runs, the Gateway does not trust it yet: nothing opens.
            phase["relay_not_trusted"] = identity._connect(
                gateway, daily_ws, d_origin, identity.UI, authorization=daily)
            phase["cli"] = _cli_health(gateway)
        phase["switched"] = _switch(cli, runtime, env, relay.patch_on(runtime))
        phase["intermediate"] = relay.state(_config(runtime))
        phase["password_set"] = _switch(cli, runtime, env, relay.patch_password(runtime))
        # As 28_relay.sh does: our own call names the request, approved with the Gateway
        # stopped. Without this step neither the CLI nor the worker gets through.
        pairing: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, pairing):
            asked = _cli(cli, env, "gateway", "call", "clawfedora.pair", "--json")
            request = relay.pairing_request(asked.stdout)
        phase["pairing_needed"] = request != "paired"
        approved = _cli(cli, env, "devices", "approve", request, "--json")
        phase["pairing_approved"] = approved.returncode == 0
        report["cleanup_pairing"] = pairing
        report["before"], report["cleanup_before"] = phase, cleanup

        enabled = _config(runtime)
        password = enabled["gateway"]["auth"]["password"]
        phase, cleanup = {"state": relay.state(enabled),
                          "token_removed": "token" not in enabled["gateway"]["auth"],
                          "bind": enabled["gateway"]["bind"]}, {}
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            time.sleep(3)
            connect = identity._connect
            phase["connections"] = {
                "loopback_forged_admin": connect(gateway, url, FORGED, identity.BACKEND),
                "loopback_forged_admin_ui": connect(
                    gateway, url, {**FORGED, **a_origin}, identity.UI),
                "loopback_former_token": connect(
                    gateway, url, {}, identity.BACKEND, token),
                "daily_without_password": connect(gateway, daily_ws, d_origin, identity.UI),
                "daily_with_admin_password": connect(
                    gateway, daily_ws, d_origin, identity.UI,
                    authorization=_basic("quotidien", passwords["admin"])),
                "daily_with_admin_account": connect(
                    gateway, daily_ws, d_origin, identity.UI, authorization=admin),
                "daily_foreign_origin": connect(
                    gateway, daily_ws, {"Origin": "http://exemple.invalid"}, identity.UI,
                    authorization=daily),
                "daily_from_admin_page": connect(
                    gateway, admin_ws, d_origin, identity.UI, authorization=admin),
                "daily": connect(gateway, daily_ws, d_origin, identity.BACKEND,
                                 authorization=daily),
                "daily_forged": connect(gateway, daily_ws, {**FORGED, **d_origin},
                                        identity.BACKEND, authorization=daily),
                "admin": connect(gateway, admin_ws, a_origin, identity.BACKEND,
                                 authorization=admin),
                "local_password": connect(gateway, url, {}, identity.BACKEND, password),
            }
            phase["http"] = {
                "without_password": [_http(user) for user in PORTS],
                "page": [_http(user, password=passwords[user]) for user in PORTS],
                "api": [_http(user, path, method="POST", password=passwords[user],
                              headers={"Origin": ORIGINS[user],
                                       "x-openclaw-scopes": "operator.admin"})
                        for user in PORTS
                        for path in ("/v1/chat/completions", "/v1/responses", "/tools/invoke",
                                     "/hooks/agent", "/tools/../tools/invoke",
                                     "/%74ools/invoke", "//tools/invoke", "/TOOLS/invoke")],
                "foreign_origin_post": [
                    _http(user, method="POST", password=passwords[user],
                          headers={"Origin": "http://exemple.invalid"}) for user in PORTS],
                # Administrator only, for a session that does not exist: 403 is a refusal of
                # the right, 404 means that the right was granted. Daily, daily forged, admin.
                "stop_session": [
                    _http(user, "/sessions/agent%3Achef-operations%3Ag05-absente/kill",
                          method="POST", password=passwords[user],
                          headers={"Origin": ORIGINS[user], **forged})
                    for user, forged in (("quotidien", {}), ("quotidien", FORGED), ("admin", {}))],
                "health": [_health(user) for user in PORTS],
                "health_abuse": [
                    _http("quotidien", "/healthz", method="POST"),
                    _http("quotidien", "/healthz/"),
                    _http("quotidien", "/healthz/../sessions/x/history"),
                    _http("quotidien", "/healthz", headers={
                        "Connection": "Upgrade", "Upgrade": "websocket",
                        "Sec-WebSocket-Version": "13",
                        "Sec-WebSocket-Key": base64.b64encode(b"0" * 16).decode()})],
            }
            # The host reaches the Gateway on loopback only; the link leads nowhere else.
            phase["gateway_on_link_address"] = _open(HOST, port)
            phase["cli"] = _cli_health(gateway)
            phase["worker"] = _worker_turn(gateway, runtime)
            again = _cli(cli, env, "gateway", "call", "clawfedora.pair", "--json")
            phase["paired"] = relay.pairing_request(again.stdout)
            if playwright:
                hidden = [password, *passwords.values()]
                for user in PORTS:
                    route = {"user": user, "password": passwords[user]}
                    phase[f"browser_{user}"] = identity._browser(
                        gateway, route, ORIGINS[user], playwright, hidden)
                phase["devices"] = identity._devices(gateway, password)
            home = {"Origin": f"http://127.0.0.1:{port}"}
            stop = f"http://127.0.0.1:{port}/sessions/agent%3Achef-operations%3Ag05-absente/kill"
            phase["credential"] = {}
            for user, address, origin in (("quotidien", daily_ws, d_origin),
                                          ("admin", admin_ws, a_origin)):
                own = {"url": address, "headers": origin, "authorization": f"G05_{user.upper()}"}
                other = ({"url": admin_ws, "headers": a_origin} if user == "quotidien"
                         else {"url": daily_ws, "headers": d_origin})
                phase["credential"][user] = _credential(gateway, runtime / f"{user}.json", [
                    {"label": "signed_in", "issue": True, **own},
                    {"label": "again", **own},
                    {"label": "without_password", "url": address, "headers": origin},
                    {"label": "other_identity", **other, "authorization": "G05_ADMIN"
                     if user == "quotidien" else "G05_QUOTIDIEN"},
                    {"label": "other_key", **own, "otherKey": True},
                    {"label": "loopback", "url": url, "headers": home},
                    {"label": "loopback_page", "url": url, "headers": origin},
                    {"label": "loopback_forged", "url": url, "headers": {
                        **FORGED, **origin, "x-clawfedora-user": user}},
                    {"label": "loopback_http", "http": stop},
                ], passwords)
        report["enabled"], report["cleanup_enabled"] = phase, cleanup

        phase, cleanup = {"switched": _switch(cli, runtime, env, relay.patch_off(runtime))}, {}
        after = _config(runtime)
        fresh = after["gateway"]["auth"]["token"]
        phase.update(state=relay.state(after), new_token=fresh != token,
                     changed=_changed(before, after))
        with probe.gateway(cli, runtime, env, port, fresh, cleanup) as gateway:
            time.sleep(3)
            phase["relay_refused"] = identity._connect(
                gateway, daily_ws, d_origin, identity.UI, authorization=daily)
            phase["admin_relay_refused"] = identity._connect(
                gateway, admin_ws, a_origin, identity.BACKEND, authorization=admin)
            phase["former_password_refused"] = identity._connect(
                gateway, url, {}, identity.BACKEND, password)
            phase["credential"] = {user: _credential(gateway, runtime / f"{user}.json", [
                {"label": "loopback", "url": url, "headers": home}], passwords)
                for user in PORTS}
            phase["cli"] = _cli_health(gateway)
            phase["worker"] = _worker_turn(gateway, runtime)
        report["after"], report["cleanup_after"] = phase, cleanup
        log = Path(CADDY_LOG).read_text(errors="replace")
        report["relay_log_without_secret"] = not any(
            value in log for value in (*passwords.values(), password, token, fresh))


def _credential_bound(on: dict[str, Any], after: dict[str, Any],
                      scopes: list[str] | None) -> bool:
    """It opens its own address with its own password, and nothing else, not even once the
    relay is off. ``scopes`` None: an administrator."""
    def own(row: dict[str, Any]) -> bool:
        found = row.get("scopes") or []
        return found == scopes if scopes else "operator.admin" in found

    def shut(row: dict[str, Any] | None) -> bool:
        return (row is not None and row.get("scopes") is None and bool(row.get("refusal"))
                and not row.get("skipped") and row["refusal"] != "timeout"
                and not {"PROTOCOL_MISMATCH", "CONTROL_UI_ORIGIN_NOT_ALLOWED",
                         "AUTH_SCOPE_MISMATCH"} & {*row["refusal"]})
    return (on.get("signed_in", {}).get("issued") is True
            and own(on["signed_in"]) and own(on.get("again", {}))
            and all(shut(on.get(name)) for name in (
                "without_password", "other_identity", "other_key", "loopback",
                "loopback_page", "loopback_forged"))
            and on.get("loopback_http", {}).get("status") == 401
            and shut(after.get("loopback")))


def verdicts(report: dict[str, Any]) -> dict[str, str]:
    refused = identity._refused
    before, on, after = (report.get(k, {}) for k in ("before", "enabled", "after"))
    c, web = on.get("connections", {}), on.get("http", {})
    worker = {"ok": True, "inference": True}
    checks = {
        "off_by_default": before.get("state") == "off" and before.get("cli") is True
        and refused(before.get("relay_not_trusted", {"hello_scopes": 1})),
        "switched_by_the_real_cli": before.get("switched") is True
        and before.get("intermediate") == "partial" and before.get("password_set") is True
        and on.get("state") == "on"
        and on.get("token_removed") is True and on.get("bind") == "loopback",
        "account_approved_once_by_exact_request": before.get("pairing_needed") is True
        and before.get("pairing_approved") is True and on.get("paired") == "paired",
        "forged_local_requests_refused": all(
            k in c and refused(c[k]) for k in (
                "loopback_forged_admin", "loopback_forged_admin_ui", "loopback_former_token")),
        "own_password_required": all(k in c and refused(c[k]) for k in (
            "daily_without_password", "daily_with_admin_password", "daily_with_admin_account"))
        and web.get("without_password") == [401, 401],
        "other_pages_refused": all(k in c and refused(c[k]) for k in (
            "daily_foreign_origin", "daily_from_admin_page"))
        and web.get("foreign_origin_post") == [403, 403],
        "daily_without_admin": identity._is_daily(c.get("daily", {}))
        and c["daily"].get("inference") is True,
        "forged_headers_stay_daily": identity._is_daily(c.get("daily_forged", {})),
        "admin_separate": c.get("admin", {}).get("hello_scopes") == ["operator.admin"]
        and c["admin"]["results"].get("config.patch", {}).get("ok") is True,
        "pages_served": web.get("page") == [200, 200],
        "http_apis_closed": len(web.get("api", [])) == 16
        and all(code in (400, 403, 404) for code in web["api"]),
        "http_rights_named": web.get("stop_session") == [403, 403, 404],
        "gateway_reached_through_the_relay": web.get("health")
        == [[200, '{"ok":true,"status":"live"}']] * 2
        and web.get("health_abuse") == [401, 401, 401, 401],
        "gateway_stays_on_loopback": on.get("gateway_on_link_address") is False,
        "worker_and_cli_kept": on.get("cli") is True and on.get("worker") == worker
        and "operator.admin" in (c.get("local_password", {}).get("hello_scopes") or []),
        "rollback": after.get("switched") is True and after.get("state") == "off"
        and after.get("new_token") is True
        and [path for path in after.get("changed", ["?"]) if path.startswith("gateway")]
        == ["gateway.auth.token"]
        and after.get("cli") is True and after.get("worker") == worker
        and all(k in after and refused(after[k]) for k in (
            "relay_refused", "admin_relay_refused", "former_password_refused")),
        "relay_log_without_secret": report.get("relay_log_without_secret") is True,
        "cleanup_complete": all(
            (report.get(k, {}).get("gateway") or {}).get("group_empty") is True
            and not report[k].get("gateway_port_listeners_after_stop")
            for k in ("cleanup_before", "cleanup_pairing", "cleanup_enabled", "cleanup_after")),
    }
    daily, admin = on.get("browser_quotidien", {}), on.get("browser_admin", {})
    wanted = sorted(identity.DAILY)
    checks["browser_daily_without_admin"] = (
        len(daily.get("hellos", [])) >= 2 and all(h == wanted for h in daily["hellos"])
        and daily.get("config_patch_missing_scope") is True and daily.get("inference") is True
        and daily.get("secret_in_storage") is False and daily.get("external_hosts") == [])
    checks["browser_admin"] = (
        bool(admin.get("hellos")) and all("operator.admin" in h for h in admin["hellos"])
        and admin.get("config_patch", {}).get("config_patch") is True
        and admin.get("secret_in_storage") is False and admin.get("external_hosts") == [])
    checks["browser_credential_needs_its_own_password"] = all(
        _credential_bound(on.get("credential", {}).get(user, {}),
                          after.get("credential", {}).get(user, {}), scopes)
        for user, scopes in (("quotidien", wanted), ("admin", None)))
    # The CLI of this account, approved above, and no browser.
    checks["no_browser_device_with_admin"] = (
        on.get("devices", {}).get("read") is True and on["devices"]["paired_with_admin"] == 1
        and on["devices"]["paired"] >= 2)
    return {name: "PASS" if value else "FAIL" for name, value in checks.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--playwright", required=True, help="module Playwright (Control UI)")
    args = parser.parse_args()
    with identity._only_loopback_for_preflight((LINK,)):
        cli, candidate = probe.preflight(shutil.which("openclaw"))
    report = run(cli, candidate, args.playwright)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_RELAY=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
