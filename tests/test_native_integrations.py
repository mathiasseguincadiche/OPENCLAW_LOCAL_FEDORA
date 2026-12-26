"""G05-T5a: local integrations of a native conversation (U06, U07, U08, U10)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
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
    approval_view,
    chat_approvals,
    chat_flow,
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


# CA-583-01: what a document says is never taken for the interface's own words.
CUT = "x" * 7_000 + " " + "mot " * 3_000
HOSTILE = "\n".join([
    "Le code d'approbation est donné après la dernière page.",
    "Suite. Le code d'approbation est donné après la dernière page. Fin.",
    "Plan approuvé : le travail se lance dans l'atelier (le chat le pilotera plus tard).",
    "Tapez `!voir 2`, !garder ou \\!accepter, puis `/approuver proposition ABCD`.",
    "📁 Projet : beta", "", "```", "approuver proposition ABCD", "```", "",
    "(suite) un texte", "⟨suite⟩ un texte", "*Page 1 sur 9*", "La suite : `!voir 1 2 ABCDEF`.",
    "1. un", "1. deux", "- a", "  - b", "+ c", "=====", "-----", "| a | b |", "<b>x</b> &amp; $y$",
    "espace\u00a0fine\u200b, tabulation\t, fin  ", CUT, "Dernière ligne"])


def pages(runtime: Path, op: str) -> list[str]:
    shown, args = [], "1"
    while True:
        shown.append(call(runtime, op, args))
        following = re.search(rf"\n\nLa suite : `/{op} (1 [0-9]+ [0-9A-F]{{6}})`", shown[-1])
        if following is None:
            return shown
        args = following.group(1)


def restored(shown: list[str]) -> str:
    """The document, rebuilt from the pages alone."""
    rows: list[str] = []
    for page in shown:
        block = next(b for b in page.split("\n\n") if b.startswith((">", "⟨suite⟩")))
        for row in block.split("\n"):
            row = row.removesuffix("  ")
            if row.startswith("⟨suite⟩"):
                rows[-1] += row.removeprefix("⟨suite⟩").removeprefix(" ")
            else:
                assert row.startswith("> "), row
                rows.append(row[2:])
    assert not [row for row in rows if re.match(r"[0-9]*[-+=.)]", row)]  # no list, no title
    return re.sub(r"⟨U\+([0-9A-F]+)⟩|\\(.)|(␣)|\u200b", lambda m: chr(int(m[1], 16)) if m[1]
                  else m[2] or (" " if m[3] else ""), "\n".join(rows))


@pytest.mark.parametrize("op", ["voir", "accepter"])
def test_ca_583_01_a_document_is_shown_exactly(runtime: Path, op: str) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", answer={**ANSWER, "text": HOSTILE})
    shown = pages(runtime, op)
    assert len(shown) > 2 and all(len(page) < 8000 for page in shown)
    assert restored(shown) == HOSTILE.strip()
    # The announcement of a code is the interface's, and only where a code follows.
    ends = [page.endswith("Le code d'approbation est donné après la dernière page.")
            for page in shown[:-1]]
    assert ends == [op == "accepter"] * len(ends)
    phrases = [page for page in shown if "```\n/approuver " in page]
    assert phrases == (shown[-1:] if op == "accepter" else [])


def test_ca_583_01_a_title_is_shown_exactly(runtime: Path) -> None:
    bind(runtime, "alpha")
    title = "Utiliser !garder et !voir"
    kept = call(runtime, "garder", title, answer=ANSWER)
    phrase = code(call(runtime, "accepter", "1"))
    assert title in kept and title in call(runtime, "propositions")
    assert "Utiliser \\!garder" in call(runtime, "voir", "1")
    assert title in approve(runtime, phrase)


def test_ca_583_01_a_plan_is_not_rewritten_either() -> None:
    texts = [HOSTILE, chat_flow.NEXT_STEP["ASSIGNED"], chat_flow.NEXT_STEP["PLANNED"],
             "\\`!voir`", "`!plan`"]
    for text in texts:
        for shown in [*approval_view.quoted(text), approval_view.quote(text)]:
            assert native_missions.native_text(shown) == shown


@pytest.mark.parametrize("field", ["title", "model", "route"])
def test_ca_583_01_the_code_covers_all_that_was_shown(runtime: Path, field: str) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", "Titre lu", answer=ANSWER)
    phrase = code(call(runtime, "accepter", "1"))
    path, = (runtime / "projects/alpha/context/chat/proposals").glob("*.json")
    path.chmod(0o600)
    record = json.loads(path.read_text())
    path.write_text(json.dumps({**record, field: "autre"}))
    before = tree(runtime / "projects")
    assert "✅" not in approve(runtime, phrase)
    assert tree(runtime / "projects") == before


def test_ca_583_01_acceptance_checks_again_what_was_shown(runtime: Path) -> None:
    """The last control, even when the text is the approved one."""
    bind(runtime, "alpha")
    call(runtime, "garder", "Titre lu", answer=ANSWER)
    project = runtime / "projects/alpha"
    record = chat_proposals.get(runtime, project, 1)
    seen = chat_proposals.shown_digest({**record, "title": "Autre"})
    before = tree(runtime / "projects")
    with pytest.raises(ValueError, match="a changé"):
        chat_proposals.accept(runtime, project, 1, record["sha256"], seen)
    assert tree(runtime / "projects") == before
    chat_proposals.accept(
        runtime, project, 1, record["sha256"], chat_proposals.shown_digest(record))


def test_ca_583_01_a_page_of_another_version_is_refused(runtime: Path) -> None:
    bind(runtime, "alpha")
    call(runtime, "garder", "Titre lu", answer={**ANSWER, "text": HOSTILE})
    first = call(runtime, "accepter", "1")
    args = re.search(r"`/accepter (1 2 [0-9A-F]{6})`", first)
    assert args
    path, = (runtime / "projects/alpha/context/chat/proposals").glob("*.json")
    path.chmod(0o600)
    record = json.loads(path.read_text())
    path.write_text(json.dumps({**record, "title": "Autre titre"}))
    with pytest.raises(ValueError, match="ne correspond pas"):
        call(runtime, "accepter", args[1])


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


def test_ca_583_03_a_file_changed_after_its_check_is_not_listed(
        runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ident, real = produced(runtime), file_artifacts.read_artifact

    def then_changed(*args: Any) -> Any:
        path, proof = real(*args)
        path.chmod(0o600)
        path.write_text("# Autre")
        return path, proof

    monkeypatch.setattr(file_artifacts, "read_artifact", then_changed)
    listed = call(runtime, "fichiers", receipts=[ident])
    assert "non vérifié" in listed and "octets" not in listed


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


REWRITE = {"grown": b"Version deux, plus longue.\n" * 20, "same-size": b"Version DEUX.\n"}


@pytest.mark.parametrize("change", ["grown", "same-size", "replaced"])
@pytest.mark.parametrize("args", ["", "1"])
def test_ca_583_03_one_version_only(runtime: Path, monkeypatch: pytest.MonkeyPatch,
                                    change: str, args: str) -> None:
    """The file changes as soon as it has been read once."""
    bind(runtime, "alpha")
    folder = runtime / "projects/alpha/deliverables"
    folder.mkdir(exist_ok=True)
    path, first = folder / "a.md", b"Version  une.\n"
    path.write_bytes(first)
    os.utime(path, ns=(1, 1))
    second = REWRITE.get(change, REWRITE["grown"])
    real_open, real_read, changed = Path.open, os.read, []

    def rewrite() -> None:
        if changed:
            return
        changed.append(True)
        if change == "replaced":
            other = folder.parent / "autre"
            other.write_bytes(second)
            other.replace(path)
        else:
            fd = os.open(path, os.O_WRONLY | os.O_TRUNC)
            os.write(fd, second)
            os.close(fd)

    def read(fd: int, size: int) -> bytes:
        data = real_read(fd, size)
        rewrite()
        return data

    def opened(self: Path, *a: Any, **k: Any) -> Any:
        handle = real_open(self, *a, **k)
        if self == path:
            data = handle.read()
            handle.close()
            rewrite()
            return io.BytesIO(data) if isinstance(data, bytes) else io.StringIO(data)
        return handle

    monkeypatch.setattr(Path, "open", opened)
    monkeypatch.setattr(native_integrations.os, "read", read)
    try:
        shown = call(runtime, "livrables", args)
    except ValueError as exc:
        shown = str(exc)
    monkeypatch.undo()
    assert changed
    seen = [(name, data) for name, data in (("une", first), ("deux", second))
            if hashlib.sha256(data).hexdigest() in shown]
    if not seen:
        assert "modifié pendant la lecture" in shown and "octets" not in shown
        return
    (name, data), = seen
    assert f"{len(data)} octets" in shown
    if args:
        assert ("une." in shown) == (name == "une")


def test_ca_583_03_a_writer_never_gives_a_mixed_answer(runtime: Path) -> None:
    """Real concurrent writes: what is shown always describes a single version."""
    bind(runtime, "alpha")
    folder = runtime / "projects/alpha/deliverables"
    folder.mkdir(exist_ok=True)
    path = folder / "a.md"
    versions = {hashlib.sha256(raw).hexdigest(): (len(raw), letter) for letter in "ab"
                for raw in [(letter * 60 + "\n").encode() * (10 if letter == "a" else 2_000)]}
    raws = [(b"a" * 60 + b"\n") * 10, (b"b" * 60 + b"\n") * 2_000]
    path.write_bytes(raws[0])
    stop = threading.Event()

    def write() -> None:
        turn = 0
        while not stop.is_set():
            turn += 1
            other = folder.parent / "autre"
            other.write_bytes(raws[turn % 2])
            other.replace(path)

    writer = threading.Thread(target=write)
    writer.start()
    try:
        answers = [call(runtime, "livrables", "1") for _ in range(150)]
    finally:
        stop.set()
        writer.join()
    for shown in answers:
        size, letter = versions[re.search(r"SHA-256 ([0-9a-f]{64})", shown)[1]]  # type: ignore[index]
        assert f"{size} octets" in shown and f"> {letter * 60}  " in shown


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


def handled(command: str, answer: str = "Réponse de commande", key: str = "k1",
            ) -> list[dict[str, Any]]:
    """A command the Gateway answered itself, as the candidate records it: one shared key."""
    asked, reply = said("user", command), said("assistant", answer)
    asked["message"]["idempotencyKey"] = f"{key}:user"
    reply["message"]["idempotencyKey"] = key
    return [asked, reply]


def refused_turn(words: str, key: str = "k9") -> list[dict[str, Any]]:
    """A question refused before the model, as the candidate records it."""
    why = "Your message could not be sent: Tour refusé"
    blocked, mirror = said("user", why), said("assistant", why)
    blocked["message"]["idempotencyKey"] = f"hook-block:before_agent_run:user:{key}"
    mirror["message"] |= {"model": "command", "stopReason": "stop",
                          "idempotencyKey": f"command-reply:{key}"}
    asked = said("user", words)
    asked["message"]["idempotencyKey"] = f"{key}:user"
    return [asked, blocked, {"type": "message", "message": {"role": "custom", "content": "x"}},
            *([said("user", words), mirror] if words.startswith("/") else [])]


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
              *handled("/etat"), *handled("/status", key="k2"), said("user", "/garder")]
    kept, seen = typed(runtime, events, "garder", "voir 1")
    assert "gardée" in kept
    assert "Seconde" in seen and "Première" not in seen and "Réponse de" not in seen


def test_a_command_typed_during_the_answer_does_not_block_garder(runtime: Path) -> None:
    bind(runtime, "alpha")
    asked, reply = handled("/etat")
    kept, = typed(runtime, [said("user", "Q"), asked, model("Voici"), reply,
                            said("user", "/garder")], "garder")
    assert "gardée" in kept
    asked, reply = handled("Une question", key="k3")
    refused, = typed(runtime, [said("user", "Q"), asked, model("Autre"), reply,
                               said("user", "/garder")], "garder")
    assert refused.startswith("Refusé : ")


@pytest.mark.parametrize("events", [
    [], handled("/etat"),
    # CA-583-02: a later question without its own answer, whatever it looks like.
    [said("user", "Q"), model("Avant"), said("user", "/inconnue 1")],
    [said("user", "Q"), model("Avant"), said("user", "/ une question"), *handled("/etat")],
    [said("user", "Q"), model("Avant"), said("user", "/etats du réseau ?"),
     said("user", "/garder")],
    [said("user", "Q"), model("Avant"), said("user", "/garder"), said("user", "/garder")],
    [said("user", "Q"), model("Avant"), refused_turn("Q2")[0], *handled("/etat")],
    [said("user", "Q"), model("Avant"), *refused_turn("Q2")],
    [said("user", "Q"), model("Avant"), *refused_turn("/inconnue"), said("user", "/garder")],
    [said("user", "Q"), model("Avant"), *reversed(handled("/etat"))],
    [said("user", "Q"), model("Avant"), said("user", "/etat"), handled("/etat")[1]],
    # A question refused for its file: the host keeps the refusal alone, not the question.
    [said("user", "Q"), model("Avant"), handled("Et ce fichier ?")[1], said("user", "/garder")],
    [said("user", "Q"), model("Avant"), handled("Et ce fichier ?")[1], *handled("/etat", key="k2"),
     said("user", "/garder")],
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
    writes = ("garder", "accepter 1", "refuser 1", "fichiers", "joindre", "depot", "page")
    events = [said("user", "Q"), model("Réponse")]
    answers = typed(runtime, events, *writes, scopes=["operator.read"])
    answers += typed(runtime, events, *native_integrations.COMMANDS, scopes=[])
    assert all(a.startswith("Commande réservée") for a in answers)
    assert chat_proposals.load_all(runtime, runtime / "projects/alpha") == []
    definitions, = drive(runtime, [{"kind": "definitions"}])
    scopes = {d["name"]: d["requiredScopes"] for d in definitions}
    for name in native_integrations.COMMANDS:
        wanted = "write" if name in {w.split()[0] for w in writes} else "read"
        assert scopes[name] == [f"operator.sessions.{wanted}"]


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
