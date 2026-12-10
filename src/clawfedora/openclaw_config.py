from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from clawfedora.agents import load_agent_specs
from clawfedora.cloud_routing import automatic_routes
from clawfedora.core_config import (
    CLOUD_PROVIDER_ID,
    core_contract,
    daily_limits,
    model_thinking,
    root_contract,
)
from clawfedora.web_access import WEB_TOOLS, private_mode

OLLAMA_KEY_ENV = "OLLAMA_API_KEY"


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _environment_reference(env_name: str) -> dict[str, str]:
    """Return an environment identifier; never read or persist its credential value."""
    return {"source": "env", "provider": "default", "id": env_name}


def _model_ref(alias: str, catalog: dict[str, Any]) -> str:
    models = _mapping(catalog.get("models"))
    if alias not in models:
        raise ValueError(f"alias modèle absent du catalogue: {alias}")
    runtime_id = str(_mapping(models[alias]).get("runtime_id", ""))
    if not runtime_id:
        raise ValueError(f"runtime_id absent pour le modèle {alias}")
    return f"ollama/{runtime_id}"


def _agent_tools(agent_id: str, policy: dict[str, Any]) -> dict[str, Any]:
    defaults = _mapping(policy.get("security_defaults"))
    entry = _mapping(_mapping(policy.get("agents")).get(agent_id))
    tools: dict[str, Any] = {
        "profile": str(entry.get("profile", defaults.get("profile", "minimal"))),
        "fs": {"workspaceOnly": bool(defaults.get("fs_workspace_only", True))},
        "exec": {"mode": str(defaults.get("exec_mode", "ask"))},
        "elevated": {"enabled": bool(defaults.get("elevated_enabled", False))},
    }
    allow = entry.get("also_allow")
    deny = entry.get("deny")
    if isinstance(allow, list) and allow:
        tools["alsoAllow"] = list(allow)
    if isinstance(deny, list) and deny:
        tools["deny"] = list(deny)
    return tools


def _ollama_provider(catalog: dict[str, Any], limits: dict[str, Any]) -> dict[str, Any]:
    models: list[dict[str, Any]] = []
    for alias, raw in _mapping(catalog.get("models")).items():
        model = _mapping(raw)
        if model.get("provider") != "ollama" or model.get("required") is not True:
            continue
        runtime_id = _model_ref(str(alias), catalog).removeprefix("ollama/")
        context_tokens = int(limits["context_tokens"])
        output_tokens = int(limits["max_output_tokens"])
        model_input = model.get("input", ["text"])
        models.append(
            {
                "id": runtime_id,
                "name": runtime_id,
                "input": list(model_input) if isinstance(model_input, list) else ["text"],
                "reasoning": "thinking" in model.get("capabilities", []),
                "contextTokens": context_tokens,
                "maxTokens": output_tokens,
                "params": {
                    "num_ctx": context_tokens,
                    "num_predict": output_tokens,
                    "keep_alive": str(limits["keep_alive"]),
                },
            }
        )
    return {
        "baseUrl": "http://127.0.0.1:11434",
        "apiKey": _environment_reference(OLLAMA_KEY_ENV),
        "api": "ollama",
        # A full answer after a long prompt can exceed five minutes.
        "timeoutSeconds": 600,
        "models": models,
    }


def cloud_model_ref(cloud: dict[str, Any]) -> str:
    """OpenClaw reference of the cloud model, as served by the local gateway."""
    gateway_policy = _mapping(cloud.get("policy"))
    model = _mapping(cloud.get("model"))
    return f"{gateway_policy['provider_id']}/{model['upstream_id']}"


def cloud_model_refs(cloud: dict[str, Any]) -> list[str]:
    provider = str(cloud["policy"]["provider_id"])
    return [cloud_model_ref(cloud), *(
        f"{provider}/{model_id}" for model_id in automatic_routes(cloud)
    )]


def _cloud_provider(cloud: dict[str, Any], limits: dict[str, Any]) -> dict[str, Any]:
    """The cloud is reached through the loopback gateway only, never directly.

    The provider holds no credential of the upstream service: OpenClaw sends a local token
    taken from the environment. The gateway alone reads the upstream key.
    """
    gateway = _mapping(cloud.get("gateway"))
    model = _mapping(cloud.get("model"))
    pricing = _mapping(model.get("pricing_usd_per_million"))
    context_tokens = int(model["context_tokens"])
    max_tokens = int(model["max_output_tokens"])
    routes = automatic_routes(cloud)
    return {
        "baseUrl": f"http://{gateway['host']}:{gateway['port']}{gateway['path_prefix']}",
        "apiKey": _environment_reference(str(gateway["token_env"])),
        "api": str(gateway["api"]),
        "timeoutSeconds": int(gateway["timeout_seconds"]),
        "models": [
            {
                "id": str(model["upstream_id"]),
                "name": str(model["display_name"]),
                "reasoning": False,
                "input": ["text"],
                "cost": {
                    "input": float(pricing["input"]),
                    "output": float(pricing["output"]),
                    "cacheRead": 0,
                    "cacheWrite": 0,
                },
                "contextWindow": context_tokens,
                "contextTokens": context_tokens,
                "maxTokens": max_tokens,
            },
            *(
                {
                    "id": alias,
                    "name": f"{route.upstream['display_name']} ({route.profile['effort']})",
                    "reasoning": False,
                    "input": ["text"],
                    "cost": {
                        "input": float(route.upstream["pricing_usd_per_million"]["input"]),
                        "output": float(route.upstream["pricing_usd_per_million"]["output"]),
                        "cacheRead": 0,
                        "cacheWrite": 0,
                    },
                    "contextWindow": context_tokens,
                    "contextTokens": context_tokens,
                    "maxTokens": int(route.profile["max_output_tokens"]),
                }
                for alias, route in routes.items()
            ),
        ],
    }


def build_openclaw_patch(
    repo_root: Path, runtime_root: Path, *, cloud_enabled: bool = False
) -> dict[str, Any]:
    """OpenClaw configuration. The cloud provider exists only when explicitly enabled."""
    catalog = root_contract(repo_root, "model_catalog.yaml")
    routing = core_contract(repo_root, "model_routing.yaml")
    tools = core_contract(repo_root, "tool_policy.yaml")
    web_policy = core_contract(repo_root, "web_policy.yaml")
    private_web = private_mode(runtime_root)
    openclaw_policy = core_contract(repo_root, "openclaw_policy.yaml")
    limits = daily_limits(repo_root)
    providers: dict[str, Any] = {"ollama": _ollama_provider(catalog, limits)}
    if cloud_enabled:
        raise ValueError("OpenRouter retiré : atelier exclusivement local")

    routes = _mapping(routing.get("agents"))
    agent_list: list[dict[str, Any]] = []
    for spec in load_agent_specs(repo_root):
        route = _mapping(routes.get(spec.agent_id))
        primary_alias = str(route.get("local_primary", spec.model))
        agent_tools = _agent_tools(spec.agent_id, tools)
        if private_web:
            agent_tools["alsoAllow"] = [
                name for name in agent_tools.get("alsoAllow", []) if name not in WEB_TOOLS
            ]
            agent_tools["deny"] = list(dict.fromkeys(
                [*agent_tools.get("deny", []), *WEB_TOOLS]
            ))
        agent_list.append(
            {
                "id": spec.agent_id,
                "name": spec.name,
                "workspace": str(runtime_root / "workspaces" / spec.agent_id),
                "model": {
                    "primary": _model_ref(primary_alias, catalog),
                    "fallbacks": [],
                },
                # Reasoning follows the role's primary model: only Ornith declares it.
                "thinkingDefault": model_thinking(repo_root, primary_alias),
                "experimental": {"localModelLean": False},
                "subagents": {"allowAgents": []},
                # A non-empty list replaces OpenClaw's bundled skills for this role.
                "skills": list(spec.skills),
                "tools": agent_tools,
            }
        )

    daily_model = _model_ref("qwen-max", catalog)
    # A per-run --model can only select a model declared here, never an arbitrary reference.
    allowed_models = [
        _model_ref(alias, catalog)
        for alias, spec in _mapping(catalog.get("models")).items()
        if _mapping(spec).get("provider") == "ollama" and _mapping(spec).get("required") is True
    ]
    defaults = _mapping(openclaw_policy.get("agents"))
    web = _mapping(web_policy.get("nominal_path"))
    global_tools = _mapping(tools.get("security_defaults"))

    from clawfedora.native_stream import opted_in

    gateway: dict[str, Any] = {
        "mode": "local",
        "bind": "loopback",
        "controlUi": {"newSessionModelDefaults": "configured"},
    }
    # Set explicit False on rollback: OpenClaw config patch is a merge, so
    # simply omitting the field would leave a previous privileged API enabled.
    gateway["http"] = {
        "endpoints": {"chatCompletions": {"enabled": opted_in(runtime_root)}}
    }

    return {
        "gateway": gateway,
        # In OpenClaw 2026.12, proactive checks are scheduled automation jobs.
        # Keep the scheduler off, including for jobs in migrated installations.
        "cron": {"enabled": False},
        "plugins": {
            "allow": ["parallel", "clawfedora-toolkit", "memory-core"],
            "slots": {"memory": "none"},
            "load": {"paths": [
                str(Path.home() / ".openclaw/lib/node_modules/@openclaw/parallel-plugin"),
                str(runtime_root / "runtime/extensions/clawfedora-toolkit"),
            ]},
            "entries": {
                "memory-core": {"enabled": False},
                "clawfedora-toolkit": {"enabled": True},
            },
        },
        "models": {"mode": "replace", "providers": providers},
        "agents": {
            "ownership": "explicit",
            "defaults": {
                "systemAgent": {"agentId": "chef-operations"},
                "skipBootstrap": bool(defaults.get("skip_bootstrap", True)),
                "bootstrapMaxChars": int(limits["bootstrap_max_chars"]),
                "bootstrapTotalMaxChars": int(limits["bootstrap_total_max_chars"]),
                "maxConcurrent": 1,
                "thinkingDefault": "off",
                "subagents": {
                    "maxConcurrent": 1,
                    "maxSpawnDepth": 1,
                    "maxChildrenPerAgent": 1,
                    "allowAgents": [],
                },
                "compaction": {
                    "keepRecentTokens": int(defaults["compaction_reserve_tokens"]),
                    "memoryFlush": {"enabled": False},
                },
                "model": {"primary": daily_model, "fallbacks": []},
                "modelPolicy": {"allow": allowed_models},
                "imageModel": {"primary": daily_model, "fallbacks": []},
                "pdfModel": {"primary": daily_model, "fallbacks": []},
                "pdfMaxMb": int(defaults.get("pdf_max_bytes_mb", 50)),
                "pdfMaxPages": int(defaults.get("pdf_max_pages", 20)),
            },
            "entries": {
                str(entry["id"]): {key: value for key, value in entry.items() if key != "id"}
                for entry in agent_list
            },
        },
        "talk": {"agentId": "chef-operations"},
        "tools": {
            "profile": str(global_tools.get("profile", "minimal")),
            # OpenClaw may default to cross-agent/all-session access if
            # omitted. This personal atelier must never expose another role's
            # conversation through a session tool, including the mentor role.
            "sessions": {"visibility": "self"},
            "agentToAgent": {"enabled": False},
            # Direct schemas: one tool call instead of search -> describe -> call,
            # which a 9B model rarely chains reliably. Affordable with the daily context.
            "toolSearch": False,
            "deny": [
                *(WEB_TOOLS if private_web else ()),
                "exec",
                "process",
                "write",
                "edit",
                "apply_patch",
                "sessions_spawn",
                "sessions_send",
                "subagents",
                "browser",
                # Introduced by OpenClaw 2026.10.2; not reviewed for our seven roles.
                "skills_read",
                # "gateway" can run an OpenClaw update: forbidden by the exact version lock.
                "gateway",
                "presence",
            ],
            "fs": {"workspaceOnly": bool(global_tools.get("fs_workspace_only", True))},
            "exec": {
                "mode": str(global_tools.get("exec_mode", "ask")),
                "applyPatch": {"workspaceOnly": True},
            },
            "elevated": {"enabled": bool(global_tools.get("elevated_enabled", False))},
            "web": {
                "search": {
                    "enabled": bool(web.get("web_search_enabled", True)) and not private_web,
                    "provider": str(web.get("search_provider", "parallel-free")),
                    "maxResults": int(web.get("max_results", 8)),
                    "timeoutSeconds": int(web.get("search_timeout_seconds", 30)),
                    "cacheTtlMinutes": int(web.get("cache_ttl_minutes", 15)),
                },
                "fetch": {
                    "enabled": bool(web.get("web_fetch_enabled", True)) and not private_web,
                    "maxChars": int(web.get("fetch_max_chars", 4000)),
                    "maxCharsCap": int(web.get("fetch_max_chars", 4000)),
                    "timeoutSeconds": 30,
                },
            },
        },
    }


def write_openclaw_patch(path: Path, patch: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(patch, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def prepare_migration_patch(patch: dict[str, Any]) -> dict[str, Any]:
    """Stage managed settings; retire roster entries separately through the native SDK."""
    result: dict[str, Any] = json.loads(json.dumps(patch))
    result["agents"]["ownership"] = "explicit"
    defaults = result["agents"]["defaults"]
    defaults["systemAgent"] = {"agentId": "chef-operations"}
    result["talk"] = {"agentId": "chef-operations"}
    defaults["pdfMaxBytesMb"] = None
    defaults["compaction"].update(reserveTokens=None, reserveTokensFloor=None)
    # Remove the provider of the former llama.cpp experiment from older installations.
    result["models"]["providers"]["intel-vulkan"] = None
    # Switching the cloud off must remove its provider from an installation that had it on.
    result["models"]["providers"].setdefault(CLOUD_PROVIDER_ID, None)
    for entry in result["agents"]["entries"].values():
        entry["default"] = None
    for retired in ("main", "redacteur-technique", "ingenieur-release-forges"):
        result["agents"]["entries"][retired] = {"default": None}
    # Do not unset agents.list: the pinned CLI redirects this legacy alias to entries.
    return result
