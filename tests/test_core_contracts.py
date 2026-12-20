from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from clawfedora import project_engine
from clawfedora.core_config import daily_limits
from clawfedora.core_contracts import validate_core_contracts
from clawfedora.orchestration_contract import orchestration_contract

ROOT = Path(__file__).resolve().parents[1]


def _sandbox(tmp_path: Path) -> Path:
    shutil.copy(ROOT / "VERSION", tmp_path / "VERSION")
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "agents", tmp_path / "agents")
    # Full core validation also checks skill resources and toolkit manifests.
    shutil.copytree(ROOT / "templates", tmp_path / "templates")
    shutil.copytree(ROOT / "plugins", tmp_path / "plugins")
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


@pytest.mark.parametrize("value", [0, 4001, True, "4000", None])
def test_knowledge_citation_passage_limit_is_a_bounded_integer(
    tmp_path: Path, value: object
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/knowledge_policy.yaml",
        lambda payload: payload["notes"].__setitem__("max_passage_chars", value),
    )
    failures, _ = validate_core_contracts(root)
    assert any("passages de citation" in failure for failure in failures)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_subquestions", 0),
        ("max_question_chars", True),
        ("max_subquestion_id_chars", 65),
        ("max_research_calls", 0),
        ("max_research_calls", 9),
        ("max_research_calls", True),
    ],
)
def test_knowledge_research_plan_limits_are_bounded_integers(
    tmp_path: Path,
    key: str,
    value: object,
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/knowledge_policy.yaml",
        lambda payload: payload["research"].__setitem__(key, value),
    )
    failures, _ = validate_core_contracts(root)
    assert any("limite de plan" in failure for failure in failures)


@pytest.mark.parametrize("value", [0, 5, True, "4"])
def test_knowledge_max_sources_is_a_bounded_integer(
    tmp_path: Path,
    value: object,
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root,
        "config/core/knowledge_policy.yaml",
        lambda payload: payload["notes"].__setitem__("max_sources", value),
    )
    failures, _ = validate_core_contracts(root)
    assert any("nombre maximal de sources" in failure for failure in failures)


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


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("transitions", "INTAKE_READY", ["PACKAGING"]),
        ("transitions", "COMPLETE", ["IN_PROGRESS"]),
        ("transitions", "ANALYZED", ["PLANNED"]),
        ("artifacts", "validation", "../other-project/validation.json"),
        ("artifacts", "assignments", "/tmp/assignments.json"),
        ("artifacts", "review", "evidence/validation_report.json"),
        ("engine", "native_subagent_delegation", True),
        ("engine", "local_first", False),
        ("engine", "document_ingestion_required_before_analysis", False),
        ("engine", "final_human_approval_required", False),
        ("execution", "global_inference_lock", False),
        ("execution", "owner", "model"),
        ("execution", "max_parallel_tasks", True),
        ("execution", "max_task_attempts", "2"),
        ("execution", "queue_limit", 8),
        ("execution", "task_output_namespaced_by_task", False),
        ("execution", "propagate_passed_outputs_to_dependents", False),
        ("execution", "model_affinity_for_independent_tasks", "false"),
        ("human_gates", "blocking_clarifications", False),
        ("human_gates", "destructive_actions", False),
        ("human_gates", "remote_publication", False),
        ("human_gates", "final_completion", False),
    ],
)
def test_orchestration_drift_is_refused_by_preflight_and_runtime(
    tmp_path: Path, section: str, key: str, value: object,
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root, "config/core/orchestration_policy.yaml",
        lambda payload: payload[section].__setitem__(key, value),
    )
    failures, _ = validate_core_contracts(root)
    assert any("core/orchestration:" in failure for failure in failures)
    with pytest.raises(ValueError, match="core/orchestration:"):
        orchestration_contract(root)


def test_model_affinity_remains_a_supported_boolean_option(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root, "config/core/orchestration_policy.yaml",
        lambda payload: payload["execution"].__setitem__(
            "model_affinity_for_independent_tasks", False
        ),
    )
    assert validate_core_contracts(root) == ((), ())
    assert orchestration_contract(root)["execution"]["model_affinity_for_independent_tasks"] is False


def test_runtime_transition_refuses_modified_graph_before_writing_manifest(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    project = root / "synthetic-project"
    project.mkdir()
    manifest = project / "project.json"
    manifest.write_text('{"status":"INTAKE_READY"}', encoding="utf-8")
    before = manifest.read_bytes()
    _mutate_yaml(
        root, "config/core/orchestration_policy.yaml",
        lambda payload: payload["transitions"].__setitem__("INTAKE_READY", ["PACKAGING"]),
    )
    with pytest.raises(ValueError, match="transitions canonique"):
        project_engine.transition_project(
            root, project, "PACKAGING", actor="fixture", reason="transition interdite",
        )
    assert manifest.read_bytes() == before


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("agents", "default_agent", "ingenieur-devops"),
        ("agents", "max_concurrent", 2),
        ("agents", "max_concurrent", True),
        ("gateway", "lifecycle", "systemd-system"),
        ("security", "default_llm", "remote"),
        ("security", "cloud_default_enabled", True),
    ],
)
def test_openclaw_policy_cannot_contradict_nominal_architecture(
    tmp_path: Path, section: str, key: str, value: object,
) -> None:
    root = _sandbox(tmp_path)
    _mutate_yaml(
        root, "config/core/openclaw_policy.yaml",
        lambda payload: payload[section].__setitem__(key, value),
    )
    failures, _ = validate_core_contracts(root)
    assert any("core/openclaw:" in failure for failure in failures)
