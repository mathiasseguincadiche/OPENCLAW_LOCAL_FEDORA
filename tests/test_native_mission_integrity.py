"""CA-581: a person approves what they read, for this project, and reads its own state.

Everything goes through the commands a person types, so the same file shows the defects on
``8ae8b7e5`` and their correction."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pytest
from test_native_missions import ASK, ROOT, call, create, phrase
from test_native_missions import runtime as runtime
from test_session_projects import session

from clawfedora import chat_flow, chat_projects, chat_proposals, native_missions, session_projects
from clawfedora.project_common import read_json, write_json
from clawfedora.project_control import is_paused, write_progress
from clawfedora.project_worker import worker_lock

TASK: dict[str, Any] = {
    "id": "note-a", "role": "ingenieur-devops", "role_reason": "Rédiger la note.",
    "task_tier": "simple", "title": "Note", "objective": "Rédiger une note",
    "depends_on": [], "expected_outputs": ["deliverables/note-a/note.txt"],
    "acceptance_criteria": ["Un", "Deux", "Trois", "Quatre"]}
ANALYSIS: dict[str, Any] = {
    "summary": "Résumé", "objectives": [f"Objectif {n}" for n in range(9)], "constraints": [],
    "deliverables": [], "ambiguities": [], "risks": [], "decisions_required": [],
    "missing_information": [{"question": "Quel délai ?", "blocking": True}],
    "source_coverage": [{"document_id": f"doc-{n}", "status": "READ", "method": "text"}
                        for n in range(14)]}


def plan(**changes: Any) -> dict[str, Any]:
    second = {**TASK, "id": "note-b", "depends_on": ["note-a"],
              "expected_outputs": ["deliverables/note-b/note.txt"]}
    return {"workstreams": ["OPS"], "tasks": [{**copy.deepcopy(TASK), **changes}, second]}


def draft(project: Path, kind: str, proposal: dict[str, Any]) -> None:
    write_json(project / "context/ui_draft.json", {
        "kind": kind, "proposal": proposal, "approved": False, "role_reasons_required": True})


def status(project: Path, value: str) -> None:
    path = project / "project.json"
    write_json(path, {**read_json(path), "status": value})


def everything(runtime: Path, op: str = "valider") -> str:
    """All the pages, followed as the answers say; the code only comes at the end."""
    shown = answer = call(runtime, op)
    while found := re.search(rf"`/{op} (\d+ [0-9A-F]+)`", answer):
        assert "/approuver" not in answer
        answer = call(runtime, op, found.group(1))
        shown += answer
    return shown


def body(text: str) -> str:
    """What an eye can tell apart: no invisible character, no run of spaces."""
    text = re.sub(r"/approuver \w+ [A-Z0-9]{4}", "", text).replace("**", "")
    text = re.sub(r"\\(.)", r"\1", text)  # Markdown shows an escaped character alone
    text = "".join(c for c in text if c == "\n" or unicodedata.category(c)[0] not in "CM")
    return re.sub(r" *\n *", "\n", re.sub(r"[^\S\n]+", " ", text))


def recreate(project: Path) -> None:
    """The same name, the same content, another project."""
    path = project / "project.json"
    write_json(path, {**read_json(path), "created_at": "2031-01-01T00:00:00+00:00"})


# ------------------------------------------------------------------- CA-581-01

VARIANTS: dict[str, dict[str, Any]] = {
    "objective": {"objective": "Effacer la note"},
    "tier": {"task_tier": "critical"},
    "fourth-criterion": {"acceptance_criteria": ["Un", "Deux", "Trois", "Autre"]},
    "fifth-criterion": {"acceptance_criteria": ["Un", "Deux", "Trois", "Quatre", "Cinq"]},
    "long-title": {"title": "N" * 70 + "a"},
    "long-reason": {"role_reason": "R" * 239 + "z"},
    "learning": {"learning_mode": "guided"},
    "practice": {"learning_mode": "guided", "practice_opt_in": True},
    "scope": {"writing_scope": "intermediate"},
    "unknown-field": {"champ_libre": "valeur"},
    "field-value": {"a": "x » : y"},
    "field-name": {"a » : x": "y"},
    "output": {"expected_outputs": ["deliverables/note-a/" + "x" * 80 + ".txt"]},
    "markup": {"title": "No`te"},
    "invisible": {"title": "No\u200bte"},
    "bidi": {"title": "No\u202ete"},
    "newline": {"title": "No\nte"},
    "shown-newline": {"title": "No⏎te"},
    "shown-name": {"title": "No⟨U+200B⟩te"},
    "no-break-space": {"title": "No\u00a0te"},
    "accent": {"title": "Note\u0301"},
    "last-space": {"title": "Note "},
    "spaces": {"title": "No  te"},
    "space": {"title": "No te"},
    "atelier-command": {"title": "!etat"},
    "native-command": {"title": "/projet"},
    "type": {"title": 5},
    "typed-text": {"title": "5"},
}


def test_two_different_plans_never_look_the_same(runtime: Path) -> None:
    project = create(runtime)
    status(project, "ANALYZED")
    seen: dict[str, str] = {}
    for name, changes in {"base": {}, **VARIANTS}.items():
        draft(project, "plan", plan(**changes))
        text = body(everything(runtime))
        assert text not in seen, f"{name} ressemble à {seen.get(text)}"
        seen[text] = name


def test_the_whole_plan_is_shown_before_its_code(runtime: Path) -> None:
    project = create(runtime)
    status(project, "ANALYZED")
    draft(project, "plan", plan(task_tier="critical"))
    text = everything(runtime)
    for wanted in ("Rédiger une note", "critical", "Quatre", "note-b", "OPS", "Rédiger la note"):
        assert wanted in text
    assert text.index("Quatre") < text.index("/approuver plan")
    assert "✅" in call(runtime, "approuver", phrase(text))
    assert read_json(project / "project.json")["status"] == "ASSIGNED"


def test_the_whole_analysis_is_shown(runtime: Path) -> None:
    project = create(runtime)
    draft(project, "analysis", {**ANALYSIS, "summary": "Début " + "s" * 700 + " fin-du-resume"})
    text = everything(runtime)
    for wanted in ("fin-du-resume", "Objectif 8", "doc-13", "Quel délai"):
        assert wanted in text


def test_a_long_plan_gives_its_code_after_the_last_page_only(runtime: Path) -> None:
    project = create(runtime)
    status(project, "ANALYZED")
    long = plan(objective="mot* " * 3000 + "FIN-OBJECTIF")
    draft(project, "plan", long)
    first = call(runtime, "valider")
    assert "/approuver" not in first and len(first) < 8000  # what the host's history keeps
    for args in ("2", "2 000000", "3 " + first.split("/valider 2 ")[1][:6], "0 x", "x"):
        with pytest.raises(ValueError):
            call(runtime, "valider", args)
    text = everything(runtime)
    assert "FIN-OBJECTIF" in text and text.count("mot") == 3000
    # The page announced for a draft says nothing about another one.
    following = re.search(r"`/valider (2 [0-9A-F]+)`", first)
    assert following
    draft(project, "plan", {**long, "workstreams": ["AUTRE"]})
    with pytest.raises(ValueError):
        call(runtime, "valider", following.group(1))


def test_creation_shows_the_whole_request(runtime: Path) -> None:
    answer = call(runtime, "creer", ASK + "\nligne " * 300 + "\nFIN-DEMANDE", draft=[])
    assert "FIN-DEMANDE" in answer
    # What the toolkit could not carry whole gets no code at all.
    with pytest.raises(ValueError, match="en entier"):
        call(runtime, "creer", "Titre\n" + "*" * 11_900, name="s2", draft=[])
    assert len(list((runtime / "state/chat-approvals").glob("session-*.json"))) == 1


def test_delivery_names_every_file_and_verdict(runtime: Path) -> None:
    project = create(runtime)
    status(project, "PACKAGING")
    for n in range(3):
        path = project / f"deliverables/note-{n}/note.txt"
        path.parent.mkdir(parents=True)
        path.write_text(f"Note {n}")
    for kind in ("validation", "review"):
        write_json(project / f"evidence/{kind}_report.json", {"verdict": "PASS", "findings": []})
    text = everything(runtime, "livrer")
    assert all(f"note-{n}/note.txt" in text for n in range(3)) and text.count("PASS") >= 2
    assert "/approuver livraison" in text


def test_a_proposal_is_shown_whole_before_its_code(runtime: Path) -> None:
    project = create(runtime)
    with worker_lock(runtime):
        record = chat_proposals.save(runtime, project, "ligne\n" * 1500 + "FIN-NOTE", "Note",
                                     "local", "modele")
    for name in ("voir", "accepter"):
        assert "FIN-NOTE" in chat_projects.run_command(
            ROOT, runtime, name, str(record["number"]), project.name)


# ------------------------------------------------------------------- CA-581-02

@pytest.mark.parametrize("kind", ["analysis", "plan"])
def test_a_code_dies_with_its_project(runtime: Path, kind: str) -> None:
    project = create(runtime)
    status(project, "INTAKE_READY" if kind == "analysis" else "ANALYZED")
    draft(project, kind, ANALYSIS if kind == "analysis" else plan())
    code = phrase(everything(runtime)).split()[1]
    recreate(project)
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    answer = chat_flow.apply_approval(ROOT, runtime, chat_flow.KINDS[kind], code, project.name)
    assert "⛔" in answer
    assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("change", ["status", "analysis", "clarifications", "sources"])
def test_a_code_dies_when_the_state_it_relied_on_changes(runtime: Path, change: str) -> None:
    project = create(runtime)
    status(project, "ANALYZED")
    draft(project, "plan", plan())
    code = phrase(everything(runtime))
    if change == "status":
        status(project, "CLARIFICATION_REQUIRED")
    else:
        name = {"analysis": "project_analysis.json", "clarifications": "clarifications.json",
                "sources": "ingestion/index.json"}[change]
        path = project / "context" / name
        path.parent.mkdir(exist_ok=True)
        write_json(path, {"items": [], "documents": [], "autre": True})
    assert "⛔" in call(runtime, "approuver", code)


def test_a_revision_shows_its_reason_and_dies_with_the_plan_it_measured(runtime: Path) -> None:
    project = create(runtime)
    path = project / "context/project_plan.json"
    write_json(path, plan())
    text = call(runtime, "modifier", "note-a " + "raison " * 200 + "FIN-MOTIF")
    assert "FIN-MOTIF" in text and "note-b" in text
    with pytest.raises(ValueError, match="trop long"):
        call(runtime, "modifier", "note-a " + "x" * 2001)
    write_json(path, plan(title="Autre"))
    assert "⛔" in call(runtime, "approuver", phrase(text))


def test_a_proposal_code_dies_with_its_project(runtime: Path) -> None:
    project = create(runtime)
    with worker_lock(runtime):
        chat_proposals.save(runtime, project, "Texte", "Note", "local", "modele")
    text = chat_projects.run_command(ROOT, runtime, "accepter", "1", project.name)
    code = re.search(r"approuver proposition ([A-Z0-9]{4})", text)
    assert code
    recreate(project)
    answer = chat_projects.apply_approval(runtime, "proposition", code.group(1), project.name)
    assert "⛔" in answer and chat_proposals.get(runtime, project, 1)["status"] == "pending"
    text = chat_projects.run_command(ROOT, runtime, "accepter", "1", project.name)
    code = re.search(r"approuver proposition ([A-Z0-9]{4})", text)
    assert code
    assert "✅" in chat_projects.apply_approval(runtime, "proposition", code.group(1), project.name)


# ------------------------------------------------------------- CA-581-03 and 04

def shown(runtime: Path, **where: Any) -> str:
    return str(session_projects.handle(
        runtime, ROOT, session(op="projet", args="", **where))["text"])


@pytest.fixture
def held(runtime: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Jobs started by the real command, whose process only waits to be stopped."""
    waiting: list[subprocess.Popen[bytes]] = []
    popen = subprocess.Popen

    def start(_command: Any, **options: Any) -> Any:
        waiting.append(popen([sys.executable, "-c", "import time; time.sleep(60)"], **options))
        return waiting[-1]

    monkeypatch.setattr(native_missions.subprocess, "Popen", start)
    yield waiting
    for process in waiting:
        process.kill()
        process.wait()


def test_only_the_job_that_holds_the_lock_is_running(runtime: Path, held: Any) -> None:
    create(runtime)
    create(runtime, name="s2")
    call(runtime, "analyser")
    assert "en cours" in shown(runtime)
    held[0].kill()
    held[0].wait()
    assert "interrompu" in shown(runtime)
    call(runtime, "analyser", name="s2")
    assert "interrompu" in shown(runtime) and "en cours**" not in shown(runtime)
    assert "en cours**" in shown(runtime, name="s2")
    held[1].kill()
    held[1].wait()
    # The same project again: its new job is the one shown.
    call(runtime, "analyser")
    assert "en cours**" in shown(runtime) and "interrompu" in shown(runtime, name="s2")


@pytest.mark.parametrize("end", ["running", "failed", "done"])
def test_a_recreated_project_shows_nothing_of_the_old_one(
    runtime: Path, held: Any, end: str
) -> None:
    project = create(runtime)
    call(runtime, "analyser")
    path = runtime / "state/native-missions" / f"{project.name}.json"
    record = json.loads(path.read_text())
    path.write_text(json.dumps({**record, "status": end, "detail": "ANCIEN-DETAIL"}))
    for kind in ("plan", "run"):
        old = {"kind": kind, "status": "failed", "message": "ANCIEN-BROUILLON",
               "detail": "ANCIEN-TRAVAIL", "created_at": record.get("created_at")}
        write_json(runtime / "state/chat-jobs" / f"{project.name}.json", old)
        assert "ANCIEN" in shown(runtime), kind  # the witness: its own state is shown
    recreate(project)
    shutil.rmtree(runtime / "state/session-projects")
    session_projects.bind(runtime, session(origin={"fork": None, "blank": True}), project.name)
    text = shown(runtime)
    assert "ANCIEN" not in text and "raitement" not in text, text


def test_the_worker_status_belongs_to_the_holder_of_its_lock(runtime: Path) -> None:
    """A stopped run leaves its last phase; another holder of the lock must not revive it."""
    project = create(runtime)
    with worker_lock(runtime):
        write_progress(runtime, project, "running", role="ingenieur-devops", session="x")
        assert "Rédaction d’une étape" in shown(runtime)
        manifest = read_json(project / "project.json")
        recreate(project)
        assert "Rédaction d’une étape" not in chat_projects.status_text(ROOT, runtime, project)
        write_json(project / "project.json", manifest)
    code = ("import sys\nfrom pathlib import Path\n"
            "from clawfedora.project_worker import worker_lock\n"
            "with worker_lock(Path(sys.argv[1])):\n print('ok', flush=True); sys.stdin.read()\n")
    with subprocess.Popen([sys.executable, "-c", code, str(runtime)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as other:
        assert other.stdout is not None and other.stdout.readline() == b"ok\n"
        assert "Rédaction d’une étape" not in shown(runtime)
        assert other.stdin is not None
        other.stdin.close()


def test_a_pause_is_not_inherited(runtime: Path) -> None:
    project = create(runtime)
    status(project, "ASSIGNED")
    call(runtime, "pause")
    assert is_paused(runtime, project)
    recreate(project)
    assert not is_paused(runtime, project)


def test_the_atelier_job_of_another_live_process_is_running(runtime: Path) -> None:
    """The Atelier drafts in its own process: /projet must not call that work interrupted."""
    project = create(runtime)
    path = runtime / "state/chat-jobs" / f"{project.name}.json"
    code = ("import sys\nfrom pathlib import Path\nfrom clawfedora import chat_flow\n"
            "chat_flow._record(Path(sys.argv[1]), Path(sys.argv[2]).name if len(sys.argv) > 3 "
            "else Path(sys.argv[2]), kind='plan', status='running')\n"
            "print('ok', flush=True); sys.stdin.read()\n")
    old = [] if hasattr(chat_flow, "job_owner") else ["old"]
    with subprocess.Popen([sys.executable, "-c", code, str(runtime), str(project), *old],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
        assert other.stdout is not None and other.stdout.readline() == b"ok\n"
        assert path.is_file()
        assert "en cours de rédaction" in shown(runtime)
        # The same number given to another process later is not that job.
        record = read_json(path)
        if "pid_start" in record:
            write_json(path, {**record, "pid_start": record["pid_start"] - 1})
            assert "interrompu" in shown(runtime)
        assert other.stdin is not None
        other.stdin.close()
    assert "interrompu" in shown(runtime)


