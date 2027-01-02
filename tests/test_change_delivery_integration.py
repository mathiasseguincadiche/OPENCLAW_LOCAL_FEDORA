from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_change_triggers import REPO, ROOT, approve, fixture, package, write_map

from clawfedora import change_dossier as cd
from clawfedora import project_ui
from clawfedora.project_common import aggregate_records, read_json, write_json


def complete_with_real_analysis(
    runtime: Path, project: Path, monkeypatch: pytest.MonkeyPatch,
    after_transition: Any = None,
) -> None:
    manifest = read_json(project / "project.json") | {"status": "PACKAGING"}
    write_json(project / "project.json", manifest)
    monkeypatch.setattr(project_ui, "package_project", lambda *_args, **_kwargs: None)

    def transition(_repo: Path, target: Path, state: str, **_kwargs: Any) -> None:
        assert state == "COMPLETE"
        assert read_json(target / "project.json")["status"] == "PACKAGING"
        write_json(target / "project.json",
                   read_json(target / "project.json") | {"status": "COMPLETE"})
        if after_transition is not None:
            after_transition()

    monkeypatch.setattr(project_ui, "transition_project", transition)
    project_ui.complete(ROOT, runtime, project)


def test_scenario_a_validated_delivery_closes_and_reloads_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    aggregate = package(project, {"VERSION": "17"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    dossiers = cd.list_dossiers(project)
    assert len(dossiers) == 1
    assert dossiers[0]["opened_by"] == "livraison"
    assert dossiers[0]["source"]["target"]["delivery"] == aggregate
    assert any(item["target"] == "README.md" for item in dossiers[0]["items"])
    row = cd._load_state(project)["repositories"][REPO]
    assert row["pending"] is None and row["last_error"] is None
    assert row["last_analysis"]["target"]["delivery"] == aggregate
    for item in dossiers[0]["items"]:
        cd.decide(project, dossiers[0]["id"], item["id"], "VERIFIE", "Relu sur la livraison")
    closed = cd.close_dossier(project, dossiers[0]["id"], "Scénario A terminé")
    path = cd.dossier_path(project, closed["id"])
    before_restart = path.read_bytes()
    reloaded = cd.load_dossier(project, closed["id"])
    assert reloaded["closed"]["state"] == "CLOS"
    assert path.read_bytes() == before_restart
    assert not cd.closure_status(reloaded)["can_close"]


def test_delivery_with_identical_technical_content_records_reference_without_dossier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    aggregate = package(project, {"VERSION": "16"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    assert cd.list_dossiers(project) == []
    row = cd._load_state(project)["repositories"][REPO]
    assert row["last_analysis"]["target"]["delivery"] == aggregate
    assert row["pending"] is None and row["last_error"] is None


def test_analysis_failure_keeps_delivery_complete_and_reprise_recovers_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    delivered = project / "deliverables/VERSION"

    def remove_before_analysis() -> None:
        delivered.unlink()

    complete_with_real_analysis(runtime, project, monkeypatch, remove_before_analysis)
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    assert cd.list_dossiers(project) == []
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    assert cd._load_state(project)["repositories"][REPO]["pending"] is not None

    delivered.write_text("17", encoding="utf-8")
    caught = cd.catch_up(project, ROOT)
    assert caught["results"][0]["status"] == "ANALYSED"
    assert len(cd.list_dossiers(project)) == 1
    assert cd.catch_up(project, ROOT)["results"][0]["status"] == "UP_TO_DATE_LOCAL_REFERENCE"
    assert len(cd.list_dossiers(project)) == 1


def test_missing_manifest_is_visible_and_retried_by_reprise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    assert cd.list_dossiers(project) == []

    package(project, {"VERSION": "17"})
    approve(project)
    caught = cd.catch_up(project, ROOT)
    assert caught["results"][0]["status"] == "ANALYSED"
    assert len(cd.list_dossiers(project)) == 1
    assert cd._load_state(project)["project_error"] is None
    assert cd.status(project)["state"] == "OUVERT"


def test_manifest_aggregate_mismatch_is_refused_without_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    path = project / "deliverables/package_manifest.json"
    write_json(path, read_json(path) | {"aggregate_sha256": "0" * 64})
    result = cd.prepare_delivery_safely(ROOT, project)
    assert result["status"] == "ERROR" and "divergente" in result["reason"]
    assert cd.list_dossiers(project) == []
    assert cd._load_state(project)["repositories"][REPO]["pending"] is None


def test_delivery_file_size_mismatch_is_refused_even_with_recomputed_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    path = project / "deliverables/package_manifest.json"
    manifest = read_json(path)
    manifest["files"][0]["size"] += 1
    manifest["aggregate_sha256"] = aggregate_records(manifest["files"])
    write_json(path, manifest)
    cd.prepare_delivery(ROOT, project)
    mark = read_json(project / "project.json") | {"status": "COMPLETE"}
    write_json(project / "project.json", mark)
    result = cd.process_pending(project, REPO)
    assert result["status"] == "ERROR" and "modifié" in result["reason"]
    assert cd.list_dossiers(project) == []
