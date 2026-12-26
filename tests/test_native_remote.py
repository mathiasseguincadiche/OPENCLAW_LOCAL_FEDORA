"""G05-T5d: GitHub and Notion from a native conversation (U09, T-19).

Everything runs against a synthetic GitHub and Notion on loopback, with invented tokens.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_chat_projects import Runner, ask
from test_chat_projects import chat as chat
from test_daily_worker import planned as planned
from test_native_integrations import call
from test_session_projects import CANARY, ROOT, bind, runtime, session, tree

from clawfedora import (
    chat_approvals,
    chat_projects,
    github_pr,
    native_integrations,
    native_missions,
    native_remote,
    notion_write,
    remote_tokens,
    session_projects,
    source_connectors,
)
from clawfedora.chat_gateway import MODEL_IDS
from clawfedora.project_common import read_json, write_json
from clawfedora.project_roadmap import change, initialize
from clawfedora.project_worker import worker_lock

__all__ = ["runtime"]
_SPEC = importlib.util.spec_from_file_location(
    "fake_remotes", ROOT / "scripts/validation/fake_remotes.py")
assert _SPEC and _SPEC.loader
fake = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(fake)
REPO, SHA, PAGE, BLOCK = fake.REPO, fake.HEAD, fake.PAGE, fake.BLOCK
LINK = f"https://www.notion.so/espace/Page-synth-{PAGE}?pvs=4#{BLOCK}"
DRAFT = f"livrables {REPO} {SHA} atelier/essai-synth deliverables/lot"
WORK = f"travail {REPO} {SHA} atelier/jalon-synth step-04 infra/main.tf,infra/new.tf"
EDIT = f"modifier {LINK}\nTexte corrigé"


@pytest.fixture
def remote(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    server = fake.FakeRemotes()
    monkeypatch.setattr(github_pr, "API", server.url)
    monkeypatch.setattr(notion_write, "API", server.url)
    monkeypatch.setattr(source_connectors, "GITHUB_HOST", server.url)
    monkeypatch.setattr(source_connectors, "NOTION_HOST", server.url)
    for name in set(remote_tokens.KINDS.values()):
        monkeypatch.delenv(name, raising=False)
    yield server
    server.close()


@pytest.fixture
def ready(runtime: Path, remote: Any) -> Path:
    for kind, value in fake.TOKENS.items():
        remote_tokens.store(runtime, kind, value)
    bind(runtime, "alpha")
    return runtime


def status(runtime: Path, value: str, project: str = "alpha") -> Path:
    path = runtime / "projects" / project / "project.json"
    write_json(path, {**read_json(path), "status": value})
    return path.parent


def delivered(runtime: Path) -> Path:
    project = status(runtime, "COMPLETE")
    stage = project / "deliverables/lot"
    stage.mkdir(parents=True, exist_ok=True)
    (stage / "NOTE.md").write_text("# Note\n\nTexte *relu*.\n")
    return stage


def code(answer: str, action: str) -> str:
    found = re.search(rf"\n/approuver {action} ([A-Z0-9]{{4}})\n", answer)
    assert found, answer
    return found.group(1)


def run(runtime: Path, action: str, value: str) -> str:
    """What the detached process does with an approved code."""
    return native_remote.perform(ROOT, runtime, runtime / "projects/alpha", action, value)


def receipts(runtime: Path) -> list[dict[str, Any]]:
    return native_remote._receipts(runtime / "projects/alpha")


# ------------------------------------------------------------- nothing before the code

@pytest.mark.parametrize(("op", "args", "state", "action"), [
    ("depot", f"lire {REPO} {SHA}", "INTAKE_READY", "lecture"),
    ("depot", DRAFT, "COMPLETE", "publication"),
    ("page", f"lire https://www.notion.so/Page-{PAGE}", "INTAKE_READY", "lecture"),
    ("page", EDIT, "INTAKE_READY", "lecture")])
def test_preparing_requests_nothing_and_opens_no_token(
        ready: Path, remote: Any, monkeypatch: pytest.MonkeyPatch, op: str, args: str,
        state: str, action: str) -> None:
    delivered(ready)
    status(ready, state)
    opened: list[str] = []
    monkeypatch.setattr(remote_tokens, "_read", lambda _r, kind: opened.append(kind))
    before = tree(ready / "projects")
    answer = call(ready, op, args)
    code(answer, action)
    assert remote.calls == [] and opened == [] and tree(ready / "projects") == before
    assert not any(value in answer for value in fake.TOKENS.values())


@pytest.mark.parametrize("op", native_remote.COMMANDS)
def test_an_unbound_conversation_prepares_nothing(ready: Path, op: str) -> None:
    with pytest.raises(ValueError, match="aucun projet"):
        call(ready, op, name="libre")


def test_a_project_not_delivered_is_not_published(ready: Path) -> None:
    delivered(ready)
    status(ready, "REVIEW")
    with pytest.raises(ValueError, match="non terminé"):
        call(ready, "depot", DRAFT)


def test_no_code_without_the_token_file(ready: Path) -> None:
    delivered(ready)
    (ready / remote_tokens.FOLDER / "github-ecriture").unlink()
    answer = call(ready, "depot", DRAFT)
    assert "Aucun code" in answer and "/approuver" not in answer
    assert "github-ecriture absent" in call(ready, "depot")


def test_openclaw_skills_do_not_take_the_commands() -> None:
    """Measured on the candidate: its own ``github`` and ``notion`` skills answer first."""
    assert not {"github", "notion"} & {*native_integrations.COMMANDS, *native_missions.COMMANDS}


# ---------------------------------------------------------------- draft pull requests

def test_a_draft_is_created_once_with_what_was_shown(ready: Path, remote: Any) -> None:
    delivered(ready)
    answer = call(ready, "depot", DRAFT)
    for shown in (REPO, SHA, "atelier/essai-synth", "NOTE.md", "Texte \\*relu\\*.",
                  "Aucune réussite Fedora", "Rien n'est encore envoyé"):
        assert shown in answer
    value = code(answer, "publication")
    assert run(ready, "publication", value) == f"https://github.com/{REPO}/pull/1"
    assert remote.branches == ["atelier/essai-synth"] and remote.pulls[0]["draft"] is True
    assert list(remote.blobs.values()) == ["# Note\n\nTexte *relu*.\n"]
    assert {c["token"] for c in remote.calls} == {"github-ecriture"}
    assert [r["state"] for r in receipts(ready)] == ["DONE"]
    assert "pull/1" in call(ready, "depot")
    seen = len(remote.calls)
    with pytest.raises(ValueError, match="Code inconnu"):
        run(ready, "publication", value)
    assert len(remote.calls) == seen


def test_a_changed_deliverable_is_never_sent(ready: Path, remote: Any) -> None:
    stage = delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")
    (stage / "NOTE.md").write_text("# Autre\n")
    with pytest.raises(ValueError, match="changé"):
        run(ready, "publication", value)
    assert remote.calls == [] and receipts(ready) == []


def test_a_moved_main_branch_writes_nothing(ready: Path, remote: Any) -> None:
    delivered(ready)
    remote.head = "f" * 40
    value = code(call(ready, "depot", DRAFT), "publication")
    with pytest.raises(ValueError, match="nouveau SHA requis.*contrôlez GitHub"):
        run(ready, "publication", value)
    assert remote.writes() == []
    assert receipts(ready)[0]["state"] == "STOPPED"
    assert "contrôlez d'abord à distance" in call(ready, "depot", DRAFT)


def test_the_receipt_exists_before_the_first_request(ready: Path, remote: Any) -> None:
    delivered(ready)
    seen: list[str] = []
    remote.on_request = lambda *_: seen.append(receipts(ready)[0]["state"])
    run(ready, "publication", code(call(ready, "depot", DRAFT), "publication"))
    assert set(seen) == {"ATTEMPTED"}


def test_an_unfinished_attempt_is_told(ready: Path) -> None:
    delivered(ready)
    folder = ready / "projects/alpha" / native_remote.RECEIPTS
    folder.mkdir(parents=True)
    write_json(folder / "1.json", {
        "target": f"github-livrables {REPO} {SHA} atelier/essai-synth", "state": "ATTEMPTED",
        "title": "PR brouillon des livrables", "at": "2026-12-26T10:00:00"})
    assert "fin inconnue" in call(ready, "depot")
    assert "n'a pas abouti" in call(ready, "depot", DRAFT)


def test_a_failure_shows_no_token_and_is_not_retried(ready: Path, remote: Any) -> None:
    delivered(ready)
    remote.fail = {"POST *"}
    value = code(call(ready, "depot", DRAFT), "publication")
    with pytest.raises(ValueError, match="HTTP 500.*Rien n'est relancé") as refused:
        run(ready, "publication", value)
    assert len(remote.writes()) == 1 and remote.pulls == []
    kept = "".join(p.read_text(errors="ignore") for p in ready.rglob("*") if p.is_file()
                   and "remote-tokens" not in p.parts)
    assert not any(v in kept + str(refused.value) for v in fake.TOKENS.values())


def test_a_token_quoted_by_an_error_is_removed(
        ready: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")

    def leak(*_a: Any, **_k: Any) -> str:
        raise RuntimeError("Bearer " + remote_tokens.current("GITHUB_TOKEN"))

    monkeypatch.setattr(native_remote, "_send", leak)
    with pytest.raises(ValueError, match=r"Bearer \[jeton\]"):
        run(ready, "publication", value)
    assert "jeton-synthetique" not in json.dumps(receipts(ready))


def active(runtime: Path) -> Path:
    """A project in progress, with its GitHub copy and a proposal for one milestone."""
    source_connectors.import_snapshot(ROOT, runtime, "alpha", github=REPO, commit=SHA)
    project = runtime / "projects/alpha"
    initialize(project, {"milestones": [
        {"id": "step-04", "title": "Terraform", "depends_on": []}]}, apply=True)
    change(project, "step-04", "IN_PROGRESS", "Je prépare Terraform", apply=True)
    status(runtime, "IN_PROGRESS")
    stage = project / "work/github-pr/step-04/infra"
    stage.mkdir(parents=True)
    (stage / "main.tf").write_text('terraform { required_version = ">= 1.12" }\n')
    (stage / "new.tf").write_text("# nouveau\n" * 300)
    return stage


def pages(runtime: Path, op: str, args: str) -> list[str]:
    out, asked = [call(runtime, op, args)], args
    while more := re.search(r"La suite : `/\w+ (.+?)`", out[-1]):
        asked = more.group(1)
        out.append(call(runtime, op, asked))
    return out


def test_a_milestone_draft_shows_the_whole_difference(ready: Path, remote: Any) -> None:
    (active(ready) / "new.tf").write_text("".join(f"# ligne {n}\n" for n in range(900)))
    remote.calls.clear()
    shown = pages(ready, "depot", WORK)
    assert len(shown) > 1 and all("/approuver" not in page for page in shown[:-1])
    text = "\n".join(shown)
    assert '**−** terraform { required\\_version = "\\>= 1.10" }' in text
    assert '**+** terraform { required\\_version = "\\>= 1.12" }' in text
    assert all(f"ligne {n}  " in text for n in range(900))  # nothing is cut
    assert run(ready, "publication", code(shown[-1], "publication")).endswith("/pull/1")
    assert remote.branches == ["atelier/jalon-synth"]
    assert {c["token"] for c in remote.calls} == {"github-ecriture"}


def test_too_long_to_read_is_refused(ready: Path) -> None:
    (delivered(ready) / "NOTE.md").write_text("mot " * 30_000)
    with pytest.raises(ValueError, match="trop long pour être relu"):
        call(ready, "depot", DRAFT)


def test_private_notion_notes_are_recalled(ready: Path) -> None:
    write_json(delivered(ready).parents[1] / "context/connected_sources.json",
               {"local_only": True})
    assert "notes Notion personnelles" in call(ready, "depot", DRAFT)


def test_line_endings_are_visible() -> None:
    assert native_remote._compared("a\n", "a\r\n")[1:3] == ["> **−** a  ", "> **+** a⟨U+000D⟩  "]
    assert native_remote._compared("a", "a\n")[1:] == ["> · a  ", "> **+**   "]


# -------------------------------------------------------------------------- reading

def test_a_repository_is_read_after_the_code(ready: Path, remote: Any) -> None:
    value = code(call(ready, "depot", f"lire {REPO} {SHA}"), "lecture")
    assert run(ready, "lecture", value).startswith("2 fichier(s)")
    assert remote.writes() == [] and {c["token"] for c in remote.calls} == {"github-lecture"}
    copied = ready / f"projects/alpha/intake/GitHub-exemple-synth-depot-synth-{SHA[:12]}"
    assert (copied / "infra/main.tf").read_text() == fake.FILES["infra/main.tf"]


def test_a_public_repository_needs_no_token(ready: Path, remote: Any) -> None:
    (ready / remote_tokens.FOLDER / "github-lecture").unlink()
    run(ready, "lecture", code(call(ready, "depot", f"lire {REPO} {SHA}"), "lecture"))
    assert {c["token"] for c in remote.calls} == {""}  # never another token instead


def test_a_notion_page_is_read_for_this_pc_only(ready: Path, remote: Any) -> None:
    value = code(call(ready, "page", f"lire {PAGE}"), "lecture")
    assert run(ready, "lecture", value).startswith("1 fichier(s)")
    assert remote.writes() == [] and {c["token"] for c in remote.calls} == {"notion-lecture"}
    assert source_connectors._local_only(ready / "projects/alpha")
    status(ready, "ANALYZED")
    with pytest.raises(ValueError, match="figées"):
        call(ready, "page", f"lire {PAGE}")


# ----------------------------------------------------------------- one Notion block

def prepared(runtime: Path) -> str:
    run(runtime, "lecture", code(call(runtime, "page", EDIT), "lecture"))
    return call(runtime, "page", "relire")


def test_a_block_is_compared_then_written_once(ready: Path, remote: Any) -> None:
    answer = prepared(ready)
    assert {c["token"] for c in remote.calls} == {"notion-lecture"} and not remote.writes()
    assert "> Texte initial  " in answer and "> Texte corrigé  " in answer
    value = code(answer, "publication")
    assert "relu à l'identique" in run(ready, "publication", value)
    assert remote.blocks == {BLOCK: "Texte corrigé", fake.OTHER: "Autre bloc"}
    assert [(c["method"], c["token"]) for c in remote.writes()] == [("PATCH", "notion-ecriture")]
    with pytest.raises(ValueError, match="déjà été tentée"):
        call(ready, "page", "relire")


def test_a_block_changed_on_notion_is_not_overwritten(ready: Path, remote: Any) -> None:
    value = code(prepared(ready), "publication")
    remote.blocks[BLOCK], remote.edited = "Écrit par quelqu'un", 5
    with pytest.raises(ValueError, match="modifié depuis l'aperçu"):
        run(ready, "publication", value)
    assert remote.writes() == [] and remote.blocks[BLOCK] == "Écrit par quelqu'un"


@pytest.mark.parametrize("name", ["old", "new", "manifest", "page", "file"])
def test_an_altered_comparison_gives_no_code(ready: Path, name: str) -> None:
    value = code(prepared(ready), "publication")
    path = ready / "state/native-remote/alpha.json"
    write_json(path, {**read_json(path), name: "9" * 32})
    with pytest.raises(ValueError):
        run(ready, "publication", value)
    if name != "old":  # the engine keeps no copy of the old text; the code covers it
        with pytest.raises((ValueError, OSError)):
            call(ready, "page", "relire")


def test_the_comparison_belongs_to_one_project(ready: Path) -> None:
    prepared(ready)
    bind(ready, "beta", name="s2")
    with pytest.raises(ValueError, match="aucune modification"):
        call(ready, "page", "relire", name="s2")
    path = ready / "projects/alpha/project.json"
    write_json(path, {**read_json(path), "created_at": "2027-01-01T00:00:00+00:00"})
    with pytest.raises(ValueError, match="aucune modification"):
        native_remote._waiting(ready, ready / "projects/alpha")


@pytest.mark.parametrize("args", [
    f"modifier https://www.notion.so/x?p={PAGE}#{BLOCK}\nT",
    f"modifier https://www.notion.so/Page-{PAGE}?p={'4' * 32}#{BLOCK}\nT",
    f"modifier https://www.notion.so/Page-{PAGE}\nT", f"modifier https://exemple.test/{PAGE}\nT",
    f"modifier {LINK}", f"modifier {LINK}\n" + "x" * 2000, f"modifier {LINK}\n" + "\u200b" * 1900,
    f"lire {LINK}", "lire", "relire x", "supprimer x", f"lire {PAGE}\nT"])
def test_an_unclear_notion_request_is_refused(ready: Path, args: str) -> None:
    with pytest.raises(ValueError):
        call(ready, "page", args)
    assert chat_approvals.pending_for(ready, "alpha") == []


@pytest.mark.parametrize("args", [
    f"livrables {REPO} {SHA} main deliverables/lot", f"livrables {REPO} main atelier/x-y-z lot",
    f"livrables {REPO} {SHA} atelier/essai-synth ../beta", f"lire {REPO}", f"lire {REPO} main",
    f"livrables {REPO} {SHA} atelier/essai-synth deliverables/../intake", "fusionner 1",
    f"lire ../{REPO} {SHA}"])
def test_an_unclear_github_request_is_refused(ready: Path, args: str) -> None:
    delivered(ready)
    status(ready, "INTAKE_READY" if args.startswith("lire") else "COMPLETE")
    with pytest.raises(ValueError):
        call(ready, "depot", args)
    assert chat_approvals.pending_for(ready, "alpha") == []


# ------------------------------------------------------------------ the typed code

def approve(runtime: Path, words: str, **where: Any) -> str:
    return str(native_missions.handle(
        runtime, ROOT, session(**where, op="approuver", args=words))["text"])


def test_the_code_starts_the_detached_process_only(
        ready: Path, remote: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[tuple[str, str, str]] = []
    monkeypatch.setattr(native_missions, "_start", lambda _r, project, _c, job, **extra:
                        started.append((project.name, job, extra["code"])) or "C'est lancé")
    delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")
    bind(ready, "beta", name="s2")
    with pytest.raises(ValueError, match="inconnu"):
        approve(ready, f"publication {value}", name="s2")
    for words in (f"lecture {value}", "publication ZZZZ"):
        with pytest.raises(ValueError, match="inconnu"):
            approve(ready, words)
    assert started == [] and remote.calls == []
    assert "lancé" in approve(ready, f"publication {value}")
    assert started == [("alpha", "remote-write", value)] and remote.calls == []


def test_a_busy_workshop_does_not_spend_the_code(ready: Path, remote: Any) -> None:
    delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")
    with worker_lock(ready), pytest.raises(ValueError, match="worker"):
        run(ready, "publication", value)
    assert remote.calls == [] and run(ready, "publication", value)


def test_the_job_reports_its_end(ready: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")
    project = ready / "projects/alpha"
    created = read_json(project / "project.json")["created_at"]

    class Inline:  # the same order, without another process
        def __init__(self, *_a: Any, pass_fds: tuple[int], **_k: Any) -> None:
            self.fd, self.stdin, self.raw = os.dup(pass_fds[0]), self, b""

        def write(self, raw: bytes) -> None:
            self.raw = raw

        def close(self) -> None:
            native_missions.work(ready, ROOT, {**json.loads(self.raw), "fd": self.fd})
            os.close(self.fd)

    monkeypatch.setattr(native_missions.subprocess, "Popen", Inline)
    native_missions._start(ready, project, created, "remote-write", code=value)
    assert "publication, terminé. https://github.com/" in native_missions.job_line(ready, project)


def test_the_atelier_refuses_these_codes_without_spending_them(
        chat: tuple[Any, Runner, Path, Path]) -> None:
    server, runner, runtime, project = chat
    head = f"{chat_projects.PROJECT_MARKER}{project.name}"
    for action in native_remote.JOBS:
        value = chat_approvals.issue(runtime, project.name, action, "x", "0" * 64, "x").code
        status, reply = ask(server, MODEL_IDS[0], ("user", f"!projet {project.name}"),
                            ("assistant", head), ("user", f"approuver {action} {value}"))
        assert status == 200 and "conversation OpenClaw" in reply
        assert value in [p.code for p in chat_approvals.pending_for(runtime, project.name)]
    assert runner.calls == []  # and no model ever sees the phrase


# -------------------------------------------------------------------------- tokens

def test_a_token_is_held_for_one_operation_and_never_exported(
        ready: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOTION_WRITE_TOKEN", "operator-environment")
    with remote_tokens.holding(ready, ("github-ecriture",)):
        assert remote_tokens.current("GITHUB_TOKEN") == fake.TOKENS["github-ecriture"]
        assert remote_tokens.current("NOTION_WRITE_TOKEN") == ""  # not this operation's
        assert "GITHUB_TOKEN" not in os.environ
    assert remote_tokens.current("GITHUB_TOKEN") == ""
    assert remote_tokens.current("NOTION_WRITE_TOKEN") == "operator-environment"


def _loose(path: Path) -> None:
    path.chmod(0o640)


def _linked(path: Path) -> None:
    path.rename(path.with_name("ailleurs"))
    path.symlink_to("ailleurs")


def _hard(path: Path) -> None:
    os.link(path, path.with_name("double"))


def _pipe(path: Path) -> None:
    path.unlink()
    os.mkfifo(path, 0o600)


def _open_folder(path: Path) -> None:
    path.parent.chmod(0o750)


def _broken(path: Path) -> None:
    path.write_text(fake.TOKENS["github-ecriture"] + "\nX: y\n")


@pytest.mark.parametrize("spoil", [_loose, _linked, _hard, _pipe, _open_folder, _broken])
def test_an_unsafe_token_file_is_refused(ready: Path, spoil: Any) -> None:
    path = ready / remote_tokens.FOLDER / "github-ecriture"
    spoil(path)
    with pytest.raises(ValueError), remote_tokens.holding(ready, ("github-ecriture",)):
        pytest.fail("held")
    if spoil is not _broken:  # the status never opens the file
        assert remote_tokens.state(ready, "github-ecriture").startswith("refusé")


def test_the_terminal_stores_a_typed_token_without_showing_it(
        runtime: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPENCLAW_LOCAL_FEDORA_ROOT", str(runtime))
    monkeypatch.setattr(remote_tokens.getpass, "getpass",
                        lambda _prompt: fake.TOKENS["notion-lecture"])
    monkeypatch.setattr(remote_tokens.sys.stdin, "isatty", lambda: False, raising=False)
    assert remote_tokens.main(["set", "notion-lecture"]) == 2  # never from a pipe
    monkeypatch.setattr(remote_tokens.sys.stdin, "isatty", lambda: True, raising=False)
    assert remote_tokens.main(["set", "notion-lecture"]) == 0
    path = runtime / remote_tokens.FOLDER / "notion-lecture"
    assert path.stat().st_mode & 0o777 == 0o600 and path.parent.stat().st_mode & 0o777 == 0o700
    assert "notion-lecture: présent" in capsys.readouterr().out
    assert remote_tokens.main(["remove", "notion-lecture"]) == 0 and not path.exists()
    out = capsys.readouterr()
    assert fake.TOKENS["notion-lecture"] not in out.out + out.err


def test_the_model_tools_know_nothing_of_it(ready: Path) -> None:
    text = json.dumps([session_projects.tool(ready, ROOT, session(params=params)) for params in (
        {"operation": "files"}, {"operation": "state"},
        {"operation": "search", "query": "canari"})], ensure_ascii=False)
    assert CANARY["alpha"] in text and "remote-tokens" not in text
    source = (ROOT / "src/clawfedora/agent_tools.py").read_text()
    assert "remote_tokens" not in source and "native_remote" not in source


# ------------------------------------------------------------- self-audit of the pull request

def test_what_is_shown_does_not_promise_more_than_the_local_copy(ready: Path) -> None:
    """The local copy skips some files of the repository: absent there is not new."""
    active(ready)
    answer = call(ready, "depot", WORK)
    assert "Nouveau fichier" not in answer
    assert "Absent de la copie du projet" in answer and "remplacé" in answer
    for shown in ("Base : main", "droit d'exécution", "dépôt est public"):
        assert shown in answer


@pytest.mark.parametrize("value", ["ntn_" + "a1B2" * 12, "secret_" + "a1B2" * 11,
                                   "ghs_" + "a1B2" * 9, "ghr_" + "a1B2" * 9])
def test_every_kind_of_token_is_refused_in_a_publication(ready: Path, value: str) -> None:
    (delivered(ready) / "NOTE.md").write_text(f"jeton : {value}\n")
    with pytest.raises(ValueError, match="sensible"):
        call(ready, "depot", DRAFT)


def test_an_unsafe_optional_token_is_told_before_the_code(ready: Path) -> None:
    (ready / remote_tokens.FOLDER / "github-lecture").chmod(0o644)
    answer = call(ready, "depot", f"lire {REPO} {SHA}")
    assert "Aucun code" in answer and "github-lecture" in answer


def test_a_failed_reading_asks_for_no_remote_check(ready: Path, remote: Any) -> None:
    remote.fail = {"GET *"}
    ask_for = f"lire {REPO} {SHA}"
    with pytest.raises(ValueError):
        run(ready, "lecture", code(call(ready, "depot", ask_for), "lecture"))
    assert "à distance**" not in call(ready, "depot", ask_for)
    assert "contrôler à distance" not in call(ready, "depot")


def test_a_success_that_cannot_be_recorded_is_not_a_failure_to_redo(
        ready: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    delivered(ready)
    value = code(call(ready, "depot", DRAFT), "publication")

    def full(path: Path, data: dict[str, Any]) -> None:
        if data.get("state") == "DONE":
            raise OSError("No space left on device")
        write_json(path, data)

    monkeypatch.setattr(native_remote, "write_json", full)
    with pytest.raises(ValueError, match="pull/1.*contrôlez GitHub"):
        run(ready, "publication", value)
    assert receipts(ready)[0]["state"] == "ATTEMPTED"
