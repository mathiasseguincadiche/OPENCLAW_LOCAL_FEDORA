"""CA-611-27 to CA-611-30: one reading of what a project follows, shared by everything that uses it.

A delivery only takes away the error it answers. A part of a proof is no proof. Whatever is
malformed is said without its content, never shown, never trusted, and never changed on disk.
Real dossiers and the real delivery path; synthetic services and values.
"""
from __future__ import annotations

import copy
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_change_delivery_integration import complete_with_real_analysis
from test_change_dossier_inventory import ELSEWHERE, two  # noqa: F401
from test_change_dossier_persistence import paths
from test_change_dossier_proofs import everything, follow, not_ended
from test_change_dossier_repository import Two, naming
from test_change_dossier_saturated import fill, published
from test_change_dossier_state import REAL, SECRET, UNREADABLE, outcome, put, state_of
from test_change_missions import REPO
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)
from test_change_triggers import ROOT, fixture, package, write_map

from clawfedora import change_dossier as cd
from clawfedora.project_common import read_json, write_json

# ------------------------------------------------------------------- CA-611-27

DELIVERY = {"at": "2027-01-01T00:00:00Z", "scope": "delivery", "reason": "livraison refusée"}


@pytest.mark.parametrize("found, left", [
    (REAL, REAL), ({**DELIVERY, "before": REAL}, REAL), (DELIVERY, None), (None, None),
    ({**REAL, "before": {**REAL, "reason": "disque plein"}},
     {**REAL, "before": {**REAL, "reason": "disque plein"}}),
    ({**DELIVERY, "before": [SECRET]}, [SECRET]), ([SECRET], [SECRET])],
    ids=["indépendante", "derrière une livraison", "livraison", "aucune", "deux",
         "illisible derrière", "illisible"])
def test_a_delivery_only_takes_away_its_own_error(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, found: Any, left: Any) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    path = project / cd.STATE
    write_json(path, {**read_json(path), "project_error": found}, mode=0o600)
    package(project, {"VERSION": "18"})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    assert read_json(path)["project_error"] == left
    results = cd.process_delivery_safely(ROOT, project)["results"]
    assert [row["status"] for row in results] == ["ANALYSED"]
    assert read_json(path)["project_error"] == left
    dossiers = len(cd.list_dossiers(project))
    for _ in range(2):  # the same delivery once more: nothing is done twice, nothing is forgotten
        cd.prepare_delivery_safely(ROOT, project)
        cd.process_delivery_safely(ROOT, project)
        cd.catch_up_safely(project, ROOT)
    assert read_json(path)["project_error"] == left
    assert len(cd.list_dossiers(project)) == dossiers
    report = cd.status(project)
    assert bool(report["errors"]) is (left is not None)
    if isinstance(left, dict):
        assert "carte illisible" in cd.render_status(project)


# ------------------------------------------------------------------- CA-611-28

def wrong_repository(desk: Desk, full: str) -> dict[str, Any]:  # noqa: F811
    """Named by hand under another followed repository; the whole analysis that wrote it."""
    last = copy.deepcopy(state_of(desk)["repositories"][REPO]["last_analysis"])
    assert last["dossier_id"] == full
    follow(desk, real=None)
    naming(paths(desk, full)[0], ELSEWHERE)
    return last


@pytest.mark.parametrize("missing", ["tout le reste", *cd.LAST_NEEDS, "dossier_id"])
def test_a_part_of_an_analysis_is_no_proof(two: Two, missing: str) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    last = wrong_repository(desk, full)
    kept = {"dossier_id", "target"} if missing == "tout le reste" else set(last) - {missing}
    follow(desk, named={key: value for key, value in last.items() if key in kept})
    not_ended(desk, full)
    if missing in last:
        follow(desk, named={**last, missing: None})
        not_ended(desk, full)
    assert cd.load_dossier(desk.reference, other)["id"] == other


@pytest.mark.parametrize("field, value", [
    ("pending", SECRET), ("pending", {"kind": "autre"}), ("last_error", {"reason": [SECRET]}),
    ("remote", []), ("baseline", 3), ("context_stale", "oui")], ids=repr)
@pytest.mark.parametrize("whose", [REPO, ELSEWHERE])
def test_what_is_said_incoherent_is_not_trusted_to_end_a_dossier(
        two: Two, whose: str, field: str, value: Any) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    follow(desk, named=wrong_repository(desk, full))
    state = state_of(desk)
    state["repositories"][whose][field] = value
    put(desk, repositories=state["repositories"])
    assert {"repository": whose, "reason": cd.UNREADABLE} in cd.status(desk.reference)["errors"]
    not_ended(desk, full)


def test_a_full_dossier_is_not_ended_on_a_part_of_an_analysis(desk: Desk) -> None:  # noqa: F811
    dossier = published(desk)
    full = dossier["id"]
    assert len(fill(desk, dossier, cd.MAX_FILE_BYTES - 10, compact=True)) == 15_999_990
    cd.after_restore(desk.runtime)
    assert paths(desk, full)[1].is_file()
    last = wrong_repository(desk, full)
    follow(desk, named={"dossier_id": full, "target": last["target"]})
    not_ended(desk, full)
    naming(paths(desk, full)[0], REPO)  # the right one, and the whole analysis that says so
    follow(desk, real=last, named=None)
    assert cd.abandon_dossier(desk.reference, full, "Fin")["source"]["repository"] == REPO


# ---------------------------------------------------- CA-611-29 and CA-611-30

WRONG: list[Any] = [None, True, False, 0, 3, 1.5, "", [], [SECRET], {}, {"secret": SECRET}]


def whole_state(desk: Desk) -> dict[str, Any]:  # noqa: F811
    """Every field this software writes in the state of a project."""
    state = state_of(desk)
    row = state["repositories"][REPO]
    last = row["last_analysis"]
    row |= {
        "last_error": {"at": REAL["at"], "reason": "essai", "target": last["target"]},
        "pending": {"kind": "reference", "base": last["base"], "target": last["target"],
                    "opened_by": "demande", "created_at": REAL["at"], "rules_sha256": "0" * 64,
                    "package_manifest": "deliverables/package_manifest.json",
                    "recalculate": True, "uncommitted": 2},
        "baseline": {"commit": "a" * 40, "known": "a" * 40, "past": "NEVER_CHECKED_BEFORE_G11_2"},
        "remote": {"github": {"at": REAL["at"], "commit": "a" * 40,
                              "state": "LOCAL_SNAPSHOT_KNOWN", "remote_confirmed": True},
                   "notion": "NOT_CHECKED", "local_analysis": REAL["at"]},
        "context_stale": True}
    assert set(row) == set(cd.ROW_SHAPE)
    return {**state, "closed_before": [], "restore_id": "essai",
            "destination_freshness": "NOT_CHECKED", "project_error": {**DELIVERY, "before": REAL}}


def places(value: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    if path and path[-1] not in {"schema", "project_id", "repositories"}:
        yield path
    if isinstance(value, dict) and path[-1:] != ("rules",):
        for key, row in value.items():
            yield from places(row, (*path, key))


def changed(state: dict[str, Any], path: tuple[Any, ...], value: Any) -> dict[str, Any]:
    state = copy.deepcopy(state)
    inside: Any = state
    for key in path[:-1]:
        inside = inside[key]
    inside[path[-1]] = value
    return state


def test_no_damage_to_a_field_stops_a_consultation_or_shows_its_content(
        two: Two) -> None:  # noqa: F811
    """Every field, each with every JSON type: said, never shown, never rewritten."""
    desk, _full, other = two  # noqa: F811
    cd.abandon_dossier(desk.reference, other, "Un dossier clos aussi")
    state, path = whole_state(desk), desk.reference / cd.STATE
    write_json(path, state, mode=0o600)
    healthy = cd.render_status(desk.reference)
    assert UNREADABLE not in healthy
    found: dict[str, list[Any]] = {}
    seen = list(places(state))
    for place in seen:
        for value in WRONG:
            write_json(path, changed(state, place, value), mode=0o600)
            raw = path.read_bytes()
            try:
                report = cd.status(desk.reference)
                texts = [str(report), cd.render_status(desk.reference),
                         cd.render_status_safely(desk.reference),
                         str(cd.mentor_status(desk.reference))]
                wrong = [text for text in texts if SECRET in text]
                told = UNREADABLE in texts[1]
                assert report["state"] == "ANALYSE_DUE" and "UNVERIFIED" not in texts[3]
                if isinstance(value, list | dict) and value and not told:
                    wrong.append("non signalé")
            except Exception as exc:  # the defect looked for: an exception nobody meant
                wrong = [type(exc).__name__]
            if wrong:
                found.setdefault(".".join(place), []).append((value, wrong[0][:60]))
            assert path.read_bytes() == raw
    assert len(seen) > 45
    # The rules are only compared; a list of names is well formed; a date is simply left out.
    assert set(found) <= {f"repositories.{REPO}.last_analysis.rules", "closed_before",
                          "project_error.at", "project_error.before.at"}, found
    assert not any("Error" in row[1] or SECRET in row[1] for rows in found.values() for row in rows)


def test_a_dossier_with_a_malformed_word_is_refused_like_any_other(desk: Desk) -> None:  # noqa: F811
    path = cd.dossier_path(desk.reference, desk.dossier["id"])
    good = read_json(path)
    words = [("level",), ("opened_by",), ("changes", 0, "change"), ("items", 0, "reasons", 0, "kind")]
    for place in words:
        for value in WRONG:
            write_json(path, changed(good, place, value), mode=0o600)
            before = everything(desk)
            assert outcome(lambda: cd.status(desk.reference)) == "REFUS", (place, value)
            assert everything(desk) == before


@pytest.mark.parametrize("remote", [None, {}, {"github": None, "notion": None}], ids=repr)
def test_nothing_known_of_the_remote_copies_is_said_the_same_way(
        desk: Desk, remote: Any) -> None:  # noqa: F811
    state = state_of(desk)
    del state["repositories"][REPO]["remote"]
    put(desk, repositories=state["repositories"])
    absent = [cd.render_status(desk.reference), cd.mentor_status(desk.reference)["repositories"]]
    state["repositories"][REPO]["remote"] = remote
    put(desk, repositories=state["repositories"])
    before = everything(desk)
    assert [cd.render_status(desk.reference),
            cd.mentor_status(desk.reference)["repositories"]] == absent
    assert absent[0] == cd.render_status_safely(desk.reference) and "NEVER_CHECKED" in absent[0]
    assert cd.status(desk.reference)["errors"] == [] and everything(desk) == before
    assert cd.prepare_reference(desk.reference, REPO, {"commit": "c" * 40})["status"] == "PREPARED"
    put(desk, repositories=state["repositories"])
    assert cd.after_restore(desk.runtime) == 1
    assert state_of(desk)["repositories"][REPO]["remote"] == {
        "github": "NOT_CHECKED_AFTER_RESTORE", "notion": "NOT_CHECKED_AFTER_RESTORE"}


def test_what_nobody_writes_there_is_not_passed_on(desk: Desk) -> None:  # noqa: F811
    """A field of another version, or added by hand: kept on disk, and not given to an agent."""
    state = whole_state(desk)
    row = state["repositories"][REPO]
    for part in (row, row["last_analysis"], row["pending"], row["last_error"],
                 row["pending"]["target"], row["remote"], row["remote"]["github"]):
        part["ajout"] = {"secret": SECRET}
    put(desk, **state)
    before = everything(desk)
    report = cd.status(desk.reference)
    assert report["pending"][0]["kind"] == "reference" and UNREADABLE not in str(report)
    for text in (report, cd.render_status(desk.reference), cd.mentor_status(desk.reference)):
        assert SECRET not in str(text)
    assert everything(desk) == before


@pytest.mark.parametrize("field, value", [
    ("remote", SECRET), ("last_error", {"reason": [SECRET]}), ("context_stale", 1)], ids=repr)
def test_an_import_takes_no_row_that_would_be_refused_afterwards(
        desk: Desk, tmp_path: Path, field: str, value: Any) -> None:  # noqa: F811
    source, project = tmp_path / "export.json", tmp_path / "neuf"
    cd.export_project(desk.reference, source)
    envelope = read_json(source)
    del envelope["payload_sha256"]
    envelope["state"]["repositories"][REPO][field] = value
    source.unlink()
    write_json(source, {**envelope, "payload_sha256": cd._digest(envelope)}, mode=0o600)
    shutil.copytree(desk.reference, project)
    shutil.rmtree(project / cd.CHANGES)
    (project / cd.STATE).unlink(missing_ok=True)
    (project / cd.MAP).unlink(missing_ok=True)
    assert outcome(lambda: cd.import_project(project, source)) == "REFUS"
    assert not (project / cd.STATE).exists()
