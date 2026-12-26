#!/usr/bin/env python3
"""G05-T5c on the pinned candidate: long native conversations and their summary.

Real Gateway, production configuration, real toolkit and inference gate, scripted Ollama
on loopback, throwaway runtime, synthetic messages. The summary itself is scripted: this
checks who may summarize, when, and what is kept, never how well a real model does it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import sys
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_attachments as attachments  # noqa: E402
import check_native_projects as projects  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.native_admission import inflight  # noqa: E402
from clawfedora.project_worker import worker_lock  # noqa: E402

REPO = probe.REPO
CHEF, DEVOPS = "chef-operations", "ingenieur-devops"
OLLAMA = projects.RecordingOllama
LOG: list[dict[str, Any]] = []  # each request: when, what, and under which admission
HOOKS = ('      api.on("before_compaction", openCompaction);\n',)
# What OpenClaw's own quality check expects of a summary: these headings, in this order.
SECTIONS = ("Goal", "Pending asks", "In progress", "Next", "Done", "Decisions", "Constraints",
            "Exact identifiers", "Unverified")
SUMMARY = "\n".join(
    f"## {name}\n" + ("RESUME-T5C : le service écoute sur le port 8443."
                      if name == "Decisions" else "(none)") for name in SECTIONS)
CHECKPOINT = "Write the context checkpoint for this session now."


def is_summary(messages: list[dict[str, Any]]) -> bool:
    return bool(messages) and CHECKPOINT in str(messages[-1].get("content"))


HOLD = [0.0]  # seconds before the scripted model starts a summary


def scripted(runtime: Path, summary: str = SUMMARY) -> Callable[[Any], str | None]:
    def answer(messages: list[dict[str, Any]]) -> str | None:
        kinds = [str((r or {}).get("kind")) for _p, r in inflight(runtime)]
        LOG.append({"at": round(time.monotonic(), 1), "summary": is_summary(messages),
                    "under": sorted(k for k in kinds if k != "upstream")})
        if is_summary(messages):
            time.sleep(HOLD[0])
            return summary
        return None
    return answer


def tokens(body: dict[str, Any]) -> int:
    return len(json.dumps(body, ensure_ascii=False)) // 4


class Talk(attachments.Session):
    def say(self, key: str, text: str, limit: float = 30) -> dict[str, Any]:
        """One message, until its answer is recorded: the requests it caused, in order."""
        first, seen, start = len(projects.BODIES), len(self.history(key)), time.monotonic()
        logged = len(LOG)
        sent = self.ask("chat.send", {"sessionKey": key, "message": text,
                                      "idempotencyKey": str(uuid.uuid4())})
        deadline, answer = time.monotonic() + limit, ""
        while time.monotonic() < deadline and not answer:
            rows = self.history(key)[seen:]
            answer = " ".join(json.dumps(r.get("content"), ensure_ascii=False)
                              for r in rows if r.get("role") == "assistant"
                              or "could not be sent" in json.dumps(r))
            time.sleep(0.2)
        took = round(time.monotonic() - start, 1)
        time.sleep(0.8)
        bodies = projects.BODIES[first:]
        return {"ok": sent["ok"], "error": sent["error"], "answer": answer[:900], "seconds": took,
                "requests": ["summary" if is_summary(b["messages"]) else "turn" for b in bodies],
                "under": [row["under"] for row in LOG[logged:] if row["summary"]],
                "summary_tools": sum(len(b.get("tools") or []) for b in bodies
                                     if is_summary(b["messages"])),
                "bodies": bodies}

    def long(self, key: str, turns: int = 3, size: int = 9000) -> str:
        """A conversation of several long turns; the first one holds a mark of its own."""
        mark = f"REPERE-{uuid.uuid4().hex[:8]}"
        for number in range(turns):
            head = f"{mark} " if not number else ""
            self.say(key, f"{head}Message {number}. " + "détail du service " * (size // 18))
        return mark

    def texts(self, key: str) -> list[str]:
        return [json.dumps(r.get("content"), ensure_ascii=False) for r in self.history(key)
                if r.get("role") == "user" and "/compact" not in json.dumps(r.get("content"))]

    def settled(self, limit: float = 15) -> float | None:
        """Seconds until no admission is left and the worker lock is free."""
        start = time.monotonic()
        while time.monotonic() - start < limit:
            if not inflight(self.runtime) and probe._lock_is_free(self.runtime):
                return round(time.monotonic() - start, 1)
            time.sleep(0.1)
        return None


def _seen(row: dict[str, Any], mark: str) -> bool:
    return any(mark in json.dumps(b["messages"], ensure_ascii=False) for b in row["bodies"])


def manual(s: Talk) -> dict[str, Any]:
    out: dict[str, Any] = {}
    key, other = s.key(CHEF), s.key(CHEF)
    out["bind"] = s.say(key, "/projet alpha-synth")
    out["other_mark"] = s.long(other, 1)
    mark = s.long(key)
    before, full = s.texts(key), tokens(projects.BODIES[-1])
    out["compact"] = row = s.say(key, "/compact Garde les ports")
    out["settled_after"] = s.settled()
    out["summary_has_history"] = _seen(row, mark)
    out["summary_has_other"] = _seen(row, out["other_mark"])
    out["focus_sent"] = _seen(row, "Garde les ports")
    out["history_kept"] = s.texts(key) == before
    out["next"] = after = s.say(key, "Quel port ?")
    out["next_has_summary"] = _seen(after, "RESUME-T5C")
    # The first message was 9 000 characters; the summary only quotes its beginning.
    out["next_quotes"] = [len(str(m.get("content"))) for b in after["bodies"]
                          for m in b["messages"] if mark in str(m.get("content"))]
    out["tokens_before_after"] = [full, tokens(after["bodies"][-1])]
    # The project stays bound, readable, and the only one.
    out["tool"] = s.turn(key, {"operation": "search", "query": "canari"})
    out["same_project"] = s.say(key, "/projet")
    out["switch"] = s.say(key, "/projet beta-synth")
    out["keep"] = s.say(key, "/garder")
    # A summarized conversation that had no project cannot take one.
    s.long(other, 2)
    out["compact_other"] = s.say(other, "/compact")
    out["bind_after"] = s.say(other, "/projet alpha-synth")
    out["copy_bind"] = s.say(projects._fork(s, other), "/projet alpha-synth")
    out["again"] = s.say(key, "/compact")
    out["blank"] = s.say(s.key(CHEF), "/compact")
    count = len(projects.BODIES)
    out["read_only"] = s.ask("chat.send", {
        "sessionKey": key, "message": "/compact", "idempotencyKey": str(uuid.uuid4())},
        ["operator.read"])
    out["rpc_daily"] = s.ask("sessions.compact", {"key": key})
    time.sleep(1)
    out["refused_requests"] = len(projects.BODIES) - count
    return out


def automatic(s: Talk) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # Grows turn after turn: summarized inside the admitted turn.
    key = s.key(CHEF)
    mark = s.long(key, 1)
    out["during"] = [s.say(key, f"Suite {n}. " + "détail du service " * 500) for n in range(5)]
    out["during_answered"] = all(r["answer"] and "failed" not in r["answer"]
                                 for r in out["during"])
    out["during_history"] = any(mark in t for t in s.texts(key))
    # A reply that fills the context: the host leaves the summary to the next turn.
    key = s.key(CHEF)
    s.long(key, 3)
    logged = len(LOG)
    OLLAMA.prompt_tokens = lambda body: 27000
    out["filled"] = s.say(key, "Tour qui remplit le contexte")
    OLLAMA.prompt_tokens = tokens
    time.sleep(3)
    out["filled_settled"] = s.settled()
    out["after"] = s.say(key, "Message suivant")
    out["after_settled"] = s.settled()
    out["outside"] = [row["under"] for row in LOG[logged:] if row["summary"]]
    # Something else holds the workshop (a project task, a backup).
    before, logged = s.texts(key), len(LOG)
    with worker_lock(s.runtime):
        out["occupied"] = s.say(key, "/compact", 40)
    out["occupied_log"] = LOG[logged:]
    out["occupied_history"] = s.texts(key) == before
    out["all_summaries"] = sum(is_summary(b["messages"]) for b in projects.BODIES)
    return out


def failures(s: Talk) -> dict[str, Any]:
    out: dict[str, Any] = {}
    key = s.key(CHEF)
    mark = s.long(key)
    before = s.texts(key)

    def after(name: str) -> None:
        out[f"{name}_settled"] = s.settled()
        out[f"{name}_history"] = s.texts(key)[:len(before)] == before
        out[f"{name}_next"] = row = s.say(key, f"Encore là ? {name}")
        out[f"{name}_context"] = _seen(row, mark)

    OLLAMA.script = scripted(s.runtime, "")
    out["empty"] = s.say(key, "/compact")
    # At once: the same conversation never waits for the admission to close by itself.
    out["empty_next_now"] = s.say(key, "Toujours là ?")
    after("empty")
    OLLAMA.script = scripted(s.runtime)
    # Another conversation is answering: one generation at a time.
    slow, OLLAMA.chunk_delay = s.key(DEVOPS), 0.25
    out["log_before_busy"] = len(LOG)
    s.ask("chat.send", {"sessionKey": slow, "idempotencyKey": str(uuid.uuid4()),
                        "message": f"Lent {probe.new_nonce()} {probe.STREAM_MARKER}"}, wait=2500)
    OLLAMA.max_active = 0
    out["busy"] = s.say(key, "/compact", 40)
    out["busy_max_active"] = OLLAMA.max_active
    out["busy_log"] = LOG[out["log_before_busy"]:]
    out["busy_settled"] = s.settled()
    # The person presses Stop, while the model has not answered yet.
    key = s.key(CHEF)
    mark = s.long(key)
    before, seen, second = s.texts(key), len(s.history(key)), s.started(CHEF)
    HOLD[0] = 8.0
    first = len(projects.BODIES)

    def stop() -> None:
        rows = s.gateway.ws([
            {"label": "compact", "method": "chat.send", "nonce": "n", "wait": 6000, "params": {
                "sessionKey": key, "message": "/compact", "idempotencyKey": str(uuid.uuid4())}},
            {"label": "stop", "method": "chat.abort", "nonce": "n", "wait": 1500,
             "keepPayload": True, "params": {"sessionKey": key}}], projects.OPERATOR)
        out["abort"] = [r for r in rows if r.get("label") == "stop"]

    thread = threading.Thread(target=stop)
    thread.start()
    while len(projects.BODIES) == first and thread.is_alive():
        time.sleep(0.05)
    out["held"] = [(r or {}).get("kind") for _p, r in inflight(s.runtime)]
    out["foreign"] = surfaces_post()
    out["other_refused"] = s.say(second, "Une autre question")
    thread.join()
    out["stopped"] = {"answer": json.dumps([r.get("content") for r in s.history(key)[seen:]],
                                           ensure_ascii=False)}
    HOLD[0] = 0.0
    after("stopped")
    return out


def limits(s: Talk) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # Asked while the same conversation is answering, on a request that then ends normally.
    key = s.key(CHEF)
    s.long(key)
    seen, logged = len(s.history(key)), len(LOG)
    s.ask("chat.send", {"sessionKey": key, "idempotencyKey": str(uuid.uuid4()),
                        "message": f"Lent {probe.new_nonce()} {probe.STREAM_MARKER}"}, wait=2500)
    s.say(key, "/compact", 1)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline and not any(row["summary"] for row in LOG[logged:]):
        time.sleep(0.3)
    time.sleep(1.5)
    out["same_log"] = [(row["summary"], row["under"]) for row in LOG[logged:]]
    out["same_reply"] = [json.dumps(r.get("content"))[-60:] for r in s.history(key)[seen:]
                         if r.get("role") == "assistant" and r.get("stopReason") == "stop"][:1]
    # The answer given before a summary can still be kept.
    kept = s.key(CHEF)
    s.say(kept, "/projet alpha-synth")
    s.long(kept)
    out["kept_compact"], out["kept"] = s.say(kept, "/compact"), s.say(kept, "/garder")
    # An image already asked about is not shown again; the next one still arrives.
    seer = s.key(CHEF)
    out["image"] = s.attach(seer, "Que montre cette image ?", "png", model=True)
    s.long(seer)
    first = len(projects.BODIES)
    out["image_compact"] = s.say(seer, "/compact")
    out["image_summary"] = s.received(first)
    out["image_next"] = s.attach(seer, "Et celle-ci ?", "jpeg", model=True)
    # A service stop kills the Gateway and its helper together, in the middle of a summary.
    s.long(key, 2)
    HOLD[0], first = 6.0, len(projects.BODIES)
    threading.Thread(target=lambda: s.ask("chat.send", {
        "sessionKey": key, "message": "/compact", "idempotencyKey": str(uuid.uuid4())}),
        daemon=True).start()
    deadline = time.monotonic() + 20
    while len(projects.BODIES) == first and time.monotonic() < deadline:
        time.sleep(0.05)
    out["killed_during"] = [(r or {}).get("kind") for _p, r in inflight(s.runtime)]
    os.killpg(s.gateway.process.pid, signal.SIGKILL)
    out["free_after_kill"], start = None, time.monotonic()
    while out["free_after_kill"] is None and time.monotonic() - start < 20:
        try:
            with worker_lock(s.runtime):
                out["free_after_kill"] = round(time.monotonic() - start, 1)
        except ValueError:
            time.sleep(0.2)
    HOLD[0] = 0.0
    out["left"] = [(r or {}).get("kind") for _p, r in inflight(s.runtime)]
    return out


def surfaces_post() -> dict[str, Any]:
    """A process that is not the Gateway, during a compaction."""
    import http.client

    from clawfedora.inference_gate import LISTEN

    link = http.client.HTTPConnection(*LISTEN, timeout=10)
    link.request("POST", "/api/chat", json.dumps({
        "model": OLLAMA.models[0]["name"], "messages": []}))
    answer = link.getresponse()
    return {"status": answer.status, "body": answer.read(400).decode(errors="replace")}


def witness(s: Talk) -> dict[str, Any]:
    key = s.key(CHEF)
    s.long(key)
    return {"compact": s.say(key, "/compact"), "next": s.say(key, "Encore là ?")}


def _done(row: dict[str, Any]) -> bool:
    return "Compacted (" in row["answer"]


def manual_checks(m: dict[str, Any]) -> dict[str, bool]:
    return {
        "compact_command_summarizes": _done(m["compact"]) and m["summary_has_history"]
        and m["compact"]["under"] == [["compaction"]],
        "summary_has_no_tool": m["compact"]["summary_tools"] == 0,
        "person_focus_is_used": m["focus_sent"],
        "summary_ignores_other_conversations": not m["summary_has_other"],
        "history_stays_readable": m["history_kept"],
        "next_turn_uses_the_summary": m["next_has_summary"]
        and max(m["next_quotes"], default=0) < 7000
        and m["tokens_before_after"][1] < m["tokens_before_after"][0],
        "lock_released_after_summary": m["settled_after"] is not None and m["settled_after"] < 3,
        "project_still_bound": projects.CANARY["alpha-synth"] in m["tool"]["result"]
        and "alpha-synth" in m["same_project"]["answer"],
        "no_other_project": "Refusé" in m["switch"]["answer"]
        and projects.CANARY["beta-synth"] not in m["tool"]["result"],
        "answer_still_kept_in_project": "Refusé" not in m["keep"]["answer"]
        and bool(m["keep"]["answer"]),
        "summarized_conversation_takes_no_project": _done(m["compact_other"])
        and "Refusé" in m["bind_after"]["answer"] and "Refusé" in m["copy_bind"]["answer"],
        "nothing_to_summarize_is_said": bool(m["blank"]["answer"])
        and not m["blank"]["requests"],
        "read_only_client_refused": m["read_only"]["ok"] is False,
        "daily_client_has_no_direct_call": m["rpc_daily"]["ok"] is False
        and m["refused_requests"] == 0,
    }


def automatic_checks(a: dict[str, Any]) -> dict[str, bool]:
    during = [r["requests"] for r in a["during"]]
    return {
        "automatic_summary_has_no_tool": all(
            r["summary_tools"] == 0 for r in [*a["during"], a["after"]]),
        "summary_during_a_turn": any(["native"] in r["under"] for r in a["during"])
        and all(r[-1] == "turn" for r in during)
        and a["during_answered"],
        "automatic_history_stays_readable": a["during_history"],
        "full_context_summarized_by_next_turn": a["outside"] == [["native"]]
        and bool(a["after"]["answer"]) and "failed" not in a["after"]["answer"],
        "refused_while_the_workshop_is_busy": "un autre traitement" in a["occupied"]["answer"]
        and not a["occupied_log"] and a["occupied_history"],
        "lock_released_after_automatic": a["filled_settled"] is not None
        and a["after_settled"] is not None,
    }


def failure_checks(f: dict[str, Any]) -> dict[str, bool]:
    def safe(name: str) -> bool:
        return bool(f[f"{name}_history"] and f[f"{name}_context"] and f[f"{name}_next"]["answer"]
                    and f[f"{name}_settled"] is not None)

    return {
        "empty_summary_changes_nothing": "ompaction failed" in f["empty"]["answer"]
        and safe("empty"),
        "conversation_goes_on_at_once": "G05" in f["empty_next_now"]["answer"],
        "one_generation_at_a_time": f["busy_max_active"] == 1
        and {tuple(u) for u in f["busy"]["under"]} == {("compaction",)},
        "stop_changes_nothing": not _done(f["stopped"]) and safe("stopped"),
        "admission_held_while_summarizing": "compaction" in f["held"],
        "other_process_refused": f["foreign"]["status"] == 400,
        "other_conversation_told_to_wait": "déjà en cours" in f["other_refused"]["answer"],
    }


def limit_checks(x: dict[str, Any]) -> dict[str, bool]:
    return {
        "asked_during_an_answer_waits_for_it": [row[0] for row in x["same_log"]][:1] == [False]
        and [row[1] for row in x["same_log"] if row[0]] == [["compaction"]]
        and bool(x["same_reply"]) and " 39 " in x["same_reply"][0],
        "last_answer_kept_after_summary": _done(x["kept_compact"])
        and "gardée" in x["kept"]["answer"],
        "images_unaffected": len(x["image"]["images"]) == 1 and _done(x["image_compact"])
        and x["image_summary"]["images"] == [] and len(x["image_next"]["images"]) == 1
        and x["image"]["images"] != x["image_next"]["images"],
        "killed_gateway_blocks_nothing": "compaction" in x["killed_during"]
        and x["free_after_kill"] is not None and x["left"] == [],
    }


def witness_checks(w: dict[str, Any]) -> dict[str, bool]:
    return {"witness_refused_without_admission": "génération refusée" in w["compact"]["answer"]
            and not w["compact"]["requests"] and "G05" in w["next"]["answer"]}


STEPS: dict[str, tuple[Callable[[Talk], dict[str, Any]],
                       Callable[[dict[str, Any]], dict[str, bool]]]] = {
    "manual": (manual, manual_checks), "automatic": (automatic, automatic_checks),
    "failures": (failures, failure_checks), "limits": (limits, limit_checks),
    "witness": (witness, witness_checks)}


def _unhook(config: dict[str, Any], runtime: Path) -> None:
    projects._projects(config, runtime)
    plugin = runtime / "runtime/extensions/clawfedora-toolkit/index.mjs"
    source = plugin.read_text()
    for line in HOOKS:
        if source.count(line) != 1:
            raise RuntimeError("hook introuvable : témoin impossible")
        source = source.replace(line, "")
    plugin.unlink()
    plugin.write_text(source)
    plugin.chmod(0o644)


def _drop_bodies(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _drop_bodies(v) for k, v in value.items() if k != "bodies"}
    return [_drop_bodies(v) for v in value] if isinstance(value, list) else value


def run(cli: str, identity: dict[str, Any], steps: list[str]) -> dict[str, Any]:
    OLLAMA.version = str(
        probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    OLLAMA.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)]
    probe.FakeOllama.version, probe.FakeOllama.models = OLLAMA.version, OLLAMA.models
    server = probe.ThreadingHTTPServer(
        ("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    seen: dict[str, Any] = {}
    cleanup: dict[str, dict[str, Any]] = {}
    try:
        for name in steps:
            OLLAMA.prompt_tokens = tokens
            state = cleanup.setdefault(name, {})
            prepare = _unhook if name == "witness" else projects._projects
            with surfaces._gateway(cli, dirs, prepare, state) as (gateway, runtime):
                session = Talk(gateway, runtime)
                session.wait = 300
                OLLAMA.script = scripted(runtime)
                seen[name] = STEPS[name][0](session)
    finally:
        server.shutdown()
    result = {check: projects.probe_verdict(bool(value)) for name in steps
              for check, value in STEPS[name][1](seen[name]).items()}
    result["cleanup_complete"] = projects.probe_verdict(all(
        (item.get("gateway") or {}).get("group_empty") is True
        and not item.get("gateway_port_listeners_after_stop") for item in cleanup.values()))
    seen = _drop_bodies(seen)
    projects._trim(seen)
    return {"candidate": identity, "observed": seen, "cleanup": cleanup, "verdicts": result,
            "toolkit_sha256": hashlib.sha256(
                (REPO / "plugins/clawfedora-toolkit/index.mjs").read_bytes()).hexdigest(),
            "scope": "synthetic conversations, scripted Ollama and summaries, no network, "
                     "throwaway runtime"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", nargs="+", choices=list(STEPS), default=list(STEPS))
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, args.steps)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_COMPACTION=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
