"""CA-611-40: an analysis is the proof of the delivery it names, and of no other.

After each journey every analysis kept is read again from the disk: the copy it points to holds the
very files of the delivery whose fingerprint it bears, on the very commit it says, and nothing else.
Real deliveries, dossiers, restores and second processes; synthetic values and services. Where an
event must fall at an exact moment it is put there: repeatable, but that is no real concurrency.
"""
from __future__ import annotations

import hashlib
import itertools
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_change_delivery_integration import complete_with_real_analysis
from test_change_dossier_errors import (
    MAP_UNREADABLE,
    Cut,
    decided,
    delivered,  # noqa: F401
    refused,
    resume,
    said,
)
from test_change_dossier_saturated import fill
from test_change_dossier_trust import (
    analysed_delivery,
    chain,
    changed_mark,
    manifest_of,
    refused_deliveries,
    second_delivery,
)
from test_change_publications import Desk
from test_change_triggers import (
    FIRST,
    ROOT,
    SECOND,
    THIRD,
    approve,
    fixture,
    package,
    refresh,
    write_map,
)
from test_change_triggers import REPO as LINKED

from clawfedora import change_dossier as cd
from clawfedora.project_common import aggregate_records, read_json, write_json

Files = dict[str, str]
PLACE = "VERSION"  # the only delivered file whose place in the repository is known


def identity(files: Files) -> str:
    """The fingerprint of these files, made here from what they hold."""
    return aggregate_records([
        {"path": f"deliverables/{name}", "sha256": hashlib.sha256(text.encode()).hexdigest(),
         "size": len(text.encode())} for name, text in files.items()])


def contents(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


def row_of(project: Path) -> dict[str, Any]:
    row: dict[str, Any] = read_json(project / cd.STATE)["repositories"][LINKED]
    return row


def analyses(project: Path) -> list[dict[str, Any]]:
    """Every analysis kept, in each dossier and in the state of the project, as on the disk."""
    kept = [record for path in sorted((project / cd.CHANGES).glob("chg-*.json"))
            for record in read_json(path)["analyses"]]
    last = row_of(project)["last_analysis"]
    return [*kept, *([last] if last else [])]


def proven(project: Path, *known: Files) -> list[str]:
    """Each delivery analysed is the one it says. Its versions, in the order they were kept."""
    found = []
    for record in analyses(project):
        target = record["target"]
        if "delivery" not in target:
            continue
        root = project / target["snapshot"]
        kept, manifest = contents(root), read_json(root.parent / "manifest.json")
        digest = cd._content_digest(cd._folder_state(root))
        assert digest == manifest["digest"] == record["target_content_sha256"]
        version = kept.pop(PLACE).decode()
        files = next((row for row in known if row.get(PLACE) == version
                      and identity(row) == target["delivery"]), {PLACE: version})
        assert identity(files) == target["delivery"], "une empreinte désigne un autre contenu"
        commit = cd._snapshot_for_ref(project, LINKED, {"commit": target["repository_commit"]})
        base = contents(commit.root)
        base.pop(PLACE)
        assert kept == base, "la copie ne part pas du commit annoncé"
        found.append(version)
    return found


def evidence(project: Path) -> dict[str, bytes]:
    """All that proves something: dossiers, copies, map. Not the state, where refusals are said."""
    return {path.relative_to(project).as_posix(): path.read_bytes()
            for folder in (cd.CHANGES, cd.SNAPSHOTS) for path in (project / folder).rglob("*")
            if path.is_file() and not path.name.endswith(".lock")}


def waiting(project: Path, files: Files | None = None) -> str:
    """Delivery A, prepared and not analysed yet."""
    aggregate = package(project, files or {PLACE: "18"})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    return aggregate


def analysed(project: Path, aggregate: str, *known: Files) -> None:
    """That delivery ended well, under its own name; nothing waits and nothing is sent."""
    row = row_of(project)
    assert row["pending"] is None and row["last_error"] is None
    assert analysed_delivery(project) == aggregate
    assert proven(project, *known)
    assert all(not item.get("destinations") for dossier in cd.list_dossiers(project)
               for item in dossier["items"])


# ------------------------------------------------------------------- the ordinary journeys

def test_a_delivery_is_analysed_as_what_it_is(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    for version in ("18", "19", "18"):
        aggregate = waiting(project, {PLACE: version})
        assert cd.process_delivery_safely(ROOT, project)["results"][0]["status"] == "ANALYSED"
        analysed(project, aggregate)
    assert proven(project) == ["17", "18", "19", "18", "18"]
    assert len(cd.list_dossiers(project)) == 1


def test_the_same_delivery_again_adds_nothing(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    before = evidence(project)
    for _ in range(3):
        package(project, {PLACE: "17"})
        assert cd.prepare_delivery_safely(ROOT, project)["status"] == "DUPLICATE"
        cd.process_delivery_safely(ROOT, project)
        resume(project)
    assert evidence(project) == before and proven(project) == ["17", "17"]


def test_it_is_analysed_after_a_restart(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """By another real process, which only knows what is on the disk."""
    _runtime, project = delivered
    aggregate = waiting(project)
    code = ("import sys; from pathlib import Path; from clawfedora import change_dossier as cd; "
            "cd.catch_up_safely(Path(sys.argv[1]), Path(sys.argv[2]))")
    subprocess.run([sys.executable, "-c", code, str(project), str(ROOT)], check=True, timeout=60)
    analysed(project, aggregate)


def test_a_closed_dossier_does_not_move(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    closed = cd.close_dossier(project, decided_already(project), "Fini")["id"]
    raw = cd.dossier_path(project, closed).read_bytes()
    waiting(project)
    aggregate = package(project, {PLACE: "19"})
    assert resume(project)["results"][0]["status"] == "ERROR"
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    resume(project)
    analysed(project, aggregate)
    assert cd.dossier_path(project, closed).read_bytes() == raw
    assert len(cd.list_dossiers(project)) == 2


def decided_already(project: Path) -> str:
    return next(str(row["id"]) for row in cd.list_dossiers(project) if row.get("closed") is None)


def test_an_empty_delivery_is_one_too(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    (project / "deliverables" / PLACE).unlink()
    aggregate = package(project, {})
    assert aggregate == identity({})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    resume(project)
    assert analysed_delivery(project) == aggregate and row_of(project)["pending"] is None
    root = project / row_of(project)["last_analysis"]["target"]["snapshot"]
    assert (root / PLACE).read_text(encoding="utf-8") == "16"  # the commit's own file


# ------------------------------------------------------------------- another one in its place

def only_manifest(project: Path) -> None:
    package(project, {PLACE: "19"})
    (project / "deliverables" / PLACE).write_text("18", encoding="utf-8")


def unreadable(project: Path) -> None:
    package(project, {PLACE: "19"})
    manifest_of(project).write_text("{", encoding="utf-8")


REPLACED: dict[str, Callable[[Path], Any]] = {
    "une autre livraison": lambda project: package(project, {PLACE: "19"}),
    "une livraison plus grande": lambda project: package(project, {PLACE: "19", "note.txt": "n"}),
    "un fichier ajouté": lambda project: package(project, {PLACE: "18", "note.txt": "n"}),
    "une livraison vide": lambda project: package(project, {}),
    "le manifeste seul": only_manifest,
    "un manifeste illisible": unreadable,
    "le manifeste disparu": lambda project: manifest_of(project).unlink(),
    "un fichier seul": lambda project: (project / "deliverables" / PLACE).write_text("19"),
    "un fichier de même taille": lambda project: (project / "deliverables" / PLACE).write_text("81"),
    "un fichier disparu": lambda project: (project / "deliverables" / PLACE).unlink(),
}
replaced = pytest.mark.parametrize("change", REPLACED.values(), ids=REPLACED)


@replaced
@pytest.mark.parametrize("way", ["reprendre", "analyser", "livraison"])
def test_what_replaced_a_waiting_delivery_is_never_analysed_in_its_name(
        delivered: tuple[Path, Path], change: Callable[[Path], Any], way: str) -> None:  # noqa: F811
    _runtime, project = delivered
    first, before = analysed_delivery(project), evidence(project)
    aggregate = waiting(project)
    change(project)
    for _ in range(3):
        if way == "reprendre":
            found = resume(project)["results"][0]
        elif way == "analyser":
            found = cd.analyse_project(project, repo_root=ROOT)
        else:
            found = cd.process_delivery_safely(ROOT, project)["results"][0]
        assert found["status"] == "ERROR" and found["reason"]
        assert evidence(project) == before, "un refus n'écrit aucune preuve"
        row = row_of(project)
        assert row["pending"]["target"]["delivery"] == aggregate
        assert row["last_error"]["target"]["delivery"] == aggregate
        assert analysed_delivery(project) == first
    refused(project)
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    # Its own files back: it is analysed, once.
    assert package(project, {PLACE: "18"}) == aggregate
    resume(project)
    analysed(project, aggregate)
    assert proven(project) == ["17", "18", "18"]


def test_a_file_the_manifest_does_not_name_is_not_part_of_it(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """The prepared delivery is still whole: it is analysed, and the other file is not taken in."""
    _runtime, project = delivered
    aggregate = waiting(project)
    (project / "deliverables/intrus.txt").write_text("x", encoding="utf-8")
    resume(project)
    analysed(project, aggregate)
    assert "intrus" not in str(cd.list_dossiers(project))


def test_the_refusal_says_what_to_do(delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    waiting(project)
    package(project, {PLACE: "19"})
    reason = resume(project)["results"][0]["reason"]
    assert "n'est plus celle qui a été préparée" in reason and "faire valider" in reason
    assert reason in cd.render_status_safely(project)


@replaced
def test_a_new_delivery_really_validated_takes_its_place(
        delivered: tuple[Path, Path], change: Callable[[Path], Any]) -> None:  # noqa: F811
    _runtime, project = delivered
    waiting(project)
    change(project)
    resume(project)
    aggregate = package(project, {PLACE: "20"})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    assert cd.process_delivery_safely(ROOT, project)["results"][0]["status"] == "ANALYSED"
    analysed(project, aggregate)
    assert proven(project) == ["17", "20", "20"]


def test_a_project_reopened_forgets_the_one_that_was_replaced(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """The ordinary way out: an approved revision, then the new delivery. Nothing stays stuck."""
    runtime, project = delivered
    waiting(project)
    package(project, {PLACE: "19"})
    assert resume(project)["results"][0]["status"] == "ERROR"
    manifest = read_json(project / "project.json")
    write_json(project / "project.json", manifest | {"status": "IN_PROGRESS"})
    assert resume(project)["results"][0]["status"] == "NOT_VALIDATED"
    assert row_of(project)["pending"] is None and proven(project) == ["17", "17"]
    refresh(runtime, project, THIRD)
    assert row_of(project)["last_analysis"]["target"] == {"commit": THIRD}
    write_json(project / "project.json", manifest)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    resume(project)
    analysed(project, identity({PLACE: "19"}))


@pytest.mark.parametrize("way", ["reprendre", "analyser"])
def test_the_one_refused_after_it_is_done_under_its_own_name(
        delivered: tuple[Path, Path], way: str) -> None:  # noqa: F811
    """The second journey of the counter-audit: nothing in the history bears the first name."""
    _runtime, project = delivered
    before, first = evidence(project), waiting(project)
    aggregate, repair = second_delivery(project, "19")
    for _ in range(2):
        assert resume(project)["results"][0]["status"] == "ERROR"
        assert evidence(project) == before and refused_deliveries(project) == 1
    refused(project)
    repair()
    if way == "reprendre":
        assert [row["status"] for row in resume(project)["results"]] == ["ANALYSED"]
    else:
        assert cd.analyse_project(project, repo_root=ROOT)["status"] == "ANALYSED"
    analysed(project, aggregate)
    assert proven(project) == ["17", "19", "19"] and refused_deliveries(project) == 0
    assert first not in str(analyses(project))
    decided(project)
    assert cd.close_dossier(project, decided_already(project), "Fini")["closed"]["state"] == "CLOS"


def test_the_first_one_put_back_after_the_second_was_refused(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    aggregate = waiting(project)
    second_delivery(project, "19")
    assert package(project, {PLACE: "18"}) == aggregate
    resume(project)
    analysed(project, aggregate)
    assert proven(project) == ["17", "18", "18"] and refused_deliveries(project) == 0


# ------------------------------------------------------------------- files without a place

def test_another_delivery_never_keeps_the_files_of_the_last_one(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Same content in the repository, but not the same delivered files: each has its own proof."""
    _runtime, project = delivered
    versions: list[Files] = [
        {PLACE: "18", "note.txt": "un"}, {PLACE: "18", "note.txt": "deux"},
        {PLACE: "18", "note.txt": "deux", "ajout.txt": "x"}, {PLACE: "18", "ajout.txt": "x"},
        {PLACE: "18"}]
    for files in versions:
        aggregate = waiting(project, files)
        cd.process_delivery_safely(ROOT, project)
        analysed(project, aggregate, *versions)
        dossier = cd.list_dossiers(project)[0]
        assert {row["path"]: row["sha256"] for row in dossier["coverage"]["unlocated_deliveries"]} \
            == {f"deliverables/{name}": hashlib.sha256(text.encode()).hexdigest()
                for name, text in files.items() if name != PLACE}
    lines = {item["reasons"][0]["source"] for item in cd.list_dossiers(project)[0]["items"]}
    assert {"deliverables/note.txt", "deliverables/ajout.txt"} <= lines


def test_a_decision_does_not_pass_to_a_file_delivered_later(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    _runtime, project = delivered
    versions: list[Files] = [{PLACE: "18", "note.txt": "un"}, {PLACE: "18", "note.txt": "deux"}]
    waiting(project, versions[0])
    resume(project)
    dossier = cd.list_dossiers(project)[0]
    line = next(item["id"] for item in dossier["items"]
                if item["reasons"][0]["source"] == "deliverables/note.txt")
    cd.decide(project, dossier["id"], line, "ACCEPTE_NON_VERIFIE", "Lu dans cette livraison")
    waiting(project, versions[1])
    resume(project)
    item = next(row for row in cd.list_dossiers(project)[0]["items"] if row["id"] == line)
    assert item["invalidations"], "la décision portait sur l'ancien fichier"
    refused(project)


def test_a_commit_with_the_same_content_still_completes_the_reference(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {PLACE: "17"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    assert refresh(runtime, project, SECOND)["change_analysis"]["status"] == "REFERENCE_COMPLETED"
    target = row_of(project)["last_analysis"]["target"]
    assert target["commit"] == SECOND and target["delivery"] == identity({PLACE: "17"})
    assert len(cd.list_dossiers(project)) == 1


# ------------------------------------------------------------------- something moves meanwhile

def once(event: Callable[[], Any]) -> Callable[[], None]:
    done: list[bool] = []

    def run() -> None:
        if not done:
            done.append(True)
            event()
    return run


def reading(monkeypatch: pytest.MonkeyPatch, path: Path, event: Callable[[], Any]) -> None:
    """That event, right after this file was read for the first time."""
    original, run = Path.read_bytes, once(event)

    def read(self: Path) -> bytes:
        raw = original(self)
        if self == path:
            run()
        return raw

    monkeypatch.setattr(Path, "read_bytes", read)


def test_the_bytes_that_were_checked_are_the_ones_analysed(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    aggregate, path = waiting(project), project / "deliverables" / PLACE
    with monkeypatch.context() as patched:
        reading(patched, path, lambda: path.write_text("99", encoding="utf-8"))
        resume(project)
    assert path.read_text(encoding="utf-8") == "99"
    analysed(project, aggregate)
    assert proven(project) == ["17", "18", "18"]


def test_a_delivery_replaced_between_two_of_its_files_is_refused(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    old, new = {PLACE: "18", "z.txt": "un"}, {PLACE: "19", "z.txt": "deux"}
    before, _first = evidence(project), waiting(project, old)
    with monkeypatch.context() as patched:
        reading(patched, project / "deliverables" / PLACE, lambda: package(project, new))
        assert resume(project)["results"][0]["status"] == "ERROR"
    assert evidence(project) == before
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    resume(project)
    analysed(project, identity(new), new)


@pytest.mark.parametrize(("moment", "prepared"), [
    ("manifeste lu", False), ("manifeste lu", True), ("fichiers lus", False),
    ("fichiers lus", True), ("copie écrite", False)])  # written under the lock: none is prepared
def test_a_delivery_replaced_during_the_analysis_leaves_no_wrong_proof(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        moment: str, prepared: bool) -> None:
    _runtime, project = delivered
    first = waiting(project)

    def another() -> None:
        package(project, {PLACE: "19"})
        if prepared:
            assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"

    run = once(another)
    name = {"manifeste lu": "_package_records", "fichiers lus": "_delivery_after",
            "copie écrite": "_store_snapshot"}[moment]
    original = getattr(cd, name)

    def meanwhile(*args: Any, **options: Any) -> Any:
        result = original(*args, **options)
        run()
        return result

    with monkeypatch.context() as patched:
        patched.setattr(cd, name, meanwhile)
        cd.process_delivery_safely(ROOT, project)
    assert set(proven(project)) <= {"17", "18"}
    resume(project)
    assert set(proven(project)) <= {"17", "18", "19"}
    if prepared:
        analysed(project, identity({PLACE: "19"}))
    elif moment == "manifeste lu":
        assert row_of(project)["pending"]["target"]["delivery"] == first
        refused(project)
    else:
        analysed(project, first)


def test_a_copy_that_is_not_what_was_analysed_is_refused(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _runtime, project = delivered
    before, aggregate, original = evidence(project), waiting(project), cd.shutil.copytree

    def altered(source: Any, target: Any, **options: Any) -> Any:
        result = original(source, target, **options)
        if ".change-snapshot-" in str(target):
            (Path(target) / PLACE).write_text("99", encoding="utf-8")
        return result

    with monkeypatch.context() as patched:
        patched.setattr(cd.shutil, "copytree", altered)
        assert resume(project)["results"][0]["status"] == "ERROR"
    assert evidence(project) == before
    resume(project)
    analysed(project, aggregate)


@pytest.mark.parametrize("place", ["copie", "dossier", "état"])
@pytest.mark.parametrize("after", [False, True], ids=["avant", "après"])
def test_a_cut_during_the_analysis_is_taken_up_again(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str, after: bool) -> None:
    _runtime, project = delivered
    aggregate, original = waiting(project), cd._write

    def cut(path: Path, *args: Any, **options: Any) -> Any:
        here = "copie" if path.name == "manifest.json" else \
            "dossier" if path.name.startswith("chg-") else \
            "état" if path == project / cd.STATE else None
        if here != place:
            return original(path, *args, **options)
        if after:
            original(path, *args, **options)
        raise Cut

    with monkeypatch.context() as patched, pytest.raises(Cut):
        patched.setattr(cd, "_write", cut)
        cd.process_delivery_safely(ROOT, project)
    assert set(proven(project)) <= {"17", "18"}
    resume(project)
    analysed(project, aggregate)
    assert proven(project) == ["17", "18", "18"]


@pytest.mark.parametrize("place", ["copie", "dossier"])
def test_replaced_after_a_cut_it_is_still_not_analysed_in_its_name(
        delivered: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        place: str) -> None:
    """What the cut left is true; the other files are still not read in its name."""
    _runtime, project = delivered
    aggregate, original = waiting(project), cd._write

    def cut(path: Path, *args: Any, **options: Any) -> Any:
        original(path, *args, **options)
        if path.name == "manifest.json" if place == "copie" else path.name.startswith("chg-"):
            raise Cut

    with monkeypatch.context() as patched, pytest.raises(Cut):
        patched.setattr(cd, "_write", cut)
        cd.process_delivery_safely(ROOT, project)
    package(project, {PLACE: "19"})
    assert resume(project)["results"][0]["status"] == "ERROR"
    assert set(proven(project)) <= {"17", "18"}
    package(project, {PLACE: "18"})
    resume(project)
    analysed(project, aggregate)


def test_real_processes_that_deliver_and_resume_together(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Two real processes and the real lock. One delivers again and again, the other resumes."""
    _runtime, project = delivered
    code = """
import sys
from pathlib import Path
from test_change_triggers import ROOT, package
from clawfedora import change_dossier as cd
project = Path(sys.argv[1])
for number in range(25):
    if sys.argv[2] == "livre":
        package(project, {"VERSION": str(1000 + number)})
        cd.prepare_delivery_safely(ROOT, project)
    else:
        cd.catch_up_safely(project, ROOT)
"""
    both = [subprocess.Popen([sys.executable, "-c", code, str(project), role],
                             cwd=ROOT / "tests", stderr=subprocess.PIPE)
            for role in ("livre", "reprend")]
    assert [(process.communicate(timeout=100)[1], process.returncode) for process in both] \
        == [(b"", 0)] * 2
    proven(project)
    resume(project)
    resume(project)
    analysed(project, identity({PLACE: "1024"}))
    assert len(cd.list_dossiers(project)) == 1


# ------------------------------------------------------------------- with everything else

def test_a_commit_known_meanwhile_is_not_taken_for_the_one_of_the_delivery(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each analysis starts from the commit it names; the newer one is analysed after it."""
    runtime, project, _content = fixture(tmp_path, monkeypatch, {
        FIRST: {"VERSION": "16", "README.md": "16"}, SECOND: {"VERSION": "16", "README.md": "17"},
        THIRD: {"VERSION": "18", "README.md": "18"}})
    write_map(project, {"deliverables/VERSION": "VERSION"})
    good = (project / cd.MAP).read_bytes()
    package(project, {PLACE: "17"})
    complete_with_real_analysis(runtime, project, monkeypatch)
    aggregate = waiting(project)
    (project / cd.MAP).write_bytes(b"{")
    cd.process_delivery_safely(ROOT, project)
    refresh(runtime, project, SECOND)
    (project / cd.MAP).write_bytes(good)
    assert [row["status"] for row in resume(project)["results"]] == ["ANALYSED", "ANALYSED"]
    records = [row["target"] for row in cd.list_dossiers(project)[0]["analyses"]]
    assert [(row.get("delivery"), cd._reference_commit(row)) for row in records] == [
        (identity({PLACE: "17"}), FIRST), (aggregate, FIRST), (None, SECOND)]
    assert (project / records[1]["snapshot"] / "README.md").read_text(encoding="utf-8") == "16"
    assert proven(project) == ["17", "18"]


def independent(project: Path, _runtime: Path) -> None:
    cd._record_project_error(project, "disque plein")


def unreadable_error(project: Path, _runtime: Path) -> None:
    changed_mark(project, ["illisible"], field="project_error")


def map_again(project: Path, _runtime: Path) -> None:
    cd._record_project_error(project, MAP_UNREADABLE)


def context(project: Path, _runtime: Path) -> None:
    state = read_json(project / cd.STATE)
    state["repositories"][LINKED]["context_stale"] = True
    write_json(project / cd.STATE, state, mode=0o600)


def restored(project: Path, runtime: Path) -> None:
    cd.after_restore(runtime)


def restored_twice(project: Path, runtime: Path) -> None:
    cd.after_restore(runtime)
    cd.after_restore(runtime)


def restore_cut(project: Path, _runtime: Path) -> None:
    cd._record_project_error(project, cd.RESTORE_FAILED + "coupure", restore="a" * 32)


def commit(project: Path, runtime: Path) -> None:
    refresh(runtime, project, SECOND)


WITH: dict[str, Callable[[Path, Path], None]] = {
    "erreur indépendante": independent, "erreur illisible": unreadable_error,
    "carte": map_again, "recalcul dû": context, "restauration": restored,
    "deux restaurations": restored_twice, "restauration interrompue": restore_cut,
    "commit": commit}


@pytest.mark.parametrize(("name", "moment", "how"), [
    row for row in itertools.product(WITH, ("avant", "après"), ("posée", "refusée puis réparée"))
    if row != ("erreur illisible", "après", "refusée puis réparée")])  # see just below
def test_whatever_else_happens_each_delivery_keeps_its_name(
        delivered: tuple[Path, Path], name: str, moment: str, how: str) -> None:  # noqa: F811
    runtime, project = delivered
    event, later = WITH[name], moment == "après"
    if not later:
        event(project, runtime)
    first, repair = package(project, {PLACE: "18"}), None
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    if how == "posée":
        aggregate = package(project, {PLACE: "19"})
    else:
        aggregate, repair = second_delivery_on(project)
    if later:
        event(project, runtime)
    for _ in range(2):
        resume(project)
        assert first not in {row["target"].get("delivery") for row in analyses(project)}
    if repair is not None:
        repair()
    else:
        assert cd.status(project)["state"] == "ANALYSE_DUE"
        assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    for _ in range(3):
        resume(project)
    assert aggregate in {row["target"].get("delivery") for row in analyses(project)}
    assert first not in {row["target"].get("delivery") for row in analyses(project)}
    assert set(proven(project)) <= {"17", "19"} and row_of(project)["pending"] is None
    assert refused_deliveries(project) == 0
    if event is independent:
        assert "disque plein" in said(project)
    elif event is unreadable_error:
        assert chain(project)[-1] == ["illisible"]
    else:
        assert said(project) == []


def test_a_refusal_hidden_by_hand_validates_nothing_else(
        delivered: tuple[Path, Path]) -> None:  # noqa: F811
    """Nobody can tell any more what was refused, nor when: the first one stays, and it is said."""
    _runtime, project = delivered
    first = waiting(project)
    aggregate, repair = second_delivery(project, "19")
    behind = read_json(project / cd.STATE)["project_error"]
    changed_mark(project, {"reason": ["illisible"], "before": behind}, field="project_error")
    repair()
    for _ in range(2):
        assert "n'est plus celle" in resume(project)["results"][0]["reason"]
    assert row_of(project)["pending"]["target"]["delivery"] == first
    assert refused_deliveries(project) == 1 and proven(project) == ["17", "17"]
    refused(project)
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "PREPARED"
    resume(project)
    assert analysed_delivery(project) == aggregate and proven(project) == ["17", "19", "19"]


def second_delivery_on(project: Path) -> tuple[str, Callable[[], int]]:
    aggregate = package(project, {PLACE: "19"})
    approve(project)
    path = manifest_of(project)
    good = path.read_bytes()
    write_json(path, read_json(path) | {"aggregate_sha256": "0" * 64})
    assert cd.prepare_delivery_safely(ROOT, project)["status"] == "ERROR"
    return aggregate, lambda: path.write_bytes(good)


# ------------------------------------------------------------------- near the limit

@pytest.mark.parametrize("room", [0, 40_000, 2_000_000], ids=["plein", "proche", "ordinaire"])
def test_the_size_of_the_dossier_changes_nothing_to_it(
        delivered: tuple[Path, Path], room: int) -> None:  # noqa: F811
    _runtime, project = delivered
    dossier = cd.list_dossiers(project)[0]
    desk = cast(Desk, SimpleNamespace(reference=project))
    fill(desk, dossier, cd.MAX_FILE_BYTES - room, compact=True)
    before, aggregate = evidence(project), waiting(project)
    package(project, {PLACE: "19"})
    assert resume(project)["results"][0]["status"] == "ERROR"
    assert evidence(project) == before
    package(project, {PLACE: "18"})
    found = resume(project)["results"][0]["status"]
    path = cd.dossier_path(project, dossier["id"])
    assert path.stat().st_size <= cd.MAX_FILE_BYTES == 16_000_000
    if room:
        assert found == "ANALYSED"
        analysed(project, aggregate)
    else:
        assert found == "ERROR" and path.read_bytes() == before[path.relative_to(project).as_posix()]
        assert proven(project) == ["17", "17"]
        assert cd.abandon_dossier(project, dossier["id"], "Plein")["closed"]["state"] == "ABANDONNE"
        resume(project)
        analysed(project, aggregate)
        assert path.read_bytes() == before[path.relative_to(project).as_posix()]
