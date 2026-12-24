#!/usr/bin/env python3
"""G05-T4a on the pinned candidate: a project created, then conducted, from a conversation.

Real Gateway, production configuration, real toolkit, worker and inference gate, scripted
Ollama on loopback, throwaway runtime, synthetic request. No real model, no real project.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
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
import check_native_projects as projects  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.project_common import read_json  # noqa: E402

REPO = probe.REPO
OPERATOR = projects.OPERATOR
BRIEF = "Comparer deux architectures synthétiques.\nContrainte : rester local.\nCANARI-DELTA-4471"
TASKS = ("note-a", "note-b", "note-c")
CODE = re.compile(r"/approuver (\w+) ([A-Z0-9]{4})")
PAGE = re.compile(r"`(/valider \d+ [0-9A-F]{6})`")


class Model:
    """The scripted answers of the roles; ``hold`` keeps a generation open."""

    def __init__(self) -> None:
        self.release, self.reached = threading.Event(), threading.Event()
        self.release.set()
        self.asked: list[str] = []
        self.open = self.most = 0  # generations at once, held ones included
        self.usage = threading.Lock()

    def hold(self) -> None:
        self.reached.clear()
        self.release.clear()

    def __call__(self, messages: list[dict[str, Any]]) -> str | None:
        with self.usage:
            self.open += 1
            self.most = max(self.most, self.open)
        try:
            return self.answer(messages)
        finally:
            with self.usage:
                self.open -= 1

    def answer(self, messages: list[dict[str, Any]]) -> str | None:
        # The host adds its own context message after the request.
        prompt = "\n".join(str(m.get("content")) for m in messages if m.get("role") == "user")
        kind = next((k for k, mark in (
            ("analysis", "Proposer analysis;"), ("plan", "Proposer plan;"),
            ("audit", "Session indépendante d'audit"),
            ("task", "Traite uniquement cette tâche du plan")) if mark in prompt), None)
        if kind is None:
            return None
        self.asked.append(kind)
        self.reached.set()
        self.release.wait(60)
        return json.dumps(getattr(self, kind)(prompt), ensure_ascii=False)

    def analysis(self, prompt: str) -> dict[str, Any]:
        found = re.search(r"Snapshot: (\S+)\. ", prompt)
        assert found
        index = read_json(Path(found.group(1)) / "context/ingestion/index.json")
        return {
            "summary": "Comparer deux architectures", "objectives": ["Choisir"],
            "constraints": ["Local"], "deliverables": ["Notes"], "ambiguities": [],
            "missing_information": [{"question": "Quel délai ?", "blocking": True}],
            "risks": [], "decisions_required": [],
            "source_coverage": [{"document_id": d["document_id"], "status": "READ",
                                 "method": d["method"]} for d in index["documents"]]}

    def plan(self, _prompt: str) -> dict[str, Any]:
        return {"workstreams": ["OPS"], "tasks": [{
            "id": name, "role": "ingenieur-devops", "role_reason": "Rédiger la note.",
            "task_tier": "simple", "title": f"Note {name}", "objective": "Rédiger une note",
            "depends_on": after, "expected_outputs": [f"deliverables/{name}/note.txt"],
            "acceptance_criteria": ["Note présente"]}
            for name, after in ((TASKS[0], []), (TASKS[1], [TASKS[0]]), (TASKS[2], [TASKS[1]]))]}

    def task(self, prompt: str) -> dict[str, Any]:
        name = max(TASKS, key=lambda n: prompt.rfind(f"deliverables/{n}/note.txt"))
        return {"files": {f"deliverables/{name}/note.txt": f"Note synthétique {name}.\n"},
                "summary": "Note rédigée"}

    def audit(self, _prompt: str) -> dict[str, Any]:
        return {"verdict": "PASS", "findings": [], "criteria": {
            name: [{"passed": True, "evidence": "Note lue",
                    "reference": f"deliverables/{name}/note.txt"}]
            for name in TASKS}}


MODEL = Model()


def _workers() -> list[int]:
    """The detached jobs, read from /proc."""
    found = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError):
            words = path.read_bytes().split(b"\0")
            if b"clawfedora.native_missions" in words and b"work" in words:
                found.append(int(path.parent.name))
    return found


def _wait(check: Callable[[], bool], seconds: float = 90) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.5)
    return False


class Mission(projects.Scenario):
    wait = 300

    def created(self) -> list[Path]:
        root = self.runtime / "projects"
        return sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []

    def code(self, answer: dict[str, Any]) -> str:
        found = CODE.search(answer["answer"])
        return " ".join(found.groups()) if found else "aucun AAAA"

    def job(self, key: str, text: str) -> dict[str, Any]:
        """Start a job and wait for the end of its process; then what /projet says."""
        out = {"start": self.command(key, text)}
        out["ended"] = _wait(lambda: not _workers())  # type: ignore[assignment]
        out["state"] = self.command(key, "/projet")
        return out


def creation(s: Mission, key: str) -> dict[str, Any]:
    out: dict[str, Any] = {"read_only": s.send(key, f"/creer Projet delta\n{BRIEF}",
                                               ["operator.read"])}
    out["ask"] = s.command(key, f"/creer Projet delta\n{BRIEF}")
    code, other = s.code(out["ask"]), s.key("chef-operations")
    out["other_title"] = s.command(key, "/creer Autre projet\nAutre demande")
    out["blocked_by_other_title"] = s.command(key, f"/approuver {code}")
    # A second conversation, one request only.
    out["asked_again"] = s.command(other, f"/creer Projet delta\n{BRIEF}")
    code = s.code(out["asked_again"])
    out["from_another_conversation"] = s.command(s.key("chef-operations"), f"/approuver {code}")
    out["tools_invoke"] = [s.gateway.http("/tools/invoke", {
        "tool": name, "args": {"command": code}, "sessionKey": other}, s.gateway.token)
        for name in ("approuver", "creer", "lancer")]
    out["http"] = s.gateway.http("/v1/chat/completions", {
        "model": "openclaw/chef-operations", "user": "g05t4",
        "messages": [{"role": "user", "content": f"/approuver {code}"}]}, s.gateway.token)
    # A role that writes the phrase only writes text.
    chatty = s.key("chef-operations")
    probe.FakeOllama.script = lambda _messages: f"/approuver {code}"
    out["model_text"] = s.turn(chatty)
    probe.FakeOllama.script = MODEL
    out["projects_before"] = [p.name for p in s.created()]
    out["used_conversation"] = s.command(chatty, f"/creer Projet delta\n{BRIEF}")
    out["approved"] = s.command(other, f"/approuver {code}")
    out["replayed"] = s.command(other, f"/approuver {code}")
    out["projects_after"] = [p.name for p in s.created()]
    out["key"] = other
    return out


class Steps(dict[str, Any]):
    """The observations, shown as they come: a failed step is then visible at once."""

    def __setitem__(self, name: str, value: Any) -> None:
        super().__setitem__(name, value)
        print(f"{time.monotonic():.0f} {name}: {str(value)[:1500]}", file=sys.stderr, flush=True)


def conduct(s: Mission, key: str, project: Path) -> dict[str, Any]:
    out: dict[str, Any] = Steps()

    def status() -> str:
        return str(read_json(project / "project.json")["status"])

    out["too_early"] = s.command(key, "/lancer")
    # While a job runs: visible, and nothing else starts.
    MODEL.hold()
    out["analyse_start"] = s.command(key, "/analyser")
    out["analyse_reached"] = MODEL.reached.wait(60)
    out["analyse_running"] = s.command(key, "/projet")
    out["second_job"] = s.command(key, "/analyser")
    out["turn_while_busy"] = s.turn(s.key("ingenieur-devops"))
    MODEL.release.set()
    out["analyse_ended"] = _wait(lambda: not _workers())
    out["analyse_done"] = s.command(key, "/projet")
    out["draft"] = s.command(key, "/valider")
    if not CODE.search(out["draft"]["answer"]):
        return out
    path = project / "context/ui_draft.json"
    original = path.read_text()
    changed = json.loads(original)
    changed["proposal"]["summary"] = "Remplacé après lecture"
    path.write_text(json.dumps(changed))
    out["changed_draft"] = s.command(key, f"/approuver {s.code(out['draft'])}")
    path.write_text(original)
    out["status_after_changed_draft"] = status()
    out["analyse_ok"] = s.command(key, f"/approuver {s.code(s.command(key, '/valider'))}")
    out["questions"] = s.command(key, "/questions")
    out["answer"] = s.command(key, "/repondre 1 Une semaine")
    out["plan"] = s.job(key, "/planifier")
    out["plan_shown"] = s.command(key, "/valider")
    if not CODE.search(out["plan_shown"]["answer"]):
        return out
    out["plan_ok"] = s.command(key, f"/approuver {s.code(out['plan_shown'])}")
    out["asked_before_run"] = list(MODEL.asked)
    # Pause during the first task, then a crash during the second.
    MODEL.hold()
    out["run_start"] = s.command(key, "/lancer")
    out["run_reached"] = MODEL.reached.wait(60)
    out["pause"] = s.command(key, "/pause")
    MODEL.release.set()
    out["pause_ended"] = _wait(lambda: not _workers())
    out["paused"] = s.command(key, "/projet")
    MODEL.hold()
    out["resume"] = s.command(key, "/lancer")
    out["resume_reached"] = MODEL.reached.wait(60)
    for pid in _workers():
        os.kill(pid, signal.SIGKILL)
    out["killed"] = _wait(lambda: not _workers(), 10)
    MODEL.release.set()
    time.sleep(8)
    asked = len(MODEL.asked)
    out["interrupted"] = s.command(key, "/projet")
    time.sleep(8)
    out["nothing_replayed"] = len(MODEL.asked) == asked and status() == "IN_PROGRESS"
    out["again"] = s.job(key, "/lancer")
    out["status_after_run"] = status()
    out["validation"] = s.job(key, "/auditer")
    out["review"] = s.job(key, "/relire")
    out["status_after_review"] = status()
    out["delivery"] = s.command(key, "/livrer")
    code = s.code(out["delivery"])
    note = project / f"deliverables/{TASKS[0]}/note.txt"
    kept = note.read_bytes()
    note.chmod(0o600)
    note.write_bytes(kept + b"modifie\n")
    out["changed_delivery"] = s.job(key, f"/approuver {code}")
    note.write_bytes(kept)
    out["status_after_changed_delivery"] = status()
    out["delivered"] = s.job(key, f"/approuver {s.code(s.command(key, '/livrer'))}")
    out["final_status"] = status()
    return out


def _new(s: Mission, title: str) -> tuple[str, Path]:
    key, before = s.key("chef-operations"), set(s.created())
    s.command(key, f"/approuver {s.code(s.command(key, f'/creer {title}\n{BRIEF}'))}")
    return key, (set(s.created()) - before).pop()


def integrity(s: Mission) -> dict[str, Any]:
    """CA-581: the whole content before the code, this project only, the real holder only."""
    out: dict[str, Any] = Steps()
    key, project = _new(s, "Projet epsilon")
    s.job(key, "/analyser")
    path = project / "context/ui_draft.json"
    draft = json.loads(path.read_text())
    draft["proposal"]["objectives"] = [f"Objectif {n:03d} " + "détaillé " * 12 for n in range(90)]
    draft["proposal"]["constraints"] = ["\\" * 3_999 + " FIN-BARRES"]  # CA-581-05
    path.write_text(json.dumps(draft))
    pages = [s.command(key, "/valider")]
    while (found := PAGE.search(pages[-1]["answer"])) and len(pages) < 9:
        pages.append(s.command(key, found.group(1)))
    out["pages"] = pages
    code = s.code(pages[-1])
    # The same name and the same draft, another project.
    manifest = project / "project.json"
    manifest.write_text(json.dumps({**read_json(manifest), "created_at": "2031-01-01T00:00:00Z"}))
    files = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    out["old_conversation"] = s.command(key, f"/approuver {code}")
    later = s.key("chef-operations")
    out["bound_again"] = s.command(later, f"/projet {project.name}")
    out["replaced_state"] = s.command(later, "/projet")
    out["old_code"] = s.command(later, f"/approuver {code}")
    out["unchanged"] = files == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    out["new_code"] = s.command(later, f"/approuver {s.code(_last_page(s, later))}")
    # One job is killed; another project then takes the lock.
    (first, _), (second, _) = _new(s, "Projet zeta"), _new(s, "Projet eta")
    MODEL.hold()
    s.command(first, "/analyser")
    reached = MODEL.reached.wait(60)
    for pid in _workers():
        os.kill(pid, signal.SIGKILL)
    killed = _wait(lambda: not _workers(), 10)
    MODEL.release.set()
    time.sleep(8)
    MODEL.hold()
    out["second_start"] = s.command(second, "/analyser")
    out["reached"] = [reached, killed, MODEL.reached.wait(60)]
    out["killed_job"] = s.command(first, "/projet")
    out["active_job"] = s.command(second, "/projet")
    MODEL.release.set()
    out["ended"] = _wait(lambda: not _workers())
    out["active_done"] = s.command(second, "/projet")
    return out


def _last_page(s: Mission, key: str) -> dict[str, Any]:
    answer = s.command(key, "/valider")
    while found := PAGE.search(answer["answer"]):
        answer = s.command(key, found.group(1))
    return answer


def scenarios(s: Mission) -> dict[str, Any]:
    out: dict[str, Any] = {"creation": creation(s, s.key("chef-operations"))}
    made = s.created()
    if len(made) != 1:
        return out
    key, project = out["creation"]["key"], made[0]
    out["source_kept"] = any("CANARI-DELTA-4471" in p.read_text(errors="replace")
                             for p in (project / "intake").rglob("*") if p.is_file())
    out["unbound"] = {name: s.command(s.key("chef-operations"), f"/{name}")
                      for name in ("lancer", "valider", "livrer")}
    out["conduct"] = conduct(s, key, project)
    out["integrity"] = integrity(s)
    later = s.key("chef-operations")
    out["resumed_later"] = [s.command(later, f"/projet {project.name}"), s.command(later, "/projet")]
    folder = s.runtime / "state/native-missions"
    out["private"] = {p.name: f"{p.stat().st_mode & 0o777:o}" for p in [folder, *folder.iterdir()]}
    out["max_generations"] = MODEL.most
    return out


def verdicts(o: dict[str, Any]) -> dict[str, str]:
    ok, c, m = projects.probe_verdict, o["creation"], o.get("conduct")
    i = o.get("integrity", {})

    def refused(command: dict[str, Any]) -> bool:
        return ("Refus" in command["answer"] or "⛔" in command["answer"]) \
            and command["model_requests"] == 0

    out = {
        "creation_needs_a_write_scope": ok(c["read_only"]["ok"] is False),
        "creation_shows_the_request_first": ok(
            "Rien n'est encore créé" in c["ask"]["answer"] and "Contrainte" in c["ask"]["answer"]
            and c["ask"]["model_requests"] == 0),
        "one_conversation_prepares_one_project": ok(
            refused(c["other_title"]) and refused(c["blocked_by_other_title"])),
        "code_valid_only_where_it_was_asked": ok(refused(c["from_another_conversation"])),
        "approval_unreachable_without_the_person": ok(
            all(call["status"] == 404 for call in c["tools_invoke"]) and c["projects_before"] == []
            and c["model_text"]["requests"] > 0),
        "used_conversation_cannot_create": ok(refused(c["used_conversation"])),
        "code_creates_once": ok("✅" in c["approved"]["answer"] and refused(c["replayed"])
                                and len(c["projects_after"]) == 1),
    }
    if m is None or "delivered" not in m:
        return out | {"mission": "FAIL"}
    done = all(m[n]["ended"] and "terminé" in m[n]["state"]["answer"]
               for n in ("plan", "again", "validation", "review", "delivered"))
    return out | {
        "source_is_the_request": ok(o["source_kept"]),
        "commands_need_a_bound_project": ok(all(refused(v) for v in o["unbound"].values())),
        "wrong_state_refused": ok(refused(m["too_early"])),
        "running_job_is_shown": ok(m["analyse_reached"]
                                   and "en cours" in m["analyse_running"]["answer"]),
        "one_generation_at_a_time": ok(refused(m["second_job"]) and o["max_generations"] == 1
                                       and m["turn_while_busy"]["requests"] == 0),
        "changed_draft_refused": ok(refused(m["changed_draft"])
                                    and m["status_after_changed_draft"] == "INTAKE_READY"),
        "analysis_questions_plan": ok(
            "✅" in m["analyse_ok"]["answer"] and "Quel délai" in m["questions"]["answer"]
            and "enregistrée" in m["answer"]["answer"] and "note.txt" in m["plan_shown"]["answer"]
            and "✅" in m["plan_ok"]["answer"] and "task" not in m["asked_before_run"]),
        "whole_plan_shown_before_its_code": ok(all(
            word in m["plan_shown"]["answer"]
            for word in ("Rédiger une note", "simple", "Rédiger la note.", "Note présente", *TASKS))),
        "long_content_paged_code_last": ok(
            len(i["pages"]) > 1 and "Lecture des documents" in i["pages"][-1]["answer"]
            and all(f"Objectif {n:03d} " in "".join(p["answer"] for p in i["pages"])
                    for n in range(90))
            and "FIN-BARRES" in "".join(p["answer"] for p in i["pages"])
            and [bool(CODE.search(p["answer"])) for p in i["pages"]]
            == [False] * (len(i["pages"]) - 1) + [True]),
        "old_project_code_refused": ok(
            refused(i["old_conversation"]) and "rattachée" in i["bound_again"]["answer"]
            and refused(i["old_code"]) and i["unchanged"] and "✅" in i["new_code"]["answer"]),
        "old_project_job_not_shown": ok("raitement" not in i["replaced_state"]["answer"]
                                        and "epsilon" in i["replaced_state"]["answer"]),
        "only_the_lock_holder_is_running": ok(
            all(i["reached"]) and "interrompu" in i["killed_job"]["answer"]
            and "en cours**" not in i["killed_job"]["answer"]
            and "en cours**" in i["active_job"]["answer"] and i["ended"]
            and "terminé" in i["active_done"]["answer"]),
        "pause_stops_after_the_task": ok(
            m["run_reached"] and "1 sur 3" in m["paused"]["answer"]
            and "en pause" in m["paused"]["answer"]),
        "crash_is_told_and_nothing_replayed": ok(
            m["resume_reached"] and m["killed"] and m["nothing_replayed"]
            and "interrompu" in m["interrupted"]["answer"]),
        "mission_reaches_delivery": ok(done and m["status_after_run"] == "VALIDATING"
                                       and m["status_after_review"] == "PACKAGING"
                                       and m["final_status"] == "COMPLETE"),
        "changed_deliverable_refused": ok(
            "échec" in m["changed_delivery"]["state"]["answer"]
            and m["status_after_changed_delivery"] == "PACKAGING"),
        "project_found_from_a_new_conversation": ok(
            "rattachée" in o["resumed_later"][0]["answer"]
            and "3 sur 3" in o["resumed_later"][1]["answer"]),
        "no_atelier_command_shown": ok("`!" not in json.dumps(o, ensure_ascii=False)),
        "job_state_private": ok(all(v in ("700", "600") for v in o["private"].values())),
    }


def run(cli: str, identity: dict[str, Any]) -> dict[str, Any]:
    probe.FakeOllama.version = str(
        probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)]
    probe.FakeOllama.script = MODEL
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    cleanup: dict[str, Any] = {}
    try:
        with surfaces._gateway(cli, tool_dirs, None, cleanup) as (gateway, runtime):
            observed = scenarios(Mission(gateway, runtime))
    finally:
        MODEL.release.set()
        server.shutdown()
    result = verdicts(observed)
    projects._trim(observed)
    result["cleanup_complete"] = projects.probe_verdict(
        (cleanup.get("gateway") or {}).get("group_empty") is True
        and not cleanup.get("gateway_port_listeners_after_stop") and not _workers())
    return {"candidate": identity, "observed": observed, "cleanup": cleanup, "verdicts": result,
            "scope": "synthetic request, scripted Ollama, throwaway runtime"}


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
    print("NATIVE_MISSIONS=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
