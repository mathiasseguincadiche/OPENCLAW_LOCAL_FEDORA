from __future__ import annotations

import os
from pathlib import Path
from typing import Any, cast

import yaml

from clawfedora.storage import load_settings

AGENT_IDS = (
    "chef-operations",
    "expert-recherche",
    "architecte-solutions",
    "ingenieur-devops",
    "ingenieur-securite",
    "redacteur-pedagogique",
    "auditeur-qualite",
)


# Provider id under which OpenClaw sees the local cloud gateway (config/core/cloud_policy.yaml).
CLOUD_PROVIDER_ID = "cloudgw"
# Variable holding the local token between OpenClaw and the gateway (never an upstream key).
CLOUD_TOKEN_ENV = "CLAWFEDORA_CLOUD_GATEWAY_TOKEN"


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        payload: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"YAML illisible: {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"YAML invalide: {path}: racine non mapping")
    return cast(dict[str, Any], payload)


def core_contract(repo_root: Path, name: str) -> dict[str, Any]:
    path = repo_root / "config" / "core" / name
    if not path.is_file():
        raise FileNotFoundError(path)
    return load_yaml(path)


def root_contract(repo_root: Path, name: str) -> dict[str, Any]:
    path = repo_root / "config" / name
    if not path.is_file():
        raise FileNotFoundError(path)
    return load_yaml(path)


def daily_limits(repo_root: Path) -> dict[str, Any]:
    """Daily limits: the single source for context, answer length and injected prompts."""
    agents = core_contract(repo_root, "openclaw_policy.yaml").get("agents")
    webui = root_contract(repo_root, "webui_policy.yaml")
    if not isinstance(agents, dict):
        raise ValueError("openclaw_policy.yaml: agents doit être un mapping")
    limits: dict[str, Any] = {
        "context_tokens": int(agents.get("context_tokens", 0) or 0),
        "max_output_tokens": int(agents.get("max_output_tokens", 0) or 0),
        "keep_alive": str(agents.get("keep_alive", "")),
        "bootstrap_max_chars": int(agents.get("bootstrap_max_chars", 0) or 0),
        "bootstrap_total_max_chars": int(agents.get("bootstrap_total_max_chars", 0) or 0),
        "max_history_bytes": int(webui.get("max_history_bytes", 0) or 0),
    }
    if not all(limits.values()):
        raise ValueError("limites quotidiennes incomplètes: openclaw_policy.yaml / webui_policy.yaml")
    if int(webui.get("max_response_tokens", 0) or 0) != limits["max_output_tokens"]:
        raise ValueError("webui_policy.yaml: max_response_tokens doit égaler max_output_tokens")
    fleet = root_contract(repo_root, "model_catalog.yaml").get("fleet_policy")
    declared = fleet.get("openclaw_agent_context_tokens") if isinstance(fleet, dict) else None
    if declared != limits["context_tokens"]:
        raise ValueError(
            "model_catalog.yaml: openclaw_agent_context_tokens doit égaler le contexte quotidien"
        )
    if limits["max_output_tokens"] * 2 > limits["context_tokens"]:
        raise ValueError("limites quotidiennes: la sortie ne peut dépasser la moitié du contexte")
    return limits


THINKING_LEVELS = frozenset({"off", "minimal", "low", "medium", "high"})


def model_thinking(repo_root: Path, alias: str) -> str:
    """Return the reasoning level declared for one catalog model ("off" by default).

    Only a model whose capabilities list ``thinking`` may declare another level, so a
    role served by a non-reasoning model can never be switched on by mistake.
    """
    models = root_contract(repo_root, "model_catalog.yaml").get("models") or {}
    spec = models.get(alias)
    if not isinstance(spec, dict):
        raise ValueError(f"alias modèle absent du catalogue: {alias}")
    level = str(spec.get("thinking_default", "off"))
    if level not in THINKING_LEVELS:
        raise ValueError(f"niveau de réflexion inconnu pour {alias}: {level}")
    if level != "off" and "thinking" not in (spec.get("capabilities") or []):
        raise ValueError(f"réflexion déclarée sans capacité thinking: {alias}")
    return level


def role_thinking(repo_root: Path, agent_id: str) -> str:
    """Return the reasoning level of a role, derived from its primary local model."""
    routes = core_contract(repo_root, "model_routing.yaml").get("agents") or {}
    route = routes.get(agent_id)
    if not isinstance(route, dict) or not route.get("local_primary"):
        raise ValueError(f"routage absent pour le rôle {agent_id}")
    return model_thinking(repo_root, str(route["local_primary"]))


def resolve_runtime_root(explicit: str | Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser()
    return load_settings().runtime_root


def openclaw_path(inherited: str | None = None) -> str:
    """PATH that finds the CLI installed by the project, even from a fresh terminal (A06).

    The installer puts OpenClaw in ~/.openclaw/bin and never edits shell profiles: every
    command that needs the CLI searches the managed locations first, then the inherited PATH.
    """
    current = os.environ.get("PATH", "") if inherited is None else inherited
    return os.pathsep.join(
        [str(Path.home() / ".openclaw/bin"), str(Path.home() / ".local/bin"), current]
    )


def openclaw_environment(runtime: Path | None = None) -> dict[str, str]:
    root = runtime or resolve_runtime_root()
    env = dict(os.environ)
    env.pop("OPENCLAW_CONFIG_PATH", None)
    env.update(
        PATH=openclaw_path(env.get("PATH", "")),
        OPENCLAW_STATE_DIR=str(root / "state/openclaw"),
        OPENCLAW_LOCAL_FEDORA_ROOT=str(root),
        OLLAMA_API_KEY="ollama-local",
    )
    # A retired OpenRouter credential must never be inherited by an agent process.
    env.pop(CLOUD_TOKEN_ENV, None)
    env.pop("OPENROUTER_API_KEY", None)
    return env
