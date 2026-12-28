from __future__ import annotations

import copy
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier import fixture as dossier_fixture
from test_change_dossier import project as bare_project
from test_change_triggers import REPO, mark_complete, package, refresh, write_map
from test_change_triggers import fixture as linked_project

from clawfedora import change_dossier as cd
from clawfedora.project_common import read_json, write_json
from clawfedora.project_engine import audited_inventory

ROOT = Path(__file__).resolve().parents[1]
BASE = "a" * 40
TARGET = "b" * 40
THIRD = "c" * 40


def treated_dossier(root: Path, *, level: str = "normal") -> dict[str, Any]:
    value = dossier_fixture(root)
    value["level"] = level
    cd.save_dossier(root, value)
    for item in value["items"]:
        cd.decide(root, value["id"], item["id"], "VERIFIE", "Relu sur la référence cible")
    return cd.load_dossier(root, value["id"])


def record_last_analysis(root: Path, dossier: dict[str, Any]) -> None:
    state = cd._load_state(root)
    row = cd._repo_state(state, dossier["source"]["repository"])
    row["last_analysis"] = {
        "analysis_id": "a" * 64,
        "dossier_id": dossier["id"],
        "base": dossier["source"]["base"],
        "target": dossier["source"]["target"],
        "base_content_sha256": "a" * 64,
        "target_content_sha256": "b" * 64,
        "rules_sha256": cd._documentary_inputs(root, None)[1],
        "complete": True,
    }
    cd._write(root / cd.STATE, state)


def test_ca_604_01_pending_failed_and_stale_analyses_block_only_their_repository(
    tmp_path: Path,
) -> None:
    for failure in ("pending", "error", "stale"):
        root = bare_project(tmp_path / failure)
        dossier = treated_dossier(root)
        record_last_analysis(root, dossier)
        state = cd._load_state(root)
        row = cd._repo_state(state, dossier["source"]["repository"])
        if failure == "pending":
            row["pending"] = {
                "kind": "reference", "base": dossier["source"]["target"],
                "target": {"commit": THIRD}, "opened_by": "actualisation",
            }
        elif failure == "error":
            row["last_error"] = {"reason": "écriture impossible", "target": {"commit": THIRD}}
        else:
            row["context_stale"] = True
        cd._write(root / cd.STATE, state)
        with pytest.raises(cd.ClosureError, match="clôture refusée"):
            cd.close_dossier(root, dossier["id"], "Clôture prématurée")
        assert cd.load_dossier(root, dossier["id"])["closed"] is None
        inspected = json.loads(cd.command(root, f"cloture {dossier['id']}"))
        assert not inspected["can_close"]

    independent = bare_project(tmp_path / "independent")
    dossier = treated_dossier(independent)
    record_last_analysis(independent, dossier)
    state = cd._load_state(independent)
    cd._repo_state(state, "example/other")["pending"] = {
        "kind": "reference", "base": {"commit": BASE}, "target": {"commit": THIRD},
        "opened_by": "actualisation",
    }
    cd._write(independent / cd.STATE, state)
    assert cd.close_dossier(independent, dossier["id"], "Périmètre indépendant")["closed"]


def test_ca_604_02_manual_analysis_compares_local_rules_at_the_same_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _runtime, root, _content = linked_project(tmp_path, monkeypatch)
    refresh(_runtime, root, "b" * 40)
    dossier = cd.list_dossiers(root)[0]
    item = next(row for row in dossier["items"] if row["target"] == "README.md")
    cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Version 17 relue")
    documentary_map = read_json(root / cd.MAP)
    documentary_map["checks"][0]["authority"]["path"] = "OTHER_VERSION"
    write_json(root / cd.MAP, documentary_map)
    dossier_path = cd.dossier_path(root, dossier["id"])
    before = dossier_path.read_bytes()

    result = cd.analyse_project(root, REPO)

    assert result["status"] == "ANALYSED"
    assert dossier_path.read_bytes() != before
    reopened = next(
        row for row in cd.load_dossier(root, dossier["id"])["items"] if row["id"] == item["id"]
    )
    assert cd.effective_state(reopened) == "A_EXAMINER"
    assert reopened["decision"]["state"] == "VERIFIE"
    assert reopened["invalidations"]


def audit_binding(root: Path, dossier: dict[str, Any]) -> dict[str, Any]:
    content = {key: copy.deepcopy(dossier[key]) for key in (
        "id", "project_id", "title", "level", "source", "opened_by", "changes",
        "coverage", "items", "analyses",
    )}
    return {
        "schema": 1,
        "kind": "clawfedora-change-audit",
        "project_id": root.name,
        "dossier_id": dossier["id"],
        "repository": dossier["source"]["repository"],
        "target": copy.deepcopy(dossier["source"]["target"]),
        "content_sha256": hashlib.sha256(json.dumps(
            content, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
    }


def write_audit_proof(root: Path, dossier: dict[str, Any], **changes: Any) -> Path:
    path = root / "evidence/review_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": "1.0.0",
        "verdict": "PASS",
        "reviewer": "auditeur-qualite",
        "change_dossier": audit_binding(root, dossier),
        "sealed_inventory": audited_inventory(root),
        "proof_hashes": {},
    }
    report.update(changes)
    write_json(path, report)
    return path


def relative_proof(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def test_ca_604_03_structurant_closure_rejects_unverified_proof_references(
    tmp_path: Path,
) -> None:
    for case in ("missing", "nonexistent", "empty", "unrelated"):
        root = bare_project(tmp_path / case)
        dossier = treated_dossier(root, level="structurant")
        proof = None
        if case == "nonexistent":
            proof = "evidence/review_report.json"
        elif case == "empty":
            path = root / "evidence/review_report.json"
            path.parent.mkdir(parents=True)
            path.write_text("", encoding="utf-8")
            proof = relative_proof(root, path)
        elif case == "unrelated":
            path = root / "evidence/review_report.json"
            path.parent.mkdir(parents=True)
            write_json(path, {"verdict": "PASS", "reviewer": "auditeur-qualite"})
            proof = relative_proof(root, path)
        with pytest.raises(cd.ClosureError, match="audit indépendant|preuve"):
            cd.close_dossier(root, dossier["id"], "Clôture structurante", proof=proof)
        assert cd.load_dossier(root, dossier["id"])["closed"] is None


def test_ca_604_03_audit_proof_must_match_project_reference_content_and_reviewer(
    tmp_path: Path,
) -> None:
    for case in ("other-project", "old-reference", "changed-content", "not-independent"):
        root = bare_project(tmp_path / case)
        dossier = treated_dossier(root, level="structurant")
        changes: dict[str, Any] = {}
        binding = audit_binding(root, dossier)
        if case == "other-project":
            binding["project_id"] = "another-project"
        elif case == "old-reference":
            binding["target"] = {"commit": THIRD}
        elif case == "not-independent":
            changes["reviewer"] = "operator"
        changes["change_dossier"] = binding
        path = write_audit_proof(root, dossier, **changes)
        if case == "changed-content":
            deliverable = root / "deliverables/audit.md"
            deliverable.parent.mkdir(parents=True)
            deliverable.write_text("version auditée", encoding="utf-8")
            write_audit_proof(root, dossier)
            deliverable.write_text("version modifiée après audit", encoding="utf-8")
        with pytest.raises(cd.ClosureError, match="audit indépendant|preuve"):
            cd.close_dossier(
                root, dossier["id"], "Clôture structurante", proof=relative_proof(root, path),
            )

    valid = bare_project(tmp_path / "valid")
    dossier = treated_dossier(valid, level="structurant")
    path = write_audit_proof(valid, dossier)
    closed = cd.close_dossier(
        valid, dossier["id"], "Audit indépendant relu", proof=relative_proof(valid, path),
    )
    assert closed["closed"]["state"] == "CLOS"
    assert closed["closed"]["proof_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_ca_604_01_restore_and_lock_race_are_linearizable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    restored = bare_project(runtime / "projects", "restored")
    dossier = treated_dossier(restored)
    record_last_analysis(restored, dossier)
    assert cd.after_restore(runtime) == 1
    with pytest.raises(cd.ClosureError, match="CONTEXTE_A_RECALCULER"):
        cd.close_dossier(restored, dossier["id"], "Restauration non recalculée")

    root = bare_project(tmp_path / "race")
    dossier = treated_dossier(root)
    record_last_analysis(root, dossier)
    closing = threading.Event()
    release = threading.Event()
    prepared = threading.Event()
    original_write = cd._write

    def paused_write(path: Path, value: dict[str, Any], *, mode: int = 0o600) -> None:
        if path == cd.dossier_path(root, dossier["id"]) and value.get("closed") is not None:
            closing.set()
            assert release.wait(5)
        original_write(path, value, mode=mode)

    monkeypatch.setattr(cd, "_write", paused_write)
    with ThreadPoolExecutor(max_workers=2) as pool:
        close_future = pool.submit(cd.close_dossier, root, dossier["id"], "Clôture sérialisée")
        assert closing.wait(5)

        def prepare() -> dict[str, Any]:
            result = cd.prepare_reference(
                root, dossier["source"]["repository"], {"commit": THIRD},
                base=dossier["source"]["target"],
            )
            prepared.set()
            return result

        prepare_future = pool.submit(prepare)
        assert not prepared.wait(0.15)
        release.set()
        assert close_future.result()["closed"]["state"] == "CLOS"
        assert prepare_future.result()["status"] == "PREPARED"
    row = cd._load_state(root)["repositories"][dossier["source"]["repository"]]
    assert row["pending"]["target"] == {"commit": THIRD}


def test_ca_604_02_true_duplicate_does_not_rewrite_dossier_or_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = linked_project(tmp_path, monkeypatch)
    refresh(runtime, root, "b" * 40)
    dossier = cd.list_dossiers(root)[0]
    paths = [cd.dossier_path(root, dossier["id"]), root / cd.STATE]
    before = [path.read_bytes() for path in paths]
    assert cd.analyse_project(root, REPO)["status"] == "DUPLICATE"
    assert cd.catch_up(root)["results"][0]["status"] == "UP_TO_DATE_LOCAL_REFERENCE"
    hooked = cd.refresh_analysis_safely(root, REPO, {"commit": "b" * 40}, {"commit": "b" * 40})
    assert hooked["status"] == "DUPLICATE"
    assert [path.read_bytes() for path in paths] == before

    state = cd._load_state(root)
    cd._repo_state(state, REPO)["last_error"] = {
        "reason": "erreur transitoire ancienne", "target": {"commit": "b" * 40},
    }
    cd._write(root / cd.STATE, state)
    recovered = cd.analyse_project(root, REPO)
    assert recovered["status"] == "DUPLICATE_RECOVERED"
    row = cd._load_state(root)["repositories"][REPO]
    assert row["last_error"] is None and row["pending"] is None
    assert paths[0].read_bytes() == before[0]


def test_ca_604_02_duplicate_also_requires_the_same_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = linked_project(tmp_path, monkeypatch)
    refresh(runtime, root, "b" * 40)
    prepared = cd.prepare_reference(
        root, REPO, {"commit": "b" * 40}, base={"commit": "c" * 40},
    )
    assert prepared["status"] == "PREPARED"
    assert prepared["pending"]["base"] == {"commit": "c" * 40}


def test_ca_604_02_rule_removal_modification_and_return_reopen_relevant_decisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    for operation in ("remove", "catch-up", "return"):
        (tmp_path / operation).mkdir(parents=True)
        runtime, root, _content = linked_project(tmp_path / operation, monkeypatch)
        refresh(runtime, root, "b" * 40)
        dossier = cd.list_dossiers(root)[0]
        item = next(row for row in dossier["items"] if row["target"] == "README.md")
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Version 17 relue")
        original = read_json(root / cd.MAP)
        changed = copy.deepcopy(original)
        if operation == "remove":
            changed["checks"] = []
        else:
            changed["checks"][0]["authority"]["path"] = "OTHER_VERSION"
        write_json(root / cd.MAP, changed)
        if operation == "return":
            assert cd.analyse_project(root, REPO)["status"] == "ANALYSED"
            cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Nouvelle règle relue")
            write_json(root / cd.MAP, original)
        result = (cd.catch_up(root)["results"][0] if operation == "catch-up"
                  else cd.analyse_project(root, REPO))
        assert result["status"] == "ANALYSED"
        reopened = next(
            row for row in cd.load_dossier(root, dossier["id"])["items"] if row["id"] == item["id"]
        )
        assert cd.effective_state(reopened) == "A_EXAMINER"
        assert reopened["invalidations"]


def test_ca_604_02_independent_rule_addition_preserves_existing_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, root, _content = linked_project(tmp_path, monkeypatch)
    refresh(runtime, root, "b" * 40)
    dossier = cd.list_dossiers(root)[0]
    for item in dossier["items"]:
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relecture initiale")
    documentary_map = read_json(root / cd.MAP)
    documentary_map["checks"].append({
        "id": "independent-review", "kind": "review", "when": ["VERSION"],
        "review": ["docs/independent.md"],
    })
    write_json(root / cd.MAP, documentary_map)
    assert cd.analyse_project(root, REPO)["status"] == "ANALYSED"
    saved = cd.load_dossier(root, dossier["id"])
    previous = [row for row in saved["items"] if row["id"] in {
        item["id"] for item in dossier["items"]
    }]
    assert all(cd.effective_state(row) == "VERIFIE" for row in previous)


def test_ca_604_02_identical_delivery_and_local_mapping_are_reanalysed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    for operation in ("rule", "mapping"):
        (tmp_path / operation).mkdir(parents=True)
        _runtime, root, _content = linked_project(tmp_path / operation, monkeypatch)
        write_map(root, {"deliverables/VERSION": "VERSION"})
        aggregate = package(root, {"VERSION": "17"})
        cd.prepare_delivery(ROOT, root)
        mark_complete(root)
        assert cd.process_pending(root, REPO)["status"] == "ANALYSED"
        dossier = cd.list_dossiers(root)[0]
        item = next(row for row in dossier["items"] if row["target"] == "README.md")
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Livraison relue")
        if operation == "rule":
            documentary_map = read_json(root / cd.MAP)
            documentary_map["checks"][0]["authority"]["path"] = "OTHER_VERSION"
            write_json(root / cd.MAP, documentary_map)
        else:
            write_map(root, {"deliverables/VERSION": "OTHER_VERSION"})
        prepared = cd.prepare_delivery(ROOT, root)
        assert prepared["status"] == "PREPARED"
        assert prepared["pending"]["target"]["delivery"] == aggregate
        assert cd.process_pending(root, REPO)["status"] == "ANALYSED"
        reopened = next(
            row for row in cd.load_dossier(root, dossier["id"])["items"] if row["id"] == item["id"]
        )
        assert cd.effective_state(reopened) == "A_EXAMINER"

        dossier_path = cd.dossier_path(root, dossier["id"])
        before_retry = dossier_path.read_bytes()
        state = cd._load_state(root)
        row = cd._repo_state(state, REPO)
        row["last_error"] = {
            "reason": "erreur transitoire ancienne",
            "target": copy.deepcopy(row["last_analysis"]["target"]),
        }
        cd._write(root / cd.STATE, state)
        recovered = cd.analyse_project(root, REPO)
        assert recovered["status"] == "DUPLICATE_RECOVERED"
        assert dossier_path.read_bytes() == before_retry
        row = cd._load_state(root)["repositories"][REPO]
        assert row["last_error"] is None and row["pending"] is None


def test_ca_604_03_ordinary_decision_proof_is_a_declaration_and_propose_stays_future(
    tmp_path: Path,
) -> None:
    root = bare_project(tmp_path)
    value = dossier_fixture(root)
    cd.save_dossier(root, value)
    proof = root / "context/relecture.txt"
    proof.write_text("Relecture humaine déclarée", encoding="utf-8")
    cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu", proof="context/relecture.txt")
    detail = cd.command(root, f"detail {value['id']} i-01")
    assert "référence humaine, contenu non certifié" in detail

    proposed = cd.load_dossier(root, value["id"])
    item = proposed["items"][0]
    item["decision"] = {
        "state": "PROPOSE", "at": "2027-01-01T00:00:00Z", "by": "operator",
        "note": "Proposition importée", "context": copy.deepcopy(item["observed_context"]),
    }
    item["destinations"] = [{
        "to": "github:docs/exploitation.md", "state": "VERIFIEE", "proposal_sha256": "a" * 64,
    }]
    cd._write(cd.dossier_path(root, value["id"]), proposed)
    with pytest.raises(cd.ChangeError, match="G11-3/G11-4"):
        cd.decide(root, value["id"], "i-01", "VERIFIE", "Trop tôt", proof="context/relecture.txt")


def test_ca_604_04_closable_is_not_closed_before_the_human_write(tmp_path: Path) -> None:
    root = bare_project(tmp_path)
    dossier = treated_dossier(root)
    before = json.loads(cd.command(root, f"cloture {dossier['id']}"))
    assert before["state"] == "OUVERT"
    assert before["closure_possible"] == "CLOS"
    assert before["closable"] is True and before["can_close"] is True
    assert cd.load_dossier(root, dossier["id"])["closed"] is None
    assert "Clôture possible, mais non enregistrée : CLOS" in cd.render_status(root)
    assert cd.command(root, f"clore {dossier['id']} Relecture terminée").startswith(
        "Dossier clos. Conséquences repérées traitées au commit bbbbbbbbbbbb")
    after = json.loads(cd.command(root, f"cloture {dossier['id']}"))
    assert after["state"] == "CLOS"
    assert after["closure_possible"] is None and after["closable"] is False
    assert after["fully_verified"] is True


def test_ca_604_05_global_views_preserve_reserves_and_abandonment(tmp_path: Path) -> None:
    root = bare_project(tmp_path)
    identifiers = {
        "verified": "chg-2027-01-verified",
        "reserved": "chg-2027-01-reserved",
        "abandoned": "chg-2027-01-abandoned",
        "open": "chg-2027-01-open",
    }
    for label, identifier in identifiers.items():
        value = dossier_fixture(root, identifier)
        value["title"] = label
        if label == "abandoned":
            value["source"]["repository"] = "example/abandoned"
        elif label == "open":
            value["source"]["repository"] = "example/open"
        cd.save_dossier(root, value)
        if label == "verified":
            for item in value["items"]:
                cd.decide(root, identifier, item["id"], "VERIFIE", "Relu")
            cd.close_dossier(root, identifier, "Vérifié")
        elif label == "reserved":
            cd.decide(root, identifier, "i-01", "NON_VERIFIABLE", "Source absente")
            cd.decide(root, identifier, "i-01", "ACCEPTE_NON_VERIFIE", "Réserve acceptée")
            cd.decide(root, identifier, "i-02", "VERIFIE", "Relu")
            cd.close_dossier(root, identifier, "Avec réserves", with_reserves=True)
        elif label == "abandoned":
            cd.abandon_dossier(root, identifier, "Abandon motivé")

    report = cd.status(root)
    assert report["state"] == "OUVERT" and report["fully_verified"] is False
    qualified = [f"{identifiers['reserved']} / i-01"]
    assert report["reserves"] == qualified
    mentor = cd.mentor_status(root)
    assert mentor["reserves"] == qualified and mentor["fully_verified"] is False
    reserved = next(row for row in mentor["dossiers"] if row["id"] == identifiers["reserved"])
    assert reserved["state"] == "CLOS_AVEC_RESERVES" and reserved["fully_verified"] is False
    assert f"Réserves au niveau du projet : {qualified[0]}" in cd.render_status(root)

    cd.abandon_dossier(root, identifiers["open"], "Abandon du dernier dossier ouvert")
    closed_report = cd.status(root)
    assert closed_report["state"] == "CLOS_AVEC_RESERVES"
    assert closed_report["fully_verified"] is False
    export = tmp_path / "private.json"
    cd.export_project(root, export)
    exported = read_json(export)
    states = {row["id"]: row["closed"]["state"] for row in exported["dossiers"]}
    assert states[identifiers["reserved"]] == "CLOS_AVEC_RESERVES"
    assert states[identifiers["abandoned"]] == "ABANDONNE"


def test_ca_604_06_list_detail_and_decision_keep_dossier_identity(tmp_path: Path) -> None:
    root = bare_project(tmp_path)
    first = dossier_fixture(root, "chg-2027-01-first")
    second = dossier_fixture(root, "chg-2027-01-second")
    second["source"]["repository"] = "example/other"
    second["items"][0]["target"] = "docs/other.md"
    cd.save_dossier(root, first)
    cd.save_dossier(root, second)
    listing = cd.command(root, "liste")
    assert f"{first['id']} / i-01" in listing
    assert f"{second['id']} / i-01" in listing
    assert cd.command(root, "liste") == listing
    assert "docs/other.md" in cd.command(root, f"detail {second['id']} i-01")
    cd.command(root, f"decider {second['id']} i-01 SANS_OBJET Hors périmètre second dossier")
    assert cd.load_dossier(root, first["id"])["items"][0]["decision"] is None
    assert cd.load_dossier(root, second["id"])["items"][0]["decision"]["state"] == "SANS_OBJET"
    assert cd.command(root, "liste") == listing.replace(
        f"{second['id']} / i-01 · A_EXAMINER",
        f"{second['id']} / i-01 · SANS_OBJET",
    )


def test_ca_604_02_relevant_local_rule_change_preserves_independent_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second, third = "a" * 40, "b" * 40, "c" * 40
    versions = {
        first: {
            "VERSION": "16", "README.md": "16", "OTHER": "old",
            "docs/independent.md": "Voir `OTHER`.",
        },
        second: {
            "VERSION": "17", "README.md": "16", "OTHER": "new",
            "docs/independent.md": "Voir `OTHER`.",
        },
        third: {
            "VERSION": "18", "README.md": "16", "OTHER": "new",
            "docs/independent.md": "Voir `OTHER`.",
        },
    }
    runtime, root, _content = linked_project(tmp_path, monkeypatch, versions)
    refresh(runtime, root, second)
    dossier = cd.list_dossiers(root)[0]
    for item in dossier["items"]:
        cd.decide(root, dossier["id"], item["id"], "VERIFIE", "Relecture initiale")
    documentary_map = read_json(root / cd.MAP)
    documentary_map["checks"][0]["authority"]["path"] = "MISSING_VERSION"
    write_json(root / cd.MAP, documentary_map)
    assert cd.analyse_project(root, REPO)["status"] == "ANALYSED"
    saved = cd.load_dossier(root, dossier["id"])
    readme = next(row for row in saved["items"] if row["target"] == "README.md")
    independent = next(row for row in saved["items"] if row["target"] == "docs/independent.md")
    assert cd.effective_state(readme) == "A_EXAMINER"
    assert cd.effective_state(independent) == "VERIFIE"
    assert independent["invalidations"] == []


def test_ca_604_03_import_does_not_present_a_ported_audit_as_rechecked(
    tmp_path: Path,
) -> None:
    from test_change_portability import make_project

    source = make_project(tmp_path / "source", "source-project")
    dossier = treated_dossier(source, level="structurant")
    proof = write_audit_proof(source, dossier)
    cd.close_dossier(
        source, dossier["id"], "Audit vérifié", proof=proof.relative_to(source).as_posix(),
    )
    cd.catch_up(source)
    export = tmp_path / "audit-export.json"
    cd.export_project(source, export)
    target = make_project(tmp_path / "target", "target-project")
    cd.import_project(target, export)
    imported = cd.load_dossier(target, dossier["id"])
    assert imported["closed"]["proof_verification"] == "PORTED_NOT_RECHECKED_AFTER_IMPORT"
    assert imported["closed"]["proof_original_verification"] == "VERIFIED_INDEPENDENT_AUDIT"
    detail = cd.command(target, f"detail {dossier['id']} i-01")
    assert "PORTED_NOT_RECHECKED_AFTER_IMPORT" in detail
    assert "Preuve de clôture : VERIFIED_INDEPENDENT_AUDIT" not in detail


def test_codeql_new_dossier_identifier_is_validated_before_path_construction(
    tmp_path: Path,
) -> None:
    root = bare_project(tmp_path)
    value = dossier_fixture(root)
    value["id"] = "../outside"
    with pytest.raises(cd.SchemaError, match="identifiant"):
        cd._save_new_dossier(root, value)
    assert not (root / "context/outside.json").exists()
    assert list(root.rglob("outside.json")) == []
