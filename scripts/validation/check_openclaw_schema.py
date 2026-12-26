"""Validate generated configurations with the pinned, real OpenClaw CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from clawfedora.agent_environment import AGENT_CWD, agent_environment
from clawfedora.core_config import root_contract
from clawfedora.openclaw_config import build_openclaw_patch, prepare_migration_patch
from clawfedora.version_lock import extract_openclaw_version
from clawfedora.web_access import set_private_mode

repo = Path(__file__).resolve().parents[2]
cli = shutil.which("openclaw")
if not cli:
    raise SystemExit("OpenClaw CLI absent: install the exact pin and Parallel plugin first")
version = subprocess.run([cli, "--version"], capture_output=True, text=True, check=True).stdout
pin = str(root_contract(repo, "runtime_versions.yaml")["openclaw"]["version"])
if extract_openclaw_version(version) != pin:
    raise SystemExit("OpenClaw version differs from the repository pin")
plugin = Path(os.environ["OPENCLAW_SCHEMA_PARALLEL_PATH"]).resolve()
if not (plugin / "openclaw.plugin.json").is_file():
    raise SystemExit("Pinned Parallel plugin absent")
plugin_meta = json.loads((plugin / "package.json").read_text(encoding="utf-8"))
parallel_pin = str(
    root_contract(repo, "runtime_versions.yaml")["openclaw"]["plugins"]["parallel"]["version"]
)
if (
    plugin_meta.get("name") != "@openclaw/parallel-plugin"
    or plugin_meta.get("version") != parallel_pin
):
    raise SystemExit("Parallel plugin npm package differs from exact repository pin")
with tempfile.TemporaryDirectory(prefix="clawfedora-native-schema-") as temporary:
    state = Path(temporary)
    toolkit = state / "runtime/extensions/clawfedora-toolkit"
    shutil.copytree(repo / "plugins/clawfedora-toolkit", toolkit)
    toolkit.chmod(0o750)
    for asset in toolkit.iterdir():
        asset.chmod(0o640)
    config = build_openclaw_patch(repo, state)
    if config.get("cron") != {"enabled": False} or "heartbeat" in config["agents"]["defaults"]:
        raise SystemExit("Managed scheduling must remain disabled without the retired heartbeat key")
    config["plugins"] = {
        **config["plugins"],
        "allow": ["parallel", "memory-core", "clawfedora-toolkit"],
        "load": {"paths": [str(plugin), str(toolkit)]},
        "entries": {**config["plugins"]["entries"], "parallel": {"enabled": True}},
    }
    path = state / "openclaw.json"
    env = dict(
        os.environ,
        OPENCLAW_STATE_DIR=str(state),
        OPENCLAW_CONFIG_PATH=str(path),
        OLLAMA_API_KEY="ollama-local",
    )
    for invalid in (False, True):
        if invalid:
            config["agents"]["defaults"]["pdfMaxBytesMb"] = 50
        path.write_text(json.dumps(config))
        result = subprocess.run(
            [cli, "config", "validate", "--json"],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        try:
            payload = json.loads(result.stdout)
        except ValueError as exc:
            raise SystemExit(f"Native schema returned no JSON: {result.stderr[-1000:]}") from exc
        if invalid:
            if result.returncode == 0 or payload.get("valid") is not False:
                raise SystemExit("Regression: native schema accepted the retired PDF key")
        else:
            if result.returncode != 0 or payload.get("valid") is not True:
                raise SystemExit(f"Native schema rejected the configuration: {payload}")
            blocked = [
                item
                for item in payload.get("warnings", [])
                if "blocked" in str(item).lower() or "not available" in str(item).lower()
            ]
            if blocked:
                raise SystemExit(f"Plugin validation incomplete: {blocked[:2]}")
    # Validate the opt-in private search mode with the *actual* pinned OpenClaw schema.
    # These disposable files never touch the user's runtime or real secrets.
    (state / ".openclaw-fedora-runtime").write_text("managed\\n")
    (state / "state").mkdir()
    set_private_mode(state, True)
    private_config = build_openclaw_patch(repo, state)
    private_config["plugins"] = config["plugins"]
    if (
        private_config["tools"]["web"]["search"]["enabled"]
        or private_config["tools"]["web"]["fetch"]["enabled"]
        or not {"web_search", "web_fetch"} <= set(private_config["tools"]["deny"])
    ):
        raise SystemExit("Private Web mode failed closed-tool configuration")
    if any(
        {"web_search", "web_fetch"} & set(entry["tools"].get("alsoAllow", []))
        for entry in private_config["agents"]["entries"].values()
    ):
        raise SystemExit("Private Web mode retained an agent search permission")
    path.write_text(json.dumps(private_config))
    native_private = subprocess.run(
        [cli, "config", "validate", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    try:
        private_payload = json.loads(native_private.stdout)
    except ValueError as exc:
        raise SystemExit("Native private Web configuration returned no JSON") from exc
    if native_private.returncode != 0 or private_payload.get("valid") is not True:
        raise SystemExit(f"Native schema rejected private Web mode: {private_payload}")
    set_private_mode(state, False)
    config["agents"]["defaults"].pop("pdfMaxBytesMb", None)
    # Local-only: native schema accepts only the two declared Ollama models.
    if set(config["models"]["providers"]) != {"ollama"}:
        raise SystemExit("Local-only must expose exactly one Ollama provider")
    required = {"qwen3.5:9b-q4_K_M", "ornith-1.5:9b", "gemma4:12b-it-q4_K_M"}
    actual = {entry["id"] for entry in config["models"]["providers"]["ollama"]["models"]}
    if actual != required:
        raise SystemExit(f"Wrong local model fleet: {actual}")
    current = json.loads(json.dumps(config))
    current["update"]["checkOnStart"] = True
    current["update"]["auto"]["enabled"] = True
    current["telemetry"]["enabled"] = True
    current["gateway"]["port"] = 18790
    current["agents"]["defaults"]["heartbeat"] = {"every": "0m"}
    # An older installation let OpenClaw add its bundled skill-workshop plugin.
    current["plugins"]["allow"].append("skill-workshop")
    current["plugins"]["entries"]["skill-workshop"] = {"enabled": True}
    chief = current["agents"]["entries"]["chef-operations"]
    # An older installation still lists retired roles: the migration must remove them.
    for retired in ("redacteur-technique", "ingenieur-release-forges", "main"):
        entry = json.loads(json.dumps(chief))
        entry["default"] = False
        current["agents"]["entries"][retired] = entry
    preserved = state / "retired-workspace" / "history.md"
    preserved.parent.mkdir()
    preserved.write_text("historical user data")
    path.write_text(json.dumps(current))
    # OpenClaw 2026.10.2 refuses legacy default flags before any config patch.
    # Rehearse the same native Doctor repair as 03_configure_openclaw.sh, but
    # only inside this disposable CI state; never change a real user runtime.
    repair = subprocess.run(
        [cli, "doctor", "--fix", "--non-interactive"],
        env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    if repair.returncode != 0:
        raise SystemExit(
            f"Native legacy roster Doctor repair failed: "
            f"{repair.stderr[-2000:]} {repair.stdout[-2000:]}"
        )
    repaired = subprocess.run(
        [cli, "config", "validate", "--json"], env=env,
        capture_output=True, text=True, timeout=120, check=False,
    )
    if repaired.returncode != 0:
        raise SystemExit(
            f"Native legacy roster still invalid after Doctor: "
            f"{repaired.stdout[-2000:]} {repaired.stderr[-1000:]}"
        )
    migration = state / "migration.json"
    migration.write_text(json.dumps(prepare_migration_patch(config)))
    for dry_run in (True, False):
        command = [cli, "config", "patch", "--file", str(migration)]
        if dry_run:
            command.append("--dry-run")
        result = subprocess.run(
            command, env=env, capture_output=True, text=True, timeout=120, check=False
        )
        if result.returncode != 0:
            raise SystemExit(
                f"Native roster migration rejected: {result.stderr[-2000:]} "
                f"{result.stdout[-2000:]}"
            )
    result = subprocess.run(
        ["node", str(repo / "scripts/linux/retire_managed_agents.mjs"), cli],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"Native SDK retirement failed: {result.stderr[-4000:]}")
    # Do not let CI or the launcher's defensive env flags make a broken policy
    # appear green. The real pinned CLI must show *no request* from config alone.
    telemetry_env = agent_environment(state)
    telemetry_env.update(OPENCLAW_STATE_DIR=str(state), OPENCLAW_CONFIG_PATH=str(path))
    telemetry_env.pop("OPENCLAW_NO_AUTO_UPDATE")
    telemetry_env.pop("DO_NOT_TRACK")
    telemetry = subprocess.run(
        [cli, "telemetry", "show", "--json"], cwd=AGENT_CWD, env=telemetry_env,
        capture_output=True, text=True, timeout=120, check=True,
    )
    status = json.loads(telemetry.stdout)
    if (status.get("reason") != "update-disabled" or status.get("request") is not None
            or status.get("featureStatsEnabled") is not False
            or status.get("installationCountEnabled") is not False):
        raise SystemExit("Native migration did not disable update checks and telemetry")
    migrated = json.loads(path.read_text(encoding="utf-8"))
    if migrated.get("update", {}).get("checkOnStart") is not False:
        raise SystemExit("Native migration did not disable update checks")
    if migrated.get("update", {}).get("auto", {}).get("enabled") is not False:
        raise SystemExit("Native migration did not disable automatic updates")
    if migrated.get("gateway", {}).get("port") != config["gateway"]["port"]:
        raise SystemExit("Native migration did not persist the managed Gateway port")
    if migrated.get("telemetry", {}).get("enabled") is not False:
        raise SystemExit("Native migration did not persist telemetry.enabled=false")
    if migrated.get("env", {}).get("shellEnv", {}).get("enabled") is not False:
        raise SystemExit("Native migration did not disable shell environment recovery")
    # The patch must be accepted (it holds no migration marker) and the switch must last.
    plugins = migrated.get("plugins", {})
    workshop = subprocess.run(
        [cli, "plugins", "inspect", "skill-workshop", "--runtime", "--json"], env=env,
        capture_output=True, text=True, timeout=120, check=True,
    )
    seen = json.loads(workshop.stdout).get("plugin", {})
    if ("skill-workshop" in plugins.get("allow", [])
            or plugins.get("entries", {}).get("skill-workshop") != {"enabled": False}
            or seen.get("enabled") is not False or seen.get("toolNames") != []):
        raise SystemExit("Native migration did not switch skill-workshop off")
    print("SKILL_WORKSHOP=PASS disabled")
    print("LOCAL_TELEMETRY=PASS configuration_only=true request=none")
    result = subprocess.run(
        [cli, "config", "get", "agents", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    roster = json.loads(result.stdout)
    cron = subprocess.run(
        [cli, "config", "get", "cron.enabled", "--json"],
        env=env, capture_output=True, text=True, timeout=120, check=True,
    )
    if json.loads(cron.stdout) is not False or "heartbeat" in roster.get("defaults", {}):
        raise SystemExit("Native migration did not disable scheduling or retire heartbeat")
    providers = subprocess.run(
        [cli, "config", "get", "models.providers", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    if "cloudgw" in json.loads(providers.stdout):
        raise SystemExit("Native migration kept the cloud provider after the cloud was disabled")
    if preserved.read_text() != "historical user data":
        raise SystemExit("Native migration altered workspace history")
    if set(roster.get("entries", {})) != set(config["agents"]["entries"]):
        raise SystemExit("Native migration did not converge to the seven requested agents")
print(
    f"NATIVE_SCHEMA=PASS retired_pdf_key=rejected migration=PASS version={pin}"
)
