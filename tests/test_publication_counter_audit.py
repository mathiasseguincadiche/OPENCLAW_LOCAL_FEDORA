"""Counter-audit of the tracked publications: CA-606-01, CA-606-02 and CA-606-03."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import test_change_publications as publications
from test_change_missions import OPS, REPO, decision, repository, state
from test_change_triggers import SECOND

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora import chat_github, github_pr, native_remote, private_texts
from clawfedora.project_common import write_json

BLOCK, PAGE, Desk, _mixed = (
    publications.BLOCK, publications.PAGE, publications.Desk, publications._mixed)
desk, opened = publications.desk, publications.opened
SENTENCE = "Le mot de passe du routeur de Mathilde change chaque été."
ORDER = f"livrables {REPO} {SECOND} atelier/mixte deliverables/lot guide.md"


def _private(desk: Desk, content: str, name: str = "guide.md") -> Path:
    project, stage = _mixed(desk)
    cp.keep_text(project, PAGE, BLOCK, SENTENCE, "date", "relecture")
    (stage / name).write_text(content, encoding="utf-8")
    return project


def _ask(desk: Desk, project: Path, args: str) -> str:
    return native_remote.command(desk.runtime, project, "depot", args)


def _word(said: str) -> str:
    return next(part for part in said.split() if part.startswith(private_texts.MARK))


# ------------------------------------------------------------- CA-606-01: private words

@pytest.mark.parametrize("content", [
    f"# Guide\n\n{SENTENCE}\n",
    "LE MOT DE PASSE DU ROUTEUR DE MATHILDE",
    "le mot de\npasse   du **routeur** de Mathilde change",
    "le mot de pas\u200bse du routeur de Mathilde change chaque ete",
    "Note : le&nbsp;mot de passe du routeur de Mathilde",
])
def test_private_words_refuse_the_draft_before_any_code(desk: Desk, content: str) -> None:
    project = _private(desk, content)
    with pytest.raises(ValueError, match="texte Notion privé dans guide.md") as refusal:
        _ask(desk, project, ORDER)
    assert "Mathilde" not in str(refusal.value) and desk.forge.calls == []


@pytest.mark.parametrize("content", [
    '<svg xmlns="http://www.w3.org/2000/svg"><text><tspan x="1">Le mot de passe</tspan>'
    '<tspan x="1" dy="9">du routeur de Mathilde</tspan></text></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><text>&lt;b&gt;Le mot de&lt;/b&gt; passe du routeur '
    "de Mathilde</text></svg>",
    '<mxCell value="&lt;div&gt;Le mot de &lt;b&gt;passe&lt;/b&gt; du routeur&lt;/div&gt; de '
    'Mathilde" style="text"/>',
])
def test_words_cut_by_the_markup_of_a_diagram_are_recognised(desk: Desk, content: str) -> None:
    project = _private(desk, content, "schema.svg")
    found = private_texts.passages(project, REPO, SECOND, [("schema.svg", content.encode())])
    assert set(found) == {"schema.svg"}


def test_a_hostile_file_does_not_freeze_the_check() -> None:
    """Without a bound, 100 000 opened tags take minutes instead of a fraction of a second."""
    started = time.monotonic()
    for piece in ("&lt;a", "<a", "&amp;lt;a"):
        private_texts._readings(piece * 100_000)
    assert time.monotonic() - started < 10


@pytest.mark.parametrize("label", ["deliverables/absent", "deliverables/lien",
                                   "deliverables/lien/dedans", "deliverables/../intake"])
def test_only_a_real_folder_of_the_project_is_proposed(desk: Desk, label: str) -> None:
    project, _stage = _mixed(desk)
    outside = desk.runtime / "dehors/dedans"
    outside.mkdir(parents=True)
    (project / "deliverables/lien").symlink_to(outside.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="dossier"):
        chat_github._stage(project, label)


def test_ordinary_words_are_not_private(desk: Desk) -> None:
    project = _private(desk, "# Guide\n\nLe mot de passe se change dans les réglages.\n")
    desk.show(project, "depot", ORDER)


def test_an_agreement_names_the_words_then_still_asks_for_a_code(desk: Desk) -> None:
    project = _private(desk, f"# Guide\n\n{SENTENCE}\n")
    shown = _ask(desk, project, "passages " + ORDER)
    assert "Mathilde" in shown and "/approuver" not in shown and desk.forge.calls == []
    said, action, code = desk.show(project, "depot", f"{ORDER} {_word(shown)}")
    assert "que cette PR rend publics" in said and "Mathilde" in said
    desk.approve(project, action, code)
    assert len(desk.forge.pulls) == 1
    receipt = native_remote._receipts(project)[0]
    assert private_texts.MARK + receipt["disclosed"] == _word(shown)
    assert "Mathilde" not in json.dumps(receipt, ensure_ascii=False)


def test_an_agreement_covers_nothing_else(desk: Desk) -> None:
    project = _private(desk, f"# Guide\n\n{SENTENCE}\n")
    word = _word(_ask(desk, project, "passages " + ORDER))
    guide = project / "deliverables/lot/guide.md"
    guide.write_text(f"# Guide\n\n{SENTENCE}\n\nUn ajout.\n")
    with pytest.raises(ValueError, match="ne correspond plus"):
        _ask(desk, project, f"{ORDER} {word}")
    guide.write_text("# Guide\n")
    with pytest.raises(ValueError, match="ne correspond plus"):
        _ask(desk, project, f"{ORDER} {word}")
    with pytest.raises(ValueError, match="ne correspond plus"):
        _ask(desk, project, f"{ORDER} {private_texts.MARK}0000000000000000")


def test_a_text_read_after_the_preview_kills_the_code(desk: Desk) -> None:
    project = _private(desk, "# Guide\n\nUne phrase banale lue plus tard dans Notion.\n")
    _said, action, code = desk.show(project, "depot", ORDER)
    cp.keep_text(project, PAGE, BLOCK, "Une phrase banale lue plus tard dans Notion.", "d", "suivi")
    with pytest.raises(ValueError, match="texte Notion privé"):
        desk.approve(project, action, code)
    assert desk.writes() == 0


def test_an_imported_page_and_a_pending_text_are_private_too(desk: Desk) -> None:
    project, stage = _mixed(desk)
    page = project / f"intake/Notion-{PAGE}/page-{PAGE}.md"
    page.parent.mkdir(parents=True)
    page.write_text(f"# Carnet\n\n{SENTENCE}\n", encoding="utf-8")
    (stage / "guide.md").write_text(SENTENCE)
    with pytest.raises(ValueError, match="texte Notion privé"):
        _ask(desk, project, ORDER)
    page.unlink()
    waiting = desk.runtime / "state/native-remote" / f"{project.name}.json"
    write_json(waiting, {"old": SENTENCE})
    with pytest.raises(ValueError, match="texte Notion privé"):
        _ask(desk, project, ORDER)
    waiting.unlink()
    desk.show(project, "depot", ORDER)


def test_private_texts_that_cannot_be_read_refuse_everything(desk: Desk) -> None:
    project = _private(desk, "# Guide\n")
    next((project / cp.TEXTS).glob("*.json")).write_text("{")
    with pytest.raises(ValueError, match="impossible de vérifier"):
        _ask(desk, project, ORDER)


def test_every_way_to_a_draft_has_the_same_gate(desk: Desk) -> None:
    project = _private(desk, SENTENCE)
    stage = project / "deliverables/lot"
    for name in ("guide.pdf", "guide.docx", "guide.pptx"):
        (stage / name).unlink()
    plan: dict[str, Any] = {"repo": REPO, "base": "main", "base_sha": SECOND,
                            "branch": "atelier/autre", "changes": stage}
    with pytest.raises(github_pr.PublicationError, match="texte Notion privé"):
        github_pr.make_plan(**plan, allow_workflows=False)
    with pytest.raises(github_pr.PublicationError, match="texte Notion privé") as refusal:
        github_pr.publish_draft(**plan, title="Titre suffisant", body="Description suffisante",
                                approve_repo=REPO, approve_manifest="")
    assert refusal.value.certain
    assert github_pr.main(["--repo", REPO, "--base-sha", SECOND, "--branch", "atelier/autre",
                           "--changes", str(stage)]) == 2
    (stage / "guide.md").write_text("# Guide\n")
    manifest = github_pr.make_plan(**plan, allow_workflows=False)["manifest_sha256"]
    with pytest.raises(github_pr.PublicationError, match="titre et description"):
        github_pr.publish_draft(**plan, title="Titre suffisant", body=SENTENCE,
                                approve_repo=REPO, approve_manifest=manifest)
    assert desk.forge.calls == []


def test_a_mission_is_held_by_the_texts_of_its_reference(desk: Desk) -> None:
    """The proposal says what a followed block says: private until a person writes otherwise."""
    mission = desk.mission()
    text = (mission / f"deliverables/{desk.draft_args(mission).split('/')[-1]}/{OPS}").read_text()
    cp.keep_text(desk.reference, PAGE, BLOCK, text, "date", "relecture")
    args = desk.draft_args(mission)
    with pytest.raises(ValueError, match="texte Notion privé"):
        _ask(desk, mission, args)
    word = _word(_ask(desk, mission, "passages " + args))
    desk.do(mission, "depot", f"{args} {word}")
    assert desk.row()["state"] == "TENTEE"


def test_words_the_repository_already_shows_are_not_a_disclosure(
        opened: Callable[..., Desk]) -> None:
    files = {"public.md": f"{SENTENCE}\n"}
    desk = opened(first=repository("16", **files), second=repository("17", **files))
    cp.keep_text(desk.reference, PAGE, BLOCK, SENTENCE, "date", "relecture")
    content = [("guide.md", SENTENCE.encode())]
    assert private_texts.passages(desk.reference, REPO, SECOND, content) == {}
    assert private_texts.passages(desk.reference, "example/Autre", SECOND, content)


# ------------------------------------------------ CA-606-02: same bytes, or a merged PR

def _same_text_from_someone_else(desk: Desk) -> str:
    """The very words of our draft reach the main branch without our pull request."""
    pull = desk.forge.pulls[-1]
    return desk.forge.commit({OPS: desk.forge.commits[desk.forge.refs[pull["head"]]][OPS]})


@pytest.mark.parametrize("way", ["verify", "refresh"])
def test_the_same_words_do_not_say_that_the_open_pr_was_merged(desk: Desk, way: str) -> None:
    mission = desk.mission()
    desk.draft(mission)
    _same_text_from_someone_else(desk)
    said = getattr(desk, way)()
    row = desk.row()
    assert "ta PR est encore ouverte" in said
    assert (row["state"], row["remote"]["step"], row["divergence"]) == (
        "TENTEE", "PR_OUVERTE", "IDENTIQUE_SANS_FUSION")
    assert row.get("proof") is None and state(desk.reference, OPS) == "PROPOSE"
    with pytest.raises(cd.ChangeError, match="chaque destination"):
        cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "VERIFIE", "Fini")
    desk.forge.merge(1)
    desk.refresh()
    row = desk.row()
    assert row["state"] == "VERIFIEE" and "PR https" in row["proof"] and "fusionnée" in row["proof"]


@pytest.mark.parametrize("way", ["verify", "refresh"])
def test_a_closed_pr_is_never_called_published(desk: Desk, way: str) -> None:
    mission = desk.mission()
    desk.draft(mission)
    _same_text_from_someone_else(desk)
    desk.forge.close_pull(1)
    said = getattr(desk, way)()
    row = desk.row()
    assert "sans la fusion de ta PR" in said
    assert (row["state"], row["operation"], row["approved_at"], row["remote"]["step"]) == (
        "VERIFIEE", "geste-humain", None, "PR_FERMEE_SANS_FUSION")
    if way == "verify":
        desk.refresh()
    assert state(desk.reference, OPS) == "PROPOSE"  # a person closes this line, not the machine
    cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "VERIFIE", "Posé à la main")
    assert decision(desk.reference, OPS)["by"] != "publication"


def test_a_refresh_that_cannot_read_the_pr_proves_nothing(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.forge.fail = {f"GET /repos/{REPO}/pulls/1"}
    assert "PR non relue" in desk.refresh()
    assert desk.row()["state"] == "TENTEE" and desk.row()["recheck"]
    assert state(desk.reference, OPS) == "PROPOSE"
    desk.forge.fail = set()
    desk.verify()
    assert desk.row()["state"] == "VERIFIEE" and state(desk.reference, OPS) == "VERIFIE"


@pytest.mark.parametrize("end", [
    {"base": {"ref": "autre", "repo": {"full_name": REPO}}},
    {"head": {"ref": "atelier/essai-1", "repo": {"full_name": "someone/OpsDesk"}}},
])
def test_a_pr_of_a_fork_or_towards_another_branch_is_not_ours(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, end: dict[str, Any]) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    real = desk.forge._pull
    monkeypatch.setattr(desk.forge, "_pull", lambda number: real(number) | end)
    with pytest.raises(ValueError, match="n'est pas celle"):
        desk.verify()
    assert desk.row()["state"] == "TENTEE"


def test_a_row_cannot_claim_a_merge_without_its_proof(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.refresh()
    dossier = desk.dossier
    row = next(item for item in dossier["items"] if item["target"] == OPS)["destinations"][0]
    assert row["remote"]["merged_at"] and row["remote"]["merge_commit"]
    row["remote"]["merged_at"] = None
    with pytest.raises(cd.SchemaError, match="preuve de sa fusion"):
        cd.validate_dossier(dossier, project_id=desk.reference.name)


def test_a_reopened_pr_is_found_again_and_not_doubled(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.close_pull(1)
    desk.verify()
    assert desk.row()["state"] == "ECHEC"
    desk.forge.pulls[0]["state"] = "open"
    desk.verify()
    assert desk.row()["state"] == "TENTEE"
    with pytest.raises(cp.PublicationStateError, match="déjà ouverte"):
        desk.show(mission, "depot", desk.draft_args(mission))


# ------------------------------------------------- CA-606-03: the sources moved since

def _published(desk: Desk) -> Path:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.refresh()
    assert desk.row()["state"] == "VERIFIEE" and state(desk.reference, OPS) == "VERIFIE"
    return mission


def test_an_old_publication_is_no_proof_for_new_sources(desk: Desk) -> None:
    _published(desk)
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    assert desk.row()["state"] == "OBSOLETE" and state(desk.reference, OPS) == "A_EXAMINER"
    with pytest.raises(cp.PublicationStateError, match="relu"):
        cd.command(desk.reference, f"destination {desk.line()} 1 conforme Sans relire")
    assert "version précédente" in desk.verify()  # reading the same bytes again changes nothing
    row = desk.row()
    assert row["state"] == "OBSOLETE" and row["remote"]["step"] == "PR_FUSIONNEE"
    cd.command(desk.reference, f"destination {desk.line()} 1 conforme Vrai aussi pour 18")
    assert desk.row()["state"] == "VERIFIEE"
    assert state(desk.reference, OPS) == "A_EXAMINER"  # the line has its own decision
    desk.forge.commit({"VERSION": "19"})
    desk.refresh()
    assert desk.row()["state"] == "OBSOLETE"


@pytest.mark.parametrize("way", ["verify", "refresh"])
def test_a_pr_merged_after_its_sources_moved_is_not_verified(desk: Desk, way: str) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    assert desk.row()["divergence"] == "SOURCES_CHANGEES"
    assert "ferme cette PR" in cd.command(desk.reference, f"destinations {desk.line()}")
    desk.forge.merge(1)
    assert "version précédente" in getattr(desk, way)()
    assert desk.row()["state"] == "OBSOLETE" and state(desk.reference, OPS) != "VERIFIE"


def test_an_unrelated_commit_leaves_a_publication_proven(desk: Desk) -> None:
    _published(desk)
    desk.forge.commit({"hors-sujet.md": "Sans rapport.\n"})
    desk.refresh()
    desk.verify()
    assert desk.row()["state"] == "VERIFIEE" and state(desk.reference, OPS) == "VERIFIE"


def test_publishing_the_file_does_not_make_the_page_old(desk: Desk) -> None:
    """The version written in the document changes because it was published."""
    mission = desk.mission()
    desk.edit()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.refresh()
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("VERIFIEE", "VERIFIEE")
    assert state(desk.reference, OPS) == "VERIFIE"



def test_only_the_file_of_the_line_is_covered_by_its_decision() -> None:
    row = {"to": "github:a/b:autre.svg", "kind": "github", "path": "autre.svg", "state": "OBSOLETE"}
    assert cp.blocker("VERIFIE", row, "schema.drawio") == "DESTINATION_OBSOLETE"
    assert cp.blocker("VERIFIE", row, "autre.svg") is None
