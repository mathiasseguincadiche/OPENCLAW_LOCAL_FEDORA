"""CA-611-41: a fingerprint says what a delivery is, never that a person approved it.

After a refusal, a look only takes up again a delivery that was really approved: the one that
waits, the last one analysed, or the very files sealed by both audits of the completed project.
Everything is read again from the disk. Synthetic values and services; the two last journeys go
through the real audits, the real final approval and the real approved revision.
"""
from __future__ import annotations

import contextlib
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_change_dossier_delivery import (
    WITH,
    analysed,
    analyses,
    evidence,
    identity,
    independent,
    once,
    proven,
    row_of,
    unreadable_error,
    waiting,
)
from test_change_dossier_errors import MAP_UNREADABLE, delivered, refused, resume, said  # noqa: F401
from test_change_dossier_saturated import fill
from test_change_dossier_trust import (
    analysed_delivery,
    chain,
    changed_mark,
    manifest_of,
    refused_deliveries,
)
from test_change_end_to_end import COMPOSE, OUTPUT, deliver, repository
from test_change_independent_audit import add_rule, review
from test_change_publications import Desk
from test_change_triggers import FIRST, ROOT, approve, fixture, package, write_map

from clawfedora import change_dossier as cd
from clawfedora import project_ui
from clawfedora.project_common import read_json, write_json
from clawfedora.project_engine import store_verdict, transition_project
from clawfedora.project_revision import revise
from clawfedora.project_worker import run_project_tasks

SAID = "aucune approbation connue"


def bad_manifest(project: Path) -> Callable[[], Any]:
    path = manifest_of(project)
    good = path.read_bytes()
    write_json(path, read_json(path) | {"aggregate_sha256": "0" * 64})
    return lambda: path.write_bytes(good)


def no_manifest(project: Path) -> Callable[[], Any]:
    path = manifest_of(project)
    good = path.read_bytes()
    path.unlink()
    return lambda: path.write_bytes(good)


def bad_map(project: Path) -> Callable[[], Any]:
    path = project / cd.MAP
    good = path.read_bytes()
    path.write_bytes(b"{")
    return lambda: path.write_bytes(good)


DAMAGE: dict[str, Callable[[Path], Callable[[], Any]]] = {
    "manifeste faux": bad_manifest, "manifeste absent": no_manifest, "carte illisible": bad_map}
damages = pytest.mark.parametrize("damage", DAMAGE.values(), ids=DAMAGE)


def refuse(project: Path, damage: Callable[[Path], Callable[[], Any]] = bad_manifest, *,
           approved: bool = True) -> tuple[str, Callable[[], Any]]:
    """Delivery B, refused while it is prepared; its fingerprint, and the repair of the cause."""
    aggregate = package(project, {"VERSION": "19"})
    if approved:
        approve(project)
    repair = damage(project)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "ERROR"
    assert refused_deliveries(project) == 1
    return aggregate, repair


def by_resume(project: Path) -> None:
    resume(project)


def by_analysis(project: Path) -> None:
    try:
        cd.analyse_project(project, repo_root=ROOT)
    except cd.ChangeError as exc:
        assert SAID in str(exc)


def by_command(project: Path) -> None:
    cd.command(project, "reprendre", repo_root=ROOT)


WAYS = {"reprendre": by_resume, "analyser": by_analysis, "commande": by_command}
ways = pytest.mark.parametrize("look", WAYS.values(), ids=WAYS)


def not_taken(project: Path, before: dict[str, bytes], aggregate: str, first: Any) -> None:
    """Nothing on disk speaks of it, the project still says that something is due, and no closure."""
    assert evidence(project) == before
    row = row_of(project)
    assert ((row["pending"] or {}).get("target") or {}).get("delivery") != aggregate
    assert analysed_delivery(project) == first
    assert aggregate not in str(analyses(project))
    assert refused_deliveries(project) == 1
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    refused(project)


# ------------------------------------------------------------------- the counter-audit

@damages
@ways
@pytest.mark.parametrize("before_it", [False, True], ids=["rien n'attend", "A attend"])
@pytest.mark.parametrize("approved", [False, True], ids=["B inconnue", "B approuvée"])
def test_a_refusal_does_not_approve_what_comes_next(
        delivered: tuple[Path, Path], damage: Any, look: Any, before_it: bool,  # noqa: F811
        approved: bool) -> None:
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    kept = waiting(project) if before_it else None
    _aggregate, repair = refuse(project, damage, approved=approved)
    repair()
    third = package(project, {"VERSION": "20"})
    for _ in range(3):
        look(project)
        not_taken(project, before, third, first)
        pending = row_of(project)["pending"]
        assert (pending["target"]["delivery"] if pending else None) == kept
    # A person really approves it: then, and only then, it is analysed under its own name.
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    cd.process_delivery_safely(ROOT, project)
    analysed(project, third)
    assert proven(project) == ["17", "20", "20"] and said(project) == []
    assert {name: raw for name, raw in evidence(project).items() if "snapshots" in name
            and name in before} == {name: raw for name, raw in before.items() if "snapshots" in name}
    look(project)
    assert proven(project) == ["17", "20", "20"]


def test_the_refusal_says_why_and_how_to_go_on(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    refuse(project)[1]()
    package(project, {"VERSION": "20"})
    text = cd.command(project, "reprendre", repo_root=ROOT)
    assert SAID in text and "remettre les fichiers approuvés" in text
    assert "révision approuvée" in text
    assert [SAID in reason for reason in said(project)] == [True]


# ------------------------------------------------------------------- what was approved goes on

@damages
@ways
@pytest.mark.parametrize("before_it", [False, True], ids=["rien n'attend", "A attend"])
def test_the_approved_delivery_is_done_once_repaired(
        delivered: tuple[Path, Path], damage: Any, look: Any, before_it: bool,  # noqa: F811
        ) -> None:
    """Nobody is asked again: both audits still seal these very files."""
    _runtime, project = delivered
    if before_it:
        waiting(project)
    aggregate, repair = refuse(project, damage)
    repair()
    look(project)
    analysed(project, aggregate)
    assert proven(project) == ["17", "19", "19"] and said(project) == []


@damages
@ways
def test_repaired_without_any_proof_it_waits_for_a_person(
        delivered: tuple[Path, Path], damage: Any, look: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    aggregate, repair = refuse(project, damage, approved=False)
    repair()
    for _ in range(2):
        look(project)
        not_taken(project, before, aggregate, first)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    look(project)
    analysed(project, aggregate)


@ways
def test_the_manifest_is_made_again_for_the_same_approved_files(
        delivered: tuple[Path, Path], look: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    aggregate, _repair = refuse(project)
    assert package(project, {"VERSION": "19"}) == aggregate
    look(project)
    analysed(project, aggregate)


@ways
@pytest.mark.parametrize("approved", [False, True], ids=["B inconnue", "B approuvée"])
def test_the_first_files_put_back_are_taken_up_again(
        delivered: tuple[Path, Path], look: Any, approved: bool) -> None:  # noqa: F811
    _runtime, project = delivered
    first = waiting(project)
    refuse(project, approved=approved)
    package(project, {"VERSION": "20"})
    look(project)
    assert package(project, {"VERSION": "18"}) == first
    look(project)
    analysed(project, first)
    assert proven(project) == ["17", "18", "18"] and said(project) == []


@ways
def test_an_incident_on_the_first_one_is_not_taken_for_a_missing_approval(
        delivered: tuple[Path, Path], look: Any) -> None:  # noqa: F811
    """Its own manifest is back, one of its files is not: that is what has to be said."""
    _runtime, project = delivered
    first = waiting(project)
    refuse(project, approved=False)
    package(project, {"VERSION": "18"})
    (project / "deliverables/VERSION").unlink()
    look(project)
    assert "absent" in row_of(project)["last_error"]["reason"] and SAID not in str(said(project))
    package(project, {"VERSION": "18"})
    look(project)
    analysed(project, first)


@ways
def test_the_last_one_analysed_put_back_ends_the_refusal(
        delivered: tuple[Path, Path], look: Any) -> None:  # noqa: F811
    _runtime, project = delivered
    first = analysed_delivery(project)
    refuse(project, approved=False)
    package(project, {"VERSION": "20"})
    look(project)
    assert package(project, {"VERSION": "17"}) == first
    look(project)
    assert analysed_delivery(project) == first and set(proven(project)) == {"17"}
    assert said(project) == [] and row_of(project)["pending"] is None


# ------------------------------------------------------------------- what the proof is worth

def report(project: Path, kind: str, **values: Any) -> None:
    path = project / f"evidence/{kind}_report.json"
    write_json(path, read_json(path) | values)


def sealed(project: Path, kind: str, **values: str | None) -> None:
    path = project / f"evidence/{kind}_report.json"
    inventory = read_json(path)["sealed_inventory"]
    for name, digest in values.items():
        inventory[f"deliverables/{name}"] = digest
    report(project, kind, sealed_inventory=inventory)


PROOFS: dict[str, Callable[[Path, str], Any]] = {
    "absent": lambda p, kind: (p / f"evidence/{kind}_report.json").unlink(),
    "illisible": lambda p, kind: (p / f"evidence/{kind}_report.json").write_text("{"),
    "échec": lambda p, kind: report(p, kind, verdict="FAIL"),
    "sans verdict": lambda p, kind: report(p, kind, verdict=None),
    "sans inventaire": lambda p, kind: report(p, kind, sealed_inventory=None),
    "inventaire vide": lambda p, kind: report(p, kind, sealed_inventory={}),
    "liste": lambda p, kind: report(p, kind, sealed_inventory=["deliverables/VERSION"]),
    "autre contenu": lambda p, kind: sealed(p, kind, VERSION="a" * 64),
    "un fichier de plus": lambda p, kind: sealed(p, kind, autre="a" * 64),
}


@pytest.mark.parametrize("damage", PROOFS.values(), ids=PROOFS)
@pytest.mark.parametrize("kind", ["validation", "review"])
def test_half_a_proof_is_none(
        delivered: tuple[Path, Path], damage: Any, kind: str) -> None:  # noqa: F811
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    aggregate, repair = refuse(project)
    repair()
    damage(project, kind)
    resume(project)
    not_taken(project, before, aggregate, first)
    approve(project)
    resume(project)
    analysed(project, aggregate)


def test_audits_alone_do_not_approve(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Sealed and refused, but the project was not completed: nobody has approved anything."""
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    aggregate, repair = refuse(project)
    repair()
    manifest = read_json(project / "project.json")
    write_json(project / "project.json", manifest | {"status": "PACKAGING"})
    with pytest.raises(cd.ChangeError, match=SAID):
        cd.prepare_delivery(ROOT, project, resumed=True)
    resume(project)
    assert evidence(project) == before and analysed_delivery(project) == first
    assert row_of(project)["pending"] is None and refused_deliveries(project) == 1
    write_json(project / "project.json", manifest)
    resume(project)
    analysed(project, aggregate)


def test_a_file_changed_and_a_file_added_are_not_what_was_approved(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    aggregate, _repair = refuse(project)
    for files in ({"VERSION": "20"}, {"VERSION": "19", "note.txt": "x"}, {}):
        other = package(project, files)
        resume(project)
        not_taken(project, before, other, first)
    package(project, {"VERSION": "19"})
    resume(project)
    analysed(project, aggregate)


# ------------------------------------------------------------------- among other errors

@pytest.mark.parametrize("name", WITH)
@pytest.mark.parametrize("later", [False, True], ids=["avant", "après"])
@pytest.mark.parametrize("before_it", [False, True], ids=["rien n'attend", "A attend"])
def test_no_other_event_approves_it(
        delivered: tuple[Path, Path], name: str, later: bool, before_it: bool,  # noqa: F811
        ) -> None:
    runtime, project = delivered
    event = WITH[name]
    if not later:
        event(project, runtime)
    if before_it:
        waiting(project)
    _aggregate, repair = refuse(project)
    repair()
    third = package(project, {"VERSION": "20"})
    if later:
        event(project, runtime)
    for _ in range(4):
        resume(project)
        assert third not in str(analyses(project)) and "20" not in proven(project)
        assert third not in str(row_of(project)["pending"])
        assert cd.status(project)["state"] == "ANALYSE_DUE"
        refused(project)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    for _ in range(3):
        resume(project)
    assert third in str(analyses(project)) and row_of(project)["pending"] is None
    if event is independent:
        assert said(project) == ["disque plein"]
    elif event is unreadable_error:
        assert chain(project) == [["illisible"]]  # kept as it is
    else:
        assert said(project) == []


def test_an_old_refusal_seen_again_does_not_replace_a_newer_approval(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Hidden when A was approved, readable again afterwards: it is older, and proves nothing."""
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    refuse(project, approved=False)
    old = chain(project)[0]
    changed_mark(project, {"reason": ["illisible"], "before": old}, field="project_error")
    kept = waiting(project)
    approve(project)
    changed_mark(project, old, field="project_error")
    third = package(project, {"VERSION": "20"})
    for _ in range(2):
        resume(project)
        not_taken(project, before, third, first)
        assert row_of(project)["pending"]["target"]["delivery"] == kept
    package(project, {"VERSION": "18"})
    resume(project)
    analysed(project, kept)


def test_a_hidden_refusal_approves_nothing(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    refuse(project)
    hidden = {"reason": ["illisible"], "before": chain(project)[0]}
    changed_mark(project, hidden, field="project_error")
    third = package(project, {"VERSION": "20"})
    for _ in range(3):
        resume(project)
        assert evidence(project) == before and analysed_delivery(project) == first
        assert third not in str(row_of(project)["pending"])
        refused(project)
    assert chain(project)[-2:] == [hidden, hidden["before"]]


def test_a_new_error_during_the_look_stays(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    aggregate, repair = refuse(project)
    repair()
    original = cd._known_delivery
    run = once(lambda: cd._record_project_error(project, "disque plein"))

    def meanwhile(*args: Any) -> Any:
        result = original(*args)
        late.append(result)
        return result

    late: list[bool] = []
    after = cd._delivery_after

    def reading(*args: Any) -> Any:
        run()
        return after(*args)

    with monkeypatch.context() as patched:
        patched.setattr(cd, "_known_delivery", meanwhile)
        patched.setattr(cd, "_delivery_after", reading)
        resume(project)
    assert late == [True] and analysed_delivery(project) == aggregate
    assert said(project) == ["disque plein"]


# ------------------------------------------------------------------- something moves meanwhile

@pytest.mark.parametrize("moment", ["_known_delivery", "_documentary_inputs", "_delivery_after"])
def test_replaced_after_the_proof_was_read_it_is_still_not_analysed(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        moment: str) -> None:
    """Put at an exact moment: repeatable, but no real concurrency."""
    _runtime, project = delivered
    aggregate, repair = refuse(project)
    repair()
    third = identity({"VERSION": "20"})
    run = once(lambda: package(project, {"VERSION": "20"}))
    original = getattr(cd, moment)

    def meanwhile(*args: Any, **options: Any) -> Any:
        result = original(*args, **options)
        run()
        return result

    with monkeypatch.context() as patched:
        patched.setattr(cd, moment, meanwhile)
        resume(project)
    for _ in range(2):
        assert third not in str(analyses(project)) and "20" not in proven(project)
        resume(project)
    package(project, {"VERSION": "19"})
    resume(project)
    analysed(project, aggregate)


@ways
def test_replaced_while_the_last_one_is_analysed_again(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        look: Any) -> None:
    """The map has changed, the delivery is looked at again: another one came in between."""
    _runtime, project = delivered
    first, before = analysed_delivery(project), proven(project)
    add_rule(project, review("relire", "VERSION", "docs/exploitation.md"))
    third = identity({"VERSION": "20"})
    run = once(lambda: package(project, {"VERSION": "20"}))
    original = cd._delivery_moved
    found: list[bool] = []

    def meanwhile(*args: Any) -> bool:
        found.append(original(*args))
        run()
        return found[-1]

    with monkeypatch.context() as patched, contextlib.suppress(cd.ChangeError):
        patched.setattr(cd, "_delivery_moved", meanwhile)
        look(project)
    assert found[0]
    assert analysed_delivery(project) == first and proven(project) == before
    assert third not in str(analyses(project)) and third not in str(row_of(project)["pending"])
    package(project, {"VERSION": "17"})
    look(project)
    assert analysed_delivery(project) == first and set(proven(project)) == {"17"}
    assert len(proven(project)) > len(before) and said(project) == []


def test_another_process_does_not_approve_it_either(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """A real second process, which only knows what is on the disk."""
    _runtime, project = delivered
    before, first = evidence(project), analysed_delivery(project)
    aggregate, _repair = refuse(project)
    code = ("import sys; from pathlib import Path; from clawfedora import change_dossier as cd; "
            "cd.catch_up_safely(Path(sys.argv[1]), Path(sys.argv[2]))")
    third = package(project, {"VERSION": "20"})
    command = [sys.executable, "-c", code, str(project), str(ROOT)]
    subprocess.run(command, check=True, timeout=60)
    not_taken(project, before, third, first)
    package(project, {"VERSION": "19"})
    subprocess.run(command, check=True, timeout=60)
    analysed(project, aggregate)


# ------------------------------------------------------------------- near the limit

@pytest.mark.parametrize("room", [0, 40_000, 2_000_000], ids=["plein", "proche", "ordinaire"])
def test_the_size_of_the_dossier_changes_nothing_to_it(
        delivered: tuple[Path, Path], room: int) -> None:  # noqa: F811
    _runtime, project = delivered
    dossier = cd.list_dossiers(project)[0]
    fill(cast(Desk, SimpleNamespace(reference=project)), dossier, cd.MAX_FILE_BYTES - room,
         compact=True)
    before, first = evidence(project), analysed_delivery(project)
    aggregate, _repair = refuse(project)
    third = package(project, {"VERSION": "20"})
    resume(project)
    not_taken(project, before, third, first)
    package(project, {"VERSION": "19"})
    path = cd.dossier_path(project, dossier["id"])
    resume(project)
    if not room:
        assert path.read_bytes() == before[path.relative_to(project).as_posix()]
        assert cd.abandon_dossier(project, dossier["id"], "Plein")["closed"]["state"] == "ABANDONNE"
        resume(project)
        assert path.read_bytes() == before[path.relative_to(project).as_posix()]
    assert path.stat().st_size <= cd.MAX_FILE_BYTES == 16_000_000
    analysed(project, aggregate)


# ------------------------------------------------------------------- the real approval

def real(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, bytes]:
    """Audited, packaged and approved for real, while the map cannot be read: refused."""
    runtime, project, _content = fixture(tmp_path, monkeypatch, {FIRST: repository("16")})
    write_map(project, {OUTPUT: "compose.yaml"})
    good = (project / cd.MAP).read_bytes()
    (project / cd.MAP).write_bytes(b"{")
    deliver(runtime, project, COMPOSE.format("17"))
    assert read_json(project / "project.json")["status"] == "COMPLETE"
    assert refused_deliveries(project) == 1 and cd.list_dossiers(project) == []
    return runtime, project, good


def kept_versions(project: Path) -> list[str]:
    rows = [record["target"] for dossier in cd.list_dossiers(project)
            for record in dossier["analyses"]]
    return [(project / row["snapshot"] / "compose.yaml").read_text(encoding="utf-8")
            for row in rows if "snapshot" in row]


def test_a_real_approval_survives_the_incident(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, project, good = real(tmp_path, monkeypatch)
    resume(project)
    assert cd.list_dossiers(project) == [] and MAP_UNREADABLE in str(said(project))
    (project / cd.MAP).write_bytes(good)
    resume(project)
    assert kept_versions(project) == [COMPOSE.format("17")]
    assert analysed_delivery(project) == read_json(manifest_of(project))["aggregate_sha256"]
    assert said(project) == []


def test_another_file_needs_a_real_revision_and_a_real_approval(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, good = real(tmp_path, monkeypatch)
    (project / cd.MAP).write_bytes(good)
    package(project, {"compose/compose.yaml": COMPOSE.format("18")})
    for _ in range(2):
        resume(project)
        assert cd.list_dossiers(project) == [] and SAID in str(said(project))
        assert row_of(project)["last_analysis"] is None and row_of(project)["pending"] is None

    revise(project, "compose", "Passer à PostgreSQL 18", human_approved=True)
    resume(project)
    assert cd.list_dossiers(project) == []

    def answer(*_args: Any, **_options: Any) -> dict[str, Any]:
        return {"files": {OUTPUT: COMPOSE.format("18")}, "summary": "refait"}

    run_project_tasks(ROOT, runtime, project, runner=answer)
    store_verdict(ROOT, project, "validation", "PASS", [], reviewer="auditeur-qualite")
    transition_project(ROOT, project, "REVIEW", actor="auditeur-qualite", reason="audit")
    store_verdict(ROOT, project, "review", "PASS", [], reviewer="auditeur-qualite")
    resume(project)
    assert cd.list_dossiers(project) == []  # audited, not approved yet
    project_ui.complete(ROOT, runtime, project)
    assert kept_versions(project) == [COMPOSE.format("18")]
    assert analysed_delivery(project) == read_json(manifest_of(project))["aggregate_sha256"]
    assert said(project) == []
    resume(project)
    assert kept_versions(project) == [COMPOSE.format("18")]
