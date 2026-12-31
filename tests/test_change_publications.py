"""Tracked destinations and one-by-one publications (G11-4A).

Real dossiers, missions, codes, receipts and connectors, against a synthetic GitHub and Notion
on loopback. Nothing here ever reaches a real service.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from test_change_independent_audit import edit_map
from test_change_missions import (
    ADR,
    OPS,
    README,
    REPO,
    ROOT,
    audit,
    create,
    decision,
    finish,
    ident,
    prepare,
    repository,
    state,
    world,
    writer,
)
from test_change_missions_audit import FLOW, IMAGE, diagram, picture
from test_change_triggers import FIRST, SECOND

from clawfedora import change_dossier as cd
from clawfedora import change_missions as cm
from clawfedora import change_publications as cp
from clawfedora import (
    chat_approvals,
    github_pr,
    native_remote,
    notion_write,
    project_ui,
    remote_tokens,
    source_connectors,
)
from clawfedora.project_common import read_json, write_json
from clawfedora.project_worker import run_project_tasks

_SPEC = importlib.util.spec_from_file_location(
    "fake_forge", ROOT / "scripts/validation/fake_remotes.py")
assert _SPEC and _SPEC.loader
fake = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(fake)
PAGE, BLOCK, OTHER = fake.PAGE, fake.BLOCK, fake.OTHER
LINK = f"https://www.notion.so/espace/Page-synth-{PAGE}?pvs=4#{BLOCK}"
REAL = {name: getattr(source_connectors, name)
        for name in ("_github", "_notion", "_github_snapshot")}


class Desk:
    """A reference project, its synthetic remotes, and the gestures of a person."""

    def __init__(self, runtime: Path, reference: Path, forge: Any) -> None:
        self.runtime, self.reference, self.forge = runtime, reference, forge
        self.branches = 0

    def show(self, project: Path, op: str, args: str) -> tuple[str, str, str]:
        said = native_remote.command(self.runtime, project, op, args)
        found = re.search(r"\n/approuver (\w+) ([A-Z0-9]{4})\n", said)
        assert found, said
        return said, found.group(1), found.group(2)

    def approve(self, project: Path, action: str, code: str) -> str:
        return native_remote.perform(ROOT, self.runtime, project, action, code)

    def do(self, project: Path, op: str, args: str) -> str:
        _said, action, code = self.show(project, op, args)
        return self.approve(project, action, code)

    @property
    def dossier(self) -> dict[str, Any]:
        return cd.list_dossiers(self.reference)[0]

    def line(self, target: str = OPS) -> str:
        return f"{self.dossier['id']} {ident(self.reference, target)}"

    def item(self, target: str = OPS) -> dict[str, Any]:
        return next(row for row in self.dossier["items"] if row["target"] == target)

    def row(self, kind: str = "github", target: str = OPS) -> dict[str, Any]:
        return next(row for row in self.item(target)["destinations"] if row["kind"] == kind)

    def mission(self, *targets: str) -> Path:
        mission = create(self.runtime, self.reference, *(targets or (OPS,)))
        finish(self.runtime, mission)
        return mission

    def draft_args(self, mission: Path, commit: str = SECOND, target: str = OPS) -> str:
        self.branches += 1
        return (f"livrables {REPO} {commit} atelier/essai-{self.branches} "
                f"deliverables/maj-{ident(self.reference, target)}")

    def draft(self, mission: Path, commit: str = SECOND, target: str = OPS) -> str:
        return self.do(mission, "depot", self.draft_args(mission, commit, target))

    def verify(self, op: str = "depot", target: str = OPS) -> str:
        return self.do(self.reference, op, f"verifier {self.line(target)}")

    def edit(self, text: str = "Texte corrigé", target: str = OPS) -> str:
        self.do(self.reference, "page", f"modifier {LINK} pour {self.line(target)}\n{text}")
        return self.do(self.reference, "page", "relire")

    def refresh(self) -> str:
        return self.do(self.reference, "depot", f"actualiser {REPO}")

    def writes(self) -> int:
        return len(self.forge.writes())


@pytest.fixture
def opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Desk]]:
    servers: list[Any] = []

    def start(name: str = "one", **more: Any) -> Desk:
        more_names = more.pop("names", {"version"})
        first = more.pop("first", repository("16"))
        second = more.pop("second", repository("17"))
        runtime, reference, _dossier = world(tmp_path / name, monkeypatch, first=first,
                                             second=second, **more)
        forge = fake.FakeForge(REPO, {FIRST: first, SECOND: second}, SECOND)
        servers.append(forge)
        # The fixtures follow a file named VERSION, which the real import filter leaves out.
        monkeypatch.setattr(source_connectors, "TEXT_NAMES",
                            source_connectors.TEXT_NAMES | more_names)
        for attribute, value in REAL.items():
            monkeypatch.setattr(source_connectors, attribute, value)
        for module, attribute in ((github_pr, "API"), (notion_write, "API"),
                                  (source_connectors, "GITHUB_HOST"),
                                  (source_connectors, "NOTION_HOST")):
            monkeypatch.setattr(module, attribute, forge.url)
        for variable in set(remote_tokens.KINDS.values()):
            monkeypatch.delenv(variable, raising=False)
        for kind, value in fake.TOKENS.items():
            remote_tokens.store(runtime, kind, value)
        return Desk(runtime, reference, forge)

    yield start
    for server in servers:
        server.close()


@pytest.fixture
def desk(opened: Callable[..., Desk]) -> Desk:
    return opened()


def codes_nowhere(desk: Desk, *codes: str) -> None:
    for path in (desk.runtime / "projects").rglob("*"):
        if path.is_file():
            text = path.read_bytes().decode("utf-8", "replace")
            assert not any(f'"{code}"' in text or f"publication {code}" in text for code in codes)


# ----------------------------------------------------------------- the end-to-end journeys

def test_a_github_goes_from_a_change_to_a_verified_line(desk: Desk) -> None:
    mission = desk.mission()
    said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    assert "Suivi dans le dossier" in said and desk.forge.calls == []
    assert desk.row()["state"] == "PREPAREE"
    url = desk.approve(mission, action, code)
    assert url == f"https://github.com/{REPO}/pull/1"
    row = desk.row()
    assert (row["state"], row["receipt_state"], row["remote"]["step"]) == (
        "TENTEE", "DONE", "PR_OUVERTE")
    assert read_json(mission / row["receipt"])["state"] == "DONE"
    assert state(desk.reference, OPS) == "PROPOSE"  # a pull request is not a publication
    with pytest.raises(cd.ChangeError, match="chaque destination"):
        cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "VERIFIE", "Fini")
    assert "ouverte et conforme" in desk.verify()
    with pytest.raises(cp.PublicationStateError, match="déjà ouverte"):
        desk.show(mission, "depot", desk.draft_args(mission))
    merged = desk.forge.merge(1)
    assert f"actualiser {REPO} {merged}" in desk.verify()  # the copy kept here is older
    row = desk.row()
    assert row["state"] == "VERIFIEE" and merged in row["proof"]
    before = len(cd.list_dossiers(desk.reference))
    assert merged in desk.refresh()
    assert decision(desk.reference, OPS)["by"] == "publication"
    assert len(cd.list_dossiers(desk.reference)) == before  # our own return opens nothing
    assert state(desk.reference, OPS) == "VERIFIE"
    assert [event["to"] for event in row["history"]] == [
        "NON_VERIFIEE", "PREPAREE", "APPROUVEE", "TENTEE", "TENTEE", "TENTEE", "VERIFIEE"]
    codes_nowhere(desk, code)


def test_a_refresh_alone_recognises_the_merged_text(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    said = desk.refresh()
    assert "1 modifié" in said
    assert desk.row()["state"] == "VERIFIEE" and state(desk.reference, OPS) == "VERIFIE"
    assert len(cd.list_dossiers(desk.reference)) == 1


def test_b_notion_is_read_shown_written_once_and_read_again(desk: Desk) -> None:
    desk.mission()
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    said, action, code = desk.show(desk.reference, "page", "relire")
    assert "Texte initial" in said and "Texte corrigé" in said and "écriture conditionnelle" in said
    desk.approve(desk.reference, action, code)
    assert desk.forge.blocks == {BLOCK: "Texte corrigé", OTHER: "Autre bloc"}
    row = desk.row("notion")
    assert (row["to"], row["state"]) == (f"notion:{PAGE}/{BLOCK}", "VERIFIEE")
    assert state(desk.reference, OPS) == "PROPOSE"  # GitHub is still to do
    kept = cp.kept_texts(desk.reference, BLOCK)
    assert [text["text"] for text in kept if text["why"] == "avant envoi"] == ["Texte initial"]
    assert all(path.stat().st_mode & 0o077 == 0
               for path in (desk.reference / cp.TEXTS).rglob("*"))
    assert "vérifiée" in desk.verify("page")
    assert desk.writes() == 1


def test_g11_5a_01_the_project_says_when_its_followed_page_was_last_read(desk: Desk) -> None:
    assert "Notion : non contrôlé" in cd.render_status(desk.reference)
    desk.mission()
    desk.edit()
    said = cd.render_status(desk.reference)
    day = desk.row("notion")["observed_at"][:16]
    assert f"Notion : dernier bloc suivi relu le {day}" in said and "non contrôlé" not in said
    assert f"Notion le {day}" in said and "pas surveillées" in said
    from clawfedora import project_resume
    assert f"Notion le {day}" in project_resume.render(
        project_resume.overview(desk.runtime, desk.reference))
    cd._mark_restored(desk.reference)  # a restored copy proves nothing about now
    said = cd.render_status(desk.reference)
    assert "Notion : non contrôlé" in said and "NOT_CHECKED_AFTER_RESTORE" in said


def test_c_a_new_commit_refuses_the_old_preview_and_keeps_other_decisions(desk: Desk) -> None:
    mission = desk.mission(OPS)
    cd.decide(desk.reference, desk.dossier["id"], ident(desk.reference, ADR), "SANS_OBJET", "Daté")
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    moved = desk.forge.commit({"hors-sujet.md": "Autre chose.\n"})
    with pytest.raises(ValueError, match="nouveau SHA requis.*rien n'a changé sur GitHub"):
        desk.approve(mission, action, code)
    assert desk.forge.pulls == [] and desk.row()["state"] == "ECHEC"
    desk.refresh()
    assert state(desk.reference, ADR) == "SANS_OBJET"
    assert state(desk.reference, OPS) == "PROPOSE"  # still valid: its sources did not move
    with pytest.raises(ValueError, match="base Git différente"):
        desk.show(mission, "depot", desk.draft_args(mission))
    desk.draft(mission, moved)
    assert desk.row()["commit"] == moved and len(desk.forge.pulls) == 1


def test_c_a_refresh_during_the_approval_kills_the_code(desk: Desk) -> None:
    mission = desk.mission(OPS)
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    desk.forge.commit({"hors-sujet.md": "Autre chose.\n"})
    desk.refresh()
    assert desk.row()["state"] == "OBSOLETE"
    with pytest.raises(ValueError, match="base Git différente"):
        desk.approve(mission, action, code)
    assert desk.writes() == 0


def test_c_the_document_changed_by_someone_else_stops_the_line(desk: Desk) -> None:
    mission = desk.mission(OPS)
    desk.draft(mission)
    desk.forge.commit({OPS: "Réécrit ailleurs.\n"})
    desk.refresh()
    assert state(desk.reference, OPS) == "A_EXAMINER"
    assert desk.row()["state"] == "TENTEE"  # what was sent is still known
    assert desk.row()["divergence"] == "A_ECLAIRCIR"


def test_d_notion_changed_before_the_last_reading_is_refused(desk: Desk) -> None:
    desk.mission()
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    _said, action, code = desk.show(desk.reference, "page", "relire")
    desk.forge.blocks[BLOCK] = "Ma note personnelle"
    desk.forge.edited += 1
    with pytest.raises(ValueError, match="rien n'a changé sur Notion"):
        desk.approve(desk.reference, action, code)
    assert desk.forge.blocks[BLOCK] == "Ma note personnelle" and desk.writes() == 0
    assert desk.row("notion")["state"] == "ECHEC"


def test_d_notion_changed_after_the_last_reading_is_a_stated_limit(desk: Desk) -> None:
    """Scenario 71: Notion has no conditional write. The words typed in between are lost here;
    what is promised is the text that had been read, and no promise of detection."""
    desk.mission()
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    said, action, code = desk.show(desk.reference, "page", "relire")
    assert "ne modifie pas la page pendant" in said

    def between(method: str, _path: str) -> None:
        if method == "PATCH":
            desk.forge.blocks[BLOCK] = "Tapé pendant l'envoi"

    desk.forge.on_request = between
    desk.approve(desk.reference, action, code)
    assert desk.forge.blocks[BLOCK] == "Texte corrigé"
    assert cp.kept_texts(desk.reference, BLOCK)[-1]["text"] == "Texte initial"


def test_d_a_change_just_after_the_writing_is_seen(desk: Desk) -> None:
    desk.mission()
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    _said, action, code = desk.show(desk.reference, "page", "relire")
    written: list[bool] = []

    def after(method: str, _path: str) -> None:
        if method == "PATCH":
            written.append(True)
        elif written:
            desk.forge.blocks[BLOCK] = "Troisième texte"

    desk.forge.on_request = after
    with pytest.raises(ValueError, match="contrôlez Notion"):
        desk.approve(desk.reference, action, code)
    desk.forge.on_request = None
    assert desk.row("notion")["state"] == "INCERTAINE"
    assert "toujours incertaine" in desk.verify("page")
    assert desk.row("notion")["state"] == "INCERTAINE" and desk.writes() == 1


@pytest.mark.parametrize("lost", ["/pulls", "/git/refs"])
def test_e_a_lost_answer_is_read_again_and_never_sent_twice(desk: Desk, lost: str) -> None:
    mission = desk.mission()
    desk.forge.lose = {f"POST /repos/{REPO}{lost}"}
    with pytest.raises(ValueError, match="contrôlez GitHub"):
        desk.draft(mission)
    desk.forge.lose = set()
    assert desk.row()["state"] == "INCERTAINE"
    sent = desk.writes()
    with pytest.raises(cp.PublicationStateError, match="Rien n'est renvoyé"):
        desk.show(mission, "depot", desk.draft_args(mission))
    said = desk.verify()
    assert desk.writes() == sent
    if lost == "/pulls":
        assert "PR retrouvée" in said and desk.row()["state"] == "TENTEE"
        desk.forge.merge(1)
        desk.verify()
        desk.refresh()
        assert state(desk.reference, OPS) == "VERIFIE" and len(desk.forge.pulls) == 1
    else:
        assert "sans PR" in said and desk.row()["state"] == "ECHEC"
        desk.draft(mission)  # another branch, another code
        assert len(desk.forge.pulls) == 1


def test_e_a_lost_notion_answer_is_recognised(desk: Desk) -> None:
    desk.mission()
    desk.forge.lose = {f"PATCH /v1/blocks/{BLOCK}"}
    with pytest.raises(ValueError, match="contrôlez Notion"):
        desk.edit()
    desk.forge.lose = set()
    assert desk.row("notion")["state"] == "INCERTAINE"
    assert "vérifiée" in desk.verify("page")
    assert desk.row("notion")["state"] == "VERIFIEE" and desk.writes() == 1


def test_f_only_the_failed_destination_is_done_again(desk: Desk) -> None:
    mission = desk.mission()
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    desk.draft(mission)
    desk.forge.merge(1)
    _said, action, code = desk.show(desk.reference, "page", "relire")
    desk.forge.blocks[BLOCK] = "Changé"
    with pytest.raises(ValueError):
        desk.approve(desk.reference, action, code)
    desk.verify()
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("VERIFIEE", "ECHEC")
    assert state(desk.reference, OPS) == "PROPOSE"
    said = cd.command(desk.reference, f"destinations {desk.dossier['id']}")
    assert "Publication partielle" in said and "VERIFIEE" in said and "ECHEC" in said
    with pytest.raises(cd.ChangeError):
        cd.close_dossier(desk.reference, desk.dossier["id"], "Fini")
    desk.refresh()
    assert state(desk.reference, OPS) == "PROPOSE"
    pulls = desk.writes()
    desk.edit()
    assert state(desk.reference, OPS) == "VERIFIE" and desk.writes() == pulls + 1
    with pytest.raises(ValueError):
        desk.show(mission, "depot", desk.draft_args(mission))


def test_g_offline_nothing_becomes_conform_and_the_resume_is_simple(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.edit()
    desk.forge.fail = {"GET *", "POST *", "PATCH *"}
    calls = len(desk.forge.calls)
    for shown in ("", f"destinations {desk.dossier['id']}", f"divergence {desk.line()}"):
        cd.command(desk.reference, shown)
    assert len(desk.forge.calls) == calls  # looking asks nothing to the network
    for op in ("depot", "page"):
        with pytest.raises(ValueError):
            desk.verify(op)
    with pytest.raises(ValueError):
        desk.refresh()
    assert desk.row()["state"] == "TENTEE" and desk.row()["check"]["result"] == "INACCESSIBLE"
    assert desk.row("notion")["recheck"]
    assert state(desk.reference, OPS) == "PROPOSE"
    desk.forge.fail = set()
    desk.verify()
    assert state(desk.reference, OPS) == "PROPOSE"  # Notion was not read again yet
    desk.verify("page")
    desk.refresh()
    assert state(desk.reference, OPS) == "VERIFIE"


def test_k_an_older_backup_publishes_nothing_and_reuses_no_code(desk: Desk) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    saved = copy.deepcopy(desk.dossier)
    desk.approve(mission, action, code)
    path = cd.dossier_path(desk.reference, saved["id"])
    write_json(path, saved)
    cd._mark_restored(desk.reference)
    row = desk.row()
    assert row["state"] == "INCERTAINE" and "sauvegarde" in row["recheck"]
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    with pytest.raises(ValueError):  # restored analysis and unknown destination
        desk.show(mission, "depot", desk.draft_args(mission))
    assert "PR ouverte existe déjà" in desk.verify()
    assert len(desk.forge.pulls) == 1
    desk.forge.merge(1)
    desk.verify()
    assert desk.row()["state"] == "VERIFIEE"


def test_j_two_projects_never_share_a_destination(opened: Callable[..., Desk]) -> None:
    one = opened("one")
    mission = one.mission()
    one.draft(mission)
    before = json.dumps(one.dossier)
    two = opened("two")
    assert "PREPAREE" not in cd.command(two.reference, "")
    with pytest.raises(cp.PublicationStateError, match="inconnue|introuvable|aucune destination"):
        two.show(two.reference, "depot", f"verifier {two.line()}")
    with pytest.raises(ValueError):
        two.show(two.reference, "page", f"verifier D-inconnu {two.item()['id']}")
    assert json.dumps(one.dossier) == before


# ---------------------------------------------------------- what comes back from the remote

def test_a_pull_request_closed_without_merge_is_a_certain_failure(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.close_pull(1)
    assert "fermée sans fusion" in desk.verify()
    assert desk.row()["state"] == "ECHEC"
    desk.draft(mission)
    assert len(desk.forge.pulls) == 2


def test_a_pull_request_modified_before_its_merge_is_a_divergence(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1, **{OPS: "Modifié pendant la relecture 17.\n"})
    assert "contenu différent" in desk.verify()
    assert desk.row()["state"] == "OBSOLETE" and desk.row()["divergence"] == "PARTIELLE"
    assert state(desk.reference, OPS) != "VERIFIE"


def test_a_verified_file_changed_later_sends_its_line_back(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.verify()
    desk.refresh()
    assert state(desk.reference, OPS) == "VERIFIE"
    desk.forge.commit({OPS: "Réécrit plus tard.\n"})
    assert "divergence" in desk.verify()
    assert desk.row()["state"] == "OBSOLETE" and state(desk.reference, OPS) == "A_EXAMINER"


def test_the_same_text_placed_by_hand_still_needs_a_person(desk: Desk) -> None:
    mission = desk.mission()
    text = (mission / decision(desk.reference, OPS)["proposal"]["files"][0]["path"]).read_text()
    desk.forge.commit({OPS: text})
    desk.refresh()
    row = desk.row()
    assert (row["state"], row["operation"]) == ("VERIFIEE", "geste-humain")
    assert state(desk.reference, OPS) != "VERIFIE"


def test_a_new_version_makes_the_notion_text_old(desk: Desk) -> None:
    desk.mission()
    desk.edit()
    assert desk.row("notion")["state"] == "VERIFIEE"
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    assert desk.row("notion")["state"] == "OBSOLETE"
    assert state(desk.reference, OPS) != "VERIFIE"


# ------------------------------------------------------------------------- refreshing

def test_refresh_shows_its_limits_and_a_repeated_one_changes_nothing(desk: Desk) -> None:
    said, action, code = desk.show(desk.reference, "depot", f"actualiser {REPO}")
    assert SECOND in said and "pas surveillé" in said and "pas lu est nommé" in said
    assert desk.forge.calls == []
    before = desk.dossier
    assert "aucun nouveau commit" in desk.approve(desk.reference, action, code)
    assert desk.dossier == before
    for number in range(3):
        desk.forge.commit({"VERSION": str(20 + number), "nouveau.md": f"{number}\n"})
    assert "1 ajouté(s), 1 modifié(s)" in desk.refresh()
    desk.forge.commit({"nouveau.md": None, OPS: None, "docs/ops.md": repository("17")[OPS]})
    assert "supprimé(s)" in desk.refresh()


def test_refresh_refuses_a_mission_an_unknown_repository_and_an_outage(desk: Desk) -> None:
    mission = create(desk.runtime, desk.reference, OPS)
    with pytest.raises(ValueError, match="projet de référence"):
        desk.show(mission, "depot", f"actualiser {REPO}")
    with pytest.raises((ValueError, OSError)):
        desk.show(desk.reference, "depot", "actualiser autre/depot")
    before = desk.dossier
    desk.forge.commit({"VERSION": "18"})
    desk.forge.fail = {f"GET /repos/{REPO}/git/ref/heads/main"}
    with pytest.raises(ValueError, match="indisponible"):
        desk.refresh()
    assert desk.dossier == before
    desk.forge.fail = set()
    desk.refresh()  # the resume is the same command, with its own code


# --------------------------------------------------------------- interrupted operations

class Killed(BaseException):
    """The process died: nothing after this point runs."""


def _kill(monkeypatch: pytest.MonkeyPatch, module: Any, name: str, *, after: bool) -> None:
    original = getattr(module, name)

    def dying(*args: Any, **kwargs: Any) -> Any:
        if after:
            original(*args, **kwargs)
        raise Killed

    monkeypatch.setattr(module, name, dying)


@pytest.mark.parametrize(("module", "name", "after", "expected", "pulls"), [
    (chat_approvals, "consume", False, "PREPAREE", 0),   # before the approval is recorded
    (cp, "approve", True, "ECHEC", 0),                   # after it
    (cp, "attempt", False, "INCERTAINE", 0),             # receipt written, not yet in the dossier
    (native_remote, "_send", False, "INCERTAINE", 0),    # receipt written, nothing sent
    (github_pr, "_open_draft", False, "INCERTAINE", 0),  # during the sending
    (github_pr, "_open_draft", True, "INCERTAINE", 1),   # written there, answer lost
    (native_remote, "_send", True, "INCERTAINE", 1),     # answered, nothing kept here
    (cp, "finish", False, "TENTEE", 1),                  # receipt kept, dossier not written
    (cp, "finish", True, "TENTEE", 1),                   # all written, nothing displayed
])
def test_the_nine_interruptions_never_send_twice(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, module: Any, name: str, after: bool,
        expected: str, pulls: int) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    with monkeypatch.context() as patched:
        _kill(patched, module, name, after=after)
        with pytest.raises(Killed):
            desk.approve(mission, action, code)
    cd.catch_up_safely(desk.reference, ROOT)
    assert desk.row()["state"] == expected
    assert len(desk.forge.pulls) == pulls
    if expected in {"INCERTAINE", "TENTEE"}:
        sent = desk.writes()
        with pytest.raises(cp.PublicationStateError):
            desk.show(mission, "depot", desk.draft_args(mission))
        desk.verify()
        assert desk.writes() == sent
        assert desk.row()["state"] == ("TENTEE" if pulls else "ECHEC")
    if not pulls:
        desk.draft(mission)
    assert len(desk.forge.pulls) == 1


@pytest.mark.parametrize(("moment", "pulls", "said"), [
    ("attempt", 0, "relu"),            # no room for the attempt: nothing leaves
    ("finish", 1, "Rien n'est à renvoyer"),  # sent, no room for its result
])
def test_a_full_dossier_never_sends_twice_and_can_be_given_up(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, moment: str, pulls: int, said: str) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    original = getattr(cp, moment)

    def full(*args: Any, **kwargs: Any) -> Any:
        silent = {**desk.dossier, "coverage": {**desk.dossier["coverage"], "limitations": []}}
        patched.setattr(cd, "MAX_FILE_BYTES", len(cd.serialize_json(silent)))
        return original(*args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(cp, moment, full)
        with pytest.raises(ValueError, match=said):
            desk.approve(mission, action, code)
        sent = desk.writes()
        assert len(desk.forge.pulls) == pulls
        kept = desk.dossier
        cd.catch_up_safely(desk.reference, ROOT)
        told = desk.dossier  # full: what is known of the sending is said, nothing is lost
        assert told["history"][:len(kept["history"])] == kept["history"]
        assert told["history"][-1]["action"] == "reprise-destinations"
        assert not cp._unfinished(desk.row())
        assert desk.row()["state"] == ("TENTEE" if pulls else "ECHEC")
        with pytest.raises(ValueError):
            desk.show(mission, "depot", desk.draft_args(mission))
        assert desk.writes() == sent
        cd.abandon_dossier(desk.reference, kept["id"], "Trop large")
        assert cd.load_dossier(desk.reference, kept["id"])["closed"]["state"] == "ABANDONNE"
    cd.catch_up_safely(desk.reference, ROOT)
    assert desk.writes() == sent and len(desk.forge.pulls) == pulls


def _two_interrupted(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    """The same sending, cut before its result was written, in two dossiers. The first is full."""
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    with monkeypatch.context() as patched:
        _kill(patched, cp, "finish", after=False)
        with pytest.raises(Killed):
            desk.approve(mission, action, code)
    full = desk.dossier
    other = {**copy.deepcopy(full), "id": full["id"] + "b"}
    full["title"] += "x" * 20_000
    for dossier in (full, other):
        write_json(cd.dossier_path(desk.reference, dossier["id"]), dossier, mode=0o600)
    assert [row["id"] for row in cd.list_dossiers(desk.reference)] == [full["id"], other["id"]]
    silent = {**full, "coverage": {**full["coverage"], "limitations": []}}
    monkeypatch.setattr(cd, "MAX_FILE_BYTES", len(cd.serialize_json(silent)))
    return full["id"], other["id"]


def _destination(desk: Desk, identifier: str) -> dict[str, Any]:
    dossier = cd.load_dossier(desk.reference, identifier)
    return next(row for item in dossier["items"] for row in item.get("destinations", []))


def test_a_full_dossier_does_not_stop_the_recovery_of_the_others(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    full, other = _two_interrupted(desk, monkeypatch)
    sent = desk.writes()
    said = cd.catch_up_safely(desk.reference, ROOT)
    assert said["status"] == "CATCH_UP" and len(said["publications"]) == 2
    for identifier in (full, other):
        assert _destination(desk, identifier)["receipt_state"] == "DONE"
    assert cp.recover(desk.reference) == []
    assert cd._load_state(desk.reference)["project_error"] is None
    with pytest.raises(ValueError):  # the full one never becomes closable by itself
        cd.close_dossier(desk.reference, full, "Fini")
    cd.abandon_dossier(desk.reference, full, "Trop large")
    cd.catch_up_safely(desk.reference, ROOT)
    assert cd._analysis_blockers(desk.reference, cd.load_dossier(desk.reference, other),
                                 cd._load_state(desk.reference)) == []
    assert desk.writes() == sent


@pytest.mark.parametrize("room", [True, False], ids=["sans-indentation", "aucune-place"])
def test_after_a_restore_every_dossier_is_to_be_read_again_even_a_full_one(
        desk: Desk, monkeypatch: pytest.MonkeyPatch, room: bool) -> None:
    full, other = _two_interrupted(desk, monkeypatch)
    path, sent = cd.dossier_path(desk.reference, full), desk.writes()
    if not room:
        write_json(path, cd.load_dossier(desk.reference, full), mode=0o600, compact=True)
        monkeypatch.setattr(cd, "MAX_FILE_BYTES", path.stat().st_size)
    before = path.read_bytes()
    assert cd.after_restore(desk.runtime) == 1
    for identifier in (full, other):
        assert _destination(desk, identifier)["state"] == "INCERTAINE"
    assert cd._load_state(desk.reference)["project_error"] is None
    assert path.stat().st_size <= cd.MAX_FILE_BYTES
    assert (path.read_bytes() == before) is not room  # kept beside when there is no room at all
    with pytest.raises(cd.FullError):  # no room for a new decision, and nothing is sent again
        cd.set_level(desk.reference, full, "structurant", "Plus large")
    assert desk.writes() == sent
    cd.abandon_dossier(desk.reference, full, "Trop large")
    assert cd.load_dossier(desk.reference, full)["closed"]["state"] == "ABANDONNE"


def test_a_verification_interrupted_changes_nothing(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    before = desk.dossier
    with monkeypatch.context() as patched:
        _kill(patched, cp, "look_at_github", after=True)
        with pytest.raises(Killed):
            desk.verify()
    assert desk.dossier == before
    desk.verify()
    desk.refresh()
    assert state(desk.reference, OPS) == "VERIFIE"


def test_a_running_sending_is_not_taken_for_a_dead_one(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = desk.mission()
    seen: list[str] = []

    def look(method: str, _path: str) -> None:
        if method == "POST" and not seen:
            cd.catch_up_safely(desk.reference, ROOT)
            seen.append(desk.row()["state"])
            with pytest.raises(ValueError, match="une autre opération"):
                native_remote.perform(ROOT, desk.runtime, mission, "publication", "AAAA")

    desk.forge.on_request = look
    desk.draft(mission)
    assert seen == ["TENTEE"] and desk.row()["receipt_state"] == "DONE"


# ------------------------------------------------------------------------- approvals

def test_a_code_serves_once_and_dies_with_time(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    real = chat_approvals.time.time
    monkeypatch.setattr(chat_approvals.time, "time", lambda: real() + 16 * 60)
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    monkeypatch.setattr(chat_approvals.time, "time", real)
    assert desk.writes() == 0
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    desk.approve(mission, action, code)
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    assert len(desk.forge.pulls) == 1


def _content(desk: Desk, mission: Path) -> None:
    name = decision(desk.reference, OPS)["proposal"]["files"][0]["path"]
    (mission / name).write_text("Autre contenu 17.\n")


def _closed(desk: Desk, _mission: Path) -> None:
    dossier = desk.dossier
    cd.abandon_dossier(desk.reference, dossier["id"], "Plus utile")


def _decided(desk: Desk, _mission: Path) -> None:
    cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "A_EXAMINER", "À revoir")


def _asked_again(desk: Desk, _mission: Path) -> None:
    cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "A_ACTUALISER", "À refaire")


@pytest.mark.parametrize("change", [_content, _closed, _decided, _asked_again])
def test_a_code_dies_when_its_context_moves(
        desk: Desk, change: Callable[[Desk, Path], None]) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    change(desk, mission)
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    assert desk.writes() == 0
    with pytest.raises(ValueError):  # and the same code never comes back
        desk.approve(mission, action, code)


def test_l_a_joined_source_changed_after_the_preview_stops_the_sending(
        opened: Callable[..., Desk]) -> None:
    extra = "config/reseau.yaml"
    desk = opened(first=repository("16", **{extra: "port: 1\n"}),
                  second=repository("17", **{extra: "port: 1\n"}))
    mission = create(desk.runtime, desk.reference, OPS, more=f" avec {extra}")
    finish(desk.runtime, mission)
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    moved = desk.forge.commit({extra: "port: 2\n"})
    desk.refresh()
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    with pytest.raises(ValueError, match="obsolète"):
        desk.show(mission, "depot", desk.draft_args(mission, moved))
    assert desk.writes() == 0 and state(desk.reference, OPS) == "A_EXAMINER"


def test_a_documentary_rule_changed_after_the_preview_stops_the_sending(desk: Desk) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    edit_map(desk.reference, lambda value: value["checks"].pop(0))
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    assert desk.writes() == 0


def test_h_a_customised_document_is_announced_and_its_original_is_kept(desk: Desk) -> None:
    mission = desk.mission()
    said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    assert "Verdict de l'Auditeur" in said
    before = desk.forge.commits[SECOND][OPS]
    desk.approve(mission, action, code)
    assert desk.forge.commits[desk.forge.refs["main"]][OPS] == before
    branch = desk.forge.commits[desk.forge.refs[desk.row()["branch"]]]
    assert {name for name, text in branch.items()
            if desk.forge.commits[SECOND].get(name) != text} == {OPS}


def test_a_diagram_and_its_svg_leave_together_and_are_verified_one_by_one(
        opened: Callable[..., Desk]) -> None:
    from hashlib import sha256

    files = {FLOW: diagram("16"), IMAGE: picture("16")}
    desk = opened(documents=tuple(files), first=repository("16", **files),
                  second=repository("17", **files))
    edit_map(desk.reference, lambda value: value.update(delivery_paths={
        f"diagrams/flux/{Path(name).name}": name for name in files}))
    cd.command(desk.reference, "analyser")
    write_json(desk.reference / cm.REVIEW, {"sealed_inventory": {
        f"diagrams/flux/{Path(name).name}": sha256(text.encode()).hexdigest()
        for name, text in files.items()}})
    mission = create(desk.runtime, desk.reference, *files)
    prepare(desk.runtime, mission)
    request = cm.load(mission)
    assert request is not None
    task = request["tasks"][0]["id"]
    run_project_tasks(ROOT, desk.runtime, mission, runner=writer({
        f"diagrams/{task}/{FLOW}": diagram("17"), f"diagrams/{task}/{IMAGE}": picture("17")}))
    audit(desk.runtime, mission)
    project_ui.complete(ROOT, desk.runtime, mission)
    order = f"livrables {REPO} {SECOND} atelier/schema diagrams/{task}"
    with pytest.raises(ValueError, match="vont ensemble"):
        desk.show(mission, "depot", f"{order} {FLOW}")
    desk.do(mission, "depot", order)
    assert {desk.row(target=name)["state"] for name in files} == {"TENTEE"}
    desk.forge.merge(1, **{IMAGE: picture("retouché")})
    desk.verify(target=FLOW)
    desk.verify(target=IMAGE)
    for line in files:  # each line of the pair waits for both files
        seen = {row["path"]: row["state"] for row in desk.item(line)["destinations"]}
        assert seen == {FLOW: "VERIFIEE", IMAGE: "OBSOLETE"}


def test_an_abandoned_mission_publishes_nothing(desk: Desk) -> None:
    mission = create(desk.runtime, desk.reference, OPS)
    dossier = desk.dossier["id"]
    cd.command(desk.reference, f"abandonner-mission {dossier} {mission.name} Inutile")
    with pytest.raises(ValueError):
        desk.show(mission, "depot", desk.draft_args(mission))


def test_a_source_the_import_no_longer_reads_is_never_conform(opened: Callable[..., Desk]) -> None:
    desk = opened(names=set())  # the real filter: VERSION is not read any more
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.merge(1)
    desk.refresh()
    row = desk.row()
    assert row["remote"]["step"] == "PR_FUSIONNEE"  # what was published is a fact
    assert row["state"] == "OBSOLETE"  # it no longer proves anything about its sources (CA-606-03)
    assert state(desk.reference, OPS) == "A_EXAMINER"  # its source is not known any more


def test_a_code_belongs_to_one_project_and_one_action(desk: Desk) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    with pytest.raises(ValueError):
        desk.approve(desk.reference, action, code)
    with pytest.raises(ValueError):
        desk.approve(mission, "lecture", code)
    assert desk.writes() == 0


# ------------------------------------------------------- divergences, refusals, return

def test_a_followed_block_is_compared_and_never_overwritten(desk: Desk) -> None:
    desk.mission()
    line = desk.line()
    desk.do(desk.reference, "page", f"suivre {LINK} {line}")
    assert desk.row("notion")["state"] == "NON_VERIFIEE"
    assert "inchangé" in desk.verify("page")
    desk.forge.blocks[BLOCK] = "Ma précision personnelle"
    assert "divergence" in desk.verify("page")
    said = cd.command(desk.reference, f"divergence {line}")
    assert "Texte initial" in said and "Ma précision personnelle" in said
    assert all(f"`{choice}`" in said for choice in cp.CHOICES)
    assert desk.writes() == 0
    row = next(index for index, value in enumerate(desk.item()["destinations"], 1)
               if value["kind"] == "notion")
    cd.command(desk.reference, f"destination {line} {row} conforme Ma précision est juste")
    assert desk.row("notion")["state"] == "VERIFIEE"
    assert "jugé conforme par une personne" in desk.row("notion")["proof"]


def test_the_five_choices_modify_no_document(desk: Desk) -> None:
    dossier = desk.dossier["id"]
    line = ident(desk.reference, README)
    for choice in ("besoin", "technique"):
        said = cd.command(desk.reference, f"trancher {dossier} {line} {choice} Port en plus")
        assert "sans rien modifier" in said
    assert len(desk.item(README)["requests"]) == 2
    assert state(desk.reference, README) == "A_EXAMINER"
    cd.command(desk.reference, f"trancher {dossier} {line} garder Voulu")
    assert state(desk.reference, README) == "DIFFERENCE_VOULUE"
    cd.command(desk.reference, f"trancher {dossier} {ident(desk.reference, ADR)} "
               "reporter --until 2099-01-01 Plus tard")
    assert state(desk.reference, ADR) == "REPORTE"
    cd.command(desk.reference, f"trancher {dossier} {ident(desk.reference, OPS)} reference Oui")
    assert state(desk.reference, OPS) == "A_ACTUALISER"
    with pytest.raises(cd.ChangeError, match="choix inconnu"):
        cd.command(desk.reference, f"trancher {dossier} {line} fusionner Tout")
    assert desk.forge.calls == []


def test_a_refused_destination_is_traced_and_reopens_its_line(desk: Desk) -> None:
    mission = desk.mission()
    desk.show(mission, "depot", desk.draft_args(mission))
    cd.command(desk.reference, f"destination {desk.line()} 1 refuser Pas cette version")
    assert desk.row()["state"] == "REFUSEE" and desk.row()["reason"] == "Pas cette version"
    assert state(desk.reference, OPS) == "A_EXAMINER"


def test_giving_up_a_dossier_names_what_is_still_open_elsewhere(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    with pytest.raises(cp.PublicationStateError, match="ferme-la sur GitHub"):
        cd.command(desk.reference, f"destination {desk.line()} 1 refuser Non")
    said = cd.command(desk.reference, f"abandonner {desk.dossier['id']} Plus utile")
    assert "pull/1" in said and "pull/1" in desk.dossier["closed"]["destinations_open"][0]


def test_a_vanished_repository_leaves_a_written_way_out(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.forge.fail = {"GET *"}
    with pytest.raises(ValueError):
        desk.verify()
    cd.command(desk.reference, f"destination {desk.line()} 1 refuser Dépôt supprimé")
    assert desk.row()["state"] == "REFUSEE"


def test_the_old_text_comes_back_only_with_a_new_code(desk: Desk) -> None:
    desk.mission()
    desk.edit()
    said = native_remote.command(desk.runtime, desk.reference, "page", "retour")
    assert "Texte initial" in said
    desk.do(desk.reference, "page", "retour 1")
    assert desk.forge.blocks[BLOCK] == "Texte corrigé"
    said, action, code = desk.show(desk.reference, "page", "relire")
    assert "Texte initial" in said
    desk.approve(desk.reference, action, code)
    assert desk.forge.blocks[BLOCK] == "Texte initial"


def test_a_followed_block_is_not_changed_behind_its_line(desk: Desk) -> None:
    desk.mission()
    desk.edit()
    with pytest.raises(ValueError, match="est suivi par"):
        desk.show(desk.reference, "page", f"modifier {LINK}\nHors dossier")


# ---------------------------------------------------------------- mixed deliverables

def _mixed(desk: Desk) -> tuple[Path, Path]:
    from clawfedora.project_intake import create_project

    note = desk.runtime.parent / "note.md"
    note.write_text("Mission libre.", encoding="utf-8")
    project = create_project(ROOT, desk.runtime, "mixte", "Projet mixte", intake_items=[note])
    write_json(project / "project.json",
               read_json(project / "project.json") | {"status": "COMPLETE"})
    stage = project / "deliverables/lot"
    stage.mkdir(parents=True)
    drawing = '<mxfile><diagram><mxGraphModel><root><mxCell id="1" value="Port {}"/></root>' \
              "</mxGraphModel></diagram></mxfile>"
    (stage / "guide.md").write_text("# Guide\n")
    (stage / "schema.drawio").write_text(drawing.format("8443"))
    (stage / "schema.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><text>Port 443</text></svg>')
    for name in ("guide.pdf", "guide.docx", "guide.pptx"):
        (stage / name).write_bytes(b"\x00binaire")
    return project, stage


def test_i_mixed_deliverables_are_all_named_and_only_the_chosen_ones_leave(desk: Desk) -> None:
    project, _stage = _mixed(desk)
    order = f"livrables {REPO} {SECOND} atelier/mixte deliverables/lot"
    with pytest.raises(ValueError) as refused:
        desk.show(project, "depot", order)
    for name in ("guide.pdf", "guide.docx", "guide.pptx", "guide.md,schema.drawio,schema.svg"):
        assert name in str(refused.value)
    with pytest.raises(ValueError, match="vont ensemble"):
        desk.show(project, "depot", f"{order} guide.md,schema.svg")
    with pytest.raises(ValueError, match="binaire"):
        desk.show(project, "depot", f"{order} guide.md,guide.pdf")
    said, action, code = desk.show(project, "depot", f"{order} guide.md,schema.drawio,schema.svg")
    assert said.count("**Non envoyé**") == 3 and "mêmes valeurs" in said
    desk.approve(project, action, code)
    branch = desk.forge.commits[desk.forge.refs["atelier/mixte"]]
    assert set(branch) - set(repository("17")) == {"guide.md", "schema.drawio", "schema.svg"}


def test_i_a_file_added_after_the_preview_kills_the_code(desk: Desk) -> None:
    project, stage = _mixed(desk)
    _said, action, code = desk.show(
        project, "depot", f"livrables {REPO} {SECOND} atelier/mixte deliverables/lot guide.md")
    (stage / "ajout.pdf").write_bytes(b"\x00")
    with pytest.raises(ValueError):
        desk.approve(project, action, code)
    assert desk.writes() == 0


# --------------------------------------------------------- public and private, old rows

def test_the_previous_text_stays_out_of_every_shared_record(desk: Desk) -> None:
    desk.mission()
    desk.edit()
    cd.command(desk.reference, f"exporter {desk.runtime / 'projects/sortie.json'}")
    for path in (desk.runtime / "projects").rglob("*"):
        if path.is_file() and cp.TEXTS.as_posix() not in path.as_posix():
            assert b"Texte initial" not in path.read_bytes(), path
    assert "Texte initial" not in json.dumps(cd.mentor_status(desk.reference), ensure_ascii=False)


def test_the_mentor_explains_without_any_code(desk: Desk) -> None:
    mission = desk.mission()
    _said, _action, code = desk.show(mission, "depot", desk.draft_args(mission))
    seen = json.dumps(cd.mentor_status(desk.reference), ensure_ascii=False)
    assert "next_action" in seen and "PREPAREE" in seen and f'"{code}"' not in seen


def test_the_command_line_is_not_a_way_around_a_mission(
        desk: Desk, capsys: pytest.CaptureFixture[str]) -> None:
    mission = desk.mission()
    stage = mission / f"deliverables/maj-{ident(desk.reference, OPS)}"
    args = ["--repo", REPO, "--base-sha", SECOND, "--branch", "atelier/direct", "--changes"]
    assert github_pr.main([*args, str(stage)]) != 0
    free = desk.runtime.parent / "libre"
    free.mkdir()
    (free / "NOTE.md").write_text("# Note\n")
    assert github_pr.main([*args, str(free)]) == 0


@pytest.mark.parametrize("spoil", [
    {"state": "VERIFIEE"}, {"state": "TENTEE"}, {"state": "INCONNU"}, {"to": "github:a/b:c.md"},
    {"expected_sha256": "abc"}, {"path": "../dehors"}, {"history": []}, {"kind": "disque"}])
def test_a_row_that_says_more_than_its_proofs_is_refused(
        desk: Desk, spoil: dict[str, Any]) -> None:
    mission = desk.mission()
    desk.show(mission, "depot", desk.draft_args(mission))
    dossier = desk.dossier
    item = next(row for row in dossier["items"] if row["target"] == OPS)
    item["destinations"][0] |= spoil
    with pytest.raises(cd.SchemaError):
        cd.validate_dossier(dossier, project_id=desk.reference.name)


def test_only_the_written_transitions_exist() -> None:
    assert set(cp.ALLOWED) == cp.STATES
    assert cp.PREPARED not in cp.ALLOWED[cp.UNCERTAIN] | cp.ALLOWED[cp.ATTEMPTED]
    assert cp.APPROVED not in cp.ALLOWED[cp.FAILED] | cp.ALLOWED[cp.OBSOLETE]
    assert {state for state, after in cp.ALLOWED.items() if cp.ATTEMPTED in after} == {
        cp.APPROVED, cp.ATTEMPTED, cp.UNCERTAIN,
        cp.FAILED}  # a closed pull request reopened on GitHub; ``attempt`` asks for APPROVED


def test_14_github_and_notion_changed_together_give_two_rows_and_no_merge(desk: Desk) -> None:
    mission = desk.mission()
    desk.draft(mission)
    desk.do(desk.reference, "page", f"suivre {LINK} {desk.line()}")
    desk.forge.commit({OPS: "Réécrit sur GitHub.\n"})
    desk.forge.blocks[BLOCK] = "Réécrit sur Notion"
    sent = desk.writes()
    desk.refresh()
    desk.verify("page")
    said = cd.command(desk.reference, f"divergence {desk.line()}")
    assert "A_ECLAIRCIR" in said and "EXTERNE" in said and "Rien n'est fusionné" in said
    assert desk.writes() == sent and state(desk.reference, OPS) == "A_EXAMINER"


def test_38_weeks_later_nothing_old_can_be_sent(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = desk.mission()
    _said, action, code = desk.show(mission, "depot", desk.draft_args(mission))
    real = chat_approvals.time.time
    monkeypatch.setattr(chat_approvals.time, "time", lambda: real() + 30 * 86400)
    said = cd.command(desk.reference, f"destinations {desk.line()}")
    assert "PREPAREE" in said and "plus de 15 minutes" in said and "préparée 20" in said
    with pytest.raises(ValueError):
        desk.approve(mission, action, code)
    assert desk.writes() == 0


def test_keeping_a_difference_on_a_proposed_line_examines_it_first(desk: Desk) -> None:
    desk.mission()
    line = desk.line()
    with pytest.raises(cp.PublicationStateError, match="--until"):
        cd.command(desk.reference, f"trancher {line} reporter Plus tard")
    assert state(desk.reference, OPS) == "PROPOSE"  # refused before any step
    cd.command(desk.reference, f"trancher {line} garder Voulu ici")
    assert state(desk.reference, OPS) == "DIFFERENCE_VOULUE"


def test_a_notion_text_approved_for_the_old_version_stays_old_when_read_again(
        desk: Desk) -> None:
    desk.mission()
    desk.edit()
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    assert desk.row("notion")["state"] == "OBSOLETE"
    said = desk.verify("page")
    assert "version précédente" in said and desk.row("notion")["state"] == "OBSOLETE"
    cd.decide(desk.reference, desk.dossier["id"], desk.item()["id"], "VERIFIE", "Relu")
    assert any(row["item"] == desk.item()["id"] and "OBSOLETE" in row["state"]
               for row in cd._project_closure(desk.reference, desk.dossier)["blockers"])
    # The way out: a new text, or a person who writes that this one is still right.
    cd.command(desk.reference, f"destination {desk.line()} 1 conforme Vrai aussi pour 18")
    assert desk.row("notion")["state"] == "VERIFIEE"
    desk.forge.commit({"hors-sujet.md": "Sans rapport.\n"})
    desk.refresh()
    assert desk.row("notion")["state"] == "VERIFIEE"  # an unrelated commit changes nothing


def test_a_person_judges_only_what_was_read_after_the_change(desk: Desk) -> None:
    desk.mission()
    desk.edit()
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    with pytest.raises(cp.PublicationStateError, match="relu"):
        cd.command(desk.reference, f"destination {desk.line()} 1 conforme Sans relire")


def test_a_source_that_moves_during_an_uncertain_sending_leaves_no_false_proof(
        desk: Desk) -> None:
    desk.mission()
    desk.forge.lose = {f"PATCH /v1/blocks/{BLOCK}"}
    with pytest.raises(ValueError):
        desk.edit()
    desk.forge.lose = set()
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    assert desk.row("notion")["state"] == "INCERTAINE"  # read again first
    said = desk.verify("page")
    assert "version précédente" in said and desk.row("notion")["state"] == "OBSOLETE"
    assert desk.writes() == 1


def test_a_rule_that_moves_during_the_sending_leaves_no_false_proof(desk: Desk) -> None:
    desk.mission()

    def during(method: str, _path: str) -> None:
        if method == "PATCH":
            edit_map(desk.reference, lambda value: value["checks"][0].update(strict=True))
            cd.command(desk.reference, "analyser")

    desk.forge.on_request = during
    desk.edit()
    row = desk.row("notion")
    assert (row["state"], row["receipt_state"]) == ("OBSOLETE", "DONE")
    assert "version précédente" in row["reason"]
