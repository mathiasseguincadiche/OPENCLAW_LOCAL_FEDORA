"""CA-611-35 to CA-611-39: what is written wrong proves nothing, and no repair answers for another.

A mark, a date, a word or a number is read as it is written here, never by what Python makes of it.
An error keeps what it is for: a refused delivery is done again whatever came after it, and a check
only removes what it has seen. Real dossiers, deliveries, restores, imports and the real way back
(``/changement reprendre``); synthetic services and values. States are read again from the disk.
"""
from __future__ import annotations

import copy
import itertools
import json
import random
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_errors import (
    MAP_UNREADABLE,
    ROW,
    Cut,
    broken_map,
    broken_row,
    consulted,
    decided,
    delivered,  # noqa: F401
    leaves,
    refused,
    repaired_row,
    resume,
    said,
)
from test_change_dossier_inventory import two  # noqa: F401
from test_change_dossier_persistence import paths
from test_change_dossier_proofs import everything, follow, not_ended, retitled
from test_change_dossier_repository import Two, naming
from test_change_dossier_rows import changed, whole_state, wrong_repository
from test_change_dossier_saturated import fill, published
from test_change_dossier_state import REAL, SECRET, outcome, put, state_of
from test_change_missions import REPO
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)
from test_change_triggers import REPO as LINKED
from test_change_triggers import ROOT, SECOND, THIRD, approve, package, refresh

from clawfedora import change_dossier as cd
from clawfedora import change_missions
from clawfedora.project_common import read_json, write_json

# ------------------------------------------------------------------- CA-611-35

MARK = "destination_freshness"
WRONG_MARKS: dict[str, Any] = {
    "vide": "", "inconnue": "AUDIT_SYNTHETIC_18", "ancien mot": "VERIFIED_BEFORE_BACKUP",
    "mot d'un autre champ": "NEVER_CHECKED", "minuscules": "not_checked",
    "faux": False, "vrai": True, "0": 0, "1": 1, "0.0": 0.0, "liste vide": [], "liste": [SECRET],
    "objet vide": {}, "objet": {"secret": SECRET}}
marks = pytest.mark.parametrize("value", WRONG_MARKS.values(), ids=WRONG_MARKS)


def changed_mark(project: Path, value: Any = None, *, field: str = MARK,
                 absent: bool = False) -> None:
    state = read_json(project / cd.STATE)
    if absent:
        state.pop(field, None)
    else:
        state[field] = value
    write_json(project / cd.STATE, state, mode=0o600)


def closed_and_read(desk: Desk) -> str:  # noqa: F811
    """A Notion block really read, in a dossier really closed."""
    dossier = published(desk)
    for item in dossier["items"]:
        if cd.effective_state(item) in cd.OPEN_STATES:
            if item["decision"]:
                cd.decide(desk.reference, dossier["id"], item["id"], "A_EXAMINER", "Essai")
            cd.decide(desk.reference, dossier["id"], item["id"], "SANS_OBJET", "Essai")
    cd.close_dossier(desk.reference, dossier["id"], "Fini")
    assert cd.status(desk.reference)[MARK] == "READ"
    return str(dossier["id"])


def brought_in(desk: Desk, source: Path) -> None:  # noqa: F811
    """Exported, then imported in the same project, which had kept nothing."""
    cd.export_project(desk.reference, source)
    for path in (desk.reference / cd.CHANGES).glob("*.json"):
        path.unlink()
    for name in (cd.MAP, cd.STATE):
        (desk.reference / name).unlink(missing_ok=True)
    cd.import_project(desk.reference, source)


def nothing_read(desk: Desk) -> dict[str, Any]:  # noqa: F811
    """Consulted in every way: nothing passes for read, nothing is sent, nothing is written."""
    before, sent = everything(desk), desk.writes()
    report, told = cd.status(desk.reference), cd.mentor_status(desk.reference)
    texts = consulted(desk.reference)
    assert everything(desk) == before and desk.writes() == sent
    for seen in (report, told):
        assert not str(seen[MARK]).startswith(("READ", "PARTLY_READ")), seen[MARK]
        assert seen["destinations_read"] == {} and len(seen["destinations_unread"]) == 1
    assert not any(SECRET in text or "AUDIT_SYNTHETIC" in text for text in texts)
    return report


@marks
def test_a_wrong_mark_gives_back_no_reading_from_before_an_import(
        desk: Desk, tmp_path: Path, value: Any) -> None:  # noqa: F811
    """The journey of the counter-audit: one field changed, and an old reading passed for new."""
    closed_and_read(desk)
    brought_in(desk, tmp_path / "export.json")
    assert cd.UNREADABLE not in str(nothing_read(desk)["errors"])
    changed_mark(desk.reference, value)
    assert cd.UNREADABLE in str(nothing_read(desk)["errors"])


@pytest.mark.parametrize("absent", [True, False], ids=["absente", "nulle"])
def test_a_mark_that_is_not_there_says_nothing_of_what_was_imported(
        desk: Desk, tmp_path: Path, absent: bool) -> None:  # noqa: F811
    """It is no error, but the dossiers named as older than the import still are."""
    closed_and_read(desk)
    brought_in(desk, tmp_path / "export.json")
    changed_mark(desk.reference, absent=absent)
    assert cd.UNREADABLE not in str(nothing_read(desk)["errors"])


@marks
def test_a_wrong_mark_gives_back_no_reading_from_before_a_restore(
        desk: Desk, value: Any) -> None:  # noqa: F811
    """A restore that ended, then one that was cut before its dossiers were listed."""
    closed_and_read(desk)
    assert cd.after_restore(desk.runtime) == 1
    nothing_read(desk)
    good = state_of(desk)
    for cut in (False, True):
        state = copy.deepcopy(good)
        if cut:
            del state["closed_before"]
        put_whole(desk, {**state, MARK: value})
        assert cd.UNREADABLE in str(nothing_read(desk)["errors"])
        put_whole(desk, {**good, "restore_id": value if value != "" and isinstance(value, str)
                         else good["restore_id"], "closed_before": [SECRET]})
        assert cd.UNREADABLE in str(nothing_read(desk)["errors"])


def put_whole(desk: Desk, state: dict[str, Any]) -> None:  # noqa: F811
    write_json(desk.reference / cd.STATE, state, mode=0o600)


@pytest.mark.parametrize("value", ["", False, 0, 0.0, [], {}, [SECRET], 3], ids=repr)
def test_neither_does_a_wrong_number_of_restore(desk: Desk, value: Any) -> None:  # noqa: F811
    """For an open dossier too, whose own mark was not written yet."""
    dossier = published(desk)
    state: dict[str, Any] = state_of(desk) | {
        MARK: "NOT_CHECKED_AFTER_RESTORE", "restore_id": value, "closed_before": []}
    put_whole(desk, state)
    assert cd.UNREADABLE in str(nothing_read(desk)["errors"])
    assert cd._project_closure(desk.reference, dossier)["closure_possible"] is not True


@marks
def test_a_wrong_mark_forbids_the_closure(
        delivered: tuple[Path, Path], value: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    changed_mark(project, value)
    assert cd.UNREADABLE in str(cd.status(project)["errors"])
    assert cd.UNREADABLE in cd.render_status(project) and cd.UNREADABLE in refused(project)
    resume(project)  # looking again repairs nothing here
    refused(project)
    changed_mark(project, "NOT_CHECKED")
    identifier = cd.list_dossiers(project)[0]["id"]
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


@pytest.mark.parametrize("value", [
    "absente", None, "NOT_CHECKED", "NOT_CHECKED_AFTER_RESTORE", "NOT_CHECKED_AFTER_IMPORT"],
    ids=repr)
def test_every_mark_that_was_ever_written_still_lets_a_dossier_be_closed(
        delivered: tuple[Path, Path], value: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    state = read_json(project / cd.STATE)
    write_json(project / cd.STATE, state | {"closed_before": []}, mode=0o600)
    changed_mark(project, value, absent=value == "absente")
    assert cd.status(project)["errors"] == []
    identifier = cd.list_dossiers(project)[0]["id"]
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


@marks
def test_a_wrong_mark_is_said_beside_a_full_dossier(two: Two, value: Any) -> None:  # noqa: F811
    """Two dossiers, one of them full, restored: one destination is read again, then the mark."""
    desk, full, other = two  # noqa: F811
    unread = cd.status(desk.reference)["destinations_unread"]
    assert len(unread) == 2
    changed_mark(desk.reference, value)
    before = everything(desk)
    report = cd.status(desk.reference)
    assert cd.UNREADABLE in str(report["errors"]) and report["destinations_unread"] == unread
    assert report["destinations_read"] == {} and everything(desk) == before
    for identifier in (full, other):  # a mark says nothing of whose dossier it is
        assert cd.abandon_dossier(desk.reference, identifier, "Fin")["closed"]


# ------------------------------------------------------------------- CA-611-36

IMPOSSIBLE = [
    "2027-99-99T99:99:99Z", "2027-01-02T00:00:00+99:99", "2027-13-01T00:00:00Z",
    "2027-00-10T00:00:00Z", "2027-02-29T00:00:00Z", "2027-04-31T00:00:00Z", "2027-01-00T00:00:00Z",
    "0000-01-01T00:00:00Z", "2027-01-02T24:00:00Z", "2027-01-02T00:60:00Z", "2027-01-02T00:00:60Z",
    "2027-01-02T00:00:00+24:00", "2027-01-02T00:00:00+00:60", "2027-01-02T00:00:00-00:99",
    "2027-01-02T00:00:00", "2027-01-02", "2027-W01-1T00:00:00Z", "20270102T000000Z",
    "2027-01-02 00:00:00Z", "2027-01-02T00:00:00.Z", "2027-01-02T00:00:00Z ", "2027-01-02T00:00:00ZZ",
    "2027-01-02T00:00:00Z\n", "٢٠٢٧-01-02T00:00:00Z", "", "hier", 20270102, True, ["2027"], {}]
POSSIBLE = [
    "2027-01-02T00:00:00Z", "2027-01-02T00:00:00+00:00", "2026-12-31T23:59:59.123456+00:00",
    "2026-12-31T23:59:59.1Z", "2028-02-29T12:00:00Z", "1999-01-01T00:00:00Z", "2099-12-31T23:59:59Z",
    "2027-01-02T00:00:00+05:45", "2027-01-02T00:00:00-11:00"]


def test_a_date_that_does_not_exist_proves_nothing(two: Two) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    last = wrong_repository(desk, full)
    for value in IMPOSSIBLE:
        follow(desk, named={**last, "at": value})
        not_ended(desk, full)
        assert cd.UNREADABLE in str(cd.status(desk.reference)["errors"]), value
    assert cd.load_dossier(desk.reference, other)["id"] == other


@pytest.mark.parametrize("value", IMPOSSIBLE[:2])
def test_the_full_dossier_of_the_counter_audit(desk: Desk, value: str) -> None:  # noqa: F811
    """15 999 990 bytes under the wrong repository, and a proof that could not have been written."""
    dossier = published(desk)
    full = dossier["id"]
    assert len(fill(desk, dossier, cd.MAX_FILE_BYTES - 10, compact=True)) == 15_999_990
    cd.after_restore(desk.runtime)
    last = wrong_repository(desk, full)
    follow(desk, named={**last, "at": value})
    not_ended(desk, full)
    naming(paths(desk, full)[0], REPO)
    follow(desk, real=last, named=None)
    assert cd.abandon_dossier(desk.reference, full, "Fin")["source"]["repository"] == REPO


@pytest.mark.parametrize("value", POSSIBLE)
def test_every_real_date_still_proves(two: Two, value: str) -> None:  # noqa: F811
    """Past or future: the clock of this machine says nothing of whose dossier it is."""
    desk, full, _other = two  # noqa: F811
    last = state_of(desk)["repositories"][REPO]["last_analysis"]
    follow(desk, real={**last, "at": value})
    retitled(desk, full)
    assert cd.status(desk.reference)["repositories"][REPO]["last_analysis"]["at"] == value
    assert cd.abandon_dossier(desk.reference, full, "Fin")["closed"]["state"] == "ABANDONNE"


def sound_state(desk: Desk) -> dict[str, Any]:  # noqa: F811
    """Every field of the state, with values that this software really writes, and no error."""
    return {**whole_state(desk), "project_error": None, "restore_id": None}


def test_no_field_takes_an_impossible_date_or_a_word_that_nobody_writes(
        desk: Desk) -> None:  # noqa: F811
    state = sound_state(desk)
    put_whole(desk, state)
    assert cd.UNREADABLE not in str(cd.status(desk.reference)["errors"])
    found = {"date": 0, "mot": 0}
    for place in leaves(state):
        value: Any = state
        for key in place:
            value = value[key]
        kind = "date" if str(value).startswith("202") and "T" in value else "mot"
        if kind == "mot" and not (value.isupper() or place[-1] in {"kind", "opened_by"}):
            continue
        found[kind] += 1
        for wrong in IMPOSSIBLE[:2] if kind == "date" else ("AUDIT_SYNTHETIC_18", "VERIFIEE"):
            put_whole(desk, changed(state, place, wrong))
            before = everything(desk)
            texts = consulted(desk.reference)
            assert all(cd.UNREADABLE in text for text in texts[:2]), (place, wrong)
            assert not any(str(wrong) in text for text in texts if wrong != "VERIFIEE"), place
            assert everything(desk) == before
    assert found["date"] >= 5 and found["mot"] >= 6


@pytest.mark.parametrize("remote", [
    *({"github": {"at": REAL["at"], "commit": "a" * 40, "state": word}} for word in (
        "INITIAL_SNAPSHOT_ONLY", "LOCAL_SNAPSHOT_KNOWN", "LOCAL_SNAPSHOT_AFTER_RESTORE",
        "LOCAL_SNAPSHOT_AFTER_IMPORT")),
    *({"github": word, "notion": word.replace("NEVER", "NOT")} for word in (
        "NEVER_CHECKED", "NOT_CHECKED_AFTER_RESTORE")), {"notion": "NOT_CHECKED_AFTER_IMPORT"}],
    ids=lambda row: str(list(row.values())[0])[-34:])
def test_every_word_that_was_ever_written_is_still_read(
        desk: Desk, remote: dict[str, Any]) -> None:  # noqa: F811
    state = sound_state(desk)
    state["repositories"][REPO]["remote"] = remote
    put_whole(desk, state)
    assert cd.UNREADABLE not in str(cd.status(desk.reference)["errors"])
    assert cd.status(desk.reference)["repositories"][REPO]["remote"] == remote


@pytest.mark.parametrize("value", [IMPOSSIBLE[0], IMPOSSIBLE[1], "hier", SECRET], ids=repr)
def test_a_reading_at_an_impossible_moment_is_no_reading(
        desk: Desk, value: str) -> None:  # noqa: F811
    """Freshness rests on this date: a dossier that carries another text is refused, not read."""
    dossier = published(desk)
    path = cd.dossier_path(desk.reference, dossier["id"])
    good = read_json(path)
    row = next(row for item in good["items"] for row in item.get("destinations", [])
               if row.get("observed_at"))
    for real in POSSIBLE:
        row["observed_at"] = real
        write_json(path, good, mode=0o600)
        assert cd.status(desk.reference)[MARK] == "READ"
    row["observed_at"] = value
    write_json(path, good, mode=0o600)
    before = everything(desk)
    assert outcome(lambda: cd.status(desk.reference)) == "REFUS"
    assert value not in cd.render_status_safely(desk.reference)
    assert everything(desk) == before


def test_the_date_of_an_error_is_shown_only_if_it_is_one(desk: Desk) -> None:  # noqa: F811
    for value in (SECRET, IMPOSSIBLE[0], 3):
        put(desk, project_error={**REAL, "at": value})
        assert "carte illisible" in str(cd.status(desk.reference)["errors"])
        assert not any(str(value) in text for text in consulted(desk.reference) if value != 3)


# ------------------------------------------------------------------- CA-611-37

OLD_UNREADABLE: dict[str, Any] = {
    "texte": SECRET, "liste": [SECRET], "objet": {"secret": SECRET}, "faux": False,
    "motif": {**REAL, "reason": [SECRET]}}


def manifest_of(project: Path) -> Path:
    return project / "deliverables/package_manifest.json"


def second_delivery(project: Path, version: str = "18") -> tuple[str, Callable[[], int]]:
    """Another delivery, approved, whose manifest is damaged and refused; its fingerprint, and the
    repair."""
    first = read_json(project / cd.STATE)["repositories"][LINKED]["last_analysis"]["target"]
    aggregate, path = package(project, {"VERSION": version}), manifest_of(project)
    approve(project)
    assert aggregate != first["delivery"]
    good = path.read_bytes()
    write_json(path, read_json(path) | {"aggregate_sha256": "0" * 64})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "ERROR"
    assert refused_deliveries(project) == 1
    return aggregate, lambda: path.write_bytes(good)


def chain(project: Path) -> list[Any]:
    """Every error kept, one behind the other, as it is on the disk."""
    found, error = [], read_json(project / cd.STATE)["project_error"]
    while isinstance(error, dict):
        found.append(error)
        error = error.get("before")
    return [*found, *([] if error is None else [error])]


def refused_deliveries(project: Path) -> int:
    return sum(isinstance(row, dict) and row.get("scope") == "delivery" for row in chain(project))


def analysed_delivery(project: Path) -> Any:
    last = read_json(project / cd.STATE)["repositories"][LINKED]["last_analysis"]
    return last["target"].get("delivery")


def done_again(project: Path, aggregate: str, looks: int = 1) -> None:
    """Resumed: that very delivery is analysed, once, and nothing else is opened afterwards."""
    for _ in range(looks):
        resume(project)
    assert analysed_delivery(project) == aggregate
    assert refused_deliveries(project) == 0
    names = [row["id"] for row in cd.list_dossiers(project)]
    resume(project)
    assert [row["id"] for row in cd.list_dossiers(project)] == names
    assert analysed_delivery(project) == aggregate


@pytest.mark.parametrize("old", OLD_UNREADABLE.values(), ids=OLD_UNREADABLE)
def test_a_refused_delivery_survives_an_error_nobody_can_read_and_another_one(
        delivered: tuple[Path, Path], old: Any) -> None:  # noqa: F811
    """The journey of the counter-audit, step by step."""
    _runtime, project = delivered
    first = analysed_delivery(project)
    assert first is not None
    changed_mark(project, old, field="project_error")
    aggregate, repair = second_delivery(project)
    good = broken_row(project)
    for _ in range(3):
        resume(project)
        assert refused_deliveries(project) == 1 and ROW in str(said(project))
    repair()
    repaired_row(project, good)
    refused(project)
    assert resume(project)["results"][0]["status"] == "ANALYSED"
    done_again(project, aggregate, looks=0)
    assert chain(project)[-1] == old and cd.UNREADABLE in refused(project)


EVENTS = ("livraison", "ligne", "autre", "restauration", "carte")


@pytest.mark.parametrize("old", [None, [SECRET]], ids=["rien avant", "illisible avant"])
@pytest.mark.parametrize("order", [
    ("livraison",), *itertools.permutations(("livraison", "ligne")),
    *itertools.permutations(("livraison", "ligne", "autre")),
    *itertools.permutations(("livraison", "restauration", "autre")),
    ("livraison", "ligne", "autre", "carte", "restauration", "ligne", "autre")], ids="-".join)
def test_a_refused_delivery_is_done_again_whatever_the_order(
        delivered: tuple[Path, Path], order: tuple[str, ...], old: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    changed_mark(project, old, field="project_error")
    words = {"ligne": ROW, "autre": "disque plein", "carte": MAP_UNREADABLE,
             "restauration": cd.RESTORE_FAILED + "essai"}
    repair: Any = None
    for event in order * 2:  # said twice: nothing more is kept
        if event != "livraison":
            cd._record_project_error(project, words[event])
        elif repair is None:
            aggregate, repair = second_delivery(project)
        else:
            cd.prepare_delivery_safely(ROOT, project)
        assert all(words[name] in str(said(project)) for name in {event} - {"livraison"})
    assert refused_deliveries(project) == 1 and len(chain(project)) <= 5
    repair()
    # A restore is finished first and asks for the context; the delivery comes right after it.
    done_again(project, aggregate, looks=1 + ("restauration" in order))
    left = str(said(project))
    assert cd.RESTORE_FAILED not in left
    assert ("disque plein" in left) is ("autre" in order)
    assert old is None or chain(project)[-1] == old


def test_an_error_nobody_can_read_before_it_does_not_hide_the_delivery(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """The refusal is known behind what was damaged afterwards."""
    _runtime, project = delivered
    aggregate, repair = second_delivery(project)
    hidden = {**REAL, "reason": [SECRET], "before": chain(project)[0]}
    changed_mark(project, hidden, field="project_error")
    repair()
    resume(project)
    assert analysed_delivery(project) == aggregate
    names = [row["id"] for row in cd.list_dossiers(project)]
    raw = (project / cd.STATE).read_bytes()
    resume(project)
    assert [row["id"] for row in cd.list_dossiers(project)] == names
    assert (project / cd.STATE).read_bytes() == raw  # nothing is prepared again at each look
    assert chain(project)[0]["reason"] == [SECRET]  # kept as it is: it still forbids the closure
    refused(project)


@pytest.mark.parametrize("between", ["commit", "recalcul", "restauration"])
def test_another_analysis_does_not_answer_for_a_refused_delivery(
        delivered: tuple[Path, Path], between: str) -> None:  # noqa: F811
    """A commit analysed, or a context made again, says nothing of a delivery nobody has read."""
    runtime, project = delivered
    aggregate, repair = second_delivery(project)
    if between == "commit":
        assert refresh(runtime, project, THIRD)["change_analysis"]["status"] != "ERROR"
    else:
        if between == "restauration":
            assert cd.after_restore(runtime) == 1
        else:
            state = read_json(project / cd.STATE)
            state["repositories"][LINKED]["context_stale"] = True
            write_json(project / cd.STATE, state, mode=0o600)
        resume(project)
    assert analysed_delivery(project) != aggregate
    assert refused_deliveries(project) == 1
    refused(project)
    repair()
    done_again(project, aggregate)


def test_a_delivery_refused_during_the_analysis_of_the_one_before_it_is_kept(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    second = package(project, {"VERSION": "18"})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    original = cd._delivery_after
    later: list[tuple[str, Callable[[], int]]] = []

    def meanwhile(*args: Any, **options: Any) -> Any:
        result = original(*args, **options)
        if not later:
            later.append(second_delivery(project, "19"))
        return result

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_delivery_after", meanwhile)
        cd.process_delivery_safely(ROOT, project)
    assert analysed_delivery(project) == second
    assert refused_deliveries(project) == 1
    aggregate, repair = later[0]
    repair()
    done_again(project, aggregate)


@pytest.mark.parametrize("ended", [False, True], ids=["préparée", "déjà analysée"])
def test_a_delivery_prepared_during_the_analysis_of_the_one_before_it_is_not_lost(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        ended: bool) -> None:
    """It used to go without any error: the project then looked up to date."""
    _runtime, project = delivered
    package(project, {"VERSION": "18"})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    original = cd._delivery_after
    later: list[str] = []

    def meanwhile(*args: Any, **options: Any) -> Any:
        result = original(*args, **options)
        if not later:
            later.append(package(project, {"VERSION": "19"}))
            assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
            if ended:
                cd.process_delivery_safely(ROOT, project)
        return result

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_delivery_after", meanwhile)
        cd.process_delivery_safely(ROOT, project)
    assert ended or cd.status(project)["state"] == "ANALYSE_DUE"
    done_again(project, later[0], looks=int(not ended))
    assert len(cd.list_dossiers(project)) == 1


@pytest.mark.parametrize("other", ["commit", "recalcul"])
def test_nothing_takes_the_place_of_a_delivery_that_waits(
        delivered: tuple[Path, Path], other: str) -> None:  # noqa: F811
    """Prepared between two locks of another look: it is analysed, and the other comes after it."""
    _runtime, project = delivered
    aggregate = package(project, {"VERSION": "18"})
    waiting = cd.prepare_delivery_safely(ROOT, project)["pending"]
    found = cd.prepare_reference(project, LINKED, {"commit": SECOND}) if other == "commit" \
        else cd.prepare_context_recalculation(project, LINKED)
    assert found["status"] == "PENDING" and found["pending"] == waiting
    assert read_json(project / cd.STATE)["repositories"][LINKED]["pending"] == waiting
    done_again(project, aggregate)


def test_a_delivery_done_normally_takes_its_own_error_away(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Refused, repaired, then validated again without the way back: nothing is left to do."""
    _runtime, project = delivered
    aggregate, repair = second_delivery(project)
    repair()
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    assert cd.process_delivery_safely(ROOT, project)["results"][0]["status"] == "ANALYSED"
    assert chain(project) == [] and analysed_delivery(project) == aggregate
    assert cd.close_dossier(project, decided(project), "Fini")["closed"]["state"] == "CLOS"


def test_errors_near_the_limit_keep_the_delivery_and_what_was_written(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    changed_mark(project, [SECRET], field="project_error")
    aggregate, repair = second_delivery(project)
    path = project / cd.STATE
    dossiers = {row: row.read_bytes() for row in (project / cd.CHANGES).glob("chg-*.json")}
    with monkeypatch.context() as patched:
        patched.setattr(cd, "MAX_FILE_BYTES", path.stat().st_size + 1500)
        for number in range(40):
            raw = path.read_bytes()
            try:
                cd._record_project_error(project, f"erreur synthétique {number} " + "x" * 200)
            except cd.FullError:
                assert path.read_bytes() == raw
            assert path.stat().st_size <= cd.MAX_FILE_BYTES and refused_deliveries(project) == 1
    assert {row: row.read_bytes() for row in dossiers} == dossiers
    repair()
    done_again(project, aggregate)
    assert chain(project)[-1] == [SECRET]


@pytest.mark.parametrize("seed", range(10))
def test_no_refused_delivery_is_forgotten_whatever_happens(
        delivered: tuple[Path, Path], seed: int) -> None:  # noqa: F811
    """Deliveries refused and repaired among errors, commits, restores and looks: until the last
    one is analysed, the project says so, and no closure is possible."""
    chance = random.Random(seed)
    runtime, project = delivered
    good_map, good_row = (project / cd.MAP).read_bytes(), None
    wanted, repair, version, others = analysed_delivery(project), None, 20, set()
    commits = [SECOND, THIRD]
    old = chance.choice([None, [SECRET]])
    changed_mark(project, old, field="project_error")
    for _step in range(25):
        action = chance.choice(["livraison", "réparer", "ligne", "carte", "autre", "commit",
                                "restauration", "reprise", "reprise", "reprise"])
        if action == "livraison" and repair is None and good_row is None:
            version += 1
            wanted, repair = second_delivery(project, str(version))
        elif action == "réparer" and repair is not None:
            repair()
            repair = None
        elif action == "ligne":
            if good_row is None:
                good_row = broken_row(project)
            else:
                repaired_row(project, good_row)
                good_row = None
        elif action == "carte":
            (project / cd.MAP).write_bytes(good_map if chance.random() < 0.5 else b"{")
        elif action == "autre":
            others.add(reason := f"erreur synthétique {chance.randrange(3)}")
            cd._record_project_error(project, reason)
        elif action == "commit" and commits and good_row is None:
            refresh(runtime, project, commits.pop(0))
        elif action == "restauration" and good_row is None:
            cd.after_restore(runtime)
        elif action == "reprise":
            resume(project)
        if good_row is None:
            assert analysed_delivery(project) == wanted or refused_deliveries(project) == 1
        text = str(said(project))
        assert all(reason in text for reason in others), (action, others, text)
        assert old is None or chain(project)[-1] == old
        assert len(chain(project)) <= cd.MAX_CAUSES + 3
    if good_row is not None:
        repaired_row(project, good_row)
    (project / cd.MAP).write_bytes(good_map)
    if repair is not None:
        repair()
    done_again(project, wanted, looks=2)


# ------------------------------------------------------------------- CA-611-38

AHEAD = "disque plein"
BEHIND: dict[str, tuple[str, Any]] = {  # what is readable before the map, and what is behind it
    "seule": ("", None), "derrière une autre": (AHEAD, None),
    "devant l'illisible": ("", [SECRET]), "entre les deux": (AHEAD, [SECRET])}
places = pytest.mark.parametrize("place", BEHIND)


def map_error(project: Path, place: str) -> None:
    """The map was refused, and is repaired: its error is there, in that place."""
    good = broken_map(project)
    (project / cd.MAP).write_bytes(good)
    ahead, old = BEHIND[place]
    state = read_json(project / cd.STATE)
    error = {**state["project_error"], **({} if old is None else {"before": old})}
    state["project_error"] = {**REAL, "reason": ahead, "before": error} if ahead else error
    write_json(project / cd.STATE, state, mode=0o600)


def during(monkeypatch: pytest.MonkeyPatch, project: Path, event: Callable[[], Any]) -> None:
    """Resumed, with that event after the errors were read and before the lock that removes them."""
    def meanwhile(_project: Path) -> list[dict[str, Any]]:
        event()
        return []

    with monkeypatch.context() as patched:
        patched.setattr(change_missions, "collect_pending", meanwhile)
        resume(project)


def then_leaves(project: Path, place: str) -> None:
    """Nothing new since: the next look removes it, and it alone."""
    ahead, old = BEHIND[place]
    assert MAP_UNREADABLE in str(said(project))
    resume(project)
    assert MAP_UNREADABLE not in str(said(project))
    assert (ahead in said(project)) is bool(ahead)
    assert old is None or chain(project)[-1] == old


@places
@pytest.mark.parametrize("clock", ["qui avance", "arrêtée", "qui recule"])
def test_a_new_occurrence_is_not_removed_by_an_older_check(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str, clock: str) -> None:
    """Wherever it is kept, and whatever the clock says."""
    _runtime, project = delivered
    if clock != "qui avance":
        monkeypatch.setattr(cd, "now", lambda: "2027-01-02T00:00:00+00:00")
    map_error(project, place)
    if clock == "qui recule":
        monkeypatch.setattr(cd, "now", lambda: "2019-01-01T00:00:00+00:00")
    during(monkeypatch, project, lambda: cd._record_project_error(project, MAP_UNREADABLE))
    then_leaves(project, place)


@places
def test_a_map_damaged_then_repaired_during_the_look_is_looked_at_once_more(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str) -> None:
    _runtime, project = delivered
    map_error(project, place)
    good = (project / cd.MAP).read_bytes()

    def event() -> None:
        (project / cd.MAP).write_text("{", encoding="utf-8")
        with pytest.raises(cd.ChangeError) as caught:
            cd.prepare_reference(project, LINKED, {"commit": SECOND})
        cd._record_project_error(project, str(caught.value))
        (project / cd.MAP).write_bytes(good)

    during(monkeypatch, project, event)
    then_leaves(project, place)


@places
def test_a_map_still_damaged_keeps_its_error(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str) -> None:
    _runtime, project = delivered
    map_error(project, place)
    good = (project / cd.MAP).read_bytes()
    during(monkeypatch, project, lambda: (project / cd.MAP).write_text("{", encoding="utf-8"))
    resume(project)
    assert MAP_UNREADABLE in str(said(project))
    (project / cd.MAP).write_bytes(good)
    then_leaves(project, place)


@places
def test_an_independent_error_met_meanwhile_stays_when_the_map_leaves(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str) -> None:
    _runtime, project = delivered
    map_error(project, place)
    during(monkeypatch, project, lambda: cd._record_project_error(project, "erreur nouvelle"))
    assert "erreur nouvelle" in str(said(project))
    resume(project)
    assert "erreur nouvelle" in str(said(project))
    refused(project)


@pytest.mark.parametrize("moment", ["avant", "après"])
@places
def test_a_cut_while_a_new_occurrence_is_written(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str, moment: str) -> None:
    """The occurrence is there or it is not; the next look goes by what the disk says."""
    _runtime, project = delivered
    map_error(project, place)
    raw, original = (project / cd.STATE).read_bytes(), cd._write

    def cut(path: Path, *args: Any, **options: Any) -> None:
        if moment == "après":
            original(path, *args, **options)
        raise Cut

    def event() -> None:
        with monkeypatch.context() as patched, pytest.raises(Cut):
            patched.setattr(cd, "_write", cut)
            cd._record_project_error(project, MAP_UNREADABLE)
        assert ((project / cd.STATE).read_bytes() == raw) is (moment == "avant")

    during(monkeypatch, project, event)
    if moment == "avant":
        assert MAP_UNREADABLE not in str(said(project))
    else:
        then_leaves(project, place)


def test_another_process_really_says_it_again_during_the_look(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Two real processes, and the real lock between them."""
    _runtime, project = delivered
    map_error(project, "entre les deux")
    code = ("import sys; from pathlib import Path; from clawfedora import change_dossier as cd; "
            "cd._record_project_error(Path(sys.argv[1]), sys.argv[2])")
    during(monkeypatch, project, lambda: subprocess.run(
        [sys.executable, "-c", code, str(project), MAP_UNREADABLE], check=True, timeout=60))
    then_leaves(project, "entre les deux")


def test_a_delivery_refused_while_an_older_manifest_is_being_read_is_kept(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Two threads and the real lock: what was read before a refusal does not remove it."""
    _runtime, project = delivered
    package(project, {"VERSION": "18"})
    original = cd._package_records
    other: list[threading.Thread] = []

    def meanwhile(package_: dict[str, Any]) -> Any:
        if not other:
            other.append(threading.Thread(target=cd._record_project_error, args=(
                project, "livraison suivante refusée"), kwargs={"scope": "delivery"}))
            other[0].start()
            other[0].join(0.3)
        return original(package_)

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_package_records", meanwhile)
        assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
        other[0].join(10)
    assert refused_deliveries(project) == 1


def test_saying_the_same_thing_again_takes_no_room(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    monkeypatch.setattr(cd, "now", lambda: "2027-01-02T00:00:00+00:00")
    map_error(project, "entre les deux")
    sizes = set()
    for _ in range(30):
        cd._record_project_error(project, MAP_UNREADABLE)
        sizes.add((project / cd.STATE).stat().st_size)
    assert len(sizes) == 1 and len(chain(project)) == 3


# ------------------------------------------------------------------- CA-611-39

NO_SCHEMA: dict[str, Any] = {
    "vrai": True, "faux": False, "1.0": 1.0, "0": 0, "-1": -1, "2": 2, "texte": "1", "nul": None,
    "objet": {}, "liste": [1]}


@pytest.mark.parametrize("name", [*NO_SCHEMA, "absent"])
def test_a_map_whose_number_is_none_is_not_a_repaired_one(
        delivered: tuple[Path, Path], name: str) -> None:  # noqa: F811
    _runtime, project = delivered
    good = broken_map(project)
    value = read_json_bytes(good)
    if name == "absent":
        del value["schema"]
    else:
        value["schema"] = NO_SCHEMA[name]
    write_json(project / cd.MAP, value)
    raw = (project / cd.MAP).read_bytes()
    for _ in range(2):
        assert resume(project)["status"] == "ERROR"
        assert len(said(project)) == 1 and "carte documentaire" in said(project)[0]
        assert "CARTE_ILLISIBLE" in str(cd.status(project)["stale"])
        refused(project)
    assert (project / cd.MAP).read_bytes() == raw
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert said(project) == []
    identifier = cd.list_dossiers(project)[0]["id"]
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


def read_json_bytes(raw: bytes) -> dict[str, Any]:

    return dict(json.loads(raw))


def test_a_project_that_never_had_a_map_is_not_asked_for_one(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    (project / cd.MAP).unlink()
    assert resume(project)["results"][0]["status"] != "ERROR" and said(project) == []


@pytest.mark.parametrize("value", [True, 1.0], ids=repr)
def test_an_import_and_the_files_of_a_full_dossier_ask_for_the_same_number(
        two: Two, tmp_path: Path, value: Any) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    for path in (desk.reference / cd.CHANGES / cd.REGISTER, paths(desk, full)[1]):
        good = path.read_bytes()
        write_json(path, read_json(path) | {"schema": value}, mode=0o600)
        assert outcome(lambda: cd.load_dossier(desk.reference, full)) == "REFUS"
        path.write_bytes(good)
    assert cd.load_dossier(desk.reference, full)["id"] == full
    source = tmp_path / "export.json"
    cd.export_project(desk.reference, source)
    envelope = read_json(source)
    del envelope["payload_sha256"]
    envelope["documentary_map"]["schema"] = value
    source.unlink()
    write_json(source, {**envelope, "payload_sha256": cd._digest(envelope)}, mode=0o600)
    before = everything(desk)
    with pytest.raises(cd.SchemaError, match="carte documentaire d'import invalide"):
        cd.import_project(desk.reference, source)
    assert everything(desk) == before
