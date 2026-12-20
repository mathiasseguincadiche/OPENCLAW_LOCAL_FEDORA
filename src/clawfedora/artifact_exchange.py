from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from clawfedora.core_config import core_contract
from clawfedora.orchestration_contract import orchestration_contract
from clawfedora.project_common import (
    aggregate_records,
    assert_no_symlinks,
    chmod_read_only_files,
    now,
    read_json,
    safe_output,
    sha256_file,
    validate_task_id,
    write_json,
)

BUNDLE_SCHEMA = "1.1.0"
LEGACY_BUNDLE_SCHEMA = "1.0.0"


def _orchestration_artifact(repo_root: Path, project: Path, artifact_id: str) -> Path:
    policy = orchestration_contract(repo_root)
    relative = dict(policy["artifacts"]).get(artifact_id)
    if not relative:
        raise KeyError(f"artefact orchestration inconnu: {artifact_id}")
    return project / str(relative)


def _plan_tasks(repo_root: Path, project: Path) -> dict[str, dict[str, Any]]:
    plan_path = _orchestration_artifact(repo_root, project, "plan")
    payload = read_json(plan_path)
    tasks = payload.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("project_plan.json: tasks invalide")
    result: dict[str, dict[str, Any]] = {}
    for raw in tasks:
        if not isinstance(raw, dict):
            raise ValueError("project_plan.json: task invalide")
        task_id = validate_task_id(str(raw.get("id", "")))
        if task_id in result:
            raise ValueError("project_plan.json: task dupliquée")
        result[task_id] = raw
    return result


def _dependencies(tasks: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    return {
        task_id: [str(value) for value in raw.get("depends_on", [])]
        for task_id, raw in tasks.items()
    }


def _dependents(
    dependencies: dict[str, list[str]],
    producer: str,
    *,
    transitive: bool,
) -> list[tuple[str, bool]]:
    if producer not in dependencies:
        raise KeyError(f"tâche productrice inconnue: {producer}")
    direct = sorted(task for task, values in dependencies.items() if producer in values)
    if not transitive:
        return [(task, True) for task in direct]
    discovered = set(direct)
    queue = list(direct)
    while queue:
        upstream = queue.pop(0)
        for task, values in dependencies.items():
            if upstream in values and task not in discovered:
                discovered.add(task)
                queue.append(task)
    return [(task, task in direct) for task in sorted(discovered)]


def _bundle_path(project: Path, producer: str, consumer: str | None, attempt: int) -> Path:
    root = project / "context" / "exchange"
    if consumer is None:
        return root / producer / "self" / f"run-{attempt:03d}"
    return root / consumer / "dependencies" / producer / f"run-{attempt:03d}"


def _make_bundle(
    project: Path,
    *,
    project_id: str,
    producer: str,
    consumer: str | None,
    agent: str,
    attempt: int,
    status: str,
    outputs: list[str],
    direct_dependency: bool | None,
    recovering: bool,
) -> Path:
    destination = _bundle_path(project, producer, consumer, attempt)
    manifest = {
        "schema_version": BUNDLE_SCHEMA,
        "project_id": project_id,
        "producer_task_id": producer,
        "consumer_task_id": consumer,
        "producer_agent": agent,
        "attempt": attempt,
        "producer_status": status,
        "direct_dependency": direct_dependency,
        "immutable_provenance": True,
        "consumer_must_not_modify_in_place": True,
    }
    if destination.resolve() != destination.absolute():
        raise ValueError("destination du bundle liée")
    if destination.exists():
        if not recovering:
            raise FileExistsError(f"bundle existe déjà: {destination.relative_to(project)}")
        errors = validate_bundle(project, destination)
        if errors:
            raise ValueError(f"bundle irrécupérable: {'; '.join(errors)}")
        existing = read_json(destination / "manifest.json")
        if (
            any(existing.get(key) != value for key, value in manifest.items())
            or {item["path"] for item in existing["files"]} != set(outputs)
            or any(sha256_file(safe_output(project, item["path"])) != item["sha256"]
                   for item in existing["files"])
        ):
            raise ValueError(f"bundle existant différent de la tentative: {destination.name}")
        return destination

    staging = destination.with_name(f".{destination.name}.staging")
    if staging.is_symlink():
        raise ValueError("préparation du bundle liée")
    if staging.exists():
        if not recovering:
            raise FileExistsError(f"préparation de bundle présente: {staging.name}")
        assert_no_symlinks(staging, label="préparation interrompue")
        shutil.rmtree(staging)
    artifact_root = staging / "artifacts"
    artifact_root.mkdir(parents=True, exist_ok=False)
    try:
        records: list[dict[str, Any]] = []
        for relative in sorted(set(outputs)):
            source = safe_output(project, relative)
            target = artifact_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            records.append({"path": relative, "sha256": sha256_file(target),
                            "size": target.stat().st_size})
        write_json(staging / "manifest.json", {
            **manifest, "generated_at": now(), "files": records,
            "aggregate_sha256": aggregate_records(records),
        })
        assert_no_symlinks(staging, label="bundle d'échange")
        chmod_read_only_files(staging)
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return destination


def publish_task_outputs(
    repo_root: Path,
    project: Path,
    *,
    producer_task_id: str,
    agent: str,
    attempt: int,
    status: str,
    outputs: list[str],
    recovering: bool = False,
) -> list[str]:
    if attempt < 1:
        raise ValueError("attempt doit être >= 1")
    normalized = status.strip().upper()
    if normalized not in {"PASS", "FAIL"}:
        raise ValueError(f"statut tâche invalide: {status}")
    policy = core_contract(repo_root, "artifact_exchange_policy.yaml")
    project_id = read_json(project / "project.json")["project_id"]
    dependencies = _dependencies(_plan_tasks(repo_root, project))
    index_path = project / str(policy.get("root", "context/exchange")) / "index.json"
    index = (
        read_json(index_path)
        if index_path.is_file()
        else {"schema_version": "1.0.0", "records": []}
    )
    records = index.setdefault("records", [])
    if not isinstance(records, list):
        raise ValueError("index artifact exchange invalide")
    by_bundle: dict[str, dict[str, Any]] = {}
    for row in records:
        if (
            not isinstance(row, dict) or not isinstance(row.get("bundle"), str)
            or row["bundle"] in by_bundle
        ):
            raise ValueError("index artifact exchange invalide")
        by_bundle[row["bundle"]] = row
    published = [
        _make_bundle(
            project,
            project_id=project_id,
            producer=producer_task_id,
            consumer=None,
            agent=agent,
            attempt=attempt,
            status=normalized,
            outputs=outputs,
            direct_dependency=None,
            recovering=recovering,
        )
    ]
    propagation = dict(policy["propagation"])
    if normalized == "PASS" and bool(propagation["direct_dependents"]):
        for consumer, direct in _dependents(
            dependencies,
            producer_task_id,
            transitive=bool(propagation["transitive_dependents"]),
        ):
            published.append(
                _make_bundle(
                    project,
                    project_id=project_id,
                    producer=producer_task_id,
                    consumer=consumer,
                    agent=agent,
                    attempt=attempt,
                    status=normalized,
                    outputs=outputs,
                    direct_dependency=direct,
                    recovering=recovering,
                )
            )
    for bundle in published:
        bundle_manifest = read_json(bundle / "manifest.json")
        relative = bundle.relative_to(project).as_posix()
        entry = {
            "producer_task_id": producer_task_id,
            "consumer_task_id": bundle_manifest["consumer_task_id"],
            "attempt": attempt,
            "status": normalized,
            "bundle": relative,
        }
        previous = by_bundle.get(relative)
        if previous is None:
            records.append({"at": now(), **entry})
        elif not recovering or any(previous.get(key) != value for key, value in entry.items()):
            raise ValueError("index différent du bundle de la tentative")
    index["updated_at"] = now()
    write_json(index_path, index)
    return [bundle.relative_to(project).as_posix() for bundle in published]


def validate_bundle(project: Path, bundle: Path) -> list[str]:
    failures: list[str] = []
    try:
        resolved = bundle.resolve(strict=True)
        if project.resolve() not in resolved.parents or resolved != bundle.absolute():
            return [f"bundle hors projet ou lié: {bundle}"]
        assert_no_symlinks(bundle, label="bundle d'échange")
    except (FileNotFoundError, ValueError) as exc:
        return [str(exc)]
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        return [f"manifest absent: {bundle.relative_to(project)}"]
    if not (bundle / "artifacts").is_dir() or {path.name for path in bundle.iterdir()} != {
        "manifest.json", "artifacts",
    }:
        return ["contenu hors du périmètre du bundle"]
    try:
        bundle_manifest = read_json(manifest_path)
    except (ValueError, OSError):
        return ["manifest illisible"]
    raw_files = bundle_manifest.get("files", [])
    if not isinstance(raw_files, list):
        return ["manifest files invalide"]
    observed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in raw_files:
        if not isinstance(raw, dict):
            failures.append("entrée manifeste invalide")
            continue
        relative = raw.get("path")
        if not isinstance(relative, str) or not relative:
            failures.append("chemin manifeste invalide")
            continue
        value = Path(relative)
        if (
            value.is_absolute() or ".." in value.parts or value.as_posix() != relative
            or relative in seen or type(raw.get("size")) is not int
        ):
            failures.append(f"entrée manifeste invalide ou dupliquée: {relative}")
            continue
        seen.add(relative)
        target = (bundle / "artifacts" / value).resolve()
        artifact_root = (bundle / "artifacts").resolve()
        if artifact_root not in target.parents or not target.is_file():
            failures.append(f"artefact absent ou hors bundle: {relative}")
            continue
        digest = sha256_file(target)
        size = target.stat().st_size
        if digest != raw.get("sha256") or size != raw.get("size"):
            failures.append(f"artefact modifié: {relative}")
        observed.append({"path": relative, "sha256": digest, "size": size})
    actual = {
        target.relative_to(bundle / "artifacts").as_posix()
        for target in (bundle / "artifacts").rglob("*") if target.is_file()
    }
    if actual != seen:
        failures.append("inventaire des artefacts divergent du manifeste")
    if aggregate_records(observed) != str(bundle_manifest.get("aggregate_sha256", "")):
        failures.append("digest agrégé invalide")
    return failures


def _current_bundle(
    project: Path, bundle: Path, assignment: dict[str, Any], expected: list[str],
    consumer: str | None,
    *,
    direct_dependency: bool | None,
) -> list[str]:
    failures = validate_bundle(project, bundle)
    if failures:
        return failures
    payload = read_json(bundle / "manifest.json")
    schema = payload.get("schema_version")
    project_id = read_json(project / "project.json")["project_id"]
    same_project = payload.get("project_id") == project_id or (
        schema == LEGACY_BUNDLE_SCHEMA and "project_id" not in payload
    )
    if (
        schema not in (BUNDLE_SCHEMA, LEGACY_BUNDLE_SCHEMA)
        or not same_project
        or "direct_dependency" not in payload or payload["direct_dependency"] is not direct_dependency
        or payload.get("producer_task_id") != assignment["task_id"]
        or payload.get("producer_agent") != assignment["role"]
        or payload.get("consumer_task_id") != consumer
        or payload.get("attempt") != assignment["attempts"]
        or payload.get("producer_status") != assignment["status"]
    ):
        return [f"identité du bundle divergente: {bundle.relative_to(project)}"]
    records = {row["path"]: row for row in payload["files"]}
    if assignment["status"] == "PASS":
        if not set(expected) <= records.keys():
            failures.append("sorties approuvées absentes du bundle")
        for relative, row in records.items():
            if Path(relative).parts[1:2] != (assignment["task_id"],):
                failures.append(f"sortie hors namespace du producteur: {relative}")
                continue
            try:
                target = safe_output(project, relative)
                if sha256_file(target) != row["sha256"] or target.stat().st_size != row["size"]:
                    failures.append(f"sortie courante divergente du bundle: {relative}")
            except (OSError, ValueError):
                failures.append(f"sortie courante absente ou invalide: {relative}")
    return failures


def validate_exchange_completeness(repo_root: Path, project: Path) -> list[str]:
    policy = core_contract(repo_root, "artifact_exchange_policy.yaml")
    assignments_path = _orchestration_artifact(repo_root, project, "assignments")
    assignments = read_json(assignments_path)
    raw_tasks = assignments.get("tasks", [])
    if not isinstance(raw_tasks, list):
        raise ValueError("task_assignments.json: tasks invalide")
    tasks = _plan_tasks(repo_root, project)
    dependencies = _dependencies(tasks)
    propagation = policy["propagation"]
    transitive = bool(propagation["transitive_dependents"])
    failures: list[str] = []
    for raw in raw_tasks:
        if not isinstance(raw, dict):
            failures.append("assignation invalide")
            continue
        task_id = str(raw.get("task_id", ""))
        attempts = int(raw.get("attempts", 0))
        status = str(raw.get("status", ""))
        if task_id not in tasks:
            failures.append(f"assignation hors plan: {task_id}")
            continue
        if attempts < 1:
            if status == "PASS":
                failures.append(f"tâche PASS sans tentative: {task_id}")
            continue
        expected = tasks[task_id]["expected_outputs"]
        self_bundle = _bundle_path(project, task_id, None, attempts)
        if not self_bundle.is_dir():
            failures.append(f"self-history absent: {task_id} run-{attempts:03d}")
        else:
            failures.extend(_current_bundle(
                project, self_bundle, raw, expected, None, direct_dependency=None,
            ))
        if status != "PASS" or not propagation["direct_dependents"]:
            continue
        for consumer, direct in _dependents(
            dependencies,
            task_id,
            transitive=transitive,
        ):
            bundle = _bundle_path(project, task_id, consumer, attempts)
            if not bundle.is_dir():
                failures.append(
                    f"propagation absente: {task_id} -> {consumer} run-{attempts:03d}"
                )
            else:
                failures.extend(_current_bundle(
                    project, bundle, raw, expected, consumer, direct_dependency=direct,
                ))
    return failures

def prepare_task_inputs(
    repo_root: Path, project: Path, task: dict[str, Any], *, session: str,
    selected_task_id: str | None = None,
) -> dict[str, Any]:
    """Resolve just the latest approved contribution of each upstream producer."""
    consumer = validate_task_id(str(task.get("id", "")))
    if selected_task_id is not None and consumer != selected_task_id:
        raise ValueError("transmission: fiche divergente de la tâche sélectionnée")
    tasks = _plan_tasks(repo_root, project)
    approved = tasks.get(consumer)
    if (
        approved is None or task.get("role") != approved.get("role")
        or task.get("depends_on", []) != approved.get("depends_on", [])
    ):
        raise ValueError("transmission: rôle ou dépendances de la fiche hors du plan approuvé")
    dependencies = _dependencies(tasks)
    raw = read_json(_orchestration_artifact(repo_root, project, "assignments")).get("tasks")
    if not isinstance(raw, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("task_id"), str) for row in raw
    ):
        raise ValueError("transmission: assignations invalides")
    assignments = {row["task_id"]: row for row in raw}
    if assignments.keys() != tasks.keys() or len(assignments) != len(raw) or any(
        row.get("role") != tasks[identifier]["role"]
        or row.get("depends_on") != tasks[identifier].get("depends_on", [])
        for identifier, row in assignments.items()
    ):
        raise ValueError("transmission: assignations différentes du plan approuvé")

    direct = set(dependencies[consumer])
    propagation = core_contract(repo_root, "artifact_exchange_policy.yaml")["propagation"]
    upstream = set(direct) if propagation["direct_dependents"] else set()
    if propagation["transitive_dependents"]:
        pending = list(upstream)
        while pending:
            parent = pending.pop()
            preceding = set(dependencies[parent]) - upstream
            pending.extend(preceding)
            upstream.update(preceding)

    inputs: list[dict[str, Any]] = []
    for producer in sorted(upstream):
        assignment = assignments.get(producer, {})
        attempt = assignment.get("attempts")
        if assignment.get("status") != "PASS" or type(attempt) is not int or attempt < 1:
            raise ValueError(f"transmission {producer} → {consumer}: tentative PASS requise")
        source = _bundle_path(project, producer, consumer, attempt)
        failures = _current_bundle(
            project, source, assignment, tasks[producer]["expected_outputs"], consumer,
            direct_dependency=producer in direct,
        )
        if failures:
            raise ValueError(f"transmission {producer} → {consumer}: {'; '.join(failures)}")
        manifest = source / "manifest.json"
        payload = read_json(manifest)
        inputs.append({
            "producer_task_id": producer,
            "producer_agent": assignment["role"],
            "attempt": attempt,
            "relationship": "direct" if producer in direct else "transitive",
            "manifest": manifest.relative_to(project).as_posix(),
            "manifest_sha256": sha256_file(manifest),
            "bundle_schema_version": payload["schema_version"],
            "files": payload["files"],
            "aggregate_sha256": payload["aggregate_sha256"],
        })
    return {
        "schema_version": "1.0.0",
        "project_id": read_json(project / "project.json")["project_id"],
        "consumer_task_id": consumer,
        "session_id": session,
        "inputs": inputs,
    }


def stage_task_inputs(project: Path, snapshot: Path, receipt: dict[str, Any]) -> None:
    """Copy validated bundles and verify the copies before exposing the snapshot."""
    for item in receipt["inputs"]:
        relative = Path(item["manifest"])
        source = project / relative.parent
        target = snapshot / relative.parent
        if source.resolve(strict=True) != source.absolute():
            raise ValueError("transmission: dossier source lié")
        assert_no_symlinks(source, label="transmission")
        shutil.copytree(source, target)
        errors = validate_bundle(snapshot, target)
        if errors or sha256_file(snapshot / relative) != item["manifest_sha256"]:
            raise ValueError("transmission: copie du bundle divergente")
    write_json(snapshot / "context/dependency-inputs.json", receipt)
    if receipt["inputs"]:
        path = (
            project / "context" / "exchange" / receipt["consumer_task_id"]
            / "handoffs" / f"{receipt['session_id']}.json"
        )
        if path.resolve() != path.absolute() or path.exists():
            raise ValueError("transmission: destination du reçu liée ou déjà utilisée")
        write_json(path, receipt)
