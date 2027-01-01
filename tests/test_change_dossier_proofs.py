"""CA-611-22 and CA-611-23: a proof counts only when it has the shape that is written here.

A malformed entry of the register vouches for nothing, and a malformed state of the project never
confirms the repository of a damaged dossier. What is really recoverable still is. Real dossiers,
synthetic services; files are compared byte for byte.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_inventory import (
    ELSEWHERE,
    read_again,
    register,
    two,  # noqa: F401
)
from test_change_dossier_persistence import paths
from test_change_dossier_repository import Two, apart, due, naming, refused, stale
from test_change_missions import REPO
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import lifecycle
from clawfedora.project_common import read_json, write_json

OTHERS = "0" * 64


def everything(desk: Desk) -> dict[Path, bytes]:  # noqa: F811
    """The dossiers, what is kept beside them, and the state of the project."""
    files = [*(desk.reference / cd.CHANGES).glob("*.json"), desk.reference / cd.STATE]
    return {path: path.read_bytes() for path in files}


def enter(desk: Desk, full: str, entry: Any) -> None:  # noqa: F811
    write_json(register(desk), {"schema": 1, "dossiers": {full: entry}}, mode=0o600)


# ------------------------------------------------------------------- CA-611-22

VOUCHES = {
    "now": lambda main: {"now": [main, OTHERS]},
    "now-seul": lambda main: {"now": [main, None]},
    "now-et-next": lambda main: {"now": [OTHERS, None], "next": [main, OTHERS]},
    "next-invalide": lambda main: {"now": [main, OTHERS], "next": ["zz", {}]},
}
PROVES_NOTHING = {
    "contre-audit": lambda main: {"now": ["not-a-digest", {}], "next": [main, OTHERS]},
    "now-trop-court": lambda main: {"now": [OTHERS[:-1], None], "next": [main, OTHERS]},
    "now-non-hexadecimal": lambda main: {"now": ["z" * 64, None], "next": [main, OTHERS]},
    "now-seconde-objet": lambda main: {"now": [main, {}]},
    "now-seconde-courte": lambda main: {"now": [main, "ab"]},
    "now-seconde-fausse": lambda main: {"now": [main, False]},
    "now-trois": lambda main: {"now": [main, None, None]},
    "now-objet": lambda main: {"now": {"0": main, "1": None}},
    "now-absent": lambda main: {"next": [main, OTHERS]},
    "now-nul": lambda main: {"now": None, "next": [main, OTHERS]},
    "next-seconde-invalide": lambda main: {"now": [OTHERS, None], "next": [main, 3]},
    "liste": lambda main: [main, None],
    "texte": lambda main: main,
}


@pytest.mark.parametrize("entries", [VOUCHES, PROVES_NOTHING], ids=["confirme", "invalide"])
def test_only_a_well_formed_entry_vouches_for_the_repository(
        two: Two, entries: dict[str, Callable[[str], Any]]) -> None:  # noqa: F811
    """Its last states are lost; the layout of the dossier itself never counts."""
    desk, full, other = two  # noqa: F811
    cd.abandon_dossier(desk.reference, other, "Un seul dossier ouvert")
    due(desk)
    path, beside = paths(desk, full)
    path.write_bytes(path.read_bytes() + b"\n")
    beside.write_bytes(b"{")
    main = cd._digest(read_json(path))
    found = {}
    for name, entry in entries.items():
        enter(desk, full, entry(main))
        before = everything(desk)
        found[name] = apart(desk)
        with pytest.raises(cd.SuiteError):
            cd.prepare_context_recalculation(desk.reference, REPO)
        assert stale(desk) is True and everything(desk) == before, name
    assert found == dict.fromkeys(entries, [(full, REPO if entries is VOUCHES else None)])
    if entries is VOUCHES:
        assert cd.list_dossiers(desk.reference, repository=ELSEWHERE) == []
    else:
        refused(desk, ELSEWHERE)


@pytest.mark.parametrize("now_", [None, ["not-a-digest", {}]], ids=["registre-perdu", "invalide"])
def test_a_pair_that_is_really_there_is_read_whatever_came_before(
        two: Two, now_: Any) -> None:  # noqa: F811
    """A repair after the loss of the register starts from nothing: cut, it must still end."""
    desk, full, _other = two  # noqa: F811
    path, beside = paths(desk, full)
    whole = cd.load_dossier(desk.reference, full)
    pair = [cd._digest(read_json(path)), cd._digest(read_json(beside))]
    enter(desk, full, {"now": now_, "next": pair})
    assert cd.load_dossier(desk.reference, full) == whole and apart(desk) == []
    cd._confirm_register(desk.reference)
    assert read_json(register(desk))["dossiers"] == {full: {"now": pair}}
    assert cd.load_dossier(desk.reference, full) == whole


# ------------------------------------------------------------------- CA-611-23

def follow(desk: Desk, **rows: Any) -> None:  # noqa: F811
    """The project follows two repositories; ``real`` and ``named`` are their latest analyses."""
    state = read_json(desk.reference / cd.STATE)
    state["repositories"][ELSEWHERE] = {"last_analysis": None, "pending": None,
                                        "last_error": None, "remote": {}}
    for key, last in rows.items():
        state["repositories"][REPO if key == "real" else ELSEWHERE]["last_analysis"] = last
    write_json(desk.reference / cd.STATE, state, mode=0o600)


def retitled(desk: Desk, full: str) -> None:  # noqa: F811
    """Changed by hand, but not in its repository: nothing contradicts that one."""
    path = paths(desk, full)[0]
    write_json(path, {**read_json(path), "title": "Titre changé"}, mode=0o600, compact=True)
    assert apart(desk) == [(full, None)]


def not_ended(desk: Desk, full: str) -> None:  # noqa: F811
    before, sent = everything(desk), desk.writes()
    with pytest.raises(cd.ChangeError, match="abandon refusé, .*Rien n'a été modifié"):
        cd.abandon_dossier(desk.reference, full, "Fin")
    assert everything(desk) == before and desk.writes() == sent


@pytest.mark.parametrize("last", [
    [1], [], "analyse", 3, 0, {"autre": 1}, {"dossier_id": [1]}], ids=repr)
def test_a_state_that_cannot_be_understood_confirms_nothing(
        two: Two, last: Any) -> None:  # noqa: F811
    """Whichever of the two repositories it is about: it could have said whose dossier it is."""
    desk, full, other = two  # noqa: F811
    retitled(desk, full)
    cd._record_project_error(desk.reference, "carte illisible")
    for rows in ({"real": None, "named": last}, {"real": last, "named": None}):
        follow(desk, **rows)
        not_ended(desk, full)
    assert "carte illisible" in str(cd.status(desk.reference)["errors"])
    assert cd.abandon_dossier(desk.reference, other, "Le voisin reste utilisable")["closed"]


def test_an_unreadable_or_missing_state_confirms_nothing(two: Two) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    retitled(desk, full)
    state = desk.reference / cd.STATE
    for raw in (b"{", b"[]", b'{"schema": []}'):
        state.write_bytes(raw)
        not_ended(desk, full)
    state.unlink()
    with pytest.raises(cd.ChangeError, match="abandon refusé"):
        cd.abandon_dossier(desk.reference, full, "Fin")
    assert not state.exists()


@pytest.mark.parametrize("analysed", [True, False], ids=["analyse", "jamais-analyse"])
def test_a_damaged_dossier_that_nothing_contradicts_can_still_be_ended(
        two: Two, analysed: bool) -> None:  # noqa: F811
    """Something else was changed in it by hand. No earlier analysis is not a contradiction."""
    desk, full, _other = two  # noqa: F811
    follow(desk, **({} if analysed else {"real": None}))
    retitled(desk, full)
    ended = cd.abandon_dossier(desk.reference, full, "Derniers états perdus")
    assert ended["closed"]["state"] == "ABANDONNE" and ended["source"]["repository"] == REPO
    assert cd.load_dossier(desk.reference, full) == ended


# ------------------------------------------------- the reserve left by the fourteenth candidate

@pytest.mark.parametrize("last", [None, "plus-recent"])
def test_the_local_copy_of_its_commit_says_whose_dossier_it_is(
        two: Two, last: str | None) -> None:  # noqa: F811
    """No latest analysis names it any more, and the other repository is followed too. Ended under
    that name, it would let the recalculation due for its real repository be forgotten."""
    desk, full, other = two  # noqa: F811
    cd.abandon_dossier(desk.reference, other, "Un seul dossier ouvert")
    due(desk)
    state = read_json(desk.reference / cd.STATE)
    known = state["repositories"][REPO]["last_analysis"]
    follow(desk, real=None if last is None else {**known, "dossier_id": other})
    path = paths(desk, full)[0]
    raw = path.read_bytes()
    naming(path, ELSEWHERE)
    not_ended(desk, full)
    with pytest.raises(cd.SuiteError):
        cd.prepare_context_recalculation(desk.reference, REPO)
    assert stale(desk) is True
    path.write_bytes(raw)
    assert cd.prepare_context_recalculation(desk.reference, REPO)["status"] == "PREPARED"


def test_a_whole_backup_brings_everything_back(two: Two, tmp_path: Path) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    read_again(desk, other)
    archive = lifecycle.create_backup(desk.runtime, tmp_path / "copies")
    retitled(desk, full)
    follow(desk, real=[1])
    not_ended(desk, full)
    root = lifecycle.restore_backup(archive, tmp_path / "rendue")
    project = root / "projects" / desk.reference.name
    report = cd.status(project)
    assert report["errors"] == [] and report["destinations_read"] == {}
    assert read_json(project / cd.STATE)["repositories"][REPO]["context_stale"] is True
    assert cd.abandon_dossier(project, full, "Fin")["source"]["repository"] == REPO
