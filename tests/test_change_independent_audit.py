"""Second independent audit of G11-2: findings CA-604-08, CA-604-09 and CLAUDE-604-xx."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from test_change_analysis import analyse, only_dossier, ref, state, version_rule
from test_change_analysis import project as bare
from test_change_dossier import fixture as dossier_fixture
from test_change_triggers import (
    FIRST,
    REPO,
    ROOT,
    SECOND,
    THIRD,
    fixture,
    mark_complete,
    package,
    refresh,
    write_map,
)

from clawfedora import change_dossier as cd
from clawfedora import project_resume, session_projects
from clawfedora.project_common import read_json, write_json

VERSIONS = {
    FIRST: {"VERSION": "16", "README.md": "16", "docs/ops.md": "Exploitation"},
    SECOND: {"VERSION": "17", "README.md": "16", "docs/ops.md": "Exploitation"},
    THIRD: {"VERSION": "17", "README.md": "16", "docs/ops.md": "Exploitation", "x.txt": "a"},
}
Linked = tuple[Path, Path]


def review(name: str, when: str, document: str, *, strict: bool = False) -> dict[str, Any]:
    return {"id": name, "kind": "review", "when": [when], "review": [document], "strict": strict}


def edit_map(root: Path, change: Any) -> None:
    value = read_json(root / cd.MAP)
    change(value)
    write_json(root / cd.MAP, value)


def add_rule(root: Path, rule: dict[str, Any]) -> None:
    edit_map(root, lambda value: value["checks"].append(rule))


def treat(root: Path, note: str = "Relu") -> str:
    dossier = cd.list_dossiers(root, include_closed=False)[0]
    for item in dossier["items"]:
        if cd.effective_state(item) == "A_EXAMINER":
            cd.decide(root, dossier["id"], item["id"], "VERIFIE", note)
    return str(dossier["id"])


def states(root: Path, identifier: str) -> dict[str, str]:
    return {row["target"]: cd.effective_state(row)
            for row in cd.load_dossier(root, identifier)["items"]}


def last_analysis(root: Path) -> dict[str, Any]:
    return dict(cd._load_state(root)["repositories"][REPO]["last_analysis"])


@pytest.fixture
def treated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, str]:
    """A dossier opened by a real local refresh, every line verified, ready to close."""
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    refresh(runtime, root, SECOND)
    identifier = treat(root)
    assert cd.status(root)["dossiers"][0]["closable"]
    return runtime, root, identifier


def fail_once(monkeypatch: pytest.MonkeyPatch, action: Any) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("panne simulée")

    with monkeypatch.context() as patch:
        patch.setattr(cd.document_impact, "analyse", broken)
        action()


# --- CA-604-08: no closure on rules the analysis has not seen ---------------------------------

MAP_CHANGES: dict[str, Any] = {
    "added": lambda value: value["checks"].append(review("ops", "VERSION", "docs/ops.md")),
    "independent": lambda value: value["checks"].append(review("ops", "OTHER", "docs/ops.md")),
    "removed": lambda value: value["checks"].clear(),
    "modified": lambda value: value["checks"][0]["authority"].update(path="OTHER"),
    "delivery_paths": lambda value: value.update(
        delivery_paths={"deliverables/VERSION": "VERSION"}),
}


@pytest.mark.parametrize("name", [*MAP_CHANGES, "missing"])
def test_ca_604_08_direct_closure_refuses_a_map_changed_since_the_analysis(
    treated: tuple[Path, Path, str], name: str,
) -> None:
    _runtime, root, identifier = treated
    if name == "missing":
        (root / cd.MAP).unlink()
    else:
        edit_map(root, MAP_CHANGES[name])
    before = cd.dossier_path(root, identifier).read_bytes()
    with pytest.raises(cd.ClosureError, match=r"REGLES_MODIFIEES .*carte .*/changement analyser"):
        cd.command(root, f"clore {identifier} Relecture terminée")
    assert cd.dossier_path(root, identifier).read_bytes() == before
    shown = json.loads(cd.command(root, f"cloture {identifier}"))
    assert shown["closable"] is shown["can_close"] is False and shown["closure_possible"] is None
    report = cd.status(root)
    assert report["state"] == "ANALYSE_DUE" and not report["dossiers"][0]["closable"]
    assert cd.mentor_status(root)["dossiers"][0]["closable"] is False
    assert "carte documentaire a changé" in cd.command(root, "etat")


def test_ca_604_08_an_unreadable_map_blocks_without_crashing(
    treated: tuple[Path, Path, str],
) -> None:
    _runtime, root, identifier = treated
    (root / cd.MAP).write_text("{", encoding="utf-8")
    with pytest.raises(cd.ClosureError, match="CARTE_ILLISIBLE"):
        cd.close_dossier(root, identifier, "Relecture terminée")
    assert cd.status(root)["state"] == "ANALYSE_DUE"
    assert "JSON illisible" in cd.render_status(root)


def test_ca_604_08_same_rules_or_a_return_to_them_do_not_block(
    treated: tuple[Path, Path, str],
) -> None:
    _runtime, root, identifier = treated
    original = read_json(root / cd.MAP)
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    with pytest.raises(cd.ClosureError):
        cd.close_dossier(root, identifier, "Trop tôt")
    # Same rules, other formatting: the normalised rules are compared, not the bytes.
    (root / cd.MAP).write_text(json.dumps(original, indent=8), encoding="utf-8")
    assert cd.close_dossier(root, identifier, "Mêmes règles")["closed"]["state"] == "CLOS"


def test_ca_604_08_a_map_edited_during_the_closure_is_seen(
    treated: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    _runtime, root, identifier = treated
    history = cd._history

    def edited(dossier: dict[str, Any], action: str, **details: Any) -> None:
        if action == "clore":
            add_rule(root, review("ops", "VERSION", "docs/ops.md"))
        history(dossier, action, **details)

    monkeypatch.setattr(cd, "_history", edited)
    with pytest.raises(cd.ClosureError, match="REGLES_MODIFIEES"):
        cd.close_dossier(root, identifier, "Fini")
    assert cd.load_dossier(root, identifier)["closed"] is None


def test_ca_604_08_after_a_restore_the_map_is_still_compared(
    treated: tuple[Path, Path, str],
) -> None:
    runtime, root, identifier = treated
    cd.after_restore(runtime)
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    with pytest.raises(cd.ClosureError, match="CONTEXTE_A_RECALCULER"):
        cd.close_dossier(root, identifier, "Fini")
    cd.catch_up(root, ROOT)
    assert states(root, identifier) == {"README.md": "VERIFIE", "docs/ops.md": "A_EXAMINER"}


def test_ca_604_08_a_closed_dossier_stays_a_dated_proof(
    treated: tuple[Path, Path, str],
) -> None:
    _runtime, root, identifier = treated
    cd.close_dossier(root, identifier, "Fini")
    before = cd.dossier_path(root, identifier).read_bytes()
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    assert cd.status(root)["state"] == "ANALYSE_DUE"
    assert cd.status(root)["dossiers"][0]["state"] == "CLOS"
    cd.catch_up(root, ROOT)
    assert cd.dossier_path(root, identifier).read_bytes() == before
    # Closed, but the fixture has an unread image: contract §27 says PARTIEL, not CLOS.
    assert cd.status(root)["state"] == "PARTIEL"


def test_ca_604_08_a_known_commit_never_analysed_blocks_too(
    treated: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, identifier = treated
    # The process stops right after the ledger was written, before anything was prepared.
    with monkeypatch.context() as patch:
        patch.setattr(cd, "refresh_analysis_safely", lambda *_args: {"status": "KILLED"})
        refresh(runtime, root, THIRD)
    with pytest.raises(cd.ClosureError, match="REFERENCE_NON_ANALYSEE"):
        cd.close_dossier(root, identifier, "Fini")
    assert cd.status(root)["state"] == "ANALYSE_DUE"
    cd.catch_up(root, ROOT)
    assert cd.close_dossier(root, identifier, "Fini")["closed"]["state"] == "CLOS"


# --- CA-604-09: one meaning for "this dossier can be closed now" -------------------------------

@pytest.mark.parametrize("case", ["blockers", "treated", "reserve", "closed", "closed-reserve",
                                  "abandoned", "stale", "pending", "error"])
def test_ca_604_09_closable_matrix(treated: tuple[Path, Path, str], case: str) -> None:
    _runtime, root, identifier = treated
    if case in {"blockers", "reserve", "closed-reserve"}:
        add_rule(root, review("ops", "VERSION", "docs/ops.md"))
        cd.analyse_project(root, REPO)
        if case != "blockers":
            cd.decide(root, identifier, "i-02", "NON_VERIFIABLE", "Serveur éteint")
            cd.decide(root, identifier, "i-02", "ACCEPTE_NON_VERIFIE", "Accepté")
    if case == "closed":
        cd.close_dossier(root, identifier, "Fini")
    elif case == "closed-reserve":
        cd.close_dossier(root, identifier, "Fini", with_reserves=True)
    elif case == "abandoned":
        cd.abandon_dossier(root, identifier, "Sans suite")
    elif case == "stale":
        add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    elif case in {"pending", "error"}:
        value = cd._load_state(root)
        row = value["repositories"][REPO]
        if case == "pending":
            row["pending"] = {"kind": "reference", "base": ref("a"), "target": ref("b")}
        else:
            row["last_error"] = {"reason": "panne", "target": ref("b")}
        cd._write(root / cd.STATE, value)
    expected = {"treated": "CLOS", "reserve": "CLOS_AVEC_RESERVES"}.get(case)
    shown = json.loads(cd.command(root, f"cloture {identifier}"))
    assert (shown["closable"], shown["can_close"], shown["closure_possible"]) == (
        expected is not None, expected is not None, expected)
    summary = cd.status(root)["dossiers"][0]
    assert (summary["closable"], summary["closure_possible"]) == (expected is not None, expected)
    direct = cd.closure_status(cd.load_dossier(root, identifier))
    assert direct["closable"] is direct["can_close"]


# --- Extra findings ----------------------------------------------------------------------------

def test_claude_604_01_changes_seen_by_a_failed_analysis_are_not_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    fail_once(monkeypatch, lambda: refresh(runtime, root, SECOND))
    assert cd.status(root)["state"] == "ANALYSE_DUE"
    refresh(runtime, root, THIRD)  # the next commit does not touch VERSION
    dossier = only_dossier(root)
    assert "README.md" in [item["target"] for item in dossier["items"]]
    assert dossier["source"]["base"] == {"commit": FIRST}
    assert dossier["source"]["target"]["commit"] == THIRD


def test_claude_604_01_two_failures_or_a_delivery_keep_the_first_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "two").mkdir()
    (tmp_path / "delivery").mkdir()
    runtime, root, _content = fixture(tmp_path / "two", monkeypatch, VERSIONS)
    fail_once(monkeypatch, lambda: (refresh(runtime, root, SECOND), refresh(runtime, root, THIRD)))
    cd.catch_up(root, ROOT)
    assert "README.md" in [item["target"] for item in only_dossier(root)["items"]]

    runtime, root, _content = fixture(tmp_path / "delivery", monkeypatch, VERSIONS)
    fail_once(monkeypatch, lambda: refresh(runtime, root, SECOND))
    package(root, {"notes.md": "x"})
    cd.prepare_delivery(ROOT, root)
    mark_complete(root)
    cd.process_pending(root, REPO)
    assert {"README.md", "deliverables/notes.md"} <= {
        item["target"] for item in only_dossier(root)["items"]}


def test_claude_604_01_a_failed_delivery_analysis_is_not_replaced_by_a_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    write_map(root, {"deliverables/VERSION": "VERSION"})
    aggregate = package(root, {"VERSION": "17"})
    cd.prepare_delivery(ROOT, root)
    mark_complete(root)

    def both() -> None:
        assert cd.process_pending(root, REPO)["status"] == "ERROR"
        refresh(runtime, root, THIRD)

    fail_once(monkeypatch, both)
    pending = cd._load_state(root)["repositories"][REPO]["pending"]
    assert pending["target"]["delivery"] == aggregate
    cd.catch_up(root, ROOT)
    assert last_analysis(root)["target"]["commit"] == THIRD
    assert len(only_dossier(root)["analyses"]) == 2


def delivered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, str]:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    write_map(root, {"deliverables/VERSION": "VERSION"})
    package(root, {"VERSION": "17"})
    cd.prepare_delivery(ROOT, root)
    mark_complete(root)
    assert cd.process_pending(root, REPO)["status"] == "ANALYSED"
    return runtime, root, treat(root)


@pytest.mark.parametrize("event", ["restore", "independent rule", "reopened project"])
def test_claude_604_02_a_recalculation_keeps_the_delivered_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event: str,
) -> None:
    runtime, root, identifier = delivered(tmp_path, monkeypatch)
    content = last_analysis(root)["target_content_sha256"]
    if event == "restore":
        cd.after_restore(runtime)
    else:
        add_rule(root, review("ops", "NOTHING", "docs/ops.md"))
    if event == "reopened project":
        (root / "deliverables/package_manifest.json").unlink()
        write_json(root / "project.json", read_json(root / "project.json") | {
            "status": "IN_PROGRESS"})
    cd.catch_up(root, ROOT)
    assert last_analysis(root)["target_content_sha256"] == content
    assert set(states(root, identifier).values()) == {"VERIFIE"}
    assert cd.load_dossier(root, identifier)["coverage"]["sources_unavailable"]
    assert cd.close_dossier(root, identifier, "Fini")["closed"]["state"] == "CLOS"


def test_claude_604_03_publishing_the_delivered_content_after_closure_is_not_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, identifier = delivered(tmp_path, monkeypatch)
    cd.close_dossier(root, identifier, "Fini")
    before = cd.dossier_path(root, identifier).read_bytes()
    refreshed = refresh(runtime, root, SECOND)["change_analysis"]
    assert refreshed["status"] == "REFERENCE_COMPLETED"
    assert cd.dossier_path(root, identifier).read_bytes() == before
    report = cd.status(root)
    assert report["errors"] == [] and report["pending"] == [] and report["stale"] == []
    assert last_analysis(root)["target"]["commit"] == SECOND
    assert len(cd.list_dossiers(root)) == 1


def test_claude_604_04_a_new_rule_finds_the_changes_the_dossier_already_holds(
    treated: tuple[Path, Path, str],
) -> None:
    _runtime, root, identifier = treated
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    cd.analyse_project(root, REPO)
    assert states(root, identifier) == {"README.md": "VERIFIE", "docs/ops.md": "A_EXAMINER"}


def test_claude_604_05_a_rule_that_becomes_strict_or_disappears_is_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    refresh(runtime, root, SECOND)
    identifier = only_dossier(root)["id"]

    def item() -> dict[str, Any]:
        return next(row for row in cd.load_dossier(root, identifier)["items"]
                    if row["target"] == "docs/ops.md")

    cd.decide(root, identifier, item()["id"], "NON_VERIFIABLE", "Serveur éteint")
    edit_map(root, lambda value: value["checks"][-1].update(strict=True))
    cd.analyse_project(root, REPO)
    assert cd._strict_item(item()) and cd.effective_state(item()) == "A_EXAMINER"
    cd.decide(root, identifier, item()["id"], "NON_VERIFIABLE", "Serveur éteint")
    with pytest.raises(cd.ChangeError, match="exigence stricte"):
        cd.decide(root, identifier, item()["id"], "ACCEPTE_NON_VERIFIE", "Tant pis")
    edit_map(root, lambda value: value["checks"].pop())
    cd.analyse_project(root, REPO)
    assert not cd._strict_item(item())
    assert "règle retirée de la carte" in cd.command(root, f"detail {identifier} {item()['id']}")


def test_claude_604_06_the_repository_contract_is_part_of_the_context(tmp_path: Path) -> None:
    root = bare(tmp_path)
    contract = ".github/clawfedora-doc-contract.json"

    def files(value: str, when: list[str]) -> dict[str, str]:
        return {"V": value, "docs/ops.md": "z", contract: json.dumps({"schema": 1, "checks": [
            {"id": "ops", "kind": "review", "when": when, "review": ["docs/ops.md"]}]})}

    before, after = state(tmp_path, "a", files("16", ["V"])), state(tmp_path, "b", files("17", ["V"]))
    other = state(tmp_path, "c", files("17", ["V", "W"]))
    analyse(root, tmp_path, "1", before, after)
    identifier = treat(root)
    assert "ops" in only_dossier(root)["items"][0]["observed_context"]["rules"]
    analyse(root, tmp_path, "2", after, other)
    item = only_dossier(root)["items"][0]
    assert states(root, identifier)["docs/ops.md"] == "A_EXAMINER"
    assert item["invalidations"][0]["differences"][0]["field"] == "rules.ops"


@pytest.mark.parametrize(("declared", "expected"), [(True, "VERIFIE"), (False, "A_EXAMINER")])
def test_claude_604_07_only_a_declared_value_replaces_the_file_fingerprint(
    tmp_path: Path, declared: bool, expected: str,
) -> None:
    root = bare(tmp_path)
    rules = [{"id": "app", "kind": "version", "authority": {
        "path": "p.json", "format": "json", "select": ["v"]},
        "declarations": [{"path": "README.md", "format": "text", "select": []}],
        **({"depends_on": "value"} if declared else {})}]

    def files(version: str, other: int, readme: str) -> dict[str, str]:
        return {"p.json": json.dumps({"v": version, "x": other}), "README.md": readme}

    first, second, third, fourth = (state(tmp_path, name, files(*content)) for name, content in {
        "a": ("16", 1, "16"), "b": ("17", 1, "16"), "c": ("17", 1, "17"), "d": ("17", 2, "17"),
    }.items())
    analyse(root, tmp_path, "1", first, second, rules)
    analyse(root, tmp_path, "2", second, third, rules)
    identifier = treat(root)
    analyse(root, tmp_path, "3", third, fourth, rules)
    assert states(root, identifier)["README.md"] == expected


def external(root: Path, tmp_path: Path, label: str, before: Any, after: Any,
             missing: dict[str, str] | None = None) -> dict[str, Any]:
    write_json(root / cd.MAP, {"schema": 1, "checks": [review("ext", "VERSION", "docs/ext.md")]})
    return cd.analyse_states(root, "example/ops", ref(label + "-base"), ref(label + "-target"),
                             before, after, missing=missing)


def test_claude_604_08_a_reserve_lives_until_a_later_dossier_verifies_it(tmp_path: Path) -> None:
    root = bare(tmp_path)
    away = {"docs/ext.md": "exclu de la copie"}
    first, second = state(tmp_path, "a", {"VERSION": "16"}), state(tmp_path, "b", {"VERSION": "17"})
    quiet = state(tmp_path, "c", {"VERSION": "17", "notes.txt": "x"})
    back = state(tmp_path, "d", {"VERSION": "17", "notes.txt": "x", "docs/ext.md": "17"})
    external(root, tmp_path, "1", first, second, away)
    identifier = only_dossier(root)["id"]
    cd.decide(root, identifier, "i-01", "ACCEPTE_NON_VERIFIE", "Page injoignable")
    said = cd.command(root, f"clore {identifier} avec-reserves Fini")
    assert "1 conséquence(s) non vérifiée(s) : i-01" in said
    assert cd.status(root)["reserves"] == [f"{identifier} / i-01"]
    # Nothing moved for this page: the gap is recalled, no empty dossier is opened.
    assert external(root, tmp_path, "2", second, quiet, away)["status"] == "UNCHANGED"
    assert cd.status(root)["state"] == "CLOS_AVEC_RESERVES"
    external(root, tmp_path, "3", quiet, back)
    later = treat(root)
    cd.close_dossier(root, later, "Page relue")
    report = cd.status(root)
    assert later != identifier and report["reserves"] == [] and report["state"] == "CLOS"


def test_claude_604_09_a_wanted_difference_does_not_open_unrelated_dossiers(
    tmp_path: Path,
) -> None:
    root = bare(tmp_path)
    rules = version_rule()
    first = state(tmp_path, "a", {"VERSION": "16", "README.md": "16"})
    second = state(tmp_path, "b", {"VERSION": "17", "README.md": "16"})
    third = state(tmp_path, "c", {"VERSION": "17", "README.md": "16", "t.txt": "1"})
    fourth = state(tmp_path, "d", {"VERSION": "18", "README.md": "16", "t.txt": "1"})
    analyse(root, tmp_path, "1", first, second, rules)
    identifier = only_dossier(root)["id"]
    cd.decide(root, identifier, "i-01", "DIFFERENCE_VOULUE", "Voulu")
    cd.close_dossier(root, identifier, "Fini")
    assert analyse(root, tmp_path, "2", second, third, rules)["status"] == "UNCHANGED"
    assert analyse(root, tmp_path, "3", third, fourth, rules)["status"] == "ANALYSED"
    assert len(cd.list_dossiers(root)) == 2


def test_claude_604_10_a_project_without_repository_is_not_due_forever(tmp_path: Path) -> None:
    root = bare(tmp_path)
    mark_complete(root)
    package(root, {"a.md": "x"})
    prepared = cd.prepare_delivery_safely(ROOT, root)
    text = cd.delivery_text(prepared, cd.process_delivery_safely(ROOT, root))
    cd.catch_up_safely(root, ROOT)
    assert "pas d'analyse documentaire" in text
    assert cd.status(root)["state"] == "INCONNU" and not (root / cd.STATE).exists()


def test_claude_604_11_a_french_reason_is_kept_as_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    refresh(runtime, root, SECOND)
    identifier = only_dossier(root)["id"]
    note = "Relu aujourd'hui, l'API n'a pas changé"
    cd.command(root, f"decider {identifier} i-01 vérifié {note}")
    decision = only_dossier(root)["items"][0]["decision"]
    assert (decision["state"], decision["note"]) == ("VERIFIE", note)
    with pytest.raises(cd.ChangeError, match="guillemet double"):
        cd.command(root, f'decider {identifier} i-01 VERIFIE "sans fin')
    with pytest.raises(cd.ChangeError, match="états : ACCEPTE_NON_VERIFIE, A_ACTUALISER"):
        cd.command(root, f"decider {identifier} i-01 FAIT oui")


def test_claude_604_12_technical_paths_can_be_exported_but_not_personal_ones(
    tmp_path: Path,
) -> None:
    root = bare(tmp_path / "a")
    value = dossier_fixture(root)
    value["items"][0]["reasons"][0]["value"] = "/var/lib/postgresql/17"
    cd.save_dossier(root, value)
    cd.decide(root, value["id"], "i-01", "SANS_OBJET", "/etc/fstab n'est pas concerné")
    assert cd.export_project(root, tmp_path / "ok.json")["dossiers"] == 1
    cd.decide(root, value["id"], "i-02", "SANS_OBJET", "voir /home/quelquun/notes")
    with pytest.raises(cd.SchemaError, match=r"machine .*champ note"):
        cd.export_project(root, tmp_path / "no.json")
    with pytest.raises(cd.ChangeError, match="chemin complet"):
        cd.command(root, "exporter export.json")


def test_claude_604_13_a_missing_document_is_never_verified(tmp_path: Path) -> None:
    root = bare(tmp_path)
    rules = version_rule()
    first = state(tmp_path, "a", {"VERSION": "16", "README.md": "16"})
    second = state(tmp_path, "b", {"VERSION": "17", "README.md": "16"})
    gone = state(tmp_path, "c", {"VERSION": "17"})
    analyse(root, tmp_path, "1", first, second, rules)
    identifier = treat(root)
    analyse(root, tmp_path, "2", second, gone, rules)
    assert states(root, identifier)["README.md"] == "A_EXAMINER"
    with pytest.raises(cd.ChangeError, match="VERIFIE est impossible"):
        cd.decide(root, identifier, "i-01", "VERIFIE", "Relu")
    cd.decide(root, identifier, "i-01", "SANS_OBJET", "Document supprimé volontairement")


def test_claude_604_13_a_source_said_unreadable_stays_so_until_something_moves(
    tmp_path: Path,
) -> None:
    root = bare(tmp_path)
    rules = version_rule()
    first = state(tmp_path, "a", {"VERSION": "16", "README.md": "16"})
    second = state(tmp_path, "b", {"VERSION": "17", "README.md": "16"})
    other = state(tmp_path, "c", {"VERSION": "17", "README.md": "16", "t.txt": "1"})
    analyse(root, tmp_path, "1", first, second, rules)
    identifier = only_dossier(root)["id"]
    cd.decide(root, identifier, "i-01", "NON_VERIFIABLE", "Serveur éteint")
    analyse(root, tmp_path, "2", second, other, rules)
    assert states(root, identifier)["README.md"] == "NON_VERIFIABLE"


def test_claude_604_14_one_bad_state_does_not_block_the_whole_restore(
    treated: tuple[Path, Path, str],
) -> None:
    runtime, root, identifier = treated
    healthy = runtime / "projects/healthy"
    (healthy / "context").mkdir(parents=True)
    write_json(healthy / "project.json", {"project_id": "healthy"})
    cd._write(healthy / cd.STATE, cd._empty_state(healthy))
    value = read_json(root / cd.STATE)
    write_json(root / cd.STATE, value | {"schema": 9})
    before = (root / cd.STATE).read_bytes()
    assert cd.after_restore(runtime) == 1
    assert (root / cd.STATE).read_bytes() == before
    with pytest.raises(cd.SchemaError, match="plus récent"):
        cd.close_dossier(root, identifier, "Fini")
    value["repositories"][REPO]["remote"] = "abîmé"
    write_json(root / cd.STATE, value)
    assert cd.after_restore(runtime) == 1
    with pytest.raises(cd.ClosureError, match="ANALYSE_PROJET_EN_ERREUR"):
        cd.close_dossier(root, identifier, "Fini")


def test_claude_604_15_an_unreadable_dossier_does_not_hide_the_project(
    treated: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, identifier = treated
    cd.dossier_path(root, identifier).write_text("{", encoding="utf-8")
    monkeypatch.setattr(session_projects, "bind", lambda *_args: (root, {"title": "Essai"}))
    text = session_projects.command(runtime, ROOT, {"op": "projet", "args": root.name})
    assert "Conversation rattachée" in text and "Dossier de changement illisible" in text


def test_claude_604_16_open_dossiers_and_lines_come_first(tmp_path: Path) -> None:
    root = bare(tmp_path)
    for number in range(1, 9):
        value = dossier_fixture(root, f"chg-2027-0{number}-essai")
        cd.save_dossier(root, value)
        if number < 8:
            cd.abandon_dossier(root, value["id"], "Sans suite")
    cd.decide(root, "chg-2027-08-essai", "i-01", "VERIFIE", "Relu")
    mentor = cd.mentor_status(root)
    assert mentor["dossiers"][0]["id"] == "chg-2027-08-essai"
    assert mentor["dossiers"][0]["items"][0]["id"] == "i-02"
    shown = cd.render_status(root)
    assert "2 dossier(s) clos plus ancien(s)" in shown
    assert "restantes : 1" in shown and "`/changement detail chg-2027-08-essai i-02`" in shown


def test_claude_604_17_a_reversed_meaning_is_not_a_typing_error(tmp_path: Path) -> None:
    pairs = {"activé": "désactivé", "visible": "invisible", "possible": "impossible"}
    for number, (old, new) in enumerate(pairs.items()):
        before = state(tmp_path, f"a{number}", {"d.md": f"Le pare-feu est {old}."})
        after = state(tmp_path, f"b{number}", {"d.md": f"Le pare-feu est {new}."})
        assert not cd._minor_change(before, after)
    before = state(tmp_path, "c", {"d.md": "Le serveur est demarré."})
    assert cd._minor_change(before, state(tmp_path, "d", {"d.md": "Le serveur est démarré."}))


def test_claude_604_18_a_page_citing_many_files_does_not_block_the_analysis(
    tmp_path: Path,
) -> None:
    root = bare(tmp_path)
    page = " ".join(f"`f/n{number}.txt`" for number in range(130))
    before = {"README.md": page} | {f"f/n{number}.txt": "a" for number in range(130)}
    after = {"README.md": page} | {f"f/n{number}.txt": "b" for number in range(130)}
    analyse(root, tmp_path, "1", state(tmp_path, "a", before), state(tmp_path, "b", after))
    dossier = only_dossier(root)
    assert len(dossier["items"][0]["reasons"]) == 130
    detail = cd.command(root, f"detail {dossier['id']} i-01")
    assert "et 120 autre(s) motif(s)" in detail
    motives = cd.command(root, f"motifs {dossier['id']} i-01")
    assert len(json.dumps(motives)) < 32_000 and "Affichage coupé" in motives


def test_claude_604_19_commands_without_any_dossier_explain_themselves(tmp_path: Path) -> None:
    root = bare(tmp_path)
    for args in ("detail chg-x i-01", "clore chg-x fini", "abandonner chg-x non"):
        with pytest.raises(cd.ChangeError, match="aucun dossier de changement"):
            cd.command(root, args)


def test_claude_604_20_level_rises_freely_and_falls_with_a_reason(tmp_path: Path) -> None:
    root = bare(tmp_path)
    value = dossier_fixture(root)
    cd.save_dossier(root, value)
    assert "audit indépendant" in cd.command(root, f"niveau {value['id']} structurant")
    assert "ne le produit pas encore (lot G11-3)" in cd.render_status(root)
    with pytest.raises(cd.ChangeError, match="exige une raison"):
        cd.command(root, f"niveau {value['id']} normal")
    with pytest.raises(cd.ChangeError, match="ne peut pas être mineur"):
        cd.command(root, f"niveau {value['id']} mineur Petit")
    cd.command(root, f"niveau {value['id']} normal Simple valeur, sans architecture")
    saved = cd.load_dossier(root, value["id"])
    assert saved["level"] == "normal" and saved["history"][-1]["previous"] == "structurant"


def test_claude_604_21_named_lines_can_share_one_reason_but_never_blindly(
    tmp_path: Path,
) -> None:
    root = bare(tmp_path)
    value = dossier_fixture(root)
    for item in value["items"]:
        item["reasons"][0]["kind"] = "COMPUTED"
    third = copy.deepcopy(value["items"][1])
    third.update(id="i-03", target="docs/declared.md")
    third["reasons"][0]["kind"] = "DECLARED"
    value["items"].append(third)
    cd.save_dossier(root, value)
    before = cd.dossier_path(root, value["id"]).read_bytes()
    for args, reason in (("i-01,i-03 SANS_OBJET Rien", "séparément : i-03"),
                         ("i-01,i-02 VERIFIE", "exigent une raison"),
                         ("i-01,i-01 SANS_OBJET Rien", "différentes"),
                         ("i-01,i-02 ACCEPTE_NON_VERIFIE Rien", "transition interdite")):
        with pytest.raises(cd.ChangeError, match=reason):
            cd.command(root, f"decider {value['id']} {args}")
        assert cd.dossier_path(root, value["id"]).read_bytes() == before
    cd.command(root, f"decider {value['id']} i-01,i-02 SANS_OBJET Indices sans rapport")
    assert [cd.effective_state(row) for row in cd.load_dossier(root, value["id"])["items"]] == [
        "SANS_OBJET", "SANS_OBJET", "A_EXAMINER"]
    cd.command(root, f"niveau {value['id']} structurant")
    with pytest.raises(cd.ChangeError, match="ligne par ligne"):
        cd.command(root, f"decider {value['id']} i-01,i-02 SANS_OBJET Encore")


def test_claude_604_22_a_report_needs_a_future_date(tmp_path: Path) -> None:
    root = bare(tmp_path)
    value = dossier_fixture(root)
    cd.save_dossier(root, value)
    with pytest.raises(cd.ChangeError, match="future"):
        cd.command(root, f"decider {value['id']} i-01 REPORTE --until 2020-01-01 Plus tard")


def test_claude_604_23_a_delivered_file_without_place_keeps_its_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = fixture(tmp_path, monkeypatch, VERSIONS)
    package(root, {"notes.md": "x"})
    cd.prepare_delivery(ROOT, root)
    mark_complete(root)
    cd.process_pending(root, REPO)
    identifier = only_dossier(root)["id"]
    cd.decide(root, identifier, "i-01", "ACCEPTE_NON_VERIFIE", "Note interne")
    refresh(runtime, root, SECOND)
    assert states(root, identifier)["deliverables/notes.md"] == "ACCEPTE_NON_VERIFIE"


def test_claude_604_24_state_after_an_analysis_without_consequence_is_not_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    quiet = {FIRST: {"a.txt": "1"}, SECOND: {"a.txt": "2"}}
    runtime, root, _content = fixture(tmp_path, monkeypatch, quiet)
    (root / cd.MAP).unlink()
    assert cd.status(root)["state"] == "INCONNU"
    refresh(runtime, root, SECOND)
    assert cd.status(root)["state"] == "CLOS" and cd.list_dossiers(root) == []
    assert "n'a repéré aucune conséquence" in cd.render_status(root)


def test_scenario_74_detail_answers_six_questions_in_plain_words(
    treated: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Objective part only: whether it is clear is for a person to say."""
    runtime, root, identifier = treated
    content = VERSIONS[THIRD] | {"VERSION": "18"}
    monkeypatch.setitem(VERSIONS, THIRD, content)
    refresh(runtime, root, THIRD)
    detail = cd.command(root, f"detail {identifier} i-01")
    for number, label in enumerate(("Changement analysé : de commit aaaaaaaaaaaa", "Pourquoi :",
                                    "Preuves : ", "Décision enregistrée : VERIFIE",
                                    "Limites : ", "Vérification : relire"), 1):
        assert f"{number}. {label}" in detail
    assert "postgres-version : 17 → 18" in detail
    assert "{" not in detail and '"' not in detail


def test_resume_shows_counts_and_a_due_analysis_in_words(
    treated: tuple[Path, Path, str],
) -> None:
    runtime, root, _identifier = treated
    add_rule(root, review("ops", "VERSION", "docs/ops.md"))
    text = project_resume.render(project_resume.overview(runtime, root))
    assert "VERIFIE=1" in text and "État calculé localement : ANALYSE_DUE" in text
    assert "Analyse documentaire à reprendre : 1 élément(s)" in text
