from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from clawfedora import project_resume
from clawfedora.core_config import core_contract, resolve_runtime_root
from clawfedora.knowledge import build_index, note_identity, note_indexed, search, store_note
from clawfedora.learning import submit
from clawfedora.project_common import project_path, read_json
from clawfedora.project_control import request_pause
from clawfedora.project_engine import (
    create_assignments,
    create_clarifications,
    current_status,
    package_project,
    ready_tasks,
    record_task_result,
    resolve_clarification,
    store_analysis,
    store_plan,
    store_verdict,
    transition_project,
)
from clawfedora.project_intake import create_project
from clawfedora.project_revision import audit_corrections, impact, revise
from clawfedora.project_roadmap import change as roadmap_change
from clawfedora.project_roadmap import control as roadmap_control_record
from clawfedora.project_roadmap import initialize as roadmap_initialize
from clawfedora.project_roadmap import load as roadmap_load
from clawfedora.project_worker import review_project, run_project_tasks, worker_lock
from clawfedora.research_calls import UNSET_RESEARCH_CALLS
from clawfedora.research_synthetic import run_synthetic_scenario, summarize_synthetic_result
from clawfedora.storage import load_settings, require_storage


def _load_object(path: str) -> dict[str, Any]:
    payload = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON objet requis: {path}")
    return payload


_REPLAY_ERRORS = (
    OSError,
    KeyError,
    TypeError,
    ValueError,
    RuntimeError,
    sqlite3.Error,
    subprocess.SubprocessError,
)


class _NoteIdentityChanged(ValueError):
    pass


def _load_replay_scenario(path: str, scenario_id: str | None) -> dict[str, Any]:
    payload = _load_object(path)
    if set(payload) == {"scenario_id", "research_plan", "steps"}:
        if scenario_id is not None and payload.get("scenario_id") != scenario_id:
            raise ValueError("recherche: identifiant de scénario divergent")
        return payload
    if (
        set(payload) != {"classification", "network_execution", "scenarios"}
        or payload.get("classification") != "synthetic_public"
        or payload.get("network_execution") != "NOT_RUN"
    ):
        raise ValueError("recherche: scénario ou corpus synthétique invalide")
    if scenario_id is None:
        raise ValueError("recherche: --scenario-id requis pour un corpus")
    scenarios = payload["scenarios"]
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 32:
        raise ValueError("recherche: nombre de scénarios invalide")
    matches: list[dict[str, Any]] = []
    for entry in scenarios:
        if not isinstance(entry, dict) or set(entry) != {"scenario", "expected"}:
            raise ValueError("recherche: entrée de corpus invalide")
        candidate = entry["scenario"]
        if isinstance(candidate, dict) and candidate.get("scenario_id") == scenario_id:
            matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("recherche: sélection de scénario non unique")
    return matches[0]


def _replay_summary(
    result: dict[str, Any],
    persistence: str,
    note_stored: bool,
    indexed: bool,
    error: str | None = None,
) -> dict[str, Any]:
    summary = summarize_synthetic_result(result)
    summary.update({
        "assessment": "SYNTHETIC_E02_REPLAY_NOT_QUALIFIED",
        "persistence": persistence,
        "note_stored": note_stored,
        "note_indexed": indexed,
    })
    if error is not None:
        summary["error"] = error
    return summary


def _replay_refusal() -> dict[str, Any]:
    return {
        "assessment": "SYNTHETIC_E02_REPLAY_NOT_QUALIFIED",
        "synthetic": True,
        "network_execution": "NOT_RUN",
        "content_handling": "UNTRUSTED_DATA_ONLY",
        "persistence": "REFUSED",
        "note_stored": False,
        "note_indexed": False,
        "error": "REPLAY_REFUSED",
    }


def _run_research_replay(repo_root: Path, args: argparse.Namespace) -> int:
    try:
        scenario = _load_replay_scenario(str(args.file), args.scenario_id)
        policy = core_contract(repo_root, "knowledge_policy.yaml")
        result = run_synthetic_scenario(scenario, policy)
    except _REPLAY_ERRORS:
        print(json.dumps(_replay_refusal(), ensure_ascii=False))
        return 2
    if not bool(args.apply):
        payload = _replay_summary(result, "DRY_RUN", False, False)
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    if not result["sources"]:
        payload = _replay_summary(result, "NO_RECEIPTS", False, False, "NO_RECEIPTS")
        print(json.dumps(payload, ensure_ascii=False))
        return 2

    note_stored = False
    stage = "NOTE"
    outcome: int | None = None
    identity: str | None = None

    def capture_identity(digest: str) -> None:
        nonlocal identity
        identity = digest

    try:
        require_storage(_runtime(args), load_settings(repo_root))
        project = _project(args)
        with worker_lock(_runtime(args), allow_gaming=True):
            note = store_note(
                repo_root,
                project,
                f"Rejeu synthétique {result['scenario_id']}",
                "Rejeu synthetic local sans consultation Web ; E02 NOT_QUALIFIED.",
                kind="research",
                sources=result["sources"],
                research_plan=result["research_plan"],
                research_calls=result["research_calls"],
                on_stored=capture_identity,
            )
            note_stored = True
            stage = "INDEX"
            if identity is None or note_identity(repo_root, project, note) != identity:
                raise _NoteIdentityChanged
            build_index(repo_root, project)
            indexed = note_indexed(
                repo_root,
                project,
                note,
                expected_identity=identity,
            )
            if not indexed and note_identity(repo_root, project, note) != identity:
                raise _NoteIdentityChanged
            if not indexed:
                payload = _replay_summary(
                    result,
                    "INDEX_UNCONFIRMED",
                    True,
                    False,
                    "NOTE_NOT_INDEXED",
                )
                print(json.dumps(payload, ensure_ascii=False))
                outcome = 2
            else:
                payload = _replay_summary(result, "STORED_AND_INDEXED", True, True)
                print(json.dumps(payload, ensure_ascii=False))
                outcome = 0
    except _NoteIdentityChanged:
        payload = _replay_summary(
            result,
            "NOTE_IDENTITY_CHANGED",
            note_stored,
            False,
            "NOTE_IDENTITY_CHANGED",
        )
        print(json.dumps(payload, ensure_ascii=False))
        return 2
    except _REPLAY_ERRORS:
        if outcome is not None:
            return outcome
        if stage == "INDEX":
            payload = _replay_summary(result, "INDEX_FAILED", note_stored, False, "INDEX_FAILED")
        else:
            payload = _replay_summary(
                result,
                "NOTE_FAILED",
                False,
                False,
                "NOTE_PERSISTENCE_FAILED",
            )
        print(json.dumps(payload, ensure_ascii=False))
        return 2
    assert outcome is not None
    return outcome


def add_project_parser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    project = subparsers.add_parser("project", help="moteur de projets multi-agents")
    commands = project.add_subparsers(dest="project_command", required=True)

    create = commands.add_parser("create", help="créer et ingérer un projet")
    create.add_argument("--runtime-root")
    create.add_argument("--project-id", required=True)
    create.add_argument("--title", required=True)
    create.add_argument("--intake", action="append", default=[])
    create.add_argument("--source", action="append", default=[])
    create.add_argument("--deliverable", action="append", default=[])
    create.add_argument(
        "--learning-mode", choices=("adaptive", "guided", "direct"), default="direct"
    )
    create.add_argument("--learning-goal", action="append", default=[])

    practice = commands.add_parser("practice", help="soumettre le travail d’une étape guidée")
    practice.add_argument("--runtime-root")
    practice.add_argument("--project-id", required=True)
    practice.add_argument("--task-id", required=True)
    practice.add_argument("--file", required=True, help="JSON files/explanation/observations")
    practice.add_argument("--human-approved", action="store_true")

    revision = commands.add_parser("revise", help="prévoir ou approuver une reprise des dépendances")
    revision.add_argument("--runtime-root")
    revision.add_argument("--project-id", required=True)
    revision.add_argument("--task-id", required=True)
    revision.add_argument("--reason", required=True)
    revision.add_argument("--audit-sha256", help="lier la reprise à l’audit indépendant refusé")
    revision.add_argument("--human-approved", action="store_true")

    proof = commands.add_parser("proof", help="préparer ou exécuter le contrôle d’un critère")
    proof.add_argument("--runtime-root")
    proof.add_argument("--project-id", required=True)
    proof.add_argument("--task-id", required=True)
    proof.add_argument("--criterion", type=int, required=True)
    proof.add_argument("--image")
    proof.add_argument("--run-id", type=int)
    proof.add_argument("--token-file", type=Path)
    proof.add_argument("--observation")
    proof.add_argument("--result", choices=("PASS", "FAIL"))
    proof.add_argument("--apply", action="store_true")

    status = commands.add_parser("status")
    status.add_argument("--runtime-root")
    status.add_argument("--project-id", required=True)

    continuity = commands.add_parser("continuity", help="lire l’état canonique de la mission")
    continuity.add_argument("--runtime-root")
    continuity.add_argument("--project-id", required=True)

    roadmap = commands.add_parser("roadmap", help="voir les jalons de longue durée")
    roadmap.add_argument("--runtime-root")
    roadmap.add_argument("--project-id", required=True)

    roadmap_init = commands.add_parser(
        "roadmap-init", help="prévisualiser ou créer une feuille de route (sans remplacement)"
    )
    roadmap_init.add_argument("--runtime-root")
    roadmap_init.add_argument("--project-id", required=True)
    roadmap_init.add_argument("--file", required=True, help="JSON milestones/depends_on")
    roadmap_init.add_argument("--apply", action="store_true")

    roadmap_set = commands.add_parser(
        "roadmap-set", help="prévisualiser ou noter l'état opérateur d'un jalon"
    )
    roadmap_set.add_argument("--runtime-root")
    roadmap_set.add_argument("--project-id", required=True)
    roadmap_set.add_argument("--milestone-id", required=True)
    roadmap_set.add_argument(
        "--state", choices=("PLANNED", "IN_PROGRESS", "IMPLEMENTED", "ABANDONED"), required=True,
        help="Avancement : Prévu, En cours, Réalisé, Abandonné",
    )
    roadmap_set.add_argument("--blocked", action="store_true", help="en cours, mais bloqué")
    roadmap_set.add_argument("--note", required=True)
    roadmap_set.add_argument("--apply", action="store_true")

    roadmap_control = commands.add_parser(
        "roadmap-control", help="prévisualiser ou noter le contrôle d'un jalon"
    )
    roadmap_control.add_argument("--runtime-root")
    roadmap_control.add_argument("--project-id", required=True)
    roadmap_control.add_argument("--milestone-id", required=True)
    roadmap_control.add_argument(
        "--control", choices=("NOT_VERIFIED", "VERIFIED", "FAILED"), required=True,
        help="Contrôle : Non vérifié, Vérifié (preuve de jalon requise), Échec constaté",
    )
    roadmap_control.add_argument("--evidence", help="identifiant de la preuve de jalon")
    roadmap_control.add_argument("--note", required=True, help="date, cible, méthode, sortie")
    roadmap_control.add_argument("--apply", action="store_true")

    for name in ("pause", "resume", "index", "search", "remember", "research", "research-replay"):
        command = commands.add_parser(name)
        command.add_argument("--runtime-root")
        command.add_argument("--project-id", required=True)
        if name == "search":
            command.add_argument("--query", required=True)
        elif name == "remember":
            command.add_argument("--title", required=True)
            command.add_argument("--text", required=True)
        elif name in {"research", "research-replay"}:
            command.add_argument("--file", required=True)
            if name == "research-replay":
                command.add_argument("--scenario-id")
                command.add_argument("--apply", action="store_true")
        elif name == "resume":
            command.add_argument("--apply", action="store_true")

    analysis = commands.add_parser("analysis")
    analysis.add_argument("--runtime-root")
    analysis.add_argument("--project-id", required=True)
    analysis.add_argument("--file", required=True)

    clarifications = commands.add_parser("clarifications")
    clarifications.add_argument("--runtime-root")
    clarifications.add_argument("--project-id", required=True)

    resolve = commands.add_parser("resolve")
    resolve.add_argument("--runtime-root")
    resolve.add_argument("--project-id", required=True)
    resolve.add_argument("--id", required=True)
    resolve.add_argument("--answer", required=True)
    resolve.add_argument("--actor", default="human")

    edition = commands.add_parser("edition", help="assembler les chapitres collectés")
    edition.add_argument("--runtime-root")
    edition.add_argument("--project-id", required=True)
    edition.add_argument("--output-dir", type=Path, required=True)
    edition.add_argument("--formats", default="pdf,docx,odt")
    edition.add_argument("--approve")
    edition.add_argument("--apply", action="store_true")

    plan = commands.add_parser("plan")
    plan.add_argument("--runtime-root")
    plan.add_argument("--project-id", required=True)
    plan.add_argument("--file", required=True)

    assign = commands.add_parser("assign")
    assign.add_argument("--runtime-root")
    assign.add_argument("--project-id", required=True)

    ready = commands.add_parser("ready")
    ready.add_argument("--runtime-root")
    ready.add_argument("--project-id", required=True)

    queue = commands.add_parser(
        "queue", help="file persistante de quatre projets au plus, un seul worker GPU",
    )
    queue.add_argument("--runtime-root")
    queue.add_argument(
        "--action", choices=("list", "add", "pause", "resume", "cancel", "next"), default="list",
    )
    queue.add_argument("--project-id", help="requis sauf pour list et next")
    queue.add_argument("--apply", action="store_true", help="next : exécuter le passage")

    run = commands.add_parser("run", help="exécuter le plan séquentiellement via OpenClaw")
    run.add_argument("--runtime-root")
    run.add_argument("--project-id", required=True)
    run.add_argument("--apply", action="store_true")

    audit = commands.add_parser("review", help="audit des livrables dans une session séparée")
    audit.add_argument("--runtime-root")
    audit.add_argument("--project-id", required=True)
    audit.add_argument("--kind", choices=("validation", "review"), required=True)
    audit.add_argument("--apply", action="store_true")

    result = commands.add_parser("result")
    result.add_argument("--runtime-root")
    result.add_argument("--project-id", required=True)
    result.add_argument("--task-id", required=True)
    result.add_argument("--agent", required=True)
    result.add_argument("--status", choices=("PASS", "FAIL"), required=True)
    result.add_argument("--output", action="append", default=[])
    result.add_argument("--summary", required=True)

    transition = commands.add_parser("transition")
    transition.add_argument("--runtime-root")
    transition.add_argument("--project-id", required=True)
    transition.add_argument("--to", required=True)
    transition.add_argument("--actor", required=True)
    transition.add_argument("--reason", required=True)
    transition.add_argument("--human-approved", action="store_true")

    verdict = commands.add_parser("verdict")
    verdict.add_argument("--runtime-root")
    verdict.add_argument("--project-id", required=True)
    verdict.add_argument("--kind", choices=("validation", "review"), required=True)
    verdict.add_argument("--verdict", choices=("PASS", "FAIL"), required=True)
    verdict.add_argument("--reviewer", default="auditeur-qualite")
    verdict.add_argument("--findings-file")

    package = commands.add_parser("package")
    package.add_argument("--runtime-root")
    package.add_argument("--project-id", required=True)
    package.add_argument("--actor", default="ingenieur-devops")

    commands.add_parser(
        "selftest",
        help="cycle projet synthétique complet, local et sans réseau",
    )


def _runtime(args: argparse.Namespace) -> Path:
    return resolve_runtime_root(getattr(args, "runtime_root", None))


def _project(args: argparse.Namespace) -> Path:
    return project_path(_runtime(args), str(args.project_id))


def _selftest(repo_root: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="clawfedora-project-") as temporary:
        base = Path(temporary)
        runtime = base / "runtime"
        source = base / "request.md"
        source.write_text(
            "# Demande\nProduire un livrable texte validé.\n",
            encoding="utf-8",
        )
        project = create_project(
            repo_root,
            runtime,
            "selftest-project",
            "Self-test projet",
            intake_items=[source],
            expected_deliverables=["deliverables/write-report/final.md"],
        )
        index = read_json(project / "context" / "ingestion" / "index.json")
        documents = index["documents"]
        assert isinstance(documents, list)
        coverage = [
            {
                "document_id": item["document_id"],
                "status": "READ",
                "method": item["method"],
            }
            for item in documents
            if isinstance(item, dict)
        ]
        store_analysis(
            repo_root,
            project,
            {
                "summary": "Créer puis vérifier un livrable texte.",
                "objectives": ["livrable validé"],
                "constraints": ["local-first"],
                "deliverables": ["final.md"],
                "ambiguities": [],
                "missing_information": [],
                "risks": [],
                "decisions_required": [],
                "source_coverage": coverage,
            },
        )
        create_clarifications(repo_root, project)
        transition_project(
            repo_root,
            project,
            "ANALYZED",
            actor="chef-operations",
            reason="analysis_ready",
        )
        store_plan(
            repo_root,
            project,
            {
                "workstreams": ["documentation"],
                "tasks": [
                    {
                        "id": "write-report",
                        "role": "architecte-solutions",
                        "title": "Rédiger le rapport",
                        "objective": "Produire le livrable final",
                        "depends_on": [],
                        "expected_outputs": ["deliverables/write-report/final.md"],
                        "acceptance_criteria": ["fichier non vide"],
                    }
                ],
            },
        )
        transition_project(
            repo_root,
            project,
            "PLANNED",
            actor="chef-operations",
            reason="plan_ready",
        )
        create_assignments(repo_root, project)
        transition_project(
            repo_root,
            project,
            "ASSIGNED",
            actor="chef-operations",
            reason="tasks_assigned",
        )
        transition_project(
            repo_root,
            project,
            "IN_PROGRESS",
            actor="chef-operations",
            reason="execution_start",
        )
        output = project / "deliverables" / "write-report" / "final.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# Livrable\nSelf-test PASS.\n", encoding="utf-8")
        record_task_result(
            repo_root,
            project,
            task_id="write-report",
            agent="architecte-solutions",
            status="PASS",
            outputs=["deliverables/write-report/final.md"],
            summary="livrable créé",
        )
        transition_project(
            repo_root,
            project,
            "VALIDATING",
            actor="auditeur-qualite",
            reason="tasks_pass",
        )
        store_verdict(
            repo_root,
            project,
            "validation",
            "PASS",
            [],
            reviewer="auditeur-qualite",
        )
        transition_project(
            repo_root,
            project,
            "REVIEW",
            actor="auditeur-qualite",
            reason="validation_pass",
        )
        store_verdict(
            repo_root,
            project,
            "review",
            "PASS",
            [],
            reviewer="auditeur-qualite",
        )
        package_project(repo_root, project, actor="ingenieur-devops")
        transition_project(
            repo_root,
            project,
            "COMPLETE",
            actor="selftest-human",
            reason="synthetic_selftest_approval",
            human_approved=True,
        )
        return {
            "verdict": "PASS",
            "project_id": "selftest-project",
            "status": current_status(project),
        }


def run_project_command(repo_root: Path, args: argparse.Namespace) -> int:
    try:
        command = str(args.project_command)
        if command == "research-replay":
            return _run_research_replay(repo_root, args)
        if command != "selftest":
            require_storage(_runtime(args), load_settings(repo_root))
        if command == "create":
            project = create_project(
                repo_root,
                _runtime(args),
                str(args.project_id),
                str(args.title),
                intake_items=[Path(value) for value in args.intake],
                source_items=[Path(value) for value in args.source],
                expected_deliverables=list(args.deliverable),
                learning_mode=str(args.learning_mode),
                learning_goals=list(args.learning_goal),
            )
            print(f"PROJECT_CREATE_RESULT=PASS path={project}")
        elif command == "practice":
            data = _load_object(args.file)
            data["human_approved"] = args.human_approved
            print(
                json.dumps(
                    submit(repo_root, _runtime(args), _project(args), args.task_id, data),
                    ensure_ascii=False,
                )
            )
        elif command == "revise":
            with worker_lock(_runtime(args), allow_gaming=True):
                project = _project(args)
                if args.human_approved:
                    value = revise(project, args.task_id, args.reason, human_approved=True,
                                   audit_sha256=args.audit_sha256)
                else:
                    value = {"affected_tasks": impact(project, args.task_id), "applied": False}
                    if suggestions := audit_corrections(project):
                        value["audit_corrections"] = suggestions
                print(json.dumps(value, ensure_ascii=False))
        elif command == "proof":
            from clawfedora.project_proofs import collect_operator_proof

            with worker_lock(_runtime(args)):
                proof = collect_operator_proof(
                    _project(args), args.task_id, args.criterion, apply=args.apply, image=args.image,
                    run_id=args.run_id, token_file=args.token_file, observation=args.observation,
                    outcome=args.result,
                )
            print(json.dumps(proof, ensure_ascii=False))
            return 1 if proof.get("passed") is False else 0
        elif command == "status":
            project_manifest = read_json(_project(args) / "project.json")
            print(json.dumps(project_manifest, indent=2, ensure_ascii=False))
        elif command == "continuity":
            continuity_report = project_resume.overview(
                _runtime(args), _project(args), check_evidence=True, repo_root=repo_root,
            )
            print(json.dumps(continuity_report, ensure_ascii=False, indent=2))
        elif command == "roadmap":
            print(json.dumps(roadmap_load(_project(args)), ensure_ascii=False, indent=2))
        elif command == "roadmap-init":
            if args.apply:
                with worker_lock(_runtime(args), allow_gaming=True):
                    value = roadmap_initialize(_project(args), _load_object(args.file), apply=True)
            else:
                value = roadmap_initialize(_project(args), _load_object(args.file))
            print(json.dumps(value, ensure_ascii=False))
        elif command == "roadmap-set":
            if args.apply:
                with worker_lock(_runtime(args), allow_gaming=True):
                    value = roadmap_change(
                        _project(args), args.milestone_id, args.state, args.note,
                        blocked=args.blocked, apply=True,
                    )
            else:
                value = roadmap_change(
                    _project(args), args.milestone_id, args.state, args.note,
                    blocked=args.blocked,
                )
            print(json.dumps(value, ensure_ascii=False))
        elif command == "roadmap-control":
            if args.apply:
                with worker_lock(_runtime(args), allow_gaming=True):
                    value = roadmap_control_record(
                        _project(args), args.milestone_id, args.control, args.note,
                        evidence=args.evidence, apply=True,
                    )
            else:
                value = roadmap_control_record(
                    _project(args), args.milestone_id, args.control, args.note,
                    evidence=args.evidence,
                )
            print(json.dumps(value, ensure_ascii=False))
        elif command == "pause":
            request_pause(_runtime(args), _project(args))
            print("PROJECT_PAUSE=requested-at-task-boundary")
        elif command == "resume":
            if not args.apply:
                print("PROJECT_RESUME_PLAN=continue-unfinished-tasks")
            else:
                results = run_project_tasks(repo_root, _runtime(args), _project(args), resume=True)
                print(json.dumps(results, ensure_ascii=False))
                if any(result["status"] == "FAIL" for result in results):
                    return 2
                if any(result["status"] == "PAUSED" for result in results):
                    return 3
        elif command == "search":
            print(json.dumps(search(repo_root, _project(args), args.query), ensure_ascii=False))
        elif command in {"index", "remember", "research"}:
            with worker_lock(_runtime(args), allow_gaming=True):
                if command == "remember":
                    store_note(repo_root, _project(args), args.title, args.text)
                elif command == "research":
                    note = _load_object(args.file)
                    store_note(
                        repo_root,
                        _project(args),
                        note["title"],
                        note["text"],
                        kind="research",
                        sources=note["sources"],
                        research_plan=note.get("research_plan"),
                        research_calls=note.get(
                            "research_calls",
                            UNSET_RESEARCH_CALLS,
                        ),
                    )
                print(json.dumps(build_index(repo_root, _project(args)), ensure_ascii=False))
        elif command == "analysis":
            path = store_analysis(
                repo_root,
                _project(args),
                _load_object(args.file),
            )
            print(f"PROJECT_ANALYSIS={path}")
        elif command == "clarifications":
            path = create_clarifications(repo_root, _project(args))
            print(f"PROJECT_CLARIFICATIONS={path}")
        elif command == "resolve":
            item = resolve_clarification(
                repo_root,
                _project(args),
                args.id,
                args.answer,
                actor=args.actor,
            )
            print(json.dumps(item, ensure_ascii=False))
        elif command == "edition":
            from clawfedora.document_drafting import edition

            with worker_lock(_runtime(args)):
                edition_report = edition(
                    repo_root, _project(args), args.output_dir, apply=args.apply,
                    approve=args.approve, formats=tuple(args.formats.split(",")),
                )
            print(json.dumps(edition_report, ensure_ascii=False, indent=2))
        elif command == "plan":
            path = store_plan(
                repo_root,
                _project(args),
                _load_object(args.file),
            )
            print(f"PROJECT_PLAN={path}")
        elif command == "assign":
            path = create_assignments(repo_root, _project(args))
            print(f"PROJECT_ASSIGNMENTS={path}")
        elif command == "ready":
            ready = ready_tasks(repo_root, _project(args))
            print(json.dumps(ready, indent=2, ensure_ascii=False))
        elif command == "review":
            if not args.apply:
                print("PROJECT_REVIEW_PLAN=separate-readonly-auditor")
            else:
                path = review_project(repo_root, _runtime(args), _project(args), args.kind)
                print(f"PROJECT_REVIEW={path}")
                if read_json(path)["verdict"] != "PASS":
                    return 2
        elif command == "queue":
            from clawfedora import project_queue

            action = str(args.action)
            if action == "next":
                value = project_queue.run_next(repo_root, _runtime(args), apply=bool(args.apply))
            elif action == "list":
                value = project_queue.list_queue(_runtime(args))
            else:
                if not args.project_id:
                    raise ValueError("--project-id requis pour cette action")
                operation = {"add": project_queue.enqueue, "pause": project_queue.pause,
                             "resume": project_queue.resume, "cancel": project_queue.cancel}
                value = operation[action](_runtime(args), str(args.project_id))
            print(json.dumps(value, ensure_ascii=False))
            if value.get("result") in {"BUSY", "NOT_RUN"}:
                return 3
        elif command == "run":
            if not args.apply:
                print(
                    json.dumps(
                        {"dry_run": True, "ready": ready_tasks(repo_root, _project(args))},
                        ensure_ascii=False,
                    )
                )
            else:
                results = run_project_tasks(repo_root, _runtime(args), _project(args))
                print(json.dumps(results, ensure_ascii=False))
                if any(result["status"] == "FAIL" for result in results):
                    return 2
                if any(result["status"] == "PAUSED" for result in results):
                    return 3
        elif command == "result":
            result = record_task_result(
                repo_root,
                _project(args),
                task_id=args.task_id,
                agent=args.agent,
                status=args.status,
                outputs=list(args.output),
                summary=args.summary,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif command == "transition":
            payload = transition_project(
                repo_root,
                _project(args),
                args.to,
                actor=args.actor,
                reason=args.reason,
                human_approved=bool(args.human_approved),
            )
            print(f"PROJECT_STATUS={payload['status']}")
        elif command == "verdict":
            findings: list[dict[str, Any]] = []
            if args.findings_file:
                raw = json.loads(Path(args.findings_file).read_text(encoding="utf-8"))
                if not isinstance(raw, list) or any(not isinstance(item, dict) for item in raw):
                    raise ValueError("findings-file doit contenir une liste JSON d'objets")
                findings = raw
            path = store_verdict(
                repo_root,
                _project(args),
                args.kind,
                args.verdict,
                findings,
                reviewer=args.reviewer,
            )
            print(f"PROJECT_VERDICT={path}")
        elif command == "package":
            package, report = package_project(
                repo_root,
                _project(args),
                actor=args.actor,
            )
            print(f"PROJECT_PACKAGE=PASS manifest={package} report={report}")
        elif command == "selftest":
            print(json.dumps(_selftest(repo_root), ensure_ascii=False))
        else:
            raise ValueError(f"commande project inconnue: {command}")
    except (
        FileNotFoundError,
        FileExistsError,
        KeyError,
        OSError,
        PermissionError,
        RuntimeError,
        ValueError,
    ) as exc:
        print(f"PROJECT_RESULT=FAIL error={exc}")
        return 2
    return 0
