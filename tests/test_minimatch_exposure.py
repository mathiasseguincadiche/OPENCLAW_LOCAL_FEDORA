"""CA-612-01: the parts of the exposure check that need no installed OpenClaw."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import check_minimatch_exposure as exposure  # noqa: E402

from clawfedora.openclaw_config import build_openclaw_patch  # noqa: E402

EVIDENCE = ROOT / "docs/validation/evidence-npm-2026-12-29/minimatch-report.json"


def test_production_configuration_gives_no_pattern_and_no_way_to_write_one(tmp_path: Path) -> None:
    settings = exposure.configuration(build_openclaw_patch(ROOT, tmp_path))
    assert settings["pattern_settings"] == [] and settings["memory_off"]
    assert len(settings["roles"]) == 7 and not settings["roles_offering_a_forbidden_tool"]
    assert {"gateway", "write", "edit", "apply_patch", "exec", "process"} <= set(
        settings["tools_denied"])


@pytest.mark.parametrize("setting", [
    {"memory": {"search": {"extraPaths": [{"path": "x", "pattern": "**"}]}}},
    {"memory": {"search": {"excludePaths": ["**"]}}},
    {"agents": {"entries": {"chef-operations": {"memory": {"search": {"enabled": True}}}}}},
    {"plugins": {"allow": ["parallel", "file-transfer"]}},
    {"plugins": {"entries": {"file-transfer": {"enabled": True}}}},
    {"hooks": {"internal": {"entries": {}}}},
])
def test_every_setting_that_carries_a_pattern_is_found(setting: dict[str, object]) -> None:
    assert exposure.pattern_settings(setting)


def test_systemd_glob_check_sees_a_pattern_that_was_not_escaped() -> None:
    good = [{"file": "/srv/*/gateway.env", "written": "-/srv/\\*/gateway.env"},
            {"file": "/srv/%h/gateway.env", "written": "-/srv/%%h/gateway.env"}]
    assert exposure.systemd_paths(good) == []
    bad = [{"file": "/srv/*/gateway.env", "written": "-/srv/*/gateway.env"}]
    assert exposure.systemd_paths(bad) == ["/srv/*/gateway.env"]


def test_committed_evidence_matches_the_candidate() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    policy = json.loads((ROOT / "config/npm-tar8-candidate/policy.json").read_text())
    lock = json.loads((ROOT / "config/npm-tar8-candidate/package-lock.json").read_text())
    live = report["gateway"]
    assert live["candidate"]["lock_sha256"] == policy["candidate"]["lock_sha256"]
    assert report["minimatch"] == lock["packages"]["node_modules/minimatch"]["version"]
    assert report["failures"] == [] and report["systemd_glob_wrong"] == []
    assert len(live["verdicts"]) == 7 and set(live["verdicts"].values()) == {"PASS"}
    assert report["scope"]["physical"] == "NOT_RUN"
    assert "/tmp/g05" not in raw and "/home/" not in raw and "/var/" not in raw


def test_review_names_the_exact_evidence() -> None:
    review = (ROOT / "docs/audits/2026-12-29/README.md").read_text(encoding="utf-8")
    assert hashlib.sha256(EVIDENCE.read_bytes()).hexdigest() in review


def test_only_openclaw_uses_the_copy_that_keeps_the_advisories() -> None:
    packages = json.loads(
        (ROOT / "config/npm-tar8-candidate/package-lock.json").read_text())["packages"]
    copies = {path for path in packages if path.endswith("node_modules/minimatch")}
    assert copies == {"node_modules/minimatch", "node_modules/npm/node_modules/minimatch"}
    users = {path for path, item in packages.items()
             if not f"{path}/".startswith("node_modules/npm/")
             and "minimatch" in {**item.get("dependencies", {}), **item.get("peerDependencies", {}),
                                 **item.get("optionalDependencies", {})}}
    assert users == {"node_modules/openclaw"}
