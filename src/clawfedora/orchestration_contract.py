"""Canonical orchestration boundaries shared by preflight and runtime readers.

The YAML declares the expected architecture, not permission to invent transitions
or relocate internal project proofs. Changes to these boundaries require review
of the state engine and all its readers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from clawfedora.core_config import core_contract

TRANSITIONS = {
    "INTAKE_READY": ["ANALYZED"],
    "ANALYZED": ["CLARIFICATION_REQUIRED", "PLANNED"],
    "CLARIFICATION_REQUIRED": ["ANALYZED"],
    "PLANNED": ["ASSIGNED"],
    "ASSIGNED": ["IN_PROGRESS"],
    "IN_PROGRESS": ["VALIDATING"],
    "VALIDATING": ["IN_PROGRESS", "REVIEW"],
    "REVIEW": ["IN_PROGRESS", "PACKAGING"],
    "PACKAGING": ["COMPLETE"],
    "COMPLETE": [],
}

ARTIFACTS = {
    "analysis": "context/project_analysis.json",
    "clarifications": "context/clarifications.json",
    "plan": "context/project_plan.json",
    "assignments": "context/task_assignments.json",
    "validation": "evidence/validation_report.json",
    "review": "evidence/review_report.json",
    "package_manifest": "deliverables/package_manifest.json",
    "final_report": "evidence/final_report.json",
}

ENGINE = {
    "fail_closed": True,
    "local_first": True,
    "final_human_approval_required": True,
    "document_ingestion_required_before_analysis": True,
    "artifact_exchange_fail_closed": True,
    "native_subagent_delegation": False,
}

EXECUTION = {
    "max_parallel_tasks": 1,
    "max_task_attempts": 2,
    "task_output_namespaced_by_task": True,
    "propagate_passed_outputs_to_dependents": True,
    "owner": "project-worker",
    "global_inference_lock": True,
    "queue_limit": 4,
}

HUMAN_GATES = {
    "blocking_clarifications": True,
    "destructive_actions": True,
    "remote_publication": True,
    "final_completion": True,
}


def orchestration_failures(policy: dict[str, Any]) -> tuple[str, ...]:
    failures: list[str] = []
    for key, expected in (
        ("status_flow", list(TRANSITIONS)), ("transitions", TRANSITIONS),
        ("artifacts", ARTIFACTS),
    ):
        if policy.get(key) != expected:
            failures.append(f"core/orchestration: {key} canonique requis")
    for section, required in (
        ("engine", ENGINE), ("execution", EXECUTION), ("human_gates", HUMAN_GATES),
    ):
        actual = policy.get(section)
        if not isinstance(actual, dict):
            failures.append(f"core/orchestration: section {section} invalide")
            continue
        for key, expected_value in required.items():
            value = actual.get(key)
            if type(value) is not type(expected_value) or value != expected_value:
                failures.append(f"core/orchestration: {section}.{key} divergent")
    execution = policy.get("execution")
    if not isinstance(execution, dict) or type(
        execution.get("model_affinity_for_independent_tasks")
    ) is not bool:
        failures.append("core/orchestration: affinité facultative booléenne requise")
    return tuple(failures)


def orchestration_contract(repo_root: Path) -> dict[str, Any]:
    policy = core_contract(repo_root, "orchestration_policy.yaml")
    failures = orchestration_failures(policy)
    if failures:
        raise ValueError("; ".join(failures))
    return policy
