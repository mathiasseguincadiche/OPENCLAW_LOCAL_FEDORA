"""CA-611-13 to CA-611-15: a dossier that is really full, with the real limit of 16 MB.

Real dossiers, codes, receipts and files; synthetic GitHub and Notion on loopback.
"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path
from typing import Any

import pytest
from test_change_missions import OPS, ROOT
from test_change_publications import (
    Desk,
    Killed,
    _destination,
    _kill,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora.project_common import read_json, serialize_json, write_json

LIMIT = 16_000_000


def fill(desk: Desk, dossier: dict[str, Any], size: int, *, compact: bool) -> bytes:  # noqa: F811
    """This dossier, at this very size on disk."""
    dossier = copy.deepcopy(dossier)
    dossier["history"].insert(0, {"at": cd.now(), "by": "operator", "action": "noter",
                                  "item": None, "previous": None, "note": ""})
    dossier["history"][0]["note"] = "x" * (size - len(serialize_json(dossier, compact=compact)))
    path = cd.dossier_path(desk.reference, dossier["id"])
    write_json(path, dossier, mode=0o600, compact=compact)
    assert path.stat().st_size == size <= cd.MAX_FILE_BYTES == LIMIT
    return path.read_bytes()


def neighbour(desk: Desk) -> str:  # noqa: F811
    """An ordinary dossier in the same project, with nothing left to do but be closed."""
    other = copy.deepcopy(desk.dossier)
    other["id"] += "b"
    for item in other["items"]:
        item["destinations"] = []
        item["invalidations"] = []
        item["reasons"] = [{**reason, "strict": False} for reason in item["reasons"]]
        item["decision"] = {"state": "SANS_OBJET", "at": cd.now(), "by": "operator",
                            "note": "Sans effet ici", "proof": None,
                            "context": copy.deepcopy(item["observed_context"])}
    write_json(cd.dossier_path(desk.reference, other["id"]), other, mode=0o600)
    return str(other["id"])


def published(desk: Desk) -> dict[str, Any]:  # noqa: F811
    """A Notion block sent with a code, then read again: ``VERIFIEE``."""
    desk.mission()
    desk.edit()
    assert desk.row("notion")["state"] == "VERIFIEE"
    return desk.dossier


def interrupted(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:  # noqa: F811
    """A draft really sent, whose result was never written."""
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    with monkeypatch.context() as patched:
        _kill(patched, cp, "finish", after=False)
        with pytest.raises(Killed):
            desk.approve(mission, action, code)
    return desk.dossier


def grouped(desk: Desk) -> dict[str, Any]:  # noqa: F811
    """A group whose code was accepted, stopped before the sending of its Notion block."""
    desk.mission()
    desk.do(desk.reference, "page", f"modifier {link(desk)}")
    desk.show(desk.reference, "page", "relire")
    dossier = desk.dossier
    row = next(row for item in dossier["items"] for row in item.get("destinations", []))
    assert row["state"] == "PREPAREE"
    row |= {"group_sha256": "a" * 64, "reason": "code accepté pour un ensemble, envoi à son tour"}
    return dossier


def link(desk: Desk) -> str:  # noqa: F811
    from test_change_publications import LINK

    return f"{LINK} pour {desk.line()}\nTexte corrigé"


def states_of(desk: Desk) -> dict[str, Any]:  # noqa: F811
    return cd.status(desk.reference)


# ------------------------------------------------------------------- CA-611-13

def test_repeated_restores_never_close_the_way_out(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """The journey of the counter-audit: 15 999 800 bytes, then one restore after another."""
    dossier = interrupted(desk, monkeypatch)
    other = neighbour(desk)
    fill(desk, dossier, 15_999_800, compact=False)
    history, sizes = [], []
    for _number in range(12):
        assert cd.after_restore(desk.runtime) == 1
        assert cd._load_state(desk.reference)["project_error"] is None
        full = cd.load_dossier(desk.reference, dossier["id"])
        history.append(len(full["history"]))
        sizes.append(cd.dossier_path(desk.reference, dossier["id"]).stat().st_size)
        assert _destination(desk, dossier["id"])["recheck"]
    assert len(set(history)) == 1 and len(set(sizes)) == 1  # the same warning is said once
    assert cd.abandon_dossier(desk.reference, dossier["id"], "x")["closed"]["state"] == "ABANDONNE"
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd.close_dossier(desk.reference, other, "Fini")["closed"]["state"] == "CLOS"


@pytest.mark.parametrize("room", [0, 1, 10, 192, 193, 400])
def test_a_dossier_already_full_can_be_given_up_and_loses_nothing(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, room: int) -> None:  # noqa: F811
    dossier = interrupted(desk, monkeypatch)
    sent, other = desk.writes(), neighbour(desk)
    before = fill(desk, dossier, LIMIT - room, compact=True)
    old = json.loads(before)
    assert cd.after_restore(desk.runtime) == 1
    closed = cd.abandon_dossier(desk.reference, dossier["id"], "Trop large")
    read = cd.load_dossier(desk.reference, dossier["id"])
    assert read == closed and read["closed"]["state"] == "ABANDONNE"
    assert read["closed"]["destinations_open"]  # the sending to look at is still named
    assert read["history"][:len(old["history"])] == old["history"]
    assert [row["action"] for row in read["history"][len(old["history"]):]] == [
        "destinations-a-relire", "abandonner"]
    assert {key: read[key] for key in ("title", "changes", "analyses", "source")} == {
        key: old[key] for key in ("title", "changes", "analyses", "source")}
    for path in (desk.reference / cd.CHANGES).glob("*.json"):
        assert path.stat().st_size <= LIMIT and path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(cd.ChangeError, match="clos"):
        cd.abandon_dossier(desk.reference, dossier["id"], "Encore")
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd.close_dossier(desk.reference, other, "Fini")["closed"]["state"] == "CLOS"
    assert states_of(desk)["errors"] == [] and desk.writes() == sent


@pytest.mark.parametrize("error", ["restauration", "autre", "aucune"])
def test_a_project_already_blocked_by_an_earlier_version_is_freed(
        desk: Desk, error: str) -> None:  # noqa: F811
    """What the tenth candidate left on disk: a full dossier, no warning in it, an error, which
    another one may have replaced since."""
    dossier, other = published(desk), neighbour(desk)
    fill(desk, dossier, LIMIT - 10, compact=True)
    state = cd._load_state(desk.reference)
    state["destination_freshness"] = "NOT_CHECKED_AFTER_RESTORE"
    write_json(desk.reference / cd.STATE, state, mode=0o600)
    if error != "aucune":
        cd._record_project_error(
            desk.reference, ("restauration : " if error == "restauration" else "")
            + f"{dossier['id']}.json trop volumineux pour être relu : rien n'a été écrit")
    report = states_of(desk)  # said right even before anything is repaired
    assert report["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert report["destinations_unread"]
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd._load_state(desk.reference)["project_error"] is None
    assert _destination(desk, dossier["id"])["recheck"]
    cd.abandon_dossier(desk.reference, dossier["id"], "Trop large")
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd.close_dossier(desk.reference, other, "Fini")["closed"]["state"] == "CLOS"


def test_a_recovery_error_of_an_earlier_version_does_not_stay(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    dossier, other = interrupted(desk, monkeypatch), neighbour(desk)
    fill(desk, dossier, LIMIT - 10, compact=True)
    cd._record_project_error(desk.reference, f"{dossier['id']}.json trop volumineux pour être "
                             "relu : rien n'a été écrit")
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd.close_dossier(desk.reference, other, "Fini")["closed"]["state"] == "CLOS"


def test_another_project_error_is_never_cleared(desk: Desk) -> None:  # noqa: F811
    published(desk)
    cd._record_project_error(desk.reference, "carte illisible")
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd._load_state(desk.reference)["project_error"]["reason"] == "carte illisible"


def test_a_treated_full_dossier_can_be_closed(desk: Desk) -> None:  # noqa: F811
    identifier = neighbour(desk)
    fill(desk, cd.load_dossier(desk.reference, identifier), LIMIT, compact=True)
    assert cd.close_dossier(desk.reference, identifier, "Fini")["closed"]["state"] == "CLOS"
    assert cd.load_dossier(desk.reference, identifier)["closed"]["note"] == "Fini"
    with pytest.raises(cd.ChangeError, match="clos"):
        cd.set_level(desk.reference, identifier, "mineur", "Non")


def test_a_full_dossier_takes_no_new_decision_and_no_new_sending(desk: Desk) -> None:  # noqa: F811
    dossier = published(desk)
    before = fill(desk, dossier, LIMIT, compact=True)
    cd.after_restore(desk.runtime)
    sent = desk.writes()
    name = desk.item()["id"]
    with pytest.raises(cd.FullError):
        cd.set_level(desk.reference, dossier["id"], "structurant", "Plus large")
    with pytest.raises(cd.FullError):
        cd.decide(desk.reference, dossier["id"], name, "A_EXAMINER", "Autre avis")
    with pytest.raises(ValueError):
        desk.show(desk.reference, "page", f"modifier {link(desk)}")
    assert cd.dossier_path(desk.reference, dossier["id"]).read_bytes() == before
    assert desk.writes() == sent


def test_the_file_beside_is_bound_to_its_dossier(desk: Desk) -> None:  # noqa: F811
    dossier = published(desk)
    fill(desk, dossier, LIMIT, compact=True)
    path = cd.dossier_path(desk.reference, dossier["id"])
    cd.after_restore(desk.runtime)
    _value, first = cd._load_for_update(desk.reference, dossier["id"], None)
    desk.verify("page")
    with pytest.raises(cd.ChangeError, match="modifié pendant la lecture"):
        cd.abandon_dossier(desk.reference, dossier["id"], "Fin", expected_sha256=first)
    cd.abandon_dossier(desk.reference, dossier["id"], "Fin")
    beside = path.with_name(f"suite-{path.name}")
    kept = beside.read_bytes()
    write_json(path, dossier, mode=0o600)  # changed by hand under its closure
    with pytest.raises(cd.SchemaError, match="après sa clôture"):
        cd.load_dossier(desk.reference, dossier["id"])
    for broken in (b"{", b'{"schema": 9}', b'{"schema": 1}'):
        beside.write_bytes(broken)
        with pytest.raises(cd.SchemaError):
            cd.load_dossier(desk.reference, dossier["id"])
    assert kept


def test_once_there_is_room_the_dossier_is_whole_again(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    dossier = published(desk)
    path = cd.dossier_path(desk.reference, dossier["id"])
    monkeypatch.setattr(cd, "MAX_FILE_BYTES", len(serialize_json(dossier, compact=True)))
    write_json(path, dossier, mode=0o600, compact=True)
    cd.after_restore(desk.runtime)
    beside = path.with_name(f"suite-{path.name}")
    assert beside.is_file()
    wanted = cd.load_dossier(desk.reference, dossier["id"])
    monkeypatch.setattr(cd, "MAX_FILE_BYTES", LIMIT)
    cd.set_level(desk.reference, dossier["id"], "structurant", "Plus large")
    assert not beside.exists()
    assert read_json(path)["items"] == wanted["items"]


# ------------------------------------------------------------------- CA-611-14

def test_only_the_change_is_kept_and_it_gives_back_the_whole() -> None:
    chance = random.Random(611)

    def value(depth: int) -> Any:
        kind = chance.randrange(5 if depth else 3)
        if kind == 3:
            return [value(depth - 1) for _ in range(chance.randrange(4))]
        if kind == 4:
            return {name: value(depth - 1) for name in chance.sample(
                ["is", "in", "set", "drop", "more", "at", "é"], chance.randrange(5))}
        return [None, chance.randrange(3, 9), chance.choice(["", "a", "é"])][kind]

    def moved(old: Any) -> Any:
        if chance.random() < 0.2:
            return value(2)
        if isinstance(old, dict):
            return {key: moved(row) for key, row in old.items() if chance.random() < 0.9} | (
                {"new": value(1)} if chance.random() < 0.3 else {})
        if isinstance(old, list):
            return [moved(row) for row in old] + [value(1)] * chance.randrange(3)
        return old

    for _number in range(3000):
        old = {"dossier": value(4)}
        new = {"dossier": moved(old["dossier"])}
        change = json.loads(json.dumps(cd._delta(old, new)))
        assert cd._patched(old, change) == new


@pytest.mark.parametrize("room", [0, 10, 300, 5_000_000])
def test_an_old_reading_is_never_shown_as_read_since_the_restore(
        desk: Desk, room: int) -> None:  # noqa: F811
    dossier = published(desk)
    fill(desk, dossier, LIMIT - room, compact=True)
    place = _destination(desk, dossier["id"])["to"]
    cd.after_restore(desk.runtime)
    row, report = _destination(desk, dossier["id"]), states_of(desk)
    assert row["state"] == "VERIFIEE" and "sauvegarde restaurée" in row["recheck"]
    assert report["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert place in report["destinations_unread"] and report["destinations_read"] == {}
    assert cd.mentor_status(desk.reference)["destination_freshness"] == \
        "NOT_CHECKED_AFTER_RESTORE"
    assert "à relire" in cp.render(desk.reference, dossier["id"])
    assert "A_RELIRE" in cd.render_status(desk.reference)
    desk.verify("page")  # a real reading, of this destination only
    row, report = _destination(desk, dossier["id"]), states_of(desk)
    assert row["state"] == "VERIFIEE" and not row.get("recheck")
    assert place not in report["destinations_unread"]
    assert set(report["destinations_read"]) == {"notion"}
    assert "AFTER_RESTORE" in report["destination_freshness"]
    assert report["destination_freshness"] != "NOT_CHECKED_AFTER_RESTORE"
    cd.after_restore(desk.runtime)  # and another restore makes it old again
    assert _destination(desk, dossier["id"])["recheck"]
    assert states_of(desk)["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"


def test_a_marking_that_fails_leaves_every_reading_old(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    dossier = published(desk)
    original = cd.write_json

    def broken(path: Path, *args: Any, **kwargs: Any) -> None:
        if path.parent.name == "changes":
            raise OSError("disque plein")
        original(path, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(cd, "write_json", broken)
        assert cd.after_restore(desk.runtime) == 0
    stored = read_json(cd.dossier_path(desk.reference, dossier["id"]))
    assert not any(row.get("recheck") for item in stored["items"]
                   for row in item.get("destinations", []))
    report = states_of(desk)
    assert report["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert report["destinations_read"] == {}
    assert "ANALYSE_PROJET_EN_ERREUR" in str(cd._project_closure(
        desk.reference, desk.dossier)["blockers"])
    desk.verify("page")  # read again before the marking is finished: it stays read
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd._load_state(desk.reference)["project_error"] is None
    assert not desk.row("notion").get("recheck")
    assert states_of(desk)["destinations_read"]


def test_a_reading_dated_in_the_future_is_not_a_reading_since(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """A backup made on a PC whose clock was ahead, then a marking that failed."""
    dossier = published(desk)
    for item in dossier["items"]:
        for row in item.get("destinations", []):
            row |= {"at": "2099-01-01T00:00:00+00:00", "observed_at": "2099-01-01T00:00:00+00:00"}
    write_json(cd.dossier_path(desk.reference, dossier["id"]), dossier, mode=0o600)
    cd._record_project_error(desk.reference, cd.RESTORE_FAILED + "essai")
    assert desk.row("notion")["recheck"] and states_of(desk)["destinations_read"] == {}


def test_a_restore_that_cannot_even_say_it_failed_is_refused(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    published(desk)

    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("disque plein")

    monkeypatch.setattr(cd, "write_json", broken)
    with pytest.raises(OSError, match="disque plein"):
        cd.after_restore(desk.runtime)


# ------------------------------------------------------------------- CA-611-15

def test_an_interrupted_group_is_visible_in_the_full_dossier_too(desk: Desk) -> None:  # noqa: F811
    dossier = grouped(desk)
    other = {**copy.deepcopy(dossier), "id": dossier["id"] + "b"}
    write_json(cd.dossier_path(desk.reference, other["id"]), other, mode=0o600)
    before = fill(desk, dossier, LIMIT, compact=True)
    sent = desk.writes()
    said = cd.catch_up_safely(desk.reference, ROOT)
    for identifier in (dossier["id"], other["id"]):
        row = _destination(desk, identifier)
        assert row["state"] == "OBSOLETE"
        assert "rien n'est parti" in row["reason"]
        assert "taper le code" not in cp.render(desk.reference, identifier)
    assert len(said["publications"]) == 2
    assert "Dossier plein" in cd.render_status(desk.reference)
    assert cd.dossier_path(desk.reference, dossier["id"]).read_bytes() == before
    cd.catch_up_safely(desk.reference, ROOT)
    assert desk.writes() == sent and cd._load_state(desk.reference)["project_error"] is None


def test_an_interrupted_sending_keeps_its_result_in_a_full_dossier(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    dossier = interrupted(desk, monkeypatch)
    fill(desk, dossier, LIMIT, compact=True)
    sent = desk.writes()
    cd.catch_up_safely(desk.reference, ROOT)
    row = _destination(desk, dossier["id"])
    assert (row["state"], row["receipt_state"]) == ("TENTEE", "DONE")
    desk.forge.merge(1)
    desk.verify()
    assert next(row for row in cd.load_dossier(desk.reference, dossier["id"])["items"]
                if row["target"] == OPS)["destinations"][0]["state"] == "VERIFIEE"
    assert desk.writes() == sent


def test_a_real_backup_carries_the_file_beside(desk: Desk, tmp_path: Path) -> None:  # noqa: F811
    from clawfedora import lifecycle

    dossier = published(desk)
    fill(desk, dossier, LIMIT, compact=True)
    cd.after_restore(desk.runtime)
    cd.abandon_dossier(desk.reference, dossier["id"], "Trop large")
    archive = lifecycle.create_backup(desk.runtime, tmp_path / "copie.tar.gz")
    restored = lifecycle.restore_backup(archive, tmp_path / "ailleurs")
    again = cd.load_dossier(restored / "projects" / desk.reference.name, dossier["id"])
    assert again == cd.load_dossier(desk.reference, dossier["id"])
