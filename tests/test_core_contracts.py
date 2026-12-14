from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from clawfedora.core_config import daily_limits
from clawfedora.core_contracts import validate_core_contracts

ROOT = Path(__file__).resolve().parents[1]


def _sandbox(tmp_path: Path) -> Path:
    shutil.copy(ROOT / "VERSION", tmp_path / "VERSION")
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "agents", tmp_path / "agents")
    return tmp_path


def _mutate_yaml(root: Path, relative: str, mutate: object) -> None:
    path = root / relative
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    assert callable(mutate)
    mutate(payload)
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def test_core_contracts_pass() -> None:
    failures, warnings = validate_core_contracts(ROOT)
    assert failures == ()
    assert warnings == ()


def test_default_agent_cannot_change_silently(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/agents.yaml",
        lambda payload: payload["policy"].__setitem__("default_agent", "ingenieur-devops"),
    )
    failures, _ = validate_core_contracts(root)
    assert any("agent par défaut" in failure for failure in failures)


def test_agent_model_must_exist_in_the_catalog(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/agents.yaml",
        lambda payload: payload["agents"]["ingenieur-devops"].__setitem__(
            "model", "autre-modele"
        ),
    )
    failures, _ = validate_core_contracts(root)
    assert any("modèle invalide pour ingenieur-devops" in failure for failure in failures)


def test_role_models_cannot_be_copied_back_into_the_routing_policy(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/model_routing.yaml",
        lambda payload: payload.__setitem__(
            "agents", {"ingenieur-devops": {"local_primary": "ornith-code"}}
        ),
    )
    failures, _ = validate_core_contracts(root)
    assert any("seulement dans agents.yaml" in failure for failure in failures)


def test_a_role_cannot_declare_a_fallback_model(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/agents.yaml",
        lambda payload: payload["agents"]["chef-operations"].__setitem__(
            "fallback", "gemma-expert"
        ),
    )
    failures, _ = validate_core_contracts(root)
    assert any("aucun modèle de repli pour chef-operations" in failure for failure in failures)


def test_exec_mode_cannot_be_weakened(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/tool_policy.yaml",
        lambda payload: payload["security_defaults"].__setitem__("exec_mode", "allow"),
    )
    failures, _ = validate_core_contracts(root)
    assert any("exec.mode=ask" in failure for failure in failures)


def test_missing_agent_asset_is_rejected(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    (root / "agents" / "auditeur-qualite" / "SOUL.md").unlink()
    failures, _ = validate_core_contracts(root)
    assert any("auditeur-qualite/SOUL.md" in failure for failure in failures)


def test_daily_limits_drift_between_contracts_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "first").mkdir()
    (tmp_path / "second").mkdir()
    root = _sandbox(tmp_path / "first")
    _mutate_yaml(
        root,
        "config/core/openclaw_policy.yaml",
        lambda payload: payload["chat"].__setitem__("max_history_bytes", 0),
    )
    failures, _ = validate_core_contracts(root)
    assert any("limites quotidiennes" in failure for failure in failures)

    root = _sandbox(tmp_path / "second")
    _mutate_yaml(
        root,
        "config/core/openclaw_policy.yaml",
        lambda payload: payload["agents"].__setitem__("context_tokens", 8192),
    )
    failures, _ = validate_core_contracts(root)
    assert any("openclaw_agent_context_tokens" in failure for failure in failures)


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("agents", "context_tokens", -32768),
        ("agents", "max_output_tokens", True),
        ("agents", "max_output_tokens", "4096"),
        ("agents", "max_output_tokens", 4096.5),
        ("agents", "compaction_reserve_tokens", 0),
        ("agents", "compaction_reserve_tokens", 32768),
        ("agents", "bootstrap_max_chars", 24001),
        ("agents", "bootstrap_total_max_chars", -1),
        ("agents", "keep_alive", True),
        ("agents", "keep_alive", " "),
        ("chat", "max_history_bytes", -1),
    ],
)
def test_daily_limits_reject_invalid_types_and_relationships(
    tmp_path: Path, section: str, key: str, value: object,
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root, "config/core/openclaw_policy.yaml",
        lambda payload: payload[section].__setitem__(key, value),
    )
    with pytest.raises(ValueError, match="limites quotidiennes"):
        daily_limits(root)
