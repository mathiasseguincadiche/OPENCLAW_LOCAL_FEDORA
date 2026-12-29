"""G11-5A-03: our own merge changes the document, and the value it declares. Nothing else moved."""
from __future__ import annotations

from collections.abc import Callable

from test_change_independent_audit import edit_map
from test_change_missions import OPS, approved, ask, choose, finish, repository, state
from test_change_publications import BLOCK, LINK, Desk, desk, opened  # noqa: F401

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp


def proven(one: Desk) -> bool:
    rows = [one.row(kind) for kind in ("github", "notion")]
    return state(one.reference, OPS) == "VERIFIE" and all(
        row["state"] == "VERIFIEE" for row in rows)


def test_after_both_sides_changed_the_new_texts_stay_proven_once_merged(
        desk: Desk) -> None:  # noqa: F811
    desk.mission()
    desk.edit("Premier texte 17")
    head = desk.forge.commit({"VERSION": "18", OPS: "Relancer la 17 chaque lundi, ma phrase.\n"})
    desk.forge.blocks[BLOCK] = "Ma note 17"
    desk.forge.edited += 1
    desk.refresh()
    desk.verify("page")
    assert state(desk.reference, OPS) == "A_EXAMINER"
    cd.command(desk.reference, f"trancher {desk.line()} reference Passer en 18")
    _said, code = ask(desk.reference, f"mission {desk.line()}")
    mission = approved(desk.runtime, desk.reference, code)
    finish(desk.runtime, mission, lambda text: text.replace("17", "18"))
    desk.do(desk.reference, "page", f"modifier {LINK} pour {desk.line()}\nMa note 18")
    desk.do(desk.reference, "page", "relire")
    desk.draft(mission, head)
    desk.forge.merge(1)
    desk.refresh()
    assert proven(desk)


def declared(opened: Callable[..., Desk]) -> Desk:  # noqa: F811
    """A document that writes the version, followed by a rule."""
    one = opened(first=repository("16", **{OPS: "16"}),
                 second=repository("17", **{OPS: "16"}))
    edit_map(one.reference, lambda value: value["checks"].append({
        "id": "la-version", "kind": "version",
        "authority": {"path": "VERSION", "format": "text", "select": []},
        "declarations": [{"path": OPS, "format": "text", "select": []}]}))
    cd.command(one.reference, "analyser")
    return one


def test_a_document_that_declares_the_version_is_proven_once_merged(
        opened: Callable[..., Desk]) -> None:  # noqa: F811
    one = declared(opened)
    context = one.item()["observed_context"]["sources"]
    assert (context["la-version"], context["la-version:document"]) == ("17", "16"), context
    mission = one.mission()
    one.edit()
    one.draft(mission)
    one.forge.merge(1)
    one.refresh()
    assert proven(one)


def test_a_merged_document_that_still_declares_another_version_is_examined(
        opened: Callable[..., Desk]) -> None:  # noqa: F811
    one = declared(opened)
    _said, code = ask(one.reference, f"mission {one.dossier['id']} {choose(one.reference, OPS)}")
    mission = approved(one.runtime, one.reference, code)
    finish(one.runtime, mission, lambda _text: "15")
    one.draft(mission)
    one.forge.merge(1)
    one.refresh()
    assert state(one.reference, OPS) == "A_EXAMINER"


def test_ca_5a_03_two_values_that_nobody_could_read_do_not_agree() -> None:
    unread = {"rules": {"r": "x"}, "sources": {"r": "NOT_CHECKED:A", "r:document": "NOT_CHECKED:A"}}
    read = {"rules": {"r": "x"}, "sources": {"r": "17", "r:document": "17"}}
    item = {"target": "docs/a.md"}
    assert "sources.r:document" not in cp._own_fields(item, unread)
    assert "sources.r:document" in cp._own_fields(item, read)
