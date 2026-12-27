from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_ollama_pin_never_accepts_a_neighbor_version() -> None:
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; claw_extract_ollama_version "$2"',
            "bash",
            str(ROOT / "scripts/linux/lib/runtime.sh"),
            "ollama version is 0.40.190",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0 and result.stdout.strip() == "0.40.190"
    assert result.stdout.strip() != "0.40.19"


def test_upgrade_dry_run_makes_no_runtime_changes(tmp_path: Path) -> None:
    runtime = tmp_path / "absent"
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/linux/12_upgrade.sh")],
        env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0 and "UPGRADE_DRY_RUN=PASS" in result.stdout
    pins = yaml.safe_load((ROOT / "config/runtime_versions.yaml").read_text())
    expected = f'openclaw={pins["openclaw"]["version"]} ollama={pins["ollama"]["version"]}'
    assert expected in result.stdout and not runtime.exists()


def _operator_scripts(tmp_path: Path, *, quarantine: bool = False) -> Path:
    """Isolate upgrade ordering from real mounts, packages and services."""
    repo = tmp_path / "repo"
    scripts = repo / "scripts/linux"
    (scripts / "lib").mkdir(parents=True)
    (repo / "config").mkdir()
    for name in ("12_upgrade.sh", "lib/runtime.sh"):
        shutil.copy2(ROOT / "scripts/linux" / name, scripts / name)
    shutil.copy2(ROOT / "config/runtime_versions.yaml", repo / "config/runtime_versions.yaml")
    # Synthetic gate only in the isolated test repository. Never alter the real gate.
    gate = repo / "scripts/validation/check_runtime_quarantine.py"
    gate.parent.mkdir()
    gate.write_text(
        'print("RUNTIME_QUARANTINE=REFUSED"); raise SystemExit(2)\n'
        if quarantine else 'print("RUNTIME_QUARANTINE=NO_DECLARED_BLOCK")\n'
    )
    helper = repo / "src/clawfedora/storage.py"
    helper.parent.mkdir(parents=True)
    helper.write_text(
        'import os, sys\n'
        'if sys.argv[1] == "root": print(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])\n'
    )
    # Synthetic read-only host check; do not probe the CI runner as a Fedora PC.
    precheck = scripts / "19_preinstall_check.sh"
    precheck.write_text("#!/bin/bash\nexit 0\n")
    precheck.chmod(0o755)
    return scripts


@pytest.mark.skipif(os.geteuid() == 0, reason="operator script deliberately refuses root")
def test_upgrade_refuses_to_interrupt_worker(tmp_path: Path) -> None:
    scripts = _operator_scripts(tmp_path)
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    (runtime / ".openclaw-fedora-runtime").touch()
    with (runtime / "state/worker.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        result = subprocess.run(
            ["bash", str(scripts / "12_upgrade.sh"), "--apply"],
            env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)},
            capture_output=True,
            text=True,
        )
    assert result.returncode == 2 and "worker actif" in result.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="operator script deliberately refuses root")
@pytest.mark.parametrize(("precheck_status", "audit_status"), [(0, 0), (0, 9), (2, 0)])
def test_upgrade_checks_delivery_before_stopping_and_backs_up_before_install(
    tmp_path: Path, precheck_status: int, audit_status: int,
) -> None:
    scripts = _operator_scripts(tmp_path)
    log = tmp_path / "events"
    for name, text in {
        "19_preinstall_check.sh": (
            'echo precheck >> "$UPGRADE_TEST_LOG"\n'
            f"exit {precheck_status}\n"
        ),
        "18_npm_closure.sh": (
            'echo "$1" >> "$UPGRADE_TEST_LOG"\n'
            f'if [[ "$1" == --verify-candidate ]]; then exit {audit_status}; fi\n'
        ),
        "08_backup_restore.sh": 'echo backup >> "$UPGRADE_TEST_LOG"',
        "06_install.sh": 'echo install >> "$UPGRADE_TEST_LOG"; exit 7',
    }.items():
        path = scripts / name
        path.write_text("#!/bin/bash\n" + text + "\n")
        path.chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("systemctl", "sudo"):
        path = bin_dir / name
        path.write_text('#!/bin/bash\n[[ "$2" != show ]] || { echo LoadState=not-found; exit 0; }\n'
                        'echo "service $*" >> "$UPGRADE_TEST_LOG"\n')
        path.chmod(0o755)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / ".openclaw-fedora-runtime").touch()
    result = subprocess.run(
        ["bash", str(scripts / "12_upgrade.sh"), "--apply"],
        env={
            **os.environ,
            "PATH": str(bin_dir) + ":" + os.environ["PATH"],
            "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime),
            "UPGRADE_TEST_LOG": str(log),
        },
        capture_output=True,
        text=True,
    )
    events = log.read_text().splitlines()
    assert events[0] == "precheck"
    if precheck_status:
        assert events == ["precheck"] and result.returncode == precheck_status
        return
    assert events[:3] == ["precheck", "--check-prefix", "--verify-candidate"]
    if audit_status:
        assert len(events) == 3 and result.returncode == audit_status
        return
    assert "stop clawfedora-dashboard.service" in events[3]
    assert events.index("backup") < events.index("install")
    assert result.returncode == 7 and "UPGRADE_RESULT=FAIL" in result.stderr
    assert "stop ollama.service" in events[-1]


@pytest.mark.skipif(os.geteuid() == 0, reason="operator script deliberately refuses root")
def test_upgrade_quarantine_refuses_before_service_or_backup(tmp_path: Path) -> None:
    scripts = _operator_scripts(tmp_path, quarantine=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / ".openclaw-fedora-runtime").touch()
    log = tmp_path / "events"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("systemctl", "sudo"):
        path = bin_dir / name
        path.write_text('#!/bin/bash\necho unexpected >> "$UPGRADE_TEST_LOG"\n')
        path.chmod(0o755)
    for name in ("19_preinstall_check.sh", "08_backup_restore.sh", "06_install.sh"):
        path = scripts / name
        path.write_text('#!/bin/bash\necho unexpected >> "$UPGRADE_TEST_LOG"\n')
        path.chmod(0o755)
    result = subprocess.run(
        ["bash", str(scripts / "12_upgrade.sh"), "--apply"],
        env={
            **os.environ,
            "PATH": str(bin_dir) + ":" + os.environ["PATH"],
            "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime),
            "UPGRADE_TEST_LOG": str(log),
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "RUNTIME_QUARANTINE=REFUSED" in result.stdout
    assert not log.exists()


def test_upgrade_preview_refuses_missing_version_pin(tmp_path: Path) -> None:
    scripts = _operator_scripts(tmp_path)
    versions = scripts.parents[1] / "config/runtime_versions.yaml"
    source = versions.read_text()
    versions.write_text(source.replace('  version: "20', '  invalid: "20'))
    runtime = tmp_path / "runtime"
    result = subprocess.run(
        ["bash", str(scripts / "12_upgrade.sh")],
        env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert "UPGRADE_DRY_RUN=PASS" not in result.stdout
    assert "UPGRADE_PLAN" not in result.stdout
    assert not runtime.exists()


@pytest.mark.parametrize("arguments", [
    ["backup", "--unknown"],
    ["backup", "--output-dir"],
    ["backup", "--output-dir", "/tmp", "extra"],
    ["restore", "archive.tar.gz", "destination", "extra"],
])
def test_backup_restore_script_rejects_ambiguous_arguments(
    tmp_path: Path, arguments: list[str],
) -> None:
    scripts = _operator_scripts(tmp_path)
    shutil.copy2(ROOT / "scripts/linux/08_backup_restore.sh", scripts / "08_backup_restore.sh")
    runtime = tmp_path / "runtime"
    result = subprocess.run(
        ["bash", str(scripts / "08_backup_restore.sh"), *arguments],
        env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "Usage:" in result.stderr
    assert not runtime.exists()
