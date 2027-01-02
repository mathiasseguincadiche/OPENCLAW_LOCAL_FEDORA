"""CA-611-31 to CA-611-34: what proves something, and how a repaired error leaves.

A proof has the form that is written here. An error leaves when its own cause has been checked
again, and nothing else leaves with it: a new error never hides an older one. Real dossiers, real
deliveries and the real way back (``/changement reprendre``); synthetic services and values.
"""
from __future__ import annotations

import contextlib
import copy
import random
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from test_change_delivery_integration import complete_with_real_analysis
from test_change_dossier_inventory import ELSEWHERE, two  # noqa: F401
from test_change_dossier_persistence import paths
from test_change_dossier_proofs import everything, follow, not_ended, retitled
from test_change_dossier_repository import Two, naming
from test_change_dossier_rows import changed, whole_state, wrong_repository
from test_change_dossier_saturated import fill, interrupted, published
from test_change_dossier_state import REAL, SECRET, outcome, put, state_of
from test_change_missions import REPO
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)
from test_change_triggers import REPO as LINKED
from test_change_triggers import (
    ROOT,
    SECOND,
    THIRD,
    approve,
    fixture,
    package,
    refresh,
    write_map,
)

from clawfedora import change_dossier as cd
from clawfedora import change_missions
from clawfedora.project_common import read_json, write_json

# ------------------------------------------------------------------- CA-611-31

DIGESTS = ("analysis_id", "base_content_sha256", "target_content_sha256", "rules_sha256")
NO_DIGEST: dict[str, Any] = {
    "vide": "", "63": "a" * 63, "65": "a" * 65, "non hexadécimale": "g" * 64, "mot": "invalid",
    "majuscules": "A" * 64, "commit": "a" * 40, "ligne": "a" * 64 + "\n", "liste": ["a" * 64],
    "nombre": 3, "vrai": True}


@pytest.mark.parametrize("field", DIGESTS)
def test_a_fingerprint_that_is_none_proves_nothing(two: Two, field: str) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    last = wrong_repository(desk, full)
    for value in NO_DIGEST.values():
        follow(desk, named={**last, field: value})
        not_ended(desk, full)
    assert cd.load_dossier(desk.reference, other)["id"] == other


@pytest.mark.parametrize("field, value", [
    ("at", ""), ("target", {"commit": ""}), ("target", {"commit": "a" * 63}), ("base", {}),
    ("dossier_id", ""), ("target", {"delivery": "d" * 64, "repository_commit": "main"}),
    ("rules", {"regle": "invalid"}), ("at", "hier"), ("at", "2027-01-02")], ids=repr)
def test_neither_does_any_other_part_that_is_not_what_is_written(
        two: Two, field: str, value: Any) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    follow(desk, named={**wrong_repository(desk, full), field: value})
    not_ended(desk, full)


@pytest.mark.parametrize("field, value", [
    ("analysis_id", ""), ("target_content_sha256", ""), ("rules_sha256", "invalid")], ids=repr)
def test_the_full_dossier_of_the_counter_audit(
        desk: Desk, field: str, value: str) -> None:  # noqa: F811
    """15 999 990 bytes, named under the wrong repository, its commit still kept for its own."""
    dossier = published(desk)
    full = dossier["id"]
    assert len(fill(desk, dossier, cd.MAX_FILE_BYTES - 10, compact=True)) == 15_999_990
    cd.after_restore(desk.runtime)
    last = wrong_repository(desk, full)
    follow(desk, named={**last, field: value})
    not_ended(desk, full)
    naming(paths(desk, full)[0], REPO)
    follow(desk, real=last, named=None)
    assert cd.abandon_dossier(desk.reference, full, "Fin")["source"]["repository"] == REPO


@pytest.mark.parametrize("own, ended", [
    ({"delivery": "d" * 64}, True), ({"delivery": "e" * 64}, False),
    ({"commit": "c" * 40}, False)], ids=["la même", "une autre", "un commit"])
def test_two_deliveries_without_a_commit_are_not_the_same_one(
        two: Two, own: dict[str, str], ended: bool) -> None:  # noqa: F811
    """Two missing commits do not agree on anything."""
    desk, full, _other = two  # noqa: F811
    path = paths(desk, full)[0]
    value = read_json(path)
    last = {**state_of(desk)["repositories"][REPO]["last_analysis"], "analysis_id": "f" * 64}
    value["source"]["target"] = {"delivery": "d" * 64}
    write_json(path, value, mode=0o600, compact=True)
    follow(desk, real={**last, "target": own})
    if ended:
        assert cd.abandon_dossier(desk.reference, full, "Fin")["closed"]["state"] == "ABANDONNE"
    else:
        not_ended(desk, full)


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize("rules", ["absentes", None, {}, {"regle.une": "a" * 64}], ids=repr)
def test_what_was_really_written_still_lets_a_dossier_end(
        two: Two, complete: bool, rules: Any) -> None:  # noqa: F811
    """An older analysis has no rules; one that could not read everything is still an analysis."""
    desk, full, _other = two  # noqa: F811
    last = {**state_of(desk)["repositories"][REPO]["last_analysis"], "complete": complete}
    del last["rules"]
    follow(desk, real=last if rules == "absentes" else {**last, "rules": rules})
    retitled(desk, full)
    assert cd.status(desk.reference)["repositories"][REPO]["last_analysis"]
    assert cd.abandon_dossier(desk.reference, full, "Fin")["source"]["repository"] == REPO


# ------------------------------------------------------------------- CA-611-33

WRONG_RULES: dict[str, Any] = {
    **{f"empreinte {name}": {"regle": value} for name, value in NO_DIGEST.items()},
    "empreinte nulle": {"regle": None}, "objet": {"regle": {"secret": SECRET}},
    "liste": {"regle": [SECRET]}, "à côté": {"regle": "a" * 64, "autre": SECRET},
    "nom": {SECRET + "!": "a" * 64}, "pas un objet": [SECRET], "mot": SECRET}


def consulted(project: Path) -> list[str]:
    return [str(cd.status(project)), cd.render_status(project), cd.render_status_safely(project),
            str(cd.mentor_status(project))]


def test_rules_that_are_not_fingerprints_are_said_and_never_passed_on(
        desk: Desk) -> None:  # noqa: F811
    rows = state_of(desk)["repositories"]
    sent = desk.writes()
    for name, rules in WRONG_RULES.items():
        changed = copy.deepcopy(rows)
        changed[REPO]["last_analysis"]["rules"] = rules
        put(desk, repositories=changed)
        before = everything(desk)
        texts = consulted(desk.reference)
        assert all(cd.UNREADABLE in text for text in texts), name
        assert not any(SECRET in text for text in texts), name
        target = {"commit": "c" * 40}
        assert outcome(lambda: cd.prepare_reference(desk.reference, REPO, target)) == "REFUS"  # noqa: B023
        assert outcome(lambda: cd.analyse_project(desk.reference, REPO)) == "REFUS", name
        assert everything(desk) == before and desk.writes() == sent
    for rules in ({}, None, {"regle": "a" * 64}):
        changed = copy.deepcopy(rows)
        changed[REPO]["last_analysis"] |= {"rules": rules, "ajout": SECRET}
        put(desk, repositories=changed)
        assert cd.status(desk.reference)["errors"] == []
        assert cd.status(desk.reference)["repositories"][REPO]["last_analysis"]["rules"] == rules
        assert not any(SECRET in text for text in consulted(desk.reference))


def leaves(value: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    if isinstance(value, dict):
        for key, row in value.items():
            yield from leaves(row, (*path, key))
    elif isinstance(value, str) and path[-1] not in {"reason", "package_manifest", "project_id"}:
        yield path


def test_any_text_in_the_place_of_a_date_or_a_word_is_said_and_never_shown(
        desk: Desk) -> None:  # noqa: F811
    """The fields above are not the only ones: a date, a commit and a word have a form too."""
    state = whole_state(desk)
    state.update(project_error=None, restore_id=None)
    put(desk, **state)
    assert cd.UNREADABLE not in str(cd.status(desk.reference)["errors"])
    places = list(leaves(state))
    assert len(places) > 25
    for place in places:
        put(desk, **changed(state, place, SECRET))
        before = everything(desk)
        texts = consulted(desk.reference)
        assert cd.UNREADABLE in texts[0] and cd.UNREADABLE in texts[1], place
        assert not any(SECRET in text for text in texts), place
        assert everything(desk) == before


@pytest.mark.parametrize("damage", [{"rules": {"regle": [SECRET]}}, {"rules_sha256": None}],
                         ids=["règles", "sans empreinte"])
def test_an_analysis_kept_in_a_dossier_is_read_with_the_same_care(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: dict[str, Any]) -> None:
    """The state was lost: the next look takes the analysis from the dossier, or does it again."""
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    assert refresh(runtime, project, SECOND)["change_analysis"]["status"] == "ANALYSED"
    path = cd.dossier_path(project, cd.list_dossiers(project)[0]["id"])
    dossier = read_json(path)
    for key, value in damage.items():
        if value is None:
            del dossier["analyses"][0][key]
        else:
            dossier["analyses"][0][key] = value
    write_json(path, dossier, mode=0o600)
    state = read_json(project / cd.STATE)
    last = state["repositories"][LINKED]["last_analysis"]
    state["repositories"][LINKED] |= {"last_analysis": None, "pending": {
        "kind": "reference", "base": last["base"], "target": last["target"],
        "opened_by": "actualisation", "created_at": REAL["at"]}}
    write_json(project / cd.STATE, state, mode=0o600)
    assert cd.catch_up_safely(project, ROOT)["results"][0]["status"] == "ANALYSED"
    assert cd._read_row(read_json(project / cd.STATE)["repositories"][LINKED])
    assert not any(SECRET in text for text in consulted(project))


# ------------------------------------------------------------------- CA-611-32

MAP_UNREADABLE = "JSON illisible: documentary-map.json"
DELIVERED = {"deliverables/VERSION": "VERSION"}


@pytest.fixture
def delivered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A dossier opened by a real delivery, each of its lines decided."""
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, DELIVERED)
    package(project, {"VERSION": "17"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    decided(project)
    return runtime, project


def decided(project: Path) -> str:
    dossier = next(row for row in cd.list_dossiers(project) if row.get("closed") is None)
    for item in dossier["items"]:
        cd.decide(project, dossier["id"], item["id"], "VERIFIE", "Relu sur la livraison")
    return str(dossier["id"])


def said(project: Path) -> list[str]:
    """The errors of the project, read again from the disk."""
    return [str(row["reason"]) for row in cd._project_errors(read_json(project / cd.STATE))]


def resume(project: Path) -> Any:
    return cd.catch_up_safely(project, ROOT)


def written(project: Path) -> list[Path]:
    return [path for path in (project / "context").rglob("*.json") if path.is_file()]


def refused(project: Path) -> str:
    """No closure, not even an exceptional one, and nothing moves on disk."""
    identifier = next(row["id"] for row in cd.list_dossiers(project) if row.get("closed") is None)
    before = {path: path.read_bytes() for path in written(project)}
    with pytest.raises(cd.ClosureError):
        cd.close_dossier(project, identifier, "Fini", exception_authorized=True, proof="p.json")
    with pytest.raises(cd.ClosureError) as caught:
        cd.close_dossier(project, identifier, "Fini")
    assert before == {path: path.read_bytes() for path in written(project)}
    return str(caught.value)


def broken_map(project: Path, raw: str = "{") -> bytes:
    good = (project / cd.MAP).read_bytes()
    (project / cd.MAP).write_text(raw, encoding="utf-8")
    assert resume(project)["status"] == "ERROR"
    return good


def test_a_repaired_map_lets_its_dossier_be_closed(
        delivered: tuple[Path, Path]) -> None:
    """The journey of the counter-audit, from the delivery to the closure."""
    _runtime, project = delivered
    good = broken_map(project)
    assert said(project) == [MAP_UNREADABLE]
    for _ in range(3):  # not repaired: it stays, once
        resume(project)
        assert said(project) == [MAP_UNREADABLE]
    (project / cd.MAP).write_bytes(good)
    assert "/changement reprendre" in refused(project)  # repaired is not yet checked
    assert cd.analyse_project(project)["status"] == "DUPLICATE"
    assert said(project) == [MAP_UNREADABLE]
    assert [row["status"] for row in resume(project)["results"]] == ["UP_TO_DATE_LOCAL_REFERENCE"]
    assert said(project) == [] and read_json(project / cd.STATE)["project_error"] is None
    raw = (project / cd.STATE).read_bytes()
    resume(project)
    assert (project / cd.STATE).read_bytes() == raw  # once more: nothing to do
    identifier = cd.list_dossiers(project)[0]["id"]
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


@pytest.mark.parametrize("raw", [
    "", "[]", '{"schema": 1, "schema": 1}', '{"schema": 9}', '{"schema": "1"}', '{"schema": 1}',
    '{"schema": 1, "checks": [{"id": "x"}]}', '{"schema": 1, "checks": [], "delivery_paths": 3}',
    '{"schema": 1, "checks": [], "delivery_paths": {"ailleurs/x": "x"}}',
    '{"schema": 1, "checks": [], "delivery_paths": {"deliverables/x": "../x"}}'])
def test_every_refusal_of_the_map_is_known_as_such(
        delivered: tuple[Path, Path], raw: str) -> None:
    """Each refused repair says its own words, in the place of the same cause."""
    _runtime, project = delivered
    good = broken_map(project)
    (project / cd.MAP).write_text(raw, encoding="utf-8")
    resume(project)
    resume(project)
    assert len(said(project)) == 1
    refused(project)
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert said(project) == []


@pytest.mark.parametrize("reason", [
    "carte documentaire invalide", "correspondance des livrables invalide",
    "objet JSON requis: documentary-map.json"])
def test_what_an_earlier_version_said_of_the_map_is_known_too(
        delivered: tuple[Path, Path], reason: str) -> None:
    _runtime, project = delivered
    cd._record_project_error(project, reason)
    resume(project)
    assert said(project) == []


@pytest.mark.parametrize("reason", [
    "carte illisible", "documentary-map.json", f"note : {MAP_UNREADABLE}", "disque plein",
    "JSON illisible: project.json", f"documentary-map.json {cd.FULL} : rien n'a été écrit",
    "type ou paramètres de contrôle non pris en charge"])
def test_words_that_only_look_like_it_never_leave(
        delivered: tuple[Path, Path], reason: str) -> None:
    _runtime, project = delivered
    cd._record_project_error(project, reason)
    before = read_json(project / cd.STATE)["project_error"]
    resume(project)
    assert read_json(project / cd.STATE)["project_error"] == before
    assert reason in refused(project)


@pytest.mark.parametrize("instead", ["absente", "dossier"])
def test_a_map_that_went_away_was_not_repaired(
        delivered: tuple[Path, Path], instead: str) -> None:
    _runtime, project = delivered
    good = broken_map(project)
    (project / cd.MAP).unlink()
    if instead == "dossier":
        (project / cd.MAP).mkdir()
    for _ in range(2):
        resume(project)
        assert len(said(project)) == 1
    refused(project)
    if instead == "dossier":
        (project / cd.MAP).rmdir()
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert said(project) == []


def test_a_map_repaired_another_way_is_analysed_before_its_error_leaves(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """The analysis that the new map asks for fails first: a look that says so proves nothing."""
    _runtime, project = delivered
    broken_map(project)
    write_json(project / cd.MAP, {"schema": 1, "checks": [], "delivery_paths": DELIVERED})
    with monkeypatch.context() as patched:
        patched.setattr(cd, "analyse_states", _failing)
        result = resume(project)
        assert result["status"] == "CATCH_UP"  # the whole look does not say that it failed
        assert result["results"][0]["status"] == "ERROR"
    assert said(project) == [MAP_UNREADABLE]
    refused(project)
    assert resume(project)["results"][0]["status"] in {"ANALYSED", "REFERENCE_COMPLETED"}
    assert said(project) == []


def _failing(*_args: Any, **_options: Any) -> Any:
    raise cd.ChangeError("analyse interrompue")


class Cut(BaseException):
    """The process stops there."""


@pytest.mark.parametrize("moment", ["pendant la reprise", "avant d'écrire", "après avoir écrit"])
def test_a_cut_leaves_the_error_or_its_removal_and_nothing_between(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, moment: str) -> None:
    _runtime, project = delivered
    good = broken_map(project)
    (project / cd.MAP).write_bytes(good)
    original = cd._write

    def cut(path: Path, *args: Any, **options: Any) -> None:
        if moment == "après avoir écrit":
            original(path, *args, **options)
        raise Cut

    with monkeypatch.context() as patched, pytest.raises(Cut):
        if moment == "pendant la reprise":
            patched.setattr(cd, "_prepare_known", cut)
        else:
            patched.setattr(cd, "_write", cut)
        resume(project)
    assert said(project) == ([] if moment == "après avoir écrit" else [MAP_UNREADABLE])
    resume(project)
    assert said(project) == []


@pytest.mark.parametrize("change", ["nouvelle erreur", "même carte", "carte abîmée"])
def test_what_happens_between_the_look_and_the_lock_counts(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, change: str) -> None:
    _runtime, project = delivered
    good = broken_map(project)
    (project / cd.MAP).write_bytes(good)
    def meanwhile(_project: Path) -> list[dict[str, Any]]:
        if change == "nouvelle erreur":
            cd._record_project_error(project, "disque plein")
        elif change == "même carte":
            cd._record_project_error(project, MAP_UNREADABLE)
        else:
            (project / cd.MAP).write_text("{", encoding="utf-8")
        return []

    with monkeypatch.context() as patched:
        patched.setattr(change_missions, "collect_pending", meanwhile)
        resume(project)
    assert said(project) == [{"nouvelle erreur": "disque plein"}.get(change, MAP_UNREADABLE)]
    refused(project)


def test_a_dossier_that_can_be_read_again_takes_its_error_away(
        delivered: tuple[Path, Path]) -> None:
    _runtime, project = delivered
    identifier = str(cd.list_dossiers(project)[0]["id"])
    path = cd.dossier_path(project, identifier)
    good = path.read_bytes()
    path.write_bytes(b"{")
    resume(project)
    assert said(project) == [f"JSON illisible: {identifier}.json"]
    path.unlink()  # gone is not repaired
    resume(project)
    assert said(project) == [f"JSON illisible: {identifier}.json"]
    path.write_bytes(good)
    resume(project)
    assert said(project) == [] and path.read_bytes() == good
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


def test_an_error_met_while_the_lock_was_taken_leaves_too(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A second look during a long analysis: it gives up, and the next one says what is true."""
    _runtime, project = delivered
    original, tries = cd._lock, [0]

    @contextlib.contextmanager
    def busy(path: Path, **options: Any) -> Any:
        tries[0] += 1
        if tries[0] == 1:
            raise cd.ChangeError("verrou du dossier de changement déjà pris")
        with original(path, **options):
            yield

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_lock", busy)
        assert resume(project)["status"] == "ERROR"
    assert said(project) == ["verrou du dossier de changement déjà pris"]
    refused(project)
    resume(project)
    assert said(project) == []


def test_the_removal_opens_nothing_else(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The lines nobody read, and the commit nobody analysed, still forbid the closure."""
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    refresh(runtime, project, SECOND)
    good = broken_map(project)
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert said(project) == []
    assert "A_EXAMINER" in refused(project)


def test_a_sending_still_uncertain_stays_so(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    interrupted(desk, monkeypatch)
    write_json(desk.reference / cd.MAP, {"schema": 1, "checks": []}, mode=0o600)
    resume(desk.reference)
    good, sent = broken_map(desk.reference), desk.writes()
    (desk.reference / cd.MAP).write_bytes(good)
    resume(desk.reference)
    assert said(desk.reference) == [] and desk.writes() == sent
    assert cd._project_closure(desk.reference, desk.dossier)["closure_possible"] is not True
    refused(desk.reference)


@pytest.mark.parametrize("size", [None, cd.MAX_FILE_BYTES - 10], ids=["ordinaire", "plein"])
def test_it_leaves_whatever_the_size_of_the_dossier(
        desk: Desk, size: int | None) -> None:  # noqa: F811
    dossier = published(desk)
    write_json(desk.reference / cd.MAP, {"schema": 1, "checks": []}, mode=0o600)
    resume(desk.reference)
    path = cd.dossier_path(desk.reference, dossier["id"])
    if size is not None:
        fill(desk, desk.dossier, size, compact=True)
    raw, sent = path.read_bytes(), desk.writes()
    good = broken_map(desk.reference)
    (desk.reference / cd.MAP).write_bytes(good)
    resume(desk.reference)
    assert said(desk.reference) == [] and path.read_bytes() == raw and desk.writes() == sent
    assert cd.abandon_dossier(desk.reference, dossier["id"], "Fin")["closed"]


# ------------------------------------------------------------------- CA-611-34

ROW = "état de dépôt invalide"


def broken_row(project: Path) -> dict[str, Any]:
    """Changed by hand in the state of the project; what it was."""
    state = read_json(project / cd.STATE)
    good = state["repositories"][LINKED]
    state["repositories"][LINKED] = {**good, "context_stale": "non"}
    write_json(project / cd.STATE, state, mode=0o600)
    return dict(good)


def repaired_row(project: Path, good: dict[str, Any]) -> None:
    state = read_json(project / cd.STATE)
    state["repositories"][LINKED] = good
    write_json(project / cd.STATE, state, mode=0o600)


def test_a_second_cause_never_hides_the_first(delivered: tuple[Path, Path]) -> None:
    """The journey of the counter-audit, then each repair in turn."""
    _runtime, project = delivered
    good_map = broken_map(project)
    good_row = broken_row(project)
    resume(project)
    assert said(project) == [ROW, MAP_UNREADABLE]
    for _ in range(3):
        resume(project)
    assert said(project) == [ROW, MAP_UNREADABLE]
    (project / cd.MAP).write_bytes(good_map)  # the first is repaired, not the second
    resume(project)
    assert said(project) == [ROW, MAP_UNREADABLE]
    refused(project)
    repaired_row(project, good_row)
    resume(project)
    assert said(project) == []
    identifier = cd.list_dossiers(project)[0]["id"]
    assert cd.close_dossier(project, identifier, "Fini")["closed"]["state"] == "CLOS"


def test_the_first_stays_when_only_the_second_is_repaired(delivered: tuple[Path, Path]) -> None:
    _runtime, project = delivered
    good_map, good_row = broken_map(project), broken_row(project)
    resume(project)
    repaired_row(project, good_row)
    resume(project)
    assert sorted(said(project)) == sorted([ROW, MAP_UNREADABLE])
    refused(project)
    (project / cd.MAP).write_bytes(good_map)
    resume(project)
    assert said(project) == []


@pytest.mark.parametrize("other", [
    "disque plein", {"scope": [SECRET]}, [SECRET], False], ids=repr)
@pytest.mark.parametrize("order", ["avant", "après"])
def test_only_the_repaired_cause_leaves(
        delivered: tuple[Path, Path], other: Any, order: str) -> None:
    _runtime, project = delivered
    path = project / cd.STATE
    unreadable = not isinstance(other, str)
    if order == "avant":
        kept = other if unreadable else {**REAL, "reason": other}
        write_json(path, {**read_json(path), "project_error": kept}, mode=0o600)
    good = broken_map(project)
    if order == "après":
        kept = other if unreadable else {**REAL, "reason": other}
        seen = read_json(path)["project_error"]
        write_json(path, {**read_json(path), "project_error": {**seen, "before": kept}},
                   mode=0o600)
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert read_json(path)["project_error"] == kept
    assert MAP_UNREADABLE not in str(said(project))
    assert not any(SECRET in text for text in consulted(project))
    refused(project)


@pytest.mark.parametrize("found", ["deux causes", "illisible"])
def test_a_delivery_leaves_every_independent_cause(
        delivered: tuple[Path, Path], found: str) -> None:
    """One more delivery refused, then done: only its own error comes and goes."""
    _runtime, project = delivered
    path = project / cd.STATE
    kept = [SECRET] if found == "illisible" else {
        **REAL, "reason": "disque plein", "before": {**REAL, "reason": MAP_UNREADABLE}}
    write_json(path, {**read_json(path), "project_error": kept}, mode=0o600)
    package(project, {"VERSION": "18"})
    manifest = project / "deliverables/package_manifest.json"
    good = manifest.read_bytes()
    write_json(manifest, read_json(manifest) | {"aggregate_sha256": "0" * 64})
    for _ in range(2):
        assert cd.prepare_delivery_safely(ROOT, project)["status"] == "ERROR"
    error = read_json(path)["project_error"]
    assert error["scope"] == "delivery" and error["before"] == kept
    manifest.write_bytes(good)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    assert cd.process_delivery_safely(ROOT, project)["results"][0]["status"] == "ANALYSED"
    assert read_json(path)["project_error"] == kept


def test_a_refused_delivery_is_still_done_again_after_another_error(
        delivered: tuple[Path, Path]) -> None:
    """Hidden by the next error, it was never analysed and nothing said so."""
    _runtime, project = delivered
    package(project, {"VERSION": "18"})
    approve(project)
    manifest = project / "deliverables/package_manifest.json"
    good = manifest.read_bytes()
    write_json(manifest, read_json(manifest) | {"aggregate_sha256": "0" * 64})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "ERROR"
    cd._record_project_error(project, "disque plein")
    manifest.write_bytes(good)
    assert resume(project)["results"][0]["status"] == "ANALYSED"
    assert said(project) == ["disque plein"]


def test_more_causes_than_places_are_said_and_never_leave_alone(
        delivered: tuple[Path, Path]) -> None:
    _runtime, project = delivered
    path = project / cd.STATE
    reasons = ["disque plein", "JSON illisible: project.json", MAP_UNREADABLE, ROW,
               *(f"erreur synthétique {number}" for number in range(100))]
    for number, reason in enumerate(reasons, 1):
        cd._record_project_error(project, reason)
        assert reason in str(said(project)) and len(said(project)) == min(number, 2)
        if number == 4:
            assert all(row in str(said(project)) for row in reasons[:4])
    size = path.stat().st_size
    for reason in reasons[-3:] * 20:
        cd._record_project_error(project, reason)
    assert path.stat().st_size == size  # the same ones again take no more room
    resume(project)
    assert cd.TOO_MANY in refused(project)
    assert len(said(project)) == 2


@pytest.mark.parametrize("first, second", [
    (cd.RESTORE_FAILED + "essai", "disque plein"), ("disque plein", cd.RESTORE_FAILED + "essai")])
def test_a_restore_that_ends_only_takes_its_own_error(
        delivered: tuple[Path, Path], first: str, second: str) -> None:
    runtime, project = delivered
    for reason in (first, second):
        cd._record_project_error(project, reason)
    assert len(said(project)) == 2
    resume(project)
    assert said(project) == ["disque plein"]
    assert cd.after_restore(runtime) == 1
    assert said(project) == ["disque plein"]


def test_an_error_that_cannot_be_written_changes_nothing(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """No room left under the limit: the state keeps what it says, and the look says the rest."""
    _runtime, project = delivered
    broken_map(project)
    path = project / cd.STATE
    raw = path.read_bytes()
    monkeypatch.setattr(cd, "MAX_FILE_BYTES", len(raw) + 10)
    with pytest.raises(cd.FullError):
        cd._record_project_error(project, "disque plein")
    assert path.read_bytes() == raw
    assert resume(project) == {"status": "ERROR", "reason": MAP_UNREADABLE}
    assert said(project) == [MAP_UNREADABLE]


# ------------------------------------------------- what earlier versions really wrote

def test_a_project_followed_since_an_earlier_version_stays_usable(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the rules, which came later: read, analysed again, recovered and closed."""
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    refresh(runtime, project, SECOND)
    path = project / cd.STATE
    state = read_json(path)
    del state["repositories"][LINKED]["last_analysis"]["rules"]
    write_json(path, state, mode=0o600)
    dossier = cd.dossier_path(project, cd.list_dossiers(project)[0]["id"])
    value = read_json(dossier)
    del value["analyses"][0]["rules"]
    write_json(dossier, value, mode=0o600)
    assert cd.status(project)["errors"] == []
    good = broken_map(project)
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert said(project) == []
    assert refresh(runtime, project, THIRD)["change_analysis"]["status"] == "ANALYSED"
    assert cd.close_dossier(project, decided(project), "Fini")["closed"]["state"] == "CLOS"


def test_an_import_refuses_what_is_no_fingerprint(desk: Desk, tmp_path: Path) -> None:  # noqa: F811
    rows: list[Callable[[dict[str, Any]], Any]] = [
        lambda last: last.update(rules={"regle": [SECRET]}), lambda last: last.update(analysis_id="")]
    for number, damage in enumerate(rows):
        source, project = tmp_path / f"{number}.json", tmp_path / f"neuf-{number}"
        cd.export_project(desk.reference, source)
        envelope = read_json(source)
        del envelope["payload_sha256"]
        damage(envelope["state"]["repositories"][REPO]["last_analysis"])
        source.unlink()
        write_json(source, {**envelope, "payload_sha256": cd._digest(envelope)}, mode=0o600)
        shutil.copytree(desk.reference, project)
        shutil.rmtree(project / cd.CHANGES)
        (project / cd.STATE).unlink()
        (project / cd.MAP).unlink(missing_ok=True)
        assert outcome(lambda: cd.import_project(project, source)) == "REFUS"  # noqa: B023
        assert not (project / cd.STATE).exists()


def test_the_two_repositories_of_a_project_are_judged_together(two: Two) -> None:  # noqa: F811
    """A neighbour that is malformed could have said whose dossier it is."""
    desk, full, _other = two  # noqa: F811
    retitled(desk, full)
    follow(desk, named={"rules": {"regle": SECRET}, "target": {"commit": "a" * 40}})
    not_ended(desk, full)
    assert ELSEWHERE in str(cd.status(desk.reference)["errors"])


@pytest.mark.parametrize("seed", range(8))
def test_no_cause_is_ever_lost_whatever_the_order(
        delivered: tuple[Path, Path], seed: int) -> None:
    """Causes that come, are repaired and come back: each is said until its own check succeeds."""
    chance = random.Random(seed)
    _runtime, project = delivered
    good_map = (project / cd.MAP).read_bytes()
    good_row = read_json(project / cd.STATE)["repositories"][LINKED]
    left: set[str] = set()
    map_ok = row_ok = True
    for _step in range(30):
        action = chance.choice(["carte", "ligne", "autre", "livraison", "reprise", "reprise"])
        if action == "carte":
            map_ok = not map_ok
            (project / cd.MAP).write_bytes(good_map if map_ok else b"{")
        elif action == "ligne":
            if row_ok:
                good_row = broken_row(project)
            else:
                repaired_row(project, good_row)
            row_ok = not row_ok
        elif action == "autre" and len(left - {ROW, MAP_UNREADABLE}) < 3:
            left.add(reason := f"erreur synthétique {chance.randrange(5)}")
            cd._record_project_error(project, reason)
        elif action == "livraison":
            cd._record_project_error(project, "livraison refusée", scope="delivery")
            state = read_json(project / cd.STATE)
            cd._clear_delivery_error(state)
            write_json(project / cd.STATE, state, mode=0o600)
        elif action == "reprise":
            resume(project)
            if not row_ok:
                left.add(ROW)
            elif not map_ok:
                left.add(MAP_UNREADABLE)
            else:  # both are repaired: each may leave, unless it shares the place of others
                left = {row for row in left
                        if row not in {ROW, MAP_UNREADABLE} or row in str(said(project))}
        told = said(project)
        assert all(reason in str(told) for reason in left), (action, left, told)
        assert len(told) <= cd.MAX_CAUSES
        if left or not map_ok or not row_ok:
            refused(project)
