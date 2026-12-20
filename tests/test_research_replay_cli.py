from __future__ import annotations

import builtins
import contextlib
import json
import socket
import sqlite3
from pathlib import Path
from typing import Any

import pytest

import clawfedora.knowledge as knowledge
import clawfedora.project_cli as project_cli
from clawfedora.cli import main
from clawfedora.knowledge import note_indexed, search
from clawfedora.project_common import read_json
from clawfedora.project_intake import create_project

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "docs/exemples/e02-synthetic-scenarios.json"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("APPEL_RESEAU_INTERDIT")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def _single_scenario() -> dict[str, Any]:
    return {
        "scenario_id": "E02-CLI",
        "research_plan": {
            "question": "Question synthétique",
            "subquestions": [{"id": "q1", "question": "Q1"}],
            "max_receipts": 1,
            "max_calls": 1,
            "required_independent_sources": 1,
        },
        "steps": [{
            "call_id": "call-secret",
            "kind": "fetch",
            "subquestion_id": "q1",
            "status": "success",
            "url": "https://docs.test/a",
            "accessed_at": "2024-01-02T03:04:05+00:00",
            "passage": "NE_Doit_PAS_Fuiter",
            "source_kind": "primary",
            "independence_id": "docs",
        }],
    }


def _write_scenario(tmp_path: Path, scenario: dict[str, Any] | None = None) -> Path:
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(scenario or _single_scenario()), encoding="utf-8")
    return path


def _project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    project_id: str = "research-replay",
) -> tuple[Path, Path]:
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_args: None)
    intake = tmp_path / "source.md"
    intake.write_text("# Source\nContenu synthétique.\n", encoding="utf-8")
    runtime = tmp_path / "runtime"
    project = create_project(ROOT, runtime, project_id, "Recherche", intake_items=[intake])
    return runtime, project


def _arguments(runtime: Path, project_id: str, path: Path, *extra: str) -> list[str]:
    return [
        "--root",
        str(ROOT),
        "project",
        "research-replay",
        "--runtime-root",
        str(runtime),
        "--project-id",
        project_id,
        "--file",
        str(path),
        *extra,
    ]


def _output(capsys: pytest.CaptureFixture[str]) -> tuple[dict[str, Any], str]:
    raw = capsys.readouterr().out
    return json.loads(raw), raw


def _snapshot(root: Path) -> list[tuple[str, bool, bytes | None]]:
    return [
        (
            path.relative_to(root).as_posix(),
            path.is_dir(),
            path.read_bytes() if path.is_file() else None,
        )
        for path in sorted(root.rglob("*"))
    ]


def test_dry_run_has_no_write_or_lock(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = _write_scenario(tmp_path)
    runtime = tmp_path / "runtime-absent"

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("ECRITURE_OU_VERROU_INTERDIT")

    monkeypatch.setattr("clawfedora.project_cli.require_storage", forbidden)
    monkeypatch.setattr("clawfedora.project_cli.worker_lock", forbidden)
    monkeypatch.setattr("clawfedora.project_cli.store_note", forbidden)
    monkeypatch.setattr("clawfedora.project_cli.build_index", forbidden)
    before = _snapshot(tmp_path)

    assert main(_arguments(runtime, "projet-absent", scenario)) == 0
    payload, raw = _output(capsys)

    assert _snapshot(tmp_path) == before
    assert not runtime.exists()
    assert payload["persistence"] == "DRY_RUN"
    assert payload["note_stored"] is False
    assert payload["note_indexed"] is False
    assert payload["network_execution"] == "NOT_RUN"
    assert payload["assessment"] == "SYNTHETIC_E02_REPLAY_NOT_QUALIFIED"
    assert "NE_Doit_PAS_Fuiter" not in raw
    assert "call-secret" not in raw
    assert "research_plan" not in raw


def test_apply_persists_and_verifies_exact_note_in_index(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)

    assert main(_arguments(
        runtime,
        "research-replay",
        CORPUS,
        "--scenario-id",
        "E02-COMPOSITION",
        "--apply",
    )) == 0
    payload, raw = _output(capsys)

    assert payload["persistence"] == "STORED_AND_INDEXED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is True
    assert payload["stop_reason"] == "RECEIPT_BUDGET_EXHAUSTED"
    assert payload["contradictions_status"] == "DECLARED_CONTRADICTION_PRESENT"
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    stored = read_json(notes[0])
    assert stored["title"] == "Rejeu synthétique E02-COMPOSITION"
    assert stored["text"] == "Rejeu synthetic local sans consultation Web ; E02 NOT_QUALIFIED."
    assert stored["kind"] == "research"
    assert stored["origin"] == "untrusted"
    assert stored["web_fetch_verification"] == "NOT_RUN"
    assert len(stored["sources"]) == 2
    assert len(stored["research_calls"]) == 2
    assert stored["research_contradictions"]["status"] == "DECLARED_CONTRADICTION_PRESENT"
    assert note_indexed(ROOT, project, notes[0]) is True

    hits = search(ROOT, project, "synthetic")
    relative = notes[0].relative_to(project).as_posix()
    hit = next(item for item in hits if item["path"] == relative)
    assert hit["research_contradictions"] == stored["research_contradictions"]
    serialized = json.dumps(hit, ensure_ascii=False)
    assert "Position documentaire A" not in serialized
    assert "fetch-1" not in serialized
    assert "research_plan" not in serialized
    assert "research_calls" not in serialized
    assert "Position documentaire A" not in raw
    assert "fetch-1" not in raw


def test_apply_preserves_original_receipt_dates(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    scenario = _single_scenario()
    scenario["research_plan"]["max_receipts"] = 2
    scenario["research_plan"]["max_calls"] = 2
    scenario["research_plan"]["required_independent_sources"] = 2
    second = dict(scenario["steps"][0])
    second.update({
        "call_id": "fetch-2",
        "url": "https://vendor.test/b",
        "accessed_at": "2024-02-03T04:05:06+01:00",
        "independence_id": "vendor",
    })
    scenario["steps"].append(second)
    path = _write_scenario(tmp_path, scenario)

    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 0
    _output(capsys)
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    stored = read_json(notes[0])
    expected_dates = [
        "2024-01-02T03:04:05+00:00",
        "2024-02-03T04:05:06+01:00",
    ]
    assert [source["accessed_at"] for source in stored["sources"]] == expected_dates
    relative = notes[0].relative_to(project).as_posix()
    hit = next(item for item in search(ROOT, project, "synthetic") if item["path"] == relative)
    assert [source["accessed_at"] for source in hit["sources"]] == expected_dates


def test_apply_refuses_scenario_without_receipts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)

    assert main(_arguments(
        runtime,
        "research-replay",
        CORPUS,
        "--scenario-id",
        "E02-N01",
        "--apply",
    )) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "NO_RECEIPTS"
    assert payload["error"] == "NO_RECEIPTS"
    assert payload["note_stored"] is False
    assert payload["note_indexed"] is False
    assert not list((project / "context/knowledge/notes").glob("*.json"))
    assert not (runtime / "state/worker.lock").exists()
    assert "query-1" not in raw


def test_replay_error_is_sanitized(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    scenario = _single_scenario()
    scenario["steps"][0]["url"] = "https://@docs.test/a"
    path = _write_scenario(tmp_path, scenario)

    assert main(_arguments(runtime, "research-replay", path)) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "REFUSED"
    assert payload["error"] == "REPLAY_REFUSED"
    assert payload["note_stored"] is False
    assert payload["note_indexed"] is False
    assert "NE_Doit_PAS_Fuiter" not in raw
    assert "call-secret" not in raw
    assert "@docs.test" not in raw
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize("scenario_id", [None, "UNKNOWN"])
def test_corpus_selection_is_required_and_unique(
    scenario_id: str | None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime-absent"
    monkeypatch.setattr(
        "clawfedora.project_cli.require_storage",
        lambda *_args: (_ for _ in ()).throw(AssertionError("STORAGE_APPELE")),
    )
    extra = ("--scenario-id", scenario_id) if scenario_id is not None else ()

    assert main(_arguments(runtime, "projet-absent", CORPUS, *extra)) == 2
    payload, raw = _output(capsys)

    assert payload["error"] == "REPLAY_REFUSED"
    assert payload["persistence"] == "REFUSED"
    assert "E02-SUCCESS" not in raw
    assert not runtime.exists()


def test_duplicate_corpus_selection_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = json.loads(CORPUS.read_text(encoding="utf-8"))
    payload["scenarios"][1]["scenario"]["scenario_id"] = "DUPLICATE"
    payload["scenarios"][0]["scenario"]["scenario_id"] = "DUPLICATE"
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    runtime = tmp_path / "runtime-absent"

    assert main(_arguments(
        runtime,
        "projet-absent",
        path,
        "--scenario-id",
        "DUPLICATE",
    )) == 2
    result, _ = _output(capsys)
    assert result["error"] == "REPLAY_REFUSED"
    assert not runtime.exists()


def test_expected_values_are_not_used_as_proof(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = json.loads(CORPUS.read_text(encoding="utf-8"))
    selected = payload["scenarios"][0]
    selected["expected"]["steps_executed"] = 99
    selected["expected"]["stop_reason"] = "FALSIFIED"
    path = tmp_path / "falsified-expected.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    runtime = tmp_path / "runtime-absent"

    assert main(_arguments(
        runtime,
        "projet-absent",
        path,
        "--scenario-id",
        "E02-SUCCESS",
    )) == 0
    result, _ = _output(capsys)
    assert result["steps_executed"] == 2
    assert result["stop_reason"] == "RECEIPTS_COVERED"
    assert result["persistence"] == "DRY_RUN"
    assert not runtime.exists()


def test_note_persistence_error_is_sanitized(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("secret-note-error")

    monkeypatch.setattr("clawfedora.project_cli.store_note", fail)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "NOTE_FAILED"
    assert payload["error"] == "NOTE_PERSISTENCE_FAILED"
    assert payload["note_stored"] is False
    assert payload["note_indexed"] is False
    assert "secret-note-error" not in raw
    assert "NE_Doit_PAS_Fuiter" not in raw
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_index_error_is_sanitized_and_note_stored_is_distinct(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("secret-index-error")

    monkeypatch.setattr("clawfedora.project_cli.build_index", fail)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "INDEX_FAILED"
    assert payload["error"] == "INDEX_FAILED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert "secret-index-error" not in raw
    assert len(list((project / "context/knowledge/notes").glob("*.json"))) == 1


def test_index_that_ignores_note_is_not_a_complete_success(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    monkeypatch.setattr(
        "clawfedora.project_cli.build_index",
        lambda *_args: {"changed": 0, "documents": 0, "chunks": 0, "skipped": []},
    )

    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, _ = _output(capsys)

    assert payload["persistence"] == "INDEX_UNCONFIRMED"
    assert payload["error"] == "NOTE_NOT_INDEXED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    notes = list((project / "context/knowledge/notes").glob("*.json"))
    assert len(notes) == 1
    assert note_indexed(ROOT, project, notes[0]) is False


def test_index_verification_rejects_modified_note(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 0
    _output(capsys)
    note = next((project / "context/knowledge/notes").glob("*.json"))
    assert note_indexed(ROOT, project, note) is True

    payload = read_json(note)
    payload["text"] = "Modification après indexation"
    note.write_text(json.dumps(payload), encoding="utf-8")

    assert note_indexed(ROOT, project, note) is False
    relative = note.relative_to(project).as_posix()
    assert all(item["path"] != relative for item in search(ROOT, project, "synthetic"))


def test_sqlite_note_error_is_sanitized(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise sqlite3.OperationalError("secret-sqlite-note")

    monkeypatch.setattr("clawfedora.project_cli.store_note", fail)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "NOTE_FAILED"
    assert payload["error"] == "NOTE_PERSISTENCE_FAILED"
    assert payload["note_stored"] is False
    assert payload["note_indexed"] is False
    assert "secret-sqlite-note" not in raw
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_sqlite_index_error_is_sanitized(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise sqlite3.OperationalError("secret-sqlite-index")

    monkeypatch.setattr("clawfedora.project_cli.build_index", fail)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "INDEX_FAILED"
    assert payload["error"] == "INDEX_FAILED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert "secret-sqlite-index" not in raw
    assert len(list((project / "context/knowledge/notes").glob("*.json"))) == 1


@pytest.mark.parametrize("tamper", ["digest", "text"])
def test_index_tampering_is_refused_and_not_citable(
    tamper: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    real_build_index = project_cli.build_index

    def tampering_build_index(repo_root: Path, project_path: Path) -> dict[str, Any]:
        report = real_build_index(repo_root, project_path)
        note = next((project_path / "context/knowledge/notes").glob("*.json"))
        relative = note.relative_to(project_path).as_posix()
        database = project_path / "context/knowledge/search.sqlite"
        with sqlite3.connect(database) as db:
            if tamper == "digest":
                db.execute("UPDATE documents SET digest=? WHERE path=?", ("old", relative))
            else:
                row = db.execute(
                    "SELECT rowid FROM chunks WHERE path=? LIMIT 1",
                    (relative,),
                ).fetchone()
                db.execute(
                    "UPDATE chunks SET text=? WHERE rowid=?",
                    ("FALSIFIED_INDEX_CONTENT synthetic", row[0]),
                )
        return report

    monkeypatch.setattr("clawfedora.project_cli.build_index", tampering_build_index)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "INDEX_UNCONFIRMED"
    assert payload["error"] == "NOTE_NOT_INDEXED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert "FALSIFIED_INDEX_CONTENT" not in raw
    note = next((project / "context/knowledge/notes").glob("*.json"))
    relative = note.relative_to(project).as_posix()
    assert note_indexed(ROOT, project, note) is False
    assert all(item["path"] != relative for item in search(ROOT, project, "synthetic"))
    assert all(item["path"] != relative for item in search(ROOT, project, "falsified"))


def test_success_is_announced_while_worker_lock_is_held(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    states = {"locked": False, "announced_locked": False}
    real_lock = project_cli.worker_lock
    real_print = builtins.print

    @contextlib.contextmanager
    def tracking_lock(*args: Any, **kwargs: Any) -> Any:
        with real_lock(*args, **kwargs):
            states["locked"] = True
            try:
                yield
            finally:
                states["locked"] = False

    def tracking_print(*args: Any, **kwargs: Any) -> None:
        if args and "STORED_AND_INDEXED" in str(args[0]):
            states["announced_locked"] = states["locked"]
        real_print(*args, **kwargs)

    monkeypatch.setattr("clawfedora.project_cli.worker_lock", tracking_lock)
    monkeypatch.setattr(builtins, "print", tracking_print)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 0
    payload, _ = _output(capsys)

    assert payload["persistence"] == "STORED_AND_INDEXED"
    assert states["announced_locked"] is True
    assert states["locked"] is False
    assert len(list((project / "context/knowledge/notes").glob("*.json"))) == 1


def test_lock_release_error_does_not_contradict_announcement(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    real_lock = project_cli.worker_lock

    @contextlib.contextmanager
    def failing_lock(*args: Any, **kwargs: Any) -> Any:
        with real_lock(*args, **kwargs):
            yield
        raise OSError("secret-lock-release")

    monkeypatch.setattr("clawfedora.project_cli.worker_lock", failing_lock)
    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 0
    payload, raw = _output(capsys)

    assert payload["persistence"] == "STORED_AND_INDEXED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is True
    assert "secret-lock-release" not in raw
    assert "INDEX_FAILED" not in raw
    assert len(list((project / "context/knowledge/notes").glob("*.json"))) == 1


@pytest.mark.parametrize("phase", ["store", "index"])
def test_replay_refuses_note_substituted_after_creation(
    phase: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    real_store = project_cli.store_note
    real_build_index = project_cli.build_index

    def substitute(note: Path) -> None:
        payload = read_json(note)
        payload["title"] = "SUBSTITUTED"
        payload["text"] = "Texte substitué synthetic"
        note.write_text(json.dumps(payload), encoding="utf-8")

    def substituting_store(*args: Any, **kwargs: Any) -> Path:
        note = real_store(*args, **kwargs)
        if phase == "store":
            substitute(note)
        return note

    def substituting_build_index(repo_root: Path, project_path: Path) -> dict[str, Any]:
        if phase == "index":
            note = next((project_path / "context/knowledge/notes").glob("*.json"))
            substitute(note)
        return real_build_index(repo_root, project_path)

    monkeypatch.setattr("clawfedora.project_cli.store_note", substituting_store)
    monkeypatch.setattr("clawfedora.project_cli.build_index", substituting_build_index)

    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "NOTE_IDENTITY_CHANGED"
    assert payload["error"] == "NOTE_IDENTITY_CHANGED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert "STORED_AND_INDEXED" not in raw
    note = next((project / "context/knowledge/notes").glob("*.json"))
    assert read_json(note)["title"] == "SUBSTITUTED"


def test_replay_refuses_substitution_before_identity_capture(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    real_write_json = knowledge.write_json
    real_build_index = project_cli.build_index
    build_called = False

    def substituting_write_json(note: Path, payload: dict[str, Any]) -> None:
        real_write_json(note, payload)
        if note.parent == project / "context/knowledge/notes":
            stored = read_json(note)
            stored["title"] = "SUBSTITUTED"
            stored["text"] = "Texte substitué synthetic"
            note.write_text(json.dumps(stored), encoding="utf-8")

    def tracking_build_index(repo_root: Path, project_path: Path) -> dict[str, Any]:
        nonlocal build_called
        build_called = True
        return real_build_index(repo_root, project_path)

    monkeypatch.setattr("clawfedora.knowledge.write_json", substituting_write_json)
    monkeypatch.setattr("clawfedora.project_cli.build_index", tracking_build_index)

    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "NOTE_IDENTITY_CHANGED"
    assert payload["error"] == "NOTE_IDENTITY_CHANGED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert build_called is False
    assert "STORED_AND_INDEXED" not in raw
    note = next((project / "context/knowledge/notes").glob("*.json"))
    assert read_json(note)["title"] == "SUBSTITUTED"


def test_replay_refuses_index_from_substituted_snapshot_after_restore(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = _project(tmp_path, monkeypatch)
    path = _write_scenario(tmp_path)
    real_build_index = project_cli.build_index
    real_note_indexed = project_cli.note_indexed
    original: bytes | None = None

    def substituting_build_index(repo_root: Path, project_path: Path) -> dict[str, Any]:
        nonlocal original
        note = next((project_path / "context/knowledge/notes").glob("*.json"))
        original = note.read_bytes()
        stored = read_json(note)
        stored["title"] = "SUBSTITUTED"
        stored["text"] = "Texte substitué synthetic"
        note.write_text(json.dumps(stored), encoding="utf-8")
        return real_build_index(repo_root, project_path)

    def restoring_note_indexed(*args: Any, **kwargs: Any) -> bool:
        result = real_note_indexed(*args, **kwargs)
        assert original is not None
        args[2].write_bytes(original)
        return result

    monkeypatch.setattr("clawfedora.project_cli.build_index", substituting_build_index)
    monkeypatch.setattr("clawfedora.project_cli.note_indexed", restoring_note_indexed)

    assert main(_arguments(runtime, "research-replay", path, "--apply")) == 2
    payload, raw = _output(capsys)

    assert payload["persistence"] == "INDEX_UNCONFIRMED"
    assert payload["error"] == "NOTE_NOT_INDEXED"
    assert payload["note_stored"] is True
    assert payload["note_indexed"] is False
    assert "STORED_AND_INDEXED" not in raw
    note = next((project / "context/knowledge/notes").glob("*.json"))
    assert read_json(note)["title"] == "Rejeu synthétique E02-CLI"
    assert knowledge.note_indexed(ROOT, project, note) is False
