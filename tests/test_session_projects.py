"""G05-T3: one native session, one project, read only (T-12, T-13, R08)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier import fixture as dossier_fixture

from clawfedora import agent_tools, change_dossier, chat_projects, session_projects
from clawfedora.agents import deploy_workspaces
from clawfedora.knowledge import build_index
from clawfedora.project_intake import create_project

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/clawfedora-toolkit/index.mjs"
CANARY = {"alpha": "CANARI-ALPHA-7319", "beta": "CANARI-BETA-8246"}


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    for name, canary in CANARY.items():
        note = tmp_path / f"{name}.md"
        note.write_text(f"Le canari du projet est {canary}.\n", encoding="utf-8")
        build_index(ROOT, create_project(ROOT, root, name, f"Projet {name}",
                                         intake_items=[note]))
    return root


def session(role: str = "chef-operations", name: str = "s1", ident: str = "session-0001",
            **extra: Any) -> dict[str, Any]:
    return {"agent": role, "session_key": f"agent:{role}:{name}", "session_id": ident, **extra}


def bind(runtime: Path, project: str, *, fork: str | None = None,
         fork_id: str | None = "session-0001", blank: bool = True, **where: Any) -> str:
    source = None if fork is None else {"session_key": fork, "session_id": fork_id}
    return str(session_projects.handle(runtime, ROOT, session(
        **where, op="projet", args=project,
        origin={"fork": source, "blank": blank and fork is None}))["text"])


def read(runtime: Path, params: dict[str, Any], **where: Any) -> dict[str, Any]:
    return session_projects.handle(runtime, ROOT, session(**where, op="tool", params=params))


def tree(root: Path) -> dict[str, tuple[str, int]]:
    return {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


BLANK = {"fork": None, "blank": True}
OPERATIONS: list[dict[str, Any]] = [
    {"operation": "state"}, {"operation": "resume"}, {"operation": "files"},
    {"operation": "search", "query": "canari"}]


# --------------------------------------------------------------- T-12, isolation

def test_two_projects_two_roles_never_mix(runtime: Path) -> None:
    before = tree(runtime / "projects")
    bind(runtime, "alpha")
    bind(runtime, "beta", role="ingenieur-devops")
    for role, own, other in (("chef-operations", "alpha", "beta"),
                             ("ingenieur-devops", "beta", "alpha")):
        for params in OPERATIONS:
            answer = read(runtime, params, role=role)
            assert answer["project_id"] == own
            text = json.dumps(answer, ensure_ascii=False)
            assert CANARY[other] not in text and f"Projet {other}" not in text
        assert CANARY[own] in json.dumps(read(runtime, OPERATIONS[3], role=role))
    assert tree(runtime / "projects") == before


def test_a_free_session_reads_nothing(runtime: Path) -> None:
    bind(runtime, "alpha")
    for where in ({"name": "s2"}, {"role": "auditeur-qualite"}, {"ident": "session-0002"}):
        for params in OPERATIONS:
            with pytest.raises(ValueError, match="aucun projet rattaché"):
                read(runtime, params, **where)


@pytest.mark.parametrize("extra", [
    {"project_id": "beta"}, {"project": "beta"}, {"approved": True}, {"apply": True},
    {"human_approved": True}, {"confirm": "beta"}, {"approval": "x"}, {"session_key": "x"}])
def test_no_identifier_and_no_approval_from_the_model(runtime: Path, extra: dict[str, Any]) -> None:
    bind(runtime, "alpha")
    with pytest.raises(ValueError, match="non autorisé"):
        read(runtime, {"operation": "state", **extra})


@pytest.mark.parametrize("project", [
    "../alpha", "alpha/../beta", "/etc", "Alpha ", "inconnu", "alpha\nbeta", ".", "..", "-x"])
def test_forged_project_identifiers_bind_nothing(runtime: Path, project: str) -> None:
    with pytest.raises((ValueError, FileNotFoundError)):
        bind(runtime, project + "\x00" if project == "Alpha " else project)
    assert not list((runtime / "state").rglob("*.json"))


@pytest.mark.parametrize("changes", [
    {"agent": "main"}, {"agent": "ingenieur-devops"}, {"session_key": "main"},
    {"session_key": None}, {"session_id": None}, {"session_id": "../../x"},
    {"session_key": "agent:chef-operations:a/../b"}])
def test_an_unidentified_session_is_refused(runtime: Path, changes: dict[str, Any]) -> None:
    request = {**session(op="projet", args="alpha", origin=BLANK), **changes}
    with pytest.raises(ValueError, match="non identifiée"):
        session_projects.handle(runtime, ROOT, request)


def test_a_conversation_keeps_its_project_for_life(runtime: Path) -> None:
    bind(runtime, "alpha")
    assert "garde ce projet" in bind(runtime, "alpha")  # idempotent, and said to the person
    for ident in ("session-0001", "session-0002"):
        with pytest.raises(ValueError, match="rattachée à `alpha`"):
            bind(runtime, "beta", ident=ident)
    # Recreated under the same key: free until a person binds it again.
    assert "alpha" in bind(runtime, "alpha", ident="session-0002")
    assert read(runtime, {"operation": "state"}, ident="session-0002")["project_id"] == "alpha"


def test_a_copied_conversation_only_takes_the_project_of_its_source(runtime: Path) -> None:
    bind(runtime, "alpha")
    source = "agent:chef-operations:s1"
    with pytest.raises(ValueError, match="copie"):
        bind(runtime, "beta", name="copy", fork=source)
    assert "alpha" in bind(runtime, "alpha", name="copy", fork=source)
    # Unknown or unbound source (possibly itself a copy): nothing can be proven.
    for unknown in ("agent:chef-operations:libre", "inconnue"):
        with pytest.raises(ValueError, match="copie"):
            bind(runtime, "alpha", name="copy2", fork=unknown)
    # An origin the toolkit did not fully report proves nothing.
    for missing in ({}, {"origin": None}, {"origin": {"fork": None}}, {"origin": {"blank": True}},
                    {"origin": {"fork": None, "blank": 1}}, {"fork_source": None}):
        with pytest.raises(ValueError, match="origine|prouvé"):
            session_projects.handle(runtime, ROOT, session(
                name="copy3", op="projet", args="alpha", **missing))


def replace_project(runtime: Path, name: str, created: Any = "2020-01-01T00:00:00Z") -> None:
    """Another project under the same name: only its creation date tells them apart."""
    path = runtime / f"projects/{name}/project.json"
    manifest = json.loads(path.read_text())
    manifest["created_at"] = created
    path.write_text(json.dumps(manifest))


def test_a_copy_checks_the_whole_identity_of_its_source(runtime: Path) -> None:
    """CA-580-01: same name is not same project, same key is not same conversation."""
    source = "agent:chef-operations:s1"
    bind(runtime, "alpha")
    for ident in ("session-0002", None, ""):
        with pytest.raises(ValueError, match="copie"):
            bind(runtime, "alpha", name="copy", fork=source, fork_id=ident)
    replace_project(runtime, "alpha")
    for where in ({}, {"name": "copy", "fork": source}, {"ident": "session-0002"}):
        with pytest.raises(ValueError, match="remplacé|copie"):
            bind(runtime, "alpha", **where)
    assert len(list((runtime / "state/session-projects").glob("*.json"))) == 1
    # The new project remains usable, from a new conversation.
    assert "rattachée à `alpha`" in bind(runtime, "alpha", name="neuve")


@pytest.mark.parametrize("created", [None, "", 3])
def test_a_project_without_a_creation_date_is_not_bound(runtime: Path, created: Any) -> None:
    replace_project(runtime, "alpha", created)
    with pytest.raises(ValueError, match="identité"):
        bind(runtime, "alpha")


def test_successive_copies_need_each_link_proven(runtime: Path) -> None:
    bind(runtime, "alpha")
    names = ["s1", "c1", "c2", "c3"]
    keys = [f"agent:chef-operations:{name}" for name in names]
    with pytest.raises(ValueError, match="copie"):  # c1 is not bound yet
        bind(runtime, "alpha", name="c2", fork=keys[1])
    for index in (1, 2, 3):
        with pytest.raises(ValueError, match="copie"):
            bind(runtime, "beta", name=names[index], fork=keys[index - 1])
        assert "alpha" in bind(runtime, "alpha", name=names[index], fork=keys[index - 1])
    replace_project(runtime, "alpha")
    with pytest.raises(ValueError, match="copie"):
        bind(runtime, "alpha", name="c4", fork=keys[3])


def test_a_lost_binding_fails_closed(runtime: Path) -> None:
    """CA-580-02: without our record, only the host's history can speak."""
    bind(runtime, "alpha")
    folder = runtime / "state/session-projects"
    for lose in (lambda: next(folder.glob("*.json")).unlink(), lambda: shutil.rmtree(folder)):
        lose()
        with pytest.raises(ValueError, match="aucun projet rattaché"):
            read(runtime, {"operation": "state"})
        for project in ("beta", "alpha"):
            with pytest.raises(ValueError, match="ne peut pas être prouvé"):
                bind(runtime, project, blank=False)
            with pytest.raises(ValueError, match="copie"):
                bind(runtime, project, name="copy", fork="agent:chef-operations:s1")
        assert not list(folder.glob("*.json"))
        bind(runtime, "alpha", name="autre")
    # The other half restored: our record is there, the conversation is not.
    bind(runtime, "alpha", name="s7")
    with pytest.raises(ValueError, match="rattachée à `alpha`"):
        bind(runtime, "beta", name="s7", ident="session-0009")


def test_a_worker_session_is_never_bound(runtime: Path) -> None:
    with pytest.raises(ValueError, match="session interne"):
        bind(runtime, "alpha", name="explicit:7c0e4f2a-0000-4000-8000-000000000000")


def test_concurrent_bindings_keep_one_project(runtime: Path) -> None:
    """Separate processes, as the Gateway runs them."""
    for attempt in range(4):
        running = [subprocess.Popen(
            [sys.executable, "-m", "clawfedora.session_projects"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True,
            env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}) for _ in range(6)]
        for index, process in enumerate(running):
            assert process.stdin is not None
            process.stdin.write(json.dumps(session(
                name=f"r{attempt}", op="projet", args=("alpha", "beta")[index % 2],
                origin=BLANK)))
            process.stdin.flush()
        answers = [json.loads(process.communicate(timeout=60)[0]) for process in running]
        project = read(runtime, {"operation": "state"}, name=f"r{attempt}")["project_id"]
        for index, answer in enumerate(answers):
            assert ("text" in answer) is (("alpha", "beta")[index % 2] == project), answer


def test_the_check_and_the_write_are_one_step(
    runtime: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """While one command checks the origin, another for the same session must wait."""
    second_entered = threading.Event()
    entered: list[str] = []
    prove = session_projects._prove_origin

    def slow(where: Path, request: dict[str, Any], project: tuple[str, str]) -> None:
        entered.append(project[0])
        if len(entered) == 1:
            second_entered.wait(1.0)  # expires: the lock keeps the other one out
        else:
            second_entered.set()
        prove(where, request, project)

    def attempt(name: str) -> None:
        with contextlib.suppress(ValueError):
            bind(runtime, name)

    monkeypatch.setattr(session_projects, "_prove_origin", slow)
    threads = [threading.Thread(target=attempt, args=(name,)) for name in CANARY]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert len(entered) == 1
    assert read(runtime, {"operation": "state"})["project_id"] == entered[0]


def many(runtime: Path, count: int) -> None:
    for index in range(count):
        folder = runtime / f"projects/lot-{index:04}"
        folder.mkdir()
        (folder / "project.json").write_text(json.dumps({
            "project_id": folder.name, "title": f"Dossier {index}", "status": "INTAKE",
            "created_at": "2026-01-01T00:00:00Z"}))


def test_a_search_goes_past_the_first_fifty_projects(
    runtime: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA-580-03: filter, then limit, and say what is missing."""
    many(runtime, 58)  # 60 with alpha and beta

    def say(args: str) -> str:
        return str(session_projects.handle(runtime, ROOT, session(op="projets", args=args))["text"])

    for query in ("lot-0057", "Dossier 57"):
        assert "`lot-0057`" in say(query) and "tronquée" not in say(query)
    everything = say("")
    assert everything.count("\n- `") + 1 == 50 and "50 projets affichés sur 60" in everything
    assert "ne correspond" in say("introuvable")
    # Bounded exploration: never "nothing matches" when some were not read.
    monkeypatch.setattr(chat_projects, "MAX_EXPLORED", 10)
    assert "50 projets n'ont pas été examinés" in say("introuvable")
    assert "ne correspond" not in say("introuvable")
    assert "`lot-0057`" in say("lot-0057") and "Recherche incomplète" in say("lot-0057")


def test_a_project_replaced_under_the_same_name_is_not_served(runtime: Path) -> None:
    bind(runtime, "alpha")
    path = runtime / "projects/alpha/project.json"
    manifest = json.loads(path.read_text())
    manifest["created_at"] = "2020-01-01T00:00:00Z"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="remplacé"):
        read(runtime, {"operation": "state"})


# ----------------------------------------------------------------- T-13, files

def test_a_link_in_the_project_is_refused(runtime: Path, tmp_path: Path) -> None:
    bind(runtime, "alpha")
    (runtime / "projects/alpha/sources/lien").symlink_to(tmp_path / "beta.md")
    with pytest.raises(ValueError, match="lié|symbolique|symlink"):
        read(runtime, {"operation": "files"})


def test_a_special_file_in_the_project_is_refused(runtime: Path) -> None:
    bind(runtime, "alpha")
    os.mkfifo(runtime / "projects/alpha/sources/tube")
    with pytest.raises(ValueError, match="spécial"):
        read(runtime, {"operation": "files"})


def test_an_altered_source_is_reported_and_not_searched(runtime: Path) -> None:
    bind(runtime, "alpha")
    source = next((runtime / "projects/alpha/intake").glob("*.md"))
    source.chmod(0o600)
    source.write_text("Contenu changé après réception : canari\n", encoding="utf-8")
    context = read(runtime, {"operation": "search", "query": "canari"})["context"]
    assert context["passages"] == [] and context["source_integrity"] == "UNVERIFIED_CHANGED"
    assert read(runtime, {"operation": "resume"})["source_integrity"] == "CHANGED"


def test_the_list_of_files_is_bounded(runtime: Path) -> None:
    bind(runtime, "alpha")
    for index in range(session_projects.MAX_FILES + 5):
        (runtime / f"projects/alpha/deliverables/{index:03}.txt").write_text("x")
    answer = read(runtime, {"operation": "files"})
    assert len(answer["files"]) == session_projects.MAX_FILES
    assert answer["truncated"] is True and answer["total"] > len(answer["files"])
    assert len(json.dumps(answer, ensure_ascii=False).encode()) <= session_projects.MAX_ANSWER_BYTES


@pytest.mark.parametrize("damage", ["mode", "json", "link", "other-session", "folder"])
def test_a_damaged_binding_never_reads_a_project(
    runtime: Path, tmp_path: Path, damage: str,
) -> None:
    bind(runtime, "alpha")
    folder = runtime / "state/session-projects"
    path = next(folder.glob("*.json"))
    assert path.stat().st_mode & 0o777 == 0o600 and folder.stat().st_mode & 0o777 == 0o700
    if damage == "mode":
        path.chmod(0o644)
    elif damage == "json":
        path.write_text("{")
    elif damage == "link":
        path.rename(tmp_path / "ailleurs")
        path.symlink_to(tmp_path / "ailleurs")
    elif damage == "other-session":
        path.write_text(path.read_text().replace(":s1", ":s9"))
    else:
        folder.chmod(0o755)
    with pytest.raises(ValueError, match="rattachement"):
        read(runtime, {"operation": "state"})
    with pytest.raises(ValueError, match="rattachement"):
        bind(runtime, "beta")


# -------------------------------------------------------------------- commands

def test_commands_list_state_and_resume_without_writing(runtime: Path) -> None:
    before = tree(runtime / "projects")

    def say(op: str, args: str = "") -> str:
        return str(session_projects.handle(runtime, ROOT, session(op=op, args=args))["text"])

    assert "`alpha`" in say("projets") and "`beta`" in say("projets")
    assert "`beta`" not in say("projets", "alpha")
    assert re.search(r"modifié le \d{4}-\d\d-\d\d", say("projets"))
    assert say("projet") == say("reprise") == session_projects.FREE
    bind(runtime, "alpha")
    assert "alpha" in say("projet") and "Reprise de projet" in say("reprise")
    # The shared engine names Atelier commands: the native answer says where they work.
    assert "`!" not in say("projet") or "Atelier" in say("projet")
    assert tree(runtime / "projects") == before


def test_project_and_reprise_catch_up_but_mentor_reads_do_not_write(
    runtime: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    bind(runtime, "alpha")
    calls: list[tuple[Path, Path]] = []

    def catch_up(project: Path, repo: Path) -> dict[str, Any]:
        calls.append((project, repo))
        return {"status": "CATCH_UP", "results": []}

    monkeypatch.setattr(change_dossier, "catch_up_safely", catch_up)
    for operation in ("projet", "reprise"):
        answer = session_projects.handle(runtime, ROOT, session(op=operation, args=""))
        assert "text" in answer
    assert calls == [(runtime / "projects/alpha", ROOT)] * 2
    read(runtime, {"operation": "state"})
    read(runtime, {"operation": "resume"})
    assert len(calls) == 2


def test_the_helper_answers_one_bounded_json_line(runtime: Path) -> None:
    def run(raw: bytes) -> tuple[int, dict[str, Any]]:
        done = subprocess.run(
            [sys.executable, "-m", "clawfedora.session_projects"], input=raw,
            capture_output=True, timeout=60, check=False,
            env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)})
        return done.returncode, json.loads(done.stdout)

    assert run(json.dumps(session(op="projets")).encode())[0] == 0
    unknown = session(op="projet", args="inconnu", origin=BLANK)
    assert run(json.dumps(unknown).encode()) == (2, {"error": "projet introuvable"})
    for raw in (b"[]", b"{", b"\xff", b"{}", b" " * 20_000):
        code, answer = run(raw)
        assert code == 2 and set(answer) == {"error"}


def test_the_generic_tool_path_cannot_read_a_project(runtime: Path) -> None:
    deploy_workspaces(ROOT, runtime)
    with pytest.raises(ValueError, match="session OpenClaw rattachée"):
        agent_tools.invoke(runtime, "chef-operations", runtime / "workspaces/chef-operations",
                           session_projects.TOOL, {"operation": "state"})


# --------------------------------------------------------- the plugin, for real

def drive(runtime: Path, steps: list[dict[str, Any]],
          sessions: dict[str, Any] | None = None) -> list[Any]:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CLAWFEDORA_REQUIRE_NODE") == "1":
            pytest.fail("Node est requis dans ce job")
        pytest.skip("Node absent")
    python = runtime / "runtime/venv/bin/python"
    if not python.exists():
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        python.chmod(0o700)
    done = subprocess.run(
        [node, str(ROOT / "tests/js/toolkit_projects.mjs"), str(PLUGIN), str(runtime),
         json.dumps({"sessions": sessions or {}, "steps": steps})],
        capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    result: list[Any] = json.loads(done.stdout)
    return result


KEY = "agent:chef-operations:s1"
CONTEXT = {"agentId": "chef-operations", "sessionKey": KEY, "sessionId": "session-0001",
           "workspaceDir": "/x"}
WRITE = {**CONTEXT, "gatewayClientScopes": ["operator.write"]}


def test_commands_need_the_scope_of_a_person(runtime: Path) -> None:
    entry = {KEY: {"sessionId": "session-0001", "events": []}}
    refused = [{**CONTEXT, "args": "alpha", **scopes} for scopes in (
        {}, {"gatewayClientScopes": []}, {"gatewayClientScopes": ["operator.read"]},
        {"gatewayClientScopes": ["operator.sessions.read"]},
        {"gatewayClientScopes": "operator.write"})]
    *answers, definitions = drive(runtime, [
        *({"kind": "command", "name": "projet", "ctx": ctx} for ctx in refused),
        {"kind": "definitions"}], entry)
    assert all(a["text"].startswith("Commande réservée") for a in answers)
    assert not (runtime / "state/session-projects").exists()
    shown = {d["name"]: d["requiredScopes"] for d in definitions}
    assert {name: shown[name] for name in ("projets", "projet", "reprise", "etat")} == {
        "projets": ["operator.sessions.read"], "projet": ["operator.sessions.write"],
        "reprise": ["operator.sessions.read"], "etat": ["operator.sessions.read"]}
    assert all(d["requireAuth"] is True for d in definitions)


def test_the_plugin_binds_then_offers_the_tool(runtime: Path) -> None:
    copy = "agent:chef-operations:copy"
    sessions = {KEY: {"sessionId": "session-0001", "events": []},
                copy: {"sessionId": "session-0002", "forkedFromParent": True,
                       "forkSource": {"sessionKey": KEY, "sessionId": "session-0001"}}}
    tool = {"kind": "tool", "ctx": CONTEXT, "params": {"operation": "state"}}
    forked = {**WRITE, "sessionKey": copy, "sessionId": "session-0002"}
    before, bound, after, forged, mixed, stale, after_reset = drive(runtime, [
        tool, {"kind": "command", "name": "projet", "ctx": {**WRITE, "args": "alpha"}}, tool,
        {**tool, "params": {"operation": "state", "project_id": "beta"}},
        {"kind": "command", "name": "projet", "ctx": {**forked, "args": "beta"}},
        {"kind": "command", "name": "projet", "ctx": {
            **WRITE, "sessionId": "session-0009", "args": "alpha"}},
        {**tool, "ctx": {**CONTEXT, "sessionId": "session-0009"}}], sessions)
    assert after_reset == "absent"
    assert before == "absent"
    assert "rattachée à `alpha`" in bound["text"]
    assert after["project_id"] == "alpha"
    assert forged.startswith("refused") and "beta" not in forged
    assert mixed["text"].startswith("Refusé") and "copie" in mixed["text"]
    assert stale["text"].startswith("Refusé")


def test_change_command_separates_reading_mentor_and_human_writes(runtime: Path) -> None:
    project = runtime / "projects/alpha"
    value = dossier_fixture(project)
    change_dossier.save_dossier(project, value)
    bind(runtime, "alpha")
    read_scope = {**CONTEXT, "gatewayClientScopes": ["operator.read"]}
    identifier = value["id"]
    steps = [
        {"kind": "command", "name": "changement", "ctx": {**read_scope, "args": "etat"}},
        {"kind": "command", "name": "changement", "ctx": {
            **read_scope, "args": f"detail {identifier} i-01"}},
        {"kind": "command", "name": "changement", "ctx": {
            **read_scope, "args": f"decider {identifier} i-01 VERIFIE Relu"}},
        {"kind": "command", "name": "changement", "ctx": {
            **read_scope, "args": f"DECIDER {identifier} i-01 VERIFIE Relu"}},
        {"kind": "command", "name": "changement", "ctx": {
            **WRITE, "args": f"decider {identifier} i-01 VERIFIE Relu"}},
        {"kind": "command", "name": "changement", "ctx": {
            **WRITE, "args": f"clore {identifier} Trop tôt"}},
        {"kind": "tool", "ctx": CONTEXT, "params": {"operation": "state"}},
    ]
    status, detail, refused, uppercase, decided, closure, mentor = drive(
        runtime, steps, {KEY: {"sessionId": "session-0001", "events": []}}
    )
    assert "Évolution de la supervision" in status["text"]
    assert "Document : docs/exploitation.md" in detail["text"]
    assert refused["text"].startswith("Commande réservée")
    assert uppercase["text"].startswith("Commande réservée")
    assert "Décision VERIFIE enregistrée" in decided["text"]
    assert "clôture refusée" in closure["text"]
    assert mentor["change_dossier"]["state"] == "OUVERT"
    item = change_dossier.load_dossier(project, identifier)["items"][0]
    assert item["decision"]["state"] == "VERIFIE"
    shown = {row["id"]: row["state"] for row in mentor["change_dossier"]["dossiers"][0]["items"]}
    assert shown["i-01"] == "VERIFIE"


def said(role: str, text: str, provider: str = "openclaw") -> dict[str, Any]:
    return {"type": "message", "message": {
        "role": role, "content": text if role == "user" else [{"type": "text", "text": text}],
        **({} if role == "user" else {"provider": provider, "model": "gateway-injected"})}}


HEAD = {"type": "session", "version": 4, "id": "session-0001"}
LISTED = [HEAD, said("user", "/projets"), said("assistant", "- `alpha`")]
TURN = [said("user", "Bonjour"), said("assistant", "Réponse", "ollama")]
HISTORIES: dict[str, tuple[bool, dict[str, Any]]] = {
    "new": (True, {"events": []}),
    "listed": (True, {"events": LISTED}),
    "refused-then-again": (True, {"events": [
        *LISTED, said("user", "/projet zzz"), said("assistant", "Refusé : projet introuvable")]}),
    "model-chosen": (True, {"events": [HEAD, {"type": "model_change"}]}),
    "state-read": (True, {"events": [
        HEAD, said("user", "/etat"), said("assistant", "- **Ollama** : répond")]}),
    "turn": (False, {"events": [HEAD, *TURN]}),
    "turn-then-new": (False, {"events": [HEAD, *TURN, {"type": "reset", "reason": "new"}]}),
    "turn-in-progress": (False, {"events": [HEAD, said("user", "Bonjour")]}),
    "bound-then-lost": (False, {"events": [
        *LISTED, said("user", "/projet beta"),
        said("assistant", "Conversation rattachée à `beta`")]}),
    "bind-unanswered": (False, {"events": [*LISTED, said("user", "/projet beta")]}),
    "command-answered-by-a-model": (False, {"events": [
        HEAD, said("user", "/projets"), said("assistant", "x", "ollama")]}),
    "injected": (False, {"events": [*LISTED, said("assistant", "Données de beta")]}),
    "compacted": (False, {"events": [HEAD, {"type": "compaction", "summary": "beta"}]}),
    "tool-result": (False, {"events": [HEAD, said("toolResult", "beta")]}),
    "imported-copy": (False, {"events": [{**HEAD, "parentSession": "x"}]}),
    "copy-without-source": (False, {"events": [], "forkedFromParent": True}),
    "too-long": (False, {"events": [HEAD, *LISTED[1:] * 150]}),
    "history-lost-marks-kept": (False, {"events": [], "startedAt": 1}),
    "history-unreadable": (False, {}),
    "another-id": (False, {"events": [], "sessionId": "session-0002"}),
}


@pytest.mark.parametrize("case", HISTORIES)
def test_only_a_blank_conversation_takes_a_first_project(runtime: Path, case: str) -> None:
    """CA-580-02: the plugin reads the host's own history, an unknown event is a refusal."""
    accepted, entry = HISTORIES[case]
    answer, = drive(runtime, [{"kind": "command", "name": "projet",
                               "ctx": {**WRITE, "args": "alpha"}}],
                    {KEY: {"sessionId": "session-0001", **entry}})
    assert answer["text"].startswith("Conversation rattachée" if accepted else "Refusé : "), answer
    assert bool(list((runtime / "state").glob("session-projects/*.json"))) is accepted


def test_task_copies_are_readable_only_by_the_run_the_runner_issued(runtime: Path) -> None:
    deploy_workspaces(ROOT, runtime)
    workspace = runtime / "workspaces/chef-operations"
    relative = "projects/beta/T1/S1/note.md"
    copy = workspace / relative
    copy.parent.mkdir(parents=True)
    copy.write_text("canari")
    (workspace / "raccourci.md").symlink_to(copy)
    admission = runtime / "state/admission"
    admission.mkdir(parents=True)
    for name, kind, run in (("aa", "internal", "worker"), ("bb", "native", "native")):
        (admission / f"inflight-{name}.json").write_text(json.dumps({
            "kind": kind, "runId": run, "agentId": "chef-operations",
            "sessionId": "session-0001"}))
    blocked: list[tuple[str, dict[str, Any]]] = [
        ("read", {"path": value}) for value in (
            relative, f"./{relative}", f"@{relative}", f"file://{copy}", str(copy),
            f"skills/../{relative}", f"skills/../../chef-operations/{relative}",
            "raccourci.md", "projects", ".", "", "..", "~/x", "absent.md",
            "../auditeur-qualite/AGENTS.md", str(runtime / "projects/beta/project.json"))]
    blocked += [("read", {"path": 3}), ("pdf", {"pdf": relative}),
                ("pdf", {"pdfs": ["AGENTS.md", relative]}), ("view_image", {"path": relative}),
                ("view_image", {"paths": [relative]}),
                ("clawfedora_search", {"scope": "projects/beta", "query": "canari"}),
                ("clawfedora_impact", {"scope": ".", "changed_paths": ["x"]}),
                ("clawfedora_doc_links", {"scope": "projects/beta"})]
    allowed: list[tuple[str, dict[str, Any]]] = [
        ("read", {"path": "AGENTS.md"}), ("read", {"path": str(workspace / "TOOLS.md")}),
        ("read", {"path": "skills/plan-projet/SKILL.md"}),
        ("pdf", {"pdf": "https://example.org/a.pdf"}),
        ("clawfedora_search", {"query": "canari"}), ("clawfedora_tool_status", {}),
        ("web_search", {"query": "projects/beta"})]

    def guard(calls: list[tuple[str, dict[str, Any]]], **ctx: Any) -> list[Any]:
        return drive(runtime, [{"kind": "guard", "event": {"toolName": n, "params": p},
                                "ctx": {**CONTEXT, **ctx}} for n, p in calls])

    for ctx in ({"runId": "native"}, {}, {"runId": "worker", "sessionId": "session-0002"}):
        assert guard(blocked, **ctx) == [True] * len(blocked), ctx
    # Another role never borrows the run: its own files only (seen from its workspace).
    assert guard(blocked[:1] + blocked[4:5], runId="worker", agentId="auditeur-qualite") == [
        True, True]
    assert guard(allowed, runId="native") == [False] * len(allowed)
    assert guard([("read", {"path": "AGENTS.md"})], agentId="../chef-operations") == [True]
    # An unreadable admission state is a refusal, not a pass.
    admission.rename(runtime / "state/ailleurs")
    assert guard(blocked, runId="worker") == [True] * len(blocked)
    (runtime / "state/ailleurs").rename(admission)
    # The worker's own run is unchanged: the guard never blocks it.
    assert guard(blocked + allowed, runId="worker") == [False] * (len(blocked) + len(allowed))


def test_no_model_tool_accepts_an_approval(runtime: Path) -> None:
    """ADR 3.3: no parameter of a model tool carries or relays a human decision."""
    source = PLUGIN.read_text(encoding="utf-8")
    definitions = source[source.index("definitions"):source.index("const specialists")]
    names = set(re.findall(r"[\"']?([A-Za-z_]+)[\"']?\s*:\s*\{", definitions))
    assert "operation" in names and "scope" in names  # the pattern does read parameters
    forbidden = re.compile(r"approv|confirm|^apply|token|consent", re.IGNORECASE)
    assert not [name for name in names if forbidden.search(name)]


# ------------------------------------------------- T-07, an unfinished answer says so

def answer(reason: Any, *parts: Any) -> dict[str, Any]:
    return {"role": "assistant", "stopReason": reason, "content": list(parts)}


TEXT = {"type": "text", "text": "Le début"}


@pytest.mark.parametrize(("reason", "words"), [
    ("length", "Réponse incomplète"), ("error", "Réponse interrompue")])
def test_an_unfinished_answer_is_marked(runtime: Path, reason: str, words: str) -> None:
    (marked,) = drive(runtime, [{"kind": "write", "message": {**answer(reason, TEXT), "api": "x"}}])
    message = marked["message"]
    assert message["content"][0] == TEXT and words in message["content"][1]["text"]
    assert {k: v for k, v in message.items() if k != "content"} == {
        "role": "assistant", "stopReason": reason, "api": "x"}


@pytest.mark.parametrize("message", [
    answer("stop", TEXT), answer("toolUse", TEXT), answer("aborted", TEXT), answer(None, TEXT),
    answer("constructor", TEXT), answer("error"), answer("length", {"type": "text", "text": " "}),
    answer("error", {"type": "toolCall", "name": "x"}), {**answer("length"), "content": "x"},
    {**answer("length", TEXT), "role": "user"}, None])
def test_any_other_message_is_left_alone(runtime: Path, message: Any) -> None:
    assert drive(runtime, [{"kind": "write", "message": message}]) == [None]
