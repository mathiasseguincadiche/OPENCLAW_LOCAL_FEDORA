"""F03g: retain actual package changes and never infer deployment clearance."""
from __future__ import annotations

import runpy
from pathlib import Path

import pytest

PROBE = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/grammalecte_package_evidence.py")
)


def row(name: str, version: str, release: str = "1.fc45", arch: str = "noarch") -> str:
    return "\t".join((name, "(none)", version, release, arch, "MIT", "fixture.src.rpm")) + "\n"


CANDIDATE = row("python3-grammalecte", "2.3.0", "4.fc45")


def test_delta_preserves_versions_licenses_and_unresolved_review() -> None:
    base = row("old", "1") + row("shared", "1") + row("stable", "1")
    after = CANDIDATE + row("shared", "2") + row("stable", "1")
    result = PROBE["compare"](base, after)
    assert result["base_count"] == result["candidate_count"] == 3
    assert [item["name"] for item in result["added"]] == ["python3-grammalecte"]
    assert [item["name"] for item in result["removed"]] == ["old"]
    assert result["changed"][0]["before"]["version"] == "1"
    assert result["changed"][0]["after"]["version"] == "2"
    assert result["candidate_package"]["license"] == "MIT"
    assert result["candidate_package"]["epoch"] == "0"
    assert result["vulnerability_review"] == "REQUIRED"
    assert result["deployment_clearance"] is False


def test_multiple_rpm_public_keys_are_preserved() -> None:
    raw = row("gpg-pubkey", "abcd") + row("gpg-pubkey", "ef01")
    report = PROBE["compare"](raw, raw + CANDIDATE)
    assert report["base_count"] == 2
    assert report["removed"] == report["changed"] == []


@pytest.mark.parametrize("raw", [
    "", "broken\n", row("same", "1") + row("same", "2"),
    row("test", "1").replace("(none)", "not-an-epoch"),
])
def test_bad_inventory_refused(raw: str) -> None:
    with pytest.raises(ValueError):
        PROBE["load_inventory"](raw)


@pytest.mark.parametrize("base, after", [
    (row("base", "1"), row("python3-grammalecte", "2.2.0")),
    (CANDIDATE, CANDIDATE + row("extra", "1")),
    (row("base", "1"), row("base", "1")),
])
def test_missing_wrong_or_preinstalled_candidate_refused(base: str, after: str) -> None:
    with pytest.raises(ValueError):
        PROBE["compare"](base, after)
