"""CA-606-04: a file joined with ``avec`` stays a source of the text once it is published."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import test_change_publications as publications
from test_change_missions import (
    ADR,
    OPS,
    README,
    REPO,
    approved,
    ask,
    choose,
    create,
    decision,
    finish,
    ident,
    repository,
    state,
)

from clawfedora import change_dossier as cd
from clawfedora import source_connectors
from clawfedora.project_common import read_json, write_json

Desk = publications.Desk
opened = publications.opened
NET, DNS = "config/reseau.yaml", "config/dns.yaml"
FILES = {NET: "reseau: 10.0.0.0/24\n", DNS: "dns: 10.0.0.53\n"}
MOVED = {NET: "reseau: 192.168.9.0/24\n"}


@pytest.fixture
def desk(opened: Callable[..., Any]) -> Any:
    return opened(first=repository("16", **FILES), second=repository("17", **FILES))


def joined_mission(desk: Any, *targets: str, extra: str = NET) -> Path:
    # The joined file is no clue of the engine: only the person named it.
    assert not any(reason["source"] in FILES for item in desk.dossier["items"]
                   for reason in item["reasons"])
    mission = create(desk.runtime, desk.reference, *(targets or (OPS,)), more=f" avec {extra}")
    finish(desk.runtime, mission)
    return mission


def publish(desk: Any, mission: Path, target: str = OPS) -> None:
    head = desk.forge.refs["main"]
    desk.draft(mission, head, target)
    desk.forge.merge(len(desk.forge.pulls))
    desk.verify(target=target)
    desk.refresh()


def published(desk: Any) -> Path:
    mission = joined_mission(desk)
    assert state(desk.reference, OPS) == "PROPOSE"
    publish(desk, mission)
    assert (state(desk.reference, OPS), desk.row()["state"]) == ("VERIFIE", "VERIFIEE")
    return mission


def blocked(desk: Any, target: str = OPS) -> bool:
    return any(row.get("item") == ident(desk.reference, target)
               for row in cd._project_closure(desk.reference, desk.dossier)["blockers"])


def finish_dossier(desk: Any) -> None:
    dossier = desk.dossier
    for item in dossier["items"]:
        if cd.effective_state(item) == "A_EXAMINER":
            cd.decide(desk.reference, dossier["id"], item["id"], "SANS_OBJET", "Non concerné")
    cd.close_dossier(desk.reference, dossier["id"], "Terminé")


def last(desk: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = cd.list_dossiers(desk.reference, include_closed=False)
    return rows[0]


def test_a_the_joined_source_still_counts_once_the_line_is_verified(desk: Any) -> None:
    published(desk)
    text = desk.forge.commits[desk.forge.refs["main"]][OPS]
    before = desk.row()
    assert not blocked(desk) and NET in cd.command(desk.reference, f"detail {desk.line()}")
    desk.forge.commit(MOVED)
    desk.refresh()
    item, row = desk.item(), desk.row()
    assert state(desk.reference, OPS) == "A_EXAMINER" and blocked(desk)
    assert [diff["field"] for diff in item["invalidations"][0]["differences"]] == [
        f"sources.{NET}"]
    # The past publication stays proven; it only says nothing about the sources of today.
    assert row["state"] == "OBSOLETE" and row["remote"] == before["remote"]
    assert row["proof"] == before["proof"] and row["verified_at"] == before["verified_at"]
    assert item["decision"]["state"] == "VERIFIE"
    assert desk.forge.commits[desk.forge.refs["main"]][OPS] == text
    with pytest.raises(cd.ChangeError):
        cd.close_dossier(desk.reference, desk.dossier["id"], "Trop tôt")


def test_a_person_settles_it_once_and_nothing_loops(desk: Any) -> None:
    published(desk)
    desk.forge.commit(MOVED)
    desk.refresh()
    writes = desk.writes()
    desk.verify()
    cd.command(desk.reference, f"destination {desk.line()} 1 conforme Le texte reste juste")
    cd.decide(desk.reference, *desk.line().split(), "VERIFIE", "Relu avec le nouveau réseau")
    for name in ("un.md", "deux.md"):
        desk.forge.commit({name: "Sans rapport.\n"})
        desk.refresh()
        assert (state(desk.reference, OPS), desk.row()["state"]) == ("VERIFIE", "VERIFIEE")
    assert desk.writes() == writes and not blocked(desk)
    desk.forge.commit({NET: "reseau: 172.16.0.0/16\n"})
    desk.refresh()
    assert state(desk.reference, OPS) == "A_EXAMINER"  # still followed after that decision


def test_b_after_a_final_closure_a_new_dossier_recalls_the_line(desk: Any) -> None:
    published(desk)
    finish_dossier(desk)
    closed = cd.dossier_path(desk.reference, desk.dossier["id"])
    kept = closed.read_bytes()
    desk.forge.commit({"libre.md": "Sans rapport.\n"})
    desk.refresh()
    assert not cd.list_dossiers(desk.reference, include_closed=False)
    desk.forge.commit(MOVED)
    desk.refresh()
    item = last(desk)["items"]
    assert [row["target"] for row in item] == [OPS] and cd.effective_state(item[0]) == "A_EXAMINER"
    assert item[0]["destinations"][0]["state"] == "OBSOLETE"
    assert closed.read_bytes() == kept


def test_b_a_line_reopened_for_another_reason_keeps_its_joined_sources(desk: Any) -> None:
    published(desk)
    finish_dossier(desk)
    desk.forge.commit({"VERSION": "18"})
    desk.refresh()
    line = next(row for row in last(desk)["items"] if row["target"] == OPS)
    cd.decide(desk.reference, last(desk)["id"], line["id"], "VERIFIE", "Relu")
    desk.forge.commit(MOVED)
    desk.refresh()
    line = next(row for row in last(desk)["items"] if row["target"] == OPS)
    assert cd.effective_state(line) == "A_EXAMINER"


def test_c_github_and_notion_become_old_together(desk: Any) -> None:
    mission = joined_mission(desk)
    desk.edit()
    publish(desk, mission)
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("VERIFIEE", "VERIFIEE")
    assert state(desk.reference, OPS) == "VERIFIE"
    desk.forge.commit(MOVED)
    desk.refresh()
    assert (desk.row()["state"], desk.row("notion")["state"]) == ("OBSOLETE", "OBSOLETE")
    assert "version précédente" in desk.verify("page")


@pytest.mark.parametrize("kind", ["supprimee", "deplacee", "illisible"])
def test_d_e_f_a_lost_or_moved_source_is_said_then_followed(
        desk: Any, kind: str) -> None:
    published(desk)
    if kind == "illisible":  # too large for the import, which names it
        desk.forge.commit({NET: "x" * (source_connectors.MAX_FILE_BYTES + 1)})
    else:
        tree = desk.forge.commits[desk.forge.refs["main"]]
        content = tree[NET]
        desk.forge.commit({NET: None, **({"net/plan.yaml": content} if kind == "deplacee" else {})})
    desk.refresh()
    assert state(desk.reference, OPS) == "A_EXAMINER"
    said = cd.command(desk.reference, f"detail {desk.line()}")
    assert {"supprimee": "absent", "deplacee": "déplacé vers net/plan.yaml",
            "illisible": "plus de"}[kind] in said
    cd.decide(desk.reference, *desk.line().split(), "VERIFIE", "Relu")
    place = "net/plan.yaml" if kind == "deplacee" else NET
    desk.forge.commit({place: "reseau: 172.16.0.0/16\n"})
    desk.refresh()  # followed at its new place, or found again
    assert state(desk.reference, OPS) == "A_EXAMINER"


def test_g_an_independent_change_reopens_nothing(desk: Any) -> None:
    published(desk)
    desk.forge.commit({DNS: "dns: 10.0.0.54\n", "hors-sujet.md": "Autre.\n"})
    desk.refresh()
    assert (state(desk.reference, OPS), desk.row()["state"]) == ("VERIFIE", "VERIFIEE")
    assert not desk.item()["invalidations"]


def test_h_each_line_follows_only_its_own_joined_sources(desk: Any) -> None:
    published(desk)
    publish(desk, joined_mission(desk, README, extra=DNS), README)
    assert state(desk.reference, OPS) == state(desk.reference, README) == "VERIFIE"
    desk.forge.commit({DNS: "dns: 10.0.0.54\n"})
    desk.refresh()
    assert (state(desk.reference, OPS), state(desk.reference, README)) == ("VERIFIE", "A_EXAMINER")
    assert state(desk.reference, ADR) == "A_EXAMINER" and not desk.item(ADR)["decision"]


def test_two_documents_of_one_mission_do_not_make_each_other_old(desk: Any) -> None:
    """README is joined, and written by the same mission: its new text was audited with OPS."""
    mission = joined_mission(desk, OPS, README, extra=f"{README},{NET}")
    publish(desk, mission)
    assert state(desk.reference, OPS) == "VERIFIE" and state(desk.reference, README) == "PROPOSE"
    publish(desk, mission, README)
    assert state(desk.reference, OPS) == state(desk.reference, README) == "VERIFIE"
    assert desk.row()["state"] == desk.row(target=README)["state"] == "VERIFIEE"
    desk.forge.commit({README: "# Autre texte\n"})
    desk.refresh()
    assert state(desk.reference, OPS) == state(desk.reference, README) == "A_EXAMINER"


def test_the_order_of_two_publications_of_one_mission_changes_nothing(desk: Any) -> None:
    mission = joined_mission(desk, OPS, README, extra=README)
    publish(desk, mission, README)  # the joined one first: OPS is still only proposed
    assert (state(desk.reference, README), state(desk.reference, OPS)) == ("VERIFIE", "PROPOSE")
    publish(desk, mission)
    assert state(desk.reference, OPS) == "VERIFIE" and desk.row()["state"] == "VERIFIEE"


def test_i_a_restored_dossier_still_knows_its_joined_sources(desk: Any) -> None:
    published(desk)
    path = cd.dossier_path(desk.reference, desk.dossier["id"])
    saved = path.read_bytes()
    path.write_bytes(saved)
    assert cd.after_restore(desk.runtime) >= 1
    desk.forge.commit(MOVED)
    desk.refresh()
    cd.command(desk.reference, "reprendre")
    assert state(desk.reference, OPS) == "A_EXAMINER"
    assert NET in cd.command(desk.reference, f"detail {desk.line()}")
    desk.verify()
    assert desk.row()["state"] == "OBSOLETE"


def test_j_two_projects_with_the_same_joined_path_never_mix(opened: Callable[..., Any]) -> None:
    worlds = {"first": repository("16", **FILES), "second": repository("17", **FILES)}
    one = opened("one", **worlds)
    published(one)
    kept = cd.dossier_path(one.reference, one.dossier["id"]).read_bytes()
    two = opened("two", **worlds)  # the synthetic services now answer for this one
    published(two)
    two.forge.commit(MOVED)
    two.refresh()
    assert (state(one.reference, OPS), state(two.reference, OPS)) == ("VERIFIE", "A_EXAMINER")
    assert cd.dossier_path(one.reference, one.dossier["id"]).read_bytes() == kept


def test_an_uncertain_publication_is_not_verified_for_the_old_source(desk: Any) -> None:
    mission = joined_mission(desk)
    desk.forge.lose = {f"POST /repos/{REPO}/pulls"}
    with pytest.raises(ValueError, match="contrôlez GitHub"):
        desk.draft(mission)
    desk.forge.lose = set()
    assert desk.row()["state"] == "INCERTAINE"
    writes = desk.writes()
    desk.forge.commit(MOVED)
    desk.refresh()
    assert state(desk.reference, OPS) == "A_EXAMINER"
    desk.forge.merge(1)
    assert "version précédente" in desk.verify()
    assert desk.row()["state"] == "OBSOLETE" and desk.writes() == writes


def test_a_person_detaches_a_file_that_no_longer_serves(desk: Any) -> None:
    published(desk)
    with pytest.raises(cd.ChangeError, match="n'est pas une source jointe"):
        cd.command(desk.reference, f"detacher {desk.line()} {DNS} raison")
    cd.command(desk.reference, f"detacher {desk.line()} {NET} Le texte ne cite plus le réseau")
    assert desk.dossier["history"][-1]["action"] == "detacher"
    desk.forge.commit(MOVED)
    desk.refresh()
    assert (state(desk.reference, OPS), desk.row()["state"]) == ("VERIFIE", "VERIFIEE")


def test_a_new_text_replaces_the_sources_and_the_preview_says_so(desk: Any) -> None:
    published(desk)
    desk.forge.commit({**MOVED, "VERSION": "18"})
    desk.refresh()
    said, code = ask(desk.reference, f"mission {desk.dossier['id']} "
                     f"{choose(desk.reference, OPS)} avec {DNS}")
    assert "non jointes cette fois" in said and NET in said and code
    mission = approved(desk.runtime, desk.reference, code)
    finish(desk.runtime, mission, lambda text: text + "Vérifier le DNS.\n")
    assert set(desk.item()["observed_context"]["joined"]) == {DNS}
    # Refused before any sending: the text in place keeps the sources it was written from.
    cd.decide(desk.reference, *desk.line().split(), "A_EXAMINER", "Refusé")
    assert set(desk.item()["observed_context"]["joined"]) == {NET}
    assert mission.is_dir()


def test_a_dossier_that_hides_or_breaks_its_joined_sources_is_refused(desk: Any) -> None:
    published(desk)
    path = cd.dossier_path(desk.reference, desk.dossier["id"])
    value = read_json(path)
    item = next(row for row in value["items"] if row["target"] == OPS)
    assert decision(desk.reference, OPS)["context"]["joined"] == item["observed_context"]["joined"]
    item["decision"]["context"]["joined"] = {"../secret": None}
    write_json(path, value)
    with pytest.raises(cd.ChangeError):
        cd.load_dossier(desk.reference, value["id"])
