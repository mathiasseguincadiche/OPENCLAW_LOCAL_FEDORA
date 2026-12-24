"""Counter-audit CA-582: what the archive of the Atelier's history must never lose or claim."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from clawfedora import atelier_chat, atelier_chat_stream, atelier_history
from clawfedora.agents import deploy_workspaces
from clawfedora.atelier_history import ARCHIVE, SOURCE, check, export
from clawfedora.file_artifacts import produce
from clawfedora.lifecycle import create_backup, restore_backup

ROOT = Path(__file__).resolve().parents[1]
ROLE = "redacteur-pedagogique"
SAID = [{"role": "user", "content": "Une question"},
        {"role": "assistant", "content": "Une réponse"}]
MORE = [{"role": "user", "content": "Lancer ?"}, {"role": "assistant", "content": "Fait"}]


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    (root / "state").mkdir(parents=True, mode=0o700)
    (root / ".openclaw-fedora-runtime").write_text("")
    return root


def chat(runtime: Path, **fields: Any) -> dict[str, Any]:
    document = atelier_chat.create(runtime, None, ROLE) | {"messages": SAID, **fields}
    atelier_chat._save(runtime, document)
    return document


def archived(runtime: Path, document: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(
        (runtime / ARCHIVE / f"{document['id']}.json").read_text())
    return found


# ------------------------------------------------ CA-582-01, a waiting request is never lost

def abandoned(intent: dict[str, Any], after: int = 2) -> dict[str, Any]:
    return {"intent": intent, "recorded_at": 5, "after_messages": after,
            "outcome": "ABANDONED_UNCERTAIN"}


WAITING = {"id": "a" * 32, "message": "Lancer ?", "started": 1}
OTHER = {"id": "b" * 32, "message": "Lancer ?", "started": 2}
REGRESSIONS: dict[str, dict[str, Any]] = {
    "gone": {"pending": None},
    "gone-then-continued": {"pending": None, "messages": [*SAID, SAID[0], SAID[1]]},
    # The same words typed again after a restoration are another request.
    "asked-again": {"pending": None, "messages": [*SAID, *MORE]},
    "replaced": {"pending": OTHER},
    "another-one-abandoned": {"pending": None, "recoveries": [abandoned(OTHER)]},
    "still-waiting-yet-abandoned": {"pending": WAITING, "recoveries": [abandoned(OTHER)]},
    "still-waiting-yet-continued": {"pending": WAITING, "messages": [*SAID, *MORE]},
    "abandoned-elsewhere": {"pending": None, "messages": [*SAID, *MORE],
                            "recoveries": [abandoned(WAITING, 4)]},
    "abandoned-later": {"pending": None, "recoveries": [abandoned(OTHER), abandoned(WAITING)]},
}


@pytest.mark.parametrize("case", REGRESSIONS)
def test_a_waiting_request_never_leaves_the_archive(runtime: Path, case: str) -> None:
    document = chat(runtime, pending=WAITING)
    export(runtime)
    kept = (runtime / ARCHIVE / f"{document['id']}.json").read_bytes()
    atelier_chat._save(runtime, document | REGRESSIONS[case])
    done = export(runtime)
    assert (done["verdict"], done["extended"]) == ("PARTIAL", 0)
    assert (runtime / ARCHIVE / f"{document['id']}.json").read_bytes() == kept
    assert "Lancer ?" in (runtime / ARCHIVE / f"{document['id']}.md").read_text()
    assert check(runtime)["verdict"] == "NOT_READY"


@pytest.mark.parametrize("intent", [WAITING, {"message": "Ancien format", "started": 1}])
def test_an_abandoned_request_goes_on_in_the_journal(
    runtime: Path, intent: dict[str, Any],
) -> None:
    """The only way out of a waiting request: the person's recorded recovery."""
    document = chat(runtime, pending=intent)
    export(runtime)
    done = atelier_chat.recover(runtime, document["id"], intent, human_approved=True)
    assert export(runtime)["extended"] == 1
    done["messages"] = [*done["messages"], *MORE]
    atelier_chat._save(runtime, done | {"pending": OTHER})
    assert export(runtime)["extended"] == 1
    found = archived(runtime, document)
    assert found["recoveries"][0]["intent"] == intent and found["pending"] == OTHER
    # The state before the recovery comes back: the journal stays.
    atelier_chat._save(runtime, document)
    assert export(runtime)["verdict"] == "PARTIAL"
    assert archived(runtime, document) == found


def test_a_real_restoration_never_shortens_the_archive(runtime: Path, tmp_path: Path) -> None:
    document = chat(runtime)
    backup = create_backup(runtime, tmp_path / "saved")
    atelier_chat._save(runtime, document | {"pending": WAITING})
    export(runtime)
    old = restore_backup(backup, tmp_path / "old")
    shutil.copy2(old / SOURCE / f"{document['id']}.json", runtime / SOURCE)
    assert atelier_chat.read(runtime, document["id"])["pending"] is None
    done = export(runtime)
    assert done["verdict"] == "PARTIAL" and archived(runtime, document)["pending"] == WAITING


# ------------------------------------------ CA-582-02, READY only with every file, restored

@pytest.fixture
def produced(runtime: Path) -> dict[str, Any]:
    deploy_workspaces(ROOT, runtime)
    before = atelier_history.chat_artifacts
    result = produce(runtime / "workspaces" / ROLE, ROLE, {
        "format": "markdown", "filename": "guide.md", "content": "# Guide\n\nPreuve.\n"})
    assert result
    return chat(runtime, messages=[SAID[0], {
        **SAID[1], "artifacts": before.references(runtime, ROLE, set())}])


def evidence(runtime: Path, suffix: str) -> Path:
    (found,) = (runtime / "workspaces" / ROLE / ".clawfedora-tool-evidence").glob(suffix)
    return found


def test_ready_with_a_real_file(runtime: Path, tmp_path: Path, produced: dict[str, Any]) -> None:
    assert produced["messages"][1]["artifacts"]
    export(runtime)
    result = check(runtime, create_backup(runtime, tmp_path / "saved"))
    assert (result["verdict"], result["problems"]) == ("READY", [])


def _missing(path: Path) -> None:
    path.unlink()


def _changed(path: Path) -> None:
    path.chmod(0o600)
    path.write_bytes(path.read_bytes()[:-1] + b"?")


@pytest.mark.parametrize("suffix", ["*.artifact.md.data", "*.json"])
@pytest.mark.parametrize("damage", [_missing, _changed])
def test_not_ready_when_a_file_is_not_in_the_backup(
    runtime: Path, tmp_path: Path, produced: dict[str, Any], suffix: str,
    damage: Callable[[Path], None],
) -> None:
    """The file is damaged when the backup is made, and whole again when it is checked."""
    export(runtime)
    path = evidence(runtime, suffix)
    mode, whole = path.stat().st_mode & 0o777, path.read_bytes()
    damage(path)
    backup = create_backup(runtime, tmp_path / "saved")
    if path.exists():
        path.chmod(0o600)
    path.write_bytes(whole)
    path.chmod(mode)
    result = check(runtime, backup)
    assert result["verdict"] == "NOT_READY"
    assert "guide.md" in str(result["problems"]) and "sauvegarde" in str(result["problems"])
    assert (result["backup"], result["files_in_backup"]) == ("DIFFERENT", 0)


def test_not_ready_when_a_file_is_gone_everywhere(
    runtime: Path, tmp_path: Path, produced: dict[str, Any],
) -> None:
    export(runtime)
    evidence(runtime, "*.artifact.md.data").unlink()
    assert check(runtime, create_backup(runtime, tmp_path / "saved"))["verdict"] == "NOT_READY"


def test_not_ready_when_only_the_backup_still_has_the_file(
    runtime: Path, tmp_path: Path, produced: dict[str, Any],
) -> None:
    export(runtime)
    backup = create_backup(runtime, tmp_path / "saved")
    evidence(runtime, "*.artifact.md.data").unlink()
    result = check(runtime, backup)
    assert (result["verdict"], result["files_in_backup"]) == ("NOT_READY", 1)
    assert "espace du rôle" in str(result["problems"])


def test_files_are_counted_before_any_archive(
    runtime: Path, produced: dict[str, Any],
) -> None:
    result = check(runtime)
    assert (result["files"], result["files_not_found"], result["files_in_backup"]) == (1, 0, None)


def test_files_of_a_conversation_only_archived_count_too(
    runtime: Path, tmp_path: Path, produced: dict[str, Any],
) -> None:
    export(runtime)
    (runtime / SOURCE / f"{produced['id']}.json").unlink()
    assert check(runtime, create_backup(runtime, tmp_path / "whole"))["verdict"] == "READY"
    evidence(runtime, "*.artifact.md.data").unlink()
    assert check(runtime, create_backup(runtime, tmp_path / "less"))["verdict"] == "NOT_READY"


# ------------------------------- CA-582-03, one moment for the Atelier, the export, the check

def during_a_turn(
    runtime: Path, monkeypatch: pytest.MonkeyPatch, streaming: bool, act: Callable[[], Any],
) -> list[str]:
    """Run ``act`` inside a real turn, once its request is written and before its answer."""
    document = chat(runtime)
    said: list[str] = []

    def attempt() -> None:
        try:
            said.append(f"done {act()}")
        except ValueError as exc:
            said.append(str(exc))

    if streaming:
        def deltas(*_: Any) -> Iterator[str]:
            attempt()
            yield "Réponse"
        monkeypatch.setattr(atelier_chat_stream, "_bridge_deltas",
                            lambda *a: (item for item in deltas(*a)))
        monkeypatch.setattr(atelier_chat_stream, "allowed",
                            lambda r, i, _m: atelier_chat.read(r, i))
        assert list(atelier_chat_stream.stream(ROOT, runtime, document["id"], "Et ?"))
    else:
        def answer(*_: Any) -> str:
            attempt()
            return "Réponse"
        monkeypatch.setattr(atelier_chat, "_policy_answer", answer)
        atelier_chat.send(ROOT, runtime, document["id"], "Et ?")
    assert atelier_chat.read(runtime, document["id"])["messages"][-1]["content"] == "Réponse"
    return said


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("act", [export, check])
def test_nothing_is_read_in_the_middle_of_a_turn(
    runtime: Path, monkeypatch: pytest.MonkeyPatch, streaming: bool,
    act: Callable[[Path], Any],
) -> None:
    (said,) = during_a_turn(runtime, monkeypatch, streaming, lambda: act(runtime))
    assert "discussion est en cours" in said
    assert export(runtime)["verdict"] == "ARCHIVED"  # afterwards, whole and not waiting
    (path,) = (runtime / ARCHIVE).glob("*.json")
    assert json.loads(path.read_text())["pending"] is None


@contextmanager
def at_the_first(monkeypatch: pytest.MonkeyPatch, name: str,
                 act: Callable[[], Any]) -> Iterator[list[str]]:
    """Run ``act`` when the export or the check first calls ``name``."""
    real, said = getattr(atelier_history, name), []

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not said:
            try:
                said.append(f"done {act()}")
            except ValueError as exc:
                said.append(str(exc))
        return real(*args, **kwargs)

    monkeypatch.setattr(atelier_history, name, wrapped)
    yield said
    monkeypatch.setattr(atelier_history, name, real)


@pytest.mark.parametrize("writer", ["create", "send", "command", "stream"])
@pytest.mark.parametrize("reader", ["export", "check"])
def test_the_atelier_writes_nothing_while_it_is_read(
    runtime: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, writer: str, reader: str,
) -> None:
    document = chat(runtime)
    export(runtime)
    backup = create_backup(runtime, tmp_path / "saved")
    asked: list[int] = []
    monkeypatch.setattr(atelier_chat, "_policy_answer", lambda *_: asked.append(1) or "Non")
    monkeypatch.setattr(atelier_chat_stream, "allowed", lambda r, i, _m: atelier_chat.read(r, i))
    monkeypatch.setattr(atelier_chat_stream, "_bridge_deltas",
                        lambda *_: (x for x in (asked.append(1) or "Non",)))
    writers: dict[str, Callable[[], Any]] = {
        "create": lambda: atelier_chat.create(runtime, None, ROLE),
        "send": lambda: atelier_chat.send(ROOT, runtime, document["id"], "Et ?"),
        "command": lambda: atelier_chat.send(ROOT, runtime, document["id"], "!projet x"),
        "stream": lambda: list(atelier_chat_stream.stream(ROOT, runtime, document["id"], "Et ?")),
    }
    before = {p.name: p.read_bytes() for p in (runtime / SOURCE).glob("*.json")}
    name = "page" if reader == "export" else "restore_backup"
    with at_the_first(monkeypatch, name, writers[writer]) as said:
        result = export(runtime) if reader == "export" else check(runtime, backup)
    assert "archivage" in said[0] and not asked
    assert {p.name: p.read_bytes() for p in (runtime / SOURCE).glob("*.json")} == before
    assert result["verdict"] == ("ARCHIVED" if reader == "export" else "READY")
    assert writers[writer]()  # free again as soon as the reading is over


@pytest.mark.parametrize("target", [SOURCE, ARCHIVE, "new"])
def test_ready_only_for_what_did_not_move(
    runtime: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str,
) -> None:
    """A program that takes no lock (a copy by hand) changes a file during the check."""
    document = chat(runtime)
    export(runtime)
    backup = create_backup(runtime, tmp_path / "saved")

    def write() -> None:
        path = runtime / (SOURCE if target == "new" else target) / (
            f"{'c' * 32 if target == 'new' else document['id']}.json")
        if path.exists():
            path.chmod(0o600)
        path.write_text(json.dumps(document | {"title": "Changé"}))
        path.chmod(0o600)

    with at_the_first(monkeypatch, "restore_backup", write):
        assert check(runtime, backup)["verdict"] == "NOT_READY"


def test_a_writer_in_another_process_is_seen(runtime: Path, tmp_path: Path) -> None:
    """The dashboard and the operator's command are two processes."""
    document, ready = chat(runtime), tmp_path / "ready"
    code = (
        "import sys, time, pathlib\n"
        "from clawfedora import atelier_chat\n"
        "with atelier_chat.turn_lock(pathlib.Path(sys.argv[1]), sys.argv[2]):\n"
        "    pathlib.Path(sys.argv[3]).touch(); time.sleep(60)\n")
    holder = subprocess.Popen(
        [sys.executable, "-c", code, str(runtime), document["id"], str(ready)],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    try:
        for _ in range(200):
            if ready.exists():
                break
            time.sleep(0.05)
        with pytest.raises(ValueError, match="discussion est en cours"):
            export(runtime)
    finally:
        holder.kill()
        holder.wait()
    assert export(runtime)["verdict"] == "ARCHIVED"  # a dead writer holds nothing


def test_two_discussions_still_run_side_by_side(runtime: Path) -> None:
    first, second = chat(runtime), chat(runtime)
    with atelier_chat.turn_lock(runtime, first["id"]), \
            atelier_chat.turn_lock(runtime, second["id"]):
        assert atelier_chat.create(runtime, None, ROLE)


@pytest.mark.parametrize("damage", ["public", "linked"])
def test_the_history_lock_is_a_private_file(
    runtime: Path, tmp_path: Path, damage: str,
) -> None:
    document = chat(runtime)
    lock = runtime / "state/atelier-history.lock"
    if damage == "public":
        lock.chmod(0o644)
    else:
        lock.unlink()
        lock.symlink_to(tmp_path / "elsewhere")
    with pytest.raises((ValueError, OSError)):
        export(runtime)
    with pytest.raises((ValueError, OSError)):
        atelier_chat.send(ROOT, runtime, document["id"], "!projet x")
    assert not (tmp_path / "elsewhere").exists()
