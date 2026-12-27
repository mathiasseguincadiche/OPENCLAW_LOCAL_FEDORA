from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier import fixture as dossier_fixture

from clawfedora import change_dossier as cd
from clawfedora import source_connectors
from clawfedora.document_states import FolderState
from clawfedora.lifecycle import create_backup, restore_backup
from clawfedora.project_common import read_json, write_json

BASE = "a" * 40
TARGET = "b" * 40
REPOSITORY = "example/ops"


def make_project(root: Path, name: str, repository: str = REPOSITORY) -> Path:
    project = root / name
    intake = project / "intake/github"
    intake.mkdir(parents=True)
    write_json(project / "project.json", {
        "project_id": name, "created_at": "2027-01-01T00:00:00Z", "status": "IN_PROGRESS",
    })
    write_json(intake / ".source-provenance.json", {
        "provider": "github", "repository": repository, "commit": BASE,
        "captured_at": "2027-01-01T00:00:00Z", "excluded_files": [], "skipped": 0,
    })
    (intake / "README.md").write_text("16", encoding="utf-8")
    return project


def test_private_export_import_preserves_closed_history_and_refuses_another_repository(
    tmp_path: Path,
) -> None:
    source = make_project(tmp_path / "source", "source-project")
    value = dossier_fixture(source)
    cd.save_dossier(source, value)
    cd.decide(source, value["id"], "i-01", "VERIFIE", "Première relecture")
    cd.decide(source, value["id"], "i-02", "SANS_OBJET", "Hors périmètre")
    cd.close_dossier(source, value["id"], "Clôture vérifiée")
    cd.catch_up(source)
    before = cd.dossier_path(source, value["id"]).read_bytes()
    export = tmp_path / "private-export.json"
    result = cd.export_project(source, export)
    assert result["privacy"] == "PRIVATE" and result["dossiers"] == 1
    assert export.stat().st_mode & 0o777 == 0o600
    envelope = read_json(export)
    digest = envelope.pop("payload_sha256")
    assert digest == cd._digest(envelope)

    target = make_project(tmp_path / "target", "target-project")
    imported = cd.import_project(target, export)
    assert imported["remote_writes"] is False
    assert imported["closed_read_only"] == 1
    assert imported["destination_freshness"] == "NOT_CHECKED_AFTER_IMPORT"
    restored = cd.load_dossier(target, value["id"])
    assert restored["project_id"] == target.name
    assert restored["history"] == read_json(cd.dossier_path(source, value["id"]))["history"]
    assert cd.dossier_path(target, value["id"]).read_bytes() == before.replace(
        b'"project_id": "source-project"', b'"project_id": "target-project"'
    )
    assert cd.dossier_path(target, value["id"]).stat().st_mode & 0o777 == 0o400
    with pytest.raises(cd.ChangeError, match="lecture seule"):
        cd.decide(target, value["id"], "i-01", "SANS_OBJET", "Tentative")
    assert cd.catch_up(target)["results"][0]["status"] == "NOT_NEEDED"

    other = make_project(tmp_path / "other", "other-project", "example/other")
    with pytest.raises(cd.ChangeError, match="différent"):
        cd.import_project(other, export)
    assert not (other / cd.STATE).exists() and cd.list_dossiers(other) == []


def test_open_import_recalculates_context_and_preserves_the_old_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = make_project(tmp_path / "source", "source-project")
    value = dossier_fixture(source)
    cd.save_dossier(source, value)
    cd.decide(source, value["id"], "i-01", "VERIFIE", "Version 17 relue")
    cd.catch_up(source)
    export = tmp_path / "open.json"
    cd.export_project(source, export)
    target = make_project(tmp_path / "target", "target-project")
    cd.import_project(target, export)
    assert cd._load_state(target)["repositories"][REPOSITORY]["context_stale"] is True

    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "compose.yaml").write_text("postgres: 18", encoding="utf-8")
    (snapshot / "docs").mkdir()
    (snapshot / "docs/exploitation.md").write_text("PostgreSQL 17", encoding="utf-8")
    (snapshot / "docs/installation.md").write_text("Installation", encoding="utf-8")
    monkeypatch.setattr(cd, "_latest_reference", lambda *_args: {"commit": TARGET})
    monkeypatch.setattr(cd, "_snapshot_for_ref", lambda *_args: FolderState(snapshot))

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("aucun appel distant pendant le recalcul local")

    monkeypatch.setattr(source_connectors, "_github", forbidden)
    monkeypatch.setattr(source_connectors, "_notion", forbidden)
    caught = cd.catch_up(target)
    assert caught["results"][0]["status"] == "ANALYSED"
    state = cd._load_state(target)
    assert state["repositories"][REPOSITORY]["context_stale"] is False
    assert state["destination_freshness"] == "NOT_CHECKED_AFTER_IMPORT"
    item = cd.load_dossier(target, value["id"])["items"][0]
    assert item["decision"]["state"] == "VERIFIE"
    assert cd.effective_state(item) == "A_EXAMINER"
    assert item["invalidations"][0]["differences"]


def test_incompatible_newer_tampered_and_non_portable_exports_are_refused(
    tmp_path: Path,
) -> None:
    source = make_project(tmp_path / "source", "source-project")
    cd.save_dossier(source, dossier_fixture(source))
    cd.catch_up(source)
    export = tmp_path / "export.json"
    cd.export_project(source, export)
    original = export.read_bytes()
    target = make_project(tmp_path / "target", "target-project")

    newer = read_json(export) | {"schema": 2}
    export.write_text(json.dumps(newer), encoding="utf-8")
    with pytest.raises(cd.SchemaError, match="plus récent"):
        cd.import_project(target, export)
    assert not (target / cd.STATE).exists()
    export.write_bytes(original)

    tampered = read_json(export)
    tampered["title"] = "Altéré"
    export.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(cd.SchemaError, match="empreinte"):
        cd.import_project(target, export)
    export.write_bytes(original)

    portable = read_json(export)
    portable["dossiers"][0]["items"][0]["target"] = "/tmp/absolute.md"
    digest = portable.pop("payload_sha256")
    portable["payload_sha256"] = cd._digest(portable)
    assert digest != portable["payload_sha256"]
    export.write_text(json.dumps(portable), encoding="utf-8")
    with pytest.raises(cd.SchemaError, match="absolu|machine"):
        cd.import_project(target, export)
    assert not (target / cd.STATE).exists() and cd.list_dossiers(target) == []
    export.write_bytes(original)

    portable = read_json(export)
    portable["dossiers"][0]["history"] = [{"note": "/home/other/project"}]
    portable.pop("payload_sha256")
    portable["payload_sha256"] = cd._digest(portable)
    export.write_text(json.dumps(portable), encoding="utf-8")
    with pytest.raises(cd.SchemaError, match="machine"):
        cd.import_project(target, export)
    assert not (target / cd.STATE).exists() and cd.list_dossiers(target) == []
    export.write_bytes(original)


def test_import_rejects_an_analysis_linked_to_a_missing_dossier(tmp_path: Path) -> None:
    source = make_project(tmp_path / "source", "source-project")
    cd.save_dossier(source, dossier_fixture(source))
    cd.catch_up(source)
    export = tmp_path / "export.json"
    cd.export_project(source, export)
    envelope = read_json(export)
    envelope["state"]["repositories"][REPOSITORY]["last_analysis"] = {
        "dossier_id": "chg-missing", "base": {"commit": BASE}, "target": {"commit": TARGET},
    }
    envelope.pop("payload_sha256")
    envelope["payload_sha256"] = cd._digest(envelope)
    export.write_text(json.dumps(envelope), encoding="utf-8")
    target = make_project(tmp_path / "target", "target-project")
    with pytest.raises(cd.SchemaError, match="dernière analyse"):
        cd.import_project(target, export)
    assert not (target / cd.STATE).exists() and cd.list_dossiers(target) == []


def test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    project = make_project(runtime / "projects", "opsdesk")
    value = dossier_fixture(project)
    cd.save_dossier(project, value)
    cd.decide(project, value["id"], "i-01", "VERIFIE", "Relu")
    cd.decide(project, value["id"], "i-02", "SANS_OBJET", "Hors sujet")
    cd.close_dossier(project, value["id"], "Historique à conserver")
    cd.catch_up(project)
    state = cd._load_state(project)
    state["destination_freshness"] = "VERIFIED_BEFORE_BACKUP"
    state["repositories"][REPOSITORY]["remote"]["github"] = {
        "at": "2027-01-01T00:00:00Z", "commit": BASE, "state": "VERIFIED_REMOTE",
    }
    cd._write(project / cd.STATE, state)
    dossier_before = cd.dossier_path(project, value["id"]).read_bytes()

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("une restauration ne contacte aucun service distant")

    monkeypatch.setattr(source_connectors, "_github", forbidden)
    monkeypatch.setattr(source_connectors, "_notion", forbidden)
    archive = create_backup(runtime, tmp_path / "backups")
    restored_root = restore_backup(archive, tmp_path / "restored")
    restored = restored_root / "projects/opsdesk"
    assert cd.dossier_path(restored, value["id"]).read_bytes() == dossier_before
    restored_state = cd._load_state(restored)
    assert restored_state["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    row = restored_state["repositories"][REPOSITORY]
    assert row["context_stale"] is True
    assert row["remote"]["github"]["state"] == "LOCAL_SNAPSHOT_AFTER_RESTORE"
    assert row["remote"]["github"]["remote_confirmed"] is False
    assert row["remote"]["notion"] == "NOT_CHECKED_AFTER_RESTORE"
    assert cd.load_dossier(restored, value["id"])["history"]
    assert cd.catch_up(restored)["results"][0]["status"] == "NOT_NEEDED"
