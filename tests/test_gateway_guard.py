"""G05-T2b (R02, T-05, CA-573-02): local start guard, no RPC and no network.

The guard is a complementary defence; the inference gate is the control. It reads the
Gateway's configuration and the toolkit's attestation written by the started service.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from clawfedora import gateway_guard
from clawfedora.gateway_guard import attested, config_problems, in_service, verify
from clawfedora.openclaw_config import build_openclaw_patch

ROOT = Path(__file__).resolve().parents[1]


def _runtime(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    runtime = tmp_path / "runtime"
    toolkit = runtime / "runtime/extensions/clawfedora-toolkit"
    toolkit.mkdir(parents=True)
    (toolkit / "index.mjs").write_text(
        (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text(encoding="utf-8"))
    config = build_openclaw_patch(ROOT, runtime)
    _save(runtime, config)
    return runtime, config


def _save(runtime: Path, config: dict[str, Any]) -> None:
    path = runtime / "state/openclaw/openclaw.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config))


def _attest(runtime: Path, pid: int, *, mode: int = 0o600, **extra: Any) -> Path:
    folder = runtime / "state/toolkit"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"hook-{pid}.json"
    path.write_text(json.dumps({"v": 1, "pid": pid, "hook": "before_agent_run", "at": 1,
                                **extra}))
    path.chmod(mode)
    return path


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def test_production_configuration_with_a_live_attestation_passes(tmp_path: Path) -> None:
    runtime, config = _runtime(tmp_path)
    assert config_problems(config, readable=_read) == []
    _attest(runtime, os.getpid())
    assert verify(runtime, os.getpid(), budget=0) == []


def _drop(config: dict[str, Any], key: str) -> None:
    del config["plugins"]["entries"]["clawfedora-toolkit"][key]


@pytest.mark.parametrize(("mutate", "expected"), [
    (lambda c: c["plugins"]["entries"]["clawfedora-toolkit"].update(enabled=False),
     "toolkit désactivé"),
    (lambda c: c["plugins"]["entries"]["clawfedora-toolkit"].update(enabled="true"),
     "toolkit désactivé"),
    (lambda c: _drop(c, "hooks"), "permission allowConversationAccess absente (R04)"),
    (lambda c: c["plugins"]["entries"]["clawfedora-toolkit"]["hooks"].update(
        allowConversationAccess=False), "permission allowConversationAccess absente (R04)"),
    (lambda c: c["plugins"]["entries"].pop("clawfedora-toolkit"),
     "toolkit absent de la configuration"),
    (lambda c: c["plugins"]["load"].update(paths=c["plugins"]["load"]["paths"][:1]),
     "toolkit hors des chemins de chargement"),
    (lambda c: c["plugins"].update(enabled=False), "plugins désactivés globalement"),
    (lambda c: c["plugins"].update(deny=["clawfedora-toolkit"]),
     "toolkit refusé par plugins.deny"),
])
def test_every_configuration_without_the_hook_is_refused(tmp_path: Path, mutate: Any,
                                                         expected: str) -> None:
    runtime, config = _runtime(tmp_path)
    mutate(config)
    _save(runtime, config)
    _attest(runtime, os.getpid())
    assert expected in verify(runtime, os.getpid(), budget=0)


def test_a_module_that_does_not_register_the_hook_is_refused(tmp_path: Path) -> None:
    runtime, _config = _runtime(tmp_path)
    index = runtime / "runtime/extensions/clawfedora-toolkit/index.mjs"
    index.write_text(index.read_text().replace(gateway_guard.HOOK_NEEDLE, "void ("))
    _attest(runtime, os.getpid())
    assert verify(runtime, os.getpid(), budget=0) == [
        "module du toolkit sans enregistrement du hook d'admission"]


def test_unreadable_configuration_is_refused(tmp_path: Path) -> None:
    assert verify(tmp_path, os.getpid(), budget=0) == ["configuration OpenClaw illisible"]
    (tmp_path / "state/openclaw").mkdir(parents=True)
    (tmp_path / "state/openclaw/openclaw.json").write_text("{")
    assert verify(tmp_path, os.getpid(), budget=0) == ["configuration OpenClaw illisible"]
    (tmp_path / "state/openclaw/openclaw.json").write_text("[]")
    assert verify(tmp_path, os.getpid(), budget=0) == [
        "configuration OpenClaw sans section plugins", "configuration OpenClaw illisible"]


def test_no_attestation_means_refusal_after_the_budget(tmp_path: Path) -> None:
    runtime, _config = _runtime(tmp_path)
    ticks = iter([0.0, 0.5, 1.0, 2.0])
    pauses: list[float] = []
    assert verify(runtime, os.getpid(), budget=1.5, clock=lambda: next(ticks),
                  sleep=pauses.append) == ["hook d'admission non attesté par le Gateway démarré"]
    assert pauses == [gateway_guard.PAUSE_S] * 2


def test_an_attestation_arriving_during_the_wait_passes(tmp_path: Path) -> None:
    runtime, _config = _runtime(tmp_path)
    assert verify(runtime, os.getpid(), budget=5, clock=lambda: 0.0,
                  sleep=lambda _s: _attest(runtime, os.getpid())) == []


def test_an_attestation_from_another_process_tree_does_not_count(tmp_path: Path) -> None:
    runtime, _config = _runtime(tmp_path)
    # A CLI that loaded the plugin elsewhere: live, but not the service's main process.
    _attest(runtime, os.getpid())
    assert not attested(runtime, main_pid=os.getpid() + 1, parent=lambda _p: 1)
    # A descendant of the service's main process counts.
    assert attested(runtime, main_pid=4242, parent=lambda p: 4242 if p == os.getpid() else 1)


def test_a_dead_process_attestation_is_removed_and_never_trusted(tmp_path: Path) -> None:
    runtime, _config = _runtime(tmp_path)
    stale = _attest(runtime, 2**22 + 777)
    assert not attested(runtime, 2**22 + 777)
    assert not stale.exists()


@pytest.mark.parametrize("variant", ["public", "renamed", "wrong-hook", "garbage", "link"])
def test_malformed_attestations_are_ignored(tmp_path: Path, variant: str) -> None:
    runtime, _config = _runtime(tmp_path)
    pid = os.getpid()
    if variant == "public":
        _attest(runtime, pid, mode=0o644)
    elif variant == "renamed":
        _attest(runtime, pid).rename(runtime / f"state/toolkit/hook-{pid + 1}.json")
    elif variant == "wrong-hook":
        _attest(runtime, pid, hook="agent_end")
    elif variant == "garbage":
        _attest(runtime, pid).write_text("{")
    else:
        target = _attest(runtime, pid).rename(runtime / "state/real.json")
        (runtime / f"state/toolkit/hook-{pid}.json").symlink_to(target)
    assert not attested(runtime, pid)


def test_in_service_walks_parents_without_looping() -> None:
    chain = {30: 20, 20: 10, 10: 1}
    assert in_service(30, 10, parent=chain.get)
    assert not in_service(30, 99, parent=chain.get)
    assert not in_service(5, 7, parent={5: 6, 6: 5}.get)


def test_the_guard_makes_no_rpc_and_opens_no_socket() -> None:
    tree = ast.parse((ROOT / "src/clawfedora/gateway_guard.py").read_text(encoding="utf-8"))
    imported = {alias.name.split(".")[0] for node in ast.walk(tree)
                if isinstance(node, ast.Import | ast.ImportFrom)
                for alias in (node.names if isinstance(node, ast.Import)
                              else [ast.alias(node.module or "")])}
    assert not imported & {"socket", "subprocess", "http", "urllib", "shutil", "ssl"}
    text = (ROOT / "src/clawfedora/gateway_guard.py").read_text(encoding="utf-8")
    assert '"plugins.list"' not in text and '"plugins.inspect"' not in text


def test_the_toolkit_attests_right_after_registering_the_hook() -> None:
    index = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text(encoding="utf-8")
    register = index.split("register(api) {", 1)[1]
    assert register.index(gateway_guard.HOOK_NEEDLE) < register.index(
        "attestHookRegistered();") < register.index('api.on("agent_end"')
    assert "hook-${process.pid}.json" in index and "mode: 0o600" in index


def test_daily_gateway_unit_runs_the_guard_after_start() -> None:
    script = (ROOT / "scripts/linux/11_daily_profile.sh").read_text(encoding="utf-8")
    assert ('ExecStartPost=$RUNTIME_ROOT/runtime/venv/bin/python -I -m '
            'clawfedora.gateway_guard "$RUNTIME_ROOT" \\$MAINPID') in script
    assert "TimeoutStartSec=240" in script
    # The guard needs more than the default start timeout: its own budget plus startup.
    assert gateway_guard.BUDGET_S < 240


def test_module_runs_as_a_script_entry_point(tmp_path: Path) -> None:
    env = {key: value for key, value in os.environ.items() if key != "MAINPID"}
    for args in ([], ["relative"], [str(tmp_path)], [str(tmp_path), "x"]):
        done = subprocess.run([sys.executable, "-m", "clawfedora.gateway_guard", *args],
                              capture_output=True, text=True, check=False, env=env)
        assert done.returncode == 2 and "usage" in done.stderr
    done = subprocess.run([sys.executable, "-m", "clawfedora.gateway_guard", str(tmp_path)],
                          capture_output=True, text=True, check=False,
                          env={**env, "MAINPID": str(os.getpid())})
    assert done.returncode == 1
    assert json.loads(done.stdout) == {"result": "refused",
                                       "problems": ["configuration OpenClaw illisible"]}


# ------------------------------------------------------------- CA-573-06: routing


def test_the_production_configuration_routes_every_generation_through_the_gate(
    tmp_path: Path,
) -> None:
    from clawfedora.inference_gate import GATE_URL
    from clawfedora.openclaw_config import INFERENCE_GATE_URL

    assert gateway_guard.GATE_URL == GATE_URL == INFERENCE_GATE_URL
    runtime, config = _runtime(tmp_path)
    assert gateway_guard.routing_problems(config) == []
    assert gateway_guard.before_start(runtime) == []


def _provider(config: dict[str, Any]) -> dict[str, Any]:
    value: dict[str, Any] = config["models"]["providers"]["ollama"]
    return value


def _role(config: dict[str, Any]) -> dict[str, Any]:
    value: dict[str, Any] = config["agents"]["entries"]["chef-operations"]
    return value


BYPASSES: dict[str, tuple[Any, str]] = {
    "direct-ollama": (lambda c: _provider(c).update(baseUrl="http://127.0.0.1:11434"),
                      "hors de la porte d'inférence"),
    "direct-localhost": (lambda c: _provider(c).update(baseUrl="http://localhost:11434/"),
                         "adresse Ollama directe"),
    "direct-ipv6": (lambda c: _provider(c).update(baseUrl="http://[::1]:11434"),
                    "adresse Ollama directe"),
    "other-port": (lambda c: _provider(c).update(baseUrl="http://127.0.0.1:11436"),
                   "hors de la porte d'inférence"),
    "openai-api": (lambda c: _provider(c).update(api="openai-completions"), "API divergente"),
    "extra-provider": (lambda c: c["models"]["providers"].update(
        direct={"baseUrl": "http://127.0.0.1:11435", "api": "ollama"}),
        "fournisseur de modèles hors porte : direct"),
    "foreign-role-model": (lambda c: _role(c)["model"].update(primary="direct/qwen"),
                           "modèle hors du fournisseur géré : direct/qwen"),
    "foreign-fallback": (lambda c: c["agents"]["defaults"]["model"].update(
        fallbacks=["cloud/model"]), "modèle hors du fournisseur géré : cloud/model"),
    "foreign-image-model": (lambda c: c["agents"]["defaults"].update(imageModel="x/y"),
                            "modèle hors du fournisseur géré : x/y"),
    "policy-allows-foreign": (lambda c: c["agents"]["defaults"]["modelPolicy"]["allow"]
                              .append("other/m"), "modèle hors du fournisseur géré"),
    "memory-search-direct": (lambda c: c["agents"]["defaults"].update(
        memorySearch={"remote": {"baseUrl": "http://127.0.0.1:11434"}}),
        "agents.defaults.memorySearch.remote.baseUrl"),
    "catalogue-merged": (lambda c: c["models"].update(mode="merge"), "models.mode"),
    "provider-removed": (lambda c: c["models"]["providers"].update(ollama=None),
                         "fournisseur ollama absent"),
    "extra-plugin": (lambda c: c["plugins"]["allow"].append("openai"), "plugins.allow"),
    "every-plugin": (lambda c: c["plugins"].pop("allow"), "plugins.allow"),
}


@pytest.mark.parametrize("name", sorted(BYPASSES))
def test_a_configuration_routing_around_the_gate_is_refused_before_and_after_start(
    tmp_path: Path, name: str,
) -> None:
    mutate, expected = BYPASSES[name]
    runtime, config = _runtime(tmp_path)
    mutate(config)
    _save(runtime, config)
    _attest(runtime, os.getpid())
    assert any(expected in problem for problem in gateway_guard.routing_problems(config))
    assert any(expected in problem for problem in gateway_guard.before_start(runtime))
    assert any(expected in problem for problem in verify(runtime, os.getpid(), budget=0))


def test_a_retired_provider_set_to_null_by_the_migration_is_not_a_bypass(
    tmp_path: Path,
) -> None:
    _runtime_root, config = _runtime(tmp_path)
    config["models"]["providers"]["cloudgw"] = None
    assert gateway_guard.routing_problems(config) == []


@pytest.mark.parametrize(("change", "expected"), [
    (lambda p: p["allow"].append("skill-workshop"),
     "plugins hors du périmètre géré (plugins.allow)"),
    (lambda p: p["allow"].append("ollama-cloud"),
     "plugins hors du périmètre géré (plugins.allow)"),
    (lambda p: p["entries"]["skill-workshop"].update(enabled=True),
     "skill-workshop n'est pas coupé (plugins.entries)"),
    # What OpenClaw 2026.12.7 does at startup to a file without its migration marker.
    (lambda p: p["entries"].pop("skill-workshop"),
     "skill-workshop n'est pas coupé (plugins.entries)"),
])
def test_the_bundled_skill_workshop_must_stay_switched_off(
    tmp_path: Path, change: Any, expected: str,
) -> None:
    runtime, config = _runtime(tmp_path)
    assert gateway_guard.before_start(runtime) == []
    change(config["plugins"])
    _save(runtime, config)
    assert gateway_guard.routing_problems(config) == [expected]
    assert expected in gateway_guard.before_start(runtime)


def test_before_start_mode_prints_one_line_and_fails_on_a_bypass(tmp_path: Path) -> None:
    runtime, config = _runtime(tmp_path)
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    command = [sys.executable, "-m", "clawfedora.gateway_guard", "--before-start", str(runtime)]
    ok = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    assert ok.returncode == 0
    assert json.loads(ok.stdout)["result"] == "configuration_routed_through_gate"
    _provider(config).update(baseUrl="http://127.0.0.1:11434")
    _save(runtime, config)
    bad = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    assert bad.returncode == 1 and json.loads(bad.stdout)["result"] == "refused"


def test_the_gateway_unit_checks_the_routing_before_it_starts() -> None:
    script = (ROOT / "scripts/linux/11_daily_profile.sh").read_text(encoding="utf-8")
    pre = 'ExecStartPre=$RUNTIME_ROOT/runtime/venv/bin/python -I -m clawfedora.gateway_guard ' \
        '--before-start "$RUNTIME_ROOT"'
    assert pre in script
    assert script.index(pre) < script.index("ExecStart=\n")
