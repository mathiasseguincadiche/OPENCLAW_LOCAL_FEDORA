"""CA-612-01 and CA-612-03: the parts of the exposure check that need no installed OpenClaw."""
from __future__ import annotations

import hashlib
import json
import signal
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import check_minimatch_exposure as exposure  # noqa: E402

from clawfedora.openclaw_config import build_openclaw_patch  # noqa: E402

EVIDENCE = ROOT / "docs/validation/evidence-npm-2026-12-30/minimatch-report.json"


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


def test_committed_evidence_is_dynamic_fresh_and_complete() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    assert exposure.evidence_problems(report, exposure.inputs()) == []
    live = report["gateway"]
    policy = json.loads((ROOT / "config/npm-tar8-candidate/policy.json").read_text())
    lock = json.loads((ROOT / "config/npm-tar8-candidate/package-lock.json").read_text())
    assert live["candidate"]["lock_sha256"] == policy["candidate"]["lock_sha256"]
    assert report["minimatch"] == lock["packages"]["node_modules/minimatch"]["version"]
    assert report["failures"] == [] and report["systemd_glob_wrong"] == []
    assert set(live["verdicts"].values()) == {"PASS"}
    assert report["scope"]["physical"] == "NOT_RUN"
    assert "/tmp/g05" not in raw and "/home/" not in raw and "/var/" not in raw


def _report() -> Any:
    return json.loads(EVIDENCE.read_text(encoding="utf-8"))


def _failed(report: Any) -> list[str]:
    return [name for name, ok in exposure.assess(report["gateway"]).items() if not ok]


CHANGED = {"file": ["tools.allow"], "bytes_changed": True, "applied": []}


@pytest.mark.parametrize(("where", "value", "verdict"), [
    # CA-612-03: a change by an agent, by the daily device, or outside the expected write.
    (("phases", "agents", "chef-operations"), CHANGED, "configuration_unchanged_by_agents"),
    (("phases", "agents", "chef-operations"),
     {"file": [], "bytes_changed": False, "applied": ["appliedConfigHash"]},
     "configuration_unchanged_by_agents"),
    (("phases", "daily", "config.patch"), CHANGED, "configuration_unchanged_by_daily_device"),
    (("phases", "daily", "/config set"), CHANGED, "configuration_unchanged_by_daily_device"),
    (("daily", "slash_handled"), False, "configuration_unchanged_by_daily_device"),
    (("phases", "administrator", "file"), [*exposure.ADMINISTRATOR_CHANGES, "tools.allow"],
     "administrator_changes_only_what_is_expected"),
    (("phases", "after_administrator"), CHANGED, "not_compiled_even_then"),
    # A refusal that is not respected.
    (("daily", "refusals", "config.apply"), {"ok": True, "message": ""}, "daily_device_refused"),
    (("turns", "chef-operations", "tool_answer"), "configuration écrite", "agents_refused"),
    (("turns", "chef-operations", "tool_answer"), None, "agents_refused"),
    # The affected pattern compiled.
    (("patterns_seen",), [["read-file", 2, exposure.CRAFTED]],
     "no_pattern_at_the_affected_level"),
    (("patterns_after_administrator",), [["read-file", 2, "x"]], "not_compiled_even_then"),
    # An interrupted run, then each cleaning defect.
    (("status",), "INTERRUPTED", "run_complete"),
    (("cleanup", "gateway", "group_empty"), False, "cleaned_up"),
    (("cleanup", "gateway", "forced_kill"), True, "cleaned_up"),
    (("cleanup", "gateway_port_listeners_after_stop"), ["127.0.0.1"], "cleaned_up"),
    (("cleanup", "fake_ollama_listeners_after_stop"), ["127.0.0.1"], "cleaned_up"),
    (("cleanup", "runtime_removed"), False, "cleaned_up"),
])
def test_each_dynamic_defect_is_refused(where: tuple[str, ...], value: Any, verdict: str) -> None:
    report = _report()
    place = report["gateway"]
    for key in where[:-1]:
        place = place[key]
    assert place[where[-1]] != value
    place[where[-1]] = value
    assert _failed(report) == [verdict]
    assert verdict in exposure.evidence_problems(report, exposure.inputs())


@pytest.mark.parametrize("missing", [
    "roles", "turns", "phases", "daily", "administrator", "patterns_seen", "cleanup", "status",
    "patterns_after_administrator", "turn_after_administrator", "witness_control"])
def test_a_missing_measure_is_a_failure(missing: str) -> None:
    report = _report()
    del report["gateway"][missing]
    assert _failed(report)


def test_a_static_success_is_never_a_dynamic_one() -> None:
    report = _report()
    report["gateway"] = "NOT_RUN"
    assert exposure.evidence_problems(report, exposure.inputs()) == ["résultat dynamique absent"]


@pytest.mark.parametrize("key", [
    "openclaw", "candidate_lock_sha256", "production_configuration_sha256"])
def test_stale_evidence_is_named(key: str) -> None:
    current = {**exposure.inputs(), key: "autre"}
    assert exposure.evidence_problems(_report(), current) == [f"preuve périmée : {key}"]
    current = exposure.inputs()
    current["files"]["plugins/clawfedora-toolkit/index.mjs"] = "autre"
    assert exposure.evidence_problems(_report(), current) == [
        "preuve périmée : files.plugins/clawfedora-toolkit/index.mjs"]


def test_changes_name_the_exact_place() -> None:
    assert exposure.changes({"a": {"b": 1, "c": [1]}}, {"a": {"b": 1, "c": [1]}}) == []
    assert exposure.changes({"a": {"b": 1}}, {"a": {"b": 2, "d": None}, "e": 1}) == [
        "a.b", "a.d", "e"]


@pytest.mark.parametrize("cause", ["error", "SIGTERM"])
def test_an_interrupted_run_is_reported_and_refused(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cause: str) -> None:
    import probe_native_surfaces as probe

    def stop(_cli: str, _report: Any, _cleanup: Any, runtimes: list[Path]) -> None:
        runtimes.append(tmp_path)
        if cause == "SIGTERM":
            signal.raise_signal(signal.SIGTERM)
        raise RuntimeError(f"Gateway perdu dans {tmp_path}")

    saved = {number: signal.getsignal(number) for number in (signal.SIGALRM, signal.SIGTERM)}
    monkeypatch.setattr(probe, "preflight", lambda cli: (cli, {}))
    monkeypatch.setattr(exposure, "_live", stop)
    try:
        report = exposure.live("openclaw")
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)
    assert report["status"] == "INTERRUPTED" and str(tmp_path) not in report["error"]
    assert ("SIGTERM" in report["error"]) is (cause == "SIGTERM")
    assert report["cleanup"]["runtime_removed"] is False
    verdicts = exposure.assess(report)
    assert not any(verdicts.values())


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
