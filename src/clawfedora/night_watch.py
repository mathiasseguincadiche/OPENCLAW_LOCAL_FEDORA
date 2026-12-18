"""Read-only night watch: versions, disk space and milestone evidence to requalify.

Deterministic and model-free. It never upgrades, never writes into a project and never
launches an OpenClaw agent: OpenClaw's own scheduler stays disabled by contract
(``cron.enabled: false``), so a night run cannot start an agent with tools while nobody
watches. The only write is the report under ``state/night-watch`` when ``--write`` is given.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from clawfedora.agent_environment import AGENT_CWD
from clawfedora.core_config import openclaw_environment, resolve_runtime_root, root_contract
from clawfedora.project_common import write_json

REPORTS_KEPT = 14
DISK_WARN_RATIO = 0.15
DISK_CRITICAL_RATIO = 0.05
VERSION = re.compile(r"\d+\.\d+\.\d+")
REGISTRY = {
    "openclaw": "https://registry.npmjs.org/openclaw/latest",
    "parallel": "https://registry.npmjs.org/@openclaw/parallel-plugin/latest",
    "ollama": "https://api.github.com/repos/ollama/ollama/releases/latest",
}

Fetch = Callable[[str], dict[str, Any]]
Run = Callable[[list[str]], str]


def _fetch(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "clawfedora-night-watch"})
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - fixed https
        payload = json.loads(response.read(1_000_000))
    return payload if isinstance(payload, dict) else {}


def _run(command: list[str], *, runtime: Path) -> str:
    binary = shutil.which(command[0])
    if binary is None:
        return ""
    completed = subprocess.run(
        [binary, *command[1:]], capture_output=True, text=True, check=False, timeout=30,
        env=openclaw_environment(runtime) if command[0] == "openclaw" else None,
        cwd=AGENT_CWD if command[0] == "openclaw" else None,
    )
    return completed.stdout + completed.stderr


def _version(text: str) -> str | None:
    match = VERSION.search(text or "")
    return match.group(0) if match else None


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _versions(repo_root: Path, *, online: bool, fetch: Fetch, run: Run) -> list[dict[str, Any]]:
    pins = root_contract(repo_root, "runtime_versions.yaml")
    openclaw = pins.get("openclaw") or {}
    pinned = {
        "openclaw": str(openclaw.get("version", "")),
        "parallel": str(((openclaw.get("plugins") or {}).get("parallel") or {}).get("version", "")),
        "ollama": str((pins.get("ollama") or {}).get("version", "")),
    }
    installed = {
        "openclaw": _version(run(["openclaw", "--version"])),
        "parallel": None,
        "ollama": _version(run(["ollama", "--version"])),
    }
    rows = []
    for name, pin in pinned.items():
        latest: str | None = None
        if online:
            try:
                payload = fetch(REGISTRY[name])
                latest = _version(str(payload.get("version") or payload.get("tag_name") or ""))
            except (OSError, ValueError):
                latest = None
        local = installed[name]
        if local is not None and local != pin:
            status = "INSTALLED_DIFFERS_FROM_PIN"
        elif latest is not None and _key(latest) > _key(pin):
            status = "UPDATE_AVAILABLE"
        elif online and latest is None:
            status = "LATEST_UNKNOWN"
        else:
            status = "UP_TO_DATE" if online else "NOT_CHECKED_ONLINE"
        rows.append({
            "component": name, "pinned": pin, "installed": local,
            "latest": latest, "status": status,
        })
    return rows


def _disk(runtime: Path) -> dict[str, Any]:
    target = runtime if runtime.exists() else runtime.parent
    usage = shutil.disk_usage(target)
    ratio = usage.free / usage.total if usage.total else 0.0
    status = (
        "CRITICAL" if ratio < DISK_CRITICAL_RATIO else
        "WARN" if ratio < DISK_WARN_RATIO else "OK"
    )
    return {
        "path": str(target), "free_gib": round(usage.free / 1024**3, 1),
        "free_ratio": round(ratio, 3), "status": status,
    }


def _milestones(runtime: Path) -> list[dict[str, Any]]:
    from clawfedora import milestone_evidence

    rows: list[dict[str, Any]] = []
    projects = runtime / "projects"
    if not projects.is_dir():
        return rows
    for project in sorted(projects.iterdir()):
        if not (project / "project.json").is_file() or project.is_symlink():
            continue
        try:
            summary = milestone_evidence.report(project)
        except (ValueError, OSError, KeyError, RuntimeError) as exc:
            rows.append({"project_id": project.name, "status": "ERROR", "reason": str(exc)})
            continue
        to_requalify = sum(int(row["to_requalify"]) for row in summary["milestones"])
        rows.append({
            "project_id": project.name, "evidence": summary["total"],
            "to_requalify": to_requalify,
            "status": "REQUALIFY" if to_requalify else "OK",
        })
    return rows


def collect(
    repo_root: Path, runtime: Path, *, online: bool = False,
    fetch: Fetch = _fetch, run: Run | None = None, clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    """Build the night report. Pure reads: nothing is upgraded, repaired or launched."""
    moment = (clock or (lambda: datetime.now(UTC)))()
    versions = _versions(
        repo_root, online=online, fetch=fetch,
        run=partial(_run, runtime=runtime) if run is None else run,
    )
    disk = _disk(runtime)
    milestones = _milestones(runtime)
    attention = [
        *(f"version:{row['component']}:{row['status']}" for row in versions
          if row["status"] in {"INSTALLED_DIFFERS_FROM_PIN", "UPDATE_AVAILABLE"}),
        *([f"disk:{disk['status']}"] if disk["status"] != "OK" else []),
        *(f"project:{row['project_id']}:{row['status']}" for row in milestones
          if row["status"] != "OK"),
    ]
    return {
        "schema_version": 1,
        "generated_at": moment.isoformat(timespec="seconds"),
        "online": online,
        "verdict": "ATTENTION" if attention else "OK",
        "attention": attention,
        "versions": versions,
        "disk": disk,
        "milestones": milestones,
        "scope": "veille en lecture seule : aucune mise à jour, aucun agent, aucune écriture projet",
    }


def write_report(runtime: Path, report: dict[str, Any]) -> Path:
    directory = runtime / "state" / "night-watch"
    day = str(report["generated_at"])[:10]
    path = directory / f"{day}.json"
    write_json(path, report)
    write_json(directory / "latest.json", report)
    dated = sorted(p for p in directory.glob("????-??-??.json") if p.is_file())
    for old in dated[:-REPORTS_KEPT]:
        old.unlink()
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="clawfedora-night-watch",
        description="Veille de nuit en lecture seule : versions, disque, preuves à requalifier",
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--online", action="store_true",
                        help="comparer aussi aux dernières versions publiées")
    parser.add_argument("--write", action="store_true",
                        help="enregistrer le rapport sous state/night-watch")
    args = parser.parse_args(argv)
    try:
        runtime = resolve_runtime_root(str(args.runtime_root) if args.runtime_root else None)
        report = collect(args.root, runtime, online=args.online)
        if args.write:
            report["written_to"] = str(write_report(runtime, report))
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"status": "REFUSED", "reason": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"NIGHT_WATCH={report['verdict']} attention={len(report['attention'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
