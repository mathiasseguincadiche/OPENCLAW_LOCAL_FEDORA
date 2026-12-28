from __future__ import annotations

import fcntl
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from clawfedora import change_dossier as cd
from clawfedora.project_common import read_json, write_json

BASE = "a" * 40
TARGET = "b" * 40


def fixture(project: Path, identifier: str = "chg-2027-01-supervision") -> dict[str, Any]:
    return {
        "schema": 1,
        "id": identifier,
        "project_id": project.name,
        "title": "Évolution de la supervision",
        "level": "normal",
        "source": {
            "repository": "example/ops",
            "base": {"commit": BASE},
            "target": {"commit": TARGET},
        },
        "opened_by": "livraison",
        "changes": [{"path": "compose.yaml", "change": "modified"}],
        "coverage": {
            "read": 2,
            "not_read": [{"path": "docs/image.png", "reason": "binaire"}],
            "analysis_complete": True,
        },
        "items": [
            {
                "id": "i-01",
                "target": "docs/exploitation.md",
                "reasons": [{
                    "kind": "DECLARED", "source": "compose.yaml", "code": "REVIEW_RULE",
                    "reason": "règle de supervision", "rule": "supervision", "strict": False,
                }],
                "decision": None,
                "observed_context": {
                    "document": "d" * 64,
                    "sources": {"compose.yaml": "s" * 64, "postgres-version": "17"},
                    "rules": {"supervision": "r" * 64},
                    "reasons": ["DECLARED:compose.yaml:REVIEW_RULE"],
                    "scope": "commit différent mais hors comparaison",
                },
                "invalidations": [],
                "destinations": [],
                "availability": "A_EXAMINER",
                "queue": "NOW",
            },
            {
                "id": "i-02",
                "target": "docs/installation.md",
                "reasons": [{
                    "kind": "OBSERVED", "source": "compose.yaml", "code": "CITES_CHANGED_FILE",
                    "reason": "cite compose.yaml",
                }],
                "decision": None,
                "observed_context": {
                    "document": "e" * 64,
                    "sources": {"compose.yaml": "s" * 64},
                    "rules": {},
                    "reasons": ["OBSERVED:compose.yaml:CITES_CHANGED_FILE"],
                },
                "invalidations": [],
                "destinations": [],
                "availability": "A_EXAMINER",
                "queue": "LATER",
            },
        ],
        "history": [],
        "analyses": [],
        "closed": None,
    }


def project(tmp_path: Path, name: str = "opsdesk") -> Path:
    root = tmp_path / name
    (root / "context").mkdir(parents=True)
    write_json(root / "project.json", {"project_id": name, "created_at": "2027-01-01T00:00:00Z"})
    return root


def test_official_schema_round_trip_and_project_isolation(tmp_path: Path) -> None:
    first, second = project(tmp_path, "first"), project(tmp_path, "second")
    one, two = fixture(first), fixture(second)
    cd.save_dossier(first, one)
    cd.save_dossier(second, two)
    assert cd.load_dossier(first, one["id"]) == one
    assert cd.load_dossier(second, two["id"]) == two
    assert cd.dossier_path(first, one["id"]).parent == first / "context/changes"
    assert cd.dossier_path(first, one["id"]).stat().st_mode & 0o777 == 0o600
    with pytest.raises(cd.SchemaError, match="autre projet"):
        cd.validate_dossier(one, project_id=second.name)


def test_newer_schema_is_refused_without_touching_the_file(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    path = cd.dossier_path(root, value["id"])
    raw = path.read_bytes()
    future = read_json(path) | {"schema": 2}
    path.write_text(json.dumps(future), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(cd.SchemaError, match="plus récente"):
        cd.load_dossier(root, value["id"])
    with pytest.raises(cd.SchemaError):
        cd.save_dossier(root, future)
    assert path.read_bytes() == before and before != raw


def test_legacy_migration_preserves_the_original(tmp_path: Path) -> None:
    root = project(tmp_path)
    current = fixture(root)
    legacy = {key: value for key, value in current.items() if key != "schema"} | {"schema": 0}
    cd.save_dossier(root, legacy)
    path = cd.dossier_path(root, current["id"])
    original = path.with_name(path.name.replace(".json", ".schema-0.json"))
    assert read_json(path)["schema"] == 1
    assert read_json(original)["schema"] == 0
    assert original.stat().st_mode & 0o777 == 0o400
    before = path.read_bytes()
    cd.save_dossier(root, read_json(path))
    assert path.read_bytes() == before


def test_atomic_write_failure_keeps_the_previous_decision(tmp_path: Path,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu sur la référence cible")
    path = cd.dossier_path(root, value["id"])
    before = path.read_bytes()

    def full(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("disque plein simulé")

    monkeypatch.setattr(cd, "write_json", full)
    with pytest.raises(OSError, match="disque plein"):
        cd.decide(root, value["id"], "i-02", "SANS_OBJET", "Hors périmètre")
    assert path.read_bytes() == before
    assert cd.load_dossier(root, value["id"])["items"][0]["decision"]["state"] == "VERIFIE"


def test_mode_failure_happens_before_replacing_the_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    path = cd.dossier_path(root, value["id"])
    before = path.read_bytes()

    def refused(_fd: int, _mode: int) -> None:
        raise OSError("mode refusé simulé")

    monkeypatch.setattr("clawfedora.project_common.os.fchmod", refused)
    with pytest.raises(OSError, match="mode refusé"):
        cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu")
    assert path.read_bytes() == before


def test_taken_lock_is_visible_and_does_not_write(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    path = cd.dossier_path(root, value["id"])
    before = path.read_bytes()
    fd = os_open_lock(root)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(cd.ChangeError, match="verrou"):
            cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu")
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        import os
        os.close(fd)
    assert path.read_bytes() == before


def os_open_lock(root: Path) -> int:
    import os
    folder = root / "context/changes"
    return os.open(folder / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)


def test_transitions_justifications_reports_and_closed_read_only(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    with pytest.raises(cd.ChangeError, match="transition interdite"):
        cd.decide(root, value["id"], "i-01", "PROPOSE", "Trop tôt")
    with pytest.raises(cd.ChangeError, match="justification"):
        cd.decide(root, value["id"], "i-01", "SANS_OBJET", "")
    with pytest.raises(cd.ChangeError, match="échéance"):
        cd.decide(root, value["id"], "i-01", "REPORTE", "Plus tard")
    cd.decide(root, value["id"], "i-01", "REPORTE", "Attendre le responsable", until="2999-01-01")
    assert cd.effective_state(cd.load_dossier(root, value["id"])["items"][0]) == "REPORTE"
    with pytest.raises(cd.ChangeError, match="échéance"):
        cd.decide(root, value["id"], "i-01", "A_EXAMINER", "Trop tôt")
    cd.decide(root, value["id"], "i-01", "A_EXAMINER", "Échéance atteinte",
              at=datetime(3000, 1, 1, tzinfo=UTC))
    cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu et comparé")
    cd.decide(root, value["id"], "i-02", "VERIFIE", "Seconde relecture")
    cd.close_dossier(root, value["id"], "Installation vérifiée")
    with pytest.raises(cd.ChangeError, match="lecture seule"):
        cd.decide(root, value["id"], "i-02", "SANS_OBJET", "Tentative après clôture")


def test_concurrent_decisions_are_serialized_without_loss(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda args: cd.decide(root, value["id"], *args), [
            ("i-01", "VERIFIE", "Première relecture"),
            ("i-02", "SANS_OBJET", "Document hors sujet"),
        ]))
    saved = cd.load_dossier(root, value["id"])
    assert saved["items"][0]["decision"]["state"] == "VERIFIE"
    assert saved["items"][1]["decision"]["state"] == "SANS_OBJET"
    assert len(saved["history"]) == 2


def test_context_comparison_ignores_global_sha_and_detects_value_change() -> None:
    old = {"document": "a", "sources": {"postgres-version": "17"}, "scope": "commit A"}
    independent = {"document": "a", "sources": {"postgres-version": "17"}, "scope": "commit B"}
    changed = {"document": "a", "sources": {"postgres-version": "18"}, "scope": "commit B"}
    assert cd.compare_context(old, independent) == []
    assert cd.compare_context(old, changed) == [{
        "field": "sources.postgres-version", "before": "17", "after": "18",
    }]


def test_closure_refuses_open_lines_and_distinguishes_reserves(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    with pytest.raises(cd.ClosureError, match="clôture refusée"):
        cd.close_dossier(root, value["id"], "Trop tôt")
    cd.decide(root, value["id"], "i-01", "NON_VERIFIABLE", "Source externe absente")
    cd.decide(root, value["id"], "i-01", "ACCEPTE_NON_VERIFIE", "Accord humain motivé")
    cd.decide(root, value["id"], "i-02", "VERIFIE", "Relu")
    status = cd.closure_status(cd.load_dossier(root, value["id"]))
    assert status["can_close"] and status["with_reserves"]
    assert not status["fully_verified"]
    with pytest.raises(cd.ClosureError, match="type de clôture"):
        cd.close_dossier(root, value["id"], "Sans réserve déclarée")
    closed = cd.close_dossier(root, value["id"], "Acceptation explicite", with_reserves=True)
    assert closed["closed"]["state"] == "CLOS_AVEC_RESERVES"
    assert cd.closure_status(closed)["state"] == "CLOS_AVEC_RESERVES"


def test_strict_rule_and_incomplete_analysis_block_closure(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    value["items"][0]["reasons"][0]["strict"] = True
    value["coverage"]["analysis_complete"] = False
    cd.save_dossier(root, value)
    cd.decide(root, value["id"], "i-01", "NON_VERIFIABLE", "Source absente")
    with pytest.raises(cd.ChangeError, match="stricte"):
        cd.decide(root, value["id"], "i-01", "ACCEPTE_NON_VERIFIE", "Accord interdit")
    status = cd.closure_status(cd.load_dossier(root, value["id"]))
    states = {row["state"] for row in status["blockers"]}
    assert "EXIGENCE_STRICTE" in states and "ANALYSE_INCOMPLETE" in states


def test_expected_digest_prevents_a_stale_update(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    with pytest.raises(cd.ChangeError, match="modifié pendant"):
        cd.decide(root, value["id"], "i-01", "VERIFIE", "Relu", expected_sha256="0" * 64)
    assert cd.load_dossier(root, value["id"])["items"][0]["decision"] is None


def test_history_keeps_the_previous_decision_and_invalidation(tmp_path: Path) -> None:
    root = project(tmp_path)
    value = fixture(root)
    cd.save_dossier(root, value)
    cd.decide(root, value["id"], "i-01", "VERIFIE", "Version 17 relue")
    path = cd.dossier_path(root, value["id"])
    saved = read_json(path)
    saved["items"][0]["invalidations"] = [{
        "at": "2027-01-02T00:00:00Z",
        "differences": [{"field": "sources.postgres-version", "before": "17", "after": "18"}],
    }]
    write_json(path, saved)
    assert cd.effective_state(saved["items"][0]) == "A_EXAMINER"
    cd.decide(root, value["id"], "i-01", "VERIFIE", "Version 18 relue")
    history = cd.load_dossier(root, value["id"])["history"]
    assert history[-1]["previous"]["decision"]["context"]["sources"]["postgres-version"] == "17"
    assert history[-1]["previous"]["invalidations"][0]["differences"][0]["after"] == "18"


def test_file_digest_is_stable() -> None:
    value = {"b": [2, 1], "a": "é"}
    assert cd._digest(value) == hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
