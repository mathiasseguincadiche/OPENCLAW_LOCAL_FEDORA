"""CA-611-24, CA-611-25 and CA-611-26: what the state of a project says, and what it does not.

A schema number has one exact form. A commit that two repositories share never says whose dossier
it is. An error nobody can read stays an error: it is said, kept, and it forbids any closure.
Real dossiers, synthetic services and values; files are compared byte for byte.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_inventory import ELSEWHERE, two  # noqa: F401
from test_change_dossier_persistence import paths
from test_change_dossier_proofs import everything, follow, not_ended, retitled
from test_change_dossier_repository import Two, due, naming, stale
from test_change_missions import REPO
from test_change_publications import (
    Desk,
    desk,  # noqa: F401
    opened,  # noqa: F401
)

from clawfedora import change_dossier as cd
from clawfedora import github_refresh
from clawfedora.project_common import read_json, write_json

UNREADABLE = "illisible ou incohérent"
SECRET = "valeur-synthetique-privee"


def state_of(desk: Desk) -> dict[str, Any]:  # noqa: F811
    return read_json(desk.reference / cd.STATE)


def put(desk: Desk, **fields: Any) -> None:  # noqa: F811
    write_json(desk.reference / cd.STATE, {**state_of(desk), **fields}, mode=0o600)


def outcome(call: Any) -> str:
    """A refusal written for a person, or whatever else came out."""
    try:
        call()
    except cd.ChangeError:
        return "REFUS"
    except Exception as exc:  # the defect looked for: an exception nobody meant
        return type(exc).__name__
    return "ACCEPTE"


# ------------------------------------------------------------------- CA-611-24

MISSING = object()
WRONG: dict[str, Any] = {
    "futur": 2, "negatif": -1, "zero": 0, "vrai": True, "faux": False, "1.0": 1.0, "1.5": 1.5,
    "texte-1": "1", "texte": "un", "liste-vide": [], "liste": [1], "objet": {"v": 1},
    "null": None, "absent": MISSING}


def test_only_the_exact_schema_number_is_read(two: Two) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    retitled(desk, full)
    due(desk)
    cd._record_project_error(desk.reference, "carte illisible")
    path, good = desk.reference / cd.STATE, state_of(desk)
    sent, found = desk.writes(), {}
    for name, schema in WRONG.items():
        value = {key: row for key, row in {**good, "schema": schema}.items() if row is not MISSING}
        write_json(path, value, mode=0o600)
        before = everything(desk)
        found[name] = {
            outcome(lambda: cd.status(desk.reference)),
            outcome(lambda: cd.command(desk.reference, "reprendre")),
            outcome(lambda: cd.prepare_context_recalculation(desk.reference, REPO)),
            outcome(lambda: cd.abandon_dossier(desk.reference, full, "Fin"))}
        assert cd.mentor_status(desk.reference)["state"] == "UNVERIFIED", name
        assert "Dossier de changement illisible" in cd.render_status_safely(desk.reference), name
        assert everything(desk) == before, name
    assert found == dict.fromkeys(WRONG, {"REFUS"}) and desk.writes() == sent
    write_json(path, good, mode=0o600)
    assert stale(desk) is True and "carte illisible" in cd.render_status(desk.reference)
    assert cd.load_dossier(desk.reference, other)["id"] == other


def test_newer_older_and_malformed_are_told_apart(desk: Desk) -> None:  # noqa: F811
    for schema, said in ((2, "plus récent"), (0, "incompatible"), (True, "sans numéro")):
        put(desk, schema=schema)
        with pytest.raises(cd.SchemaError, match=said):
            cd.status(desk.reference)
    (desk.reference / cd.STATE).unlink()
    assert cd._load_state(desk.reference) == cd._empty_state(desk.reference)
    assert not (desk.reference / cd.STATE).exists()


@pytest.mark.parametrize("where", ["enveloppe", "état", "dossier"])
def test_an_import_reads_the_same_exact_number(
        desk: Desk, tmp_path: Path, where: str) -> None:  # noqa: F811
    """Imported as it is, such a state would be refused at the next reading."""
    source, project = tmp_path / "export.json", tmp_path / "neuf"
    cd.export_project(desk.reference, source)
    value = read_json(source)
    del value["payload_sha256"]
    {"enveloppe": value, "état": value["state"], "dossier": value["dossiers"][0]}[where][
        "schema"] = True
    source.unlink()
    write_json(source, {**value, "payload_sha256": cd._digest(value)}, mode=0o600)
    shutil.copytree(desk.reference, project)
    shutil.rmtree(project / cd.CHANGES)
    (project / cd.STATE).unlink(missing_ok=True)
    (project / cd.MAP).unlink(missing_ok=True)
    with pytest.raises(cd.SchemaError):
        cd.import_project(project, source)
    assert not (project / cd.STATE).exists()


def test_a_dossier_whose_schema_is_no_number_is_refused(two: Two) -> None:  # noqa: F811
    desk, _full, other = two  # noqa: F811
    path = paths(desk, other)[0]
    good = read_json(path)
    found = {}
    for schema in (True, 1.0, False, "1", [], {}):
        write_json(path, {**good, "schema": schema}, mode=0o600)
        before = everything(desk)
        found[repr(schema)] = outcome(lambda: cd.load_dossier(desk.reference, other))
        assert everything(desk) == before
    assert set(found.values()) == {"REFUS"}, found


# ------------------------------------------------------------------- CA-611-25

def copy_of(desk: Desk, repository: str, commit: str) -> Path:  # noqa: F811
    return github_refresh._directory(desk.reference, repository) / commit


def fork(desk: Desk, full: str) -> Path:  # noqa: F811
    """Another followed repository, with its own copy of the commit of this dossier."""
    follow(desk)
    commit = cd.load_dossier(desk.reference, full)["source"]["target"]["commit"]
    shutil.copytree(copy_of(desk, REPO, commit), copy_of(desk, ELSEWHERE, commit))
    manifest = copy_of(desk, ELSEWHERE, commit) / "manifest.json"
    write_json(manifest, {**read_json(manifest), "repository": ELSEWHERE})
    initial = github_refresh._initial(desk.reference, REPO)[0]
    shutil.copytree(initial, initial.with_name("GitHub-fork"))
    origin = initial.with_name("GitHub-fork") / ".source-provenance.json"
    write_json(origin, {**read_json(origin), "repository": ELSEWHERE})
    cd._snapshot_for_ref(desk.reference, ELSEWHERE, {"commit": commit})  # whole and readable
    return copy_of(desk, REPO, commit)


@pytest.mark.parametrize("copies", ["la sienne aussi", "celle du fork seulement"])
def test_a_fork_with_the_same_commit_takes_no_dossier(two: Two, copies: str) -> None:  # noqa: F811
    """The latest analysis of its own repository names it: nothing contradicts that."""
    desk, full, other = two  # noqa: F811
    mine = fork(desk, full)
    if copies != "la sienne aussi":
        shutil.rmtree(mine)
    retitled(desk, full)
    neighbour = paths(desk, other)[0].read_bytes()
    ended = cd.abandon_dossier(desk.reference, full, "Derniers états perdus")
    assert ended["closed"]["state"] == "ABANDONNE" and ended["source"]["repository"] == REPO
    assert paths(desk, other)[0].read_bytes() == neighbour


@pytest.mark.parametrize("latest", ["aucune", "d'un autre dossier"])
@pytest.mark.parametrize("copies", ["les deux", "fork seul"])
def test_when_nothing_tells_them_apart_it_is_said_so(
        two: Two, copies: str, latest: str) -> None:  # noqa: F811
    desk, full, other = two  # noqa: F811
    mine = fork(desk, full)
    known = state_of(desk)["repositories"][REPO]["last_analysis"]
    follow(desk, real=None if latest == "aucune" else {**known, "dossier_id": other})
    if copies == "fork seul":
        shutil.rmtree(mine)
    retitled(desk, full)
    not_ended(desk, full)
    with pytest.raises(cd.ChangeError) as refusal:
        cd.abandon_dossier(desk.reference, full, "Fin")
    assert "aussi connu pour" in str(refusal.value) and "est celle de" not in str(refusal.value)
    assert cd.abandon_dossier(desk.reference, other, "Le voisin reste utilisable")["closed"]


@pytest.mark.parametrize("kind", ["révision", "initial"])
def test_a_changed_copy_proves_nothing_and_still_raises_the_doubt(
        two: Two, kind: str) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    follow(desk, real=None)
    path = paths(desk, full)[0]
    naming(path, ELSEWHERE)
    value = read_json(path)
    initial, commit = github_refresh._initial(desk.reference, REPO)
    if kind == "initial":
        value["source"]["target"] = {"commit": commit}
        write_json(path, value, mode=0o600)
        (initial / "VERSION").chmod(0o600)  # kept read-only: someone had to force it
        (initial / "VERSION").write_text("modifié\n", encoding="utf-8")
    else:
        commit = value["source"]["target"]["commit"]
        (copy_of(desk, REPO, commit) / "files/VERSION").write_text("modifié\n", encoding="utf-8")
        with pytest.raises(ValueError, match="modifié depuis son approbation"):
            cd._snapshot_for_ref(desk.reference, REPO, {"commit": commit})
    not_ended(desk, full)


@pytest.mark.parametrize("target", ["sans copie", "livraison"])
def test_without_any_copy_the_accepted_limit_stays_as_it_is(
        two: Two, target: str) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    follow(desk, real=None)
    path = paths(desk, full)[0]
    value = read_json(path)
    value["source"]["target"] = {"commit": "c" * 40} if target == "sans copie" \
        else {"delivery": "d" * 64}
    write_json(path, value, mode=0o600, compact=True)
    assert cd.abandon_dossier(desk.reference, full, "Fin")["closed"]["state"] == "ABANDONNE"


# ------------------------------------------------------------------- CA-611-26

REAL = {"at": "2027-01-01T00:00:00Z", "scope": None, "reason": "carte illisible"}
READ: dict[str, tuple[Any, int]] = {
    "null": (None, 0), "valide": (REAL, 1),
    "avec-precedente": ({**REAL, "reason": "disque plein", "before": REAL}, 2)}
UNREAD: dict[str, tuple[Any, int]] = {
    "texte": (SECRET, 1), "texte-vide": ("", 1), "liste-vide": ([], 1), "liste": ([SECRET], 1),
    "entier": (3, 1), "zero": (0, 1), "flottant": (1.5, 1), "vrai": (True, 1), "faux": (False, 1),
    "objet-vide": ({}, 1), "objet": ({"secret": SECRET}, 1),
    "motif-invalide": ({**REAL, "reason": [SECRET]}, 1),
    "motif-vide": ({**REAL, "reason": " "}, 1),
    "motif-invalide-livraison": ({"scope": "delivery", "reason": 3}, 1),
    "portee-invalide": ({**REAL, "scope": [SECRET]}, 1),
    "avant-texte": ({**REAL, "before": SECRET}, 2), "avant-liste": ({**REAL, "before": []}, 2),
    "avant-objet": ({**REAL, "before": {"scope": SECRET}}, 2),
    "avant-livraison": ({**REAL, "scope": "delivery", "before": SECRET}, 1),
    "empile": ({**REAL, "before": {**REAL, "before": {**REAL, "before": SECRET}}}, 3)}


@pytest.mark.parametrize("name", [*READ, *UNREAD])
def test_an_error_nobody_can_read_is_said_and_kept(desk: Desk, name: str) -> None:  # noqa: F811
    due(desk)
    stored, count = {**READ, **UNREAD}[name]
    put(desk, project_error=stored)
    before, sent = everything(desk), desk.writes()
    report = cd.status(desk.reference)
    texts = [str(report), cd.render_status(desk.reference), str(cd.mentor_status(desk.reference)),
             cd.command(desk.reference, "liste")]
    assert everything(desk) == before
    assert len(report["errors"]) == count
    assert all(SECRET not in text for text in texts)
    if name in UNREAD:
        assert report["state"] == "ANALYSE_DUE" and UNREADABLE in texts[1]
        assert cd.mentor_status(desk.reference)["state"] == "ANALYSE_DUE"
        assert report["dossiers"][0]["closure_possible"] is None
        assert "ANALYSE_PROJET_EN_ERREUR" in str(cd._project_closure(
            desk.reference, cd.list_dossiers(desk.reference)[0])["blockers"])
    if "motif" not in name and isinstance(stored, dict) and stored.get("reason") and \
            name != "avant-livraison":
        assert "carte illisible" in texts[1]
    assert stale(desk) is True and desk.writes() == sent


@pytest.mark.parametrize("name", ["texte", "liste-vide", "faux", "objet", "avant-texte"])
def test_looking_again_and_new_errors_never_replace_it(desk: Desk, name: str) -> None:  # noqa: F811
    stored, _count = UNREAD[name]
    put(desk, project_error=stored)
    sent = desk.writes()
    assert UNREADABLE in cd.command(desk.reference, "reprendre")
    assert state_of(desk)["project_error"] == stored and desk.writes() == sent

    cd._record_project_error(desk.reference, "livraison refusée", scope="delivery")
    state = state_of(desk)
    cd._clear_delivery_error(state)
    assert state["project_error"] == stored
    put(desk, project_error=state["project_error"])  # the delivery was done again
    for reason in ("disque plein", "carte illisible", "disque plein"):
        cd._record_project_error(desk.reference, reason)
        # A readable cause before it is dated again when it is met again; the rest never moves.
        assert state_of(desk)["project_error"]["before"] == (
            stored["before"] if name == "avant-texte" else stored)
        assert name != "avant-texte" or "carte illisible" in cd.render_status(desk.reference)
        assert UNREADABLE in cd.render_status(desk.reference)
        assert reason in cd.render_status(desk.reference)
    assert cd.abandon_dossier(desk.reference, desk.dossier["id"], "Fin")["closed"]
    assert cd.status(desk.reference)["state"] == "ANALYSE_DUE"


def test_an_independent_error_outlives_a_delivery_that_is_done_again(desk: Desk) -> None:  # noqa: F811
    cd._record_project_error(desk.reference, "carte illisible")
    before = state_of(desk)["project_error"]
    cd._record_project_error(desk.reference, "livraison refusée", scope="delivery")
    cd._record_project_error(desk.reference, "livraison encore refusée", scope="delivery")
    assert "carte illisible" in str(cd.status(desk.reference)["errors"])
    state = state_of(desk)
    cd._clear_delivery_error(state)
    assert state["project_error"] == before


@pytest.mark.parametrize("field, value", [
    ("last_error", SECRET), ("last_error", []), ("last_error", {"target": SECRET}),
    ("pending", SECRET), ("last_analysis", [1]), ("remote", SECRET), (None, SECRET)], ids=repr)
def test_what_is_followed_for_a_repository_is_read_with_the_same_care(
        desk: Desk, field: str | None, value: Any) -> None:  # noqa: F811
    state = state_of(desk)
    state["repositories"][REPO] = value if field is None else {
        **state["repositories"][REPO], field: value}
    put(desk, repositories=state["repositories"])
    before = everything(desk)
    report, text = cd.status(desk.reference), cd.render_status(desk.reference)
    assert report["state"] == "ANALYSE_DUE" and UNREADABLE in text
    assert report["dossiers"][0]["closure_possible"] is None
    assert SECRET not in text + str(report) + str(cd.mentor_status(desk.reference))
    assert outcome(lambda: cd.prepare_context_recalculation(desk.reference, REPO)) == "REFUS"
    assert everything(desk) == before
    cd.command(desk.reference, "reprendre")
    assert state_of(desk)["repositories"] == state["repositories"]


def test_coherent_files_bring_the_project_back(two: Two) -> None:  # noqa: F811
    desk, full, _other = two  # noqa: F811
    before, report = everything(desk), cd.status(desk.reference)
    put(desk, project_error=SECRET)
    retitled(desk, full)
    assert cd.status(desk.reference) != report
    for path, raw in before.items():
        path.write_bytes(raw)
    assert cd.status(desk.reference) == report
    assert cd.abandon_dossier(desk.reference, full, "Fin")["source"]["repository"] == REPO
