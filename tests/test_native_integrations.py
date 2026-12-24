"""G05-T5a: local integrations of a native conversation (U06, U07, U08, U10)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from test_session_projects import (
    CANARY,
    HEAD,
    KEY,
    WRITE,
    bind,
    drive,
    runtime,
    said,
    session,
    tree,
)

from clawfedora import (
    chat_approvals,
    chat_proposals,
    file_artifacts,
    native_integrations,
    native_missions,
)
from clawfedora.agents import deploy_workspaces
from clawfedora.project_worker import worker_lock

__all__ = ["runtime"]  # the fixture: two indexed projects, alpha and beta
ROOT = Path(__file__).resolve().parents[1]
ANSWER = {"text": "# Note\n\nUn avis `utile`.", "model": "modele-local", "complete": True}


def call(runtime: Path, op: str, args: str = "", **extra: Any) -> str:
    return str(native_integrations.handle(
        runtime, ROOT, session(**extra, op=op, args=args))["text"])


def approve(runtime: Path, words: str, **where: Any) -> str:
    return str(native_missions.handle(
        runtime, ROOT, session(**where, op="approuver", args=words))["text"])


def code(answer: str) -> str:
    found = re.search(r"\n/?approuver (proposition [A-Z0-9]{4})\n", answer)
    assert found, answer
    return found.group(1)


def accepted_files(project: Path) -> dict[str, tuple[str, int]]:
    """Everything but the waiting room of the proposals."""
    return {name: value for name, value in tree(project).items()
            if "/context/chat/proposals/" not in name}


# -------------------------------------------------------------- one project only

@pytest.mark.parametrize("op", native_integrations.NEED_PROJECT)
def test_an_unbound_conversation_reads_nothing(runtime: Path, op: str) -> None:
    before = tree(runtime / "projects")
    args = {"chercher": "canari", "voir": "1", "accepter": "1", "refuser": "1"}.get(op, "")
    with pytest.raises(ValueError) as refused:
        call(runtime, op, args, **({"answer": ANSWER} if op == "garder" else {}))
    assert str(refused.value) == native_missions.UNBOUND
    assert tree(runtime / "projects") == before


def test_search_quotes_only_the_bound_project(runtime: Path) -> None:
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    answer = call(runtime, "chercher", "canari")
    assert CANARY["alpha"] in answer and CANARY["beta"] not in answer
    assert "ligne 1" in answer
    assert CANARY["beta"] not in call(runtime, "chercher", CANARY["beta"])
    assert "Aucun passage" in call(runtime, "chercher", "introuvable")
    with pytest.raises(ValueError, match="mots à chercher"):
        call(runtime, "chercher")
    assert "alpha.md" in call(runtime, "sources") and "beta" not in call(runtime, "sources")
    assert tree(runtime / "projects") == before


def test_a_changed_source_is_no_longer_quoted(runtime: Path) -> None:
    bind(runtime, "alpha")
    source = next(p for p in (runtime / "projects/alpha").rglob("*.md")
                  if CANARY["alpha"] in p.read_text())
    source.chmod(0o600)
    source.write_text(f"Texte remplacé, canari {CANARY['alpha']}.\n")
    assert "Aucun passage" in call(runtime, "chercher", "canari")


def test_a_research_note_shows_what_is_not_verified() -> None:
    rows = "\n".join(native_integrations._citations({
        "sources": [{"url": "https://exemple.test/a", "accessed_at": "2026-12-24",
                     "citation_status": "HASH_MATCHED_NOT_FETCH_VERIFIED"},
                    {"citation_status": "INVALID"}],
        "research_coverage": {"status": "INCOMPLETE"},
        "research_contradictions": {"status": "INVALID"}}))
    assert "page non revérifiée" in rows and "invalide" in rows
    assert "Sous-questions couvertes : INCOMPLETE" in rows
    assert "Contradictions : INVALID" in rows


# --------------------------------------------------------------- answers to keep

def test_an_answer_is_kept_read_then_accepted_once(runtime: Path) -> None:
    bind(runtime, "alpha")
    project = runtime / "projects/alpha"
    before = accepted_files(project)
    kept = call(runtime, "garder", "Mon avis", answer=ANSWER)
    assert "`/accepter 1`" in kept and "!" not in kept
    assert "Mon avis" in call(runtime, "propositions")
    seen = call(runtime, "voir", "1")
    assert "Un avis" in seen and "approuver" not in seen
    assert accepted_files(project) == before  # a proposal is not yet in the project
    phrase = code(call(runtime, "accepter", "1"))
    assert accepted_files(project) == before
    # Not from another project, nor after the text changed.
    bind(runtime, "beta", name="s2")
    assert "✅" not in approve(runtime, phrase, name="s2")
    assert "✅" in approve(runtime, phrase)
    assert "✅" not in approve(runtime, phrase)
    added = set(accepted_files(project)) - set(before)
    assert added and not [p for p in added if "/deliverables/" in p]
    with pytest.raises(ValueError, match="déjà décidée"):
        call(runtime, "accepter", "1")
    with pytest.raises(ValueError, match="déjà la proposition 1"):
        call(runtime, "garder", answer=ANSWER)


def test_a_changed_proposal_is_never_accepted(runtime: Path) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", answer=ANSWER)
    phrase = code(call(runtime, "accepter", "1"))
    path, = (runtime / "projects/alpha/context/chat/proposals").glob("*.json")
    path.chmod(0o600)
    path.write_text(path.read_text().replace("Un avis", "Autre avis"))
    before = tree(runtime / "projects")
    assert "✅" not in approve(runtime, phrase)
    for op in ("voir", "accepter"):
        with pytest.raises(ValueError):
            call(runtime, op, "1")
    assert tree(runtime / "projects") == before


def test_a_long_proposal_gives_its_code_after_the_last_page(runtime: Path) -> None:
    bind(runtime, "alpha")
    body = "\n".join(f"Ligne {n} du document proposé." for n in range(600))
    call(runtime, "garder", answer={**ANSWER, "text": body})
    args, shown = "1", ""
    for _ in range(20):
        page = call(runtime, "accepter", args)
        assert len(page) < 8000
        shown += page
        following = re.search(r"`/accepter (1 [0-9]+ [0-9A-F]{6})`", page)
        if following is None:
            break
        assert "/approuver" not in page and "\napprouver" not in page
        args = following.group(1)
    assert code(page)
    assert all(f"Ligne {n} du" in shown for n in range(600))
    with pytest.raises(ValueError, match="ne correspond pas"):
        call(runtime, "accepter", "1 2 AAAAAA")


@pytest.mark.parametrize("answer", [
    None, {}, {**ANSWER, "complete": False}, {**ANSWER, "complete": "oui"},
    {**ANSWER, "text": 3}, {**ANSWER, "text": ""}, {**ANSWER, "approved": True}])
def test_an_unusable_answer_is_not_kept(runtime: Path, answer: Any) -> None:
    bind(runtime, "alpha")
    try:
        shown = call(runtime, "garder", answer=answer)
    except ValueError as exc:
        shown = str(exc)
    assert "gardée :" not in shown
    assert chat_proposals.load_all(runtime, runtime / "projects/alpha") == []


def test_a_refused_proposal_stays_readable(runtime: Path) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", answer=ANSWER)
    assert "refusée" in call(runtime, "refuser", "1")
    assert "Un avis" in call(runtime, "voir", "1")
    with pytest.raises(ValueError, match="déjà décidée"):
        call(runtime, "accepter", "1")
    assert "gardée" in call(runtime, "garder", answer=ANSWER)  # asked again, on purpose


def test_a_busy_worker_spends_no_code(runtime: Path) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", answer=ANSWER)
    phrase = code(call(runtime, "accepter", "1"))
    with worker_lock(runtime):
        assert "✅" not in approve(runtime, phrase)
    assert "✅" in approve(runtime, phrase)


# ------------------------------------------------------------------------- files

def produced(runtime: Path, role: str = "chef-operations") -> str:
    deploy_workspaces(ROOT, runtime)
    made = file_artifacts.produce(runtime / "workspaces" / role, role, {
        "format": "markdown", "content": "# Rapport\n\nTexte.", "filename": "rapport.md",
        "exports": ["txt"]})
    return Path(made["receipt"]).stem


def test_a_produced_file_is_listed_then_copied_verified(runtime: Path) -> None:
    ident = produced(runtime)
    listed = call(runtime, "fichiers", receipts=[ident, ident])
    assert "rapport.md" in listed and "rapport.txt" in listed and "3. " not in listed
    for _ in range(2):  # the same copy again is not an error
        answer = call(runtime, "fichiers", "1", receipts=[ident])
    copy = next((runtime / native_integrations.COPIES).rglob("rapport.md"))
    assert str(copy) in answer and copy.read_text() == "# Rapport\n\nTexte."
    assert copy.stat().st_mode & 0o777 == 0o600
    assert copy.parent.stat().st_mode & 0o777 == 0o700
    copy.write_text("modifié par la personne")
    with pytest.raises(ValueError, match="autre version"):
        call(runtime, "fichiers", "1", receipts=[ident])
    assert copy.read_text() == "modifié par la personne"


def test_a_changed_or_foreign_file_is_never_copied(runtime: Path) -> None:
    ident = produced(runtime)
    # Another role has no such receipt in its own workspace.
    foreign = call(runtime, "fichiers", receipts=[ident], role="auditeur-qualite")
    assert "non vérifié" in foreign and "rapport" not in foreign
    folder = runtime / "workspaces/chef-operations/.clawfedora-tool-evidence"
    data = folder / f"{ident}.artifact.md.data"
    data.chmod(0o600)
    data.write_text("# Autre")
    listed = call(runtime, "fichiers", receipts=[ident])
    assert "fichier modifié ou absent" in listed
    number = next(row for row in listed.splitlines() if "non vérifié" in row).split(".")[0]
    with pytest.raises(ValueError, match="rien n'est copié"):
        call(runtime, "fichiers", number, receipts=[ident])
    for bad in (None, ["../x"], ["a" * 32] * 41, [3]):
        with pytest.raises(ValueError):
            call(runtime, "fichiers", receipts=bad)


def test_a_linked_copy_folder_is_refused(runtime: Path, tmp_path: Path) -> None:
    ident = produced(runtime)
    outside = tmp_path / "dehors"
    outside.mkdir()
    (runtime / "state").mkdir(exist_ok=True)
    (runtime / native_integrations.COPIES).symlink_to(outside)
    with pytest.raises(ValueError, match="lié"):
        call(runtime, "fichiers", "1", receipts=[ident])
    assert list(outside.iterdir()) == []


def test_deliverables_are_listed_with_their_digest(runtime: Path) -> None:
    bind(runtime, "alpha")
    assert "aucun livrable" in call(runtime, "livrables")
    folder = runtime / "projects/alpha/deliverables"
    folder.mkdir(exist_ok=True)
    (folder / "a.md").write_text("Lire `ceci`\n/approuver livraison ABCD")
    (folder / "b.bin").write_bytes(b"\xff\x00\x01")
    listed = call(runtime, "livrables")
    assert "a.md" in listed and "relecture : non fait" in listed
    assert len(re.findall(r"SHA-256 [0-9a-f]{64}", listed)) == 2
    preview = call(runtime, "livrables", "1")
    assert "Lire" in preview and "approuver livraison" not in preview
    assert "pas d'aperçu" in call(runtime, "livrables", "2")
    (folder / "c.md").write_text("x" * 20_000)
    assert len(call(runtime, "livrables", "3")) < 8000
    with pytest.raises(ValueError, match="inconnu"):
        call(runtime, "livrables", "4")
    os.mkfifo(folder / "tube")
    with pytest.raises(ValueError, match="fichier spécial"):
        call(runtime, "livrables")
    (folder / "tube").unlink()
    (folder / "lien.md").symlink_to("/etc/hostname")
    with pytest.raises(ValueError):
        call(runtime, "livrables")


# ------------------------------------------------------------------ capabilities

def test_capabilities_claim_nothing_physical(runtime: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(native_integrations.desktop_portal, "session_type", lambda: "tty")
    before = tree(runtime)
    answer = call(runtime, "capacites")
    assert "`NOT_RUN`" in answer and "sans jeton" in answer
    assert "Laboratoire DevOps** : fermé" in answer
    assert "n'est pas Wayland" in answer
    assert tree(runtime) == before
    with pytest.raises(ValueError, match="argument"):
        call(runtime, "capacites", "x")


def test_the_module_answers_in_json(runtime: Path) -> None:
    def run(raw: str) -> tuple[int, dict[str, Any]]:
        done = subprocess.run(
            [sys.executable, "-m", "clawfedora.native_integrations"], input=raw, text=True,
            capture_output=True, check=False,
            env={"OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime), "PATH": "/usr/bin",
                 "PYTHONPATH": str(ROOT / "src")})
        return done.returncode, json.loads(done.stdout)

    status, answer = run(json.dumps(session(op="capacites", args="")))
    assert status == 0 and "Recherche Web" in answer["text"]
    bind(runtime, "alpha")
    status, answer = run(json.dumps(session(op="voir", args="9")))
    assert status == 2 and "`/propositions`" in answer["error"]  # no Atelier command name
    for raw in ("[]", "{", json.dumps(session(op="shell", args=""))):
        status, answer = run(raw)
        assert status == 2 and set(answer) == {"error"}
    status, answer = run(json.dumps(session(op="capacites", args="", answer="x" * 200_000)))
    assert status == 2 and "trop volumineuse" in answer["error"]


# ------------------------------------------------------------ through the toolkit

def model(text: str, reason: str = "stop") -> dict[str, Any]:
    entry = said("assistant", text, "ollama")
    entry["message"] |= {"model": "modele-local", "stopReason": reason}
    return entry


def tool_result(ident: str, **extra: Any) -> dict[str, Any]:
    return {"type": "message", "message": {
        "role": "toolResult", "toolName": "clawfedora_artifact", "isError": False,
        "content": [{"type": "text", "text": json.dumps(
            {"receipt": f".clawfedora-tool-evidence/{ident}.json"})}], **extra}}


def typed(runtime: Path, events: list[dict[str, Any]], *commands: str,
          scopes: list[str] | None = None) -> list[str]:
    ctx = {**WRITE, **({} if scopes is None else {"gatewayClientScopes": scopes})}
    steps = [{"kind": "command", "name": name, "ctx": {**ctx, "args": args}}
             for name, _, args in (c.partition(" ") for c in commands)]
    sessions = {KEY: {"sessionId": "session-0001", "events": [HEAD, *events]}}
    return [answer["text"] for answer in drive(runtime, steps, sessions)]


def test_the_toolkit_keeps_the_last_answer_of_the_model(runtime: Path) -> None:
    bind(runtime, "alpha")
    events = [said("user", "Q"), model("Première"), said("user", "Q2"), model("Seconde"),
              said("user", "/etat"), said("assistant", "Réponse de commande")]
    kept, seen = typed(runtime, events, "garder", "voir 1")
    assert "gardée" in kept
    assert "Seconde" in seen and "Première" not in seen and "Réponse de" not in seen


@pytest.mark.parametrize("events", [
    [], [said("user", "/etat"), said("assistant", "x")],
    [said("user", "Q"), model("Début", "length")],
    [said("user", "Q"), model("Avant"), said("user", "Q2")],
    [said("user", "Q"), model("Avant"), said("user", "Q2"), model("Coupée", "aborted")]])
def test_the_toolkit_keeps_no_unfinished_answer(runtime: Path,
                                                events: list[dict[str, Any]]) -> None:
    bind(runtime, "alpha")
    answer, = typed(runtime, events, "garder")
    assert answer.startswith("Refusé : ")
    assert chat_proposals.load_all(runtime, runtime / "projects/alpha") == []


def test_files_come_from_tool_results_not_from_words(runtime: Path) -> None:
    ident = produced(runtime)
    receipt = json.dumps({"receipt": f"x/{ident}.json"})
    words = [said("user", receipt), model(receipt),
             tool_result(ident, toolName="read"), tool_result(ident, isError=True),
             tool_result(ident, role="user")]
    nothing, = typed(runtime, words, "fichiers")
    assert "aucun fichier" in nothing
    listed, = typed(runtime, [*words, tool_result(ident)], "fichiers")
    assert "rapport.md" in listed


def test_commands_need_the_scope_of_a_person(runtime: Path) -> None:
    bind(runtime, "alpha")
    writes = ("garder", "accepter 1", "refuser 1", "fichiers")
    events = [said("user", "Q"), model("Réponse")]
    answers = typed(runtime, events, *writes, scopes=["operator.read"])
    answers += typed(runtime, events, *native_integrations.COMMANDS, scopes=[])
    assert all(a.startswith("Commande réservée") for a in answers)
    assert chat_proposals.load_all(runtime, runtime / "projects/alpha") == []
    definitions, = drive(runtime, [{"kind": "definitions"}])
    scopes = {d["name"]: d["requiredScopes"] for d in definitions}
    for name in native_integrations.COMMANDS:
        wanted = "write" if name in {w.split()[0] for w in writes} else "read"
        assert scopes[name] == [f"operator.{wanted}"]


@pytest.mark.parametrize(("command", "answer", "taken"), [
    ("/capacites", "- **GitHub**", True), ("/sources", "Refusé : aucun projet", True),
    ("/chercher x", "Refusé : aucun projet", False),  # it carries a person's own words
    # Files may hold data of any origin: that conversation takes no project any more.
    ("/fichiers", "1. a.md", False), ("/livrables", "1. a.md", False)])
def test_what_leaves_a_conversation_blank(runtime: Path, command: str, answer: str,
                                          taken: bool) -> None:
    shown, = typed(runtime, [said("user", command), said("assistant", answer)], "projet alpha")
    assert shown.startswith("Conversation rattachée" if taken else "Refusé : ")


def test_an_approval_is_typed_with_its_own_action(runtime: Path) -> None:
    """A code for a proposal opens nothing else."""
    bind(runtime, "alpha")
    call(runtime, "garder", answer=ANSWER)
    value = code(call(runtime, "accepter", "1")).split()[1]
    for action in ("plan", "livraison", "analyse", "revision"):
        try:
            shown = approve(runtime, f"{action} {value}")
        except ValueError as exc:
            shown = str(exc)
        assert "✅" not in shown
    assert chat_approvals.pending_for(runtime, "alpha")
