"""Whole G11-2 journeys on synthetic data, through the project's real delivery functions.

The only simulated parts are the model's answers and the GitHub download: no network, no GPU.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_change_independent_audit import add_rule, edit_map, fail_once, review, states, treat
from test_change_triggers import FIRST, REPO, ROOT, SECOND, THIRD, fixture, refresh, write_map

from clawfedora import change_dossier as cd
from clawfedora import project_ui, source_connectors
from clawfedora.agents import deploy_workspaces
from clawfedora.lifecycle import create_backup, restore_backup
from clawfedora.project_common import read_json
from clawfedora.project_engine import (
    audited_inventory,
    create_assignments,
    create_clarifications,
    store_analysis,
    store_plan,
    store_verdict,
    transition_project,
)
from clawfedora.project_worker import run_project_tasks

OUTPUT = "deliverables/compose/compose.yaml"
COMPOSE = "services:\n  db:\n    image: postgres:{}\n"
README = "# Service\n\nPostgreSQL {} est lancé par `compose.yaml`.\n"
RULE = {
    "id": "postgres", "kind": "version",
    "authority": {"path": "VERSION", "format": "text", "select": []},
    "declarations": [{"path": "docs/version.txt", "format": "text", "select": []}],
}
OPS = "docs/exploitation.md"


def repository(version: str, **more: str) -> dict[str, str]:
    return {"compose.yaml": COMPOSE.format(version), "VERSION": version,
            "README.md": README.format("16"), "docs/version.txt": "16",
            OPS: "Relancer le service chaque lundi.\n", **more}


def deliver(runtime: Path, project: Path, content: str) -> None:
    """Analysis, plan, task, two audits, packaging, approval: every real step of a mission."""
    deploy_workspaces(ROOT, runtime)
    documents = read_json(project / "context/ingestion/index.json")["documents"]
    store_analysis(ROOT, project, {
        **{key: [] for key in ("objectives", "constraints", "deliverables", "ambiguities",
                               "missing_information", "risks", "decisions_required")},
        "summary": "Mettre PostgreSQL à jour",
        "source_coverage": [{"document_id": row["document_id"], "status": "READ",
                             "method": row["method"]} for row in documents],
    })
    create_clarifications(ROOT, project)
    transition_project(ROOT, project, "ANALYZED", actor="chef-operations", reason="analysis")
    store_plan(ROOT, project, {"workstreams": ["infra"], "tasks": [{
        "id": "compose", "role": "ingenieur-devops", "title": "compose", "objective": "Livrer",
        "depends_on": [], "expected_outputs": [OUTPUT], "acceptance_criteria": ["Version"],
    }]})
    transition_project(ROOT, project, "PLANNED", actor="chef-operations", reason="plan")
    create_assignments(ROOT, project)
    transition_project(ROOT, project, "ASSIGNED", actor="chef-operations", reason="assign")

    def answer(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"files": {OUTPUT: content}, "summary": "fait"}

    run_project_tasks(ROOT, runtime, project, runner=answer)
    store_verdict(ROOT, project, "validation", "PASS", [], reviewer="auditeur-qualite")
    transition_project(ROOT, project, "REVIEW", actor="auditeur-qualite", reason="audit")
    store_verdict(ROOT, project, "review", "PASS", [], reviewer="auditeur-qualite")
    project_ui.complete(ROOT, runtime, project)


def test_journey_a_real_delivery_dossier_closure_then_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    published = repository("17") | {"VERSION": "16"}
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: repository("16"), SECOND: published})
    write_map(project, {OUTPUT: "compose.yaml"})

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("réseau appelé")

    monkeypatch.setattr(source_connectors, "_github", forbidden)
    monkeypatch.setattr(source_connectors, "_notion", forbidden)
    deliver(runtime, project, COMPOSE.format("17"))
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    dossier = cd.list_dossiers(project)[0]
    assert dossier["opened_by"] == "livraison"
    assert "README.md" in [item["target"] for item in dossier["items"]]
    # The analysis writes in context/: what the two audits sealed has not moved.
    sealed = read_json(project / "evidence/review_report.json")["sealed_inventory"]
    inventory = audited_inventory(project)
    assert {path: inventory[path] for path in sealed} == sealed
    identifier = treat(project)
    said = cd.command(project, f"clore {identifier} Tout est relu")
    assert said.startswith("Dossier clos.")
    assert refresh(runtime, project, SECOND)["change_analysis"]["status"] == "REFERENCE_COMPLETED"
    assert [row["id"] for row in cd.list_dossiers(project)] == [identifier]
    assert cd.status(project)["errors"] == []


def test_journey_b_a_second_version_makes_the_first_verification_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: repository("16"), SECOND: repository("17", **{"backup.sh": "pg_dump"}),
        THIRD: repository("18", **{"backup.sh": "pg_dump"})})
    edit_map(project, lambda value: value.update(checks=[RULE, review("ops", "backup.sh", OPS)]))
    refresh(runtime, project, SECOND)
    identifier = treat(project, "Relu pour PostgreSQL 17")
    refresh(runtime, project, THIRD)
    now = states(project, identifier)
    assert now["docs/version.txt"] == "A_EXAMINER"  # verified against 17, not 18
    assert now[OPS] == "VERIFIE"  # its own source has not moved
    detail = cd.command(project, f"detail {identifier} " + next(
        item["id"] for item in cd.load_dossier(project, identifier)["items"]
        if item["target"] == "docs/version.txt"))
    assert "Relu pour PostgreSQL 17" in detail and "17 → 18" in detail
    with pytest.raises(cd.ClosureError):
        cd.close_dossier(project, identifier, "Trop tôt")


def test_journey_c_several_changes_an_interruption_and_no_duplicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: repository("16"), SECOND: repository("17"),
        THIRD: repository("17", **{"notes.txt": "sans rapport"})})
    fail_once(monkeypatch, lambda: refresh(runtime, project, SECOND))
    with monkeypatch.context() as patch:  # stopped between the ledger and the analysis
        patch.setattr(cd, "refresh_analysis_safely", lambda *_args: {"status": "KILLED"})
        refresh(runtime, project, THIRD)
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    cd.catch_up(project, ROOT)
    dossier = cd.list_dossiers(project)[0]
    assert dossier["source"]["base"] == {"commit": FIRST}
    assert dossier["source"]["target"]["commit"] == THIRD
    before = cd.dossier_path(project, dossier["id"]).read_bytes()
    for _ in range(3):
        assert cd.catch_up(project, ROOT)["results"][0]["status"] == "UP_TO_DATE_LOCAL_REFERENCE"
    assert len(cd.list_dossiers(project)) == 1
    assert cd.dossier_path(project, dossier["id"]).read_bytes() == before


def test_journey_d_a_new_dependency_at_the_same_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: repository("16"), SECOND: repository("17")})
    refresh(runtime, project, SECOND)
    identifier = treat(project)
    before = states(project, identifier)
    add_rule(project, review("ops", "compose.yaml", OPS))
    with pytest.raises(cd.ClosureError, match="REGLES_MODIFIEES"):
        cd.command(project, f"clore {identifier} Fini")
    assert "Analyse terminée" in cd.command(project, "analyser")
    after = states(project, identifier)
    assert after.pop(OPS) == "A_EXAMINER" and after == before
    treat(project)
    assert cd.command(project, f"clore {identifier} Fini").startswith("Dossier clos.")


def test_journey_f_backup_and_restore_somewhere_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: repository("16"), SECOND: repository("17")})
    write_map(project, {OUTPUT: "compose.yaml"})
    deliver(runtime, project, COMPOSE.format("17"))
    identifier = treat(project)
    expected = states(project, identifier)
    original = cd.dossier_path(project, identifier).read_bytes()
    restored = restore_backup(create_backup(runtime, tmp_path / "saves"), tmp_path / "elsewhere")
    copy = restored / "projects" / project.name
    assert cd.dossier_path(copy, identifier).read_bytes() == original
    assert read_json(copy / cd.MAP) == read_json(project / cd.MAP)
    with pytest.raises(cd.ClosureError, match="CONTEXTE_A_RECALCULER"):
        cd.close_dossier(copy, identifier, "Trop tôt")
    cd.catch_up(copy, ROOT)
    assert states(copy, identifier) == expected
    assert "NOT_CHECKED_AFTER_RESTORE" in cd.render_status(copy)
    assert cd.close_dossier(copy, identifier, "Relu ici")["closed"]["state"] == "CLOS"
    assert cd.load_dossier(project, identifier)["closed"] is None


def test_journey_g_two_projects_with_the_same_files_never_mix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    versions = {FIRST: repository("16"), SECOND: repository("17")}
    projects = []
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        runtime, project, _content = fixture(tmp_path / name, monkeypatch, versions)
        refresh(runtime, project, SECOND)
        projects.append(project)
    first, second = projects
    one, two = (cd.list_dossiers(project)[0] for project in projects)
    assert [item["id"] for item in one["items"]] == [item["id"] for item in two["items"]]
    untouched = cd.dossier_path(second, two["id"]).read_bytes()
    cd.command(first, f"decider {one['id']} i-01 VERIFIE Relu dans le premier seulement")
    add_rule(first, review("ops", "VERSION", OPS))
    assert cd.status(first)["state"] == "ANALYSE_DUE"
    assert cd.status(second)["state"] == "OUVERT"
    assert cd.dossier_path(second, two["id"]).read_bytes() == untouched
    assert "premier seulement" not in json.dumps(cd.mentor_status(second), ensure_ascii=False)
    assert cd._load_state(second)["repositories"][REPO]["last_error"] is None
