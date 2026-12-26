from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from clawfedora.core_config import root_contract

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_shell_entrypoints_are_strict() -> None:
    for path in (
        "menu.sh",
        "scripts/linux/00_bootstrap.sh",
        "scripts/linux/01_audit_host.sh",
        "scripts/linux/02_deploy_agents.sh",
        "scripts/linux/03_configure_openclaw.sh",
        "scripts/linux/04_check_hardware.sh",
        "scripts/linux/05_provision_models.sh",
        "scripts/linux/06_install.sh",
        "scripts/linux/07_health.sh",
        "scripts/linux/08_backup_restore.sh",
        "scripts/linux/09_repair.sh",
        "scripts/linux/10_uninstall.sh",
        "scripts/linux/11_daily_profile.sh",
        "scripts/linux/12_upgrade.sh",
        "scripts/linux/15_verified_installer.sh",
        "scripts/linux/lib/runtime.sh",
    ):
        text = _read(path)
        assert "set -Eeuo pipefail" in text, path


def test_bootstrap_is_dry_run_by_default_and_does_not_weaken_security() -> None:
    text = _read("scripts/linux/00_bootstrap.sh")
    assert "APPLY=0" in text
    assert "--apply" in text
    assert "getenforce" in text
    assert "firewalld" in text
    assert "policycoreutils-python-utils" in text
    assert '"$RUNTIME_ROOT/state"' in text
    assert '"$RUNTIME_ROOT/backups"' in text
    lower_text = text.lower()
    forbidden = (
        "setenforce 0",
        "selinux=0",
        "--nogpgcheck",
        "chmod 777",
        "firewall-cmd --permanent --disable",
    )
    for marker in forbidden:
        assert marker.lower() not in lower_text, f"marqueur interdit présent: {marker}"


def test_bootstrap_targets_calling_user_even_when_elevated() -> None:
    text = _read("scripts/linux/00_bootstrap.sh")
    assert "SUDO_USER" in text
    assert 'TARGET_USER="${SUDO_USER:-${USER:-}}"' in text
    assert 'usermod -aG "$group" "$TARGET_USER"' in text
    assert 'enable-linger "$TARGET_USER"' in text
    assert 'as_target "$VENV/bin/python"' in text


def test_upstream_kernel_is_not_installed_by_bootstrap() -> None:
    text = _read("scripts/linux/00_bootstrap.sh")
    assert "never builds or installs one" in text
    assert not (ROOT / "scripts/linux/20_kernel_candidate.sh").exists()
    assert "kernel.org" not in text


def test_runtime_python_fails_with_explicit_message_when_missing() -> None:
    text = _read("scripts/linux/lib/runtime.sh")
    assert "aucun Python géré ni python3 système disponible" in text
    assert "return 127" in text


def test_openclaw_config_is_dry_run_by_default_and_fail_closed() -> None:
    text = _read("scripts/linux/03_configure_openclaw.sh")
    assert "APPLY=0" in text
    assert "DRY_RUN=PASS" in text
    assert 'OPENCLAW_PIN="$(claw_pin openclaw version)"' in text
    assert 'PARALLEL_PIN="$OPENCLAW_PIN"' in text
    assert "OpenClaw exactement $OPENCLAW_PIN requis" in text
    assert '[[ "$OPENCLAW_VERSION" == "$OPENCLAW_PIN" ]]' in text
    assert '[[ "$OPENCLAW_VERSION" == *"$OPENCLAW_PIN"* ]]' not in text
    assert 'models --verify' in text
    backup = 'ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" backup'
    assert text.index("models --verify") < text.index(backup)
    assert "--backend" not in text
    assert 'config patch --file "$PATCH_PATH" --dry-run' in text
    assert "config validate --json" in text
    assert "agents list --json" in text
    assert "plugins inspect parallel --runtime --json" in text
    assert 'plugins install --link "$PARALLEL_LOCAL" --force' in text
    assert "plugins update" not in text


def test_openclaw_agent_inventory_accepts_supported_json_shapes() -> None:
    text = _read("scripts/linux/03_configure_openclaw.sh")
    assert 'type == "array" then length' in text
    assert '(.agents? | type) == "array"' in text
    assert '(.list? | type) == "array"' in text
    assert '[[ "$AGENT_COUNT" -eq 7 ]]' in text


def test_full_install_is_explicit_and_pinned() -> None:
    text = _read("scripts/linux/06_install.sh")
    assert "APPLY=0" in text
    assert 'OPENCLAW_PIN="$(claw_pin openclaw version)"' in text
    assert 'OLLAMA_PIN="$(claw_pin ollama version)"' in text
    assert 'bash "$LINUX/15_verified_installer.sh" ollama --apply' in text
    assert 'bash "$LINUX/15_verified_installer.sh" openclaw --apply' in text
    assert "https://ollama.com/install.sh" not in text
    assert "https://openclaw.ai/install-cli.sh" not in text
    assert '[[ "$OPENCLAW_VERSION" == "$OPENCLAW_PIN" ]]' in text
    assert '[[ "$OPENCLAW_VERSION" == *"$OPENCLAW_PIN"* ]]' not in text
    assert "05_provision_models.sh" in text
    assert "03_configure_openclaw.sh" in text
    # OpenClaw refuses to install a service for a state outside ~/.openclaw: ours is written
    # by configure-gateway, before the first start.
    assert "gateway install" not in text
    assert text.index("configure-gateway --apply") < text.index("enable --now openclaw-gateway")
    assert 'migrate-state --source "$LEGACY_STATE" --apply' not in text
    assert 'ancien état détecté mais NON importé automatiquement' in text
    assert "migrate-state --source PATH --apply" in text
    assert "systemctl --user enable --now openclaw-gateway.service" in text


def test_uninstall_preserves_data_without_explicit_purge() -> None:
    text = _read("scripts/linux/10_uninstall.sh")
    assert "APPLY=0" in text
    assert "PURGE=0" in text
    assert "--purge-data" in text
    assert 'STATE_ROOT="$RUNTIME_ROOT/state/openclaw"' in text
    assert 'claw_uninstall_gateway "$STATE_ROOT"' in text
    assert "gateway uninstall" not in _read("scripts/linux/lib/runtime.sh")
    assert "cleanup --apply" in text


def test_repair_backups_before_reconfiguration() -> None:
    text = _read("scripts/linux/09_repair.sh")
    backup_index = text.index('"$LINUX/08_backup_restore.sh" backup')
    configure_index = text.index('"$LINUX/03_configure_openclaw.sh" --apply')
    assert backup_index < configure_index
    assert 'configure-gateway --apply' in text
    assert "systemctl --user restart openclaw-gateway.service" in text
    assert "gateway restart --preserve-definition" not in text


def test_menu_exposes_daily_actions_and_no_retired_machinery() -> None:
    text = _read("menu.sh")
    for action in (
        "install",
        "health",
        "context-probe",
        "dashboard",
        "gaming",
        "daily",
        "backup",
        "upgrade",
        "repair",
        "uninstall",
        "status",
        "validate",
        "audit",
        "check-system",
        "check-gpu",
        "bootstrap",
        "models",
        "agents",
        "configure-openclaw",
    ):
        assert f"  {action})" in text or f"|{action}" in text or f"{action}|" in text, action
    for retired in ("qualification", "golden", "release-readiness", "llama", "kernel", "e2e"):
        assert retired not in text.casefold(), retired
    # Every script the menu calls exists.
    for name in set(re.findall(r"\b(\d\d_[a-z_]+\.sh)\b", text)):
        assert (ROOT / "scripts/linux" / name).is_file(), name


def test_installer_reads_exact_pins_without_third_party_python_packages() -> None:
    result = subprocess.run(
        [
            "bash",
            "-c",
            "source scripts/linux/lib/runtime.sh; claw_pin openclaw version; claw_pin ollama version",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    assert result.stdout.splitlines() == [
        root_contract(ROOT, "runtime_versions.yaml")[name]["version"]
        for name in ("openclaw", "ollama")]


def test_openclaw_toolkit_inventory_matches_the_plugin() -> None:
    """The install check must expect exactly the tools the plugin registers."""
    source = _read("plugins/clawfedora-toolkit/index.mjs")
    plugin = set(re.findall(r'\["(clawfedora_[a-z_]+)"', source))
    script = _read("scripts/linux/03_configure_openclaw.sh")
    expected = re.search(r"\(\[(\"clawfedora_[^\]]+)\] \| sort\)", script)
    assert expected is not None
    declared = set(re.findall(r'"(clawfedora_[a-z_]+)"', expected.group(1)))
    assert len(plugin) == 21
    assert {
        "clawfedora_notion_audit", "clawfedora_notion_inventory", "clawfedora_notion_studio_check",
        "clawfedora_browser_proposal", "clawfedora_github_audit", "clawfedora_drawio_catalog",
        "clawfedora_project",
    } <= plugin
    assert declared == plugin


def test_legacy_cloud_menu_actions_are_refused_without_side_effects() -> None:
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": "/nonexistent-runtime"}
    for action in ("cloud-enable", "cloud-set-key", "cloud-reconcile", "local-retire-cloud"):
        result = subprocess.run(
            [str(ROOT / "menu.sh"), "--action", action],
            capture_output=True, text=True, env=env, timeout=60, check=False,
        )
        assert result.returncode != 0, (action, result.stdout, result.stderr)

def test_bootstrap_avoids_unbounded_toolchain_upgrade_and_checks_prod_deps() -> None:
    source = _read("scripts/linux/00_bootstrap.sh")
    assert 'pip install --upgrade pip setuptools wheel' not in source
    assert 'as_target "$VENV/bin/python" -m pip --version' in source
    assert 'as_target "$VENV/bin/python" -m pip check' in source
    assert source.index('as_target "$VENV/bin/python" -m pip check') < source.index(
        'as_root systemctl enable --now firewalld.service'
    )


def test_fedora_45_gnome_51_are_required_by_all_installation_entrypoints() -> None:
    bootstrap = _read("scripts/linux/00_bootstrap.sh")
    install = _read("scripts/linux/06_install.sh")
    workflow = _read(".github/workflows/ci.yml")
    assert 'VERSION_ID:-}" != "45"' in bootstrap
    assert "GNOME Shell 51 requis" in bootstrap
    assert "Fedora 45 stable requis" in bootstrap
    assert "édition Fedora Workstation requise" in bootstrap
    assert 'XDG_SESSION_TYPE:-}' in bootstrap
    assert "INSTALL_PLAN Fedora=45 GNOME=51" in install
    assert "fedora-45-contract:" in workflow
    assert "fedora-44-rejection:" in workflow
    assert "fedora-45-preview:" not in workflow
    assert 'grep -F "Fedora 45 requis"' in workflow

def test_secondary_storage_guard_refuses_missing_mount() -> None:
    shell = ROOT / "scripts/linux/lib/runtime.sh"
    script = 'source "$1"; claw_require_storage /data/IA/Openclaw'
    check = subprocess.run(["bash", "-c", script, "bash", str(shell)], capture_output=True,
                           text=True, check=False, cwd=ROOT)
    # CI uses rootfs only. If /data happens to be a genuine separate mount, it is valid.
    if not Path("/data").is_mount():
        assert check.returncode == 2
        assert "STORAGE_RESULT=REFUSED" in check.stderr
    arbitrary = subprocess.run(
        ["bash", "-c", 'source "$1"; claw_require_storage /tmp/example-test-runtime',
         "bash", str(shell)],
        capture_output=True, text=True, check=False, cwd=ROOT,
    )
    assert arbitrary.returncode == 2


def test_default_runtime_is_on_secondary_volume() -> None:
    import json

    storage = json.loads(_read("config/storage.json"))
    assert storage["runtime_root"] == "/data/IA/Openclaw"
    assert storage["mountpoint"] == "/data"
    assert "claw_storage root" in _read("scripts/linux/lib/runtime.sh")
    bootstrap = _read("scripts/linux/00_bootstrap.sh")
    assert bootstrap.index('claw_require_storage "$RUNTIME_ROOT"') < bootstrap.index(
        'as_root "${DNF[@]}" install -y "${PACKAGES[@]}"'
    )
    daily = _read("scripts/linux/11_daily_profile.sh")
    assert 'claw_storage units --runtime-root "$RUNTIME_ROOT"' in daily


def test_secondary_disk_units_wait_for_mount_before_service_start() -> None:
    atelier = _read("src/clawfedora/atelier_setup.py")
    daily = _read("scripts/linux/11_daily_profile.sh")
    assert "mount_unit_lines(runtime, repo_root)" in atelier
    # Ollama, the inference gate (G05-T2b) and the Gateway each wait for the mount.
    assert daily.count('claw_storage units --runtime-root "$RUNTIME_ROOT"') == 3
    assert "ConditionPathIsMountPoint={mount}" in _read("src/clawfedora/storage.py")
    assert "/srv/openclaw-local" not in _read("docs/fiches/03-discuter.md")
    assert "/srv/openclaw-local" not in _read("docs/fiches/06-fichiers-et-schemas.md")
    assert "/srv/openclaw-local" not in _read("docs/archives/2026/FICHE_12_CLOUD.md")


def test_storage_guard_refuses_ia_path_traversal_before_mount_lookup() -> None:
    """A path beginning under /data must not resolve outside the data volume."""
    for candidate in (
        "/data/IA/Openclaw/../other",
        "/data/IA/Openclaw/../../tmp/escape",
        "/data/IA/Openclaw/projects/../state",
    ):
        result = subprocess.run(
            [
                "bash",
                "-c",
                'source scripts/linux/lib/runtime.sh; claw_require_storage "$1"',
                "_",
                candidate,
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert result.returncode == 2
        assert "chemin runtime non canonique ou lié" in result.stderr


def test_storage_guard_checks_all_sensitive_directory_redirects() -> None:
    """Static coverage complements a real mount/symlink test on native Fedora."""
    from clawfedora.storage import SENSITIVE_DIRECTORIES

    for directory in (
        "models/ollama", "projects", "workspaces", "state/openclaw",
        "state/cloud", "runtime/venv",
        "runtime/generated", "proofs", "backups",
    ):
        assert directory in SENSITIVE_DIRECTORIES
    assert 'claw_storage check --runtime-root' in _read("scripts/linux/lib/runtime.sh")


def test_ollama_service_receives_gpu_groups_after_fedora_bootstrap() -> None:
    """The console user's render membership does not grant GPU access to Ollama."""
    profile = _read("scripts/linux/11_daily_profile.sh")
    installer = _read("scripts/linux/06_install.sh")
    assert "SupplementaryGroups=render video" in profile
    assert 'getent group "$gpu_group"' in profile
    assert 'claw_ollama_apply_profile "$OLLAMA_BIN" "$RUNTIME_ROOT"' in profile
    assert '"$LINUX/11_daily_profile.sh" configure-ollama --apply' in installer



@pytest.mark.parametrize(("case", "expected", "mutations"), [
    ("absent", 0, 0), ("legacy", 0, 1), ("foreign", 2, 0),
    ("remove-failed", 2, 1), ("still-present", 2, 1), ("read-failed", 2, 0),
    ("read-warning", 2, 0), ("rootid", 2, 0),
])
def test_ollama_file_capability_migration_refuses_unknown_grants(
    tmp_path: Path, case: str, expected: int, mutations: int,
) -> None:
    # No capability, root operation or service is changed on the test runner.
    log = tmp_path / "setcap-calls"
    result = subprocess.run(
        ["bash", "-c", r'''
source "$1"
CASE="$2"
LOG="$3"
getcap() {
  [[ "$1" == -n ]] || return 8
  shift
  case "$CASE" in
    absent) return 0 ;;
    foreign) echo "$1 cap_net_admin,cap_perfmon=ep" ;;
    read-failed) return 1 ;;
    read-warning) echo "getcap: lecture impossible" >&2 ;;
    rootid) echo "$1 cap_perfmon=ep [rootid=1234]" ;;
    legacy) [[ -f "$LOG" ]] || echo "$1 cap_perfmon=ep" ;;
    *) echo "$1 cap_perfmon=ep" ;;
  esac
  return 0
}
sudo() {
  echo "$*" >> "$LOG"
  [[ "$CASE" != remove-failed ]]
}
claw_ollama_revoke_legacy_capability /usr/local/bin/ollama
''', "bash", str(ROOT / "scripts/linux/lib/runtime.sh"), case, str(log)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == expected, result.stderr
    calls = log.read_text().splitlines() if log.exists() else []
    assert calls == ["setcap -r /usr/local/bin/ollama"] * mutations


def test_ollama_hardening_is_rendered_and_preserved_by_gpu_profiles() -> None:
    from clawfedora.gpu_profiles import patch_config

    runtime = "/data/IA/Openclaw"
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; claw_ollama_service_hardening "$2"',
         "bash", str(ROOT / "scripts/linux/lib/runtime.sh"), runtime],
        capture_output=True, text=True, check=True,
    )
    fragment = result.stdout
    for setting in (
        "CapabilityBoundingSet=\nCapabilityBoundingSet=CAP_PERFMON",
        "AmbientCapabilities=\nAmbientCapabilities=CAP_PERFMON",
        "NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes",
        f'ReadWritePaths=\nReadWritePaths="/usr/share/ollama" "{runtime}/models/ollama"',
    ):
        assert setting in fragment
    assert "PrivateDevices=yes" not in fragment
    script = _read("scripts/linux/11_daily_profile.sh")
    config = script.split("<<EOF\n", 1)[1].split("\nEOF", 1)[0]
    config = config.replace('$OLLAMA_UNITS',
                            "ConditionPathIsMountPoint=/data")
    config = config.replace('$OLLAMA_HARDENING',
                            fragment.rstrip())
    config = config.replace("$RUNTIME_ROOT", runtime).replace("$GPU_INDEX", "0")
    from clawfedora.core_config import daily_limits

    config = config.replace("$CONTEXT_TOKENS", str(daily_limits(ROOT)["context_tokens"]))
    config = config.replace("$KV_ENV", 'Environment="OLLAMA_KV_CACHE_TYPE=f16"')
    config = config.replace("$FLASH_ENV", 'Environment="OLLAMA_FLASH_ATTENTION=0"')
    for profile in ("reference", "flash", "q8"):
        assert fragment.rstrip() in patch_config(config, profile)
    transaction = _read("scripts/linux/lib/runtime.sh").split(
        "claw_ollama_apply_profile() (", 1
    )[1].split("# Shared, rendered", 1)[0]
    assert transaction.index('claw_ollama_revoke_legacy_capability "$binary"') < transaction.index(
        'sudo mv -T -- "$backup/new.conf" "$drop_in"'
    )
    apply = transaction.split("armed=1", 1)[1]
    assert apply.index('claw_ollama_verify_service_hardening "$runtime"') < apply.index(
        'sudo systemctl restart ollama.service'
    )
    assert "setcap cap_perfmon+ep" not in script
    installer = _read("scripts/linux/15_verified_installer.sh")
    assert 'OLLAMA_HARDENING="$(claw_ollama_service_hardening' in installer
    assert "$OLLAMA_HARDENING" in installer
    assert "ConditionPathExists=/etc/systemd/system/ollama.service.d/openclaw-daily.conf" in installer
    assert "sudo systemctl enable" not in installer and "sudo systemctl start" not in installer



def test_systemd_parser_accepts_rendered_ollama_hardening(tmp_path: Path) -> None:
    analyzer = shutil.which("systemd-analyze")
    if analyzer is None:
        pytest.skip("systemd-analyze absent; vérification sur un hôte systemd")
    fragment = subprocess.run(
        ["bash", "-c", 'source "$1"; claw_ollama_service_hardening "$2"',
         "bash", str(ROOT / "scripts/linux/lib/runtime.sh"), "/data/IA/Openclaw"],
        capture_output=True, text=True, check=True,
    ).stdout
    # Verify a disposable service definition with the real systemd parser; do not
    # start a service, install a drop-in or change host privileges.
    unit = tmp_path / "ollama-test.service"
    unit.write_text("[Unit]\nDescription=Test de syntaxe Ollama\nDefaultDependencies=no\n"
                    "[Service]\nType=oneshot\nExecStart=/bin/true\n")
    drop_in = tmp_path / "ollama-test.service.d"
    drop_in.mkdir()
    (drop_in / "hardening.conf").write_text("[Service]\n" + fragment)
    checked = subprocess.run([analyzer, "verify", "--man=no", str(unit)],
                             capture_output=True, text=True, timeout=30, check=False)
    assert checked.returncode == 0, checked.stderr
    assert "Unknown key" not in checked.stderr and "Failed to parse" not in checked.stderr

@pytest.mark.parametrize("drift", ["", "AmbientCapabilities", "CapabilityBoundingSet",
                                   "NoNewPrivileges", "ProtectHome", "PrivateDevices",
                                   "ReadWritePaths", "User"])
def test_ollama_effective_hardening_refuses_drift(drift: str) -> None:
    result = subprocess.run(
        ["bash", "-c", r'''
source "$1"
DRIFT="$2"
systemctl() {
  [[ "$4" != "$DRIFT" ]] || { echo "unexpected"; return 0; }
  case "$4" in
    CapabilityBoundingSet|AmbientCapabilities) echo "$4=cap_perfmon" ;;
    User) echo "User=ollama" ;;
    NoNewPrivileges|ProtectHome|PrivateTmp) echo "$4=yes" ;;
    ProtectSystem) echo "ProtectSystem=strict" ;;
    PrivateDevices) echo "PrivateDevices=no" ;;
    ReadWritePaths) echo "/usr/share/ollama /data/IA/Openclaw/models/ollama" ;;
    *) return 1 ;;
  esac
}
claw_ollama_verify_service_hardening /data/IA/Openclaw
''', "bash", str(ROOT / "scripts/linux/lib/runtime.sh"), drift],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == (2 if drift else 0), result.stderr
    if drift:
        assert drift in result.stderr

def test_fresh_install_precheck_is_prior_to_package_changes() -> None:
    menu = _read("menu.sh")
    install = _read("scripts/linux/06_install.sh")
    pre = _read("scripts/validation/preinstall_host.py")
    assert 'precheck) "$LINUX/19_preinstall_check.sh"' in menu
    assert 'acceptance-32k)' in menu
    assert '"$LINUX/19_preinstall_check.sh"' in install
    assert install.index('"$LINUX/19_preinstall_check.sh"') < (
        install.index('"$LINUX/00_bootstrap.sh"')
    )
    assert "import yaml" not in pre
    assert "PRECHECK=" in pre
    assert "READY_TO_INSTALL" in pre
    assert "0xe20b" in pre


def test_every_fedora_shell_entrypoint_has_executable_bit() -> None:
    # Some formerly 0644 scripts are invoked directly by menu.sh and installer.
    for path in (ROOT / "scripts/linux").glob("*.sh"):
        assert os.access(path, os.X_OK), f"Permission denied on fresh clone: {path}"


def test_native_wayland_build_is_separate_from_locked_runtime() -> None:
    bootstrap = _read("scripts/linux/00_bootstrap.sh")
    ci = _read(".github/workflows/ci.yml")
    build = _read("scripts/linux/22_wayland.sh")
    launcher = _read("scripts/linux/23_wayland_run.sh")
    for package in ("libei-devel", "python3-gobject", "pipewire-gstreamer",
                    "python3-gstreamer1", "python3-pillow"):
        assert package in bootstrap and package in ci
    assert 'as_target bash "$REPO_ROOT/scripts/linux/22_wayland.sh" --install-adapter' in bootstrap
    assert "bash scripts/linux/22_wayland.sh --check" in ci
    assert "/usr/bin/python3 -I" in build and "/usr/bin/python3 -I" in launcher
    assert "qualification=PENDING portal=NOT_RUN" in build
    assert "-Wl,-z,defs" in build
    assert 'MODE=install' in build and '&& "$EUID" == 0' in build
    assert "clawfedora_eis_click" in build and "clawfedora_eis_move" in build


@pytest.mark.parametrize("helper", [
    "claw_openclaw_state", "claw_python", "claw_lock_worker", "claw_require_storage",
])
def test_runtime_helpers_propagate_lookup_failure_in_conditional(helper: str) -> None:
    script = """
source scripts/linux/lib/runtime.sh
claw_runtime_root() { return 37; }
claw_storage() { printf 'UNEXPECTED STORAGE CALL'; return 0; }
if "$1"; then
    exit 99
else
    exit "$?"
fi
"""
    result = subprocess.run(
        ["bash", "-c", script, "bash", helper], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 37
    assert result.stdout == ""


def test_storage_helper_propagates_repository_lookup_failure() -> None:
    script = """
source scripts/linux/lib/runtime.sh
claw_repo_root() { return 38; }
if claw_storage root; then exit 99; else exit "$?"; fi
"""
    result = subprocess.run(
        ["bash", "-c", script], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 38
    assert result.stdout == ""


def test_pin_helper_does_not_run_after_python_lookup_failure() -> None:
    script = """
source scripts/linux/lib/runtime.sh
claw_python() { return 39; }
if claw_pin openclaw version; then exit 99; else exit "$?"; fi
"""
    result = subprocess.run(
        ["bash", "-c", script], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 39
    assert result.stdout == ""


@pytest.fixture
def terminal(tmp_path: Path) -> Any:
    """The real script and boundary, with a CLI that only prints what it received."""
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "scripts", repo / "scripts")
    (repo / "src").symlink_to(ROOT / "src")
    helper = repo / "scripts/linux/lib/runtime.sh"
    helper.write_text(helper.read_text() + f"""
claw_repo_root() {{ printf '%s\\n' {repo}; }}
claw_runtime_root() {{ printf '%s\\n' {tmp_path}/runtime; }}
claw_require_storage() {{ :; }}
""")
    (tmp_path / "runtime/state/openclaw").mkdir(parents=True)
    python = tmp_path / "runtime/runtime/venv/bin/python"  # the managed one, as installed
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
    python.chmod(0o755)
    cli = tmp_path / "home/.openclaw/bin/openclaw"
    cli.parent.mkdir(parents=True)
    cli.write_text('#!/bin/sh\necho "CLI $* STATE=$OPENCLAW_STATE_DIR FOREIGN=$FOREIGN"\n'
                   'echo "PASSWORD=${OPENCLAW_GATEWAY_PASSWORD:-none}"\n')
    cli.chmod(0o755)
    script = repo / "scripts/linux/26_terminal.sh"
    if os.geteuid() == 0:  # the script refuses root; everything else stays the same
        script.write_text(script.read_text().replace("((EUID != 0))", "((1))"))

    def run(*args: str) -> tuple[int, str]:
        done = subprocess.run(
            ["bash", str(script), *args], capture_output=True, text=True, timeout=30, check=False,
            env={"HOME": str(tmp_path / "home"), "PATH": os.environ["PATH"], "FOREIGN": "leak",
                 "OPENCLAW_STATE_DIR": "/elsewhere"})
        return done.returncode, done.stdout + done.stderr
    return run


def test_the_terminal_opens_the_managed_instance_through_the_gateway(terminal: Any) -> None:
    code, text = terminal()
    assert code == 0 and "CLI tui --session agent:chef-operations:terminal STATE=" in text
    assert "/runtime/state/openclaw FOREIGN=\n" in text and "--local" not in text
    assert "agent:auditeur-qualite:terminal" in terminal("open", "auditeur-qualite")[1]
    assert "CLI devices list" in terminal("devices")[1]
    ident = "acf1a175-d2fc-46bd-b25c-e16e6122a43d"
    assert f"CLI devices approve {ident} " in terminal("approve", ident)[1]


def test_the_terminal_gets_the_local_password_of_the_relay(terminal: Any, tmp_path: Path
                                                          ) -> None:
    """G05-T6b: with the relay on, the TUI was refused; the CLI reads the password itself."""
    from clawfedora import relay

    path = tmp_path / "runtime/state/openclaw/openclaw.json"
    for mode, expected in (("token", False), ("relay", True)):
        gateway = relay._enabled() if mode == "relay" else {"auth": {"mode": "token"}}
        gateway["auth"]["password" if mode == "relay" else "token"] = "f" * 64
        path.write_text(json.dumps({"gateway": gateway}))
        path.chmod(0o600)
        code, text = terminal()
        assert code == 0 and ("PASSWORD=" + "f" * 64 in text) is expected
        tui = next(row for row in text.splitlines() if row.startswith("CLI tui"))
        assert "f" * 64 not in tui  # never an argument
        assert "PASSWORD=none" in terminal("devices")[1]


@pytest.mark.parametrize("args", [
    ("approve",), ("approve", "latest"), ("approve", "--latest"), ("approve", "acf1a175"),
    ("open", "inconnu"), ("open", "--local"), ("devices", "x"), ("tui",),
    ("open", "chef-operations", "--local")])
def test_the_terminal_refuses_anything_else(terminal: Any, args: tuple[str, ...]) -> None:
    code, text = terminal(*args)
    assert code == 2 and "CLI" not in text


@pytest.mark.parametrize("args", [
    ("set",), ("set", "github"), ("set", "github-ecriture", "ghp_x"), ("remove",), ("lire",),
    ("status", "x"), ("set", "../x")])
def test_a_remote_token_is_never_an_argument(args: tuple[str, ...]) -> None:
    done = subprocess.run(
        ["bash", str(ROOT / "scripts/linux/27_remote_tokens.sh"), *args], capture_output=True,
        text=True, timeout=30, check=False)
    assert done.returncode == 2 and "Usage: 27_remote_tokens.sh" in done.stderr


def test_the_token_script_names_the_same_tokens() -> None:
    from clawfedora.remote_tokens import KINDS

    text = _read("scripts/linux/27_remote_tokens.sh")
    line = next(row for row in text.splitlines() if row.strip().startswith('case "$2" in'))
    assert set(re.findall(r"(?:github|notion)-[a-z]+", line)) == set(KINDS)


def test_the_terminal_knows_the_seven_roles() -> None:
    from clawfedora.core_config import AGENT_IDS

    text = _read("scripts/linux/26_terminal.sh")
    assert set(re.findall(r"[a-z]+-[a-z]+(?=[|)])", text)) == set(AGENT_IDS)


def test_the_menu_recovers_an_uncertain_end_only_when_asked() -> None:
    text = _read("menu.sh")
    assert 'if [[ "$ACTION" == uncertain-recover && "$APPLY" == 1 ]]; then VERB=recover; fi' in text
    assert text.count("VERB=") == 2 and "    VERB=status\n" in text
