"""CA-611-16 to CA-611-18: what is kept on disk is enough to know what is true, and nothing else.

Every state is read again from the files. Real dossiers, codes and receipts; synthetic GitHub
and Notion on loopback.
"""
from __future__ import annotations

import contextlib
import copy
import json
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_change_destinations_read import FIRST_PLACE, SECOND_PLACE
from test_change_destinations_read import closed as close
from test_change_destinations_read import published as three_places
from test_change_dossier_saturated import LIMIT, fill, interrupted, neighbour, published
from test_change_missions import README, REPO, ROOT
from test_change_publications import (
    Desk,
    Killed,
    _destination,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora import lifecycle
from clawfedora.document_states import FolderState
from clawfedora.project_common import read_json, serialize_json, write_json


def paths(desk: Desk, identifier: str) -> tuple[Path, Path]:  # noqa: F811
    path = cd.dossier_path(desk.reference, identifier)
    return path, path.with_name(f"suite-{path.name}")


def restored_full(desk: Desk) -> str:  # noqa: F811
    """The dossier of the counter-audit: 15 999 990 bytes, a proven page, then a restore."""
    dossier = published(desk)
    before = fill(desk, dossier, 15_999_990, compact=True)
    assert cd.after_restore(desk.runtime) == 1
    path, beside = paths(desk, dossier["id"])
    assert path.read_bytes() == before and beside.is_file()
    assert _destination(desk, dossier["id"])["recheck"]
    return str(dossier["id"])


def freshness(desk: Desk) -> tuple[str, int]:  # noqa: F811
    report = cd.status(desk.reference)
    assert cd.mentor_status(desk.reference)["destination_freshness"] == \
        report["destination_freshness"]
    return report["destination_freshness"], len(report["destinations_unread"])


OLD = ("NOT_CHECKED_AFTER_RESTORE", 1)


# ------------------------------------------------------------------- CA-611-16

def test_an_ordinary_dossier_keeps_nothing_beside(desk: Desk) -> None:  # noqa: F811
    published(desk)
    cd.after_restore(desk.runtime)
    cd.catch_up_safely(desk.reference, ROOT)
    names = {path.name for path in (desk.reference / cd.CHANGES).glob("*.json")}
    assert names == {f"{desk.dossier['id']}.json"}


def test_another_layout_of_the_same_content_changes_nothing(desk: Desk) -> None:  # noqa: F811
    identifier = restored_full(desk)
    path, beside = paths(desk, identifier)
    path.write_bytes(path.read_bytes() + b"\n")
    beside.write_bytes(serialize_json(read_json(beside), compact=True) + b" \n")
    assert _destination(desk, identifier)["recheck"] and freshness(desk) == OLD
    cd.abandon_dossier(desk.reference, identifier, "Fin")
    path.write_bytes(path.read_bytes() + b"\n")
    assert cd.load_dossier(desk.reference, identifier)["closed"]["state"] == "ABANDONNE"


@pytest.mark.parametrize("damage", ["saut-de-ligne", "suite-absente", "suite-ancienne"])
def test_the_journeys_of_the_counter_audit(desk: Desk, damage: str) -> None:  # noqa: F811
    """Refused or prudent, but never read again nor open again. No word of how it is done."""
    identifier = restored_full(desk)
    path, beside = paths(desk, identifier)
    if damage == "saut-de-ligne":
        path.write_bytes(path.read_bytes() + b"\n")
    elif damage == "suite-absente":
        beside.unlink()
    else:
        before = beside.read_bytes()
        cd.abandon_dossier(desk.reference, identifier, "Fin")
        beside.write_bytes(before)
        with contextlib.suppress(cd.SchemaError):
            assert cd.load_dossier(desk.reference, identifier)["closed"]
    report = cd.status(desk.reference)
    assert report["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert report["destinations_read"] == {}
    assert report["errors"] or report["destinations_unread"]
    sent = desk.writes()
    cd.abandon_dossier(desk.reference, identifier, "Fin")  # and at 16 MB, it can still be ended
    assert cd.load_dossier(desk.reference, identifier)["closed"]["state"] == "ABANDONNE"
    assert desk.writes() == sent
    assert all(row.stat().st_size <= LIMIT for row in path.parent.glob("*.json"))


def fill_small(desk: Desk, dossier: dict[str, Any], patched: pytest.MonkeyPatch,  # noqa: F811
               room: int = 0) -> None:
    """A full dossier under a lower limit: the same paths as at 16 MB, which are tried too."""
    size = max(len(serialize_json(dossier, compact=True)) + room, 6000)
    patched.setattr(cd, "MAX_FILE_BYTES", size)
    patched.setattr(cd, "_too_large", lambda _value: True)
    dossier = copy.deepcopy(dossier)
    dossier["history"].insert(0, {"at": cd.now(), "by": "operator", "action": "noter",
                                  "item": None, "previous": None, "note": ""})
    left = size - room - len(serialize_json(dossier, compact=True))
    dossier["history"][0]["note"] = "x" * max(0, left)
    write_json(cd.dossier_path(desk.reference, dossier["id"]), dossier, mode=0o600, compact=True)


def small_full(desk: Desk, patched: pytest.MonkeyPatch) -> str:  # noqa: F811
    dossier = published(desk)
    fill_small(desk, dossier, patched)
    return str(dossier["id"])


def missing(_path: Path, beside: Path, _older: bytes) -> None:
    beside.unlink()


def unreadable(_path: Path, beside: Path, _older: bytes) -> None:
    beside.write_bytes(b"{")


def foreign(_path: Path, beside: Path, _older: bytes) -> None:
    note = read_json(beside)
    note["change"]["set"]["title"] = "Autre"
    write_json(beside, note)


def older(_path: Path, beside: Path, before: bytes) -> None:
    beside.write_bytes(before)


def edited(path: Path, _beside: Path, _older: bytes) -> None:
    value = read_json(path)
    write_json(path, {**value, "title": value["title"][:-1] + "Y"}, compact=True)


def forgotten(path: Path, _beside: Path, _older: bytes) -> None:
    (path.parent / cd.REGISTER).unlink()


DAMAGES = [missing, unreadable, foreign, older, edited, forgotten]


@pytest.mark.parametrize("end", ["ouvert", "abandonne", "clos"])
@pytest.mark.parametrize("damage", DAMAGES)
def test_lost_last_states_are_said_and_never_guessed(
        desk: Desk, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        damage: Callable[[Path, Path, bytes], None], end: str) -> None:
    """Never fresh again, never open again; the others go on; a person can still end it."""
    dossier = published(desk)
    if end == "clos":
        full = neighbour(desk)
        cd.abandon_dossier(desk.reference, dossier["id"], "Place")
        fill_small(desk, cd.load_dossier(desk.reference, full), monkeypatch)
        with cd._lock(desk.reference):
            value = cd.load_dossier(desk.reference, full)
            cd._history(value, "noter", note="état de départ")
            cd._write(paths(desk, full)[0], value, required=True)
    else:
        full = dossier["id"]
        fill_small(desk, dossier, monkeypatch)
        cd.after_restore(desk.runtime)
    path, beside = paths(desk, full)
    before = beside.read_bytes()
    if damage is older and end == "ouvert":
        desk.verify("page")
    if end == "abandonne":
        cd.abandon_dossier(desk.reference, full, "Trop large")
    elif end == "clos":
        cd.close_dossier(desk.reference, full, "Fini")
    other = copy.deepcopy(read_json(path)) | {"id": f"{full}-voisin", "title": "Voisin"}
    other["history"] = []
    other["closed"] = None
    write_json(cd.dossier_path(desk.reference, other["id"]), other, mode=0o600)
    damage(path, beside, before)
    held = beside.read_bytes() if beside.is_file() else b""

    with pytest.raises(cd.SuiteError, match="Rien n'est supposé"):
        cd.load_dossier(desk.reference, full)
    report = cd.status(desk.reference)
    assert [row["dossier"] for row in report["errors"] if row.get("dossier")] == [full]
    shown = {row["id"] for row in report["dossiers"]}
    assert other["id"] in shown and full not in shown
    assert not report["fully_verified"] and report["state"] == "ANALYSE_DUE"
    assert full in cd.render_status(desk.reference)
    assert full in str(cd.mentor_status(desk.reference)["errors"])
    with pytest.raises(cd.SuiteError):
        cd.decide(desk.reference, full, "i-01", "SANS_OBJET", "Non")
    with pytest.raises(cd.SuiteError):  # a destination of unknown fate may be in it
        cp.guard_places(desk.reference, [FIRST_PLACE])
    with pytest.raises(cd.SuiteError):
        cd.export_project(desk.reference, desk.runtime / "export.json")
    cd.catch_up_safely(desk.reference, ROOT)
    with pytest.raises(cd.SuiteError):  # looking again invents nothing
        cd.load_dossier(desk.reference, full)
    cd.abandon_dossier(desk.reference, other["id"], "Le voisin reste utilisable")

    sent = desk.writes()
    ended = cd.abandon_dossier(desk.reference, full, "Derniers états perdus")
    assert cd.load_dossier(desk.reference, full) == ended
    assert ended["closed"]["state"] == "ABANDONNE" and desk.writes() == sent
    assert [row["action"] for row in ended["history"][-2:]] == [
        "derniers-etats-perdus", "abandonner"]
    if held:  # what could not be trusted is still there for a person
        assert held in [row.read_bytes() for row in path.parent.glob("ecart-*suite-*")]
    assert not [row for row in cd.status(desk.reference)["errors"] if row.get("dossier")]
    assert all(row.stat().st_size <= LIMIT for row in path.parent.glob("*.json"))


def seen_on_disk(desk: Desk, identifier: str) -> tuple[Any, ...]:  # noqa: F811
    value = cd.load_dossier(desk.reference, identifier)
    row = _destination(desk, identifier)
    return ((value["closed"] or {}).get("state"), bool(row.get("recheck")), value["level"],
            [entry["action"] for entry in value["history"]])


def whole_again(desk: Desk, identifier: str) -> None:  # noqa: F811
    cd.MAX_FILE_BYTES = LIMIT
    cd.set_level(desk.reference, identifier, "structurant", "Plus large")


STEPS: dict[str, Callable[[Desk, str], Any]] = {
    "restaurer": lambda one, _name: cd.after_restore(one.runtime),
    "relire": lambda one, _name: one.verify("page"),
    "abandonner": lambda one, name: cd.abandon_dossier(one.reference, name, "Fin"),
    "reintegrer": whole_again,
    "reparer": lambda one, name: cd.abandon_dossier(one.reference, name, "Fin"),
}


@pytest.mark.parametrize("after", [False, True], ids=["avant", "apres"])
@pytest.mark.parametrize("name", STEPS)
def test_an_interruption_leaves_the_state_before_or_the_state_after(
        opened: Any, monkeypatch: pytest.MonkeyPatch, name: str, after: bool) -> None:  # noqa: F811
    """Stopped before or after each file is written or removed, one after the other."""
    one = opened(f"arret-{name}")
    identifier = small_full(one, monkeypatch)
    if name != "restaurer":
        cd.after_restore(one.runtime)
    before, limit = seen_on_disk(one, identifier), cd.MAX_FILE_BYTES
    if name == "reparer":
        paths(one, identifier)[1].unlink()
    start = one.runtime.parent / "depart"
    shutil.copytree(one.runtime, start, symlinks=True)
    for number in range(20):
        shutil.rmtree(one.runtime)
        shutil.copytree(start, one.runtime, symlinks=True)
        cd.MAX_FILE_BYTES = limit
        with monkeypatch.context() as patched:
            count = [0]

            def stop(original: Callable[..., Any], held: list[int] = count,
                     last: int = number) -> Callable[..., Any]:
                def call(*args: Any, **kwargs: Any) -> Any:
                    held[0] += 1
                    ticket = held[0]
                    if ticket == last + 1 and not after:
                        raise Killed
                    result = original(*args, **kwargs)
                    if ticket == last + 1:
                        raise Killed
                    return result
                return call

            sent = one.writes()
            killed = False
            with patched.context() as cut:
                cut.setattr(cd, "write_json", stop(cd.write_json))
                cut.setattr(cd.Path, "unlink", stop(Path.unlink))
                try:
                    STEPS[name](one, identifier)
                except Killed:
                    killed = True
            if name == "reparer":
                with contextlib.suppress(cd.SuiteError):
                    assert cd.load_dossier(one.reference, identifier)["closed"]
                cd_state = cd.status(one.reference)
                assert cd_state["destinations_read"] == {}
            else:
                now = seen_on_disk(one, identifier)
                cd._confirm_register(one.reference)
                assert seen_on_disk(one, identifier) == now
                if name == "restaurer":
                    if number:  # the state of the project was written first
                        assert now[1] and freshness(one) == OLD
                elif killed and now != before:
                    assert now[3][:len(before[3])] == before[3] and len(now[3]) > len(before[3])
            assert one.writes() == sent
        if not killed:
            assert number >= 3
            return
    raise AssertionError("jamais arrivé au bout")


def test_reading_while_another_one_writes_never_sees_a_mixture(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    identifier = small_full(desk, monkeypatch)
    cd.after_restore(desk.runtime)
    path, _beside = paths(desk, identifier)
    stop, failures, looks = threading.Event(), [], [0]

    def read() -> None:
        while not stop.is_set():
            try:
                value = cd.load_dossier(desk.reference, identifier)
                assert next(row for item in value["items"]
                            for row in item.get("destinations", []))["recheck"]
                looks[0] += 1
            except Exception as exc:  # noqa: BLE001
                failures.append(repr(exc))

    readers = [threading.Thread(target=read) for _ in range(3)]
    for reader in readers:
        reader.start()
    small = cd.MAX_FILE_BYTES
    for turn in range(60):
        with cd._lock(desk.reference):
            value = cd.load_dossier(desk.reference, identifier)
            cd._history(value, "noter", note=str(turn))
            cd.MAX_FILE_BYTES = LIMIT if turn % 3 == 2 else small
            if turn % 3 == 0:  # full again
                value["history"][0]["note"] = value["history"][0]["note"][:-1] + str(turn % 9)
            cd._write(path, value, required=True)
            cd.MAX_FILE_BYTES = LIMIT
    stop.set()
    for reader in readers:
        reader.join()
    assert failures == [] and looks[0] > 20
    notes = [row.get("note") for row in cd.load_dossier(desk.reference, identifier)["history"]]
    assert notes[-60:] == [str(turn) for turn in range(60)]


def test_a_backup_keeps_the_pair_and_a_broken_one_is_said(
        desk: Desk, tmp_path: Path) -> None:  # noqa: F811
    identifier = restored_full(desk)
    archive = lifecycle.create_backup(desk.runtime, tmp_path / "copies")
    cd.abandon_dossier(desk.reference, identifier, "Fin")
    after = lifecycle.create_backup(desk.runtime, tmp_path / "copies")
    for number, (source, closed) in enumerate(((archive, None), (after, "ABANDONNE"))):
        root = lifecycle.restore_backup(source, tmp_path / f"copie-{number}")
        value = cd.load_dossier(root / "projects" / desk.reference.name, identifier)
        assert (value["closed"] or {}).get("state") == closed
        assert cd.status(root / "projects" / desk.reference.name)["destinations_read"] == {}
    paths(desk, identifier)[1].unlink()
    root = lifecycle.restore_backup(
        lifecycle.create_backup(desk.runtime, tmp_path / "copies"), tmp_path / "abimee")
    project = root / "projects" / desk.reference.name
    assert [row["dossier"] for row in cd.status(project)["errors"] if row.get("dossier")] == [
        identifier]


def test_an_export_carries_the_last_states_and_a_too_large_one_is_refused(
        desk: Desk, opened: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    with monkeypatch.context() as patched:
        identifier = small_full(desk, patched)
        cd.after_restore(desk.runtime)
        cd.abandon_dossier(desk.reference, identifier, "Fin")
        with pytest.raises((cd.ChangeError, ValueError)):
            cd.export_project(desk.reference, desk.runtime / "trop.json")
        assert not (desk.runtime / "trop.json").exists()
    out = desk.runtime / "export.json"
    cd.export_project(desk.reference, out)
    kept = next(row for row in read_json(out)["dossiers"] if row["id"] == identifier)
    assert kept["closed"]["state"] == "ABANDONNE"
    assert kept == cd.load_dossier(desk.reference, identifier)


@pytest.mark.parametrize("size", [15_999_800, 15_999_990, 15_999_999, 16_000_000, 16_000_001])
def test_each_operation_at_the_very_limit(desk: Desk, size: int) -> None:  # noqa: F811
    """A right success or a clear refusal; no file above the limit, nothing forgotten."""
    dossier = published(desk)
    identifier, path = dossier["id"], cd.dossier_path(desk.reference, dossier["id"])
    if size > LIMIT:
        dossier["title"] += "x" * (size - len(serialize_json(dossier, compact=True)))
        write_json(path, dossier, mode=0o600, compact=True)
        before = path.read_bytes()
        with pytest.raises(ValueError):
            cd.load_dossier(desk.reference, identifier)
        with pytest.raises(ValueError):
            cd.abandon_dossier(desk.reference, identifier, "Fin")
        assert path.read_bytes() == before
        return
    before = fill(desk, dossier, size, compact=True)
    sent = desk.writes()
    for _again in range(3):
        cd.after_restore(desk.runtime)
        assert freshness(desk) == OLD
    with pytest.raises(cd.FullError):
        cd.decide(desk.reference, identifier, desk.item()["id"], "A_EXAMINER", "x" * 400)
    with pytest.raises(cd.FullError):
        cd.set_level(desk.reference, identifier, "structurant", "x" * 400)
    cd.catch_up_safely(desk.reference, ROOT)
    desk.verify("page")
    assert cd.status(desk.reference)["destinations_unread"] == []
    with pytest.raises((cd.ChangeError, ValueError)):
        cd.export_project(desk.reference, desk.runtime / "export.json")
    old = json.loads(before)
    cd.abandon_dossier(desk.reference, identifier, "Fin")
    value = cd.load_dossier(desk.reference, identifier)
    assert value["closed"]["state"] == "ABANDONNE"
    assert value["history"][:len(old["history"])] == old["history"]
    assert value["title"] == old["title"] and desk.writes() == sent
    assert all(row.stat().st_size <= LIMIT for row in path.parent.glob("*.json"))


# ------------------------------------------------------------------- CA-611-17

@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    at = ["2026-12-31T12:00:00+00:00"]
    for module in (cd, cp):
        monkeypatch.setattr(module, "now", lambda: at[0])
    return at


@contextlib.contextmanager
def no_room_on_disk(monkeypatch: pytest.MonkeyPatch, *names: str) -> Any:
    original = cd.write_json

    def broken(path: Path, *args: Any, **kwargs: Any) -> None:
        if path.name.startswith(names):
            raise OSError("disque plein")
        original(path, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(cd, "write_json", broken)
        yield


def dated(desk: Desk, at: str, full: str, patched: pytest.MonkeyPatch) -> str:  # noqa: F811
    dossier = published(desk)
    for item in dossier["items"]:
        for row in item.get("destinations", []):
            row |= {"at": at, "observed_at": at}
    if full == "plein-16-Mo":
        fill(desk, dossier, 15_999_990, compact=True)
    elif full == "plein":
        fill_small(desk, dossier, patched)
    else:
        write_json(cd.dossier_path(desk.reference, dossier["id"]), dossier, mode=0o600)
    return str(dossier["id"])


@pytest.mark.parametrize("read_at, cut, full", [
    *[(read_at, cut, full) for full in ("ordinaire", "plein") for cut in (False, True)
      for read_at in ("2020-01-01T00:00:00+00:00", "2026-12-31T12:05:00+00:00",
                      "2099-01-01T00:00:00+00:00")],
    ("2026-12-31T12:05:00+00:00", True, "plein-16-Mo")])
def test_time_that_passes_proves_nothing(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, clock: list[str],  # noqa: F811
        read_at: str, cut: bool, full: str) -> None:
    identifier = dated(desk, read_at, full, monkeypatch)
    if cut:
        with no_room_on_disk(monkeypatch, "chg-", "suite"):
            assert cd.after_restore(desk.runtime) == 0
        assert "restauration" in str(cd.status(desk.reference)["errors"])
    else:
        assert cd.after_restore(desk.runtime) == 1
    for at in ("2026-12-31T12:00:00+00:00", "2026-12-31T12:06:00+00:00",
               "2019-01-01T00:00:00+00:00", "2100-01-01T00:00:00+00:00"):
        clock[0] = at
        assert freshness(desk) == OLD, at
        assert "à relire" in cp.render(desk.reference, identifier)
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd._load_state(desk.reference)["project_error"] is None
    assert freshness(desk) == OLD and _destination(desk, identifier)["recheck"]
    clock[0] = "2018-01-01T00:00:00+00:00"  # a real reading counts, whatever the clock says
    desk.verify("page")
    assert freshness(desk) == ("READ_AFTER_RESTORE", 0)
    clock[0] = "2101-01-01T00:00:00+00:00"
    cd.after_restore(desk.runtime)
    assert freshness(desk) == OLD


@pytest.mark.parametrize("when", ["avant-reprise", "apres-reprise"])
def test_only_what_was_really_read_again_is_recent(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, clock: list[str], when: str) -> None:  # noqa: F811
    three_places(desk)
    with no_room_on_disk(monkeypatch, "chg-"):
        cd.after_restore(desk.runtime)
    if when == "apres-reprise":
        cd.catch_up_safely(desk.reference, ROOT)
    desk.verify("page", README)
    for _again in range(2):
        report = cd.status(desk.reference)
        assert report["destination_freshness"] == "PARTLY_READ_AFTER_RESTORE"
        assert SECOND_PLACE not in report["destinations_unread"]
        assert FIRST_PLACE in report["destinations_unread"]
        assert len(report["destinations_unread"]) == 2
        cd.catch_up_safely(desk.reference, ROOT)  # finishing the marking undoes no reading


def test_a_sending_of_unknown_fate_can_be_read_before_the_marking_is_finished(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    interrupted(desk, monkeypatch)
    with no_room_on_disk(monkeypatch, "chg-"):
        cd.after_restore(desk.runtime)
    assert desk.row()["state"] == "INCERTAINE"
    sent = desk.writes()
    desk.verify()
    assert not desk.row().get("recheck") and desk.writes() == sent


def test_a_second_restore_that_fails_at_once_does_not_keep_the_first_one(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    published(desk)
    cd.after_restore(desk.runtime)
    desk.verify("page")
    assert freshness(desk) == ("READ_AFTER_RESTORE", 0)
    original, count = cd._forget_remote, [0]

    def broken(state: dict[str, Any]) -> None:
        count[0] += 1
        original(state)
        raise OSError("coupure")

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_forget_remote", broken)
        assert cd.after_restore(desk.runtime) == 0
    assert count == [1] and freshness(desk) == OLD
    cd.catch_up_safely(desk.reference, ROOT)
    assert freshness(desk) == OLD and cd._load_state(desk.reference)["project_error"] is None


@pytest.mark.parametrize("read_since", [False, True], ids=["avant", "depuis"])
def test_a_line_carried_from_a_closed_dossier_brings_only_its_readings_since(
        desk: Desk, tmp_path: Path, read_since: bool) -> None:  # noqa: F811
    """A new dossier takes over the line of a closed one: a reading of the backup stays old."""
    mission = desk.mission()
    desk.edit()
    desk.draft(mission)
    desk.forge.merge(1)
    if read_since:
        cd.after_restore(desk.runtime)
        desk.verify("page")
        desk.verify()
    close(desk)
    if not read_since:
        cd.after_restore(desk.runtime)
    (tmp_path / "vide").mkdir()
    rules, _digest = cd._documentary_inputs(desk.reference, None)
    carried = cd._carried_items(
        desk.reference, REPO, FolderState(tmp_path / "vide"), rules, {}, "a" * 64)
    rows = [row for item in carried for row in item["destinations"]]
    assert len(rows) == 2
    assert [bool(row.get("recheck")) for row in rows] == [not read_since] * 2


def test_an_unreadable_state_makes_no_reading_recent(desk: Desk) -> None:  # noqa: F811
    published(desk)
    (desk.reference / cd.STATE).write_text('{"schema": 99}', encoding="utf-8")
    assert desk.row("notion")["recheck"]


def test_a_restored_project_without_its_state_is_marked_too(desk: Desk) -> None:  # noqa: F811
    published(desk)
    (desk.reference / cd.STATE).unlink()
    assert cd.after_restore(desk.runtime) == 1
    assert freshness(desk) == OLD


# ------------------------------------------------------------------- CA-611-18

def error(desk: Desk) -> Any:  # noqa: F811
    return cd._load_state(desk.reference)["project_error"]


FULL_TAIL = f"{cd.FULL} : rien n'a été écrit"


@pytest.mark.parametrize("reason", [
    f"change-state.json {FULL_TAIL}", f"documentary-map.json {FULL_TAIL}",
    f"suites.json {FULL_TAIL}", "export trop volumineux pour être relu",
    "copie de {id}.json trop volumineux pour être relu : rien n'a été écrit",
    "{id}.json trop volumineux pour être relu : la carte est absente",
    f"chg-2020-01-01-000000000000.json {FULL_TAIL}", "carte illisible"])
def test_an_error_nothing_repaired_stays(desk: Desk, reason: str) -> None:  # noqa: F811
    published(desk)
    cd._record_project_error(desk.reference, reason.replace("{id}", desk.dossier["id"]))
    before = error(desk)
    assert cd.catch_up_safely(desk.reference, ROOT)["status"] == "CATCH_UP"
    assert error(desk) == before
    assert before["reason"] in str(cd.status(desk.reference)["errors"])
    assert before["reason"] in str(cd.mentor_status(desk.reference)["errors"])
    assert "ANALYSE_PROJET_EN_ERREUR" in str(cd._project_closure(desk.reference, desk.dossier))


@pytest.mark.parametrize("tail", ["", " ; réduire l'écart analysé, clore ou abandonner ce dossier"])
def test_the_error_of_a_full_dossier_leaves_once_its_write_is_done(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, tail: str) -> None:  # noqa: F811
    dossier = interrupted(desk, monkeypatch)
    fill(desk, dossier, LIMIT, compact=True)
    cd._record_project_error(desk.reference, f"{dossier['id']}.json {FULL_TAIL}{tail}")
    before = error(desk)
    with no_room_on_disk(monkeypatch, "suite"):
        assert cd.catch_up_safely(desk.reference, ROOT)["status"] == "ERROR"
    assert error(desk) is not None  # interrupted: nothing is cleared
    write_json(desk.reference / cd.STATE,
               cd._load_state(desk.reference) | {"project_error": None}, mode=0o600)
    cd._record_project_error(desk.reference, before["reason"])
    with monkeypatch.context() as patched:
        patched.setattr(cp, "recover", lambda _reference: [before["reason"]])
        cd.catch_up_safely(desk.reference, ROOT)
    assert error(desk)["reason"] == before["reason"]  # still refused: still said
    cd.catch_up_safely(desk.reference, ROOT)
    assert _destination(desk, dossier["id"])["receipt_state"] == "DONE"
    assert error(desk) is None


def test_an_error_that_leaves_gives_back_the_one_it_followed(desk: Desk) -> None:  # noqa: F811
    published(desk)
    cd._record_project_error(desk.reference, "carte illisible")
    cd._record_project_error(desk.reference, f"{desk.dossier['id']}.json {FULL_TAIL}")
    cd._record_project_error(desk.reference, cd.RESTORE_FAILED + "disque plein")
    said = str(cd.status(desk.reference)["errors"])
    assert "carte illisible" in said and "disque plein" in said
    cd.catch_up_safely(desk.reference, ROOT)
    assert error(desk)["reason"] == "carte illisible"


def test_a_new_error_between_the_look_and_the_lock_is_kept(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    published(desk)
    cd._record_project_error(desk.reference, f"{desk.dossier['id']}.json {FULL_TAIL}")
    seen, original, done = error(desk), cd._lock, [False]

    def raced(project: Path, **options: Any) -> Any:
        if not done[0]:
            done[0] = True
            cd._record_project_error(project, "erreur indépendante")
        return original(project, **options)

    monkeypatch.setattr(cd, "_lock", raced)
    cd._clear_full_error(desk.reference, seen, [])
    assert error(desk)["reason"] == "erreur indépendante"


def test_a_restore_error_stays_until_the_marking_is_done(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    published(desk)
    with no_room_on_disk(monkeypatch, "chg-"):
        cd.after_restore(desk.runtime)
        cd.catch_up_safely(desk.reference, ROOT)
        assert error(desk)["reason"].startswith(cd.RESTORE_FAILED)
    cd.catch_up_safely(desk.reference, ROOT)
    assert error(desk) is None and freshness(desk) == OLD
