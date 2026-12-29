"""CA-610-04: after a restore or an import, each destination read again is known, no other one."""
from __future__ import annotations

import json
from typing import Any

import pytest
from test_change_missions import OPS, README, REPO
from test_change_publications import BLOCK, OTHER, PAGE, desk, opened  # noqa: F401

from clawfedora import change_dossier as cd
from clawfedora import change_publications as cp
from clawfedora import project_resume

SECOND = f"https://www.notion.so/espace/Page-synth-{PAGE}?pvs=4#{OTHER}"
FIRST_PLACE, SECOND_PLACE = cp.notion_place(PAGE, BLOCK), cp.notion_place(PAGE, OTHER)
FILE = cp.github_place(REPO, OPS)


def mentor(one: Any) -> dict[str, Any]:
    return cd.mentor_status(one.reference)


def screens(one: Any) -> list[str]:
    """What a person reads with ``/changement`` and with ``/reprise``."""
    return [cd.render_status(one.reference),
            project_resume.render(project_resume.overview(one.runtime, one.reference))]


def published(one: Any) -> Any:
    """A merged file and its page, and the page of another line: three places, all proven."""
    mission = one.mission()
    one.draft(mission)
    one.forge.merge(1)
    one.edit()
    one.mission(README)
    one.do(one.reference, "page", f"modifier {SECOND} pour {one.line(README)}\nAutre corrigé")
    one.do(one.reference, "page", "relire")
    one.verify()
    assert mentor(one)["destination_freshness"] == "READ", mentor(one)["destinations_unread"]
    return one


@pytest.fixture
def restored(desk: Any) -> Any:  # noqa: F811
    one = published(desk)
    cd._mark_restored(one.reference)
    return one


def test_nothing_read_since_the_restore_says_so_everywhere(restored: Any) -> None:
    seen = mentor(restored)
    assert seen["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert seen["destinations_read"] == {}
    assert seen["destinations_unread"] == sorted([FILE, FIRST_PLACE, SECOND_PLACE])
    assert seen["repositories"][REPO]["notion"] == "NOT_CHECKED_AFTER_RESTORE"
    for said in screens(restored):
        assert "NOT_CHECKED_AFTER_RESTORE ; 3 pas encore relue(s)" in said
    said = screens(restored)[0]
    assert "Notion : non contrôlé" in said and "pas encore reconfirmée" in said


def test_one_reading_brings_back_one_destination_only(restored: Any) -> None:
    restored.verify("page")
    seen = mentor(restored)
    assert seen["destination_freshness"] == "PARTLY_READ_AFTER_RESTORE"
    assert set(seen["destinations_read"]) == {"notion"}
    assert seen["destinations_unread"] == sorted([FILE, SECOND_PLACE])
    day = restored.row("notion")["observed_at"]
    assert seen["repositories"][REPO]["notion"] == {"last_read": day, "unread": 1}
    for said in screens(restored):
        assert f"dernière relecture depuis la restauration, Notion le {day[:16]} UTC" in said
        assert "2 pas encore relue(s) depuis la restauration" in said and SECOND_PLACE in said
        assert "GitHub le" not in said.split("dernière relecture", 1)[1].split(";")[0]
    assert "1 autre(s) pas encore relu(s)" in screens(restored)[0]
    # The line itself is not declared conform by the reading of one side.
    assert cp.published(restored.item(), REPO)


def test_all_read_again_then_a_failed_reading_is_unknown_again(restored: Any) -> None:
    restored.verify("page")
    restored.verify("page", README)
    restored.verify()
    seen = mentor(restored)
    assert (seen["destination_freshness"], seen["destinations_unread"]) == (
        "READ_AFTER_RESTORE", [])
    assert set(seen["destinations_read"]) == {"github", "notion"}
    assert not any("pas encore relue" in said for said in screens(restored))
    restored.forge.fail = {"GET *"}
    with pytest.raises(ValueError):
        restored.verify("page")
    assert mentor(restored)["destinations_unread"] == [FIRST_PLACE]
    cd._mark_restored(restored.reference)  # restored once more: nothing is known again
    assert mentor(restored)["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"


def test_a_reading_that_finds_another_text_is_read_and_not_conform(restored: Any) -> None:
    restored.forge.blocks[BLOCK] = "Retouche"
    restored.forge.edited += 1
    restored.verify("page")
    assert FIRST_PLACE not in mentor(restored)["destinations_unread"]
    assert restored.row("notion")["state"] != "VERIFIEE"
    assert mentor(restored)["fully_verified"] is False


def closed(one: Any) -> str:
    one.refresh()
    cd.command(one.reference, "analyser")  # after a restore, the context comes first
    dossier = one.dossier
    for item in dossier["items"]:
        if cd.effective_state(item) != "VERIFIE":
            cd.command(one.reference, f"decider {dossier['id']} {item['id']} SANS_OBJET Essai")
    cd.command(one.reference, f"clore {dossier['id']} Fini")
    assert one.dossier["closed"], cd.render_status(one.reference)
    return str(dossier["id"])


@pytest.mark.parametrize("known", [True, False])
def test_what_a_closed_dossier_had_read_before_the_restore_is_not_a_reading_since(
        desk: Any, known: bool) -> None:  # noqa: F811
    mission = desk.mission()
    desk.edit()
    desk.draft(mission)
    desk.forge.merge(1)
    closed(desk)
    assert mentor(desk)["destination_freshness"] == "READ"
    cd._mark_restored(desk.reference)
    if not known:  # restored by an earlier version, which kept no such list
        state = cd._load_state(desk.reference)
        del state["closed_before"]
        cd._write(desk.reference / cd.STATE, state)
    seen = mentor(desk)
    assert seen["destination_freshness"] == "NOT_CHECKED_AFTER_RESTORE"
    assert seen["destinations_unread"] == sorted([FILE, FIRST_PLACE])


def test_a_dossier_closed_after_the_restore_keeps_its_readings(desk: Any) -> None:  # noqa: F811
    mission = desk.mission()
    desk.edit()
    desk.draft(mission)
    desk.forge.merge(1)
    cd._mark_restored(desk.reference)
    desk.verify("page")
    desk.verify()
    closed(desk)
    assert mentor(desk)["destination_freshness"] == "READ_AFTER_RESTORE"


def test_an_import_knows_nothing_until_it_reads(desk: Any, tmp_path: Any) -> None:  # noqa: F811
    published(desk)
    exported = tmp_path / "export.json"
    cd.export_project(desk.reference, exported)
    for name in (cd.MAP, cd.STATE):
        (desk.reference / name).unlink(missing_ok=True)
    for path in (desk.reference / cd.CHANGES).glob("chg-*.json"):
        path.unlink()
    cd.import_project(desk.reference, exported)
    seen = mentor(desk)
    assert seen["destination_freshness"] == "NOT_CHECKED_AFTER_IMPORT"
    assert seen["repositories"][REPO]["notion"] == "NOT_CHECKED_AFTER_IMPORT"
    assert len(seen["destinations_unread"]) == 3
    desk.verify("page")
    seen = mentor(desk)
    assert seen["destination_freshness"] == "PARTLY_READ_AFTER_IMPORT"
    assert len(seen["destinations_unread"]) == 2 and json.dumps(seen)
    assert "depuis l'import" in screens(desk)[0]
