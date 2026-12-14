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


# Credentials of the retired cloud route. They are stripped from every agent process so that
# a leftover variable can never reach OpenClaw (inference is local only).
RETIRED_CLOUD_ENV = ("CLAWFEDORA_CLOUD_GATEWAY_TOKEN", "OPENROUTER_API_KEY")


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
    policy = core_contract(repo_root, "openclaw_policy.yaml")
    agents, chat = policy.get("agents"), policy.get("chat")
    if not isinstance(agents, dict) or not isinstance(chat, dict):
        raise ValueError("openclaw_policy.yaml: agents et chat doivent être des mappings")
    numeric = {
        "context_tokens": agents.get("context_tokens"),
        "max_output_tokens": agents.get("max_output_tokens"),
        "compaction_reserve_tokens": agents.get("compaction_reserve_tokens"),
        "bootstrap_max_chars": agents.get("bootstrap_max_chars"),
        "bootstrap_total_max_chars": agents.get("bootstrap_total_max_chars"),
        "max_history_bytes": chat.get("max_history_bytes"),
    }
    limits: dict[str, Any] = {}
    for key, value in numeric.items():
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"limites quotidiennes: entier positif requis pour {key}")
        limits[key] = value
    keep_alive = agents.get("keep_alive")
    if not isinstance(keep_alive, str) or not keep_alive.strip():
        raise ValueError("limites quotidiennes: keep_alive requis")
    limits["keep_alive"] = keep_alive
    if limits["bootstrap_max_chars"] > limits["bootstrap_total_max_chars"]:
        raise ValueError("limites quotidiennes: plafond bootstrap individuel supérieur au total")
    fleet = root_contract(repo_root, "model_catalog.yaml").get("fleet_policy")
    declared = fleet.get("openclaw_agent_context_tokens") if isinstance(fleet, dict) else None
    if declared != limits["context_tokens"]:
        raise ValueError(
            "model_catalog.yaml: openclaw_agent_context_tokens doit égaler le contexte quotidien"
        )
    if limits["compaction_reserve_tokens"] >= limits["context_tokens"]:
        raise ValueError("limites quotidiennes: conservation de compaction hors contexte")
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


def role_model(repo_root: Path, agent_id: str) -> str:
    """Local model alias of a role: declared once, in agents.yaml."""
    agents = core_contract(repo_root, "agents.yaml").get("agents") or {}
    entry = agents.get(agent_id)
    if not isinstance(entry, dict) or not entry.get("model"):
        raise ValueError(f"modèle absent pour le rôle {agent_id}")
    return str(entry["model"])


def role_thinking(repo_root: Path, agent_id: str) -> str:
    """Return the reasoning level of a role, derived from its local model."""
    return model_thinking(repo_root, role_model(repo_root, agent_id))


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
    # A retired cloud credential must never be inherited by an agent process.
    for name in RETIRED_CLOUD_ENV:
        env.pop(name, None)
    return env
