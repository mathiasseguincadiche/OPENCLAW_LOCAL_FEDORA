"""CA-611-19 and CA-611-20: a dossier that a file still proves is never forgotten, and what cannot
be read is never counted as read.

Two dossiers of one project: a full one with its last states beside it, and an ordinary one. Each
follows its own Notion block. Real dossiers, synthetic services; states are read from the files.
"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_persistence import fill_small, paths
from test_change_dossier_saturated import published
from test_change_missions import REPO, ROOT
from test_change_publications import (
    OTHER,
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora import lifecycle, project_resume
from clawfedora.project_common import read_json, write_json

ELSEWHERE = "synth/ailleurs"


def another(desk: Desk, model: dict[str, Any], suffix: str) -> dict[str, Any]:  # noqa: F811
    value = copy.deepcopy(model)
    value["id"] += suffix
    for item in value["items"]:
        for row in item.get("destinations", []):
            row["block"] = OTHER
            row["to"] = cp.notion_place(row["page"], OTHER)
    write_json(cd.dossier_path(desk.reference, value["id"]), value, mode=0o600)
    return value


@pytest.fixture
def two(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> tuple[Desk, str, str]:  # noqa: F811
    """After a restore: nothing is read again yet, and the full dossier keeps it beside it."""
    dossier = published(desk)
    other = another(desk, dossier, "b")
    limit = cd.MAX_FILE_BYTES
    with monkeypatch.context() as patched:
        fill_small(desk, dossier, patched)
        cd.after_restore(desk.runtime)
    assert limit == cd.MAX_FILE_BYTES and paths(desk, dossier["id"])[1].is_file()
    cd._write(cd.dossier_path(desk.reference, other["id"]),
              cd.load_dossier(desk.reference, other["id"]))
    assert set(read_json(register(desk))["dossiers"]) == {dossier["id"]}
    assert [row["id"] for row in cd.list_dossiers(desk.reference)] == [dossier["id"], other["id"]]
    return desk, dossier["id"], other["id"]


def read_again(desk: Desk, identifier: str) -> None:  # noqa: F811
    """The row as a real reading leaves it."""
    value = cd.load_dossier(desk.reference, identifier)
    for item in value["items"]:
        for row in item.get("destinations", []):
            row |= {"recheck": None, "observed_at": "2027-01-01T08:00:00+00:00"}
    cd._write(cd.dossier_path(desk.reference, identifier), value)


def remaining(project: Path) -> dict[str, bytes]:
    return {row.name: row.read_bytes() for row in (project / cd.CHANGES).glob("*.json")}


def register(desk: Desk) -> Path:  # noqa: F811
    return desk.reference / cd.CHANGES / cd.REGISTER


def lose(desk: Desk, identifier: str, damage: str) -> None:  # noqa: F811
    path, beside = paths(desk, identifier)
    if damage == "illisible":
        path.write_bytes(b"{")
        return
    path.unlink()
    if damage == "sans-registre":
        register(desk).unlink()
    elif damage == "sans-suite":
        beside.unlink()


# ------------------------------------------------------------------- CA-611-19

@pytest.mark.parametrize("damage", ["principal", "sans-registre", "sans-suite", "illisible"])
def test_a_dossier_without_its_main_file_is_said_and_never_forgotten(
        two: tuple[Desk, str, str], damage: str) -> None:
    desk, full, other = two  # noqa: F811
    lose(desk, full, damage)
    left = remaining(desk.reference)

    with pytest.raises(cd.SuiteError, match="fichier principal manque ou est illisible"):
        cd.list_dossiers(desk.reference)
    for repository in (REPO, ELSEWHERE):  # its repository is not known: refused for each
        with pytest.raises(cd.SuiteError):
            cd.list_dossiers(desk.reference, repository=repository)
    apart: list[cd.SuiteError] = []
    assert [row["id"] for row in cd.list_dossiers(desk.reference, apart=apart)] == [other]
    assert [(row.identifier, row.repository) for row in apart] == [(full, None)]

    report, seen = cd.status(desk.reference), cd.mentor_status(desk.reference)
    for said in (report, seen):
        assert [row["dossier"] for row in said["errors"]] == [full]
        assert said["state"] == "ANALYSE_DUE" and not said["fully_verified"]
    assert full in cd.render_status(desk.reference)
    assert full in cd.command(desk.reference, "liste")
    assert full in cd.command(desk.reference, "reprendre")
    assert full in str(cd.catch_up_safely(desk.reference, ROOT))
    assert full in project_resume.render(project_resume.overview(desk.runtime, desk.reference))

    out = desk.runtime / "export.json"
    with pytest.raises(cd.SuiteError):
        cd.export_project(desk.reference, out)
    assert not out.exists() and not list(desk.runtime.glob("*export*"))
    with pytest.raises(cd.SuiteError):  # a sending of unknown fate may be in it
        cp.guard_places(desk.reference, [cp.notion_place("1" * 32, "9" * 32)])
    sent = desk.writes()
    for attempt in (lambda: cd.abandon_dossier(desk.reference, full, "Fin"),
                    lambda: cd.close_dossier(desk.reference, full, "Fin"),
                    lambda: cd.load_dossier(desk.reference, full),
                    lambda: cd.command(desk.reference, f"detail {full} i-01"),
                    lambda: cd.save_dossier(desk.reference, {
                        **cd.load_dossier(desk.reference, other), "id": full})):
        with pytest.raises(cd.SuiteError, match="fichier principal"):
            attempt()
    for name, raw in left.items():  # nothing that is left was touched, nothing was made up
        if name.startswith((full, "suite-", cd.REGISTER)):
            assert remaining(desk.reference)[name] == raw
    assert set(remaining(desk.reference)) == set(left)

    cd.abandon_dossier(desk.reference, other, "Le voisin reste utilisable")
    assert cd.load_dossier(desk.reference, other)["closed"]["state"] == "ABANDONNE"
    assert desk.writes() == sent


def test_complete_dossiers_are_listed_once_and_exported(two: tuple[Desk, str, str]) -> None:
    desk, full, other = two  # noqa: F811
    report = cd.status(desk.reference)
    assert [row["id"] for row in report["dossiers"]] == [full, other]
    assert report["errors"] == [] and report["destinations_unknown"] == []
    assert "incoherent" not in cd.catch_up_safely(desk.reference, ROOT)
    assert cd.export_project(desk.reference, desk.runtime / "export.json")["dossiers"] == 2


def test_what_is_not_a_dossier_is_not_taken_for_one(two: tuple[Desk, str, str]) -> None:
    desk, full, other = two  # noqa: F811
    folder = desk.reference / cd.CHANGES
    for name in (f"{full}.schema-0.json", f"ecart-0123456789ab-suite-{full}.json"):
        (folder / name).write_bytes(b"{}")
    assert cd._identifiers(folder) == [full, other]


def test_the_files_of_a_backup_bring_the_dossier_back(
        two: tuple[Desk, str, str], tmp_path: Path) -> None:
    desk, full, _other = two  # noqa: F811
    wanted = cd.load_dossier(desk.reference, full)
    archive = lifecycle.create_backup(desk.runtime, tmp_path / "copies")
    lose(desk, full, "principal")
    root = lifecycle.restore_backup(archive, tmp_path / "rendue")
    source = root / "projects" / desk.reference.name / cd.CHANGES
    for name in (f"{full}.json", f"suite-{full}.json", cd.REGISTER):
        shutil.copy2(source / name, desk.reference / cd.CHANGES / name)
    value = cd.load_dossier(desk.reference, full)
    assert value["items"][0]["target"] == wanted["items"][0]["target"]
    report = cd.status(desk.reference)
    assert report["errors"] == [] and report["destinations_unknown"] == []
    assert report["destinations_read"] == {}  # brought back, not read again


@pytest.mark.parametrize("damage", ["principal", "suite"])
def test_once_repaired_nothing_keeps_the_project_in_error(
        two: tuple[Desk, str, str], damage: str) -> None:
    """The files say it while it is true. Written in the state, it would stay after the repair,
    and would have taken the place of an error that has nothing to do with it."""
    desk, full, _other = two  # noqa: F811
    cd._record_project_error(desk.reference, "carte illisible")
    before = cd._load_state(desk.reference)["project_error"]
    lost = paths(desk, full)[0 if damage == "principal" else 1]
    raw = lost.read_bytes()
    lost.unlink()
    assert full in str(cd.catch_up_safely(desk.reference, ROOT))
    assert cd._load_state(desk.reference)["project_error"] == before
    lost.write_bytes(raw)
    cd.catch_up_safely(desk.reference, ROOT)
    assert full not in str(cd.status(desk.reference)["errors"])
    assert cd._load_state(desk.reference)["project_error"] == before


def test_an_analysis_refused_for_a_lost_dossier_is_done_once_it_is_back(
        two: tuple[Desk, str, str]) -> None:
    desk, full, other = two  # noqa: F811
    cd.abandon_dossier(desk.reference, other, "Un seul dossier ouvert par dépôt")
    path = cd.dossier_path(desk.reference, full)
    raw = path.read_bytes()
    path.unlink()
    for _again in range(2):
        with pytest.raises(cd.SuiteError):
            cd.analyse_project(desk.reference, REPO)
        desk.refresh()  # the commit is known; its analysis waits
        assert full in cd.command(desk.reference, "reprendre")
    path.write_bytes(raw)
    cd.catch_up_safely(desk.reference, ROOT)
    report = cd.status(desk.reference)
    assert report["errors"] == [] and report["pending"] == [], report["errors"]


# ------------------------------------------------------------------- CA-611-20

def bilan(desk: Desk) -> tuple[str, int, list[str]]:  # noqa: F811
    """The same thing for a person, for the agents and in the summary of a resume."""
    report, seen = cd.status(desk.reference), cd.mentor_status(desk.reference)
    for key in ("destination_freshness", "destinations_read", "destinations_unread",
                "destinations_unknown"):
        assert report[key] == seen[key]
    text = cd.destinations_text(report)
    assert text in cd.render_status(desk.reference)
    assert text in project_resume.render(project_resume.overview(desk.runtime, desk.reference))
    for identifier in report["destinations_unknown"]:
        assert identifier in text.split("état inconnu pour les destinations de ")[1]
    return (report["destination_freshness"], len(report["destinations_unread"]),
            report["destinations_unknown"])


@pytest.mark.parametrize("damage", ["suite", "principal"])
def test_what_cannot_be_read_is_never_counted_as_read(
        two: tuple[Desk, str, str], damage: str) -> None:
    desk, full, other = two  # noqa: F811
    assert bilan(desk) == ("NOT_CHECKED_AFTER_RESTORE", 2, [])
    read_again(desk, other)
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 1, [])
    path, beside = paths(desk, full)
    kept = {file: file.read_bytes() for file in (path, beside)}
    (beside if damage == "suite" else path).unlink()
    for said in (cd.status(desk.reference), cd.mentor_status(desk.reference)):
        assert said["destination_freshness"] == "PARTLY_READ_AFTER_RESTORE"
    # One reading is proven and stays so; of the rest, nobody can say how many there are.
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 0, [full])
    assert cd.status(desk.reference)["destinations_read"] == {"notion": "2027-01-01T08:00:00+00:00"}
    notion = cd.status(desk.reference)["notion_read"][REPO]
    assert notion["unknown"] == [full] and "un dossier est illisible" in cd.render_status(
        desk.reference)
    for file, raw in kept.items():  # repaired: known again, and still to be read
        file.write_bytes(raw)
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 1, [])
    read_again(desk, full)
    assert bilan(desk) == ("READ_AFTER_RESTORE", 0, [])


def test_without_any_recent_reading_nothing_is_read(two: tuple[Desk, str, str]) -> None:
    desk, full, _other = two  # noqa: F811
    paths(desk, full)[1].unlink()
    assert bilan(desk) == ("NOT_CHECKED_AFTER_RESTORE", 1, [full])


def test_ending_it_makes_no_reading_and_a_new_restore_forgets_them(
        two: tuple[Desk, str, str]) -> None:
    desk, full, other = two  # noqa: F811
    read_again(desk, other)
    paths(desk, full)[1].unlink()
    cd.abandon_dossier(desk.reference, full, "Derniers états perdus")
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 1, [])
    cd.after_restore(desk.runtime)
    assert bilan(desk) == ("NOT_CHECKED_AFTER_RESTORE", 2, [])


def test_a_new_restore_with_a_lost_dossier_reads_nothing(two: tuple[Desk, str, str]) -> None:
    desk, full, other = two  # noqa: F811
    read_again(desk, other)
    paths(desk, full)[0].unlink()
    cd.after_restore(desk.runtime)
    assert bilan(desk) == ("NOT_CHECKED_AFTER_RESTORE", 1, [full])
    read_again(desk, other)
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 0, [full])


def test_several_lost_dossiers_and_the_repository_of_each(
        two: tuple[Desk, str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Another repository only matters to the whole project; an unknown one matters to each."""
    desk, full, other = two  # noqa: F811
    read_again(desk, other)
    elsewhere = another(desk, cd.load_dossier(desk.reference, other), "c")
    elsewhere["source"]["repository"] = ELSEWHERE
    with monkeypatch.context() as patched:
        fill_small(desk, elsewhere, patched)
        with cd._lock(desk.reference):
            value = cd.load_dossier(desk.reference, elsewhere["id"])
            cd._history(value, "noter", note="état de départ")
            cd._write(paths(desk, value["id"])[0], value, required=True)
    path, beside = paths(desk, elsewhere["id"])
    beside.unlink()
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 1, [elsewhere["id"]])
    assert "unknown" not in cd.status(desk.reference)["notion_read"][REPO]
    assert [row["id"] for row in cd.list_dossiers(desk.reference, repository=REPO)] == [full, other]
    with pytest.raises(cd.SuiteError):
        cd.list_dossiers(desk.reference, repository=ELSEWHERE)
    path.unlink()  # now nothing says any more which repository it was about
    assert elsewhere["id"] in read_json(register(desk))["dossiers"]
    assert cd.status(desk.reference)["notion_read"][REPO]["unknown"] == [elsewhere["id"]]
    with pytest.raises(cd.SuiteError):
        cd.list_dossiers(desk.reference, repository=REPO)
    paths(desk, full)[1].unlink()
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 0, [full, elsewhere["id"]])
