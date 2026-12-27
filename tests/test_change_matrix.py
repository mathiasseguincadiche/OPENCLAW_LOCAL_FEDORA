from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from test_change_analysis import analyse, only_dossier, project, ref, state, version_rule
from test_change_dossier import fixture as dossier_fixture

from clawfedora import change_dossier as cd

REPOSITORY = "example/ops"


def test_s20_restart_is_read_only_and_s22_abandon_keeps_history(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "16"})
    after = state(tmp_path, "after", {"VERSION": "17", "README.md": "16"})
    analyse(root, tmp_path, "change", before, after, version_rule())
    dossier = only_dossier(root)
    path = cd.dossier_path(root, dossier["id"])
    content = path.read_bytes()
    assert cd.load_dossier(root, dossier["id"]) == dossier
    assert path.read_bytes() == content
    abandoned = cd.abandon_dossier(root, dossier["id"], "Annulation humaine motivée")
    assert abandoned["closed"]["state"] == "ABANDONNE"
    assert abandoned["closed"]["propositions_kept"] is True
    assert abandoned["history"][-1]["action"] == "abandonner"
    with pytest.raises(cd.ChangeError, match="lecture seule"):
        cd.decide(root, dossier["id"], "i-01", "VERIFIE", "Tentative")


def test_s27_project_without_map_uses_observed_links_and_shows_coverage(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "Voir `VERSION`."})
    after = state(tmp_path, "after", {"VERSION": "17", "README.md": "Voir `VERSION`."})
    result = analyse(root, tmp_path, "without-map", before, after)
    assert result["status"] == "ANALYSED"
    dossier = only_dossier(root)
    assert dossier["coverage"]["contract"]["state"] == "ABSENT"
    assert dossier["coverage"]["git_history"] == "ABSENT"
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    assert any(reason["kind"] == "OBSERVED" for reason in item["reasons"])


def test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "DIFFERENCE_VOULUE", "16 et 17 acceptés")
    independent = state(tmp_path, "independent", {
        "VERSION": "17", "README.md": "16", "tests/test_new.py": "pass",
    })
    analyse(root, tmp_path, "independent", changed, independent, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert cd.effective_state(item) == "DIFFERENCE_VOULUE"
    later = state(tmp_path, "later", {"VERSION": "18", "README.md": "16"})
    analyse(root, tmp_path, "later", independent, later, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert cd.effective_state(item) == "A_EXAMINER"
    assert item["decision"]["state"] == "DIFFERENCE_VOULUE"
    assert any(reason["kind"] == "CONTRADICTION" for reason in item["reasons"])


def test_s38_status_shows_next_action_and_last_known_remote_date(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = dossier_fixture(root)
    cd.save_dossier(root, value)
    cd.decide(root, value["id"], "i-01", "REPORTE", "Attendre le responsable", until="2999-01-01")
    state_value = cd._load_state(root)
    row = cd._repo_state(state_value, REPOSITORY)
    row["remote"]["github"] = {
        "at": "2026-01-02T03:04:05Z", "commit": "a" * 40, "state": "LOCAL_SNAPSHOT_KNOWN",
    }
    cd._write(root / cd.STATE, state_value)
    text = cd.render_status(root)
    assert "Prochaine action : examiner docs/exploitation.md" in text
    assert "2026-01-02T03:04:05Z" in text
    assert "Notion : non contrôlé" in text
    assert "REPORTE" in text


def test_s50_document_change_alone_reopens_verification(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu pour 17")
    modified = state(tmp_path, "modified", {"VERSION": "17", "README.md": "18"})
    analyse(root, tmp_path, "modified", corrected, modified, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert cd.effective_state(item) == "A_EXAMINER"
    assert any(row["field"] == "document"
               for row in item["invalidations"][0]["differences"])
    assert item["decision"]["context"]["sources"]["postgres-version"] == "17"


def test_s51_source_and_document_together_keep_one_contradiction_first(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "16"})
    after = state(tmp_path, "after", {"VERSION": "17", "README.md": "18"})
    analyse(root, tmp_path, "together", before, after, version_rule())
    rows = [row for row in only_dossier(root)["items"] if row["target"] == "README.md"]
    assert len(rows) == 1
    assert rows[0]["reasons"][0]["kind"] == "CONTRADICTION"
    assert len(rows[0]["reasons"]) >= 2


def test_s52_ten_independent_decisions_survive_an_unrelated_commit(tmp_path: Path) -> None:
    root = project(tmp_path)
    documents = {f"docs/document-{number:02d}.md": "Voir `VERSION`." for number in range(10)}
    initial = state(tmp_path, "initial", {"VERSION": "16", **documents})
    changed = state(tmp_path, "changed", {"VERSION": "17", **documents})
    analyse(root, tmp_path, "change", initial, changed)
    dossier = only_dossier(root)
    assert len(dossier["items"]) == 10
    for item in dossier["items"]:
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu individuellement")
    independent = state(tmp_path, "independent", {
        "VERSION": "17", **documents, "tests/test_new.py": "pass",
    })
    analyse(root, tmp_path, "independent", changed, independent)
    dossier = only_dossier(root)
    assert len(dossier["items"]) == 10
    assert all(cd.effective_state(item) == "VERIFIE" for item in dossier["items"])
    assert all(item["invalidations"] == [] for item in dossier["items"])


def test_s53_two_declared_rules_are_invalidated_independently(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule() + [{
        "id": "other-version", "kind": "version",
        "authority": {"path": "OTHER", "format": "text", "select": []},
        "declarations": [{"path": "docs/other.md", "format": "text", "select": []}],
    }]
    initial = state(tmp_path, "initial", {
        "VERSION": "16", "OTHER": "16", "README.md": "16", "docs/other.md": "16",
    })
    changed = state(tmp_path, "changed", {
        "VERSION": "17", "OTHER": "17", "README.md": "16", "docs/other.md": "16",
    })
    corrected = state(tmp_path, "corrected", {
        "VERSION": "17", "OTHER": "17", "README.md": "17", "docs/other.md": "17",
    })
    analyse(root, tmp_path, "change", initial, changed, rules)
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    for item in dossier["items"]:
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu pour les deux valeurs 17")
    later = state(tmp_path, "later", {
        "VERSION": "18", "OTHER": "17", "README.md": "17", "docs/other.md": "17",
    })
    analyse(root, tmp_path, "later", corrected, later, rules)
    dossier = only_dossier(root)
    readme = next(item for item in dossier["items"] if item["target"] == "README.md")
    other = next(item for item in dossier["items"] if item["target"] == "docs/other.md")
    assert cd.effective_state(readme) == "A_EXAMINER"
    assert cd.effective_state(other) == "VERIFIE" and other["invalidations"] == []


def test_s53_value_context_ignores_file_hash(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    rules[0]["depends_on"] = "value"
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Valeur 17 relue")
    same_value = state(tmp_path, "same-value", {
        "VERSION": "17\n", "README.md": "17", "unrelated.txt": "nouveau",
    })
    analyse(root, tmp_path, "same-value", corrected, same_value, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert cd.effective_state(item) == "VERIFIE"
    assert item["invalidations"] == []


def test_s54_rule_digest_change_reopens_only_its_line(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule() + [{
        "id": "other-review", "kind": "review", "when": ["OTHER"],
        "review": ["docs/other.md"], "contains": None, "strict": False,
    }]
    initial = state(tmp_path, "initial", {
        "VERSION": "16", "OTHER": "16", "README.md": "16", "docs/other.md": "old",
    })
    changed = state(tmp_path, "changed", {
        "VERSION": "17", "OTHER": "17", "README.md": "16", "docs/other.md": "old",
    })
    corrected = state(tmp_path, "corrected", {
        "VERSION": "17", "OTHER": "17", "README.md": "17", "docs/other.md": "new",
    })
    analyse(root, tmp_path, "change", initial, changed, rules)
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    for row in dossier["items"]:
        cd.decide(root, dossier["id"], row["id"], "VERIFIE", "Relu")
    changed_rule = copy.deepcopy(rules)
    changed_rule[0]["authority"]["path"] = "OTHER"
    later = state(tmp_path, "later", {
        "VERSION": "17", "OTHER": "17", "README.md": "17", "docs/other.md": "new",
        "unrelated": "change",
    })
    analyse(root, tmp_path, "rule", corrected, later, changed_rule)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    other = next(row for row in dossier["items"] if row["target"] == "docs/other.md")
    assert cd.effective_state(item) == "A_EXAMINER"
    assert any(row["field"] == "rules.postgres-version"
               for row in item["invalidations"][0]["differences"])
    assert cd.effective_state(other) == "VERIFIE" and other["invalidations"] == []


def test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    rules = [{
        "id": "external-review", "kind": "review", "when": ["VERSION"],
        "review": ["docs/external.md"], "contains": None, "strict": False,
    }]
    before = state(tmp_path, "before", {"VERSION": "16"})
    unavailable = state(tmp_path, "unavailable", {"VERSION": "17"})
    analyse(root, tmp_path, "unavailable", before, unavailable, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "docs/external.md")
    assert cd.effective_state(item) == "NON_VERIFIABLE"
    with pytest.raises(cd.ChangeError, match="redevenue lisible"):
        cd.decide(root, dossier["id"], item["id"], "A_EXAMINER", "Tentative")
    cd.decide(root, dossier["id"], item["id"], "ACCEPTE_NON_VERIFIE", "Accord humain motivé")
    assert cd.load_dossier(root, dossier["id"])["items"][0]["availability"] == "NON_VERIFIABLE"
    returned = state(tmp_path, "returned", {
        "VERSION": "18", "docs/external.md": "Source enfin lisible",
    })
    analyse(root, tmp_path, "returned", unavailable, returned, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert cd.effective_state(item) == "A_EXAMINER"
    assert item["decision"]["state"] == "ACCEPTE_NON_VERIFIE"
    assert any(row["field"] == "availability"
               for row in item["invalidations"][0]["differences"])


def test_s57_new_reference_after_closure_preserves_closed_bytes_and_carries_context(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    closed = only_dossier(root)
    for item in closed["items"]:
        cd.decide(root, closed["id"], item["id"], "VERIFIE", "Relu pour 17")
    cd.close_dossier(root, closed["id"], "Clôture prouvée")
    closed_path = cd.dossier_path(root, closed["id"])
    closed_bytes = closed_path.read_bytes()
    later = state(tmp_path, "later", {"VERSION": "18", "README.md": "17"})
    result = cd.analyse_states(
        root, REPOSITORY, closed["source"]["target"], ref("later-target"), corrected, later,
        rules=rules, opened_by="actualisation",
    )
    assert result["status"] == "ANALYSED" and result["dossier_id"] != closed["id"]
    assert closed_path.read_bytes() == closed_bytes
    opened = cd.load_dossier(root, result["dossier_id"])
    assert opened["source"]["base"] == closed["source"]["target"]
    item = next(row for row in opened["items"] if row["target"] == "README.md")
    assert cd.effective_state(item) == "A_EXAMINER"
    assert item["carried_from"]["dossier"] == closed["id"]


def test_s60_dependency_removed_and_added_are_explained(tmp_path: Path) -> None:
    root = project(tmp_path)
    initial = state(tmp_path, "initial", {
        "VERSION": "16", "docs/a.md": "Voir `VERSION`", "docs/b.md": "Sans lien",
    })
    first = state(tmp_path, "first", {
        "VERSION": "17", "docs/a.md": "Voir `VERSION`", "docs/b.md": "Sans lien",
    })
    analyse(root, tmp_path, "first", initial, first)
    dossier = only_dossier(root)
    removed = next(row for row in dossier["items"] if row["target"] == "docs/a.md")
    cd.decide(root, dossier["id"], removed["id"], "VERIFIE", "Lien relu")
    second = state(tmp_path, "second", {
        "VERSION": "18", "docs/a.md": "Lien retiré", "docs/b.md": "Voir `VERSION`",
    })
    analyse(root, tmp_path, "second", first, second)
    dossier = only_dossier(root)
    removed = next(row for row in dossier["items"] if row["id"] == removed["id"])
    added = next(row for row in dossier["items"] if row["target"] == "docs/b.md")
    assert cd.effective_state(removed) == "A_EXAMINER"
    assert removed["invalidations"]
    assert added["decision"] is None and added["reasons"]


def test_s74_command_paginates_and_explains_without_a_model(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = dossier_fixture(root)
    template = value["items"][0]
    value["items"] = []
    for number in range(1, 26):
        item = copy.deepcopy(template)
        item["id"] = f"i-{number:02d}"
        item["target"] = f"docs/document-{number:02d}.md"
        value["items"].append(item)
    cd.save_dossier(root, value)
    page = cd.command(root, "liste 2")
    assert "Page 2 · 25 conséquence(s) au total" in page
    assert "docs/document-25.md" in page and "docs/document-01.md" not in page
    detail = cd.command(root, f"detail {value['id']} i-25")
    for label in ("Document :", "État :", "Pourquoi :", "Preuves :", "Limites :", "Vérification :"):
        assert label in detail
    assert "OBSERVED" not in cd.command(root, f"motifs {value['id']} i-25")
    assert "DECLARED" in cd.command(root, f"motifs {value['id']} i-25")
    assert "docs/image.png" in cd.command(root, f"non-lus {value['id']}")
    assert json.loads(cd.command(root, f"cloture {value['id']}"))["can_close"] is False


def test_destination_change_is_isolated_and_blocks_closure(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = dossier_fixture(root)
    item = value["items"][0]
    item["decision"] = {
        "state": "PROPOSE", "at": "2027-01-01T00:00:00Z", "by": "operator",
        "note": "Proposition importée", "context": copy.deepcopy(item["observed_context"]),
    }
    item["destinations"] = [
        {"to": "github:docs/exploitation.md", "state": "VERIFIEE", "proposal_sha256": "a" * 64},
        {"to": "notion:exploitation", "state": "VERIFIEE", "proposal_sha256": "b" * 64},
    ]
    cd._reconcile_destinations(value, item, {item["target"]: [
        {"to": "github:docs/exploitation.md", "state": "VERIFIEE", "proposal_sha256": "a" * 64},
        {"to": "notion:exploitation", "state": "VERIFIEE", "proposal_sha256": "c" * 64},
    ]}, "analysis-destination")
    github, notion = item["destinations"]
    assert github["state"] == "VERIFIEE" and github.get("invalidations") is None
    assert notion["state"] == "NON_VERIFIEE"
    assert notion["previous_proposal_sha256"] == "b" * 64
    assert cd.effective_state(item) == "A_EXAMINER"
    closure = cd.closure_status(value)
    assert closure["state"] == "PUBLIE_EN_PARTIE" and not closure["can_close"]


def test_exceptional_closure_never_hides_a_report_but_can_record_a_reserve(
    tmp_path: Path,
) -> None:
    reported = project(tmp_path / "reported")
    value = dossier_fixture(reported)
    cd.save_dossier(reported, value)
    cd.decide(reported, value["id"], "i-01", "REPORTE", "Plus tard", until="2999-01-01")
    cd.decide(reported, value["id"], "i-02", "VERIFIE", "Relu")
    with pytest.raises(cd.ClosureError, match="exception refusée"):
        cd.close_dossier(reported, value["id"], "Exception", proof="context/preuve.json",
                         with_reserves=True, exception_authorized=True)

    reserved = project(tmp_path / "reserved")
    value = dossier_fixture(reserved)
    cd.save_dossier(reserved, value)
    cd.decide(reserved, value["id"], "i-01", "NON_VERIFIABLE", "Source absente")
    cd.decide(reserved, value["id"], "i-02", "VERIFIE", "Relu")
    from test_change_counter_audit import write_audit_proof
    value = cd.load_dossier(reserved, value["id"])
    proof = write_audit_proof(reserved, value)
    closed = cd.close_dossier(reserved, value["id"], "Accord exceptionnel motivé",
                              proof=proof.relative_to(reserved).as_posix(), with_reserves=True,
                              exception_authorized=True)
    assert closed["closed"]["state"] == "CLOS_AVEC_RESERVES"
    assert closed["closed"]["reserves"] == ["i-01"]
    assert cd.closure_status(closed)["reserves"] == ["i-01"]
