from __future__ import annotations

import os
from hashlib import sha256
from pathlib import Path
from typing import Any

from clawfedora.artifact_exchange import (
    publish_task_outputs,
    validate_exchange_completeness,
)
from clawfedora.core_config import AGENT_IDS, core_contract, role_model
from clawfedora.document_exports import output_bytes
from clawfedora.orchestration_contract import orchestration_contract
from clawfedora.project_common import (
    aggregate_records,
    assert_no_symlinks,
    now,
    read_json,
    safe_output,
    sha256_file,
    validate_task_id,
    write_json,
)
from clawfedora.project_intake import validate_input_integrity

ANALYSIS_FIELDS = {
    "summary",
    "objectives",
    "constraints",
    "deliverables",
    "ambiguities",
    "missing_information",
    "risks",
    "decisions_required",
    "source_coverage",
}
_EARLY_ANALYSIS_STATES = {"INTAKE_READY", "ANALYZED", "CLARIFICATION_REQUIRED"}
TASK_PROMOTION_PATH = "context/task-promotion.json"


def manifest(project: Path) -> dict[str, Any]:
    return read_json(project / "project.json")


def current_status(project: Path) -> str:
    return str(manifest(project).get("status", ""))


def _policy(repo_root: Path) -> dict[str, Any]:
    return orchestration_contract(repo_root)


def _artifact(repo_root: Path, project: Path, artifact_id: str) -> Path:
    relative = dict(_policy(repo_root)["artifacts"]).get(artifact_id)
    if not relative:
        raise KeyError(f"artefact orchestration inconnu: {artifact_id}")
    return project / str(relative)


def _require(repo_root: Path, project: Path, artifact_id: str) -> dict[str, Any]:
    path = _artifact(repo_root, project, artifact_id)
    if not path.is_file():
        raise ValueError(f"artefact requis absent: {path.relative_to(project)}")
    return read_json(path)


def _assert_input_integrity(project: Path) -> None:
    failures = validate_input_integrity(project)
    if failures:
        raise ValueError(f"intégrité des entrées invalide: {failures}")


def _validate_ingestion_index(project: Path) -> list[dict[str, Any]]:
    index = read_json(project / "context" / "ingestion" / "index.json")
    documents = index.get("documents", [])
    if not isinstance(documents, list):
        raise ValueError("index ingestion: documents invalide")
    intake = (project / "intake").resolve()
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for raw in documents:
        if not isinstance(raw, dict):
            raise ValueError("index ingestion: entrée document invalide")
        document_id = str(raw.get("document_id", ""))
        relative = str(raw.get("path", ""))
        if not document_id or document_id in seen_ids:
            raise ValueError(f"index ingestion: document_id invalide/dupliqué: {document_id}")
        if relative in seen_paths:
            raise ValueError(f"index ingestion: chemin dupliqué: {relative}")
        seen_ids.add(document_id)
        seen_paths.add(relative)
        value = Path(relative)
        if value.is_absolute() or not value.parts or value.parts[0] != "intake":
            raise ValueError(f"index ingestion: chemin hors intake: {relative}")
        target = (project / value).resolve()
        if intake not in target.parents or not target.is_file():
            raise ValueError(f"index ingestion: source absente/hors intake: {relative}")
        if target.is_symlink():
            raise ValueError(f"index ingestion: source liée interdite: {relative}")
        if sha256_file(target) != str(raw.get("sha256", "")):
            raise ValueError(f"index ingestion: SHA-256 divergent: {relative}")
        if target.stat().st_size != int(raw.get("size", -1)):
            raise ValueError(f"index ingestion: taille divergente: {relative}")
        normalized.append(raw)
    actual_files = {
        f"intake/{path.relative_to(intake).as_posix()}"
        for path in intake.rglob("*")
        if path.is_file()
    }
    if seen_paths != actual_files:
        missing = sorted(actual_files - seen_paths)
        extra = sorted(seen_paths - actual_files)
        raise ValueError(f"index ingestion périmé: missing={missing} extra={extra}")
    if int(index.get("source_count", -1)) != len(normalized):
        raise ValueError("index ingestion: source_count divergent")
    return normalized


def _coverage_gate(repo_root: Path, project: Path, payload: dict[str, Any]) -> None:
    _assert_input_integrity(project)
    documents = _validate_ingestion_index(project)
    coverage = payload.get("source_coverage", [])
    if not isinstance(coverage, list):
        raise ValueError("source_coverage invalide")
    if any(not isinstance(item, dict) for item in coverage):
        raise ValueError("source_coverage doit contenir des objets")
    by_id = {str(item.get("document_id")): item for item in coverage}
    if len(by_id) != len(coverage) or "" in by_id:
        raise ValueError("source_coverage: document_id vide ou dupliqué")
    expected = {str(item["document_id"]): item for item in documents}
    if set(by_id) != set(expected):
        missing = sorted(set(expected) - set(by_id))
        extra = sorted(set(by_id) - set(expected))
        raise ValueError(f"source_coverage incomplète: missing={missing} extra={extra}")
    ingestion_policy = core_contract(repo_root, "document_ingestion_policy.yaml")
    statuses = set(ingestion_policy["coverage_statuses"])
    methods = set(ingestion_policy["coverage_methods"])
    unreadable = 0
    for document_id, source in expected.items():
        item = by_id[document_id]
        status = str(item.get("status", ""))
        method = str(item.get("method", ""))
        if status not in statuses or method not in methods:
            raise ValueError(f"source_coverage invalide pour {document_id}")
        kind = str(source.get("kind", ""))
        required_method = str(source.get("method", ""))
        if kind in {"pdf", "image"} and status != "UNREADABLE" and method != required_method:
            raise ValueError(f"{document_id}: lecture réelle via {required_method} requise")
        if status == "UNREADABLE":
            unreadable += 1
    missing_information = payload.get("missing_information", [])
    if unreadable and (not isinstance(missing_information, list) or not missing_information):
        raise ValueError("document UNREADABLE: missing_information doit exposer la limite")


def store_analysis(repo_root: Path, project: Path, payload: dict[str, Any]) -> Path:
    if current_status(project) not in _EARLY_ANALYSIS_STATES:
        raise ValueError("analyse modifiable uniquement avant la planification")
    missing = sorted(ANALYSIS_FIELDS - set(payload))
    if missing:
        raise ValueError(f"analyse incomplète: {', '.join(missing)}")
    if not str(payload["summary"]).strip():
        raise ValueError("analyse: summary vide")
    for field in ANALYSIS_FIELDS - {"summary"}:
        if not isinstance(payload[field], list):
            raise ValueError(f"analyse: {field} doit être une liste")
    _coverage_gate(repo_root, project, payload)
    path = _artifact(repo_root, project, "analysis")
    write_json(
        path,
        {"schema_version": "1.0.0", "generated_at": now(), **payload},
    )
    return path


def _question(value: Any) -> tuple[str, bool]:
    if isinstance(value, dict):
        text = str(
            value.get("question") or value.get("description") or value.get("text") or ""
        ).strip()
        return text, bool(value.get("blocking", True))
    return str(value).strip(), True


def create_clarifications(repo_root: Path, project: Path) -> Path:
    if current_status(project) not in _EARLY_ANALYSIS_STATES:
        raise ValueError("clarifications modifiables uniquement avant la planification")
    analysis = _require(repo_root, project, "analysis")
    items: list[dict[str, Any]] = []
    for source_name in ("ambiguities", "missing_information", "decisions_required"):
        values = analysis.get(source_name, [])
        if not isinstance(values, list):
            raise ValueError(f"analyse: {source_name} invalide")
        for value in values:
            text, blocking = _question(value)
            if not text:
                continue
            items.append(
                {
                    "id": f"clarification-{len(items) + 1:03d}",
                    "source": source_name,
                    "question": text,
                    "blocking": blocking,
                    "status": "OPEN",
                    "answer": None,
                }
            )
    path = _artifact(repo_root, project, "clarifications")
    write_json(
        path,
        {"schema_version": "1.0.0", "generated_at": now(), "items": items},
    )
    return path


def open_blocking_clarifications(
    repo_root: Path,
    project: Path,
) -> list[dict[str, Any]]:
    path = _artifact(repo_root, project, "clarifications")
    if not path.is_file():
        return []
    items = read_json(path).get("items", [])
    if not isinstance(items, list):
        raise ValueError("clarifications: items invalide")
    return [
        item
        for item in items
        if isinstance(item, dict)
        and item.get("blocking") is True
        and item.get("status") != "RESOLVED"
    ]


def resolve_clarification(
    repo_root: Path,
    project: Path,
    clarification_id: str,
    answer: str,
    *,
    actor: str = "human",
) -> dict[str, Any]:
    if current_status(project) != "CLARIFICATION_REQUIRED":
        raise ValueError("résolution autorisée uniquement en CLARIFICATION_REQUIRED")
    if not answer.strip():
        raise ValueError("réponse de clarification vide")
    path = _artifact(repo_root, project, "clarifications")
    payload = read_json(path)
    items = payload.get("items", [])
    if not isinstance(items, list):
        raise ValueError("clarifications: items invalide")
    for item in items:
        if isinstance(item, dict) and item.get("id") == clarification_id:
            item.update(
                {
                    "status": "RESOLVED",
                    "answer": answer.strip(),
                    "resolved_at": now(),
                    "resolved_by": actor,
                }
            )
            write_json(path, payload)
            return item
    raise KeyError(f"clarification inconnue: {clarification_id}")


def _validate_plan(tasks: list[dict[str, Any]], *, require_role_reason: bool = False) -> None:
    if not tasks:
        raise ValueError("plan: au moins une tâche requise")
    ids: set[str] = set()
    dependencies: dict[str, list[str]] = {}
    for task in tasks:
        task_id = validate_task_id(str(task.get("id", "")))
        if task_id in ids:
            raise ValueError(f"task id dupliqué: {task_id}")
        ids.add(task_id)
        role = str(task.get("role", ""))
        if role not in AGENT_IDS:
            raise ValueError(f"{task_id}: rôle inconnu: {role}")
        reason = task.get("role_reason")
        if (require_role_reason or "role_reason" in task) and (
            not isinstance(reason, str) or not reason.strip()
            or len(reason) > 240 or reason.splitlines() != [reason]
        ):
            raise ValueError(f"{task_id}: role_reason doit justifier le rôle en une ligne (240 max)")
        if task.get("learning_mode", "direct") not in ("guided", "direct"):
            raise ValueError(f"{task_id}: learning_mode guided ou direct requis")
        if "task_tier" in task and (
            type(task["task_tier"]) is not str
            or task["task_tier"] not in {"simple", "complex", "critical"}
        ):
            raise ValueError(f"{task_id}: task_tier simple, complex ou critical requis")
        if "practice_opt_in" in task and not isinstance(task["practice_opt_in"], bool):
            raise ValueError(f"{task_id}: practice_opt_in doit être booléen")
        if task.get("practice_opt_in") is True and task.get("learning_mode") != "guided":
            raise ValueError(f"{task_id}: practice_opt_in requiert learning_mode guided")
        if task.get("writing_scope", "final") not in ("final", "intermediate"):
            raise ValueError(f"{task_id}: writing_scope final ou intermediate requis")
        for field in ("title", "objective"):
            if not str(task.get(field, "")).strip():
                raise ValueError(f"{task_id}: {field} vide")
        for field in ("depends_on", "expected_outputs", "acceptance_criteria"):
            if not isinstance(task.get(field, []), list):
                raise ValueError(f"{task_id}: {field} doit être une liste")
        for field in ("expected_outputs", "acceptance_criteria"):
            values = task.get(field, [])
            if not values or any(not isinstance(v, str) or not v.strip() for v in values):
                raise ValueError(f"{task_id}: {field} non vide requis")
        from clawfedora.editorial_cycle import validate_task
        from clawfedora.project_proofs import requirement

        _outputs_are_namespaced(task_id, task["expected_outputs"])
        validate_task(task)
        for criterion in task["acceptance_criteria"]:
            requirement(criterion, task["expected_outputs"])
        for output in task["expected_outputs"]:
            if Path(output).parts[0] == "evidence" and Path(output).name.startswith(
                ("tool-", "editorial-cycle-"),
            ):
                raise ValueError("les préfixes tool- et editorial-cycle- sont réservés au worker")
            if (
                Path(output).suffix.lower() in {".pdf", ".docx", ".odt"}
                and str(Path(output).with_suffix(".md")) not in task["expected_outputs"]
            ):
                raise ValueError("PDF/DOCX/ODT: la source .md de même nom est requise dans le plan")
        dependencies[task_id] = [str(item) for item in task.get("depends_on", [])]
    for task_id, values in dependencies.items():
        unknown = [value for value in values if value not in ids]
        if unknown:
            raise ValueError(f"{task_id}: dépendances inconnues: {unknown}")
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str) -> None:
        if task_id in visiting:
            raise ValueError(f"cycle de dépendances autour de {task_id}")
        if task_id in visited:
            return
        visiting.add(task_id)
        for dependency in dependencies[task_id]:
            visit(dependency)
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in dependencies:
        visit(task_id)
    technical = {
        task["id"]
        for task in tasks
        if task["role"]
        in {"expert-recherche", "architecte-solutions", "ingenieur-devops", "ingenieur-securite"}
    }
    for task in tasks:
        if task["role"] != "redacteur-pedagogique" or task.get("writing_scope") == "intermediate":
            continue
        upstream: set[str] = set()
        queue = list(dependencies[task["id"]])
        while queue:
            value = queue.pop()
            if value not in upstream:
                upstream.add(value)
                queue.extend(dependencies[value])
        if missing := technical - upstream:
            raise ValueError(f"{task['id']}: dépendances techniques manquantes: {sorted(missing)}")


def store_plan(repo_root: Path, project: Path, payload: dict[str, Any]) -> Path:
    if current_status(project) != "ANALYZED":
        raise ValueError("plan modifiable uniquement en ANALYZED")
    if open_blocking_clarifications(repo_root, project):
        raise ValueError("clarifications bloquantes non résolues")
    _assert_input_integrity(project)
    draft = "document_draft" in payload
    if draft:
        from clawfedora.document_drafting import compile_brief

        if set(payload) != {"document_draft"}:
            raise ValueError("plan de rédaction exclusif, sans tâches supplémentaires")
        payload = compile_brief(payload["document_draft"])
    tasks = payload.get("tasks", [])
    workstreams = payload.get("workstreams", [])
    if not isinstance(tasks, list) or any(not isinstance(item, dict) for item in tasks):
        raise ValueError("plan: tasks doit être une liste d'objets")
    if not draft and any("chapter" in task for task in tasks):
        raise ValueError("champ chapter réservé aux plans de rédaction")
    if not isinstance(workstreams, list):
        raise ValueError("plan: workstreams doit être une liste")
    _validate_plan(tasks)
    from clawfedora.change_missions import check_plan

    check_plan(project, tasks)
    path = _artifact(repo_root, project, "plan")
    write_json(
        path,
        {
            "schema_version": "1.0.0",
            "generated_at": now(),
            **({"document_draft": payload["document_draft"]} if draft else {}),
            "workstreams": workstreams,
            "tasks": tasks,
        },
    )
    return path


def create_assignments(repo_root: Path, project: Path) -> Path:
    if current_status(project) != "PLANNED":
        raise ValueError("assignation autorisée uniquement en PLANNED")
    _assert_input_integrity(project)
    plan = _require(repo_root, project, "plan")
    tasks = plan.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("plan: tasks invalide")
    assignments: list[dict[str, Any]] = []
    packet_root = project / "context" / "tasks"
    packet_root.mkdir(parents=True, exist_ok=True)
    for raw in tasks:
        if not isinstance(raw, dict):
            raise ValueError("plan: task invalide")
        task_id = validate_task_id(str(raw["id"]))
        write_json(
            packet_root / f"{task_id}.json",
            {
                "schema_version": "1.0.0",
                "project_id": manifest(project)["project_id"],
                "task": raw,
                "output_roots": {
                    "work": f"work/{task_id}",
                    "deliverables": f"deliverables/{task_id}",
                    "evidence": f"evidence/{task_id}",
                    "diagrams": f"diagrams/{task_id}",
                },
            },
        )
        assignments.append(
            {
                "task_id": task_id,
                "role": raw["role"],
                "depends_on": list(raw.get("depends_on", [])),
                "status": "PENDING",
                "attempts": 0,
            }
        )
    path = _artifact(repo_root, project, "assignments")
    write_json(
        path,
        {"schema_version": "1.0.0", "generated_at": now(), "tasks": assignments},
    )
    return path


# Failures that stop a task until an approved revision (``project_revision.revise``)
# clears them. ``no_progress``: the same work would end the same way (unchanged
# correction, output limit reached). ``uncertain_execution``: the agent turn ended
# without a proven end, so a tool may already have acted: the operator checks the
# effects before any new invocation.
BLOCKING_FAILURES = {
    "no_progress": "STOPPED_NO_PROGRESS",
    "uncertain_execution": "STOPPED_UNCERTAIN",
}


def task_readiness(
    task: dict[str, Any], by_id: dict[str, dict[str, Any]], maximum: int,
) -> str:
    dependencies = task.get("depends_on", [])
    if not isinstance(dependencies, list):
        raise ValueError("assignments: depends_on invalide")
    status = task.get("status")
    if status == "PASS":
        return "COLLECTED"
    if (blocked := BLOCKING_FAILURES.get(str(task.get("failure_code")))) is not None:
        return blocked
    if status == "AWAITING_PRACTICE":
        return "AWAITING_PRACTICE"
    if status == "AWAITING_FEEDBACK":
        return "AWAITING_FEEDBACK"
    if int(task.get("attempts", 0)) - int(task.get("revision_attempt_base", 0)) >= maximum:
        return "ATTEMPTS_EXHAUSTED"
    if any(by_id.get(str(dep), {}).get("status") != "PASS" for dep in dependencies):
        return "AWAITING_DEPENDENCIES"
    return "READY"


def ready_tasks(
    repo_root: Path, project: Path, *, prefer_model: str | None = None
) -> list[dict[str, Any]]:
    if current_status(project) != "IN_PROGRESS":
        return []
    assignments = _require(repo_root, project, "assignments")
    tasks = assignments.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("assignments: tasks invalide")
    by_id = {str(item.get("task_id")): item for item in tasks if isinstance(item, dict)}
    execution = dict(_policy(repo_root)["execution"])
    maximum = int(execution["max_task_attempts"])
    ready = [
        item for item in tasks
        if isinstance(item, dict) and task_readiness(item, by_id, maximum) == "READY"
    ]
    if execution.get("model_affinity_for_independent_tasks") is True and prefer_model:
        # Stable order among equal-model tasks. Only already-ready tasks are reordered;
        # dependency constraints and the single-worker concurrency limit remain intact.
        ready.sort(key=lambda item: role_model(repo_root, str(item["role"])) != prefer_model)
    return ready[:int(execution["max_parallel_tasks"])]

def _outputs_are_namespaced(task_id: str, outputs: list[str]) -> None:
    for relative in outputs:
        parts = Path(relative).parts
        if (len(parts) < 3 or parts[1] != task_id or Path(relative).is_absolute()
                or ".." in parts or parts[0] not in {"work", "deliverables", "diagrams", "evidence"}):
            raise ValueError(f"{task_id}: sortie non namespacée: {relative}")


def _load_result_history(project: Path) -> tuple[Path, dict[str, Any], list[Any]]:
    history_path = project / "evidence" / "task_results.json"
    history = (
        read_json(history_path)
        if history_path.is_file()
        else {"schema_version": "1.0.0", "results": []}
    )
    results = history.get("results", [])
    if not isinstance(results, list):
        raise ValueError("task_results: results invalide")
    return history_path, history, results



def _reviewed_checkpoint(
    project: Path, task_id: str, digest: str,
) -> tuple[Path, dict[str, Any]]:
    from clawfedora.learning import checkpoint_path

    receipt = safe_output(project, f"evidence/{task_id}/learning-feedback.json")
    if sha256_file(receipt) != digest:
        raise ValueError("preuve du retour pédagogique modifiée avant reprise")
    feedback = read_json(receipt)
    path = checkpoint_path(project, task_id)
    checkpoint = read_json(path)
    if (
        checkpoint.get("status") not in {"AWAITING_FEEDBACK", "REVIEWED"}
        or feedback.get("submission_id") != checkpoint.get("submission_id")
    ):
        raise ValueError("soumission pédagogique différente de la tentative à reprendre")
    history = checkpoint.setdefault("feedback_history", [])
    if not isinstance(history, list):
        raise ValueError("historique pédagogique invalide")
    if feedback not in history:
        history.append(feedback)
    checkpoint.update(status="REVIEWED", feedback=feedback)
    return path, checkpoint


def _finish_task_promotion(
    repo_root: Path, project: Path, pending: dict[str, Any], *, recovering: bool,
) -> dict[str, Any]:
    if (
        pending.get("schema_version") != "1.0.0"
        or pending.get("project_id") != manifest(project)["project_id"]
        or current_status(project) != "IN_PROGRESS"
    ):
        raise ValueError("publication à reprendre hors projet ou hors état")
    result = pending.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("task_id"), str):
        raise ValueError("publication à reprendre : résultat invalide")
    task_id = validate_task_id(result["task_id"])
    attempt = result.get("attempt")
    status = result.get("status")
    if (
        type(attempt) is not int or attempt < 1
        or not isinstance(status, str) or status not in {"PASS", "FAIL"}
    ):
        raise ValueError("publication à reprendre : résultat invalide")
    assignments_path = _artifact(repo_root, project, "assignments")
    assignments = read_json(assignments_path)
    tasks = assignments["tasks"]
    task = next((item for item in tasks if item["task_id"] == task_id), None)
    if (
        task is None or task.get("role") != result["agent"]
        or task.get("revision", 0) != pending["revision"]
        or (task["attempts"], task["status"]) not in (
            (attempt - 1, pending["previous_status"]), (attempt, status),
        )
    ):
        raise ValueError("publication à reprendre : assignation divergente")
    outputs = result["outputs"]
    _outputs_are_namespaced(task_id, outputs)
    current_hashes = {path: sha256_file(safe_output(project, path)) for path in outputs}
    if pending["output_hashes"] != current_hashes:
        raise ValueError("publication à reprendre : sorties modifiées")
    history_path, history, results = _load_result_history(project)
    existing = [
        row for row in results if isinstance(row, dict)
        and row.get("task_id") == task_id and row.get("attempt") == attempt
    ]
    if len(existing) > 1:
        raise ValueError("publication à reprendre : tentative dupliquée dans l’historique")
    feedback_hash = pending.get("feedback_sha256")
    reviewed = _reviewed_checkpoint(project, task_id, feedback_hash) if feedback_hash else None

    bundles = publish_task_outputs(
        repo_root, project, producer_task_id=task_id, agent=result["agent"], attempt=attempt,
        status=status, outputs=outputs, recovering=recovering,
    )
    result["bundles"] = bundles
    if existing and existing != [result]:
        raise ValueError("publication à reprendre : tentative différente dans l’historique")
    task.update(status=status, attempts=attempt, updated_at=result["at"])
    task.pop("failure_code", None)
    if result.get("failure_code") in BLOCKING_FAILURES:
        task["failure_code"] = result["failure_code"]
    write_json(assignments_path, assignments)
    if not existing:
        results.append(result)
        write_json(history_path, history)
    if reviewed is not None:
        write_json(*reviewed)
    (project / TASK_PROMOTION_PATH).unlink()
    return result


def recover_task_promotion(
    repo_root: Path, project: Path,
) -> tuple[dict[str, Any], bool] | None:
    """Finish an interrupted result without re-invoking the producer."""
    path = project / TASK_PROMOTION_PATH
    if path.resolve() != path.absolute():
        raise ValueError("journal de publication lié")
    if not path.is_file():
        return None
    _assert_input_integrity(project)
    pending = read_json(path)
    result = _finish_task_promotion(repo_root, project, pending, recovering=True)
    return result, bool(pending.get("feedback_sha256"))


def record_task_result(
    repo_root: Path,
    project: Path,
    *,
    task_id: str,
    agent: str,
    status: str,
    outputs: list[str],
    summary: str,
    no_progress: bool = False,
    uncertain: bool = False,
) -> dict[str, Any]:
    if current_status(project) != "IN_PROGRESS":
        raise ValueError("résultat tâche autorisé uniquement en IN_PROGRESS")
    _assert_input_integrity(project)
    normalized_task_id = validate_task_id(task_id)
    normalized = status.strip().upper()
    if (
        normalized not in {"PASS", "FAIL"}
        or (no_progress or uncertain) and normalized != "FAIL"
        or no_progress and uncertain
    ):
        raise ValueError("résultat tâche: PASS ou FAIL requis")
    journal = project / TASK_PROMOTION_PATH
    if journal.resolve() != journal.absolute() or journal.exists():
        raise ValueError("publication précédente à reprendre avant un nouveau résultat")
    assignments_path = _artifact(repo_root, project, "assignments")
    assignments = read_json(assignments_path)
    tasks = assignments.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("assignments: tasks invalide")
    by_id = {str(item.get("task_id")): item for item in tasks if isinstance(item, dict)}
    task = by_id.get(normalized_task_id)
    if task is None:
        raise KeyError(f"tâche inconnue: {normalized_task_id}")
    if str(task.get("role")) != agent:
        raise PermissionError(f"{normalized_task_id}: agent attendu={task.get('role')} reçu={agent}")
    if task.get("failure_code") == "no_progress":
        raise ValueError("absence de progrès : une nouvelle reprise doit être approuvée")
    if task.get("failure_code") == "uncertain_execution":
        raise ValueError(
            "exécution incertaine : vérifier les effets puis approuver une nouvelle reprise"
        )
    dependencies = task.get("depends_on", [])
    if not isinstance(dependencies, list):
        raise ValueError(f"{normalized_task_id}: depends_on invalide")
    if any(by_id.get(str(dependency), {}).get("status") != "PASS" for dependency in dependencies):
        raise ValueError(f"{normalized_task_id}: dépendances non PASS")
    feedback_sha256 = None
    if normalized == "PASS" and task.get("status") in {"AWAITING_PRACTICE", "AWAITING_FEEDBACK"}:
        receipt_path = project / "evidence" / normalized_task_id / "learning-feedback.json"
        if task["status"] != "AWAITING_FEEDBACK" or not receipt_path.is_file():
            raise ValueError("retour pédagogique requis avant publication")
        receipt = read_json(receipt_path)
        packet = read_json(project / "context/tasks" / f"{normalized_task_id}.json")["task"]
        checkpoint = read_json(project / "context/learning/tasks" / f"{normalized_task_id}.json")
        criteria = receipt.get("criteria", [])
        hashes = receipt.get("files", {})
        if (
            checkpoint.get("status") != "AWAITING_FEEDBACK"
            or not checkpoint.get("submission_id")
            or receipt.get("submission_id") != checkpoint["submission_id"]
            or receipt.get("verdict") != "PASS"
            or receipt.get("origin") != "specialist-review"
            or not isinstance(criteria, list)
            or len(criteria) != len(packet["acceptance_criteria"])
            or not all(isinstance(item, dict) and item.get("passed") is True for item in criteria)
            or not isinstance(hashes, dict)
            or set(hashes) != set(packet["expected_outputs"])
            or hashes
            != {
                path: sha256(output_bytes(path, checkpoint["files"])).hexdigest()
                for path in checkpoint["files"]
            }
            or any(
                sha256_file(safe_output(project, path)) != digest for path, digest in hashes.items()
            )
        ):
            raise ValueError("retour pédagogique invalide ou livrables modifiés")
        feedback_sha256 = sha256_file(receipt_path)
    maximum = int(dict(_policy(repo_root)["execution"])["max_task_attempts"])
    attempt = int(task.get("attempts", 0)) + 1
    if attempt - int(task.get("revision_attempt_base", 0)) > maximum:
        raise ValueError(f"{normalized_task_id}: limite de tentatives atteinte")
    _outputs_are_namespaced(normalized_task_id, outputs)
    output_hashes = {path: sha256_file(safe_output(project, path)) for path in outputs}
    _load_result_history(project)
    result = {
        "at": now(),
        "task_id": normalized_task_id,
        "agent": agent,
        "attempt": attempt,
        "status": normalized,
        "summary": summary.strip(),
        "outputs": outputs,
        "bundles": [],
    }
    if no_progress:
        result["failure_code"] = "no_progress"
    if uncertain:
        result["failure_code"] = "uncertain_execution"
    pending = {
        "schema_version": "1.0.0", "project_id": manifest(project)["project_id"],
        "revision": task.get("revision", 0), "previous_status": task["status"],
        "output_hashes": output_hashes, "feedback_sha256": feedback_sha256, "result": result,
    }
    write_json(journal, pending)
    return _finish_task_promotion(repo_root, project, pending, recovering=False)


def all_tasks_pass(repo_root: Path, project: Path) -> bool:
    tasks = _require(repo_root, project, "assignments").get("tasks", [])
    if not isinstance(tasks, list) or not tasks:
        return False
    return all(isinstance(item, dict) and item.get("status") == "PASS" for item in tasks)


# What an audit judges, sealed in its verdict (A05): the deliverables and the plan. Follow-up
# files written after an audit (state, history, reports, package manifest) are not part of it.
AUDITED_SCOPES = ("work", "deliverables", "diagrams", "context/document-sources")
AUDITED_FILES = ("context/project_plan.json",)


def audited_inventory(project: Path) -> dict[str, str]:
    """SHA-256 of every file an audit judged, by project-relative path."""
    base = os.path.realpath(project)
    inventory: dict[str, str] = {}
    for scope in AUDITED_SCOPES:
        # Resolved and confined before any filesystem access: a linked scope is refused.
        root = os.path.realpath(os.path.join(base, scope))
        if not root.startswith(base + os.sep):
            raise ValueError(f"inventaire audité: {scope} hors du projet")
        if not os.path.isdir(root):
            continue
        if root != os.path.join(base, scope):
            raise ValueError(f"inventaire audité: {scope} lié")
        assert_no_symlinks(Path(root), label="inventaire audité")
        for path in sorted(Path(root).rglob("*")):
            if (
                path.is_file()
                and path.name != "package_manifest.json"
                and not path.name.endswith(".worker-tmp")
            ):
                inventory[path.relative_to(base).as_posix()] = sha256_file(path)
    for relative in AUDITED_FILES:
        candidate = os.path.realpath(os.path.join(base, relative))
        if not candidate.startswith(base + os.sep) or candidate != os.path.join(base, relative):
            raise ValueError(f"inventaire audité: {relative} hors du projet ou lié")
        if os.path.isfile(candidate):
            inventory[relative] = sha256_file(Path(candidate))
    return inventory


def stale_audits(
    repo_root: Path, project: Path, kinds: tuple[str, ...] = ("validation", "review")
) -> list[str]:
    """Differences between the sealed inventory of each verdict and the files now present."""
    from clawfedora.document_coherence import managed_review
    from clawfedora.document_spec import canonical_bytes

    current = audited_inventory(project)
    base = os.path.realpath(project)
    problems: list[str] = []
    tasks = read_json(project / "context/project_plan.json")["tasks"]
    documentary = managed_review(project, tasks)
    documentary_digest = sha256(canonical_bytes(documentary)).hexdigest() if documentary else None
    for kind in kinds:
        report = _require(repo_root, project, kind)
        if documentary_digest is not None and (
            report.get("document_coherence_sha256") != documentary_digest
            or documentary is None or documentary["report"]["finding_count"] != 0
        ):
            problems.append(f"{kind}: revue multiformat absente, divergente ou périmée")
        sealed = report.get("sealed_inventory")
        hashes = report.get("proof_hashes", {})
        if not isinstance(hashes, dict):
            problems.append(f"{kind}: preuves scellées invalides")
            continue
        for path, digest in hashes.items():
            expected = os.path.join(base, path)
            target = os.path.realpath(expected)
            if (not target.startswith(base + os.sep) or expected != target
                    or not os.path.isfile(target) or sha256_file(Path(target)) != digest):
                problems.append(f"{kind}: preuve périmée {path}")
        if not isinstance(sealed, dict):
            problems.append(f"{kind}: verdict sans inventaire scellé")
            continue
        changed = sorted(k for k in sealed.keys() & current.keys() if sealed[k] != current[k])
        added = sorted(current.keys() - sealed.keys())
        removed = sorted(sealed.keys() - current.keys())
        if changed or added or removed:
            problems.append(
                f"{kind}: modifiés={changed[:5]} ajoutés={added[:5]} supprimés={removed[:5]}"
            )
    return problems


def _require_fresh_audits(repo_root: Path, project: Path, kinds: tuple[str, ...]) -> None:
    problems = stale_audits(repo_root, project, kinds)
    if problems:
        raise ValueError(
            "audit périmé : livrables ou plan modifiés depuis l'audit ("
            + "; ".join(problems)
            + "). Faire une reprise approuvée de l'étape concernée pour refaire les audits."
        )


def store_verdict(
    repo_root: Path,
    project: Path,
    kind: str,
    verdict: str,
    findings: list[dict[str, Any]],
    *,
    reviewer: str,
    criteria: dict[str, Any] | None = None,
    session_id: str | None = None,
    snapshot_files: dict[str, str] | None = None,
) -> Path:
    if kind not in {"validation", "review"}:
        raise ValueError("kind doit être validation ou review")
    if reviewer != "auditeur-qualite":
        raise PermissionError("validation/review réservée à auditeur-qualite")
    normalized = verdict.strip().upper()
    if normalized not in {"PASS", "FAIL"}:
        raise ValueError("verdict doit être PASS ou FAIL")
    if any(not isinstance(item, dict) for item in findings):
        raise ValueError("findings doit être une liste d'objets")
    expected_status = "VALIDATING" if kind == "validation" else "REVIEW"
    if current_status(project) != expected_status:
        raise ValueError(f"{kind}: état {expected_status} requis")
    from clawfedora.document_coherence import AUDIT_PATH, managed_review
    from clawfedora.document_spec import canonical_bytes
    from clawfedora.project_proofs import resolve_reference

    _assert_input_integrity(project)
    tasks = read_json(project / "context/project_plan.json")["tasks"]
    documentary = managed_review(project, tasks)
    documentary_digest = sha256(canonical_bytes(documentary)).hexdigest() if documentary else None
    if documentary is not None and normalized == "PASS":
        if documentary["report"]["finding_count"]:
            raise ValueError("audit: divergence multiformat, PASS interdit")
        if (
            criteria is None or not session_id or snapshot_files is None
            or snapshot_files.get(AUDIT_PATH) != documentary_digest
        ):
            raise ValueError("audit: reçu multiformat du snapshot indépendant requis")
    proof_hashes: dict[str, str] = {}
    if criteria is not None:
        if not isinstance(criteria, dict) or set(criteria) != {t["id"] for t in tasks}:
            raise ValueError("couverture des preuves incomplète")
        assert_no_symlinks(project, label="preuves")
        for task in tasks:
            values = criteria[task["id"]]
            if not isinstance(values, list) or len(values) != len(task["acceptance_criteria"]):
                raise ValueError("couverture des critères incomplète")
            for index, value in enumerate(values, 1):
                if (
                    not isinstance(value, dict)
                    or type(value.get("passed")) is not bool
                    or not isinstance(value.get("evidence"), str)
                    or not value["evidence"].strip()
                ):
                    raise ValueError("audit: critère sans verdict booléen ou justification")
                if value["passed"] is True:
                    proof_hashes.update(resolve_reference(
                        project, task, index, value.get("reference", "")
                    ))
                elif normalized == "PASS":
                    raise ValueError("critère en échec")
    elif normalized == "PASS" and any(c.startswith("[preuve") for t in tasks
                                      for c in t["acceptance_criteria"]):
        raise ValueError("un audit avec références est requis pour les critères de preuve")
    from clawfedora.change_missions import review_fields

    path = _artifact(repo_root, project, kind)
    write_json(
        path,
        {
            "schema_version": "1.0.0",
            "generated_at": now(),
            **review_fields(project),
            "verdict": normalized,
            "reviewer": reviewer,
            "findings": findings,
            # The exact bytes judged: packaging refuses anything changed afterwards.
            "sealed_inventory": audited_inventory(project),
            "proof_hashes": proof_hashes,
            **({"document_coherence_sha256": documentary_digest}
               if documentary_digest is not None else {}),
            **({"criteria": criteria, "session_id": session_id, "snapshot_files": snapshot_files}
               if criteria is not None else {}),
        },
    )
    return path


def _verdict(repo_root: Path, project: Path, kind: str) -> str:
    return str(_require(repo_root, project, kind).get("verdict", "")).upper()


def _deliverable_records(project: Path) -> list[dict[str, Any]]:
    deliverables = project / "deliverables"
    records: list[dict[str, Any]] = []
    for path in sorted(deliverables.rglob("*")):
        if not path.is_file() or path.name == "package_manifest.json":
            continue
        records.append(
            {
                "path": path.relative_to(project).as_posix(),
                "sha256": sha256_file(path),
                "size": path.stat().st_size,
            }
        )
    return records


def _document_sources(project: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    hashes = {r["path"]: r["sha256"] for r in records}
    result = {}
    base = os.path.realpath(project)
    directory = os.path.join(base, "context", "document-sources")
    resolved = os.path.realpath(directory)
    if not resolved.startswith(base + os.sep) or resolved != directory:
        raise ValueError("répertoire des sources documentaires hors projet ou lié")
    for path in sorted(Path(resolved).glob("*.json")):
        if path.is_symlink():
            raise ValueError("métadonnées documentaires liées")
        for name, source in read_json(path).items():
            if name not in hashes:
                continue
            if (source["export_sha256"] != hashes[name]
                    or source["source_sha256"] != hashes.get(source["source"])):
                raise ValueError(f"export périmé: régénérer {name} depuis la source revue")
            result[name] = source
    return result


def validate_package(repo_root: Path, project: Path) -> list[str]:
    failures: list[str] = []
    package_manifest = _require(repo_root, project, "package_manifest")
    raw_files = package_manifest.get("files", [])
    if not isinstance(raw_files, list) or any(not isinstance(item, dict) for item in raw_files):
        return ["package_manifest: files invalide"]
    observed = _deliverable_records(project)
    if "document_sources" in package_manifest and (
        package_manifest["document_sources"] != _document_sources(project, observed)
    ):
        failures.append("package_manifest: révision des sources documentaires divergente")
    if raw_files != observed:
        failures.append("package_manifest: inventaire livrables divergent")
    if str(package_manifest.get("aggregate_sha256", "")) != aggregate_records(observed):
        failures.append("package_manifest: digest agrégé divergent")
    expected_deliverables = manifest(project).get("expected_deliverables", [])
    if not isinstance(expected_deliverables, list):
        failures.append("project.json: expected_deliverables invalide")
    else:
        observed_paths = {str(item["path"]) for item in observed}
        missing = sorted(
            str(value) for value in expected_deliverables if str(value) not in observed_paths
        )
        if missing:
            failures.append(f"package_manifest: livrables attendus absents: {missing}")
    final_report = _require(repo_root, project, "final_report")
    if final_report.get("project_id") != manifest(project).get("project_id"):
        failures.append("final_report: project_id divergent")
    if final_report.get("validation") != "PASS":
        failures.append("final_report: validation PASS absente")
    if final_report.get("review") != "PASS":
        failures.append("final_report: review PASS absente")
    if final_report.get("human_approval_required") is not True:
        failures.append("final_report: gate humain absent")
    return failures


def _assert_transition(
    repo_root: Path,
    project: Path,
    current: str,
    target: str,
    *,
    human_approved: bool,
) -> None:
    _assert_input_integrity(project)
    if target == "ANALYZED":
        _require(repo_root, project, "analysis")
        if current == "CLARIFICATION_REQUIRED" and open_blocking_clarifications(repo_root, project):
            raise ValueError("clarifications bloquantes non résolues")
    elif target == "CLARIFICATION_REQUIRED":
        if not open_blocking_clarifications(repo_root, project):
            raise ValueError("aucune clarification bloquante ouverte")
    elif target == "PLANNED":
        _require(repo_root, project, "plan")
        if open_blocking_clarifications(repo_root, project):
            raise ValueError("clarifications bloquantes non résolues")
    elif target in {"ASSIGNED", "IN_PROGRESS"}:
        _require(repo_root, project, "assignments")
    elif target == "VALIDATING":
        if not all_tasks_pass(repo_root, project):
            raise ValueError("toutes les tâches doivent être PASS")
        exchange_failures = validate_exchange_completeness(repo_root, project)
        if exchange_failures:
            raise ValueError(f"artifact exchange invalide: {exchange_failures}")
    elif target == "REVIEW":
        if _verdict(repo_root, project, "validation") != "PASS":
            raise ValueError("validation PASS requise")
        _require_fresh_audits(repo_root, project, ("validation",))
    elif target == "PACKAGING":
        if _verdict(repo_root, project, "review") != "PASS":
            raise ValueError("review PASS requise")
        _require_fresh_audits(repo_root, project, ("validation", "review"))
    elif target == "COMPLETE":
        package_failures = validate_package(repo_root, project)
        if package_failures:
            raise ValueError(f"package final invalide: {package_failures}")
        _require_fresh_audits(repo_root, project, ("validation", "review"))
        if not human_approved:
            raise PermissionError("approbation humaine finale requise")


def transition_project(
    repo_root: Path,
    project: Path,
    target: str,
    *,
    actor: str,
    reason: str,
    human_approved: bool = False,
) -> dict[str, Any]:
    if not actor.strip() or not reason.strip():
        raise ValueError("transition: actor et reason sont requis")
    payload = manifest(project)
    current = str(payload.get("status", ""))
    transitions = dict(_policy(repo_root)["transitions"])
    allowed = list(transitions.get(current, []))
    if target not in allowed:
        raise ValueError(f"transition interdite: {current} -> {target}")
    _assert_transition(
        repo_root,
        project,
        current,
        target,
        human_approved=human_approved,
    )
    timestamp = now()
    orchestration = payload.setdefault("orchestration", {"history": []})
    if not isinstance(orchestration, dict):
        raise ValueError("project.json: orchestration invalide")
    history = orchestration.setdefault("history", [])
    if not isinstance(history, list):
        raise ValueError("project.json: orchestration.history invalide")
    history.append(
        {
            "at": timestamp,
            "from": current,
            "to": target,
            "actor": actor,
            "reason": reason,
        }
    )
    payload["status"] = target
    payload["updated_at"] = timestamp
    write_json(project / "project.json", payload)
    return payload


def package_project(
    repo_root: Path,
    project: Path,
    *,
    actor: str,
) -> tuple[Path, Path]:
    _assert_input_integrity(project)
    if current_status(project) == "REVIEW":
        transition_project(
            repo_root,
            project,
            "PACKAGING",
            actor=actor,
            reason="review_passed",
        )
    if current_status(project) != "PACKAGING":
        raise ValueError("PACKAGING requis")
    # A file edited on disk after the audits must not be packaged as audited (A05).
    _require_fresh_audits(repo_root, project, ("validation", "review"))
    records = _deliverable_records(project)
    expected_deliverables = manifest(project).get("expected_deliverables", [])
    if not isinstance(expected_deliverables, list):
        raise ValueError("project.json: expected_deliverables invalide")
    observed_paths = {str(item["path"]) for item in records}
    missing = sorted(
        str(value) for value in expected_deliverables if str(value) not in observed_paths
    )
    if missing:
        raise ValueError(f"livrables attendus absents: {missing}")
    package_manifest = _artifact(repo_root, project, "package_manifest")
    write_json(
        package_manifest,
        {
            "schema_version": "1.0.0",
            "generated_at": now(),
            "files": records,
            "document_sources": _document_sources(project, records),
            "aggregate_sha256": aggregate_records(records),
        },
    )
    assignments = _require(repo_root, project, "assignments")
    tasks = assignments.get("tasks", [])
    final_report = _artifact(repo_root, project, "final_report")
    write_json(
        final_report,
        {
            "schema_version": "1.0.0",
            "generated_at": now(),
            "project_id": manifest(project)["project_id"],
            "status": "PACKAGING",
            "task_count": len(tasks) if isinstance(tasks, list) else 0,
            "validation": _verdict(repo_root, project, "validation"),
            "review": _verdict(repo_root, project, "review"),
            "human_approval_required": True,
        },
    )
    package_failures = validate_package(repo_root, project)
    if package_failures:
        raise ValueError(f"package généré invalide: {package_failures}")
    return package_manifest, final_report
