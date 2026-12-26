from __future__ import annotations

import json
from pathlib import Path

import pytest

from clawfedora.openclaw_config import (
    _model_ref,
    build_openclaw_patch,
    write_openclaw_patch,
)

ROOT = Path(__file__).resolve().parents[1]


def _agents_by_id(patch: dict[str, object]) -> dict[str, dict[str, object]]:
    agents_root = patch["agents"]
    assert isinstance(agents_root, dict)
    entries = agents_root["entries"]
    assert isinstance(entries, dict)
    return {key: dict(value) for key, value in entries.items() if isinstance(value, dict)}


def test_ollama_patch_has_seven_agents_and_strict_tools(tmp_path: Path) -> None:
    patch = build_openclaw_patch(ROOT, tmp_path)
    assert patch["gateway"] == {
        "mode": "local",
        "bind": "loopback",
        "port": 18789,
        "controlUi": {
            "newSessionModelDefaults": "configured",
            "automaticallyFetchFavicons": False,
            "communityInvite": False,
            "experimental": {"templates": False, "customPlugins": False},
        },
        "cliAgents": {"enabled": False},
        "terminal": {"enabled": False},
        "uploads": {"enabled": True},
        "nodes": {"pairing": {"autoApproveLocal": False, "sshVerify": False}},
        # G05-T5a (R07, R20): loopback answers no search, no clone and no `gh` login.
        "github": {"host": "127.0.0.1", "apiBaseUrl": "https://127.0.0.1/api/v3"},
        "http": {"endpoints": {"chatCompletions": {"enabled": False}}},
    }
    # G05-T5b: no model reads an attachment outside the admitted turn.
    assert patch["tools"]["media"] == {
        kind: {"enabled": False} for kind in ("image", "audio", "video")}
    assert patch["cron"] == {"enabled": False}
    assert patch["update"] == {"checkOnStart": False, "auto": {"enabled": False}}
    assert patch["telemetry"] == {"enabled": False}
    assert patch["env"] == {"shellEnv": {"enabled": False}}
    assert "heartbeat" not in patch["agents"]["defaults"]
    assert patch["plugins"]["slots"]["memory"] == "none"
    assert patch["plugins"]["entries"]["memory-core"]["enabled"] is False
    # Decided 2026-12-26. OpenClaw refuses a patch that holds its own migration markers.
    assert patch["plugins"]["entries"]["skill-workshop"] == {"enabled": False}
    assert "skill-workshop" not in patch["plugins"]["allow"] and "meta" not in patch
    # R04 (G05-T2a): conversation hooks granted to the toolkit only, for its admission.
    assert patch["plugins"]["entries"]["clawfedora-toolkit"] == {
        "enabled": True, "hooks": {"allowConversationAccess": True},
    }
    assert [
        name for name, entry in patch["plugins"]["entries"].items()
        if isinstance(entry, dict) and "hooks" in entry
    ] == ["clawfedora-toolkit"]
    models = patch["models"]
    assert isinstance(models, dict)
    providers = models["providers"]
    assert isinstance(providers, dict)
    assert set(providers) == {"ollama"}
    ollama = providers["ollama"]
    assert isinstance(ollama, dict)
    assert ollama["apiKey"] == {
        "source": "env",
        "provider": "default",
        "id": "OLLAMA_API_KEY",
    }
    assert "ollama-local" not in json.dumps(patch)

    provider_models = ollama["models"]
    assert isinstance(provider_models, list)
    by_id = {
        str(entry["id"]): entry
        for entry in provider_models
        if isinstance(entry, dict) and "id" in entry
    }
    assert set(by_id) == {
        "qwen3.5:9b-q4_K_M",
        "ornith-1.5:9b",
        "gemma4:12b-it-q4_K_M",
    }
    assert all(entry["contextTokens"] == 32768 for entry in by_id.values())
    assert all(entry["maxTokens"] == 4096 for entry in by_id.values())
    assert by_id["qwen3.5:9b-q4_K_M"]["input"] == ["text", "image"]
    assert by_id["ornith-1.5:9b"]["input"] == ["text"]
    assert patch["agents"]["defaults"]["modelPolicy"]["allow"] == [
        "ollama/qwen3.5:9b-q4_K_M", "ollama/ornith-1.5:9b",
        "ollama/gemma4:12b-it-q4_K_M",
    ]

    agents = _agents_by_id(patch)
    assert len(agents) == 7
    assert "default" not in agents["chef-operations"]
    assert all("default" not in entry for entry in agents.values())
    assert patch["agents"]["ownership"] == "explicit"
    assert patch["agents"]["defaults"]["systemAgent"] == {"agentId": "chef-operations"}
    assert patch["talk"] == {"agentId": "chef-operations"}
    assert agents["ingenieur-devops"]["model"] == {
        "primary": "ollama/ornith-1.5:9b",
        "fallbacks": [],
    }
    assert agents["expert-recherche"]["model"]["primary"] == "ollama/gemma4:12b-it-q4_K_M"
    research_tools = agents["expert-recherche"]["tools"]
    assert isinstance(research_tools, dict)
    assert research_tools["profile"] == "minimal"
    assert "browser" not in research_tools["alsoAllow"]
    security_tools = agents["ingenieur-securite"]["tools"]
    assert isinstance(security_tools, dict)
    assert security_tools["profile"] == "minimal"
    assert "write" in security_tools["deny"]

    tools = patch["tools"]
    assert isinstance(tools, dict)
    assert tools["profile"] == "minimal"
    assert tools["sessions"] == {"visibility": "self"}
    assert tools["agentToAgent"] == {"enabled": False}
    assert "skills_read" in tools["deny"]
    mentor_tools = agents["chef-operations"]["tools"]
    assert not {"sessions_list", "sessions_history", "sessions_search"}.intersection(
        mentor_tools["alsoAllow"]
    )
    assert "session_status" in mentor_tools["alsoAllow"]
    assert tools["exec"] == {"mode": "ask", "applyPatch": {"workspaceOnly": True}}
    assert tools["elevated"] == {"enabled": False}
    web = tools["web"]
    assert isinstance(web, dict)
    search = web["search"]
    assert isinstance(search, dict)
    assert search["provider"] == "parallel-free"


def test_unknown_model_alias_is_contextualized() -> None:
    with pytest.raises(ValueError, match="missing-alias"):
        _model_ref("missing-alias", {"models": {}})


def test_patch_writer_is_atomic_json(tmp_path: Path) -> None:
    patch = build_openclaw_patch(ROOT, tmp_path)
    output = write_openclaw_patch(tmp_path / "generated" / "openclaw.patch.json", patch)
    assert json.loads(output.read_text(encoding="utf-8")) == patch
    assert not output.with_suffix(output.suffix + ".tmp").exists()


def test_generated_configuration_contains_references_without_credential_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    value = "test-sensitive-value-must-never-be-persisted"
    monkeypatch.setenv("OLLAMA_API_KEY", value)
    patch = build_openclaw_patch(ROOT, tmp_path)
    assert value not in json.dumps(patch)
    providers = patch["models"]["providers"]
    assert providers["ollama"]["apiKey"]["id"] == "OLLAMA_API_KEY"
    assert set(providers) == {"ollama"}


def test_no_cloud_provider_can_be_enabled_even_by_a_legacy_caller(tmp_path: Path) -> None:
    with pytest.raises(TypeError):
        build_openclaw_patch(ROOT, tmp_path, cloud_enabled=True)  # type: ignore[call-arg]


def test_only_the_ornith_role_reasons(tmp_path: Path) -> None:
    agents = _agents_by_id(build_openclaw_patch(ROOT, tmp_path))
    levels = {agent_id: entry["thinkingDefault"] for agent_id, entry in agents.items()}
    assert levels.pop("ingenieur-devops") == "low"
    assert set(levels.values()) == {"off"}
    assert build_openclaw_patch(ROOT, tmp_path)["agents"]["defaults"]["thinkingDefault"] == "off"


def test_reasoning_requires_the_thinking_capability(tmp_path: Path) -> None:
    import shutil

    from clawfedora.core_config import model_thinking

    shutil.copytree(ROOT / "config", tmp_path / "config")
    catalog = tmp_path / "config" / "model_catalog.yaml"
    text = catalog.read_text(encoding="utf-8")
    gemma = "    approximate_weight_gib: 7.5\n"
    catalog.write_text(text.replace(gemma, "    thinking_default: low\n" + gemma), encoding="utf-8")
    with pytest.raises(ValueError, match="sans capacité thinking"):
        model_thinking(tmp_path, "gemma-expert")
    catalog.write_text(text.replace("thinking_default: low", "thinking_default: max"),
                       encoding="utf-8")
    with pytest.raises(ValueError, match="niveau de réflexion inconnu"):
        model_thinking(tmp_path, "ornith-code")
