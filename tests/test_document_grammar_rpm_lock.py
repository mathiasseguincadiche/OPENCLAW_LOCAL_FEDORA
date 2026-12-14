"""F03h: reject experimental base, RPM closure and installed-inventory drift."""
from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROBE = runpy.run_path(str(ROOT / "scripts/validation/grammalecte_rpm_lock.py"))
BASE = "sha256:" + "a" * 64
NAME = "fixture-1.0-1.fc45.noarch.rpm"


@pytest.fixture
def fixture_lock(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / NAME).write_bytes(b"synthetic rpm bytes")
    return {
        "base_config_id": BASE, "deployment_clearance": False,
        "expected_rpm_filenames": [NAME], "inventory": {"added": ["fixture"]},
        "expected_rpm_bytes": [{
            "filename": NAME, "bytes": len(b"synthetic rpm bytes"),
            "sha256": hashlib.sha256(b"synthetic rpm bytes").hexdigest(),
        }],
    }


def test_rpm_bytes_and_delta_observations(
    tmp_path: Path, fixture_lock: dict[str, Any],
) -> None:
    report = PROBE["verify"](fixture_lock, BASE, tmp_path, fixture_lock["inventory"])
    assert report["rpms"] == [{
        "filename": NAME, "bytes": len(b"synthetic rpm bytes"),
        "sha256": hashlib.sha256(b"synthetic rpm bytes").hexdigest(),
    }]
    assert report["installed_delta"] == "MATCHED"
    assert report["hashes_previously_pinned"] is True
    assert report["deployment_clearance"] is False


@pytest.mark.parametrize("change", [
    "base", "missing", "extra", "symlink", "empty", "delta", "clear", "same_size", "unpinned",
])
def test_rpm_lock_drift_refused(
    tmp_path: Path, fixture_lock: dict[str, Any], change: str,
) -> None:
    base = BASE
    inventory = fixture_lock["inventory"]
    path = tmp_path / NAME
    if change == "base":
        base = "sha256:" + "b" * 64
    elif change == "missing":
        path.unlink()
    elif change == "extra":
        (tmp_path / "extra.rpm").write_bytes(b"x")
    elif change == "symlink":
        path.unlink()
        path.symlink_to("/dev/null")
    elif change == "empty":
        path.write_bytes(b"")
    elif change == "same_size":
        path.write_bytes(b"X" * len(b"synthetic rpm bytes"))
    elif change == "unpinned":
        del fixture_lock["expected_rpm_bytes"]
    elif change == "delta":
        inventory = {"added": []}
    elif change == "clear":
        fixture_lock["deployment_clearance"] = True
    with pytest.raises(ValueError):
        PROBE["verify"](fixture_lock, base, tmp_path, inventory)


def test_archived_real_delta_and_filenames_match() -> None:
    lock = json.loads(
        (ROOT / "config/editorial/grammalecte-rpm-lock.json").read_text(encoding="utf-8")
    )
    delta = lock["inventory"]
    assert delta["base_count"] == 149 and delta["candidate_count"] == 157
    assert delta["removed"] == delta["changed"] == []
    assert lock["expected_rpm_filenames"] == sorted(
        f'{row["name"]}-{row["version"]}-{row["release"]}.{row["arch"]}.rpm'
        for row in delta["added"]
    )
    assert len(lock["expected_rpm_filenames"]) == 8
    assert [row["filename"] for row in lock["expected_rpm_bytes"]] == lock["expected_rpm_filenames"]
    assert lock["byte_evidence"]["signature_count"] == 8
    assert lock["byte_evidence"]["security_query"] == "QUERY_FAILED_NOT_CLEARANCE"
    assert lock["deployment_clearance"] is False


@pytest.fixture
def historical_replay() -> tuple[dict[str, Any], dict[str, Any]]:
    lock = json.loads(
        (ROOT / "config/editorial/grammalecte-rpm-lock.json").read_text(encoding="utf-8")
    )
    comparison = json.loads(
        (ROOT / "config/editorial/grammar-comparison-49169274903.json").read_text(
            encoding="utf-8",
        )
    )
    report = next(
        record["report"] for record in comparison["records"]
        if record["name"] == "grammalecte-candidate"
    )
    return lock, report


def test_historical_public_replay_is_stable(
    historical_replay: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    lock, report = historical_replay
    PROBE["verify_synthetic_replay"](lock, report)
    report["elapsed_ms"] += 500
    PROBE["verify_synthetic_replay"](lock, report)


@pytest.mark.parametrize("key, value", [
    ("plan_sha256", "0" * 64), ("result_sha256", "0" * 64),
    ("engine", "unqualified"), ("automatic_rewrite", True),
    ("deployment_clearance", True), ("deployment_clearance", 0),
    ("scope", "PRIVATE_DOCUMENTS"),
])
def test_synthetic_replay_drift_refused(
    historical_replay: tuple[dict[str, Any], dict[str, Any]], key: str, value: Any,
) -> None:
    lock, report = historical_replay
    report[key] = value
    with pytest.raises(ValueError, match="public synthetic replay differs"):
        PROBE["verify_synthetic_replay"](lock, report)


@pytest.mark.parametrize("key, value", [
    ("production_activation", True), ("default_external_checker", "Grammalecte"),
    ("state", "APPROVED"),
])
def test_synthetic_replay_cannot_grant_production_clearance(
    historical_replay: tuple[dict[str, Any], dict[str, Any]], key: str, value: Any,
) -> None:
    lock, report = historical_replay
    lock["decision"][key] = value
    with pytest.raises(ValueError, match="not authorized"):
        PROBE["verify_synthetic_replay"](lock, report)
