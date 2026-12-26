from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from clawfedora import night_watch

ROOT = Path(__file__).resolve().parents[1]


def _clock() -> datetime:
    return datetime(2026, 12, 10, 3, 30, tzinfo=UTC)


def _fetch_latest(versions: dict[str, str]) -> night_watch.Fetch:
    def fetch(url: str) -> dict[str, Any]:
        if "ollama" in url and "github" in url:
            return {"tag_name": "v" + versions["ollama"]}
        name = "parallel" if "parallel" in url else "openclaw"
        return {"version": versions[name]}
    return fetch


def test_offline_report_reads_only_pins_and_disk(tmp_path: Path) -> None:
    report = night_watch.collect(ROOT, tmp_path, run=lambda _cmd: "", clock=_clock)
    assert report["online"] is False
    assert {row["status"] for row in report["versions"]} == {"NOT_CHECKED_ONLINE"}
    assert report["milestones"] == []
    assert report["generated_at"] == "2026-12-10T03:30:00+00:00"
    assert list(tmp_path.iterdir()) == []



def test_real_version_probe_uses_requested_runtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    other = tmp_path / "default"
    runtime = tmp_path / "requested"
    runtime.mkdir()
    blocked = other / "state/openclaw/.env"
    blocked.parent.mkdir(parents=True)
    blocked.write_text("GH_TOKEN=fictitious\n")
    monkeypatch.setenv("OPENCLAW_LOCAL_FEDORA_ROOT", str(other))
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(night_watch.shutil, "which", lambda cmd: f"/fake/{cmd}")

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(kwargs)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(night_watch.subprocess, "run", run)
    night_watch.collect(ROOT, runtime, clock=_clock)
    assert calls[0]["env"]["OPENCLAW_STATE_DIR"] == str(runtime / "state/openclaw")
    assert calls[0]["cwd"] == "/"
    assert calls[1]["env"] is None
    calls.clear()
    requested_env = runtime / "state/openclaw/.env"
    requested_env.parent.mkdir(parents=True)
    requested_env.symlink_to(runtime / "absent")
    with pytest.raises(ValueError, match=".env non autorisé") as exc:
        night_watch.collect(ROOT, runtime, clock=_clock)
    assert str(requested_env) in str(exc.value)
    assert not calls

def test_newer_release_and_installed_drift_need_attention(tmp_path: Path) -> None:
    def run(command: list[str]) -> str:
        return "ollama version is 0.1.0" if command[0] == "ollama" else ""

    report = night_watch.collect(
        ROOT, tmp_path, online=True, run=run, clock=_clock,
        fetch=_fetch_latest({"openclaw": "2099.1.1", "parallel": "2026.1.1", "ollama": "0.1.0"}),
    )
    status = {row["component"]: row["status"] for row in report["versions"]}
    assert status == {
        "openclaw": "UPDATE_AVAILABLE",
        "parallel": "UP_TO_DATE",
        "ollama": "INSTALLED_DIFFERS_FROM_PIN",
    }
    assert report["verdict"] == "ATTENTION"
    assert "version:openclaw:UPDATE_AVAILABLE" in report["attention"]


def test_registry_failure_is_reported_not_raised(monkeypatch: pytest.MonkeyPatch,
                                                 tmp_path: Path) -> None:
    # The disk of the machine running the tests must not decide the verdict.
    monkeypatch.setattr(night_watch.shutil, "disk_usage",
                        lambda _p: type("U", (), {"total": 100, "free": 50})())

    def fetch(_url: str) -> dict[str, Any]:
        raise OSError("réseau coupé")

    report = night_watch.collect(ROOT, tmp_path, online=True, fetch=fetch,
                                 run=lambda _cmd: "", clock=_clock)
    assert {row["status"] for row in report["versions"]} == {"LATEST_UNKNOWN"}
    assert report["verdict"] == "OK"


def test_low_disk_is_flagged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(night_watch.shutil, "disk_usage",
                        lambda _p: type("U", (), {"total": 100, "free": 3})())
    report = night_watch.collect(ROOT, tmp_path, run=lambda _cmd: "", clock=_clock)
    assert report["disk"]["status"] == "CRITICAL"
    assert "disk:CRITICAL" in report["attention"]


def test_unreadable_project_evidence_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from clawfedora import milestone_evidence

    project = tmp_path / "projects" / "boreal"
    project.mkdir(parents=True)
    (project / "project.json").write_text("{}", encoding="utf-8")
    (tmp_path / "projects" / "notes.txt").write_text("", encoding="utf-8")

    def broken(_project: Path, **_kwargs: Any) -> dict[str, Any]:
        raise ValueError("preuve modifiée ou corrompue")

    monkeypatch.setattr(milestone_evidence, "report", broken)
    report = night_watch.collect(ROOT, tmp_path, run=lambda _cmd: "", clock=_clock)
    assert report["milestones"] == [
        {"project_id": "boreal", "status": "ERROR", "reason": "preuve modifiée ou corrompue"}
    ]
    monkeypatch.setattr(milestone_evidence, "report", lambda _p, **_k: {
        "total": 3, "milestones": [{"to_requalify": 1}, {"to_requalify": 0}],
    })
    rows = night_watch.collect(ROOT, tmp_path, run=lambda _cmd: "", clock=_clock)["milestones"]
    assert rows == [{"project_id": "boreal", "evidence": 3, "to_requalify": 1,
                     "status": "REQUALIFY"}]


def test_reports_are_rotated(tmp_path: Path) -> None:
    directory = tmp_path / "state" / "night-watch"
    directory.mkdir(parents=True)
    for day in range(1, 20):
        (directory / f"2026-11-{day:02d}.json").write_text("{}", encoding="utf-8")
    report = night_watch.collect(ROOT, tmp_path, run=lambda _cmd: "", clock=_clock)
    path = night_watch.write_report(tmp_path, report)
    assert path.name == "2026-12-10.json"
    assert json.loads((directory / "latest.json").read_text())["verdict"] == report["verdict"]
    assert len(list(directory.glob("????-??-??.json"))) == night_watch.REPORTS_KEPT


def test_openclaw_scheduler_stays_disabled_and_timer_is_dry_run_by_default(
    tmp_path: Path,
) -> None:
    from clawfedora.openclaw_config import build_openclaw_patch

    assert build_openclaw_patch(ROOT, tmp_path)["cron"] == {"enabled": False}
    script = (ROOT / "scripts/linux/25_night_watch.sh").read_text(encoding="utf-8")
    assert "Persistent=true" in script and "OnCalendar=*-*-* 03:30" in script
    assert "openclaw agent" not in script and "--apply" in script
    completed = subprocess.run(
        ["bash", str(ROOT / "scripts/linux/25_night_watch.sh"), "install"],
        capture_output=True, text=True, check=False,
    )
    if completed.returncode == 2 and "pas root" in completed.stderr:
        pytest.skip("le script refuse root, comme prévu")
    assert "DRY_RUN=PASS" in completed.stdout
