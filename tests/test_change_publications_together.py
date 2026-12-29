"""One code for several destinations of a dossier (G11-4B). Real dossiers, missions, codes and
receipts, against a synthetic GitHub and Notion on loopback. Nothing reaches a real service."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import test_change_publications as publications
from test_change_independent_audit import edit_map
from test_change_missions import (
    ADR,
    OPS,
    README,
    REPO,
    create,
    finish,
    local_delivery,
    repository,
    state,
)
from test_change_missions_audit import GUIDE

from clawfedora import change_dossier as cd
from clawfedora import change_missions as cm
from clawfedora import change_publications as cp
from clawfedora import native_remote, notion_write, remote_tokens
from clawfedora.project_common import now, read_json, write_json

Desk = publications.Desk
opened = publications.opened
BLOCK, OTHER, PAGE = publications.BLOCK, publications.OTHER, publications.PAGE
SECOND_LINK = f"https://www.notion.so/espace/Page-synth-{PAGE}?pvs=4#{OTHER}"


@pytest.fixture
def desk(opened: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    """The documents are known productions: only those may share a code."""
    monkeypatch.setattr(cm, "_origin", lambda *_args: cm.PRODUCED)
    return opened()


def read(desk: Any, text: str = "Texte corrigé", target: str = OPS,
         link: str = publications.LINK, ours: bool = True) -> None:
    """The person has a Notion block compared; nothing is written. ``ours``: the text there now
    is the last one sent from here, which only a receipt can prove."""
    if ours:
        block = link.partition("#")[2]
        folder = desk.reference / native_remote.RECEIPTS
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / f"00000000-{block}.json", {
            "target": f"notion-modifier {PAGE} {block}", "title": "Remplacer un bloc Notion",
            "at": now(), "state": "DONE", "result": "remplacé", "block": block,
            "expected_sha256": cp.digest(desk.forge.blocks[block])})
    desk.do(desk.reference, "page", f"modifier {link} pour {desk.line(target)}\n{text}")


def order(desk: Any, *names: str) -> str:
    parts = []
    for name in names:
        target, _, side = name.partition(":")
        parts.append(desk.line(target).split()[1] + (f":{side}" if side else ""))
    return f"ensemble {desk.dossier['id']} {','.join(parts)}"


def both(desk: Any) -> Path:
    mission: Path = desk.mission()
    read(desk)
    return mission


def show(desk: Any, *names: str) -> tuple[str, str]:
    said, action, code = desk.show(desk.reference, "depot", order(desk, *(names or (OPS,))))
    assert action == "publication"
    return said, code


def send(desk: Any, code: str) -> str:
    return str(desk.approve(desk.reference, "publication", code))


def patches(desk: Any) -> int:
    return sum(call["method"] == "PATCH" for call in desk.forge.writes())


# ------------------------------------------------------------------ the whole journey

def test_one_code_sends_the_draft_and_the_page_then_each_is_proven_alone(desk: Any) -> None:
    mission = both(desk)
    assert "prêt : `" in native_remote.command(
        desk.runtime, desk.reference, "depot", f"ensemble {desk.dossier['id']}")
    calls = len(desk.forge.calls)
    said, code = show(desk)
    assert len(desk.forge.calls) == calls  # the preview asks nothing to the network
    for shown in (f"github:{REPO}:{OPS}", f"notion:{PAGE}/{BLOCK}", "Envoi 1 sur 2",
                  "Envoi 2 sur 2", "Texte initial", "Texte corrigé", "Version 17",
                  "ce seul ensemble"):
        assert shown.casefold() in said.replace("\\", "").casefold(), shown
    assert [row["state"] for row in desk.item()["destinations"]] == ["PREPAREE"] * 2
    result = send(desk, code)
    assert result.startswith("2 envoi(s) sur 2 fait(s).")
    assert len(desk.forge.pulls) == 1 and desk.forge.blocks[BLOCK] == "Texte corrigé"
    draft, page = desk.row(), desk.row("notion")
    assert (draft["state"], page["state"]) == ("TENTEE", "VERIFIEE")
    receipts = [read_json(mission / draft["receipt"]), read_json(desk.reference / page["receipt"])]
    assert {row["state"] for row in receipts} == {"DONE"}
    assert receipts[0]["group"] == receipts[1]["group"] == draft["group_sha256"]
    assert receipts[0]["approved_sha256"] != receipts[1]["approved_sha256"]
    assert cd._project_closure(desk.reference, desk.dossier)["state"] == "PUBLIE_EN_PARTIE"
    assert state(desk.reference, OPS) == "PROPOSE"
    with pytest.raises(ValueError):
        send(desk, code)  # one use
    desk.forge.merge(1)
    desk.refresh()
    assert state(desk.reference, OPS) == "VERIFIE"
    actions = [event["action"] for event in desk.dossier["history"]]
    assert actions.count("approuver-ensemble") == actions.count("ensemble-termine") == 1
    publications.codes_nowhere(desk, code)


def test_lines_of_two_missions_share_one_code(desk: Any) -> None:
    desk.mission(OPS)
    desk.mission(README)
    _said, code = show(desk, OPS, README)
    assert send(desk, code).startswith("2 envoi(s) sur 2")
    assert len(desk.forge.pulls) == 2
    assert desk.row()["branch"] != desk.row(target=README)["branch"]
    for number in (1, 2):
        desk.forge.merge(number)
    desk.refresh()
    assert state(desk.reference, OPS) == state(desk.reference, README) == "VERIFIE"


def test_two_blocks_read_one_after_the_other_go_together(desk: Any) -> None:
    desk.mission()
    read(desk)
    read(desk, "Autre texte corrigé", link=SECOND_LINK)
    said, code = show(desk, f"{OPS}:page")
    assert "Texte initial" in said and "Autre bloc" in said
    send(desk, code)
    assert desk.forge.blocks == {BLOCK: "Texte corrigé", OTHER: "Autre texte corrigé"}


def test_a_person_may_take_one_side_only(desk: Any) -> None:
    both(desk)
    said, code = show(desk, f"{OPS}:depot")
    assert "notion:" not in said
    send(desk, code)
    assert desk.forge.blocks[BLOCK] == "Texte initial" and len(desk.forge.pulls) == 1


# -------------------------------------------------- the code covers the exact list, once

def test_another_list_is_another_code_and_the_first_one_dies(desk: Any) -> None:
    both(desk)
    _said, first = show(desk)
    _said, second = show(desk, f"{OPS}:page")
    with pytest.raises(ValueError):
        send(desk, first)
    assert desk.writes() == 0
    assert send(desk, second).startswith("1 envoi(s) sur 1")
    assert desk.forge.pulls == []


def test_14_and_24_a_text_changed_after_the_code_refuses_everything(desk: Any) -> None:
    mission = both(desk)
    _said, code = show(desk)
    path = next((mission / "deliverables").rglob("exploitation.md"))
    path.write_text("Autre texte\n", encoding="utf-8")
    with pytest.raises(ValueError):
        send(desk, code)
    assert desk.writes() == 0 and desk.forge.blocks[BLOCK] == "Texte initial"
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("OBSOLETE", "PREPAREE")


def test_58_the_source_moves_while_the_code_is_shown(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    with pytest.raises(ValueError):
        send(desk, code)
    assert desk.writes() == 0
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("OBSOLETE", "OBSOLETE")
    with pytest.raises(ValueError, match="rien ne peut partir ensemble"):
        show(desk)


def test_an_old_code_is_refused(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)
    store = desk.runtime / "state/chat-approvals" / f"{desk.reference.name}.json"
    value = read_json(store)
    value["pending"][code]["expires_at"] = 1
    write_json(store, value)
    with pytest.raises(ValueError):
        send(desk, code)
    assert desk.writes() == 0


def test_the_dossier_moves_between_two_sendings(desk: Any) -> None:
    """Each sending checks its own context at the last moment, not only the whole at the start."""
    both(desk)
    _said, code = show(desk)

    def during(method: str, path: str) -> None:
        if method == "POST" and path.endswith("/pulls"):
            desk.forge.on_request = None
            cd.decide(desk.reference, *desk.line().split(), "A_EXAMINER", "Je relis")

    desk.forge.on_request = during
    said = send(desk, code)
    assert "Ensemble incomplet" in said and patches(desk) == 0
    assert desk.row("notion")["state"] == "OBSOLETE" and len(desk.forge.pulls) == 1


# ------------------------------------------------------------ partial results and resuming

def test_21_the_page_fails_and_only_the_page_is_taken_again(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)
    desk.forge.blocks[BLOCK], desk.forge.edited = "Ma note", desk.forge.edited + 1
    said = send(desk, code)
    assert said.startswith("1 envoi(s) sur 2 fait(s). Ensemble incomplet")
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("TENTEE", "ECHEC")
    assert desk.forge.blocks[BLOCK] == "Ma note"
    with pytest.raises(ValueError, match="déjà ouverte.*relis le bloc"):
        show(desk)  # the draft is not redone, and the page asks for a new reading
    read(desk, "Texte corrigé et ma note")
    said, code = show(desk)
    assert "Non compris" in said and "déjà ouverte" in said and "Envoi 1 sur 1" in said
    send(desk, code)
    assert len(desk.forge.pulls) == 1 and patches(desk) == 1
    assert desk.row("notion")["state"] == "VERIFIEE"


def test_the_draft_fails_and_the_page_still_goes(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)
    desk.forge.commit({"hors-sujet.md": "Autre.\n"})  # unknown here: the base is refused there
    said = send(desk, code)
    assert "Non abouti" in said and desk.row()["state"] == "ECHEC"
    assert desk.row("notion")["state"] == "VERIFIEE" and desk.forge.pulls == []


def test_when_nothing_goes_the_result_is_a_failure(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)
    desk.forge.fail = {"GET *", "POST *", "PATCH *"}
    with pytest.raises(ValueError, match="0 envoi.*rien n'est relancé"):
        send(desk, code)
    assert desk.writes() == 0
    assert cp.VERIFIED not in {row["state"] for row in desk.item()["destinations"]}


@pytest.mark.parametrize("lost", ["pulls", "blocks"])
def test_48_a_lost_answer_is_read_and_never_sent_again(desk: Any, lost: str) -> None:
    both(desk)
    _said, code = show(desk)
    desk.forge.lose = {f"POST /repos/{REPO}/pulls", f"PATCH /v1/blocks/{BLOCK}"} & {
        f"POST /repos/{REPO}/{lost}", f"PATCH /v1/{lost}/{BLOCK}"}
    said = send(desk, code)
    desk.forge.lose = set()
    assert "1 envoi(s) sur 2" in said
    kind, op = ("github", "depot") if lost == "pulls" else ("notion", "page")
    assert desk.row(kind)["state"] == "INCERTAINE"
    sent = desk.writes()
    with pytest.raises(ValueError, match="rien ne peut partir ensemble"):
        show(desk)
    desk.verify(op)
    assert desk.writes() == sent
    assert desk.row(kind)["state"] == ("TENTEE" if lost == "pulls" else "VERIFIEE")
    assert len(desk.forge.pulls) == patches(desk) == 1


def test_a_new_attempt_has_a_new_branch_and_the_same_one_on_every_page(desk: Any) -> None:
    both(desk)
    _said, code = show(desk, f"{OPS}:depot")
    first = desk.row()["branch"]
    desk.forge.fail = {f"POST /repos/{REPO}/pulls"}
    with pytest.raises(ValueError):
        send(desk, code)
    desk.forge.fail = set()
    desk.verify()
    assert desk.row()["state"] == "ECHEC"
    _said, _code = show(desk, f"{OPS}:depot")
    second = desk.row()["branch"]
    _said, code = show(desk, f"{OPS}:depot")
    assert first != second == desk.row()["branch"]
    send(desk, code)
    assert len(desk.forge.pulls) == 1


def test_a_busy_worker_stops_one_sending_and_says_so(
        desk: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    both(desk)
    _said, code = show(desk)
    plain = native_remote.worker_lock

    def lock(runtime: Path) -> Any:
        if len(desk.forge.pulls) == 1:
            raise ValueError("un autre traitement est en cours")
        return plain(runtime)

    monkeypatch.setattr(native_remote, "worker_lock", lock)
    said = send(desk, code)
    assert "un autre traitement" in said and patches(desk) == 0
    assert desk.row("notion")["state"] == "OBSOLETE"


class Cut(BaseException):
    """The power goes off."""


@pytest.mark.parametrize("moment", ["accord", "avant le second", "pendant le second"])
def test_a_cut_leaves_a_clear_state_and_sends_nothing_more(
        desk: Any, monkeypatch: pytest.MonkeyPatch, moment: str) -> None:
    both(desk)
    _said, code = show(desk)
    plain_approve, plain_send = cp.approve, native_remote._send
    seen: list[str] = []

    def approve(project: Path, plan: dict[str, Any], digest: str) -> None:
        seen.append(plan["kind"])
        if moment == "accord" or moment == "avant le second" and len(seen) == 2:
            raise Cut
        plain_approve(project, plan, digest)

    def sending(*args: Any, **more: Any) -> Any:
        if moment == "pendant le second" and len(seen) == 2:
            raise Cut
        return plain_send(*args, **more)

    monkeypatch.setattr(cp, "approve", approve)
    monkeypatch.setattr(native_remote, "_send", sending)
    with pytest.raises(Cut):
        send(desk, code)
    monkeypatch.undo()
    sent = desk.writes()
    cd.command(desk.reference, "reprendre")
    native_remote.command(desk.runtime, desk.reference, "depot",
                          f"ensemble {desk.dossier['id']}")
    assert (desk.row()["state"], desk.row("notion")["state"]) == {
        "accord": ("OBSOLETE", "OBSOLETE"), "avant le second": ("TENTEE", "OBSOLETE"),
        "pendant le second": ("TENTEE", "INCERTAINE")}[moment]
    assert desk.writes() == sent
    with pytest.raises(ValueError):
        send(desk, code)


# ---------------------------------------------------------------- what never shares a code

def test_a_personal_document_is_approved_alone(opened: Callable[..., Any]) -> None:
    desk = opened()
    both(desk)
    with pytest.raises(ValueError, match="document personnel ou retouché"):
        show(desk, f"{OPS}:depot")
    said, code = show(desk)
    assert "Non compris" in said and f"github:{REPO}" not in said.replace("\\", "")
    send(desk, code)
    assert desk.forge.pulls == []


def test_a_document_known_as_produced_here_shares_a_code(opened: Callable[..., Any]) -> None:
    """Without any shortcut: the map and the delivery say that this text was written here."""
    guide = {GUIDE: "# Guide\n\nVersion 16.\n"}
    desk = opened(documents=(GUIDE,), first=repository("16", **guide),
                  second=repository("17", **guide))
    edit_map(desk.reference, lambda value: value.update(
        delivery_paths={"deliverables/guide/guide.md": GUIDE}))
    cd.command(desk.reference, "analyser")
    local_delivery(desk.reference)
    desk.mission(GUIDE)
    read(desk, target=GUIDE)
    said, code = show(desk, GUIDE)
    assert "Non envoyé" in said and "guide.pdf" in said  # placed by hand, and said
    assert send(desk, code).startswith("2 envoi(s) sur 2")
    assert desk.row(target=GUIDE)["state"] == "TENTEE" and len(desk.forge.pulls) == 1


def test_a_personal_document_stays_personal_after_its_publication(
        opened: Callable[..., Any]) -> None:
    desk = opened()
    desk.draft(desk.mission())
    desk.forge.merge(1)
    desk.refresh()
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    finish(desk.runtime, create(desk.runtime, desk.reference, OPS),
           lambda text: text.replace("17", "18"))
    with pytest.raises(ValueError, match="document personnel ou retouché"):
        show(desk)


def test_a_block_needs_the_proof_that_its_text_comes_from_here(desk: Any) -> None:
    """Counter-audit CA-609-01: unknown or retouched, the block is approved alone."""
    desk.mission()
    read(desk, ours=False)  # never sent from here: nobody knows who wrote it
    with pytest.raises(ValueError, match="rien ne prouve"):
        show(desk, f"{OPS}:page")
    _said, action, code = desk.show(desk.reference, "page", "relire")
    desk.approve(desk.reference, action, code)
    read(desk, "Deuxième version", ours=False)  # now it holds exactly what was approved here
    _said, code = show(desk, f"{OPS}:page")
    send(desk, code)
    desk.forge.blocks[BLOCK], desk.forge.edited = "Retouché par Mathias", 9
    read(desk, "Nouvelle version", ours=False)
    with pytest.raises(ValueError, match="rien ne prouve"):
        show(desk, f"{OPS}:page")
    assert desk.forge.blocks[BLOCK] == "Retouché par Mathias"


def test_a_text_prepared_for_the_old_sources_is_prepared_again(desk: Any) -> None:
    """Counter-audit CA-609-02: alone or together, it never goes for the new version."""
    both(desk)
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    finish(desk.runtime, create(desk.runtime, desk.reference, OPS),
           lambda text: text.replace("17", "18"))
    with pytest.raises(ValueError, match="sources ont changé"):
        show(desk, f"{OPS}:page")
    with pytest.raises(ValueError, match="sources de cette ligne ont changé"):
        native_remote.command(desk.runtime, desk.reference, "page", "relire")
    said, _code = show(desk)
    assert "Envoi 1 sur 1" in said and "Non compris" in said


def test_a_page_prepared_before_the_merge_may_follow_it(desk: Any) -> None:
    both(desk)
    _said, code = show(desk, f"{OPS}:depot")
    send(desk, code)
    desk.forge.merge(1)
    desk.refresh()
    _said, code = show(desk, f"{OPS}:page")
    send(desk, code)
    assert desk.row("notion")["state"] == "VERIFIEE"


def test_a_line_under_examination_does_not_block_the_others(desk: Any) -> None:
    """Counter-audit CA-609-03: it stays out, with its reason."""
    both(desk)
    desk.mission(README)
    cd.decide(desk.reference, *desk.line().split(), "A_EXAMINER", "Je relis")
    listed = native_remote.command(
        desk.runtime, desk.reference, "depot", f"ensemble {desk.dossier['id']}")
    assert f"prêt : `{desk.line().split()[1]}:page`" not in listed
    said, code = show(desk, OPS, README)
    assert "Envoi 1 sur 1" in said and "A_EXAMINER" in said.replace("\\", "")
    assert send(desk, code).startswith("1 envoi(s) sur 1")
    assert desk.forge.blocks[BLOCK] == "Texte initial"


def test_one_merge_does_not_make_the_other_draft_old(desk: Any) -> None:
    desk.mission(OPS)
    desk.mission(README)
    _said, code = show(desk, OPS, README)
    send(desk, code)
    desk.forge.merge(1)
    desk.refresh()
    assert desk.row(target=README)["state"] == "TENTEE"
    desk.forge.merge(2)
    desk.refresh()
    assert state(desk.reference, OPS) == state(desk.reference, README) == "VERIFIE"


def test_looking_during_the_sendings_does_not_touch_the_next_one(desk: Any) -> None:
    both(desk)
    _said, code = show(desk)

    def during(method: str, path: str) -> None:
        if method == "POST" and path.endswith("/pulls"):
            native_remote.command(desk.runtime, desk.reference, "depot",
                                  f"ensemble {desk.dossier['id']}")
            cd.command(desk.reference, "reprendre")

    desk.forge.on_request = during
    assert send(desk, code).startswith("2 envoi(s) sur 2")


def test_47_a_private_passage_refuses_the_whole(desk: Any) -> None:
    sentence = "Le mot de passe du coffre est rangé dans le tiroir du haut"
    desk.forge.blocks[BLOCK] = sentence
    mission = create(desk.runtime, desk.reference, OPS)
    finish(desk.runtime, mission, lambda text: text + sentence + "\n")
    read(desk)
    read(desk, "Autre texte", link=SECOND_LINK)  # the first comparison is no longer the last one
    with pytest.raises(ValueError, match="Notion privé"):
        show(desk)
    assert desk.writes() == 0


def test_no_more_than_five_destinations(desk: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    both(desk)
    assert native_remote.MAX_TOGETHER == 5
    monkeypatch.setattr(native_remote, "MAX_TOGETHER", 1)
    with pytest.raises(ValueError, match="2 destinations, 1 au plus"):
        show(desk)
    assert not desk.item().get("destinations")


@pytest.mark.parametrize("args", ["ensemble", "ensemble {d} {i} plus", "ensemble {d} {i},{i}",
                                  "ensemble {d} {i},{i}:page", "ensemble {d} {i}:tout",
                                  "ensemble {d} I-99", "ensemble inconnu {i}"])
def test_an_unclear_order_gives_no_code(desk: Any, args: str) -> None:
    both(desk)
    identifier, item = desk.line().split()
    with pytest.raises((ValueError, OSError)):
        native_remote.command(desk.runtime, desk.reference, "depot",
                              args.format(d=identifier, i=item))


def test_a_line_without_a_proposal_or_a_mission_conversation_is_refused(desk: Any) -> None:
    mission = both(desk)
    with pytest.raises(ValueError, match="aucune proposition"):
        show(desk, ADR)
    with pytest.raises(ValueError, match="projet de référence"):
        native_remote.command(desk.runtime, mission, "depot", order(desk, OPS))


def test_a_missing_token_gives_no_code(desk: Any) -> None:
    both(desk)
    next(desk.runtime.rglob("notion-ecriture*")).unlink()
    said = native_remote.command(desk.runtime, desk.reference, "depot", order(desk, OPS))
    assert "Aucun code" in said and "/approuver" not in said


def test_each_token_is_open_for_its_own_sending_only(
        desk: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    both(desk)
    _said, code = show(desk)
    held: list[tuple[str, ...]] = []
    plain = remote_tokens.holding

    def holding(runtime: Path, required: tuple[str, ...], optional: tuple[str, ...]) -> Any:
        held.append(required)
        return plain(runtime, required, optional)

    monkeypatch.setattr(remote_tokens, "holding", holding)
    send(desk, code)
    assert held == [("github-ecriture",), ("notion-lecture", "notion-ecriture")]


def test_an_expired_comparison_stays_out(desk: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    both(desk)

    def expired(_value: object) -> None:
        raise notion_write.NotionWriteError("plan expiré")

    monkeypatch.setattr(notion_write, "_require_fresh_plan", expired)
    said, _code = show(desk)
    assert "comparaison trop ancienne" in said and "Envoi 1 sur 1" in said


def test_two_projects_never_mix(opened: Callable[..., Any],
                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cm, "_origin", lambda *_args: cm.PRODUCED)
    one = opened("one")
    both(one)
    two = opened("two")
    two.mission()
    said, _code = show(two)
    assert "notion:" not in said


# --------------------------------------------- a defect of the individual codes (G11-4B-01)

def test_a_second_code_never_erases_what_the_first_one_sent(opened: Callable[..., Any]) -> None:
    desk = opened()
    mission = desk.mission()
    _said, action, old = desk.show(mission, "depot", desk.draft_args(mission))
    _said, action, new = desk.show(mission, "depot", desk.draft_args(mission))
    with pytest.raises(ValueError, match="aperçu plus récent"):
        desk.approve(mission, action, old)  # its branch is no longer the one followed
    assert desk.writes() == 0 and desk.row()["state"] == "PREPAREE"
    _said, action, last = desk.show(mission, "depot", desk.draft_args(mission))
    desk.approve(mission, action, last)
    with pytest.raises(ValueError):
        desk.approve(mission, action, new)
    assert desk.row()["state"] == "TENTEE" and len(desk.forge.pulls) == 1
    assert "ouverte et conforme" in desk.verify()


def test_an_individual_code_and_a_common_one_never_send_twice(desk: Any) -> None:
    mission = both(desk)
    _said, action, alone = desk.show(mission, "depot", desk.draft_args(mission))
    _said, code = show(desk)
    with pytest.raises(ValueError, match="aperçu plus récent"):
        desk.approve(mission, action, alone)
    send(desk, code)
    assert len(desk.forge.pulls) == 1 and desk.row()["state"] == "TENTEE"
