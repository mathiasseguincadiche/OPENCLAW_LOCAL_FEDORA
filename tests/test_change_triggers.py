from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from clawfedora import change_dossier as cd
from clawfedora import github_refresh, source_connectors
from clawfedora.project_common import aggregate_records, read_json, write_json
from clawfedora.project_engine import audited_inventory
from clawfedora.project_intake import create_project
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
FIRST, SECOND, THIRD = "a" * 40, "b" * 40, "c" * 40
REPO = "example/OpsDesk"


def write_map(project: Path, delivery_paths: dict[str, str] | None = None) -> None:
    write_json(project / cd.MAP, {
        "schema": 1,
        "checks": [{
            "id": "postgres-version",
            "kind": "version",
            "authority": {"path": "VERSION", "format": "text", "select": []},
            "declarations": [{"path": "README.md", "format": "text", "select": []}],
        }],
        "delivery_paths": delivery_paths or {},
    })


def fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    versions: dict[str, dict[str, str]] | None = None,
) -> tuple[Path, Path, dict[str, dict[str, str]]]:
    runtime = tmp_path / "runtime"
    brief = tmp_path / "brief.md"
    brief.write_text("Étudier un projet InfraOps.", encoding="utf-8")
    project = create_project(ROOT, runtime, "change-test", "Projet changement", intake_items=[brief])
    write_map(project)
    content = versions or {
        FIRST: {"VERSION": "16", "README.md": "16"},
        SECOND: {"VERSION": "17", "README.md": "16"},
        THIRD: {"VERSION": "18", "README.md": "16"},
    }

    def fake_snapshot(path: Path, repository: str, commit: str) -> dict[str, Any]:
        assert repository == REPO
        for name, value in content[commit].items():
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value, encoding="utf-8")
        return {
            "provider": "github", "repository": repository, "commit": commit,
            "file_count": len(content[commit]), "skipped": 1, "read_only": True,
            "excluded_files": [{"path": "docs/private.png", "reason": "format non textuel"}],
            "captured_at": "2027-01-01T00:00:00Z",
        }

    monkeypatch.setattr(source_connectors, "_github_snapshot", fake_snapshot)
    source_connectors.import_snapshot(ROOT, runtime, project.name, github=REPO, commit=FIRST)
    return runtime, project, content


def refresh(runtime: Path, project: Path, commit: str) -> dict[str, Any]:
    preview = github_refresh.refresh(runtime, project.name, REPO, commit)
    return github_refresh.refresh(
        runtime, project.name, REPO, commit, approve=preview["approve_sha256"], apply=True
    )


def package(project: Path, files: dict[str, str]) -> str:
    records = []
    for name, content in files.items():
        path = project / "deliverables" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        raw = content.encode()
        records.append({"path": f"deliverables/{name}", "sha256": hashlib.sha256(raw).hexdigest(),
                        "size": len(raw)})
    aggregate = aggregate_records(records)
    write_json(project / "deliverables/package_manifest.json", {
        "schema_version": "1.0.0", "files": records, "aggregate_sha256": aggregate,
    })
    return aggregate


def approve(project: Path) -> None:
    """What the final approval of these very files leaves on disk: a real one demands both audits,
    which seal them, before it marks the project complete."""
    for kind in ("validation", "review"):
        write_json(project / f"evidence/{kind}_report.json", {
            "schema_version": "1.0.0", "verdict": "PASS", "reviewer": "auditeur-qualite",
            "sealed_inventory": audited_inventory(project)})


def mark_complete(project: Path) -> None:
    write_json(project / "project.json", read_json(project / "project.json") | {"status": "COMPLETE"})


def test_reference_analysis_preserves_coverage_and_deduplicates(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    refreshed = refresh(runtime, project, SECOND)
    assert refreshed["change_analysis"]["status"] == "ANALYSED"
    dossier = cd.list_dossiers(project)[0]
    assert any(item["target"] == "README.md" for item in dossier["items"])
    assert dossier["coverage"]["sources_unavailable"] == [
        {"path": "docs/private.png", "state": "NOT_AVAILABLE", "reason": "format non textuel"}
    ]
    path = cd.dossier_path(project, dossier["id"])
    before = path.read_bytes()
    assert cd.process_pending(project, REPO)["status"] == "NO_PENDING"
    assert cd.prepare_reference(project, REPO, {"commit": SECOND})["status"] == "DUPLICATE"
    assert path.read_bytes() == before


def test_old_project_baseline_does_not_rewrite_history(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    result = cd.catch_up(project)
    assert result["results"][0]["status"] == "BASELINE_ONLY"
    assert cd.list_dossiers(project) == []
    state = cd._load_state(project)
    assert state["repositories"][REPO]["baseline"]["past"] == "NEVER_CHECKED_BEFORE_G11_2"
    assert state["repositories"][REPO]["remote"]["github"]["at"] == "2027-01-01T00:00:00Z"


def test_delivery_then_identical_commit_completes_one_reference(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    aggregate = package(project, {"VERSION": "17"})
    prepared = cd.prepare_delivery(ROOT, project)
    assert prepared["status"] == "PREPARED"
    mark_complete(project)
    result = cd.process_pending(project, REPO)
    assert result["status"] == "ANALYSED"
    dossier = cd.list_dossiers(project)[0]
    assert dossier["source"]["target"]["delivery"] == aggregate
    assert any(item["target"] == "README.md" for item in dossier["items"])
    assert (project / dossier["source"]["target"]["snapshot"]).is_dir()

    refreshed = refresh(runtime, project, SECOND)
    assert refreshed["change_analysis"]["status"] == "REFERENCE_COMPLETED"
    dossiers = cd.list_dossiers(project)
    assert len(dossiers) == 1
    target = dossiers[0]["source"]["target"]
    assert target["delivery"] == aggregate and target["commit"] == SECOND
    assert cd.prepare_reference(project, REPO, {"commit": SECOND})["status"] == "DUPLICATE"


def test_unmapped_delivery_is_non_verifiable_and_never_guessed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    package(project, {"unknown.md": "nouveau"})
    cd.prepare_delivery(ROOT, project)
    mark_complete(project)
    result = cd.process_pending(project, REPO)
    assert result["status"] == "ANALYSED"
    dossier = cd.list_dossiers(project)[0]
    item = next(row for row in dossier["items"] if row["target"] == "deliverables/unknown.md")
    assert cd.effective_state(item) == "NON_VERIFIABLE"
    assert not (project / "intake" / "unknown.md").exists()
    assert dossier["coverage"]["unlocated_deliveries"][0]["reason"] == "emplacement à préciser"


def test_analysis_error_leaves_delivery_complete_and_is_recoverable(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    manifest = read_json(project / "project.json") | {"status": "COMPLETE"}
    write_json(project / "project.json", manifest)
    cd.prepare_delivery(ROOT, project)
    delivered = project / "deliverables/VERSION"
    delivered.unlink()
    failed = cd.process_pending(project, REPO)
    assert failed["status"] == "ERROR"
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    state = cd._load_state(project)
    assert state["repositories"][REPO]["pending"] is not None
    assert state["repositories"][REPO]["last_analysis"] is None
    delivered.write_text("17", encoding="utf-8")
    recovered = cd.process_pending(project, REPO)
    assert recovered["status"] == "ANALYSED"
    assert cd._load_state(project)["repositories"][REPO]["pending"] is None
    assert cd._load_state(project)["repositories"][REPO]["last_error"] is None


def test_uncommitted_changes_are_explicitly_out_of_scope(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    refresh(runtime, project, SECOND)
    automatic = cd.refresh_analysis_safely
    monkeypatch.setattr(cd, "refresh_analysis_safely", lambda *_args: {"status": "DEFERRED"})
    refresh(runtime, project, THIRD)
    monkeypatch.setattr(cd, "refresh_analysis_safely", automatic)
    cd.prepare_reference(project, REPO, {"commit": THIRD}, base={"commit": SECOND}, uncommitted=3)
    result = cd.process_pending(project, REPO)
    assert result["status"] == "ANALYSED", result
    dossier = cd.list_dossiers(project)[0]
    assert dossier["coverage"]["uncommitted"] == {"count": 3, "excluded": True}
    assert all(item["target"] != "local-only.txt" for item in dossier["items"])


def test_delivery_preparation_failure_is_safe_and_visible(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    result = cd.prepare_delivery_safely(ROOT, project)
    assert result["status"] == "ERROR"
    assert "aggregate_sha256" in result["reason"] or "absent" in result["reason"]
    state = cd._load_state(project)
    assert state["repositories"][REPO]["last_error"] is not None
    assert cd.status(project)["state"] == "ANALYSE_DUE"


def test_no_model_or_network_is_needed_by_local_analysis(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("réseau ou modèle appelé")

    monkeypatch.setattr(source_connectors, "_github", forbidden)
    monkeypatch.setattr(source_connectors, "_notion", forbidden)
    refreshed = refresh(runtime, project, SECOND)
    assert refreshed["change_analysis"]["status"] == "ANALYSED"
    result = refreshed["change_analysis"]
    assert json.dumps(result, ensure_ascii=False)


def test_unvalidated_delivery_is_never_analysed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    cd.prepare_delivery(ROOT, project)
    result = cd.process_pending(project, REPO)
    assert result["status"] == "NOT_VALIDATED"
    assert cd.list_dossiers(project) == []
    caught = cd.catch_up(project)
    assert caught["results"][0]["status"] == "NOT_VALIDATED"
    assert cd._load_state(project)["repositories"][REPO]["pending"] is None
    assert cd.status(project)["pending"] == []


def test_analysis_lock_failure_is_visible_and_recoverable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    cd.prepare_delivery(ROOT, project)
    mark_complete(project)
    fd = os.open(project / cd.CHANGES / ".lock", os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        failed = cd.process_pending(project, REPO)
        assert failed["status"] == "ERROR" and "verrou" in failed["reason"]
        assert cd.list_dossiers(project) == []
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    recovered = cd.process_pending(project, REPO)
    assert recovered["status"] == "ANALYSED"
    assert len(cd.list_dossiers(project)) == 1


def test_missing_reference_never_advances_the_marker_and_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    cd.prepare_reference(project, REPO, {"commit": SECOND}, base={"commit": FIRST})
    failed = cd.process_pending(project, REPO)
    assert failed["status"] == "ERROR"
    row = cd._load_state(project)["repositories"][REPO]
    assert row["last_analysis"] is None and row["pending"] is not None
    refreshed = refresh(runtime, project, SECOND)
    assert refreshed["change_analysis"]["status"] == "ANALYSED"
    row = cd._load_state(project)["repositories"][REPO]
    assert row["last_analysis"]["target"]["commit"] == SECOND and row["pending"] is None


def test_local_analysis_runs_while_the_worker_lock_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    automatic = cd.refresh_analysis_safely
    monkeypatch.setattr(cd, "refresh_analysis_safely", lambda *_args: {"status": "DEFERRED"})
    refresh(runtime, project, SECOND)
    monkeypatch.setattr(cd, "refresh_analysis_safely", automatic)
    cd.prepare_reference(project, REPO, {"commit": SECOND}, base={"commit": FIRST})

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("modèle ou réseau appelé")

    monkeypatch.setattr(source_connectors, "_github", forbidden)
    monkeypatch.setattr(source_connectors, "_notion", forbidden)
    with worker_lock(runtime, allow_gaming=True):
        result = cd.process_pending(project, REPO)
    assert result["status"] == "ANALYSED"
