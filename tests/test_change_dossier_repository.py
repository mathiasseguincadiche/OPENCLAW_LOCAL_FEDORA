"""CA-611-21: the repository that a file names only counts while the register vouches for it.

Believed on its word alone, it set a damaged dossier aside from the inventory of its real
repository: the recalculation still due was then forgotten. Real dossiers, synthetic services;
states are read again from the files.
"""
from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_inventory import (
    ELSEWHERE,
    another,
    bilan,
    read_again,
    register,
    remaining,
    two,  # noqa: F401
)
from test_change_dossier_persistence import fill_small, paths
from test_change_missions import REPO, ROOT
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora.project_common import read_json, write_json

Two = tuple[Desk, str, str]


def naming(path: Path, repository: Any) -> None:
    """Only the name of the repository changes, by hand."""
    value = read_json(path)
    value["source"]["repository"] = repository
    write_json(path, value, mode=0o600, compact=True)


def stale(desk: Desk) -> Any:  # noqa: F811
    return read_json(desk.reference / cd.STATE)["repositories"][REPO]["context_stale"]


def due(desk: Desk) -> None:  # noqa: F811
    """A recalculation still due, as a restore or an import leaves it."""
    state = read_json(desk.reference / cd.STATE)
    state["repositories"][REPO] |= {"context_stale": True, "pending": None}
    write_json(desk.reference / cd.STATE, state, mode=0o600)


def refused(desk: Desk, repository: str) -> None:  # noqa: F811
    with pytest.raises(cd.SuiteError):
        cd.list_dossiers(desk.reference, repository=repository)


def apart(desk: Desk) -> list[tuple[str, Any]]:  # noqa: F811
    rows: list[cd.SuiteError] = []
    cd.list_dossiers(desk.reference, apart=rows)
    return [(row.identifier, row.repository) for row in rows]


def test_a_recalculation_still_due_is_not_forgotten(two: Two) -> None:  # noqa: F811
    """The journey of the counter-audit, then the repair and the recalculation itself."""
    desk, full, other = two  # noqa: F811
    cd.abandon_dossier(desk.reference, other, "Un seul dossier ouvert")
    due(desk)
    path = paths(desk, full)[0]
    raw = path.read_bytes()
    naming(path, ELSEWHERE)
    left = remaining(desk.reference)

    assert apart(desk) == [(full, None)]
    with pytest.raises(cd.SuiteError):
        cd.prepare_context_recalculation(desk.reference, REPO)
    assert stale(desk) is True
    with pytest.raises(cd.SuiteError):
        cd.analyse_project(desk.reference, REPO)
    assert full in str(cd.catch_up_safely(desk.reference, ROOT))
    assert full in cd.command(desk.reference, "reprendre")
    assert stale(desk) is True and remaining(desk.reference) == left
    for said in (cd.status(desk.reference), cd.mentor_status(desk.reference)):
        assert said["state"] == "ANALYSE_DUE" and not said["destinations_read"]
        assert [(row["repository"], row["dossier"]) for row in said["errors"]] == [(None, full)]
    for repository in (REPO, ELSEWHERE):
        refused(desk, repository)
    with pytest.raises(cd.SuiteError):
        cd.export_project(desk.reference, desk.runtime / "export.json")
    with pytest.raises(cd.SuiteError):
        cp.guard_places(desk.reference, [cp.notion_place("1" * 32, "9" * 32)])

    path.write_bytes(raw)
    report = cd.status(desk.reference)
    assert report["errors"] == [] and report["destinations_read"] == {}
    assert stale(desk) is True  # repaired is not recalculated
    assert cd.prepare_context_recalculation(desk.reference, REPO)["status"] == "PREPARED"
    assert stale(desk) is True  # and neither is prepared


def test_a_due_recalculation_still_runs_to_its_end(desk: Desk) -> None:  # noqa: F811
    due(desk)
    assert cd.prepare_context_recalculation(desk.reference, REPO)["status"] == "PREPARED"
    assert stale(desk) is True
    assert cd.process_pending(desk.reference, REPO)["status"] == "ANALYSED"
    assert stale(desk) is False


def test_nothing_to_recalculate_is_still_said(two: Two) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    for identifier in (full, other):
        cd.abandon_dossier(desk.reference, identifier, "Fin")
    due(desk)
    assert cd.prepare_context_recalculation(desk.reference, REPO)["status"] == "NOT_NEEDED"
    assert stale(desk) is False


@pytest.mark.parametrize("named", [ELSEWHERE, "", "sans-barre", None, 3, [], {}], ids=repr)
def test_whatever_it_names_it_is_said_and_never_set_aside(
        two: Two, named: Any) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    read_again(desk, other)
    naming(paths(desk, full)[0], named)
    for repository in (REPO, ELSEWHERE):
        refused(desk, repository)
    assert apart(desk) == [(full, None)]
    assert bilan(desk) == ("PARTLY_READ_AFTER_RESTORE", 0, [full])
    assert full in cd.render_status(desk.reference)
    cd.abandon_dossier(desk.reference, other, "Le voisin reste utilisable")


@pytest.mark.parametrize("damage", ["suite-absente", "suite-illisible", "suite-etrangere"])
def test_a_main_file_still_vouched_for_keeps_its_repository(
        two: Two, damage: str) -> None:  # noqa: F811
    """Only its last states are lost: another repository is not held back for it."""
    desk, full, _other = two  # noqa: F811
    path, beside = paths(desk, full)
    path.write_bytes(path.read_bytes() + b"\n")  # another layout is not another content
    if damage == "suite-absente":
        beside.unlink()
    elif damage == "suite-illisible":
        beside.write_bytes(b"{")
    else:
        write_json(beside, {**read_json(beside), "dossier": "0" * 64})
    assert apart(desk) == [(full, REPO)]
    refused(desk, REPO)
    assert cd.list_dossiers(desk.reference, repository=ELSEWHERE) == []


def without(entry: dict[str, Any]) -> Any:
    return None


def not_pairs(entry: dict[str, Any]) -> Any:
    return {"now": entry["now"][0], "next": {"0": entry["now"][0]}}


def announced_from_nothing(entry: dict[str, Any]) -> Any:
    return {"now": None, "next": [entry["now"][0], "0" * 64]}


@pytest.mark.parametrize("damage", [without, not_pairs, announced_from_nothing])
def test_a_register_that_proves_nothing_establishes_nothing(
        two: Two, damage: Callable[[dict[str, Any]], Any]) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    paths(desk, full)[1].unlink()
    entry = damage(read_json(register(desk))["dossiers"][full])
    write_json(register(desk), {"schema": 1, "dossiers": {full: entry}})
    assert apart(desk) == [(full, None)]
    refused(desk, ELSEWHERE)


def test_during_a_write_the_announced_content_is_vouched_for(two: Two) -> None:  # noqa: F811
    """Cut between the whole dossier and the end of its transition: it is read as before. And
    with what is left beside it unreadable, its repository is still known."""
    desk, full, _other = two  # noqa: F811
    path, beside = paths(desk, full)
    whole = cd.load_dossier(desk.reference, full)
    entry = read_json(register(desk))["dossiers"][full]
    write_json(register(desk), {"schema": 1, "dossiers": {
        full: {"now": entry["now"], "next": [cd._digest(whole), None]}}})
    assert cd.load_dossier(desk.reference, full) == whole  # announced, not written yet
    write_json(path, whole, mode=0o600, compact=True)
    assert cd.load_dossier(desk.reference, full) == whole  # written, not confirmed yet
    held = beside.read_bytes()
    beside.write_bytes(b"{")
    assert apart(desk) == [(full, REPO)]
    beside.write_bytes(held)
    cd._confirm_register(desk.reference)
    assert not beside.exists() and not register(desk).exists()
    assert cd.load_dossier(desk.reference, full) == whole


@pytest.mark.parametrize("followed", [False, True], ids=["inconnu", "suivi"])
def test_ending_it_does_not_hand_it_to_another_repository(
        two: Two, followed: bool) -> None:  # noqa: F811
    """Ended under a name that the state of the project contradicts, it would be out of the
    inventory of its real repository for good, with its reserves and its open destinations."""
    desk, full, _other = two  # noqa: F811
    if followed:
        state = read_json(desk.reference / cd.STATE)
        state["repositories"][ELSEWHERE] = {"last_analysis": None, "pending": None,
                                            "last_error": None, "remote": {}}
        write_json(desk.reference / cd.STATE, state, mode=0o600)
    path = paths(desk, full)[0]
    raw = path.read_bytes()
    naming(path, ELSEWHERE)
    left, sent = remaining(desk.reference), desk.writes()
    with pytest.raises(cd.ChangeError, match="abandon refusé"):
        cd.abandon_dossier(desk.reference, full, "Fin")
    assert remaining(desk.reference) == left and desk.writes() == sent
    path.write_bytes(raw)
    cd.abandon_dossier(desk.reference, full, "Fin")
    assert full in {row["id"] for row in cd.list_dossiers(desk.reference, repository=REPO)}


def test_what_is_known_of_another_dossier_stays_usable(
        two: Two, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Two full dossiers, one of them naming the repository of the other."""
    desk, full, other = two  # noqa: F811
    third = another(desk, cd.load_dossier(desk.reference, other), "c")
    third["source"]["repository"] = ELSEWHERE
    with monkeypatch.context() as patched:
        fill_small(desk, copy.deepcopy(third), patched)
        with cd._lock(desk.reference):
            value = cd.load_dossier(desk.reference, third["id"])
            cd._history(value, "noter", note="état de départ")
            cd._write(paths(desk, third["id"])[0], value, required=True)
    naming(paths(desk, third["id"])[0], REPO)
    assert apart(desk) == [(third["id"], None)]
    refused(desk, ELSEWHERE)
    refused(desk, REPO)
    for identifier in (full, other):
        assert cd.load_dossier(desk.reference, identifier)["id"] == identifier
        cd.abandon_dossier(desk.reference, identifier, "Fin")
