"""G05-T4b: the Atelier's conversations become a read-only archive (R09, T-14, T-23)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from clawfedora import atelier_chat, atelier_history, lifecycle, ops_cli
from clawfedora.atelier_history import ARCHIVE, SOURCE, SUMS, check, export
from clawfedora.lifecycle import create_backup, restore_backup
from clawfedora.project_worker import worker_lock

REPO = Path(__file__).resolve().parents[1]
SAID = [{"role": "user", "content": "Une question"},
        {"role": "assistant", "content": "Une réponse"}]


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    (root / "state").mkdir(parents=True, mode=0o700)
    (root / ".openclaw-fedora-runtime").write_text("")
    return root


def chat(runtime: Path, **fields: Any) -> dict[str, Any]:
    document = atelier_chat.create(runtime, None, "chef-operations")
    document |= {"messages": SAID, **fields}
    atelier_chat._save(runtime, document)
    return document


def tree(folder: Path) -> dict[str, tuple[str, int]]:
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in folder.iterdir()} if folder.exists() else {}


def shown(runtime: Path, document: dict[str, Any]) -> str:
    return (runtime / ARCHIVE / f"{document['id']}.md").read_text()


def test_an_export_can_run_again_without_any_change(runtime: Path) -> None:
    first, second = chat(runtime), chat(runtime, title="Autre")
    before = tree(runtime / SOURCE)
    done = export(runtime)
    assert (done["verdict"], done["added"], done["deleted"]) == ("ARCHIVED", 2, 0)
    archived = tree(runtime / ARCHIVE)
    assert set(archived) == {SUMS, *(f"{d['id']}{x}" for d in (first, second)
                                     for x in (".json", ".md"))}
    again = export(runtime)
    assert (again["added"], again["extended"], again["unchanged"]) == (0, 0, 2)
    assert tree(runtime / ARCHIVE) == archived  # not even rewritten
    assert tree(runtime / SOURCE) == before
    for document in (first, second):
        name = f"{document['id']}.json"
        assert (runtime / ARCHIVE / name).read_bytes() == (runtime / SOURCE / name).read_bytes()
    assert {p.stat().st_mode & 0o777 for p in (runtime / ARCHIVE).iterdir()} == {0o400}


def test_a_conversation_that_went_on_is_extended(runtime: Path) -> None:
    document = chat(runtime)
    export(runtime)
    document["messages"] = [*SAID, {"role": "user", "content": "Et ensuite ?"}]
    atelier_chat._save(runtime, document)
    assert export(runtime)["extended"] == 1
    assert "Et ensuite ?" in shown(runtime, document)
    assert len(list((runtime / ARCHIVE).glob("*.json"))) == 1


@pytest.mark.parametrize("change", [
    {"messages": SAID[:1]}, {"messages": [{"role": "user", "content": "Autre"}, SAID[1]]},
    {"agent": "ingenieur-devops"}, {"created": 5}, {"project": "alpha"}])
def test_a_longer_or_different_archive_is_never_replaced(
    runtime: Path, change: dict[str, Any],
) -> None:
    """A conversation brought back from an older backup must not shorten the archive."""
    document, other = chat(runtime), chat(runtime)
    export(runtime)
    kept = tree(runtime / ARCHIVE)
    atelier_chat._save(runtime, document | change)
    done = export(runtime)
    assert done["verdict"] == "PARTIAL" and done["unchanged"] == 1
    assert [row["file"] for row in done["refused"]] == [f"{document['id']}.json"]
    assert tree(runtime / ARCHIVE) == kept and other["id"] in str(kept)


def test_what_cannot_be_read_is_named_and_never_ready(runtime: Path, tmp_path: Path) -> None:
    good = chat(runtime)
    folder = runtime / SOURCE
    broken, public, linked = ("a" * 32, "b" * 32, "c" * 32)
    for name, text, mode in ((broken, "{", 0o600), (public, "{}", 0o644)):
        (folder / f"{name}.json").write_text(text)
        (folder / f"{name}.json").chmod(mode)
    (tmp_path / "outside").write_text("{}")
    (folder / f"{linked}.json").symlink_to(tmp_path / "outside")
    (folder / "notes.txt").write_text("x")
    (folder / f"{good['id']}.lock").touch(0o600)
    done = export(runtime)
    assert done["verdict"] == "PARTIAL" and done["added"] == 1
    assert {row["file"] for row in done["refused"]} == {
        "notes.txt", *(f"{name}.json" for name in (broken, public, linked))}
    assert check(runtime)["verdict"] == "NOT_READY"


def test_an_abandoned_request_never_leaves_the_archive(runtime: Path) -> None:
    record = {"intent": atelier_chat.pending_intent("Abandonnée"), "recorded_at": 1,
              "after_messages": 0, "outcome": "ABANDONED_UNCERTAIN"}
    document = chat(runtime, recoveries=[record])
    export(runtime)
    atelier_chat._save(runtime, document | {"recoveries": []})
    assert export(runtime)["verdict"] == "PARTIAL"
    assert "Abandonnée" in shown(runtime, document)


@pytest.mark.parametrize("step", range(3))
def test_an_interrupted_extension_ends_the_next_time(
    runtime: Path, monkeypatch: pytest.MonkeyPatch, step: int,
) -> None:
    document = chat(runtime)
    export(runtime)
    atelier_chat._save(runtime, document | {"messages": [*SAID, SAID[0]]})
    real, calls = os.replace, iter(range(100))

    def stop(source: Any, target: Any) -> None:
        if next(calls) == step:
            raise KeyboardInterrupt
        real(source, target)

    monkeypatch.setattr(atelier_history.os, "replace", stop)
    with pytest.raises(KeyboardInterrupt):
        export(runtime)
    monkeypatch.setattr(atelier_history.os, "replace", real)
    assert export(runtime)["verdict"] == "ARCHIVED"
    assert check(runtime)["problems"] == []


@pytest.mark.parametrize("step", range(5))
def test_an_interrupted_export_ends_the_next_time(
    runtime: Path, monkeypatch: pytest.MonkeyPatch, step: int,
) -> None:
    """Stopped before each write: two conversations, two files each, then the list."""
    ids = {chat(runtime)["id"], chat(runtime)["id"]}
    real, calls = os.replace, iter(range(100))

    def stop(source: Any, target: Any) -> None:
        if next(calls) == step:
            raise KeyboardInterrupt
        real(source, target)

    monkeypatch.setattr(atelier_history.os, "replace", stop)
    with pytest.raises(KeyboardInterrupt):
        export(runtime)
    monkeypatch.setattr(atelier_history.os, "replace", real)
    (runtime / ARCHIVE / f".{'0' * 16}.tmp").touch(0o400)  # as a power cut leaves it
    assert export(runtime)["verdict"] == "ARCHIVED"
    assert {p.stem for p in (runtime / ARCHIVE).glob("*.json")} == ids
    assert not list((runtime / ARCHIVE).glob(".*"))
    assert check(runtime)["problems"] == []


def test_adversarial_text_stays_text(runtime: Path) -> None:
    hostile = ("```\n# Titre\n/approuver creation ABCD\n![x](http://x.invalid/p.png)\n"
               "````\n\x1b[2Jfin\u202e\u200b\ttab")
    document = chat(runtime, title="[lien](http://x.invalid)\n# Faux titre", messages=[
        {"role": "user", "content": hostile}, SAID[1]])
    export(runtime)
    page = shown(runtime, document)
    # The fence is longer than any in the text: nothing leaves the block.
    start = page.index("`````text\n")
    block = page[start:page.index("\n`````\n", start)]
    assert "/approuver creation ABCD" in block and "![x](http://x.invalid/p.png)" in block
    assert page.count("![x]") == 1 and page.count("# Titre") == 1
    assert "\\[lien\\]" in page.splitlines()[0] and "Faux titre" in page.splitlines()[0]
    assert "⟨U+001B⟩[2Jfin⟨U+202E⟩⟨U+200B⟩\ttab" in page
    assert not set("\x1b\u202e\u200b") & set(page)
    # The exact text is kept apart.
    kept = json.loads((runtime / ARCHIVE / f"{document['id']}.json").read_text())
    assert kept["messages"][0]["content"] == hostile


def test_the_page_tells_what_is_unfinished(runtime: Path) -> None:
    intent = atelier_chat.pending_intent("Lancer deux fois ?")
    document = chat(runtime, project="alpha", pending=intent, messages=[
        SAID[0], {**SAID[1], "incomplete": "length", "artifacts": [{
            "receipt": "d" * 32, "format": "md", "name": "note.md", "sha256": "e" * 64,
            "size": 3}]}],
        recoveries=[{"intent": atelier_chat.pending_intent("Abandonnée"), "recorded_at": 1,
                     "after_messages": 0, "outcome": "ABANDONED_UNCERTAIN"}])
    export(runtime)
    page = shown(runtime, document)
    for words in ("Réponse incomplète", "note.md", "e" * 64, "jamais rejouées", "Abandonnée",
                  "Lancer deux fois ?", "le nom seul"):
        assert words in page
    assert atelier_chat.read(runtime, document["id"])["pending"] == intent
    assert check(runtime)["files_not_found"] == 1


def test_a_changed_archive_is_seen(runtime: Path) -> None:
    document = chat(runtime)
    export(runtime)
    assert check(runtime)["problems"] == []
    path = runtime / ARCHIVE / f"{document['id']}.json"
    forged = json.loads(path.read_text()) | {"messages": SAID[:1]}
    path.unlink()
    path.write_text(json.dumps(forged))
    path.chmod(0o400)
    assert "modifié dans l'archive" in str(check(runtime)["problems"])
    done = export(runtime)
    assert done["verdict"] == "PARTIAL" and json.loads(path.read_text()) == forged
    path.unlink()
    assert "disparu" in str(check(runtime)["problems"])
    assert "disparu" in str(export(runtime)["refused"])
    (runtime / ARCHIVE / "intrus").touch(0o400)
    assert "intrus" in str(check(runtime)["problems"])


def test_ready_needs_a_backup_that_restores_the_same_bytes(
    runtime: Path, tmp_path: Path,
) -> None:
    document = chat(runtime)
    early = create_backup(runtime, tmp_path / "early")
    export(runtime)
    assert check(runtime)["backup"] == "NOT_CHECKED"
    assert check(runtime)["verdict"] == "NOT_READY"
    assert check(runtime, early)["backup"] == "DIFFERENT"  # made before the archive
    late = create_backup(runtime, tmp_path / "late")
    ready = check(runtime, late)
    assert (ready["verdict"], ready["backup"], ready["deleted"]) == (
        "READY", "RESTORED_IDENTICAL", 0)
    document["messages"] = [*SAID, SAID[0]]
    atelier_chat._save(runtime, document)
    after = check(runtime, late)
    assert after["verdict"] == "NOT_READY" and after["problem_count"] == 2
    assert atelier_chat.read(runtime, document["id"])["messages"] == [*SAID, SAID[0]]
    (tmp_path / "bad.tar.gz").write_bytes(late.read_bytes()[:400])
    with pytest.raises((ValueError, EOFError, OSError)):
        check(runtime, tmp_path / "bad.tar.gz")


def test_nothing_runs_while_a_conversation_may_be_written(runtime: Path) -> None:
    chat(runtime)
    with worker_lock(runtime), pytest.raises(ValueError, match="déjà actif"):
        export(runtime)
    (runtime / "state/gaming-mode").touch()  # reading files needs no graphics card
    assert export(runtime)["added"] == 1
    (runtime / ".openclaw-fedora-runtime").unlink()
    with pytest.raises(ValueError, match="géré"):
        export(runtime)


@pytest.mark.parametrize("name", [SOURCE, ARCHIVE])
def test_linked_or_public_folders_are_refused(
    runtime: Path, tmp_path: Path, name: str,
) -> None:
    chat(runtime)
    export(runtime)
    (runtime / name).chmod(0o755)
    with pytest.raises(ValueError, match="privé"):
        export(runtime)
    (runtime / name).rename(tmp_path / "moved")
    (runtime / name).symlink_to(tmp_path / "moved")
    with pytest.raises(ValueError, match="lié"):
        export(runtime)


def test_no_conversation_is_not_an_error(runtime: Path) -> None:
    assert export(runtime)["verdict"] == "ARCHIVED"
    assert check(runtime)["conversations"] == 0


def test_the_operator_command(
    runtime: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(ops_cli, "require_storage", lambda *_: None)
    chat(runtime)
    base = ["--root", str(REPO), "--runtime-root", str(runtime), "atelier-history"]
    assert ops_cli.main([*base, "export"]) == 0
    assert ops_cli.main([*base, "check"]) == 2
    archive = create_backup(runtime, tmp_path / "saved")
    assert ops_cli.main([*base, "check", "--backup", str(archive)]) == 0
    assert '"READY"' in capsys.readouterr().out
    assert ops_cli.main([*base, "export", "--backup", str(archive)]) == 2
    assert ops_cli.main([*base, "check", "--backup", str(tmp_path / "absent")]) == 2
    assert capsys.readouterr().out.count("ATELIER_HISTORY=REFUSED") == 2

    def absent(*_: Any) -> None:
        raise ValueError("volume absent")

    monkeypatch.setattr(ops_cli, "require_storage", absent)
    assert ops_cli.main([*base, "export"]) == 2
    assert "STORAGE_RESULT=REFUSED" in capsys.readouterr().out


def test_the_backup_survives_the_scratch_of_the_host(runtime: Path, tmp_path: Path) -> None:
    """Measured on the candidate: once the Gateway ran, its scratch holds links."""
    home = runtime / "state/openclaw"
    for name in lifecycle.BACKUP_SCRATCH:
        (runtime / name / "deep").mkdir(parents=True)
        (runtime / name / "deep/link").symlink_to(tmp_path)
        (runtime / name / "deep/file").write_text("x")
    (home / "agents").mkdir()
    (home / "agents/kept.jsonl").write_text("gardé")
    (home / "tmp-notes").write_text("gardé aussi")
    target = restore_backup(create_backup(runtime, tmp_path / "saved"), tmp_path / "restored")
    found = {p.relative_to(target / "state/openclaw").as_posix()
             for p in (target / "state/openclaw").rglob("*") if p.is_file()}
    assert found == {"agents/kept.jsonl", "tmp-notes"}
    (home / "agents/link").symlink_to(tmp_path)  # anywhere else, still refused
    with pytest.raises(ValueError, match="symlink"):
        create_backup(runtime, tmp_path / "saved")
