"""Weekly dependency audit: new serious advisories fail, reviewed residuals pass until expiry.

Synthetic reports only: no network, no npm or pip-audit run.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import runpy
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
audit = runpy.run_path(str(ROOT / "scripts/validation/check_dependency_audit.py"))
TODAY = dt.date(2026, 11, 3)
LEGACY_EXCEPTIONS = ROOT / "docs/audits/2026-12-04/legacy-npm-exceptions.json"


def npm_report(*vias: dict[str, Any]) -> dict[str, Any]:
    return {"metadata": {"vulnerabilities": {}},
            "vulnerabilities": {"pkg": {"via": [*vias, "aggregate-name"]}}}


def via(advisory: str, severity: str, name: str = "undici") -> dict[str, Any]:
    return {"url": f"https://github.com/advisories/{advisory}", "severity": severity,
            "name": name, "title": "titre"}


def run(
    tmp_path: Path, ecosystem: str, report: Any, today: dt.date = TODAY,
    *, historical: bool = False,
) -> int:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    args = [ecosystem, str(path), "--today", today.isoformat()]
    if historical:
        args.extend(["--exceptions", str(LEGACY_EXCEPTIONS)])
    return int(audit["main"](args))


def test_the_reviewed_undici_residual_passes_until_its_expiry(tmp_path: Path) -> None:
    report = npm_report(via("GHSA-xjj6-f33q-929c", "high"), via("GHSA-3g3m-2fjr-6pw4", "moderate"))
    assert run(tmp_path, "npm", report, historical=True) == 0
    # Expired historical exception: re-review required.
    assert run(tmp_path, "npm", report, dt.date(2027, 2, 2), historical=True) == 1


PICOMATCH_ADVISORY = "GHSA-fc5q-39xc-vjpf"
PICOMATCH_BUNDLE = "node_modules/npm/node_modules/tinyglobby/node_modules/picomatch"
PICOMATCH_EXPIRY = dt.date(2026, 12, 17)


def test_only_the_reviewed_picomatch_copy_passes_until_expiry(tmp_path: Path) -> None:
    report = npm_report(via(PICOMATCH_ADVISORY, "high", "picomatch"))
    entry = report["vulnerabilities"].pop("pkg")
    report["vulnerabilities"]["picomatch"] = entry
    # No evidence of the vulnerable occurrence location.
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY, historical=True) == 1
    entry["nodes"] = [PICOMATCH_BUNDLE, "node_modules/picomatch"]
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY, historical=True) == 1  # extra affected copy
    entry["nodes"] = [PICOMATCH_BUNDLE]
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY, historical=True) == 0
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY + dt.timedelta(days=1), historical=True) == 1
    entry["via"][0]["severity"] = "critical"
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY, historical=True) == 1


@pytest.mark.parametrize(("parent", "version", "bundled"), [
    ("12.2.3", "4.0.5", True),
    ("12.2.1", "4.0.7", True),
    ("12.2.1", "4.0.5", False),
])
def test_picomatch_exception_is_bound_to_locked_versions_and_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parent: str, version: str, bundled: bool,
) -> None:
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"packages": {
        "node_modules/npm": {"version": parent},
        PICOMATCH_BUNDLE: {"version": version, "inBundle": bundled},
    }}))
    monkeypatch.setitem(audit["main"].__globals__, "NPM_LOCK", lock)
    report = npm_report(via(PICOMATCH_ADVISORY, "high", "picomatch"))
    report["vulnerabilities"]["picomatch"] = {
        **report["vulnerabilities"].pop("pkg"), "nodes": [PICOMATCH_BUNDLE],
    }
    assert run(tmp_path, "npm", report, PICOMATCH_EXPIRY, historical=True) == 1


def test_a_new_high_or_critical_npm_advisory_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "npm", npm_report(via("GHSA-aaaa-bbbb-cccc", "critical", "zod"))) == 1
    assert "NOUVEAU critical GHSA-aaaa-bbbb-cccc zod" in capsys.readouterr().out


def test_moderate_advisories_are_reported_without_failing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "npm", npm_report(via("GHSA-mmmm-nnnn-oooo", "moderate"))) == 0
    assert "INFO moderate GHSA-mmmm-nnnn-oooo" in capsys.readouterr().out


def test_the_highest_severity_of_an_advisory_wins(tmp_path: Path) -> None:
    report = npm_report(via("GHSA-dddd-eeee-ffff", "moderate"), via("GHSA-dddd-eeee-ffff", "high"))
    assert run(tmp_path, "npm", report) == 1
    unknown = npm_report(via("GHSA-gggg-hhhh-iiii", "surprise"))
    assert run(tmp_path, "npm", unknown) == 1  # an unknown severity is never under-rated


def test_every_python_advisory_fails_unless_reviewed(tmp_path: Path) -> None:
    clean = {"dependencies": [{"name": "pypdf", "version": "6.21.4", "vulns": []}]}
    assert run(tmp_path, "python", clean) == 0
    vulnerable = {"dependencies": [{"name": "pypdf", "version": "6.21.2", "vulns": [
        {"id": "PYSEC-2026-1", "fix_versions": ["6.21.4"], "aliases": []}]}]}
    assert run(tmp_path, "python", vulnerable) == 1


@pytest.mark.parametrize("report", [{}, {"vulnerabilities": []}, "texte", None])
def test_an_unreadable_report_fails_closed(tmp_path: Path, report: Any) -> None:
    assert run(tmp_path, "npm", report) == 2
    assert run(tmp_path, "python", report) == 2


# The only active waiver: allowed by the owner on 2026-12-28 (docs/audits/2026-12-28), Python
# only, documented and short-lived. No npm waiver may ever be active (quarantine gate).
ACTIVE_WAIVERS = {("python", "CVE-2026-137940")}


def _active_waivers_are_reviewed_python_only() -> bool:
    active = audit["load_exceptions"]()
    return set(active) == ACTIVE_WAIVERS and all(
        item["ecosystem"] == "python" and (ROOT / item["doc"]).is_file()
        and (dt.date.fromisoformat(item["expires"])
             - dt.date.fromisoformat(item["reviewed"])).days <= 31
        for item in active.values())


def test_the_pillow_waiver_ends_on_the_date_the_owner_allowed(tmp_path: Path) -> None:
    """Changing this date takes a new written decision: nothing renews it."""
    assert audit["load_exceptions"]()[("python", "CVE-2026-137940")]["expires"] == "2027-01-19"
    report = {"dependencies": [{"name": "pillow", "version": "13.0.0", "vulns": [
        {"id": "CVE-2026-137940", "fix_versions": [], "aliases": ["GHSA-rr9w-vmjp-9cg9"]}]}]}
    assert run(tmp_path, "python", report, dt.date(2027, 1, 19)) == 0
    assert run(tmp_path, "python", report, dt.date(2027, 1, 20)) == 1
    report["dependencies"][0]["vulns"][0]["id"] = "CVE-2026-999999"
    report["dependencies"][0]["vulns"][0]["aliases"] = []
    assert run(tmp_path, "python", report, dt.date(2027, 1, 19)) == 1  # this advisory only


def test_the_exception_file_is_complete_and_dated() -> None:
    assert _active_waivers_are_reviewed_python_only()
    exceptions = audit["load_exceptions"](LEGACY_EXCEPTIONS)
    historical = {
        "GHSA-xjj6-f33q-929c", "GHSA-2m5v-pch6-74hx", "GHSA-qrxm-fqhp-jwvm",
        "GHSA-fc5q-39xc-vjpf",
    }
    ordinary = {key[1] for key, item in exceptions.items() if not item.get("deployment_blocked")}
    assert ordinary == historical
    for item in exceptions.values():
        assert (ROOT / item["doc"]).is_file()
        assert dt.date.fromisoformat(item["expires"]) > dt.date.fromisoformat(item["reviewed"])


def test_the_weekly_audit_is_configured_and_no_robot_opens_updates() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/dependency-audit.yml").read_text(encoding="utf-8")
    )
    triggers = workflow[True] if True in workflow else workflow["on"]  # YAML reads "on" as True
    assert "schedule" in triggers and "workflow_dispatch" in triggers
    assert triggers["push"] == {"branches": ["main"]}
    assert triggers["pull_request"] == {"branches": ["main"]}
    for job in ("npm", "python"):
        evidence = workflow["jobs"][job]["steps"][-1]
        assert evidence["if"] == "always()"
        assert evidence["with"]["retention-days"] == 7
        assert evidence["uses"].startswith("actions/upload-artifact@")
    assert workflow["permissions"] == {"contents": "read"}
    text = (ROOT / ".github/workflows/dependency-audit.yml").read_text(encoding="utf-8")
    assert "check_npm_tar8_policy.py" in text and "check_dependency_audit.py python" in text
    assert "--code-only" not in text
    assert "pip-audit==" in text
    # Decided by Mathias on 26 December 2026: updates are made on demand, not by a robot.
    # The weekly audit above still reports a new security advisory.
    for name in ("dependabot.yml", "dependabot.yaml"):
        assert not (ROOT / ".github" / name).exists()
    # CodeQL init and analyze steps must always share one version.
    codeql = (ROOT / ".github/workflows/codeql.yml").read_text(encoding="utf-8")
    assert len(set(re.findall(r"github/codeql-action/\w+@([0-9a-f]{40})", codeql))) == 1
    assert not (ROOT / "config/python-speech-constraints.txt").exists()


def test_an_artifact_listed_by_several_locks_is_reported_once() -> None:
    vuln = {"id": "PYSEC-2026-3447", "fix_versions": ["83.0.0"], "aliases": []}
    report = {"dependencies": [
        {"name": "setuptools", "version": "80.9.0", "vulns": [vuln]},
        {"name": "setuptools", "version": "80.9.0", "vulns": [vuln]},
    ]}
    assert len(audit["python_advisories"](report)) == 1


def test_the_build_backend_no_longer_carries_the_audited_advisories() -> None:
    constraints = (ROOT / "config/python-build-constraints.txt").read_text(encoding="utf-8")
    assert "setuptools==84.2.1" in constraints and "wheel==" not in constraints


QUARANTINED_TAR = "GHSA-25mm-r35j-6hgm"
TAR_BUNDLE = "node_modules/npm/node_modules/tar"


@pytest.mark.parametrize("advisory", [
    QUARANTINED_TAR, "GHSA-9hmx-4f52-v64x", "GHSA-xm6h-2993-3ch9",
])
def test_tar_quarantine_is_code_only_and_never_waives_extra_copies(
    tmp_path: Path, advisory: str,
) -> None:
    report = npm_report(via(advisory, "high", "tar"))
    entry = report["vulnerabilities"].pop("pkg")
    report["vulnerabilities"]["tar"] = entry
    entry["nodes"] = [TAR_BUNDLE]
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    args = ["npm", str(path), "--today", "2026-12-02", "--exceptions", str(LEGACY_EXCEPTIONS)]
    assert audit["main"](args) == 1
    assert audit["main"]([*args, "--code-only"]) == 0
    entry["nodes"].append("node_modules/tar")
    path.write_text(json.dumps(report))
    assert audit["main"]([*args, "--code-only"]) == 1
    entry["nodes"] = [TAR_BUNDLE]
    entry["via"][0]["severity"] = "critical"
    path.write_text(json.dumps(report))
    assert audit["main"]([*args, "--code-only"]) == 1
    entry["via"][0]["severity"] = "high"
    path.write_text(json.dumps(report))
    assert audit["main"]([
        "npm", str(path), "--today", "2026-12-10", "--code-only",
        "--exceptions", str(LEGACY_EXCEPTIONS),
    ]) == 1


def test_only_the_approved_candidate_can_clear_quarantine(tmp_path: Path) -> None:
    gate = runpy.run_path(str(ROOT / "scripts/validation/check_runtime_quarantine.py"))
    # 29 Dec 2026: a new lock (tar, glob, minimatch, postcss-selector-parser in npm). The
    # approval of the previous delivery does not cover it; Mathias decides again.
    assert gate["blocked"](ROOT)
    shutil.copytree(ROOT / "config", tmp_path / "config")
    record = tmp_path / "config/npm-tar8-candidate/policy.json"
    data = json.loads(record.read_text())
    data["deployment_approved"] = False
    record.write_text(json.dumps(data))
    assert gate["blocked"](tmp_path)
    data["deployment_approved"] = True
    # A release built from another lock: approving it covers nothing here.
    data["release"]["lock_sha256"] = "0" * 64
    record.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="unapproved candidate policy"):
        gate["blocked"](tmp_path)
    data["release"]["lock_sha256"] = data["candidate"]["lock_sha256"]
    record.write_text(json.dumps(data))
    assert not gate["blocked"](tmp_path)
    assert _active_waivers_are_reviewed_python_only()
    entries = audit["load_exceptions"](LEGACY_EXCEPTIONS)
    quarantined = [item for item in entries.values() if item.get("deployment_blocked")]
    assert len(quarantined) == 19
    assert all(item["npm_bundle"]["path"] == TAR_BUNDLE for item in quarantined)
    for name in (
        "06_install.sh", "18_npm_closure.sh", "15_verified_installer.sh",
        "03_configure_openclaw.sh", "09_repair.sh", "11_daily_profile.sh", "12_upgrade.sh",
    ):
        text = (ROOT / "scripts/linux" / name).read_text()
        assert "check_runtime_quarantine.py" in text


def test_revoked_approval_and_reintroduced_waivers_block(tmp_path: Path) -> None:
    gate = runpy.run_path(str(ROOT / "scripts/validation/check_runtime_quarantine.py"))
    shutil.copytree(ROOT / "config", tmp_path / "config")
    record = tmp_path / "config/npm-tar8-candidate/policy.json"
    data = json.loads(record.read_text())
    data["deployment_approved"] = False
    record.write_text(json.dumps(data))
    assert gate["blocked"](tmp_path)
    data["deployment_approved"] = True
    data["release"]["lock_sha256"] = data["candidate"]["lock_sha256"]
    record.write_text(json.dumps(data))
    shutil.copyfile(LEGACY_EXCEPTIONS, tmp_path / "config/dependency_audit_exceptions.json")
    assert gate["blocked"](tmp_path)


def test_old_tar_and_undici_advisories_have_no_active_waivers(tmp_path: Path) -> None:
    assert run(tmp_path, "npm", npm_report(via(QUARANTINED_TAR, "high", "tar"))) == 1
    assert run(tmp_path, "npm", npm_report(via("GHSA-xjj6-f33q-929c", "high"))) == 1


def _locked_python_report() -> dict[str, Any]:
    lock = runpy.run_path(str(ROOT / "scripts/validation/check_python_lock.py"))
    identities = {
        (name, version)
        for file in ("python-runtime-constraints.txt", "python-build-constraints.txt")
        for name, version in lock["constraints"](ROOT / "config" / file).items()
    }
    return {"dependencies": [
        {"name": name, "version": version, "vulns": []}
        for name, version in sorted(identities)
    ]}


def _run_locked(tmp_path: Path, report: Any, code: int) -> int:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return int(audit["main"]([
        "python", str(path), "--locked-root", str(ROOT), "--scanner-exit-code", str(code),
    ]))


def test_locked_audit_checks_all_production_and_build_identities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    report = _locked_python_report()
    assert len(report["dependencies"]) == 26
    assert _run_locked(tmp_path, report, 0) == 0
    assert "PYTHON_AUDIT_COVERAGE=PASS identities=26" in capsys.readouterr().out
    report["dependencies"][0]["vulns"] = [{"id": "PYSEC-SYNTHETIC", "fix_versions": []}]
    assert _run_locked(tmp_path, report, 1) == 1
    assert _run_locked(tmp_path, report, 0) == 2


@pytest.mark.parametrize("damage", [
    "empty", "missing", "extra", "wrong_version", "skipped", "missing_vulns",
    "null_vulns", "bad_dependency", "bad_advisory", "missing_fix_versions",
    "contradictory_duplicate",
])
def test_locked_audit_refuses_partial_or_malformed_evidence(tmp_path: Path, damage: str) -> None:
    report = _locked_python_report()
    rows = report["dependencies"]
    first = rows[0]
    if damage == "empty":
        rows.clear()
    elif damage == "missing":
        rows.pop()
    elif damage == "extra":
        rows.append({"name": "unlocked", "version": "1.0", "vulns": []})
    elif damage == "wrong_version":
        first["version"] = "0.0.0"
    elif damage == "skipped":
        first["skip_reason"] = "unavailable"
    elif damage == "missing_vulns":
        first.pop("vulns")
    elif damage == "null_vulns":
        first["vulns"] = None
    elif damage == "bad_dependency":
        rows[0] = "invalid"
    elif damage == "bad_advisory":
        first["vulns"] = [{"id": "", "fix_versions": []}]
    elif damage == "missing_fix_versions":
        first["vulns"] = [{"id": "PYSEC-SYNTHETIC"}]
    else:
        rows.append({**first, "vulns": [{"id": "PYSEC-SYNTHETIC", "fix_versions": []}]})
    assert _run_locked(tmp_path, report, 0) == 2


@pytest.mark.parametrize("code", [1, 2, 127])
def test_clean_audit_cannot_mask_scanner_failure(tmp_path: Path, code: int) -> None:
    assert _run_locked(tmp_path, _locked_python_report(), code) == 2


def test_locked_audit_normalizes_names_without_losing_identity(tmp_path: Path) -> None:
    report = _locked_python_report()
    report["dependencies"][0]["name"] = report["dependencies"][0]["name"].upper().replace("-", "_")
    assert _run_locked(tmp_path, report, 0) == 0


def test_locked_coverage_options_must_be_used_together(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(_locked_python_report()))
    args = ["python", str(path)]
    assert audit["main"]([*args, "--locked-root", str(ROOT)]) == 2
    assert audit["main"]([*args, "--scanner-exit-code", "0"]) == 2


def test_ci_enforces_complete_python_audit_and_preserves_scanner_status() -> None:
    text = (ROOT / ".github/workflows/dependency-audit.yml").read_text()
    assert "pip-audit --strict --disable-pip --no-deps" in text
    assert "|| audit_rc=$?" in text
    assert '--locked-root "$PWD" --scanner-exit-code "$audit_rc"' in text
    assert "set +e" not in text
