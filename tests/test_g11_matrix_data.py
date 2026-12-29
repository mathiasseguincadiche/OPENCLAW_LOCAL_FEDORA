"""CA-5A-01: scenarios played on the very data of the matrix, where a close test stood for them."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path

import pytest
from test_change_missions import ROOT
from test_change_publications import Desk, desk, opened  # noqa: F401
from test_change_triggers import REPO, fixture, mark_complete, package, write_map
from test_document_impact import CONTRAT, Tree, codes, compare, contrat, lignes

from clawfedora import change_dossier as cd
from clawfedora.source_connectors import read_json


def test_1_every_declared_copy_is_found_and_no_archive(tmp_path: Path) -> None:
    copies = ["README.md", "docs/a.txt", "docs/b.txt"]
    rule = {"id": "version", "kind": "version",
            "authority": {"path": "VERSION", "format": "text", "select": []},
            "declarations": [{"path": path, "format": "text", "select": []} for path in copies]}
    before: Tree = {"VERSION": "16.4.2", CONTRAT: contrat(rule), "docs/archives/vieux.md": "16.4.2",
                    "docs/guide.md": "# Guide\n\nLa version 16.4.2 est installée.\n",
                    **dict.fromkeys(copies, "16.4.2")}
    report = compare(tmp_path, before, {"VERSION": "17.1.3"})
    found = lignes(report)
    assert {path for path in found if found[path]["impact"] == "CONTRADICTION"} == set(copies)
    assert found["docs/guide.md"]["impact"] == "COMPUTED"
    assert not any("archives" in path for path in found)


def test_3_a_removed_service_is_found_in_two_guides_and_not_in_the_journal(tmp_path: Path) -> None:
    stack = "services:\n  web:\n    image: nginx:1.27\n"
    before: Tree = {
        "compose.yaml": stack + "  indexeur-photo:\n    image: indexeur:3.1\n",
        "docs/installer.md": "# Installer\n\nDémarrer `web`.\n\nPuis `indexeur-photo`.\n",
        "docs/depanner.md": "# Dépanner\n\nRelancer `indexeur-photo` si besoin.\n",
        "CHANGELOG.md": "# Journal\n\n- Ajout de `indexeur-photo`.\n"}
    found = lignes(compare(tmp_path, before, {"compose.yaml": stack}))
    assert set(found) == {"docs/installer.md", "docs/depanner.md"}
    for path, line in (("docs/installer.md", 5), ("docs/depanner.md", 3)):
        assert any(proof["code"] == "RETIRED_VALUE" and proof["value"] == "indexeur-photo"
                   and proof["lines"] == [line] for proof in found[path]["evidence"]), found[path]


def test_5_ten_moved_files_are_ten_moves_and_no_deletion(tmp_path: Path) -> None:
    before: Tree = {f"vieux/p{n}.md": f"# Page {n}\n\nTexte propre à la page {n}.\n"
                    for n in range(10)}
    moved = {path.replace("vieux/", "neuf/"): text for path, text in before.items()}
    report = compare(tmp_path, before, {**dict.fromkeys(before, None), **moved})
    assert {(row["from"], row["to"], row["certainty"]) for row in report["moves"]} == {
        (path, path.replace("vieux/", "neuf/"), "CERTAIN") for path in before}
    assert not any(row["change"] == "DELETED" for row in report["changes"])


def test_8_an_adr_reopens_what_its_rule_names_and_says_when_no_rule_exists(tmp_path: Path) -> None:
    before: Tree = {"docs/adr/0004.md": "# ADR 4\n\nChoix : file locale.\n",
                    "docs/exploiter.md": "# Exploiter\n\nSurveiller la file.\n"}
    change = {"docs/adr/0004.md": "# ADR 4\n\nChoix : base unique.\n"}
    rule = {"id": "adr-4", "kind": "review", "when": ["docs/adr/0004.md"],
            "review": ["docs/exploiter.md"]}
    (tmp_path / "avec").mkdir()
    (tmp_path / "sans").mkdir()
    ruled = compare(tmp_path / "avec", {**before, CONTRAT: contrat(rule)}, change)
    assert lignes(ruled)["docs/exploiter.md"]["impact"] == "DECLARED"
    alone = compare(tmp_path / "sans", before, change)
    assert alone["coverage"]["contract"]["state"] == "ABSENT"


def test_16_17_nothing_closes_while_github_and_notion_are_away(desk: Desk) -> None:  # noqa: F811
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.edit()
    desk.forge.fail = {"GET *", "POST *", "PATCH *"}
    for op in ("depot", "page"):
        with pytest.raises(ValueError):
            desk.verify(op)
    identifier = desk.dossier["id"]
    with pytest.raises(cd.ClosureError, match="clôture refusée"):
        cd.close_dossier(desk.reference, identifier, "Services en panne")
    with pytest.raises(cd.ClosureError, match="clôture refusée"):
        cd.close_dossier(desk.reference, identifier, "Services en panne", with_reserves=True)
    assert not cd.closure_status(cd.load_dossier(desk.reference, identifier))["fully_verified"]


def test_26_two_documents_that_cite_each_other_come_once_each(tmp_path: Path) -> None:
    before: Tree = {"reglage.ini": "port = 9443\n",
                    "docs/a.md": "# A\n\nVoir [B](b.md) et `reglage.ini`, port 9443.\n",
                    "docs/b.md": "# B\n\nVoir [A](a.md) et `reglage.ini`, port 9443.\n"}
    report = compare(tmp_path, before, {"reglage.ini": "port = 9553\n"})
    assert sorted(row["path"] for row in report["impacts"]) == ["docs/a.md", "docs/b.md"]


def test_30_two_thousand_files_are_all_counted(tmp_path: Path) -> None:
    before: Tree = {f"docs/p{n:04}.md": f"# Page {n}\n\nTexte ordinaire.\n" for n in range(1998)}
    before |= {"docs/cible.md": "# Cible\n\nPort 9443.\n", "pile.ini": "port = 9443\n"}
    report = compare(tmp_path, before, {"pile.ini": "port = 9553\n"})
    assert len(before) == 2000 and report["coverage"]["by_state"] == {"READ": 1999}
    assert list(lignes(report)) == ["docs/cible.md"]


def test_32_a_test_file_alone_proposes_nothing_and_shows_the_coverage(tmp_path: Path) -> None:
    before: Tree = {"tests/test_pile.py": "def test_ok():\n    assert 1 + 1 == 2\n",
                    "README.md": "# Projet\n\nLancer la pile.\n"}
    report = compare(tmp_path, before,
                     {"tests/test_pile.py": "def test_ok():\n    assert 2 + 2 == 4\n"})
    assert report["impacts"] == [] and report["coverage"]["by_state"] == {"READ": 1}


def test_41_a_document_of_170_000_bytes_is_read_or_named(tmp_path: Path) -> None:
    text = "# Long\n\n" + "Une ligne ordinaire du guide.\n" * 6000
    text = text[:169_980] + "\n\nPort 9443.\n"
    before: Tree = {"pile.ini": "port = 9443\n", "docs/long.md": text}
    report = compare(tmp_path, before, {"pile.ini": "port = 9553\n"})
    states = {row["path"]: row["state"] for row in report["coverage"]["documents"]}
    named = {row["path"] for row in report["documents_not_read"]}
    assert ("docs/long.md" in named) or (
        states["docs/long.md"] == "READ" and "docs/long.md" in lignes(report)), states


def test_42_a_retired_image_is_found_in_three_guides_and_not_in_dated_proofs(
        tmp_path: Path) -> None:
    guides = {f"docs/{name}.md": f"# {name}\n\nImage `node:17-alpine`.\n"
              for name in ("construire", "publier", "revenir")}
    before: Tree = {"Dockerfile": "FROM node:17-alpine\n", **guides,
                    "docs/evidence/2025-03-02-essai.md": "# Essai\n\nImage `node:17-alpine`.\n"}
    report = compare(tmp_path, before, {"Dockerfile": "FROM node:18-alpine\n"})
    assert set(guides) <= set(lignes(report, "NOW"))
    assert "docs/evidence/2025-03-02-essai.md" not in lignes(report, "NOW"), codes(
        report, "docs/evidence/2025-03-02-essai.md")


@pytest.mark.parametrize("moment", ["before", "after"])
def test_63_a_lock_then_a_stop_while_writing_end_with_one_whole_dossier(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moment: str) -> None:
    _runtime, project, _content = fixture(tmp_path, monkeypatch)
    write_map(project, {"deliverables/VERSION": "VERSION"})
    package(project, {"VERSION": "17"})
    cd.prepare_delivery(ROOT, project)
    mark_complete(project)
    fd = os.open(project / cd.CHANGES / ".lock", os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert cd.process_pending(project, REPO)["status"] == "ERROR"
    finally:
        os.close(fd)
    real, stopped = cd._write, []

    def stop(path: Path, value: dict[str, object], *, mode: int = 0o600) -> None:
        if "chg-" in path.name and not stopped:
            stopped.append(path)
            if moment == "after":
                real(path, value, mode=mode)
            raise KeyboardInterrupt
        real(path, value, mode=mode)

    monkeypatch.setattr(cd, "_write", stop)
    with pytest.raises(KeyboardInterrupt):
        cd.process_pending(project, REPO)
    assert stopped and read_json(project / "project.json")["status"] == "COMPLETE"
    assert cd.status(project)["state"] == "ANALYSE_DUE"
    cd.catch_up(project, ROOT)
    cd.catch_up(project, ROOT)
    dossiers = cd.list_dossiers(project)
    assert len(dossiers) == 1 and dossiers[0]["items"]
    assert cd.status(project)["state"] != "ANALYSE_DUE"
