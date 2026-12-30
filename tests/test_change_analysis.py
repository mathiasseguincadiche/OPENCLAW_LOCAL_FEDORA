from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier import fixture as dossier_fixture

from clawfedora import change_dossier as cd
from clawfedora.document_states import FolderState
from clawfedora.project_common import write_json


def ref(value: str) -> dict[str, str]:
    return {"commit": hashlib.sha1(value.encode()).hexdigest()}


def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "context").mkdir(parents=True)
    write_json(root / "project.json", {"project_id": root.name, "created_at": "2027-01-01T00:00:00Z"})
    return root


def state(tmp_path: Path, name: str, files: dict[str, str]) -> FolderState:
    root = tmp_path / name
    root.mkdir()
    for path, content in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return FolderState(root)


def version_rule() -> list[dict[str, Any]]:
    return [{
        "id": "postgres-version",
        "kind": "version",
        "authority": {"path": "VERSION", "format": "text", "select": []},
        "declarations": [{"path": "README.md", "format": "text", "select": []}],
    }]


def analyse(root: Path, tmp_path: Path, label: str, before: FolderState, after: FolderState,
            rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    # Rules live in the project's map, as in real use: a closure compares it with the analysis.
    if rules is not None:
        write_json(root / cd.MAP, {"schema": 1, "checks": [
            {key: value for key, value in rule.items() if value is not None} for rule in rules]})
    return cd.analyse_states(
        root, "example/ops", ref(label + "-base"), ref(label + "-target"), before, after,
        opened_by="demande", title="PostgreSQL",
    )


def only_dossier(root: Path) -> dict[str, Any]:
    rows = cd.list_dossiers(root)
    assert len(rows) == 1
    return rows[0]


def test_engine_results_coverage_and_strict_duplicate(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "16"})
    after = state(tmp_path, "after", {
        "VERSION": "17", "README.md": "16", "docs/image.png": "not really an image",
    })
    result = analyse(root, tmp_path, "one", before, after, version_rule())
    assert result["status"] == "ANALYSED"
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    assert item["reasons"][0]["kind"] == "CONTRADICTION"
    assert item["observed_context"]["sources"]["postgres-version"] == "17"
    assert dossier["coverage"]["analysis_complete"] is True
    path = cd.dossier_path(root, dossier["id"])
    before_duplicate = path.read_bytes()
    duplicate = analyse(root, tmp_path, "one", before, after, version_rule())
    assert duplicate["status"] == "DUPLICATE"
    assert path.read_bytes() == before_duplicate


def test_postgresql_17_to_18_reopens_only_the_dependent_decision(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {
        "VERSION": "16", "README.md": "16", "other.txt": "old",
        "docs/independent.md": "other.txt",
    })
    changed = state(tmp_path, "changed", {
        "VERSION": "17", "README.md": "16", "other.txt": "new", "docs/independent.md": "other.txt",
    })
    analyse(root, tmp_path, "change", initial, changed, rules)
    dossier = only_dossier(root)
    assert any(item["target"] == "docs/independent.md" for item in dossier["items"])
    corrected = state(tmp_path, "corrected", {
        "VERSION": "17", "README.md": "17", "other.txt": "new", "docs/independent.md": "other.txt",
    })
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    for item in dossier["items"]:
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu pour PostgreSQL 17")
    later = state(tmp_path, "later", {
        "VERSION": "18", "README.md": "17", "other.txt": "new", "docs/independent.md": "other.txt",
        "unrelated.txt": "independent commit",
    })
    analyse(root, tmp_path, "later", corrected, later, rules)
    dossier = only_dossier(root)
    readme = next(item for item in dossier["items"] if item["target"] == "README.md")
    independent = next(item for item in dossier["items"] if item["target"] == "docs/independent.md")
    assert cd.effective_state(readme) == "A_EXAMINER"
    assert readme["decision"]["context"]["sources"]["postgres-version"] == "17"
    differences = readme["invalidations"][0]["differences"]
    assert any(row["field"] == "sources.postgres-version" and row["after"] == "18"
               for row in differences)
    assert cd.effective_state(independent) == "VERIFIE"
    assert independent["invalidations"] == []
    assert dossier["history"][-1]["action"] == "analyser"


def test_return_from_17_to_16_compares_with_the_last_decision(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17"})
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Version 17 vérifiée")
    returned = state(tmp_path, "returned", {"VERSION": "16", "README.md": "17"})
    analyse(root, tmp_path, "returned", corrected, returned, rules)
    item = next(row for row in only_dossier(root)["items"] if row["target"] == "README.md")
    assert cd.effective_state(item) == "A_EXAMINER"
    change = next(row for row in item["invalidations"][0]["differences"]
                  if row["field"] == "sources.postgres-version")
    assert change["before"] == "17" and change["after"] == "16"
    assert item["decision"]["state"] == "VERIFIE"


def test_entirely_independent_change_preserves_all_decisions(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17"})
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu")
    independent = state(tmp_path, "independent", {
        "VERSION": "17", "README.md": "17", "tests/test_new.py": "pass",
    })
    analyse(root, tmp_path, "independent", corrected, independent, rules)
    item = next(row for row in only_dossier(root)["items"] if row["target"] == "README.md")
    assert cd.effective_state(item) == "VERIFIE"
    assert item["invalidations"] == []


def test_interruption_after_dossier_write_is_recovered_without_duplicate(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "16"})
    after = state(tmp_path, "after", {"VERSION": "17", "README.md": "16"})
    original = cd._write
    failed = False

    def interrupt(path: Path, value: dict[str, Any], *, mode: int = 0o600) -> None:
        nonlocal failed
        if path == root / cd.STATE and not failed:
            failed = True
            raise OSError("arrêt simulé après le dossier")
        original(path, value, mode=mode)

    monkeypatch.setattr(cd, "_write", interrupt)
    with pytest.raises(OSError, match="arrêt simulé"):
        analyse(root, tmp_path, "change", before, after, version_rule())
    monkeypatch.setattr(cd, "_write", original)
    dossier = only_dossier(root)
    assert len(dossier["analyses"]) == 1
    result = analyse(root, tmp_path, "change", before, after, version_rule())
    assert result["status"] == "DUPLICATE_RECOVERED"
    recovered = only_dossier(root)
    assert len(recovered["analyses"]) == 1
    assert len(recovered["items"]) == len(dossier["items"])
    assert cd._load_state(root)["repositories"]["example/ops"]["last_analysis"]["analysis_id"]


def test_interruption_before_dossier_write_leaves_no_false_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"VERSION": "16", "README.md": "16"})
    after = state(tmp_path, "after", {"VERSION": "17", "README.md": "16"})
    original = cd._write

    def full(path: Path, value: dict[str, Any], *, mode: int = 0o600) -> None:
        if path.parent == root / cd.CHANGES and path.suffix == ".json":
            raise OSError("disque plein simulé")
        original(path, value, mode=mode)

    monkeypatch.setattr(cd, "_write", full)
    with pytest.raises(OSError, match="disque plein"):
        analyse(root, tmp_path, "change", before, after, version_rule())
    assert cd.list_dossiers(root) == []
    assert cd._load_state(root)["repositories"].get("example/ops", {}).get("last_analysis") is None
    monkeypatch.setattr(cd, "_write", original)
    assert analyse(root, tmp_path, "change", before, after, version_rule())["status"] == "ANALYSED"
    assert len(cd.list_dossiers(root)) == 1


def test_minor_typo_closes_automatically_but_value_change_does_not(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"README.md": "Please recieve the guide."})
    after = state(tmp_path, "after", {"README.md": "Please receive the guide."})
    result = analyse(root, tmp_path, "typo", before, after)
    assert result["status"] == "ANALYSED"
    dossier = only_dossier(root)
    assert dossier["level"] == "mineur" and dossier["closed"]["state"] == "CLOS"
    assert dossier["items"] == []

    other = project(tmp_path / "other")
    before_value = state(tmp_path, "before-value", {"README.md": "PostgreSQL 16"})
    after_value = state(tmp_path, "after-value", {"README.md": "PostgreSQL 17"})
    result = analyse(other, tmp_path, "value", before_value, after_value)
    assert result["status"] == "UNCHANGED"
    assert cd.list_dossiers(other) == []
    assert not cd._minor_change(before_value, after_value)


def test_unread_target_is_non_verifiable_and_blocks_normal_closure(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = [{
        "id": "image-review", "kind": "review", "when": ["VERSION"],
        "review": ["docs/image.png"], "contains": None, "strict": False,
    }]
    before = state(tmp_path, "before", {"VERSION": "16", "docs/image.png": "old"})
    after = state(tmp_path, "after", {"VERSION": "17", "docs/image.png": "new"})
    analyse(root, tmp_path, "image", before, after, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "docs/image.png")
    assert cd.effective_state(item) == "NON_VERIFIABLE"
    assert not cd.closure_status(dossier)["can_close"]
    assert any(row["path"] == "docs/image.png" for row in dossier["coverage"]["not_read"])


def test_read_error_is_named_and_blocks_closure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = project(tmp_path)
    rules = [{
        "id": "secret-review", "kind": "review", "when": ["VERSION"],
        "review": ["docs/secret.md"], "contains": None, "strict": False,
    }]
    before = state(tmp_path, "before", {"VERSION": "16", "docs/secret.md": "16"})
    after = state(tmp_path, "after", {"VERSION": "17", "docs/secret.md": "17"})
    original = after.read

    def denied(path: str, limit: int) -> bytes | None:
        return None if path == "docs/secret.md" else original(path, limit)

    monkeypatch.setattr(after, "read", denied)
    analyse(root, tmp_path, "read-error", before, after, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "docs/secret.md")
    assert cd.effective_state(item) == "NON_VERIFIABLE"
    assert any(row["path"] == "docs/secret.md" and row["state"] == "READ_ERROR"
               for row in dossier["coverage"]["not_read"])
    assert not cd.closure_status(dossier)["can_close"]


def test_certain_move_preserves_decision_and_updates_target(tmp_path: Path) -> None:
    root = project(tmp_path)
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "VERSION 16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "VERSION 16"})
    analyse(root, tmp_path, "change", initial, changed)
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "VERSION 17\n"})
    analyse(root, tmp_path, "corrected", changed, corrected)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu")
    moved = state(tmp_path, "moved", {"VERSION": "17", "docs/README.md": "VERSION 17\n"})
    analyse(root, tmp_path, "moved", corrected, moved)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert item["target"] == "docs/README.md"
    assert cd.effective_state(item) == "VERIFIE"
    assert item["invalidations"] == []


def test_move_that_breaks_a_declared_target_reopens_the_decision(tmp_path: Path) -> None:
    root = project(tmp_path)
    rules = version_rule()
    initial = state(tmp_path, "initial", {"VERSION": "16", "README.md": "16"})
    changed = state(tmp_path, "changed", {"VERSION": "17", "README.md": "16"})
    analyse(root, tmp_path, "change", initial, changed, rules)
    corrected = state(tmp_path, "corrected", {"VERSION": "17", "README.md": "17\n"})
    analyse(root, tmp_path, "corrected", changed, corrected, rules)
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relu")
    moved = state(tmp_path, "moved", {"VERSION": "17", "docs/README.md": "17\n"})
    analyse(root, tmp_path, "moved", corrected, moved, rules)
    item = next(row for row in only_dossier(root)["items"] if row["id"] == item["id"])
    assert item["target"] == "docs/README.md"
    assert cd.effective_state(item) == "A_EXAMINER"
    assert any(row["field"] == "sources.postgres-version:document"
               for row in item["invalidations"][0]["differences"])


def test_delivery_without_known_location_is_visible_not_guessed(tmp_path: Path) -> None:
    root = project(tmp_path)
    before = state(tmp_path, "before", {"README.md": "16"})
    after = state(tmp_path, "after", {"README.md": "16"})
    result = cd.analyse_states(
        root, "example/ops", ref("base"), {"delivery": "a" * 64}, before, after,
        unlocated=[{"path": "deliverables/unknown.md", "sha256": "b" * 64}],
        document_hashes={"deliverables/unknown.md": "b" * 64},
    )
    assert result["status"] == "ANALYSED"
    dossier = only_dossier(root)
    item = next(row for row in dossier["items"] if row["target"] == "deliverables/unknown.md")
    assert cd.effective_state(item) == "NON_VERIFIABLE"
    assert dossier["coverage"]["unlocated_deliveries"][0]["path"] == "deliverables/unknown.md"
    assert (root / item["observed_context"]["scope"]["target"]).exists() is False
    snapshot = root / dossier["source"]["target"]["snapshot"]
    assert snapshot.is_dir()
    assert "workspace" not in json.dumps(dossier)


def test_latest_closed_decision_uses_closure_date_not_filename(tmp_path: Path) -> None:
    root = project(tmp_path)
    after = state(tmp_path, "after", {
        "compose.yaml": "postgres: 17",
        "docs/exploitation.md": "Exploitation",
        "docs/installation.md": "Installation",
    })
    older = dossier_fixture(root, "chg-2027-01-02-z")
    newer = dossier_fixture(root, "chg-2027-01-01-a")
    item = newer["items"][0]
    current_context = cd._build_context(item["target"], item["reasons"], after, [], {})
    for dossier, closed_at, context in (
        (older, "2027-01-02T00:00:00Z", {"document": "ancien"}),
        (newer, "2027-01-03T00:00:00Z", current_context),
    ):
        decision = dossier["items"][0]
        decision["decision"] = {
            "state": "VERIFIE", "at": closed_at, "by": "operator",
            "note": "Relu", "context": context,
        }
        dossier["closed"] = {"state": "CLOS", "at": closed_at, "by": "operator", "note": "Clos"}
        cd.save_dossier(root, dossier)
    assert cd._carried_items(root, "example/ops", after, [], {}, "analysis") == []


@pytest.mark.parametrize(("nombre", "ajoutees"), [(198, 1), (200, 0)])
def test_a_page_near_by_subject_never_refuses_a_full_dossier(tmp_path: Path, nombre: int,
                                                             ajoutees: int) -> None:
    root = project(tmp_path)
    pages = [f"docs/p{i:03}.md" for i in range(nombre)]
    files = {"app/first.py": "x = 1\n", "docs/seule.md": "# Tarifs\n\nRéduction et promotion.\n",
             **{path: "# Guide\n\nTexte.\n" for path in pages}}
    rules = [{"id": f"r{i}", "kind": "review", "when": ["app/first.py"],
              "review": pages[i:i + 20], "strict": True} for i in range(0, nombre, 20)]
    before = state(tmp_path, "before", files)
    after = state(tmp_path, "after", {**files, "app/first.py": "x = 2\n",
                                      "app/zone.py": "def apply(coupon):\n    return coupon\n"})
    assert analyse(root, tmp_path, "one", before, after, rules)["status"] == "ANALYSED"
    dossier = only_dossier(root)
    targets = {item["target"] for item in dossier["items"]}
    assert set(pages) <= targets and len(targets) == nombre + ajoutees
    said = [x for x in dossier["coverage"]["limitations"] if "sujet proche non ajoutée" in x]
    assert len(said) == 1 - ajoutees


def test_more_than_200_established_consequences_stay_refused(tmp_path: Path) -> None:
    root = project(tmp_path)
    pages = [f"docs/p{i:03}.md" for i in range(201)]
    files = {"app/first.py": "x = 1\n", **{path: "# Guide\n\nTexte.\n" for path in pages}}
    rules = [{"id": f"r{i}", "kind": "review", "when": ["app/first.py"],
              "review": pages[i:i + 20], "strict": True} for i in range(0, 201, 20)]
    before = state(tmp_path, "before", files)
    after = state(tmp_path, "after", {**files, "app/first.py": "x = 2\n"})
    with pytest.raises(cd.ChangeError, match="plus de 200 conséquences"):
        analyse(root, tmp_path, "one", before, after, rules)
