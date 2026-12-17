from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_daily_worker import planned as planned

from clawfedora import project_engine
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import AGENT_IDS
from clawfedora.learning import awaiting, checkpoints, contract, initialize, submit, task_mode
from clawfedora.project_common import read_json, write_json
from clawfedora.project_engine import ready_tasks, transition_project
from clawfedora.project_intake import create_project
from clawfedora.project_worker import run_project_tasks, worker_lock

ROOT = Path(__file__).resolve().parents[1]


def starter(
    role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    task = json.loads(prompt.split("\n", 1)[1])
    return {
        "files": {
            path: "# Mon choix\n\nTODO: comparer les options et justifier.\n"
            for path in task["expected_outputs"]
        },
        "summary": f"{role}: comprendre le compromis; choisir puis expliquer une option.",
    }


def reviewer(
    _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = json.loads(prompt.split("\n", 1)[1])
    return {
        "verdict": "PASS",
        "feedback": "Choix motivé; limites explicitement déclarées.",
        "next_action": "Vérifier le prochain compromis.",
        "criteria": [
            {"passed": True, "evidence": "Critère illustré dans le document."}
            for _ in data["task"]["acceptance_criteria"]
        ],
    }


def payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "files": {
            path: "# Choix\n\nOption A versus B; limites et rollback explicites.\n"
            for path in item["files"]
        },
        "explanation": "J’ai comparé les contraintes et motivé mon choix.",
        "observations": "Analyse documentaire; aucun déploiement exécuté.",
        "human_approved": True,
    }


def test_new_projects_default_to_direct_and_all_roles_receive_common_context(
    tmp_path: Path,
) -> None:
    project = create_project(ROOT, tmp_path, "guided-project", "Guidé")
    assert contract(project)["mode"] == "direct"
    assert contract(project)["practice_opt_in_required"] is True
    shared = (ROOT / "agents/_shared/PEDAGOGY.md").read_text()
    assert "huit agents" not in shared and "Gemma" not in shared
    deploy_workspaces(ROOT, tmp_path)
    for role in AGENT_IDS:
        effective = (tmp_path / "workspaces" / role / "AGENTS.md").read_text()
        assert effective.startswith(shared)
        assert "laisser une action" in effective
        assert "compétence acquise" in effective



def test_adaptive_explanation_is_not_blocked_by_a_suggested_exercise(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    initialize(project, mode="adaptive")
    packet = project / "context/tasks/design-choice.json"
    data = read_json(packet)
    data["task"]["learning_mode"] = "guided"  # Suggested by a model, not accepted.
    write_json(packet, data)
    results = run_project_tasks(ROOT, runtime, project, runner=starter)
    assert len(results) == 2 and all(item["status"] == "PASS" for item in results)
    assert awaiting(project) == []
    assert (project / "deliverables/design-choice/report.md").is_file()


def test_adaptive_exercise_requires_explicit_task_opt_in(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    initialize(project, mode="adaptive")
    packet = project / "context/tasks/design-choice.json"
    data = read_json(packet)
    data["task"].update(learning_mode="guided", practice_opt_in=True)
    write_json(packet, data)
    results = run_project_tasks(ROOT, runtime, project, runner=starter)
    assert results[0]["status"] == "AWAITING_PRACTICE"
    assert awaiting(project)[0]["task_id"] == "design-choice"


def test_old_adaptive_contract_keeps_approved_guided_behaviour(
    planned: tuple[Path, Path],
) -> None:
    _runtime, project = planned
    initialize(project, mode="adaptive")
    path = project / "context/learning/contract.json"
    saved = read_json(path)
    saved.pop("practice_opt_in_required")
    write_json(path, saved)
    assert task_mode(project, {"role": "architecte-solutions"}) == "guided"
    assert task_mode(project, {"role": "redacteur-pedagogique"}) == "direct"


def test_guidance_does_not_publish_or_complete_work_and_resume_waits_for_learner(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    initialize(project, mode="guided", goals=["Comparer et vérifier une architecture"])
    calls: list[str] = []

    def guide(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls.append(role)
        assert "Mode guidé" in prompt and "ne valide aucune tâche" in prompt
        snapshots = list((runtime / "workspaces" / role).rglob("contract.json"))
        assert snapshots and read_json(snapshots[-1])["mode"] == "guided"
        return starter(role, prompt, session)

    results = run_project_tasks(ROOT, runtime, project, runner=guide)
    assert results[0]["status"] == "AWAITING_PRACTICE"
    assert calls == ["architecte-solutions"]
    assert read_json(project / "project.json")["status"] == "IN_PROGRESS"
    assert not (project / "deliverables/design-choice/report.md").exists()
    assert not (project / "context/task_results.json").exists()
    assert run_project_tasks(ROOT, runtime, project, runner=guide, resume=True) == []
    assert calls == ["architecte-solutions"]
    item = awaiting(project)[0]
    submitted = submit(ROOT, runtime, project, item["task_id"], payload(item))
    assert submitted["status"] == "AWAITING_FEEDBACK"
    assert not (project / "deliverables/design-choice/report.md").exists()
    assert ready_tasks(ROOT, project) == []
    run_project_tasks(ROOT, runtime, project, runner=reviewer)
    assert checkpoints(project)[0]["skill_acquired"] is False
    assert checkpoints(project)[0]["runtime_tested"] is False
    assert not awaiting(project)
    run_project_tasks(ROOT, runtime, project, runner=guide)
    assert calls == ["architecte-solutions", "expert-recherche"]
    item = awaiting(project)[0]
    submit(ROOT, runtime, project, item["task_id"], payload(item))
    run_project_tasks(ROOT, runtime, project, runner=reviewer)
    assert read_json(project / "project.json")["status"] == "VALIDATING"
    assert not (project / "evidence/validation_report.json").exists()


@pytest.mark.parametrize(
    "invalid",
    [
        {"human_approved": False},
        {"explanation": ""},
        {"files": {"deliverables/other/report.md": "No"}},
        {"files": {"../escape": "No"}},
    ],
)
def test_invalid_practice_does_not_promote_or_write(
    planned: tuple[Path, Path],
    invalid: dict[str, Any],
) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    run_project_tasks(ROOT, runtime, project, runner=starter)
    item = awaiting(project)[0]
    with pytest.raises(ValueError):
        submit(ROOT, runtime, project, item["task_id"], {**payload(item), **invalid})
    assert awaiting(project)
    assert not (project / "deliverables/design-choice/report.md").exists()
    assert ready_tasks(ROOT, project) == []
    with worker_lock(runtime), pytest.raises(ValueError, match="actif"):
        submit(ROOT, runtime, project, item["task_id"], payload(item))


def test_existing_projects_without_learning_contract_keep_approved_behavior(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    (project / "context/learning/contract.json").unlink()
    assert contract(project)["legacy"] is True
    results = run_project_tasks(ROOT, runtime, project, runner=starter)
    assert len(results) == 2 and all(r["status"] == "PASS" for r in results)


@pytest.mark.parametrize("identifier", ["../design-choice", "unknown-task", "research-check"])
def test_submitted_task_only_selects_an_existing_waiting_checkpoint(
    planned: tuple[Path, Path],
    identifier: str,
) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    run_project_tasks(ROOT, runtime, project, runner=starter)
    item = awaiting(project)[0]
    with pytest.raises(ValueError):
        submit(ROOT, runtime, project, identifier, payload(item))
    assert awaiting(project)[0]["task_id"] == "design-choice"
    assert not (project / "deliverables/design-choice/report.md").exists()


def test_guided_plan_cannot_be_audited_before_practice(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    run_project_tasks(ROOT, runtime, project, runner=starter)
    with pytest.raises(ValueError, match="toutes les tâches"):
        transition_project(ROOT, project, "VALIDATING", actor="auditeur-qualite", reason="skip")


@pytest.mark.parametrize("goals", [["x"] * 4, ["x" * 161], "wrong"])
def test_invalid_learning_goals_are_rejected(tmp_path: Path, goals: Any) -> None:
    with pytest.raises(ValueError):
        initialize(tmp_path, goals=goals)


def test_resume_recovers_published_guided_feedback_without_extra_model_calls(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = planned
    initialize(project, mode="guided")
    run_project_tasks(ROOT, runtime, project, runner=starter)
    item = awaiting(project)[0]
    submit(ROOT, runtime, project, item["task_id"], payload(item))
    original_write = project_engine.write_json

    def interrupt(path: Path, value: dict[str, Any]) -> None:
        if path == project / "context/learning/tasks/design-choice.json":
            raise KeyboardInterrupt
        original_write(path, value)

    with monkeypatch.context() as intercept:
        intercept.setattr(project_engine, "write_json", interrupt)
        with pytest.raises(KeyboardInterrupt):
            run_project_tasks(ROOT, runtime, project, runner=reviewer)
    assert checkpoints(project)[0]["status"] == "AWAITING_FEEDBACK"

    def never(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        pytest.fail("la reprise ne doit demander ni nouveau retour ni nouvelle contribution")

    restored = run_project_tasks(ROOT, runtime, project, runner=never, resume=True)
    assert [item["task_id"] for item in restored] == ["design-choice"]
    checkpoint = checkpoints(project)[0]
    assert checkpoint["status"] == "REVIEWED"
    assert len(checkpoint["feedback_history"]) == 1
    assert not (project / project_engine.TASK_PROMOTION_PATH).exists()
    assert [item["task_id"] for item in ready_tasks(ROOT, project)] == ["research-check"]
