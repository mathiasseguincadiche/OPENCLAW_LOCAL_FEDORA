"""Contrats anti-régression du mode Ollama exclusivement local.

Ces tests remplacent les tests d'activation/facturation de la route OpenRouter
retirée. Les outils spécialisés des sept agents et les validations restent inchangés.
"""
from __future__ import annotations

import importlib.util
import shutil
import tomllib
from pathlib import Path

import pytest

from clawfedora.agents import load_agent_specs
from clawfedora.core_config import core_contract, openclaw_environment, root_contract
from clawfedora.core_contracts import validate_core_contracts
from clawfedora.lifecycle import model_plan
from clawfedora.openclaw_config import build_openclaw_patch, prepare_migration_patch
from clawfedora.project_worker import openclaw_runner

ROOT = Path(__file__).resolve().parents[1]
QWEN = "qwen3.5:9b-q4_K_M"
ORNITH = "ornith-1.5:9b"
GEMMA = "gemma4:12b-it-q4_K_M"


def test_local_only_contracts_have_exactly_three_ollama_models() -> None:
    catalog = root_contract(ROOT, "model_catalog.yaml")
    assert set(catalog["models"]) == {"qwen-max", "ornith-code", "gemma-expert"}
    assert {model["provider"] for model in catalog["models"].values()} == {"ollama"}
    assert {model["runtime_id"] for model in catalog["models"].values()} == {QWEN, ORNITH, GEMMA}
    assert catalog["fleet_policy"]["exact_required_model_count"] == 3
    assert catalog["fleet_policy"]["local_only"] is True
    assert catalog["fleet_policy"]["cloud_models_supported"] is False
    assert core_contract(ROOT, "model_routing.yaml")["policy"]["local_only"] is True
    assert [model["runtime_id"] for model in model_plan(ROOT)] == [QWEN, ORNITH, GEMMA]
    failures, _warnings = validate_core_contracts(ROOT)
    assert not failures


def test_exactly_one_specialist_uses_ornith() -> None:
    agents = load_agent_specs(ROOT)
    assert len(agents) == 7
    assert {a.agent_id for a in agents if a.model == "ornith-code"} == {"ingenieur-devops"}
    assert {a.agent_id for a in agents if a.model == "qwen-max"} == {"chef-operations"}
    assert len([a for a in agents if a.model == "gemma-expert"]) == 5
    routes = core_contract(ROOT, "model_routing.yaml")["agents"]
    assert set(routes) == {agent.agent_id for agent in agents}
    for agent in agents:
        assert routes[agent.agent_id]["local_primary"] == agent.model
        assert "cloud_primary" not in routes[agent.agent_id]


def test_generated_openclaw_patch_cannot_register_a_remote_provider(tmp_path: Path) -> None:
    config = build_openclaw_patch(ROOT, tmp_path)
    assert set(config["models"]["providers"]) == {"ollama"}
    ids = {m["id"] for m in config["models"]["providers"]["ollama"]["models"]}
    assert ids == {QWEN, ORNITH, GEMMA}
    for agent_id, spec in config["agents"]["entries"].items():
        expected = {"ingenieur-devops": ORNITH, "chef-operations": QWEN}.get(agent_id, GEMMA)
        assert spec["model"]["primary"] == f"ollama/{expected}"
        assert spec["model"]["fallbacks"] == []
    assert "openrouter.ai" not in str(config).lower()


def test_legacy_cloud_approval_cannot_reactivate_remote_inference(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    project = tmp_path / "project"
    project.mkdir()
    (runtime / "state/cloud").mkdir(parents=True)
    (runtime / "state/cloud/activation.json").write_text('{"approved":true}')
    runner = openclaw_runner(runtime, ROOT)
    with pytest.raises(ValueError, match="route inconnue"):
        runner("chef-operations", "bonjour", "test", route="cloud")


RETIRED_MODULES = (
    "cloud_activation", "cloud_budget", "cloud_cli", "cloud_gateway", "cloud_privacy",
    "cloud_profiles", "cloud_routing", "cloud_state", "cloud_usage", "project_cloud",
)


def test_retired_cloud_code_and_entry_points_stay_removed() -> None:
    for name in RETIRED_MODULES:
        assert importlib.util.find_spec(f"clawfedora.{name}") is None, name
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert not [name for name in scripts if "cloud" in name]
    assert not (ROOT / "scripts/linux/14_cloud.sh").exists()


def test_an_old_cloud_contract_fails_validation(tmp_path: Path) -> None:
    copy = tmp_path / "repo"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(
        ".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache",
    ))
    assert validate_core_contracts(copy)[0] == ()
    (copy / "config/core/cloud_policy.yaml").write_text("cloud_enabled: true\n")
    failures, _warnings = validate_core_contracts(copy)
    assert "core/local: ancien contrat cloud à supprimer" in failures


def test_openclaw_environment_never_inherits_remote_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret_should_not_be_forwarded")
    monkeypatch.setenv("CLAWFEDORA_CLOUD_GATEWAY_TOKEN", "old_gateway_token")
    environment = openclaw_environment(tmp_path)
    assert "OPENROUTER_API_KEY" not in environment
    assert "CLAWFEDORA_CLOUD_GATEWAY_TOKEN" not in environment


def test_migration_patch_retires_old_provider_without_deleting_user_work(
    tmp_path: Path,
) -> None:
    active = build_openclaw_patch(ROOT, tmp_path)
    migration = prepare_migration_patch(active)
    assert "cloudgw" not in active["models"]["providers"]
    assert migration["models"]["providers"].get("cloudgw") is None


def test_agent_tool_permissions_remain_strict() -> None:
    policy = core_contract(ROOT, "tool_policy.yaml")["agents"]
    assert len(policy) == 7
    for agent_id, tools in policy.items():
        assert {"exec", "edit", "apply_patch", "write", "process"} <= set(tools["deny"])
        assert tools["profile"] == "minimal", agent_id
