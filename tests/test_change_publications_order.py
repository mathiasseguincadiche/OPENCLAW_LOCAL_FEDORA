"""CA-609-04: a refused or outdated preparation never takes a newer valid one with it."""
from __future__ import annotations

from typing import Any

import pytest
from test_change_missions import OPS
from test_change_publications import BLOCK, LINK, opened  # noqa: F401
from test_change_publications_together import desk, patches, read, send, show  # noqa: F401

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora import chat_approvals


def merged_after(desk: Any) -> str:  # noqa: F811
    """A common code for the page, then our own merge: the context of the line has changed."""
    mission = desk.mission()
    read(desk)
    desk.draft(mission)
    _said, code = show(desk, f"{OPS}:page")
    before = desk.row("notion")["context_sha256"]
    desk.forge.merge(1)
    desk.refresh()
    assert cp.context_sha256(desk.item()) != before
    return code


def alone(desk: Any) -> str:  # noqa: F811
    return str(desk.show(desk.reference, "page", "relire")[2])


def approve_alone(desk: Any, code: str) -> str:  # noqa: F811
    return str(desk.approve(desk.reference, "publication", code))


def sent_once(desk: Any) -> None:  # noqa: F811
    assert desk.row("notion")["state"] == "VERIFIEE" and patches(desk) == 1
    assert desk.forge.blocks[BLOCK] == "Texte corrigé"


def test_an_old_common_code_leaves_the_newer_individual_one_valid(desk: Any) -> None:  # noqa: F811
    old = merged_after(desk)
    new = alone(desk)
    with pytest.raises(ValueError):
        send(desk, old)
    assert patches(desk) == 0 and desk.row("notion")["state"] == "PREPAREE"
    approve_alone(desk, new)
    sent_once(desk)


def test_the_newer_individual_code_first_then_the_old_common_one(desk: Any) -> None:  # noqa: F811
    old = merged_after(desk)
    approve_alone(desk, alone(desk))
    with pytest.raises(ValueError):
        send(desk, old)
    sent_once(desk)


def test_a_text_read_again_over_another_one_keeps_its_own_code(desk: Any) -> None:  # noqa: F811
    """The context did not move: only the text to replace did."""
    desk.mission()
    read(desk)
    _said, old = show(desk, f"{OPS}:page")
    desk.forge.blocks[BLOCK] = "Retouche"
    desk.forge.edited += 1
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
    new = alone(desk)
    with pytest.raises(ValueError):
        send(desk, old)
    assert patches(desk) == 0 and desk.row("notion")["state"] == "PREPAREE"
    approve_alone(desk, new)
    sent_once(desk)


@pytest.mark.parametrize("newest", ["together", "alone"])
@pytest.mark.parametrize("first", ["old", "new"])
def test_only_the_newest_preview_of_a_draft_sends_in_any_order(
        desk: Any, newest: str, first: str) -> None:  # noqa: F811
    mission = desk.mission()
    codes = {}
    for name in ("alone", "together") if newest == "together" else ("together", "alone"):
        if name == "alone":
            _said, _action, codes[name] = desk.show(mission, "depot", desk.draft_args(mission))
        else:
            _said, codes[name] = show(desk, f"{OPS}:depot")
    older = "alone" if newest == "together" else "together"
    where = {"alone": mission, "together": desk.reference}
    order = (older, newest) if first == "old" else (newest, older)
    for name in order:
        if name == newest:
            desk.approve(where[name], "publication", codes[name])
        else:
            with pytest.raises(ValueError):
                desk.approve(where[name], "publication", codes[name])
            assert desk.row()["state"] == ("PREPAREE" if first == "old" else "TENTEE")
    assert len(desk.forge.pulls) == 1 and desk.row()["state"] == "TENTEE"


@pytest.mark.parametrize("first", ["old", "new"])
def test_two_individual_previews_of_one_block(desk: Any, first: str) -> None:  # noqa: F811
    """The same words, read from two conversations: two codes that do not know each other."""
    mission = desk.mission()
    codes = {}
    for holder in (mission, desk.reference):
        desk.do(holder, "page", f"modifier {LINK} pour {desk.line()}\nTexte corrigé")
        codes[holder] = desk.show(holder, "page", "relire")[2]
    for holder in (mission, desk.reference) if first == "old" else (desk.reference, mission):
        if holder == desk.reference:
            approve_alone(desk, codes[holder])
        else:
            with pytest.raises(ValueError):
                desk.approve(holder, "publication", codes[holder])
    sent_once(desk)


def test_two_common_previews_with_other_lists(desk: Any) -> None:  # noqa: F811
    desk.mission()
    read(desk)
    _said, old = show(desk, f"{OPS}:page")
    _said, new = show(desk)
    with pytest.raises(ValueError):
        send(desk, old)
    assert {row["state"] for row in desk.item()["destinations"]} == {"PREPAREE"}
    assert send(desk, new).startswith("2 envoi(s) sur 2")


def test_a_preview_that_gets_no_code_replaces_nothing(
        desk: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    desk.mission()
    read(desk)
    _said, code = show(desk, f"{OPS}:page")
    kept = desk.row("notion")["preparation"]
    monkeypatch.setattr(chat_approvals, "MAX_PENDING", 0)
    with pytest.raises(ValueError, match="trop d'approbations"):
        desk.show(desk.reference, "page", "relire")
    assert desk.row("notion")["preparation"] == kept
    assert send(desk, code).startswith("1 envoi(s) sur 1")


@pytest.mark.parametrize("name", ["preparation", "context_sha256", "base_sha256",
                                  "expected_sha256", "block", "page"])
def test_every_part_of_a_preparation_counts(desk: Any, name: str) -> None:  # noqa: F811
    desk.mission()
    read(desk)
    show(desk, f"{OPS}:page")
    plan = chat_approvals.pending_for(desk.runtime, desk.reference.name)[-1].payload
    assert plan is not None
    one = plan["approved"][0]["plan"]
    row, link = desk.row("notion"), one["links"]["rows"][0]
    assert cp._is_of(row, one, link)
    assert not cp._is_of({**row, name: "0" * 64}, one, link)
    cd.validate_dossier(desk.dossier, project_id=desk.reference.name)
