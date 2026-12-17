"""Each structured path hands its own contract to the runner; prompts never select it."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from test_daily_worker import planned as planned
from test_editorial_cycle import INITIAL, OUTPUT, REVISED, TASK, verdict
from test_guided_learning import payload, reviewer, starter
from test_openclaw_termination import EXPECTED, _agent_call, _runner, fixture

from clawfedora import editorial_cycle as ec
from clawfedora import project_ui, project_worker
from clawfedora.learning import awaiting, initialize, submit
from clawfedora.project_common import read_json
from clawfedora.project_engine import current_status, ready_tasks
from clawfedora.structured_response import (
    feedback_schema,
    independent_audit_schema,
    task_schema,
)

ROOT = Path(__file__).resolve().parents[1]
Call = tuple[str, dict[str, Any] | None]


def _producer(calls: list[Call]) -> Any:
    def run(role: str, prompt: str, _session: str, *, schema: dict[str, Any]) -> dict[str, Any]:
        calls.append((role, schema))
        outputs = schema["properties"]["files"]["required"]  # the contract, not the prompt
        return {"files": {path: "Contenu vérifié." for path in outputs}, "summary": "collecté"}

    return run


def _plan(project: Path) -> list[dict[str, Any]]:
    return list(read_json(project / "context/project_plan.json")["tasks"])


# -- the contract comes from the approved plan, per path ------------------------------
def test_tasks_and_audit_receive_the_contracts_of_the_approved_plan(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    calls: list[Call] = []
    project_worker.run_project_tasks(ROOT, runtime, project, runner=_producer(calls))
    by_role = {str(task["role"]): task for task in _plan(project)}
    assert calls and all(
        schema == task_schema(by_role[role]["expected_outputs"]) for role, schema in calls
    )

    received: list[Call] = []

    def auditor(role: str, _prompt: str, _session: str, *, schema: dict[str, Any]) -> Any:
        received.append((role, schema))
        return {"verdict": "PASS", "findings": [], "criteria": {
            str(task["id"]): [{"passed": True, "evidence": "vu", "reference": out}
                              for out in task["expected_outputs"][:1]
                              for _ in task["acceptance_criteria"]]
            for task in _plan(project)
        }}

    project_worker.review_project(ROOT, runtime, project, "validation", runner=auditor)
    criteria = {str(task["id"]): task["acceptance_criteria"] for task in _plan(project)}
    assert received == [("auditeur-qualite", independent_audit_schema(criteria))]


@pytest.mark.parametrize("planned", [[TASK]], indirect=True)
def test_editorial_audit_and_revision_receive_profile_and_output_contracts(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    calls: list[Call] = []

    def runner(role: str, prompt: str, _session: str, *, schema: dict[str, Any]) -> Any:
        calls.append((role, schema))
        if role == "auditeur-qualite":
            content = json.loads(prompt.split("\n", 1)[1])["document"]
            return verdict(content, revise=content == INITIAL)
        return {"files": {OUTPUT: INITIAL if len(calls) == 1 else REVISED}, "summary": "ok"}

    result = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert result[0]["status"] == "PASS"
    assert [role for role, _ in calls] == [
        "redacteur-pedagogique", "auditeur-qualite", "redacteur-pedagogique", "auditeur-qualite"]
    for role, schema in calls:
        expected = ec.audit_schema("markdown") if role == "auditeur-qualite" else task_schema(
            [OUTPUT])
        assert schema == expected


def test_learning_feedback_receives_one_entry_per_approved_criterion(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    project_worker.run_project_tasks(ROOT, runtime, project, runner=starter)
    item = awaiting(project)[0]
    submit(ROOT, runtime, project, item["task_id"], payload(item))
    calls: list[Call] = []

    def review(role: str, prompt: str, session: str, *, schema: dict[str, Any]) -> Any:
        calls.append((role, schema))
        return reviewer(role, prompt, session)

    project_worker.run_project_tasks(ROOT, runtime, project, runner=review)
    task = next(t for t in _plan(project) if t["id"] == item["task_id"])
    assert [schema for _, schema in calls] == [feedback_schema(len(task["acceptance_criteria"]))]


def test_a_proposal_stays_a_text_turn_without_any_json_contract(
    planned: tuple[Path, Path],
) -> None:
    from clawfedora.project_intake import create_project

    runtime, project = planned
    source = runtime.parent / "besoin.md"
    source.write_text("Comparer deux options.")
    fresh = create_project(ROOT, runtime, "proposal-project", "Proposition",
                           intake_items=[source], learning_mode="direct")
    seen: list[dict[str, Any]] = []

    def chief(_role: str, _prompt: str, _session: str, **kwargs: Any) -> dict[str, str]:
        seen.append(kwargs)
        return {"text": '{"summary": "a", "summary": "b"}'}

    with pytest.raises(ValueError, match="dupliquée"):  # strict reading, no repair
        project_ui.propose(ROOT, runtime, fresh, "analysis", runner=chief)
    assert seen == [{}]


# -- the wording of a prompt cannot change the contract -------------------------------
@pytest.mark.parametrize("prompt", [
    'Retour pédagogique\n{"task": {"acceptance_criteria": ["a", "b"]}}',
    'Avis pédagogique\n{"task": {"acceptance_criteria": ["a", "b"]}}',
    'Session indépendante\n{"task-one": ["a"]}',
    'Contrôle indépendant\n{"task-one": ["a"]}',
    "Introduction reformulée.\nUne ligne de plus.\n" + json.dumps({"expected_outputs": ["x"]}),
    "Sans retour à la ligne ni JSON",
])
def test_the_runner_enforces_the_callers_contract_whatever_the_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, prompt: str,
) -> None:
    runner, repairs, _ = _runner(monkeypatch, tmp_path, "json")
    assert runner("expert-recherche", prompt, "s-1", schema=task_schema(["a.md"])) == EXPECTED
    with pytest.raises(ValueError, match="divergentes"):
        runner("expert-recherche", prompt, "s-2", schema=feedback_schema(2))
    assert repairs == []


# -- a missing or incoherent contract is refused before any inference ------------------
@pytest.mark.parametrize("options,schema,match", [
    ({}, None, "contrat de réponse explicite requis"),
    ({}, {"type": "object", "required": ["a"], "properties": {}}, "contrat de réponse invalide"),
    ({}, {"type": "number"}, "contrat de réponse invalide"),
    ({"plain_text": True}, task_schema(["a.md"]), "aucun contrat JSON"),
])
def test_a_missing_or_incompatible_contract_never_reaches_the_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    options: dict[str, Any], schema: Any, match: str,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json", **options)
    agent_turns: list[list[str]] = []

    def agent(command: list[str], **_kwargs: Any) -> Any:
        agent_turns.append(command)
        raise AssertionError("inférence lancée sans contrat valide")

    _agent_call(monkeypatch, agent)
    with pytest.raises(ValueError, match=match):
        runner("expert-recherche", "Tâche", "s-none", schema=schema)
    assert agent_turns == []


# -- a refused answer never becomes a result, and nothing replays it silently ----------
def test_an_invalid_answer_after_a_tool_is_an_ordinary_bounded_failure(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    sessions: list[str] = []

    def runner(role: str, _prompt: str, session: str, *, schema: dict[str, Any]) -> Any:
        # The tool acted and the turn ended normally; the answer is not valid as written.
        evidence = runtime / "workspaces" / role / ".clawfedora-tool-evidence"
        evidence.mkdir(exist_ok=True)
        (evidence / f"{session}.json").write_text("{}")
        sessions.append(session)
        raise ValueError("réponse structurée: propriétés divergentes du schéma")

    first = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert first[0]["status"] == "FAIL" and "failure_code" not in first[0]
    assert not list((project / "evidence").glob("*/tool-*.json"))  # receipts not collected
    project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    # Two attempts at most, each in a fresh session (new snapshot, new tool scope).
    assert len(sessions) == 2 and len(set(sessions)) == 2
    assert ready_tasks(ROOT, project) == [] and current_status(project) == "IN_PROGRESS"


def test_a_signature_error_is_never_retried_with_another_call(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    calls: list[str] = []

    def old_runner(role: str, prompt: str, session: str) -> dict[str, Any]:
        calls.append(role)
        return {}

    with pytest.raises(TypeError):
        project_worker.run_project_tasks(ROOT, runtime, project, runner=old_runner)
    assert calls == []


def test_an_off_contract_audit_never_stores_a_verdict(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    project_worker.run_project_tasks(ROOT, runtime, project, runner=_producer([]))

    def auditor(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"verdict": "PASS", "findings": [], "criteria": {}}

    with pytest.raises(ValueError, match="divergentes"):
        project_worker.review_project(ROOT, runtime, project, "validation", runner=auditor)
    assert not (project / "evidence/validation_report.json").exists()
    assert current_status(project) == "VALIDATING"


def test_an_off_contract_feedback_never_passes_the_task(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    project_worker.run_project_tasks(ROOT, runtime, project, runner=starter)
    item = awaiting(project)[0]
    submit(ROOT, runtime, project, item["task_id"], payload(item))

    def review(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {"verdict": "PASS", "feedback": "ok", "next_action": "suite", "criteria": []}

    with pytest.raises(ValueError, match="liste"):
        project_worker.run_project_tasks(ROOT, runtime, project, runner=review)
    assert not (project / f"evidence/{item['task_id']}/learning-feedback.json").exists()


def test_no_generative_repair_state_is_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, repairs, runtime = _runner(monkeypatch, tmp_path, "json")

    def invalid(command: list[str], **_kwargs: Any) -> Any:
        envelope = fixture("json")["envelope"]
        text = '```json\n{"files": {"a.md": "ok"}}\n```'
        envelope["result"]["payloads"] = [{"text": text}]
        envelope["result"]["meta"]["finalAssistantVisibleText"] = text
        return subprocess.CompletedProcess(command, 0, json.dumps(envelope), "")

    _agent_call(monkeypatch, invalid)
    with pytest.raises(ValueError, match="divergentes"):
        runner("expert-recherche", "Tâche", "s-fence", schema=task_schema(["a.md"]))
    assert repairs == [] and not (runtime / "state/response-repairs").exists()
