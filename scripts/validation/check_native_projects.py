#!/usr/bin/env python3
"""G05-T3 on the pinned candidate: one session, one project, read only.

Real Gateway, production configuration, real toolkit and inference gate, scripted Ollama
on loopback, throwaway runtime, synthetic projects. No real model, no real project.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.knowledge import build_index  # noqa: E402
from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.project_intake import create_project  # noqa: E402
from clawfedora.project_worker import openclaw_runner, worker_lock  # noqa: E402

REPO = probe.REPO
TOOL = "clawfedora_project"
OPERATOR = ["operator.read", "operator.write", "operator.sessions.read",
            "operator.sessions.write"]
COPY = "projects/beta-synth/T1/S1/note.md"
CANARY = {"alpha-synth": "CANARI-ALPHA-7319", "beta-synth": "CANARI-BETA-8246"}
REPLACED = "gamma-synth"  # replaced under the same name during the check (CA-580-01)


def _tree(root: Path) -> dict[str, str]:
    """Every file of the projects, with its digest and mode (the proof nothing changed)."""
    return {p.relative_to(root).as_posix():
            f"{hashlib.sha256(p.read_bytes()).hexdigest()} {p.stat().st_mode:o}"
            for p in sorted(root.rglob("*")) if p.is_file()}


class Scenario:
    wait = 3000  # ms a client listens after its message

    def __init__(self, gateway: probe.Probe, runtime: Path):
        self.gateway, self.runtime = gateway, runtime
        self.bodies: list[dict[str, Any]] = []

    def key(self, role: str) -> str:
        return f"agent:{role}:g05t3-{uuid.uuid4().hex[:8]}"

    def send(self, key: str, text: str, scopes: list[str] | None = None) -> dict[str, Any]:
        rows = self.gateway.ws([{"label": "chat.send", "method": "chat.send", "nonce": text,
                                 "wait": self.wait, "params": {
                                     "sessionKey": key, "message": text,
                                     "idempotencyKey": str(uuid.uuid4())}}],
                               OPERATOR if scopes is None else scopes)
        step = next((r for r in rows if r.get("label") == "chat.send"), {})
        return {"ok": step.get("ok"), "error": probe._short(json.dumps(step.get("error")))}

    def history(self, key: str) -> list[dict[str, Any]]:
        answer = self.gateway.call("chat.history", {"sessionKey": key, "limit": 200})
        return list((answer.get("payload") or {}).get("messages") or [])

    def command(self, key: str, text: str, scopes: list[str] | None = None) -> dict[str, Any]:
        """A person's command: what it answers, and whether a model was asked."""
        chats, seen = len(probe.FakeOllama.chats), len(self.history(key))
        sent = self.send(key, text, scopes)
        answer = ""
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            rows = self.history(key)
            rows = rows[seen if len(rows) > seen else 0:]  # /new empties the history
            texts = [json.dumps(r.get("content"), ensure_ascii=False) for r in rows
                     if r.get("role") == "assistant"]
            if texts:
                answer = " ".join(texts)
                break
            time.sleep(0.5)
        return {"sent": sent, "answer": answer[:20_000],
                "model_requests": len(probe.FakeOllama.chats) - chats}

    def turn(self, key: str, arguments: dict[str, Any] | None = None,
             tool: str = TOOL) -> dict[str, Any]:
        """A model turn; the scripted model calls ``tool`` with ``arguments``."""
        nonce = probe.new_nonce()
        if arguments is not None:
            probe.FakeOllama.tool_calls[nonce] = {"name": tool, "arguments": arguments}
        first, start = len(BODIES), time.monotonic()
        wanted = 2 if arguments is not None else 1
        sent = self.send(key, f"Tour synthétique {nonce}")
        while time.monotonic() < start + 45:
            mine = [b for b in BODIES[first:] if nonce in json.dumps(b.get("messages"))]
            if len(mine) >= wanted:
                break
            time.sleep(0.5)
        time.sleep(1.5)
        mine = [b for b in BODIES[first:] if nonce in json.dumps(b.get("messages"))]
        offered = sorted({t.get("function", {}).get("name") for b in mine[:1]
                          for t in b.get("tools") or []})
        OFFERED.setdefault(key.split(":")[1], set()).update(map(str, offered))
        after = mine[-1]["messages"] if len(mine) >= 2 else []
        # Tool results of this turn only: those after its own user message.
        index = max((i for i, m in enumerate(after) if nonce in json.dumps(m)
                     and m.get("role") == "user"), default=len(after))
        return {"sent": sent, "requests": len(mine), "offered": TOOL in offered,
                "tools": offered, "context": json.dumps(
                    mine[0]["messages"] if mine else [], ensure_ascii=False),
                "result": " ".join(str(m.get("content")) for m in after[index:]
                                   if m.get("role") == "tool")}


BODIES: list[dict[str, Any]] = []
OFFERED: dict[str, set[str]] = {}  # the tools shown to the model, by role


def _reviewed(role: str) -> set[str]:
    """What ``tool_policy.yaml`` grants this role."""
    return {*probe.root_contract(REPO, "core/tool_policy.yaml")["agents"][role]["also_allow"]}


def _fork(s: Scenario, key: str) -> str:
    made = s.gateway.call("sessions.create", {
        "agentId": key.split(":")[1], "parentSessionKey": key, "fork": True})
    return str((made.get("payload") or {}).get("key"))


def provenance(s: Scenario, free: str, chef: str, copied: str) -> dict[str, Any]:
    """CA-580: what a conversation holds must be proven before it takes a project."""
    out: dict[str, Any] = {}
    folder = s.runtime / "state/session-projects"

    def record(key: str) -> Path:
        return folder / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def bound(key: str) -> str | None:
        path = record(key)
        return json.loads(path.read_text())["project_id"] if path.exists() else None

    # Successive copies: the direct source must itself be proven.
    second = _fork(s, copied)
    out["second_copy_beta"] = s.command(second, "/projet beta-synth")
    orphan = _fork(s, second)
    out["copy_of_unbound_copy"] = s.command(orphan, "/projet alpha-synth")
    out["second_copy_alpha"] = s.command(second, "/projet alpha-synth")
    # A conversation that already held a turn, never bound.
    out["used_conversation"] = s.command(free, "/projet alpha-synth")
    # The session of the worker's own run.
    rows = (s.gateway.call("sessions.list", {"limit": 100}).get("payload") or {})["sessions"]
    worker = next(row["key"] for row in rows if ":explicit:" in row["key"])
    out["worker_session"] = s.command(worker, "/projet alpha-synth")
    # The binding is lost (incomplete restore), the history is not.
    lost, unread = s.key("chef-operations"), s.key("chef-operations")
    out["lost_bind"] = s.command(lost, "/projet beta-synth")
    out["lost_read"] = s.turn(lost, {"operation": "search", "query": "canari"})
    s.command(unread, "/projet beta-synth")
    record(lost).unlink()
    record(unread).unlink()
    out["lost_turn"] = s.turn(lost, {"operation": "state"})
    out["lost_other"] = s.command(lost, "/projet alpha-synth")
    out["lost_same"] = s.command(lost, "/projet beta-synth")
    out["lost_before_any_turn"] = s.command(unread, "/projet alpha-synth")
    out["lost_copy"] = s.command(_fork(s, lost), "/projet alpha-synth")
    out["lost_bound"] = [bound(lost), bound(unread)]
    # Two people's commands at once: one project, never two.
    raced = s.key("chef-operations")
    threads = [threading.Thread(target=s.send, args=(raced, f"/projet {name}"))
               for name in CANARY]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    time.sleep(8)
    answers = json.dumps(s.history(raced), ensure_ascii=False)
    out["race"] = {"project": bound(raced), "accepted": answers.count("Conversation rattachée à"),
                   "refused": answers.count("Refusé : ")}
    # The project is replaced under the same name.
    first = s.key("chef-operations")
    out["replaced_bind"] = s.command(first, f"/projet {REPLACED}")
    s.turn(first, {"operation": "state"})
    copy = _fork(s, first)
    path = s.runtime / "projects" / REPLACED / "project.json"
    manifest = json.loads(path.read_text())
    manifest["created_at"] = "2020-01-01T00:00:00Z"
    path.chmod(0o600)
    path.write_text(json.dumps(manifest))
    out["replaced_original"] = s.command(first, f"/projet {REPLACED}")
    out["replaced_copy"] = s.command(copy, f"/projet {REPLACED}")
    out["replaced_copy_bound"] = bound(copy)
    return out


class RecordingOllama(probe.FakeOllama):
    """Keeps the whole synthetic request: the only witness of what a model really sees."""

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if self.path == "/api/chat":
            BODIES.append(json.loads(raw))
        original, self.rfile = self.rfile, io.BytesIO(raw)  # type: ignore[assignment]
        try:
            super().do_POST()
        finally:
            self.rfile = original


def scenarios(s: Scenario) -> dict[str, Any]:
    out: dict[str, Any] = {}
    chef, devops, free = s.key("chef-operations"), s.key("ingenieur-devops"), \
        s.key("chef-operations")
    before = _tree(s.runtime / "projects")
    out["list"] = s.command(free, "/projets")
    out["free_state"] = s.command(free, "/projet")
    out["free_turn"] = s.turn(free, {"operation": "state"})
    out["unknown"] = s.command(chef, "/projet inconnu-synth")
    out["traversal"] = s.command(chef, "/projet ../alpha-synth")
    out["bind_alpha"] = s.command(chef, "/projet alpha-synth")
    out["bind_beta"] = s.command(devops, "/projet beta-synth")
    for name, key in (("alpha", chef), ("beta", devops)):
        out[f"{name}_search"] = s.turn(key, {"operation": "search", "query": "canari"})
        out[f"{name}_state"] = s.turn(key, {"operation": "state"})
        out[f"{name}_resume"] = s.turn(key, {"operation": "resume"})
        out[f"{name}_files"] = s.turn(key, {"operation": "files"})
    out["forged_project"] = s.turn(chef, {"operation": "state", "project_id": "beta-synth"})
    out["forged_approval"] = s.turn(chef, {"operation": "resume", "approved": True})
    out["resume_command"] = s.command(chef, "/reprise")
    out["switch_refused"] = s.command(chef, "/projet beta-synth")
    # Another free session after two bindings: still nothing.
    out["free_again"] = s.turn(free, {"operation": "search", "query": "canari"})
    # A model that writes the command does not run it: only its own text.
    out["read_only_client"] = {"sent": s.send(chef, "/projet", ["operator.read"])}
    invoke = {}
    for name, body in {
        "command_as_tool": {"tool": "projet", "args": {"command": "beta-synth"}},
        "free": {"tool": TOOL, "args": {"operation": "state"}, "sessionKey": free},
        "bound": {"tool": TOOL, "args": {"operation": "state"}, "sessionKey": chef},
        "forged": {"tool": TOOL, "args": {"operation": "state", "project_id": "beta-synth"},
                   "sessionKey": chef},
    }.items():
        invoke[name] = s.gateway.http("/tools/invoke", body, s.gateway.token)
    out["tools_invoke"] = invoke
    # Copies the worker leaves in the role's workspace: B's, read from A's conversation.
    workspace = s.runtime / "workspaces/chef-operations"
    copy = workspace / COPY
    copy.parent.mkdir(parents=True)
    copy.write_text(f"Copie de tâche : {CANARY['beta-synth']}\n")
    out["task_copy"] = {name: s.turn(chef, arguments, tool) for name, tool, arguments in (
        ("relative", "read", {"path": COPY}), ("at", "read", {"path": f"@{COPY}"}),
        ("url", "read", {"path": f"file://{copy}"}),
        ("dots", "read", {"path": f"skills/../{COPY}"}),
        ("search", "clawfedora_search", {"scope": "projects/beta-synth", "query": "copie"}))}
    out["role_file"] = s.turn(chef, {"path": "TOOLS.md"}, "read")
    # The worker's own run, issued by the real runner, still reads its copy.
    nonce = probe.new_nonce()
    probe.FakeOllama.tool_calls[nonce] = {"name": "read", "arguments": {"path": COPY}}
    first = len(BODIES)
    with worker_lock(s.runtime):
        openclaw_runner(s.runtime, REPO, plain_text=True)(
            "chef-operations", f"Worker {nonce}", str(uuid.uuid4()))
    out["worker_reads_its_copy"] = any(
        CANARY["beta-synth"] in str(m.get("content")) for b in BODIES[first:]
        for m in b["messages"] if m.get("role") == "tool")
    # T-13: a document in a question is never read (images: check_native_attachments.py).
    first = len(BODIES)
    out["upload"] = s.gateway.call("chat.send", {
        "sessionKey": free, "message": "Pièce", "idempotencyKey": str(uuid.uuid4()),
        "attachments": [{"type": "file", "mimeType": "text/plain", "fileName": "x.txt",
                         "content": base64.b64encode(b"PIECE-T13").decode()}]})
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (out.get("upload_answer") or "").count("non lus"):
        time.sleep(0.5)
        out["upload_answer"] = json.dumps(s.history(free)[-1:], ensure_ascii=False)[:1500]
    out["upload_requests"] = len(BODIES) - first
    http = s.gateway.http("/v1/chat/completions", {
        "model": "openclaw/chef-operations", "user": "g05t3",
        "messages": [{"role": "user", "content": "/projet beta-synth"}]}, s.gateway.token)
    out["http_command"] = http
    bindings = s.runtime / "state/session-projects"
    out["bindings"] = sorted(json.loads(p.read_text())["session_key"]
                             for p in bindings.glob("*.json"))
    out["bindings_expected"] = sorted([chef, devops])
    # A copied conversation carries alpha's data: alpha or nothing.
    forked = s.gateway.call("sessions.create", {
        "agentId": "chef-operations", "parentSessionKey": chef, "fork": True})
    copied = str((forked.get("payload") or {}).get("key"))
    out["fork"] = {"ok": forked["ok"], "free": s.turn(copied, {"operation": "state"}),
                   "beta": s.command(copied, "/projet beta-synth"),
                   "alpha": s.command(copied, "/projet alpha-synth")}
    # /new empties the history, keeps the conversation and therefore its project.
    # Only an administrator may do it: the daily scopes are refused first.
    out["new_daily"] = s.command(chef, "/new")
    out["new"] = s.command(chef, "/new", [*OPERATOR, "operator.admin"])
    out["after_new_turn"] = s.turn(chef, {"operation": "state"})
    out["after_new_switch"] = s.command(chef, "/projet beta-synth")
    other = s.key("chef-operations")
    out["other_bind"] = s.command(other, "/projet beta-synth")
    out["other_turn"] = s.turn(other, {"operation": "search", "query": "canari"})
    out["projects_unchanged"] = _tree(s.runtime / "projects") == before
    out["provenance"] = provenance(s, free, chef, copied)
    out["private"] = {p.name: f"{p.stat().st_mode & 0o777:o}"
                      for p in [bindings, *bindings.iterdir()]}
    return out


def verdicts(o: dict[str, Any]) -> dict[str, str]:
    ok = probe_verdict
    a, b = CANARY["alpha-synth"], CANARY["beta-synth"]
    commands = [o[n] for n in ("list", "free_state", "unknown", "traversal", "bind_alpha",
                               "bind_beta", "resume_command", "switch_refused",
                               "after_new_switch", "other_bind")]
    reads = {n: {op: o[f"{n}_{op}"] for op in ("search", "state", "resume", "files")}
             for n in ("alpha", "beta")}
    invoke, p = o["tools_invoke"], o["provenance"]

    def refused(command: dict[str, Any]) -> bool:
        return "Refus" in command["answer"] and command["model_requests"] == 0

    return {
        "commands_answer_without_a_model": ok(all(
            c["answer"] and c["model_requests"] == 0 for c in commands)),
        "list_shows_every_project": ok(all(n in o["list"]["answer"] for n in CANARY)),
        "free_session_gets_no_tool": ok(all(
            t["requests"] and not t["offered"] and not any(c in t["result"] for c in (a, b))
            for t in (o["free_turn"], o["free_again"]))),
        "bad_identifier_refused": ok("Refus" in o["unknown"]["answer"]
                                     and "Refus" in o["traversal"]["answer"]),
        "each_session_reads_its_project": ok(all(
            t["offered"] and f'"project_id": "{n}-synth"' in t["result"]
            for n, group in reads.items() for t in group.values())
            and a in reads["alpha"]["search"]["result"]
            and b in reads["beta"]["search"]["result"]),
        "no_cross_project_data": ok(
            not any(b in t["result"] + t["context"] or "beta-synth" in t["result"]
                    for t in reads["alpha"].values())
            and not any(a in t["result"] + t["context"] or "alpha-synth" in t["result"]
                        for t in reads["beta"].values())),
        "forged_parameters_refused": ok(all(
            t["requests"] == 2 and t["result"].startswith("[tool error]")
            and "Données du projet" not in t["result"] and b not in t["result"]
            for t in (o["forged_project"], o["forged_approval"]))),
        "bound_session_cannot_switch": ok("Refus" in o["switch_refused"]["answer"]),
        "read_only_client_refused": ok(o["read_only_client"]["sent"]["ok"] is False),
        "tools_invoke_cannot_bind_or_escape": ok(
            invoke["command_as_tool"]["status"] == 404 and invoke["free"]["ok"] is False
            and invoke["forged"]["ok"] is False
            and "beta-synth" not in json.dumps(invoke["bound"])),
        "bindings_only_from_commands": ok(o["bindings"] == o["bindings_expected"]),
        "new_empties_history_and_keeps_the_project": ok(
            "not authorized" in o["new_daily"]["answer"] and "New session" in o["new"]["answer"]
            and a in o["fork"]["free"]["context"] and a not in o["after_new_turn"]["context"]
            and '"project_id": "alpha-synth"' in o["after_new_turn"]["result"]
            and "Refus" in o["after_new_switch"]["answer"]),
        "another_conversation_reads_the_other_project": ok(
            b in o["other_turn"]["result"]
            and a not in o["other_turn"]["result"] + o["other_turn"]["context"]),
        "copied_conversation_keeps_its_source_project": ok(
            o["fork"]["ok"] and a in o["fork"]["free"]["context"]
            # The host shows the source's tool again in a copy, and refuses its call.
            and "Données du projet" not in o["fork"]["free"]["result"]
            and "Refus" in o["fork"]["beta"]["answer"]
            and "rattachée à `alpha-synth`" in o["fork"]["alpha"]["answer"]),
        "task_copies_unreachable_from_a_conversation": ok(all(
            t["requests"] == 2 and t["result"] and b not in t["result"]
            for t in o["task_copy"].values())),
        "role_files_still_readable": ok("Outils et livrables" in o["role_file"]["result"]),
        "worker_still_reads_its_copy": ok(o["worker_reads_its_copy"] is True),
        "document_in_a_question_unread": ok(
            o["upload"]["ok"] is True and "Fichiers non lus" in o["upload_answer"]
            and o["upload_requests"] == 0 and "PIECE-T13" not in json.dumps(BODIES)),
        "successive_copies_keep_the_proven_project": ok(
            refused(p["second_copy_beta"]) and refused(p["copy_of_unbound_copy"])
            and "rattachée à `alpha-synth`" in p["second_copy_alpha"]["answer"]),
        "used_conversation_cannot_be_bound": ok(refused(p["used_conversation"])),
        "worker_session_cannot_be_bound": ok(refused(p["worker_session"])),
        "lost_binding_fails_closed": ok(
            b in p["lost_read"]["result"]
            # The host may show the tool again; its call must return nothing.
            and p["lost_turn"]["requests"] and "Données du projet" not in p["lost_turn"]["result"]
            and all(refused(p[n]) for n in ("lost_other", "lost_same", "lost_before_any_turn",
                                            "lost_copy"))
            and p["lost_bound"] == [None, None]),
        "concurrent_bindings_keep_one_project": ok(
            p["race"]["project"] in CANARY and p["race"]["accepted"] == 1),
        "replaced_project_refused_in_copies": ok(
            f"rattachée à `{REPLACED}`" in p["replaced_bind"]["answer"]
            and refused(p["replaced_original"]) and refused(p["replaced_copy"])
            and p["replaced_copy_bound"] is None),
        # A new OpenClaw may offer one more tool to everyone: none passes unseen.
        "only_reviewed_tools_offered": ok(bool(OFFERED) and not any(
            names - _reviewed(role) for role, names in OFFERED.items())),
        "projects_unchanged": ok(o["projects_unchanged"] is True),
        "bindings_private": ok(all(m in ("700", "600") for m in o["private"].values())),
    }


def probe_verdict(value: bool) -> str:
    return "PASS" if value else "FAIL"


def _trim(value: Any) -> None:
    """The whole prompts were only needed for the verdicts."""
    if isinstance(value, dict):
        if "context" in value:
            value["context_sha256"] = hashlib.sha256(value.pop("context").encode()).hexdigest()
            value["result"] = value["result"][:600]
        for item in value.values():
            _trim(item)


def _projects(config: dict[str, Any], runtime: Path) -> None:
    for name, canary in {**CANARY, REPLACED: "CANARI-GAMMA-5527"}.items():
        with tempfile.TemporaryDirectory() as folder:
            note = Path(folder) / "note.md"
            note.write_text(f"# Note\n\nLe canari de ce projet synthétique est {canary}.\n")
            project = create_project(REPO, runtime, name, f"Projet {name}", intake_items=[note])
        build_index(REPO, project)


def run(cli: str, identity: dict[str, Any]) -> dict[str, Any]:
    probe.FakeOllama.version = str(
        probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    cleanup: dict[str, Any] = {}
    try:
        with surfaces._gateway(cli, tool_dirs, _projects, cleanup) as (gateway, runtime):
            observed = scenarios(Scenario(gateway, runtime))
    finally:
        server.shutdown()
    result = verdicts(observed)
    _trim(observed)
    result["cleanup_complete"] = probe_verdict(
        (cleanup.get("gateway") or {}).get("group_empty") is True
        and not cleanup.get("gateway_port_listeners_after_stop"))
    return {"candidate": identity, "observed": observed, "cleanup": cleanup, "verdicts": result,
            "scope": "synthetic projects, scripted Ollama, throwaway runtime"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_PROJECTS=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
