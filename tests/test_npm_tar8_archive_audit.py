from __future__ import annotations

import json
import runpy
from pathlib import Path
from typing import Any

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/audit_npm_tar8_archive.py")
)
REQUEST = {"npm": ["12.2.3"], "tar": ["8.1.12"]}


def advisory(severity: str) -> dict[str, Any]:
    return {
        "tar": [{
            "id": 123,
            "name": "tar",
            "severity": severity,
            "url": "https://example.invalid/advisory",
            "vulnerable_versions": "<9.0.0",
        }],
    }


@pytest.mark.parametrize("severity", ["high", "critical"])
def test_serious_advisories_block_without_exceptions(severity: str) -> None:
    result = probe["assess"](advisory(severity), REQUEST)
    assert result["strict_audit"] == "FAIL"
    assert result["exceptions_applied"] == 0
    assert result["deployment_approved"] is False


@pytest.mark.parametrize("severity", ["info", "low", "moderate"])
def test_nonserious_findings_are_preserved(severity: str) -> None:
    result = probe["assess"](advisory(severity), REQUEST)
    assert result["strict_audit"] == "PASS"
    assert result["counts"][severity] == 1
    assert result["deployment_approved"] is False


def test_empty_response_and_invalid_response() -> None:
    assert probe["assess"]({}, REQUEST)["strict_audit"] == "PASS"
    for bad in ({"error": "registry unavailable"}, {"other": []}, advisory("unknown")):
        with pytest.raises(ValueError):
            probe["assess"](bad, REQUEST)
    with pytest.raises(ValueError):
        probe["assess"]({}, {"tar": ["7.5.22"]})


def test_inventory_checks_lock_and_root_dependencies(tmp_path: Path) -> None:
    tar = tmp_path / "node_modules/tar/package.json"
    tar.parent.mkdir(parents=True)
    tar.write_text(json.dumps({"name": "tar", "version": "8.1.12"}))
    (tmp_path / "package.json").write_text(json.dumps({"name": "npm", "version": "12.2.3"}))
    lock = {
        "packages": {
            "": {"version": "12.2.3", "dependencies": {"tar": "8.1.12"}},
            "node_modules/tar": {"version": "8.1.12"},
        },
    }
    assert probe["payload"](probe["inventory"](tmp_path, lock)) == REQUEST
    tar.write_text(json.dumps({"name": "tar", "version": "7.5.22"}))
    with pytest.raises(ValueError, match="identity mismatch"):
        probe["inventory"](tmp_path, lock)


@pytest.mark.parametrize("severity", ["high", "critical", "moderate"])
def test_documented_bulk_response_without_inner_name(severity: str) -> None:
    response = advisory(severity)
    del response["tar"][0]["name"]
    result = probe["assess"](response, REQUEST)
    assert result["counts"][severity] == 1
    assert result["findings"][0]["name"] == "tar"
    assert result["strict_audit"] == ("PASS" if severity == "moderate" else "FAIL")


@pytest.mark.parametrize("identity", ["other", "", None])
def test_contradictory_inner_name_is_refused(identity: str | None) -> None:
    response = advisory("high")
    response["tar"][0]["name"] = identity
    with pytest.raises(ValueError, match="contradictory advisory identity"):
        probe["assess"](response, REQUEST)
