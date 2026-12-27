"""G05-T4a: a person creates and conducts a project from a native conversation (T-15, T-16)."""

from __future__ import annotations

import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from test_chat_flow import Drafter
from test_session_projects import HEAD, HISTORIES, KEY, WRITE, bind, drive, read, said, session

from clawfedora import (
    chat_approvals,
    chat_flow,
    chat_run,
    native_integrations,
    native_missions,
    project_ui,
    session_projects,
)
from clawfedora.agents import deploy_workspaces
from clawfedora.project_common import read_json
from clawfedora.project_control import is_paused
from clawfedora.project_engine import current_status
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
ASK = "Projet delta\nComparer deux architectures.\nContrainte : rester local."


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    root.mkdir()
    deploy_workspaces(ROOT, root)
    return root


def call(runtime: Path, op: str, args: str = "", **where: Any) -> str:
    return str(native_missions.handle(runtime, ROOT, session(**where, op=op, args=args))["text"])


def phrase(answer: str) -> str:
    found = re.search(r"/approuver (\w+ [A-Z0-9]{4})\n", answer)
    assert found, answer
    return found.group(1)


def create(runtime: Path, **where: Any) -> Path:
    code = phrase(call(runtime, "creer", ASK, draft=[], **where))
    answer = call(runtime, "approuver", code, draft=["Projet delta"], **where)
    found = re.search(r"créé \(`([a-z0-9-]+)`\)", answer)
    assert found, answer
    return runtime / "projects" / found.group(1)


def projects(runtime: Path) -> list[Path]:
    root = runtime / "projects"
    return [p for p in root.iterdir() if p.is_dir()] if root.is_dir() else []


# -------------------------------------------------------------------- creation

def test_a_project_is_created_once_after_the_code_and_bound(runtime: Path) -> None:
    answer = call(runtime, "creer", ASK, draft=[])
    assert "Rien n'est encore créé" in answer and "Contrainte" in answer
    assert projects(runtime) == []
    created = call(runtime, "approuver", phrase(answer), draft=["Projet delta"])
    project, = projects(runtime)
    assert "rattaché à cette conversation" in created
    assert "rester local" in "".join(
        p.read_text(errors="replace") for p in (project / "intake").rglob("*") if p.is_file())
    assert read(runtime, {"operation": "state"})["project_id"] == project.name
    with pytest.raises(ValueError):
        call(runtime, "approuver", phrase(answer), draft=["Projet delta"])
    with pytest.raises(ValueError, match="nouvelle conversation"):
        call(runtime, "creer", "Second\nAutre", draft=["Projet delta"])
    assert projects(runtime) == [project]


def test_a_creation_code_only_works_in_its_conversation(runtime: Path) -> None:
    code = phrase(call(runtime, "creer", ASK, draft=[]))
    for where in ({"name": "s2"}, {"ident": "session-0002"}, {"role": "ingenieur-devops"}):
        with pytest.raises(ValueError, match="Code inconnu"):
            call(runtime, "approuver", code, draft=[], **where)
    # Nor in the Atelier, whose codes live elsewhere.
    action, value = code.split()
    assert "Code inconnu" in chat_flow.apply_approval(ROOT, runtime, action, value, None)
    assert projects(runtime) == []
    # Typing it in the wrong place did not spend it.
    assert "✅" in call(runtime, "approuver", code, draft=["Projet delta"])


@pytest.mark.parametrize("proof", [{}, {"draft": False}, {"draft": True}, {"draft": None}])
def test_a_used_conversation_creates_nothing(runtime: Path, proof: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="nouvelle conversation"):
        call(runtime, "creer", ASK, **proof)
    code = phrase(call(runtime, "creer", ASK, draft=[]))
    with pytest.raises(ValueError, match="nouvelle conversation"):
        call(runtime, "approuver", code, **proof)
    assert projects(runtime) == []


def test_a_conversation_prepares_one_project_only(runtime: Path) -> None:
    """Every request typed stays in the conversation: two would mix two projects."""
    code = phrase(call(runtime, "creer", ASK, draft=[]))
    again = phrase(call(runtime, "creer", "Projet  delta\nDemande corrigée", draft=["Projet delta"]))
    with pytest.raises(ValueError, match="autre titre"):
        call(runtime, "creer", "Projet epsilon\nAutre demande", draft=["Projet delta"])
    for item in (code, again):
        with pytest.raises(ValueError, match="autre titre"):
            call(runtime, "approuver", item, draft=["Projet delta", "Projet epsilon"])
    assert projects(runtime) == []


@pytest.mark.parametrize("args", ["", "Titre seul", "\nDemande sans titre", "x" * 300 + "\nd",
                                  "Titre\n" + "é" * 7000])
def test_an_incomplete_request_is_refused(runtime: Path, args: str) -> None:
    with pytest.raises(ValueError):
        call(runtime, "creer", args, draft=[])
    assert projects(runtime) == []


def test_a_bound_conversation_creates_nothing_whatever_its_history_says(runtime: Path) -> None:
    project = create(runtime)
    code = phrase(call(runtime, "creer", ASK, draft=[], name="s2"))
    bind(runtime, project.name, name="s2")
    for op, args in (("creer", ASK), ("approuver", code)):
        with pytest.raises(ValueError, match="nouvelle conversation"):
            call(runtime, op, args, draft=[], name="s2")
    assert projects(runtime) == [project]


def test_a_worker_session_creates_nothing(runtime: Path) -> None:
    with pytest.raises(ValueError):
        call(runtime, "creer", ASK, draft=[], name="explicit:x")


def test_a_late_code_is_refused(runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code = phrase(call(runtime, "creer", ASK, draft=[]))
    later = time.time() + chat_approvals.TTL_SECONDS + 1
    consume = chat_approvals.consume
    monkeypatch.setattr(chat_approvals, "consume",
                        lambda *args: consume(*args, now=lambda: later))
    with pytest.raises(ValueError, match="expiré"):
        call(runtime, "approuver", code, draft=["Projet delta"])
    assert projects(runtime) == []


def test_a_busy_worker_does_not_spend_the_code(runtime: Path) -> None:
    code = phrase(call(runtime, "creer", ASK, draft=[]))
    with worker_lock(runtime), pytest.raises(ValueError, match="worker"):
        call(runtime, "approuver", code, draft=["Projet delta"])
    assert "✅" in call(runtime, "approuver", code, draft=["Projet delta"])


# --------------------------------------------------------------------- mission

def perform(runtime: Path, project: Path, job: str, **extra: str) -> str:
    return native_missions._perform(ROOT, runtime, project, {"job": job, **extra})


def test_the_whole_framing_goes_through_the_human_codes(
    runtime: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = create(runtime)
    monkeypatch.setattr(project_ui, "openclaw_runner", lambda *_a, **_k: Drafter(runtime))
    with pytest.raises(ValueError, match="/analyser"):
        call(runtime, "lancer")
    perform(runtime, project, "analysis")
    shown = call(runtime, "valider")
    draft = project / "context/ui_draft.json"
    original = draft.read_text()
    draft.write_text(original.replace("Comparer deux", "Remplacer deux"))
    assert "⛔" in call(runtime, "approuver", phrase(shown))
    assert current_status(project) == "INTAKE_READY"
    draft.write_text(original)
    assert "Code inconnu" in call(runtime, "approuver", phrase(shown))
    assert "✅" in call(runtime, "approuver", phrase(call(runtime, "valider")))
    assert "Quel budget" in call(runtime, "questions")
    assert "enregistrée" in call(runtime, "repondre", "1 Aucun")
    perform(runtime, project, "plan")
    answer = call(runtime, "approuver", phrase(call(runtime, "valider")))
    assert "`/lancer`" in answer and "`!" not in answer
    assert current_status(project) == "ASSIGNED"
    assert "Pause demandée" in call(runtime, "pause") and is_paused(runtime, project)


@pytest.mark.parametrize("op", [*native_missions.JOBS, *native_missions.DIRECT])
def test_every_command_needs_the_bound_project(runtime: Path, op: str) -> None:
    create(runtime)
    for where in ({"name": "s2"}, {"ident": "session-0002"}):
        with pytest.raises(ValueError, match="rattaché"):
            call(runtime, op, **where)


def test_no_command_takes_a_project_from_its_text(runtime: Path) -> None:
    create(runtime)
    other = create(runtime, name="s2")
    for op in ("lancer", "analyser", "livrer", "pause", "valider"):
        with pytest.raises(ValueError, match="argument"):
            call(runtime, op, other.name)


def test_a_replaced_project_is_not_conducted(runtime: Path) -> None:
    project = create(runtime)
    path = project / "project.json"
    path.write_text(json.dumps({**read_json(path), "created_at": "2020-01-01T00:00:00Z"}))
    with pytest.raises(ValueError):
        call(runtime, "analyser")


def test_the_delivery_code_is_spent_by_the_job(
    runtime: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = create(runtime)
    for module in (chat_run, native_missions):
        monkeypatch.setattr(module, "current_status", lambda _p: "PACKAGING")
    finished: list[str] = []
    monkeypatch.setattr(chat_run, "_complete_locked", lambda _r, p: finished.append(p.name))
    started: list[tuple[Any, ...]] = []
    monkeypatch.setattr(native_missions, "_start",
                        lambda *args, **extra: started.append((args[3], extra)) or "lancé")
    code = phrase(call(runtime, "livrer")).split()[1]
    assert "⛔" in call(runtime, "approuver", "livraison ZZZZ") and not started
    assert call(runtime, "approuver", f"livraison {code}") == "lancé"
    assert started == [("delivery", {"code": code})] and not finished
    (project / "deliverables").mkdir(exist_ok=True)
    (project / "deliverables/x.txt").write_text("modifié après lecture")
    with pytest.raises(ValueError, match="changé"):
        perform(runtime, project, "delivery", code=code)
    assert not finished
    code = phrase(call(runtime, "livrer")).split()[1]
    perform(runtime, project, "delivery", code=code)
    assert finished == [project.name]


def test_import_tells_where_to_put_the_files(runtime: Path) -> None:
    project = create(runtime)
    inbox = runtime / "state/chat-import/inbox" / project.name
    assert str(inbox) in call(runtime, "importer")
    inbox.mkdir(parents=True)
    (inbox / "note.md").write_text("# Note\n")
    assert "note" in perform(runtime, project, "import")
    assert not list(inbox.iterdir())


# ------------------------------------------------------------- the detached job

def ended(runtime: Path, project: Path, seconds: float = 60) -> str:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        line = native_missions.job_line(runtime, project)
        if "en cours" not in line:
            return line
        time.sleep(0.1)
    raise AssertionError("traitement sans fin")


def test_a_real_job_ends_in_a_visible_failure(
    runtime: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real child process; the state file then tells how it ended."""
    project = create(runtime)
    monkeypatch.setenv("OPENCLAW_LOCAL_FEDORA_ROOT", str(runtime))
    inbox = runtime / "state/chat-import/inbox" / project.name
    inbox.mkdir(parents=True)
    (inbox / "dossier").mkdir()  # not an ordinary file: the import refuses
    assert "C'est lancé" in call(runtime, "importer")
    line = ended(runtime, project)
    assert "en échec" in line and "fichiers ordinaires" in line
    assert line in session_projects.handle(
        runtime, ROOT, session(op="projet", args=""))["text"]
    record = runtime / "state/native-missions" / f"{project.name}.json"
    assert record.stat().st_mode & 0o777 == 0o600
    assert record.parent.stat().st_mode & 0o777 == 0o700


HOLD = """
import json, sys, time
from pathlib import Path
from clawfedora import native_missions
def slow(*_):
    print("tenu", flush=True)
    time.sleep(60)
    return ""
native_missions.work(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3]), slow)
"""


def test_a_killed_job_is_told_and_never_replayed(runtime: Path) -> None:
    project = create(runtime)
    created = str(read_json(project / "project.json")["created_at"])
    folder = native_missions._folder(runtime)
    fd = native_missions._lock_file(folder)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    owner = {"created_at": created, "run": "a" * 32, "job": "run"}
    os.pwrite(fd, b"a" * 32, 0)
    native_missions._record(folder, project.name, **owner, status="running")
    order = {"project_id": project.name, **owner, "fd": fd}
    with subprocess.Popen([sys.executable, "-c", HOLD, str(runtime), str(ROOT), json.dumps(order)],
                          pass_fds=(fd,), stdout=subprocess.PIPE) as process:
        os.close(fd)
        assert process.stdout is not None and process.stdout.readline() == b"tenu\n"
        assert "en cours" in native_missions.job_line(runtime, project)
        with pytest.raises(ValueError, match="déjà en cours"):
            native_missions._start(runtime, project, created, "run")
        process.send_signal(signal.SIGKILL)
    before = (folder / f"{project.name}.json").read_bytes()
    line = native_missions.job_line(runtime, project)
    assert "interrompu" in line and "Rien n'a été relancé" in line
    assert (folder / f"{project.name}.json").read_bytes() == before


def test_a_job_refuses_a_lock_it_did_not_inherit(runtime: Path, tmp_path: Path) -> None:
    project = create(runtime)
    done: list[str] = []
    os.close(native_missions._lock_file(native_missions._folder(runtime)))
    with (tmp_path / "autre").open("w") as other:
        order = {"project_id": project.name, "created_at": "x", "job": "run", "fd": other.fileno()}
        with pytest.raises(ValueError, match="non hérité"):
            native_missions.work(runtime, ROOT, order, lambda *_: done.append("x") or "")
    assert not done


def test_a_job_refuses_a_project_replaced_meanwhile(runtime: Path) -> None:
    project = create(runtime)
    done: list[str] = []
    fd = native_missions._lock_file(native_missions._folder(runtime))
    try:
        native_missions.work(runtime, ROOT, {
            "project_id": project.name, "created_at": "2020-01-01T00:00:00Z", "job": "run",
            "run": "", "fd": fd}, lambda *_: done.append("x") or "")
    finally:
        os.close(fd)
    # Its record says why, but belongs to the old project: the new one shows nothing of it.
    record = read_json(runtime / "state/native-missions" / f"{project.name}.json")
    assert not done and "remplacé" in record["detail"]
    assert native_missions.job_line(runtime, project) == ""


def test_a_job_refuses_the_lock_of_another_run(runtime: Path) -> None:
    project = create(runtime)
    done: list[str] = []
    fd = native_missions._lock_file(native_missions._folder(runtime))
    try:
        os.pwrite(fd, b"b" * 32, 0)
        with pytest.raises(ValueError, match="autre traitement"):
            native_missions.work(runtime, ROOT, {
                "project_id": project.name, "created_at": "x", "job": "run", "run": "a" * 32,
                "fd": fd}, lambda *_: done.append("x") or "")
    finally:
        os.close(fd)
    assert not done


def test_a_busy_or_gaming_station_starts_nothing(runtime: Path) -> None:
    project = create(runtime)
    with worker_lock(runtime), pytest.raises(ValueError, match="worker"):
        call(runtime, "analyser")
    (runtime / "state/gaming-mode").touch()
    with pytest.raises(ValueError, match="mode jeux"):
        call(runtime, "analyser")
    assert native_missions.job_line(runtime, project) == ""


def test_a_linked_or_public_state_folder_is_refused(runtime: Path, tmp_path: Path) -> None:
    project = create(runtime)
    folder = runtime / "state/native-missions"
    folder.mkdir(mode=0o755)
    folder.chmod(0o755)
    with pytest.raises(ValueError, match="non privé"):
        native_missions.job_line(runtime, project)
    folder.rmdir()
    folder.symlink_to(tmp_path)
    with pytest.raises(ValueError, match="lié"):
        call(runtime, "analyser")


# ------------------------------------------------------------------ the plugin

def test_the_plugin_proves_the_draft_from_the_host_history(runtime: Path) -> None:
    entry: dict[str, Any] = {"sessionId": "session-0001", "events": [HEAD]}

    def command(name: str, args: str, ctx: dict[str, Any] | None = None) -> str:
        answer, = drive(runtime, [{"kind": "command", "name": name,
                                   "ctx": {**(ctx or WRITE), "args": args}}], {KEY: entry})
        text = str(answer["text"])
        entry["events"] += [said("user", f"/{name} {args}".strip()), said("assistant", text)]
        return text

    reader = {**WRITE, "gatewayClientScopes": ["operator.read"]}
    assert command("creer", ASK, reader).startswith("Commande réservée")
    entry["events"] = [HEAD]
    code = phrase(command("creer", ASK))
    # An approval typed by someone who may only read changes nothing.
    assert command("approuver", code, reader).startswith("Commande réservée")
    entry["events"] = entry["events"][:3]
    assert "rattaché à cette conversation" in command("approuver", code)
    # The project's request is now in this conversation: it can take no other project.
    for path in (runtime / "state/session-projects").glob("*.json"):
        path.unlink()
    other = create(runtime, name="s2")
    assert command("projet", other.name).startswith("Refusé")
    assert command("creer", ASK).startswith("Refusé")


def test_the_plugin_reports_every_title_already_typed(runtime: Path) -> None:
    events = [HEAD, said("user", f"/creer {ASK}"), said("assistant", "Créer le projet")]
    entry = {KEY: {"sessionId": "session-0001", "events": events}}
    same, other = drive(runtime, [
        {"kind": "command", "name": "creer", "ctx": {**WRITE, "args": args}}
        for args in (ASK, "Projet epsilon\nAutre demande")], entry)
    assert "Rien n'est encore créé" in same["text"]
    assert other["text"].startswith("Refusé") and "autre titre" in other["text"]


def test_a_draft_conversation_takes_no_existing_project(runtime: Path) -> None:
    other = create(runtime, name="s2")
    events = [HEAD, said("user", f"/creer {ASK}"), said("assistant", "Créer le projet")]
    answer, = drive(runtime, [{"kind": "command", "name": "projet",
                               "ctx": {**WRITE, "args": other.name}}],
                    {KEY: {"sessionId": "session-0001", "events": events}})
    assert answer["text"].startswith("Refusé")


@pytest.mark.parametrize("case", HISTORIES)
def test_only_a_blank_conversation_creates(runtime: Path, case: str) -> None:
    accepted, entry = HISTORIES[case]
    answer, = drive(runtime, [{"kind": "command", "name": "creer", "ctx": {**WRITE, "args": ASK}}],
                    {KEY: {"sessionId": "session-0001", **entry}})
    assert ("Rien n'est encore créé" in answer["text"]) is accepted, answer


def test_the_plugin_and_the_engine_know_the_same_commands(runtime: Path) -> None:
    definitions, = drive(runtime, [{"kind": "definitions"}])
    scopes = {d["name"]: d["requiredScopes"] for d in definitions}
    assert set(scopes) == {*native_missions.COMMANDS, *native_integrations.COMMANDS,
                           "projets", "projet", "reprise", "etat"}
    assert {name for name, wanted in scopes.items() if wanted == ["operator.sessions.read"]} == {
        "projets", "reprise", "etat", "questions", "pratique",
        "sources", "chercher", "propositions", "voir", "livrables", "capacites", "changement"}


def test_shared_texts_name_native_commands_only() -> None:
    texts = [*chat_flow.NEXT_STEP.values(), *chat_flow.REFUSALS.values(),
             "`!etat` `!continuer` `!reprendre`", "```\napprouver plan AB12\n```"]
    shown = "\n".join(native_missions.native_text(t) for t in texts)
    assert "!" not in shown and "/approuver plan AB12" in shown
    assert "`/projet` `/reprise` `/lancer`" in shown


def test_a_binding_never_comes_from_the_job_folder(runtime: Path) -> None:
    project = create(runtime)
    with pytest.raises(ValueError):
        bind(runtime, project.name, name="s3", blank=False)


def test_the_helper_answers_one_line(runtime: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "clawfedora.native_missions"], text=True, capture_output=True,
        input=json.dumps(session(op="lancer", args="")), check=False,
        env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)})
    assert done.returncode == 2 and "rattaché" in json.loads(done.stdout)["error"]
