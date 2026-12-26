"""G05-R18 on the pinned candidate: what the daily identity may call, method by method.

Synthetic only, run by ``run_relay_netns.sh`` with the production relay and a real Caddy, as
in T6a. The method table is read from the candidate. Each method is called without parameters
by ``quotidien`` through the relay and, for those that write, by a witness holding the rights
that ``quotidien`` had before: a refusal proves something only where the witness is not
refused. Then the daily use itself: conversations, project commands, the browser.
A method that ``quotidien`` still reaches must be in ``KEPT``, one by one.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_bascule as bascule  # noqa: E402
import check_native_dialogues as dialogues  # noqa: E402
import check_native_identity as identity  # noqa: E402
import check_native_projects as projects  # noqa: E402
import check_native_relay as relayed  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import relay  # noqa: E402
from clawfedora.openclaw_config import GITHUB_CLOSED  # noqa: E402

FORMER = ["operator.read", "operator.write", "operator.approvals", "operator.questions"]
CHEF = dialogues.CHEF
# What writes and stays open: its own conversations, their boards, its own dictation. With
# parameters, ``_beyond`` shows that the ones naming a portal, a project or GitHub stop there.
KEPT = {
    "chat.send", "chat.abort", "chat.steerNow", "session.typing", "sessions.create",
    "sessions.patch", "sessions.patchMany", "sessions.fork", "sessions.send", "sessions.steer",
    "sessions.steerTarget", "sessions.steerActive", "sessions.processes.stop", "sessions.abort",
    "sessions.goal.update", "sessions.goal.clear", "worktrees.restore", "board.update",
    "board.widget.put", "board.widget.grant", "openclaw.approval.list",
    "talk.session.appendAudio", "talk.session.close", "chat.predict",
    "chat.pendingInputs.dismiss", "session.suggestions.add", "projects.moveSession",
    "projects.moveSessionOptions", "portal.session.close", "portal.session.list",
    "portal.session.open", "plugins.sessionAction", "sessions.github.publish",
    # Since 26 December 2026: a video for its own conversation; the welcome of a first run, which
    # answers "not started" with several agents; every GitHub action but the merge, all tried
    # by ``_beyond`` (before, the unknown action of the empty request was refused).
    "chat.videoUpload", "openclaw.setup.welcome.start", "sessions.github.action"}
# What a conversation may ask about a pull request. None may succeed; ``merge`` is refused.
# On the address the configuration gives to GitHub, so that the refusal is not about it.
PULL_REQUEST = f"https://{GITHUB_CLOSED}/exemple/exemple/pull/1"
HEAD = "0" * 40
GITHUB_ACTIONS: dict[str, dict[str, Any]] = {
    "inspect": {}, "inspect_pr": {}, "prepare_pr": {}, "refresh_base": {}, "ready": {},
    "close": {}, "merge": {"mergeMethod": "squash"}, "edit": {}, "request_review": {},
    "add_assignee": {"assignee": "exemple"},
    "upload_evidence": {"evidence": {"path": "x.png", "sha256": "0" * 64, "sizeBytes": 1}},
}
# Named in the risk register (R07, R18): these must be in the table, and refused.
SENSITIVE = {
    "tools.invoke", "mcp.app.callTool", "computer.invoke", "node.invoke", "send",
    "message.action", "session.publicShare.set", "push.web.subscribe", "projects.add",
    "skills.library.import", "skills.library.mutate", "skills.library.activate",
    "users.authConnect.start", "users.selectModelAccount", "users.unlinkAuthProfile",
    "transcripts.summarize", "worktrees.create", "sessions.delete", "agent"}
SENSITIVE_READS = {
    "users.github.authorize.start", "users.github.disconnect", "users.listModelAccounts",
    "logs.tail", "config.get", "memory.search", "agents.files.get", "transcripts.get"}


class Caller:
    """One identity; each call opens its own connection."""

    def __init__(self, gateway: probe.Probe, authorization: str = "", password: str = "",
                 scopes: list[str] | None = None):
        self.gateway, self.authorization = gateway, authorization
        self.password, self.scopes = password, scopes or identity.ASKED

    def __call__(self, *steps: dict[str, Any]) -> dict[str, Any]:
        daily = bool(self.authorization)
        rows = self.gateway.node("identity_client.mjs", {
            "url": f"ws://{relayed.DAILY_IP}:18790" if daily
            else f"ws://127.0.0.1:{self.gateway.port}",
            "headers": {"Origin": relay.DAILY_ORIGIN} if daily else {},
            "client": identity.BACKEND, "scopes": self.scopes, "steps": list(steps),
            "listMethods": True, "timeoutMs": 60000}, timeout=80,
            extra_env=identity._secret_env(self.password or None, self.authorization or None))
        hello = next((r for r in rows if r.get("kind") == "hello"), {})
        return {"scopes": sorted(hello.get("scopes") or []),
                "methods": hello.get("methods") or [],
                "rows": [r for r in rows if r.get("kind") == "res"],
                "end": [r for r in rows if r.get("kind") not in ("res", "hello")]}


def outcome(row: dict[str, Any]) -> str:
    if row.get("ok"):
        return "ok"
    message = str(row.get("message"))
    return "refused" if "missing scope" in message else f"reached:{row.get('code')}"


def table(caller: Caller, methods: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for start in range(0, len(methods), 40):
        part = methods[start:start + 40]
        answer = caller(*({"method": m} for m in part))
        found |= {str(r["label"]): outcome(r) for r in answer["rows"]}
    return found


def _say(caller: Caller, key: str, text: str) -> dict[str, Any]:
    return caller({"method": "chat.send", "params": {
        "sessionKey": key, "message": text, "idempotencyKey": str(uuid.uuid4())}})["rows"][0]


def _history(gateway: probe.Probe, key: str) -> list[list[str]]:
    answer = gateway.call("chat.history", {"sessionKey": key, "limit": 50})
    return dialogues._texts((answer.get("payload") or {}).get("messages") or [])


def _talk(gateway: probe.Probe, runtime: Path, caller: Caller, key: str) -> dict[str, Any]:
    nonce = probe.new_nonce()
    row = _say(caller, key, f"Bonjour {nonce}")
    answered = dialogues.until(lambda: any(
        f"G05 réponse {nonce}" in " ".join(t) for t in _history(gateway, key)), 25)
    dialogues._free(runtime)
    return {"sent": outcome(row), "message": row.get("message"), "answered": bool(answered)}


def _command(gateway: probe.Probe, caller: Caller, key: str, text: str) -> list[Any]:
    before = len(_history(gateway, key))
    row = _say(caller, key, text)
    dialogues.until(lambda: len(_history(gateway, key)) >= before + 2, 25)
    said = _history(gateway, key)[before:]
    return [outcome(row), said[-1] if said else None]


def _methods(cli: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {"write": [], "admin": [], "read": []}
    for row in surfaces.method_policy(cli):
        scope = row["scope"].removeprefix("operator.")
        if scope not in ("node", "sessions.read"):
            found[scope if scope in ("admin", "read") else "write"].append(row["method"])
    return found


def _beyond(caller: Caller, key: str) -> list[list[Any]]:
    """More than its conversation, asked through the methods that stay open. ``chat.predict``
    answers, with nothing: the inference gate refuses a generation outside a turn."""
    mine = {"sessionKey": key}
    steps = [
        ("full permission", "sessions.patch", {"key": key, "permissionMode": "full"}),
        ("no sandbox", "sessions.patch", {"key": key, "sandboxMode": "off"}),
        ("other tools", "sessions.create", {"agentId": CHEF, "toolOverrides": {}}),
        ("another machine", "sessions.create", {"agentId": CHEF, "execNode": "x"}),
        ("a repository", "sessions.create",
         {"agentId": CHEF, "projectGitUrl": "https://github.com/exemple/exemple"}),
        # The configuration closes GitHub: the first is refused by the address, the second,
        # on the closed address, by the rights of the caller.
        ("a repository to clone", "sessions.create",
         {"agentId": CHEF, "message": "x",
          "projectGitUrl": f"https://{GITHUB_CLOSED}/exemple/exemple.git"}),
        ("another folder", "sessions.create", {"agentId": CHEF, "cwd": "/etc"}),
        ("GitHub publication", "sessions.github.publish",
         {**mine, "idempotencyKey": str(uuid.uuid4()), "title": "x", "body": "x"}),
        ("GitHub issue", "sessions.github.action",
         {"sessionKey": key, "action": "create_issue", "title": "x", "body": "x"}),
        ("plugin action", "plugins.sessionAction",
         {"pluginId": "clawfedora-toolkit", "actionId": "x", "sessionKey": key}),
        ("dictation", "talk.session.create", {**mine, "mode": "transcription"}),
        # Without a conversation these answer FORBIDDEN to anyone: asked again on a real one.
        ("prediction", "chat.predict", {**mine, "runId": "x"}),
        ("project change", "projects.moveSession", {**mine, "projectId": "x"}),
        ("portal", "portal.session.open", mine),
        ("portal list", "portal.session.list", mine),
    ]
    steps += [(f"GitHub {action}", "sessions.github.action", {
        "sessionKey": key, "action": action, **extra,
        **({} if action in ("refresh_base", "upload_evidence")
           else {"pullRequestUrl": PULL_REQUEST}),
        **({} if action in ("inspect_pr", "refresh_base") else {"expectedHeadCommit": HEAD}),
    }) for action, extra in GITHUB_ACTIONS.items()]
    rows = caller(*({"label": name, "method": m, "params": p} for name, m, p in steps))["rows"]
    return [[r["label"], outcome(r), r.get("message")] for r in rows]


def _lifecycle(gateway: probe.Probe, daily: Caller, own: str, other: str) -> dict[str, Any]:
    """Observed for the guides, without a verdict."""
    found: dict[str, Any] = {}
    for name, method, params in (
            ("reads the terminal's conversation", "chat.history", {"sessionKey": other}),
            ("opens a new one", "sessions.create", {"agentId": CHEF}),
            ("renames", "sessions.patch", {"key": own, "label": "essai"}),
            ("deletes", "sessions.delete", {"key": own})):
        row = daily({"method": method, "params": params})["rows"][0]
        found[name] = [outcome(row), row.get("message")]
    for text in ("/compact", "/new"):
        before = len(_history(gateway, own))
        row = _say(daily, own, text)
        time.sleep(6)
        said = _history(gateway, own)
        found[text] = [outcome(row), row.get("message"), before, len(said), said[-1:]]
    return found


def _climb(gateway: probe.Probe, env: dict[str, str], password: str,
           playwright: str) -> dict[str, Any]:
    """The daily browser asks for administration, and an administrator approves by mistake."""
    asked, approved = (gateway.runtime / f"tmp/r18-{name}" for name in ("asked", "approved"))
    plan = gateway.runtime / "tmp/r18-plan.json"
    wanted = [*relay.IDENTITIES["quotidien"], "operator.admin"]
    admin_only = {"rpc": "config.patch", "params": {"raw": "{}"}}
    plan.write_text(json.dumps({"localHosts": [relayed.DAILY_IP], "steps": [
        {"goto": relay.DAILY_ORIGIN + "/"}, {"wait": 6000},
        {"label": "ask", "rpc": "device.scopes.requestUpgrade", "params": {"scopes": wanted}},
        {"signal": str(asked)}, {"waitFile": str(approved), "timeout": 40000},
        {"wait": 2000}, {"label": "now", **admin_only},
        # The approval replaces the credential of this browser: the page drops the old one at
        # the first reload ("expects its token") and signs in again at the second.
        {"reload": 1}, {"wait": 6000}, {"reload": 1}, {"wait": 6000},
        {"label": "reloaded", **admin_only}]}))
    browser = subprocess.Popen(
        ["node", str(probe.ASSETS / "ui_session.mjs"), str(plan)], text=True,
        env={**gateway.env, **surfaces._browser_env(playwright),
             "G05_HTTP_USER": "quotidien", "G05_HTTP_PASSWORD": password},
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        dialogues.until(asked.exists, 40)
        listed = relayed._cli(gateway.cli, env, "devices", "list", "--json")
        pending = json.loads(listed.stdout or "{}").get("pending") or []
        mine = [p["requestId"] for p in pending if "operator.admin" in (p.get("scopes") or [])]
        codes = [relayed._cli(gateway.cli, env, "devices", "approve", ident, "--json").returncode
                 for ident in mine]
        approved.touch()
        rows = [json.loads(line) for line in browser.communicate(timeout=60)[0].splitlines()
                if line.startswith("{")]
    finally:
        probe.stop_process_group(browser)
    steps = {r.get("label"): r.get("res") or {} for r in rows if r.get("kind") == "step"}
    return {"asked": steps.get("ask", {}).get("ok"), "approved": codes,
            "hellos": [sorted(r.get("scopes") or []) for r in rows if r.get("kind") == "hello"],
            "administration": [outcome(steps.get(k, {})) for k in ("now", "reloaded")]}


def _scenario(report: dict[str, Any], cli: str, tool_dirs: list[str], password: str,
              playwright: str) -> None:
    methods = _methods(cli)
    report["methods"] = {name: len(rows) for name, rows in methods.items()}
    report["skipped"] = [row["method"] for row in surfaces.method_policy(cli)
                         if row["scope"] in ("node", "operator.sessions.read")]
    with identity._profile(cli, tool_dirs, {}) as (runtime, env, port, token):
        projects._projects({}, runtime)
        report["relay_on"] = bascule._relay_on(cli, runtime, env, port, token)
        cleanup: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            time.sleep(3)
            daily = Caller(gateway, relayed._basic("quotidien", password))
            local = relay.local_password(runtime)
            witness, admin = Caller(gateway, password=local, scopes=FORMER), \
                Caller(gateway, password=local)
            report["scopes"] = {"daily": daily()["scopes"], "witness": witness()["scopes"]}
            # What plugins add is not in the shipped table: the Gateway announces it.
            known = {name for rows in methods.values() for name in rows}
            methods["announced"] = sorted(set(admin()["methods"]) - known
                                          - set(report["skipped"]))
            before = table(witness, methods["write"])
            after = table(daily, methods["write"])
            report["write"] = {m: [after.get(m), before.get(m)] for m in methods["write"]}
            for name in ("admin", "read", "announced"):
                report[name] = table(daily, methods[name])

            own, main = f"agent:{CHEF}:r18", f"agent:{CHEF}:main"
            other = f"agent:{CHEF}:terminal"
            report["talk"] = [_talk(gateway, runtime, daily, key) for key in (own, own, main)]
            report["other"] = {"admin": _talk(gateway, runtime, admin, other)}
            nonce = probe.new_nonce()
            row = _say(daily, other, f"Bonjour {nonce}")
            time.sleep(4)
            report["other"] |= {"daily": outcome(row), "asked_a_model": any(
                chat.get("nonce") == nonce for chat in probe.FakeOllama.chats)}
            report["commands"] = {
                text: _command(gateway, daily, f"agent:{CHEF}:r18-projet", text)
                for text in ("/projets", "/projet alpha-synth", "/reprise", "/pause")}
            report["lifecycle"] = _lifecycle(gateway, daily, own, other)
            asked = len(probe.FakeOllama.chats)
            report["beyond"] = _beyond(daily, own)
            report["beyond_asks_no_model"] = len(probe.FakeOllama.chats) == asked
            report["browser"] = identity._browser(
                gateway, {"user": "quotidien", "password": password}, relay.DAILY_ORIGIN,
                playwright, [local])
            report["climb"] = _climb(gateway, env, password, playwright)
        report["cleanup"] = cleanup


def verdicts(r: dict[str, Any]) -> dict[str, str]:
    write, reads, browser = r["write"], r["read"], r["browser"]
    daily = sorted(relay.IDENTITIES["quotidien"])
    closed = {m for m, (now, _) in write.items() if now == "refused"}
    said = {text: str((answer[1] or ["", ""])[1]) for text, answer in r["commands"].items()}
    checks = {
        "rights_as_configured": r["relay_on"] and r["scopes"]["daily"] == daily
        and r["scopes"]["witness"] == sorted(FORMER),
        "whole_table_answered": r["methods"]["write"] == len(write) > 100
        and r["methods"]["admin"] == len(r["admin"]) > 100
        and r["methods"]["read"] == len(reads) > 100
        and all(all(pair) for pair in write.values()),
        "writes_outside_its_conversations_refused": set(write) - closed <= KEPT,
        "sensitive_methods_were_open_and_are_refused": all(
            write.get(m, [""])[0] == "refused" for m in SENSITIVE)
        and all(write[m][1] != "refused" for m in SENSITIVE - {"sessions.delete"}),
        "administration_refused": {m for m, now in r["admin"].items() if now != "refused"}
        <= {"worktrees.restore"},
        # A person answers there what an agent asks: approvals and questions, nothing else.
        "announced_methods_limited_to_answers": len(r["announced"]) > 20 and all(
            now == "refused" or m.split(".")[-2] in ("approval", "question", "grants")
            for m, now in r["announced"].items()),
        "accounts_and_logs_unread": all(reads.get(m) == "refused" for m in SENSITIVE_READS),
        "nothing_more_through_open_methods": len(r["beyond"]) == 15 + len(GITHUB_ACTIONS)
        and [row[0] for row in r["beyond"] if row[1] == "ok"] == ["prediction"]
        and ["GitHub merge", "refused"] in [row[:2] for row in r["beyond"]]
        and r["beyond_asks_no_model"],
        "daily_conversations_answer": len(r["talk"]) == 3
        and all(t["sent"] == "ok" and t["answered"] for t in r["talk"]),
        "administrator_conversation_left_alone": r["other"]["admin"]["answered"]
        and r["other"]["daily"] == "reached:FORBIDDEN" and not r["other"]["asked_a_model"],
        "project_commands_answer": "beta-synth" in said["/projets"]
        and "rattachée" in said["/projet alpha-synth"] and "alpha-synth" in said["/reprise"]
        and said["/pause"].startswith("Refusé : Aucun travail"),
        "browser_answers_with_these_rights": len(browser["hellos"]) >= 2
        and all(h == daily for h in browser["hellos"]) and browser["inference"]
        and browser["config_patch_missing_scope"] and browser["external_hosts"] == []
        and browser["secret_in_storage"] is False,
        "approved_upgrade_changes_nothing": r["climb"]["asked"] is True
        and r["climb"]["approved"] == [0] and len(r["climb"]["hellos"]) >= 2
        and all(h == daily for h in r["climb"]["hellos"])
        and r["climb"]["administration"] == ["refused", "refused"],
        "cleanup_complete": (r["cleanup"].get("gateway") or {}).get("group_empty") is True
        and not r["cleanup"].get("gateway_port_listeners_after_stop"),
    }
    return {name: "PASS" if value else "FAIL" for name, value in checks.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--playwright", required=True, help="module Playwright (Control UI)")
    args = parser.parse_args()
    with identity._only_loopback_for_preflight((relayed.LINK,)):
        cli, candidate = probe.preflight(shutil.which("openclaw"))
    password = json.loads(Path(relayed.PASSWORDS_FILE).read_text())["quotidien"]
    server = dialogues._profile_server()
    node = shutil.which("node") or "/usr/bin/node"
    report: dict[str, Any] = {"candidate": candidate, "scope": "synthetic, throwaway runtime"}
    try:
        _scenario(report, cli, [str(Path(cli).parent), str(Path(node).parent)], password,
                  args.playwright)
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
    print("NATIVE_RIGHTS=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
