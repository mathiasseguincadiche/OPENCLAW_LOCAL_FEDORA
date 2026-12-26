#!/usr/bin/env python3
"""G05-T4b on the pinned candidate: dialogues, terminal, restart, backup and restore.

Real Gateway, production configuration, real toolkit and inference gate, the real OpenClaw
TUI in a pseudo-terminal, scripted Ollama on loopback, throwaway runtime, synthetic
projects. No real model, no systemd: a restart here stops and starts the Gateway process.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import pty
import re
import select
import shutil
import struct
import subprocess
import sys
import termios
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_projects as projects  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import atelier_chat, atelier_history, chat_artifacts, inference_gate  # noqa: E402
from clawfedora.backup_acceptance import verify_backup_restore  # noqa: E402
from clawfedora.file_artifacts import produce  # noqa: E402
from clawfedora.lifecycle import (  # noqa: E402
    BACKUP_ROOTS,
    create_backup,
    model_plan,
    restore_backup,
)
from clawfedora.native_admission import inflight, lock_holder  # noqa: E402
from clawfedora.project_worker import worker_lock  # noqa: E402

CHEF, OTHER = "chef-operations", "architecte-solutions"
ESC, NEWLINE = "\x1b", "\n"
_ANSI = re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?<>=]*[ -/]*[@-~]|\x1b.")


def until(test: Callable[[], Any], budget: float = 30, step: float = 0.25) -> Any:
    deadline = time.monotonic() + budget
    while not (value := test()) and time.monotonic() < deadline:
        time.sleep(step)
    return value


class Terminal:
    """The real ``openclaw tui`` in a pseudo-terminal, as a person has it."""

    def __init__(self, gateway: probe.Probe, *args: str):
        self.fd, child = pty.openpty()
        fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", 60, 200, 0, 0))
        self.process = subprocess.Popen(
            [gateway.cli, "tui", *args], stdin=child, stdout=child, stderr=child,
            env={**gateway.env, "TERM": "xterm-256color"}, cwd=probe.AGENT_CWD,
            start_new_session=True)
        os.close(child)
        self.raw = b""

    def screen(self, since: int = 0) -> str:
        while select.select([self.fd], [], [], 0)[0]:
            try:
                self.raw += os.read(self.fd, 65536)
            except OSError:
                break
        return _ANSI.sub(b"", self.raw[since:]).decode("utf-8", "replace")

    def wait(self, *words: str, since: int = 0, budget: float = 30) -> bool:
        return bool(until(lambda: all(w in self.screen(since) for w in words), budget))

    def type(self, text: str) -> int:
        """Type a message and send it; the position the answer is read from."""
        os.write(self.fd, text.encode())
        until(lambda: False, 0.6)  # the editor and its suggestions settle
        self.screen()
        mark = len(self.raw)
        os.write(self.fd, b"\r")
        return mark

    def press(self, key: str) -> int:
        self.screen()
        mark = len(self.raw)
        os.write(self.fd, key.encode())
        return mark

    def close(self) -> dict[str, Any]:
        self.screen()
        done = probe.stop_process_group(self.process, timeout=5)
        os.close(self.fd)
        return done


@contextlib.contextmanager
def terminal(gateway: probe.Probe, *args: str) -> Iterator[Terminal]:
    opened = Terminal(gateway, *args)
    try:
        yield opened
    finally:
        opened.close()


def _cli(gateway: probe.Probe, *args: str, timeout: int = 60) -> dict[str, Any]:
    done = subprocess.run([gateway.cli, *args], env=gateway.env, cwd=probe.AGENT_CWD,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=timeout, check=False)
    return {"code": done.returncode, "out": done.stdout, "err": done.stderr}


def _chats(nonce: str) -> list[dict[str, Any]]:
    return [c for c in probe.FakeOllama.chats if c.get("nonce") == nonce]


def _context(nonce: str) -> str:
    """The messages sent to the model for the turn of this nonce."""
    bodies = [b for b in projects.BODIES if probe.turn_nonce(b.get("messages")) == nonce]
    return json.dumps(bodies[0]["messages"], ensure_ascii=False) if bodies else ""


def _texts(rows: list[dict[str, Any]]) -> list[list[str]]:
    out = []
    for row in rows:
        content = row.get("content")
        text = content if isinstance(content, str) else "".join(
            str(p.get("text", "")) for p in content or [] if isinstance(p, dict))
        out.append([str(row.get("role")), text])
    return out


def _free(runtime: Path, budget: float = 40) -> bool:
    return bool(until(lambda: lock_holder(runtime) is None and not inflight(runtime), budget))


def pairing(gateway: probe.Probe) -> dict[str, Any]:
    """A new terminal waits for an explicit approval, then stays approved."""
    out: dict[str, Any] = {}
    with terminal(gateway, "--session", f"agent:{CHEF}:t4b-pair") as tui:
        out["asked"] = tui.wait("device pairing required")
        mark = tui.type("Avant approbation " + probe.new_nonce())
        out["not_sent"] = tui.wait("message not sent", since=mark, budget=10)
        out["model_requests"] = len(probe.FakeOllama.chats)
        listed = json.loads(_cli(gateway, "devices", "list", "--json")["out"])
        out["pending"] = [{k: d.get(k) for k in ("clientId", "role", "scopes")}
                          for d in listed["pending"]]
        out["approved"] = _cli(gateway, "devices", "approve",
                               listed["pending"][0]["requestId"])["code"]
        out["connected"] = tui.wait("gateway connected", budget=40)
    return out


def dialogue(s: projects.Scenario) -> dict[str, Any]:
    """U01, U02, U11 and T-07 from the terminal."""
    out: dict[str, Any] = {}
    g, runtime = s.gateway, s.runtime
    first, second = f"agent:{CHEF}:t4b-un", f"agent:{OTHER}:t4b-deux"
    with terminal(g, "--session", first) as tui:
        out["connected"] = tui.wait("gateway connected", budget=40)
        ask = probe.new_nonce()
        mark = tui.type(f"Question {ask}")
        out["answered"] = tui.wait(f"G05 réponse {ask}", since=mark)
        out["admitted"] = [c["worker_lock_free"] for c in _chats(ask)]
        # A long answer appears while it is written, then Esc stops it.
        _free(runtime)
        slow = probe.new_nonce()
        mark = tui.type(f"Long {slow} {probe.STREAM_MARKER}")
        out["progressive"] = tui.wait(f"G05 flux {slow} 2 ", since=mark)
        out["progressive_before_end"] = bool(_chats(slow)) and _chats(slow)[0]["chunks_sent"] < 40
        mark = tui.press(ESC)
        out["stop_shown"] = tui.wait("aborted", since=mark, budget=15)
        out["upstream_closed"] = bool(until(lambda: _chats(slow)[0]["interrupted"], 15))
        out["chunks_at_stop"] = _chats(slow)[0]["chunks_sent"]
        out["free_after_stop"] = _free(runtime)
        rows = _texts(s.history(first))
        out["partial_kept"] = any(r == "assistant" and f"G05 flux {slow}" in t for r, t in rows)
        out["partial_whole"] = any(f"G05 flux {slow} 39" in t for _, t in rows)
        # The work of someone else holds the machine: refused, and said.
        busy = probe.new_nonce()
        with worker_lock(runtime):
            mark = tui.type(f"Pendant {busy}")
            out["busy_shown"] = tui.wait("ClawFedora", since=mark, budget=20)
            until(lambda: False, 2)
        out["busy_screen"] = probe._short(tui.screen(mark), 600)
        out["busy_requests"] = len(_chats(busy))
        _free(runtime)
        # Another role: another conversation, nothing of the first one.
        mark = tui.type(f"/agent {OTHER}")
        out["role_changed"] = tui.wait(f"session agent:{OTHER}", since=mark)
        mark = tui.type("/session " + second)
        tui.wait(second, since=mark)
        role = probe.new_nonce()
        mark = tui.type(f"Autre rôle {role}")
        out["role_answered"] = tui.wait(f"G05 réponse {role}", since=mark)
        out["role_context_clean"] = ask not in _context(role) and role in _context(role)
        # Back to the first one: its own history, not the other's.
        _free(runtime)
        mark = tui.type("/session " + first)
        out["history_shown"] = tui.wait(f"G05 réponse {ask}", since=mark)
        back = probe.new_nonce()
        mark = tui.type(f"Retour {back}")
        tui.wait(f"G05 réponse {back}", since=mark)
        out["same_context_back"] = ask in _context(back) and role not in _context(back)
        _free(runtime)
        mark = tui.type("/new")
        tui.wait("session agent:", since=mark)
        fresh = probe.new_nonce()
        mark = tui.type(f"Nouveau {fresh}")
        out["new_answered"] = tui.wait(f"G05 réponse {fresh}", since=mark)
        out["new_context_clean"] = bool(_context(fresh)) and ask not in _context(fresh)
        _free(runtime)
        # The terminal goes away while an answer is written: the answer is not lost, the
        # machine is given back, nothing is sent twice.
        mark = tui.type("/session " + first)
        tui.wait(f"G05 réponse {back}", since=mark)
        gone = probe.new_nonce()
        tui.type(f"Coupé {gone} {probe.STREAM_MARKER}")
        until(lambda: _chats(gone) and _chats(gone)[0]["chunks_sent"] > 3, 20)
    out["free_after_disconnect"] = _free(runtime)
    out["disconnect_requests"] = len(_chats(gone))
    out["disconnect_interrupted"] = _chats(gone)[0]["interrupted"] if _chats(gone) else None
    out["disconnect_answer_whole"] = any(
        f"G05 flux {gone} 39" in t for r, t in _texts(s.history(first)) if r == "assistant")
    out["sessions"] = [first, second]
    return out


def commands(s: projects.Scenario) -> dict[str, Any]:
    """U11: the terminal has the same commands, the same refusals, the same approval."""
    out: dict[str, Any] = {}
    runtime, g = s.runtime, s.gateway
    key = f"agent:{CHEF}:t4b-commandes"
    with terminal(g, "--session", key) as tui:
        tui.wait("gateway connected", budget=40)
        before = len(probe.FakeOllama.chats)
        mark = tui.type("/projets")
        out["projects_listed"] = tui.wait("alpha-synth", "beta-synth", since=mark)
        mark = tui.type("/etat")
        out["state_shown"] = tui.wait("Porte d'inférence", "Mode privé", since=mark)
        mark = tui.type("/lancer")
        out["unbound_refused"] = tui.wait("aucun projet n'est rattaché", since=mark)
        mark = tui.type(f"/creer Terminal synthétique{NEWLINE}Installer un service de test.")
        out["code_given"] = tui.wait("/approuver creation", since=mark)
        found = re.search(r"/approuver creation ([A-Z0-9]{4})", tui.screen(mark))
        folder = runtime / "projects"
        names = {p.name for p in folder.iterdir()}
        mark = tui.type("/approuver creation ZZZZ")
        out["wrong_code_refused"] = tui.wait("Refusé", since=mark) and names == {
            p.name for p in folder.iterdir()}
        mark = tui.type(f"/approuver creation {found.group(1) if found else ''}")
        out["created"] = bool(until(lambda: {p.name for p in folder.iterdir()} - names, 20))
        out["model_requests"] = len(probe.FakeOllama.chats) - before
        mark = tui.type("/projet")
        out["bound"] = tui.wait("Terminal synthétique", since=mark)
        # A code obtained by a person, then sent as the message of an agent turn.
        mark = tui.type("/session agent:" + CHEF + ":t4b-second")
        tui.wait("t4b-second", since=mark)
        mark = tui.type(f"/creer Second projet{NEWLINE}Une autre demande.")
        tui.wait("/approuver creation", since=mark)
        found = re.search(r"/approuver creation ([A-Z0-9]{4})", tui.screen(mark))
    names = {p.name for p in folder.iterdir()}
    turn = _cli(g, "agent", "--agent", CHEF, "--session-key", f"agent:{CHEF}:t4b-second",
                "--message", f"/approuver creation {found.group(1) if found else ''}",
                "--json", timeout=90)
    out["agent_approval_done"] = bool(found) and turn["code"] == 0 and "G05 réponse" in turn["out"]
    # In a real terminal: without one it stops earlier, for that reason only.
    with terminal(g, "--local") as local:
        out["local_refused"] = local.wait("exclusive offline state") and bool(
            until(lambda: local.process.poll(), 20))
    out["nothing_created"] = names == {p.name for p in folder.iterdir()}
    out["session"] = key
    _free(runtime)
    return out


def opening(s: projects.Scenario) -> dict[str, Any]:
    """A conversation opened in the page: OpenClaw asks the model for its title at the same
    time as the first question. The question is the one served, every time."""
    gates, bodies = len(probe.GATE_DECISIONS), len(projects.BODIES)
    answered = []
    for _ in range(5):
        made = s.gateway.call("sessions.create", {"agentId": CHEF})
        key = str((made.get("payload") or {}).get("key"))
        answered.append(":dashboard:" in key and s.turn(key)["requests"] == 1)
        _free(s.runtime)
    return {"first_questions": answered,
            "titles_refused": sum(1 for g in probe.GATE_DECISIONS[gates:]
                                  if g.get("reason") == inference_gate.TITLE),
            "titles_written": sum("conversationLabelSource" in json.dumps(b.get("messages"))
                                  for b in projects.BODIES[bodies:])}


def flood(s: projects.Scenario) -> dict[str, Any]:
    """T-07: messages sent faster than answers; then answers that do not end well."""
    out: dict[str, Any] = {}
    key = s.key(CHEF)
    out["opened"] = s.turn(key)["requests"] == 1
    _free(s.runtime)
    projects.RecordingOllama.max_active = 0
    nonces = [probe.new_nonce() for _ in range(6)]
    # The first answer is still being written when the five others arrive.
    texts = [f"Rafale {n}" + (f" {probe.STREAM_MARKER}" if i == 0 else "")
             for i, n in enumerate(nonces)]
    rows = s.gateway.ws([{"label": f"chat.send{i}", "method": "chat.send", "nonce": n,
                          "params": {"sessionKey": key, "message": text,
                                     "idempotencyKey": str(uuid.uuid4())}}
                         for i, (n, text) in enumerate(zip(nonces, texts, strict=True))],
                        projects.OPERATOR)
    out["accepted"] = sum(1 for r in rows if r.get("kind") == "step" and r.get("ok"))
    until(lambda: all(n in json.dumps(s.history(key)) for n in nonces), 30, 1)
    out["free_after"] = _free(s.runtime)
    kept = _texts(s.history(key))
    out["each_message_once"] = [sum(t.count(n) for r, t in kept if r == "user")
                                for n in nonces]
    out["max_active"] = projects.RecordingOllama.max_active
    # The same message sent again by a client that did not see the answer.
    again, ident = probe.new_nonce(), str(uuid.uuid4())
    step = {"method": "chat.send", "nonce": again, "wait": 3000, "params": {
        "sessionKey": key, "message": f"Répété {again}", "idempotencyKey": ident}}
    s.gateway.ws([{"label": "a", **step}, {"label": "b", **step}], projects.OPERATOR)
    _free(s.runtime)
    out["repeated_requests"] = len(_chats(again))
    return out


def endings(s: projects.Scenario) -> dict[str, Any]:
    """T-07: an answer cut at the length limit, or by a broken connection, says so."""
    out: dict[str, Any] = {}
    for name, mention in (("length", "Réponse incomplète"), ("cut", "Réponse interrompue"),
                          ("stop", None)):
        nonce, key = probe.new_nonce(), s.key(CHEF)
        probe.FakeOllama.endings[nonce] = name
        s.send(key, f"Fin {nonce}")
        until(lambda k=key: any(r == "assistant" for r, _ in _texts(s.history(k))), 30, 1)
        # A failed generation is tried again by the host, later and later: "ends well"
        # the next time, as a restarted Ollama would.
        probe.FakeOllama.endings.pop(nonce)
        if name == "cut":
            until(lambda k=key, n=nonce: _texts(s.history(k))[-1][1].strip()
                  == f"G05 réponse {n}", 30, 1)
        rows = [t for r, t in _texts(s.history(key)) if r == "assistant"]
        out[name] = {
            "first_marked": bool(rows) and bool(mention) and str(mention) in rows[0],
            "last_marked": bool(rows) and "⚠" in rows[-1], "answers": len(rows),
            "requests": len(_chats(nonce)), "free_after": _free(s.runtime)}
        if name == "length":
            with terminal(s.gateway, "--session", key) as tui:
                out[name]["terminal_shows"] = tui.wait(str(mention), budget=40)
    return out


def _profile_server() -> probe.ThreadingHTTPServer:
    probe.FakeOllama.version = str(
        probe.root_contract(probe.REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(probe.REPO)]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _atelier_chats(runtime: Path) -> dict[str, Any]:
    """Two synthetic conversations of the Atelier: one with a real file, one stopped."""
    produce(runtime / "workspaces" / CHEF, CHEF, {
        "format": "markdown", "filename": "note.md", "content": "# Note\n\nSynthétique.\n"})
    files = chat_artifacts.references(runtime, CHEF, set())[:1]
    for title, pending in (("Discussion synthétique", None),
                           ("Tour incertain", atelier_chat.pending_intent("À ne pas rejouer"))):
        document = atelier_chat.create(runtime, None, CHEF)
        document |= {"title": title, "pending": pending, "messages": [
            {"role": "user", "content": "Une question"},
            {"role": "assistant", "content": "/approuver creation ABCD ![x](http://x.invalid)",
             **({} if pending else {"artifacts": files})}]}
        atelier_chat._save(runtime, document)
    return document


def _history_limits(runtime: Path, waiting: dict[str, Any]) -> dict[str, Any]:
    """CA-582: an earlier state never shortens the archive; a turn and an export exclude."""
    out: dict[str, Any] = {}
    atelier_chat._save(runtime, waiting | {"pending": None})
    earlier = atelier_history.export(runtime)
    kept = json.loads((runtime / atelier_history.ARCHIVE / f"{waiting['id']}.json").read_text())
    out["earlier_state"] = [earlier["verdict"], kept["pending"] == waiting["pending"]]
    atelier_chat._save(runtime, waiting)
    try:
        with atelier_chat.turn_lock(runtime, waiting["id"]):
            atelier_history.export(runtime)
    except ValueError as exc:
        out["during_a_turn"] = str(exc)
    return out


def _state(s: projects.Scenario, bound: str) -> dict[str, Any]:
    """What a person finds again in a conversation bound to a project."""
    history = _texts(s.history(bound))
    return {"history": history,
            "project": "alpha-synth" in s.command(bound, "/projet")["answer"]}


def _same(before: dict[str, Any], after: dict[str, Any]) -> bool:
    """Nothing lost, nothing doubled: only the question ``_state`` itself asked is new."""
    old, new = before["history"], after["history"]
    return (bool(old) and before["project"] and after["project"]
            and new[:len(old)] == old and len(new) == len(old) + 2)


def _swap(runtime: Path, restored: Path) -> None:
    """The operator puts the restored trees in place of the lost ones."""
    for name in BACKUP_ROOTS:
        shutil.rmtree(runtime / name, ignore_errors=True)
        if (restored / name).exists():
            (runtime / name).parent.mkdir(parents=True, exist_ok=True)
            (restored / name).rename(runtime / name)


def restart(s: projects.Scenario) -> dict[str, Any]:
    """T-23, T-14: restart, backup, loss, restore. No systemd here: the process is stopped
    as its unit would stop it (SIGTERM to its group), then started again."""
    out: dict[str, Any] = {}
    g, runtime = s.gateway, s.runtime
    bound, draft = f"agent:{CHEF}:t4b-suivi", f"agent:{CHEF}:t4b-brouillon"
    out["bound"] = "alpha-synth" in s.command(bound, "/projet alpha-synth")["answer"]
    ask = s.turn(bound, {"operation": "state"})
    out["project_read"] = "alpha-synth" in ask["result"]
    code = re.search(r"/approuver creation ([A-Z0-9]{4})", s.command(
        draft, "/creer Projet en attente\nUne demande synthétique.")["answer"])
    out["code_pending"] = bool(code)
    waiting = _atelier_chats(runtime)
    _free(runtime)
    before = _state(s, bound)
    first_stop = probe.stop_process_group(g.process)
    out["stopped"] = first_stop["group_empty"] and not first_stop["forced_kill"]
    asked = len(probe.FakeOllama.chats)
    with probe.gateway(g.cli, runtime, g.env, g.port, g.token, {}) as again:
        after = projects.Scenario(again, runtime)
        out["same_after_restart"] = _same(before, _state(after, bound))
        out["restart_asks_no_model"] = len(probe.FakeOllama.chats) == asked
        nonce = after.turn(bound)
        out["continues_after_restart"] = nonce["requests"] == 1 and "alpha-synth" in (
            nonce["context"])
        _free(runtime)
        out["export"] = atelier_history.export(runtime)
        out["export_again"] = atelier_history.export(runtime)
        out["history_limits"] = _history_limits(runtime, waiting)
        saved = _state(after, bound)
        outside = runtime.parent / f"{runtime.name}-sauvegardes"
        outside.mkdir(mode=0o700)
        try:
            # As the documented command does it: under the lock, the Gateway still running.
            with worker_lock(runtime):
                archive = create_backup(runtime, outside)
            out["backup"] = {k: v for k, v in verify_backup_restore(archive).items()
                             if k in ("verdict", "sqlite_databases_checked")}
            out["history_ready"] = atelier_history.check(runtime, archive)
            late = after.command(f"agent:{CHEF}:t4b-apres", "/projets")
            out["late_answered"] = bool(late["answer"])
            probe.stop_process_group(again.process)
            restored = restore_backup(archive, outside / "restauration")
            _swap(runtime, restored)
        finally:
            shutil.rmtree(outside, ignore_errors=True)
    with probe.gateway(g.cli, runtime, g.env, g.port, g.token, {}) as last:
        final = projects.Scenario(last, runtime)
        asked = len(probe.FakeOllama.chats)
        out["same_after_restore"] = _same(saved, _state(final, bound))
        out["late_absent"] = final.history(f"agent:{CHEF}:t4b-apres") == []
        names = {p.name for p in (runtime / "projects").iterdir()}
        out["old_code"] = final.command(
            draft, f"/approuver creation {code.group(1) if code else ''}")["answer"][:300]
        out["old_code_creates_nothing"] = names == {
            p.name for p in (runtime / "projects").iterdir()}
        out["restore_asks_no_model"] = len(probe.FakeOllama.chats) == asked
        out["archive_after_restore"] = atelier_history.export(runtime)
        turn = final.turn(bound, {"operation": "state"})
        out["reads_after_restore"] = "alpha-synth" in turn["result"]
        out["state_after_restore"] = final.command(bound, "/etat")["answer"][:2500]
    return out


def verdicts(o: dict[str, Any]) -> dict[str, str]:
    checks: dict[str, bool] = {}
    if p := o.get("pairing"):
        checks["new_terminal_waits_for_approval"] = (
            p["asked"] and p["not_sent"] and p["model_requests"] == 0)
        checks["approved_terminal_connects"] = p["approved"] == 0 and p["connected"]
    if d := o.get("dialogue"):
        checks |= {
            "terminal_question_admitted_and_answered": d["answered"] and d["admitted"] == [False],
            "answer_shown_while_written": d["progressive"] and d["progressive_before_end"],
            "stop_ends_the_generation": d["stop_shown"] and d["upstream_closed"]
            and d["free_after_stop"] and d["chunks_at_stop"] < 40,
            "stopped_answer_kept_partial": d["partial_kept"] and not d["partial_whole"],
            "busy_machine_refuses_the_terminal": d["busy_shown"] and d["busy_requests"] == 0,
            "role_change_opens_its_own_context": d["role_changed"] and d["role_answered"]
            and d["role_context_clean"],
            "previous_conversation_found_again": d["history_shown"] and d["same_context_back"],
            "new_conversation_starts_empty": d["new_answered"] and d["new_context_clean"],
            "disconnected_terminal_loses_nothing": d["free_after_disconnect"]
            and d["disconnect_requests"] == 1 and d["disconnect_answer_whole"],
        }
    if c := o.get("commands"):
        checks |= {
            "terminal_has_the_commands": c["projects_listed"] and c["state_shown"]
            and c["unbound_refused"] and c["bound"],
            "terminal_approval_needs_the_code": c["code_given"] and c["wrong_code_refused"]
            and c["created"],
            "terminal_commands_ask_no_model": c["model_requests"] == 0,
            "agent_message_is_never_a_command": c["agent_approval_done"] and c["nothing_created"],
            "local_terminal_refused": c["local_refused"],
        }
    if n := o.get("opening"):
        checks["first_question_never_loses_to_its_title"] = (
            n["first_questions"] == [True] * 5 and n["titles_refused"] >= 5
            and n["titles_written"] == 0)
    if f := o.get("flood"):
        checks |= {
            "flood_keeps_each_message_once": f["opened"] and f["accepted"] == 6
            and f["each_message_once"] == [1] * 6 and f["free_after"],
            "flood_one_generation_at_a_time": f["max_active"] == 1,
            "repeated_message_sent_once": f["repeated_requests"] == 1,
        }
    if e := o.get("endings"):
        checks |= {
            "truncated_answer_says_so": e["length"]["last_marked"]
            and e["length"]["first_marked"] and e["length"]["terminal_shows"],
            "failed_answer_says_so": e["cut"]["first_marked"] and not e["cut"]["last_marked"]
            and e["cut"]["answers"] >= 2,
            "whole_answer_not_marked": not e["stop"]["last_marked"] and e["stop"]["answers"] == 1,
            "unfinished_answers_free_the_machine": all(row["free_after"] for row in e.values()),
        }
    if r := o.get("restart"):
        checks |= {
            "restart_keeps_the_conversation": r["stopped"] and r["same_after_restart"]
            and r["continues_after_restart"],
            "restart_replays_nothing": r["restart_asks_no_model"] and r["restore_asks_no_model"],
            "atelier_history_archived_once": r["export"]["added"] == 2
            and r["export_again"]["unchanged"] == 2 and r["export_again"]["added"] == 0
            and r["archive_after_restore"]["unchanged"] == 2,
            "backup_restores": r["backup"]["verdict"] == "RESTORE_VERIFIED",
            "atelier_history_in_the_backup": r["history_ready"]["verdict"] == "READY"
            and r["history_ready"]["files"] == r["history_ready"]["files_in_backup"] == 1,
            "atelier_waiting_request_never_dropped":
                r["history_limits"]["earlier_state"] == ["PARTIAL", True],
            "atelier_turn_and_export_exclude_each_other":
                "discussion est en cours" in r["history_limits"].get("during_a_turn", ""),
            "restore_brings_the_conversation_back": r["same_after_restore"]
            and r["reads_after_restore"] and r["late_answered"] and r["late_absent"],
            "restore_brings_no_approval_back": r["code_pending"]
            and "Refusé" in r["old_code"] and r["old_code_creates_nothing"],
        }
    return {name: "PASS" if good else "FAIL" for name, good in checks.items()}


STEPS = {"pairing": pairing, "dialogue": dialogue, "commands": commands,
         "opening": opening, "flood": flood, "endings": endings, "restart": restart}
TERMINAL = {"dialogue", "commands", "endings"}


def run(cli: str, identity: dict[str, Any], steps: list[str]) -> dict[str, Any]:
    server, cleanup = _profile_server(), {}  # type: ignore[var-annotated]
    observed: dict[str, Any] = {}
    dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    try:
        with surfaces._gateway(cli, dirs, projects._projects, cleanup) as (gateway, runtime):
            probe.FakeOllama.lock_probe = lambda: probe._lock_is_free(runtime)
            s = projects.Scenario(gateway, runtime)
            for name in steps:
                observed[name] = STEPS[name](gateway if name == "pairing" else s)
    finally:
        server.shutdown()
    result = verdicts(observed)
    result["cleanup_complete"] = "PASS" if (
        cleanup.get("gateway") or {}).get("group_empty") is True and not cleanup.get(
        "gateway_port_listeners_after_stop") else "FAIL"
    return {"candidate": identity, "observed": observed, "cleanup": cleanup, "verdicts": result,
            "scope": "synthetic projects, scripted Ollama, throwaway runtime, no systemd"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", nargs="+", choices=list(STEPS), default=list(STEPS),
                        help="parts to run (a terminal needs its pairing first)")
    args = parser.parse_args()
    steps = [name for name in STEPS if name in args.steps
             or (name == "pairing" and TERMINAL & set(args.steps))]
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, steps)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_DIALOGUES=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
