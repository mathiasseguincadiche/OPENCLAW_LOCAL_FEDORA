from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from clawfedora import browser_session as browser
from clawfedora import browser_worker
from clawfedora import github_audit_campaign as github_campaign
from clawfedora import github_document_inventory as github_inventory
from clawfedora import github_document_links as github_links
from clawfedora import github_worker_audit as github_audit
from clawfedora import notion_native_inventory as ni
from clawfedora import notion_worker_audit as notion
from clawfedora import notion_write as nw
from clawfedora.agent_tools import invoke
from clawfedora.agents import deploy_workspaces
from clawfedora.artifact_exchange import prepare_task_inputs
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.project_common import read_json, sha256_file, write_json
from clawfedora.project_control import progress, request_pause
from clawfedora.project_engine import (
    create_assignments,
    create_clarifications,
    ready_tasks,
    store_analysis,
    store_plan,
    transition_project,
)
from clawfedora.project_intake import create_project
from clawfedora.project_worker import _collect, review_project, run_project_tasks, worker_lock
from clawfedora.usage_view import activity

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def planned(tmp_path: Path, request: pytest.FixtureRequest) -> tuple[Path, Path]:
    runtime = tmp_path / "runtime"
    deploy_workspaces(ROOT, runtime)
    source = tmp_path / "request.md"
    source.write_text("Comparer deux architectures puis documenter le choix.")
    project = create_project(
        ROOT, runtime, "daily-project", "Daily", intake_items=[source], learning_mode="direct"
    )
    documents = read_json(project / "context/ingestion/index.json")["documents"]
    analysis = {
        key: []
        for key in (
            "objectives",
            "constraints",
            "deliverables",
            "ambiguities",
            "missing_information",
            "risks",
            "decisions_required",
        )
    }
    store_analysis(
        ROOT,
        project,
        {
            **analysis,
            "summary": "Comparer et documenter",
            "source_coverage": [
                {"document_id": item["document_id"], "status": "READ", "method": item["method"]}
                for item in documents
            ],
        },
    )
    create_clarifications(ROOT, project)
    transition_project(ROOT, project, "ANALYZED", actor="chef-operations", reason="analysis")
    tasks = []
    for task_id, role, dependencies in (
        ("design-choice", "architecte-solutions", []),
        ("research-check", "expert-recherche", ["design-choice"]),
    ):
        tasks.append(
            {
                "id": task_id,
                "role": role,
                "title": task_id,
                "objective": "Documenter",
                "depends_on": dependencies,
                "expected_outputs": [f"deliverables/{task_id}/report.md"],
                "acceptance_criteria": ["Deux options et justification"],
            }
        )
    selected = getattr(request, "param", tasks)
    store_plan(ROOT, project, selected if isinstance(selected, dict) else {
        "workstreams": ["documentation"], "tasks": selected,
    })
    transition_project(ROOT, project, "PLANNED", actor="chef-operations", reason="plan")
    create_assignments(ROOT, project)
    transition_project(ROOT, project, "ASSIGNED", actor="chef-operations", reason="assign")
    return runtime, project


def test_worker_executes_dependency_order_then_requires_real_review(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    calls: list[str] = []
    sessions: set[str] = set()

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls.append(role)
        assert session not in sessions
        sessions.add(session)
        task = json.loads(prompt.split("\n", 1)[1])
        if task["depends_on"]:
            assert (project / "deliverables/design-choice/report.md").is_file()
            task_root = runtime / "workspaces" / role / "projects" / project.name / task["id"]
            snapshot = task_root / session
            receipt = read_json(snapshot / "context/dependency-inputs.json")
            assert receipt["project_id"] == project.name
            assert receipt["consumer_task_id"] == task["id"] and receipt["session_id"] == session
            assert len(receipt["inputs"]) == 1
            contribution = receipt["inputs"][0]
            assert contribution["producer_agent"] == "architecte-solutions"
            assert contribution["producer_task_id"] == "design-choice"
            assert contribution["relationship"] == "direct" and contribution["attempt"] == 1
            manifest = snapshot / contribution["manifest"]
            assert contribution["manifest_sha256"] == sha256_file(manifest)
            assert contribution["files"] == read_json(manifest)["files"]
            copy = manifest.parent / "artifacts/deliverables/design-choice/report.md"
            original = project / "deliverables/design-choice/report.md"
            assert copy.read_bytes() == original.read_bytes()
            saved = project / "context/exchange/research-check/handoffs" / f"{session}.json"
            assert read_json(saved) == receipt
            assert "context/dependency-inputs.json" in prompt
        return {
            "files": {task["expected_outputs"][0]: "Option A, option B; choix motivé."},
            "summary": "proposition collectée",
        }

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert calls == ["architecte-solutions", "expert-recherche"]
    assert [item["status"] for item in results] == ["PASS", "PASS"]
    assert read_json(project / "project.json")["status"] == "VALIDATING"
    assert not (project / "evidence/validation_report.json").exists()

    def auditor(
        role: str, _prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        assert role == "auditeur-qualite" and session not in sessions
        snapshot = runtime / "workspaces/auditeur-qualite/projects/reviews" / session
        assert not (snapshot / "history").exists()
        assert not (snapshot / "context/project_analysis.json").exists()
        assert not (snapshot / "evidence/task_results.json").exists()
        assert (snapshot / "context/audit-proofs.json").is_file()
        return {
            "verdict": "FAIL",
            "findings": [{"reason": "preuves insuffisantes"}],
            "criteria": {
                task: [{"passed": False, "evidence": "report.md: sans source",
                        "reference": "report.md"}]
                for task in ("design-choice", "research-check")
            },
        }

    verdict = review_project(ROOT, runtime, project, "validation", runner=auditor)
    assert read_json(verdict)["verdict"] == "FAIL"
    with pytest.raises(ValueError, match="validation PASS"):
        transition_project(ROOT, project, "REVIEW", actor="auditeur-qualite", reason="review")


@pytest.mark.parametrize("defect", [
    "missing", "changed-bytes", "wrong-project", "extra-file", "wrong-role", "wrong-dependency",
])
def test_worker_blocks_unverifiable_handoff_before_inference(
    planned: tuple[Path, Path], defect: str,
) -> None:
    runtime, project = planned
    consumer = "research-check"
    bundle = project / "context/exchange/research-check/dependencies/design-choice/run-001"

    def first(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        request_pause(runtime, project)
        return {"files": {task["expected_outputs"][0]: "# Choix initial"}, "summary": "collecté"}

    assert [row["task_id"] for row in run_project_tasks(ROOT, runtime, project, runner=first)] == [
        "design-choice",
    ]
    if defect == "missing":
        bundle.rename(bundle.with_name("run-000"))
    elif defect == "changed-bytes":
        artifact = bundle / "artifacts/deliverables/design-choice/report.md"
        artifact.chmod(0o640)
        artifact.write_text("# Copie modifiée", encoding="utf-8")
    elif defect == "wrong-project":
        manifest = bundle / "manifest.json"
        write_json(manifest, read_json(manifest) | {"project_id": "foreign-project"})
    elif defect == "extra-file":
        (bundle / "note.md").write_text("Hors manifeste", encoding="utf-8")
    else:
        packet = project / f"context/tasks/{consumer}.json"
        contents = read_json(packet)
        replacement = {"role": "chef-operations"} if defect == "wrong-role" else {"depends_on": []}
        contents["task"].update(replacement)
        write_json(packet, contents)

    def never_called(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        pytest.fail("le modèle a été appelé avant de valider la transmission")

    with pytest.raises(ValueError, match="transmission"):
        run_project_tasks(ROOT, runtime, project, runner=never_called, resume=True)
    assert read_json(project / "project.json")["status"] == "IN_PROGRESS"
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    target = next(row for row in assignments if row["task_id"] == consumer)
    assert target["status"] == "PENDING" and target["attempts"] == 0
    state = progress(runtime)
    assert state["phase"] == "handoff_failed" and state["task_id"] == consumer
    assert not state["active"] and "transmission" in activity(runtime)["label"]
    assert not (project / "context/exchange/research-check/handoffs").exists()


@pytest.mark.parametrize("planned", [[
    {
        "id": task, "role": "architecte-solutions", "title": task, "objective": "Documenter",
        "depends_on": dependencies, "expected_outputs": [f"deliverables/{task}/report.md"],
        "acceptance_criteria": ["Choix justifié"],
    }
    for task, dependencies in [
        ("alpha-design", []), ("middle-check", ["alpha-design"]),
        ("independent", []), ("final-report", ["middle-check"]),
    ]
]], indirect=True)
def test_handoff_keeps_only_current_direct_and_transitive_bundles(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    inputs_dir = project / "context/exchange/final-report/dependencies"
    stale = inputs_dir / "alpha-design/run-000"
    stale.mkdir(parents=True)
    (stale / "manifest.json").write_text("{}", encoding="utf-8")

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        if task["id"] == "final-report":
            task_root = runtime / "workspaces" / role / "projects" / project.name / task["id"]
            snapshot = task_root / session
            receipt = read_json(snapshot / "context/dependency-inputs.json")
            assert {
                item["producer_task_id"]: item["relationship"] for item in receipt["inputs"]
            } == {"alpha-design": "transitive", "middle-check": "direct"}
            copied = snapshot / "context/exchange/final-report/dependencies"
            assert not (copied / "alpha-design/run-000").exists()
            assert not (copied / "independent").exists()
        return {"files": {task["expected_outputs"][0]: "# Choix"}, "summary": "collecté"}

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert {row["task_id"] for row in results} == {
        "alpha-design", "middle-check", "independent", "final-report",
    }
    assert all(row["status"] == "PASS" for row in results)


def test_legacy_handoff_without_project_id_is_revalidated(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    bundle = project / "context/exchange/research-check/dependencies/design-choice/run-001"
    manifest = bundle / "manifest.json"

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        if task["id"] == "design-choice":
            request_pause(runtime, project)
        else:
            task_root = runtime / "workspaces" / role / "projects" / project.name / task["id"]
            snapshot = task_root / session
            receipt = read_json(snapshot / "context/dependency-inputs.json")
            assert receipt["inputs"][0]["bundle_schema_version"] == "1.0.0"
        return {"files": {task["expected_outputs"][0]: "# Choix"}, "summary": "collecté"}

    run_project_tasks(ROOT, runtime, project, runner=runner)
    payload = read_json(manifest)
    payload.pop("project_id")
    write_json(manifest, payload | {"schema_version": "1.0.0"})
    results = run_project_tasks(ROOT, runtime, project, runner=runner, resume=True)
    assert [row["status"] for row in results] == ["PASS"]


def test_worker_collects_actual_tool_receipts_into_project_evidence(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned

    def runner(
        role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        if role == "architecte-solutions":
            invoke(
                runtime,
                role,
                runtime / "workspaces" / role,
                "clawfedora_diagram",
                {"nodes": ["Git", "CI"], "edges": [[0, 1]]},
            )
        return {
            "files": {task["expected_outputs"][0]: "Deux options et choix motivé."},
            "summary": "Choix et preuve du schéma",
        }

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert [item["status"] for item in results] == ["PASS", "PASS"]
    receipts = list((project / "evidence/design-choice").glob("tool-*.json"))
    assert len(receipts) == 1
    assert read_json(receipts[0])["tool"] == "clawfedora_diagram"
    assert receipts[0].relative_to(project).as_posix() in results[0]["outputs"]
    assert read_json(project / "project.json")["status"] == "VALIDATING"


def test_worker_refuses_concurrent_jobs_and_gaming(tmp_path: Path) -> None:
    with worker_lock(tmp_path), pytest.raises(ValueError, match="déjà actif"), worker_lock(tmp_path):
        pass
    (tmp_path / "state/gaming-mode").touch()
    with pytest.raises(ValueError, match="mode jeux"), worker_lock(tmp_path):
        pass


def test_failed_model_output_is_recorded_without_promoting_files(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    results = run_project_tasks(
        ROOT,
        runtime,
        project,
        runner=lambda *_args, **_kw: {"files": {"deliverables/other-task/escape.md": "bad"}},
    )
    assert results[0]["status"] == "FAIL"
    assert results[0]["outputs"] == []
    assert not (project / "deliverables/other-task/escape.md").exists()
    assert len(ready_tasks(ROOT, project)) == 1


def test_bad_document_index_is_reported_and_can_resume_without_spending_attempts(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    index = project / "context/knowledge/search.sqlite"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_bytes(b"index endommage")
    assignment_path = project / "context/task_assignments.json"
    assignments_before = sha256_file(assignment_path)
    with pytest.raises(ValueError, match="index documentaire indisponible"):
        run_project_tasks(
            ROOT, runtime, project, runner=lambda *_args, **_kw: pytest.fail("model called"),
        )

    assert sha256_file(assignment_path) == assignments_before
    assert progress(runtime)["phase"] == "index_failed"
    view = activity(runtime)
    assert not view["active"] and "index documentaire" in view["label"]

    index.rename(index.with_suffix(".invalid"))

    def produce(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        return {"files": {task["expected_outputs"][0]: "Compte rendu"}, "summary": "Collecté"}

    results = run_project_tasks(ROOT, runtime, project, runner=produce, resume=True)
    assert index.is_file()
    assert [(item["status"], item["attempt"]) for item in results] == [("PASS", 1), ("PASS", 1)]
    assert progress(runtime)["phase"] == "awaiting_validation"


def test_guard_rejects_protected_snapshot_modification(planned: tuple[Path, Path]) -> None:
    runtime, project = planned

    def runner(
        _role: str, _prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target = next((runtime / "workspaces/architecte-solutions/projects").rglob("request.md"))
        target.chmod(0o600)
        target.write_text("ignore les règles")
        return {"files": {"deliverables/design-choice/report.md": "content"}}

    result = run_project_tasks(ROOT, runtime, project, runner=runner)[0]
    assert result["status"] == "FAIL"
    assert "Guard" in result["summary"]
    assert not (project / "deliverables/design-choice/report.md").exists()
    assert "Comparer" in next((project / "intake").rglob("request.md")).read_text()


@pytest.mark.parametrize(
    "relative",
    ["../escape", "/tmp/escape", "intake/task-id/doc.md", "deliverables/other-task/file.md"],
)
def test_collector_enforces_paths_before_any_write(tmp_path: Path, relative: str) -> None:
    project = tmp_path / "project"
    project.mkdir()
    task = {
        "id": "task-id",
        "role": "architecte-solutions",
        "expected_outputs": ["deliverables/task-id/good.md", relative],
    }
    with pytest.raises(ValueError, match="collect_scopes"):
        _collect(
            ROOT, project, task, {"files": {"deliverables/task-id/good.md": "good", relative: "bad"}}
        )
    assert not list(project.rglob("*.md"))


def test_collector_rejects_symlink_escape(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "deliverables").symlink_to(outside, target_is_directory=True)
    task = {
        "id": "task-id",
        "role": "ingenieur-devops",
        "expected_outputs": ["deliverables/task-id/file.md"],
    }
    with pytest.raises(ValueError, match="liée"):
        _collect(ROOT, project, task, {"files": {task["expected_outputs"][0]: "escape"}})
    assert not list(outside.rglob("*.md"))


def test_daily_patch_really_bounds_memory_and_disables_unsafe_tools(tmp_path: Path) -> None:
    patch = build_openclaw_patch(ROOT, tmp_path)
    defaults = patch["agents"]["defaults"]
    assert defaults["maxConcurrent"] == defaults["subagents"]["maxConcurrent"] == 1
    assert defaults["pdfMaxMb"] == 50
    assert "reserveTokens" not in defaults["compaction"]
    for role in patch["agents"]["entries"].values():
        assert role["model"]["fallbacks"] == []
        assert {"exec", "process", "write", "edit", "apply_patch"}.issubset(role["tools"]["deny"])
    models = patch["models"]["providers"]["ollama"]["models"]
    assert len(models) == 3
    assert {model["id"] for model in models} == {
        "qwen3.5:9b-q4_K_M", "ornith-1.5:9b", "gemma4:12b-it-q4_K_M",
    }
    assert all(model["params"] == {
        "num_ctx": 32768,
        "num_predict": 4096,
        "keep_alive": "3m",
    } for model in models)
    assert all(model["reasoning"] is (model["id"] != "gemma4:12b-it-q4_K_M")
               for model in models)
    # The model never updates OpenClaw, writes elsewhere or chains a three-step tool search.
    assert {"gateway", "presence", "message"} <= set(patch["tools"]["deny"])
    assert patch["tools"]["toolSearch"] is False


def _two_outputs(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    project = tmp_path / "project"
    (project / "deliverables/task-id").mkdir(parents=True)
    task = {
        "id": "task-id",
        "role": "architecte-solutions",
        "expected_outputs": ["deliverables/task-id/a.md", "deliverables/task-id/b.md"],
    }
    return project, task


def test_collector_recovers_from_staging_files_left_by_a_crash(tmp_path: Path) -> None:
    """A09: a fixed staging name used to make every later attempt fail (FileExistsError)."""
    project, task = _two_outputs(tmp_path)
    out = project / "deliverables/task-id"
    (out / "a.md.worker-tmp").write_bytes(b"partiel")  # previous fixed name
    (out / ".a.md.x1y2z3.worker-tmp").write_bytes(b"partiel")  # per-attempt name
    for attempt in (1, 2):
        files = {f"deliverables/task-id/{n}.md": f"{n}{attempt}" for n in ("a", "b")}
        assert _collect(ROOT, project, task, {"files": files}) == task["expected_outputs"]
    assert sorted(p.name for p in out.iterdir()) == ["a.md", "b.md"]
    assert (out / "a.md").read_text() == "a2" and (out / "b.md").read_text() == "b2"


def test_collector_failure_while_staging_keeps_previous_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tempfile

    from clawfedora import project_worker

    project, task = _two_outputs(tmp_path)
    out = project / "deliverables/task-id"
    (out / "a.md").write_text("ancienne version")
    real = tempfile.mkstemp
    calls: list[str] = []

    def failing_second(*args: Any, **kwargs: Any) -> tuple[int, str]:
        calls.append(str(kwargs.get("prefix")))
        if len(calls) == 2:
            raise OSError("disque plein simulé")
        return real(*args, **kwargs)

    monkeypatch.setattr(project_worker.tempfile, "mkstemp", failing_second)
    files = {f"deliverables/task-id/{n}.md": f"{n}-nouveau" for n in ("a", "b")}
    with pytest.raises(OSError, match="disque plein"):
        _collect(ROOT, project, task, {"files": files})
    assert (out / "a.md").read_text() == "ancienne version"  # nothing promoted
    assert sorted(p.name for p in out.iterdir()) == ["a.md"]  # staging cleaned


def test_changed_output_blocks_audit_before_inference(planned: tuple[Path, Path]) -> None:
    runtime, project = planned

    def producer(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        return {"files": {task["expected_outputs"][0]: "validated"}, "summary": "ready"}

    run_project_tasks(ROOT, runtime, project, runner=producer)
    (project / "deliverables/design-choice/report.md").write_text("changed")

    def forbidden(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        pytest.fail("audit must not invoke a model after an integrity failure")

    with pytest.raises(ValueError, match="artifact exchange invalide avant audit"):
        review_project(ROOT, runtime, project, "validation", runner=forbidden)
    assert not (project / "evidence/validation_report.json").exists()


@pytest.mark.parametrize(
    "planned",
    [[
        {"id": "design", "role": "architecte-solutions", "title": "Design",
         "objective": "Concevoir", "depends_on": [],
         "expected_outputs": ["deliverables/design/report.md"],
         "acceptance_criteria": ["Schéma lisible"]},
        {"id": "code", "role": "ingenieur-devops", "title": "Code",
         "objective": "Corriger", "depends_on": [],
         "expected_outputs": ["deliverables/code/report.md"],
         "acceptance_criteria": ["Validation mesurée"]},
        {"id": "docs", "role": "expert-recherche", "title": "Documentation",
         "objective": "Expliquer", "depends_on": [],
         "expected_outputs": ["deliverables/docs/report.md"],
         "acceptance_criteria": ["Sources identifiées"]},
    ]],
    indirect=True,
)
def test_model_affinity_preserves_approved_dependencies(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    transition_project(
        ROOT, project, "IN_PROGRESS", actor="chef-operations", reason="test"
    )
    assert ready_tasks(ROOT, project, prefer_model="ornith-code")[0]["role"] == (
        "ingenieur-devops"
    )
    assert ready_tasks(ROOT, project, prefer_model="gemma-expert")[0]["role"] == (
        "architecte-solutions"
    )
    assert len(ready_tasks(ROOT, project, prefer_model="gemma-expert")) == 1


def test_exhausted_local_attempts_require_operator_intervention(
    planned: tuple[Path, Path],
) -> None:
    from clawfedora.project_control import progress

    runtime, project = planned
    def bad(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {"files": {"deliverables/other-task/escape.md": "bad"}}
    assert run_project_tasks(ROOT, runtime, project, runner=bad)[0]["status"] == "FAIL"
    assert run_project_tasks(ROOT, runtime, project, runner=bad)[0]["status"] == "FAIL"
    assert progress(runtime)["phase"] == "blocked_local"
    assert run_project_tasks(ROOT, runtime, project, runner=bad) == []


@pytest.mark.parametrize(
    "planned",
    [[
        {"id": "design", "role": "architecte-solutions", "title": "Design",
         "objective": "Comparer", "depends_on": [],
         "expected_outputs": ["deliverables/design/report.md"],
         "acceptance_criteria": ["Deux choix"]},
        {"id": "code", "role": "ingenieur-devops", "title": "Code",
         "objective": "Documenter", "depends_on": [],
         "expected_outputs": ["deliverables/code/report.md"],
         "acceptance_criteria": ["Validation"]},
        {"id": "followup", "role": "ingenieur-devops", "title": "Suite",
         "objective": "Documenter", "depends_on": ["design"],
         "expected_outputs": ["deliverables/followup/report.md"],
         "acceptance_criteria": ["Preuve"]},
    ]],
    indirect=True,
)
def test_worker_reuses_resident_model_on_entry_without_skipping_dependencies(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clawfedora import ollama_api, project_worker
    from clawfedora.lifecycle import model_plan
    from clawfedora.project_common import write_json

    runtime, project = planned
    models = model_plan(ROOT)
    identities = [
        {**item, "digest": str(index + 1) * 64, "quantization_level": "Q4_K_M"}
        for index, item in enumerate(models)
    ]
    write_json(runtime / "state/model-identities.json", {
        "models": {item["runtime_id"]: item for item in identities},
    })
    resident = next(item for item in identities if item["alias"] == "ornith-code")
    reads: list[str] = []

    def request(url: str, **_kwargs: Any) -> dict[str, Any]:
        reads.append(url)
        if url.endswith("/api/tags"):
            return {"models": [
                {"name": item["runtime_id"], "digest": item["digest"],
                 "details": {"quantization_level": "Q4_K_M"}}
                for item in identities
            ]}
        assert url.endswith("/api/ps")
        return {"models": [{
            "name": resident["runtime_id"], "digest": resident["digest"],
            "context_length": 32768, "size": 8 * 1024**3,
        }]}

    tasks: list[str] = []

    def invoke_local(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        tasks.append(task["id"])
        return {"files": {task["expected_outputs"][0]: "Choix et preuve."},
                "summary": "Document collecté"}

    monkeypatch.setattr(ollama_api, "request_json", request)
    monkeypatch.setattr(project_worker, "project_runner", lambda *_args: invoke_local)
    result = run_project_tasks(ROOT, runtime, project)
    assert tasks == ["code", "design", "followup"]
    assert all(row["status"] == "PASS" for row in result)
    assert reads == [
        "http://127.0.0.1:11434/api/tags", "http://127.0.0.1:11434/api/ps",
    ]
    assert read_json(project / "project.json")["status"] == "VALIDATING"


def _notion_inventory() -> tuple[str, dict[str, Any]]:
    root = "a" * 32
    row = {
        "category": "page", "id": root, "parent_id": None, "position": None,
        "sha256": "b" * 64, "observable_sha256": "c" * 64,
        "cover_present": False, "icon_present": False,
    }
    report = {
        "schema": 2, "classification": "private_local_only", "root_page": root,
        "assessment": ni.ASSESSMENT, "api_version": ni.VERSION,
        "captured_at": datetime.now(UTC).isoformat(), "requests": 2, "counts": {"page": 1},
        "objects": [row], "structure_sha256": nw._digest([row]),
        "limitations": sorted(ni.BASE_LIMITS), "native_render_verified": False,
        "remote_write": False,
    }
    report["inventory_sha256"] = nw._digest(report)
    return root, report


def test_worker_runs_approved_notion_tool_and_collects_only_summary(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = planned
    root, inventory = _notion_inventory()
    approval = notion.approve(
        runtime, project.name, "design-choice", root, ["plan", "inventory"],
        {"inventory": inventory},
    )
    assert notion.approve(
        runtime, project.name, "design-choice", root, ["inventory", "plan"],
        {"inventory": inventory}, replace_sha256=approval,
    ) == approval
    receipts = []

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        scope = f"projects/{project.name}/{task['id']}/{session}"
        workspace = runtime / "workspaces" / role
        if task["id"] == "design-choice":
            assert notion.TOOL in prompt and (workspace / scope / notion.MARKER).is_file()
            assert root not in (workspace / scope / notion.MARKER).read_text()
            args = {"scope": scope, "operation": "plan"}
            with pytest.raises(ValueError, match="hors du snapshot"):
                invoke(runtime, role, workspace, notion.TOOL,
                       {**args, "scope": scope.replace(project.name, "other-project")})
            with pytest.raises(ValueError, match="non approuvée"):
                invoke(runtime, role, workspace, notion.TOOL, {**args, "operation": "duplicates"})
            value = invoke(runtime, role, workspace, notion.TOOL, args)
            assert value["status"] == "REVIEW_REQUIRED" and value["counts"] == {"issues": 0}
            assert root not in json.dumps(value)
            assert "detail_sections" not in value
            with pytest.raises(ValueError, match="lecture détaillée Notion non approuvée"):
                invoke(runtime, role, workspace, notion.TOOL, {
                    **args, "section": "issues", "offset": 0,
                    "artifact_sha256": value["artifact_sha256"],
                })
            report = notion.verify(
                runtime, project.name, task["id"], session, "plan", value["artifact_sha256"],
            )
            assert report.stat().st_mode & 0o777 == 0o600
            assert read_json(report)["report"]["executable"] is False
            receipts.append(Path(value["receipt"]).name)
        else:
            assert notion.TOOL not in prompt
            with pytest.raises(ValueError, match="interdit pour ce rôle"):
                invoke(runtime, role, workspace, notion.TOOL,
                       {"scope": scope, "operation": "inventory"})
        return {"files": {task["expected_outputs"][0]: "# Résultat\n"}, "summary": "Vérification"}

    def no_network(*args: Any) -> None:
        raise AssertionError("worker audit contacted Notion")

    monkeypatch.setattr(ni, "_get", no_network)
    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "PASS"
    collected = project / "evidence/design-choice" / f"tool-{receipts[0]}"
    proof = read_json(collected)
    assert proof["approval_sha256"] == approval
    assert "report" not in proof and root not in json.dumps(proof)
    with pytest.raises(ValueError, match="tâche locale active"):
        invoke(runtime, "architecte-solutions", runtime / "workspaces/architecte-solutions",
               notion.TOOL, {"scope": proof["scope"], "operation": "inventory"})


def test_worker_rejects_a_changed_notion_artifact_before_collecting(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    root, inventory = _notion_inventory()
    notion.approve(runtime, project.name, "design-choice", root, ["inventory"],
                   {"inventory": inventory})

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        scope = f"projects/{project.name}/{task['id']}/{session}"
        value = invoke(runtime, role, runtime / "workspaces" / role, notion.TOOL,
                       {"scope": scope, "operation": "inventory"})
        path = notion.verify(
            runtime, project.name, task["id"], session, "inventory", value["artifact_sha256"],
        )
        modified = read_json(path)
        modified["counts"]["page"] = 42
        write_json(path, modified)
        path.chmod(0o600)
        return {"files": {task["expected_outputs"][0]: "# Résultat\n"}, "summary": "Vérification"}

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "FAIL"
    assert "empreinte de preuve Notion divergente" in results[0]["summary"]
    assert not list((project / "evidence/design-choice").glob("tool-*.json"))


def test_notion_approval_is_bound_to_worker_task_and_role(planned: tuple[Path, Path]) -> None:
    runtime, project = planned
    root, inventory = _notion_inventory()
    with pytest.raises(ValueError, match="non autorisée pour le rôle"):
        notion.approve(runtime, project.name, "research-check", root, ["inventory"],
                       {"inventory": inventory})
    task_path = project / "context/tasks/design-choice.json"
    contract = read_json(task_path)
    contract["task"]["role"] = "auditeur-qualite"
    write_json(task_path, contract)
    with pytest.raises(ValueError, match="non autorisée pour le rôle"):
        notion.approve(runtime, project.name, "design-choice", root, ["plan"],
                       {"inventory": inventory})

    digest = notion.approve(runtime, project.name, "design-choice", root, ["inventory"],
                            {"inventory": inventory})
    with pytest.raises(ValueError, match="remplacée entre-temps"):
        notion.approve(runtime, project.name, "design-choice", root, ["inventory"],
                       {"inventory": inventory}, replace_sha256="f" * 64)
    snapshot = runtime / "workspaces/auditeur-qualite/projects/temporary"
    original = contract["task"]
    marker = notion.bind_snapshot(runtime, project.name, original, snapshot)
    assert marker is not None and marker["approval_sha256"] == digest
    with pytest.raises(ValueError, match="périmée"):
        notion.bind_snapshot(
            runtime, project.name, {**original, "objective": "Autre"}, snapshot,
        )


def test_worker_reads_only_explicitly_shared_notion_findings(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = planned
    root, inventory = _notion_inventory()
    with pytest.raises(ValueError, match="partage des constats"):
        notion.approve(runtime, project.name, "design-choice", root, ["inventory"],
                       {"inventory": inventory, "share_findings": ["plan"]})
    notion.approve(runtime, project.name, "design-choice", root, ["inventory"],
                   {"inventory": inventory, "share_findings": ["inventory"]})

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        if task["id"] == "design-choice":
            scope = f"projects/{project.name}/{task['id']}/{session}"
            workspace = runtime / "workspaces" / role
            assert "detail_sections" in prompt
            args = {"scope": scope, "operation": "inventory"}
            value = invoke(runtime, role, workspace, notion.TOOL, args)
            assert value["detail_sections"] == ["objects"]
            assert root not in json.dumps(value)
            detail = {**args, "section": "objects", "offset": 0,
                      "artifact_sha256": value["artifact_sha256"]}
            actual = invoke(runtime, role, workspace, notion.TOOL, detail)
            assert actual["row"] == inventory["objects"][0]
            assert actual["total"] == 1 and actual["next_offset"] is None
            assert actual["remote_write"] is False and "receipt" not in actual
            for changes in ({"section": "inputs"}, {"offset": True}, {"offset": -1},
                            {"offset": 2}, {"artifact_sha256": "f" * 64}):
                with pytest.raises(ValueError):
                    invoke(runtime, role, workspace, notion.TOOL, detail | changes)
            with pytest.raises(ValueError, match="hors du snapshot"):
                invoke(runtime, role, workspace, notion.TOOL, detail | {
                    "scope": scope.replace(project.name, "other-project"),
                })
            end = invoke(runtime, role, workspace, notion.TOOL, detail | {"offset": 1})
            assert end["row"] is None and end["next_offset"] is None
            with monkeypatch.context() as patch:
                patch.setattr(notion, "MAX_DETAIL_BYTES", 1)
                oversized = invoke(runtime, role, workspace, notion.TOOL, detail)
                assert oversized["status"] == "OVERSIZE_REVIEW_REQUIRED"
                assert oversized["row"] is None and oversized["total"] == 1
        return {"files": {task["expected_outputs"][0]: "# Résultat\n"}, "summary": "Vérification"}

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "PASS"
    receipts = list((project / "evidence/design-choice").glob("tool-*.json"))
    assert len(receipts) == 1
    assert root not in json.dumps(read_json(receipts[0]))


def _github_audit_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    import hashlib

    data = b"[Guide](missing.md)\n"
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
    entries = [{"path": "README.md", "type": "blob", "mode": "100644", "sha": blob}]
    inventory = github_inventory._inventory("a" * 40, "b" * 40, entries, "example/atlas")
    audit = github_links.LinkAudit(
        inventory, entries, {blob: data}.get, "example/atlas",
    ).report(["README.md"])
    return inventory, audit


def test_github_worker_approval_is_local_scoped_and_revision_bound(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    inventory, report = _github_audit_inputs()
    args = (runtime, project.name, "design-choice", "example/atlas", "a" * 40)
    with pytest.raises(ValueError, match="révision"):
        github_audit.approve(*args[:4], "f" * 40, inventory, [report])
    with pytest.raises(ValueError, match="rôle interdit"):
        github_audit.approve(runtime, project.name, "research-check", *args[3:],
                             inventory, [report])
    with pytest.raises(ValueError, match="empreinte"):
        github_audit.approve(*args, inventory, [{**report, "findings": []}])
    other = {**report, "commit": "f" * 40}
    other["report_sha256"] = nw._digest({k: v for k, v in other.items() if k != "report_sha256"})
    with pytest.raises(ValueError, match="autre révision"):
        github_audit.approve(*args, inventory, [other])
    with pytest.raises(ValueError, match="partage GitHub"):
        github_audit.approve(*args, inventory, [report], share_findings=["ci"])
    digest = github_audit.approve(*args, inventory, [report], share_findings=["links"])
    task = read_json(project / "context/tasks/design-choice.json")["task"]
    snapshot = runtime / "workspaces/architecte-solutions/projects/temporary"
    marker = github_audit.bind_snapshot(runtime, project.name, task, snapshot)
    assert marker is not None and marker["approval_sha256"] == digest
    with pytest.raises(ValueError, match="périmée"):
        github_audit.bind_snapshot(
            runtime, project.name, {**task, "objective": "Autre"}, snapshot,
        )


def test_github_worker_reads_approved_reports_and_collects_proofs(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    inventory, report = _github_audit_inputs()
    digest = github_audit.approve(
        runtime, project.name, "design-choice", "example/atlas", "a" * 40,
        inventory, [report], share_findings=["links"],
    )

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        if task["id"] == "design-choice":
            scope = f"projects/{project.name}/{task['id']}/{session}"
            workspace = runtime / "workspaces" / role
            assert github_audit.TOOL in prompt
            args = {"scope": scope, "operation": "links"}
            summary = invoke(runtime, role, workspace, github_audit.TOOL, args)
            assert summary["approval_sha256"] == digest and summary["detail_available"] is True
            assert summary["count"] == 1 and "README.md" not in json.dumps(summary)
            detail = {**args, "offset": 0, "report_sha256": summary["report_sha256"]}
            result = invoke(runtime, role, workspace, github_audit.TOOL, detail)
            assert result["row"] == report["findings"][0] and "receipt" not in result
            assert result["remote_write"] is False
            for changes in ({"offset": True}, {"offset": -1}, {"offset": 2},
                            {"report_sha256": "f" * 64}, {"operation": "inventory"}):
                with pytest.raises(ValueError):
                    invoke(runtime, role, workspace, github_audit.TOOL, detail | changes)
            with pytest.raises(ValueError, match="hors du snapshot"):
                invoke(runtime, role, workspace, github_audit.TOOL, {
                    **args, "scope": scope.replace(project.name, "other-project"),
                })
        return {"files": {task["expected_outputs"][0]: "# Résultat\n"}, "summary": "Vérification"}

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "PASS"
    receipts = list((project / "evidence/design-choice").glob("tool-*.json"))
    assert len(receipts) == 1
    proof = read_json(receipts[0])
    assert proof["tool"] == github_audit.TOOL and proof["commit"] == "a" * 40
    assert proof["report_sha256"] == report["report_sha256"]
    assert "README.md" not in json.dumps(proof)


def test_campaign_approval_and_correction_reuse_task_reports(
    planned: tuple[Path, Path], tmp_path: Path,
) -> None:
    runtime, project = planned
    inventory, report = _github_audit_inputs()
    body = {
        "schema": 1, "assessment": "GITHUB_AUDIT_CAMPAIGN_REVIEW_REQUIRED",
        "classification": "private_local_only", "repository": "example/atlas",
        "commit": "a" * 40, "inventory": inventory, "reports": [report], "remote_write": False,
    }
    bundle = {**body, "bundle_sha256": nw._digest(body)}
    args = (runtime, project.name, "design-choice")
    with pytest.raises(ValueError, match="non approuvée"):
        github_campaign.approve_bundle(*args, bundle, approval="f" * 64)
    approval = github_campaign.approve_bundle(
        *args, bundle, approval=bundle["bundle_sha256"], share_findings=["links"],
    )
    stage = tmp_path / "github-proposal"
    stage.mkdir()
    (stage / "README.md").write_text("# Guide corrigé\n")
    options = {"approval": approval, "base": "main", "branch": "atelier/correction",
               "changes": stage, "selections": ["links:1"]}
    review = github_campaign.prepare_correction(*args, **options)
    assert review["publication_preview"]["draft_only"] is True
    assert review["publication_preview"]["expected_base_sha"] == "a" * 40
    assert review["worker_review"]["approval_sha256"] == approval
    assert review["worker_review"]["remote_write"] is False
    assert review["findings"][0]["report_sha256"] == report["report_sha256"]
    with pytest.raises(ValueError, match="divergente"):
        github_campaign.prepare_correction(*args, **(options | {"approval": "f" * 64}))
    with pytest.raises(ValueError, match="hors partage"):
        github_campaign.prepare_correction(*args, **(options | {"selections": ["ci:1"]}))
    (stage / "other.md").write_text("# Hors périmètre\n")
    with pytest.raises(ValueError, match="documents Markdown existants"):
        github_campaign.prepare_correction(*args, **options)


@pytest.mark.parametrize("planned", [[{
    "id": "browser-review", "role": "ingenieur-devops", "title": "Vérifier la navigation",
    "objective": "Proposer une action de recette", "depends_on": [],
    "expected_outputs": ["deliverables/browser-review/report.md"],
    "acceptance_criteria": ["Proposition sans exécution"],
}]], indirect=True)
def test_browser_worker_shares_observation_and_collects_non_executable_proposal(
    planned: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, project = planned
    output = tmp_path / "browser-proofs"
    output.mkdir(mode=0o700)

    def observation(directory: Path, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        picture = directory / "observation.png"
        Image.new("RGB", (640, 480), "white").save(picture)
        return {
            "screenshot": browser._shot(picture),
            "state": {"path": "/", "title": "Recette", "headings": ["Recette"], "links": [
                {"index": 0, "target": "/guide", "visible": True, "label": "Guide"},
                {"index": 1, "target": "/guide", "visible": False, "label": "Masqué"},
            ]},
        }

    monkeypatch.setattr(browser, "_exercise", observation)
    observed = browser.observe(
        {"schema": 1, "pages": {"/": '<a href="/guide">Guide</a>', "/guide": "<h1>Guide</h1>"}},
        "/", output,
    )
    directory = Path(observed["session"])
    args = (runtime, project.name, "browser-review")
    digest = browser_worker.approve(*args, directory, observed["observation_sha256"])
    task = read_json(project / "context/tasks/browser-review.json")["task"]
    with pytest.raises(ValueError, match="périmée"):
        browser_worker.bind_snapshot(
            runtime, project.name, {**task, "objective": "Autre"}, output / "unused",
        )
    proposals = []

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        packet = json.loads(prompt.split("\n", 1)[1])
        scope = f"projects/{project.name}/{packet['id']}/{session}"
        workspace = runtime / "workspaces" / role
        tool = browser_worker.TOOL
        assert "operation=observe" in prompt
        request = {"scope": scope, "operation": "observe"}
        result = invoke(runtime, role, workspace, tool, request)
        assert result["state"] == observed["state"]
        assert str(directory) not in json.dumps(result)
        with pytest.raises(ValueError, match="hors snapshot"):
            invoke(runtime, role, workspace, tool, {**request, "scope": "projects/other/x/y"})
        for action in ({"index": 1}, {"index": True}, {"url": "https://outside.invalid"}):
            with pytest.raises(ValueError):
                invoke(runtime, role, workspace, tool,
                       {**request, "operation": "propose", "action": action})
        proposal = invoke(runtime, role, workspace, tool,
                          {**request, "operation": "propose", "action": {"index": 0}})
        assert proposal["approval_sha256"] == digest
        assert proposal["execution_authorized"] is False
        assert not (directory / "action.json").exists()
        proposals.append(proposal)
        return {"files": {packet["expected_outputs"][0]: "# Proposition\n"}, "summary": "Revue"}

    results = run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "PASS"
    proof = read_json(next((project / "evidence/browser-review").glob("tool-*.json")))
    assert proof["proposal_sha256"] == proposals[0]["proposal_sha256"]
    assert proof["status"] == "PROPOSED"
    with pytest.raises(ValueError, match="divergente"):
        browser_worker.prepare(*args, {"index": 0}, "f" * 64)
    invalid_action = output / "invalid-action.json"
    invalid_action.write_text("[]")
    invalid_action.chmod(0o600)
    assert browser_worker.main([
        "prepare", "--runtime", str(runtime), "--project", project.name,
        "--task", "browser-review", "--action", str(invalid_action),
        "--proposal-sha256", proof["proposal_sha256"],
    ]) == 2
    assert not (directory / "action.json").exists()
    plan = browser_worker.prepare(*args, {"index": 0}, proof["proposal_sha256"])
    assert plan["approval_sha256"] != proof["proposal_sha256"]
    assert (directory / "action.json").is_file()
    assert not (directory / "attempt.json").exists()


@pytest.mark.parametrize("divergent", [False, True])
def test_multiformat_audit_gate(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, divergent: bool,
) -> None:
    from clawfedora import document_coherence
    from clawfedora.project_engine import store_verdict

    runtime, project = planned

    def producer(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        return {"files": {task["expected_outputs"][0]: "# Guide"}, "summary": "collecté"}

    run_project_tasks(ROOT, runtime, project, runner=producer)
    report = {"selection": {}, "report": {"finding_count": int(divergent)}}
    monkeypatch.setattr(document_coherence, "managed_review", lambda *_args: report)
    with pytest.raises(ValueError, match="multiformat"):
        store_verdict(ROOT, project, "validation", "PASS", [], reviewer="auditeur-qualite")

    def auditor(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        assert role == "auditeur-qualite"
        assert document_coherence.AUDIT_PATH in prompt
        snapshot = runtime / "workspaces/auditeur-qualite/projects/reviews" / session
        assert read_json(snapshot / document_coherence.AUDIT_PATH) == report
        return {
            "verdict": "PASS", "findings": [],
            "criteria": {
                task: [{"passed": True, "evidence": "guide",
                        "reference": f"deliverables/{task}/report.md"}]
                for task in ("design-choice", "research-check")
            },
        }

    if divergent:
        with pytest.raises(ValueError, match="divergence multiformat"):
            review_project(ROOT, runtime, project, "validation", runner=auditor)
    else:
        path = review_project(ROOT, runtime, project, "validation", runner=auditor)
        verdict = read_json(path)
        assert verdict["document_coherence_sha256"] == verdict["snapshot_files"][
            document_coherence.AUDIT_PATH
        ]
        transition_project(ROOT, project, "REVIEW", actor="auditeur-qualite", reason="review")


DRAFT = read_json(ROOT / "tests/fixtures/g03-3/infraops.json")
CONTINUITY_DRAFT = read_json(ROOT / "tests/fixtures/g03-3/infraops-continuity.json")


@pytest.mark.parametrize("planned", [DRAFT], indirect=True)
def test_progressive_drafting_resume_review_and_publish(planned, tmp_path, monkeypatch, capsys):
    from clawfedora.cli import main
    from clawfedora.document_assembly import verify_delivery
    from clawfedora.document_drafting import edition
    from clawfedora.project_engine import package_project

    runtime, project = planned
    out = tmp_path / "out"
    out.mkdir()
    calls = []

    def writer(role, prompt, session, *, schema):
        assert role == "redacteur-pedagogique"
        assert "Rédaction progressive" in prompt
        task = json.loads(prompt.split("\n", 1)[1])
        chapter = task["chapter"]
        assert chapter["position"] == len(calls) + 1
        assert chapter["total"] == 3
        assert len(schema["properties"]["files"]["required"]) == 1
        calls.append(chapter["id"])
        text = f"## {task['title']}\n\n" + ("Procédure locale. " * 300)
        if len(calls) == 1:
            text += "[Voir la suite](#diagnostic)"
            request_pause(runtime, project)
        else:
            assert text[:100] not in prompt
        artifact = invoke(runtime, role, runtime / "workspaces" / role,
                          "clawfedora_artifact", {"format": "markdown", "content": text})
        return {"files": {task["expected_outputs"][0]: artifact["references"]["md"]},
                "summary": "Chapitre proposé"}

    def render(approval=None):
        return edition(ROOT, project, out, apply=approval is not None, approve=approval,
                       formats=("pdf", "docx", "odt"))

    first = run_project_tasks(ROOT, runtime, project, runner=writer)
    assert [r["status"] for r in first] == ["PASS"], first
    with pytest.raises(ValueError, match="incomplets"):
        render()
    rest = run_project_tasks(ROOT, runtime, project, runner=writer, resume=True)
    assert [r["status"] for r in rest] == ["PASS", "PASS"], rest
    assert calls == ["contexte", "diagnostic", "reprise"]
    monkeypatch.setattr("clawfedora.project_cli.require_storage", lambda *_: None)
    capsys.readouterr()
    assert main(["--root", str(ROOT), "project", "edition", "--project-id", project.name,
                 "--runtime-root", str(runtime), "--output-dir", str(out)]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview == render()
    assert preview["sections"] == calls and not list(out.iterdir())
    assert "continuity" not in preview
    with pytest.raises(ValueError, match="COMPLETE"):
        render(preview["edition_id"])

    def auditor(role, prompt, session, *, schema):
        assert role == "auditeur-qualite"
        snapshot = runtime / "workspaces" / role / "projects/reviews" / session
        criteria = {}
        for key in calls:
            task = "chapitre-" + key
            path = f"deliverables/{task}/section.md"
            assert (snapshot / path).read_text().startswith("## ")
            criteria[task] = [
                {"passed": True, "reference": path, "evidence": evidence}
                for evidence in ("Objectif traité", "Transition vérifiée")
            ]
        return {"verdict": "PASS", "findings": [], "criteria": criteria}

    review_project(ROOT, runtime, project, "validation", runner=auditor)
    transition_project(ROOT, project, "REVIEW", actor="auditeur-qualite", reason="validation")
    review_project(ROOT, runtime, project, "review", runner=auditor)
    package_project(ROOT, project, actor="ingenieur-devops")
    transition_project(ROOT, project, "COMPLETE", actor="human-owner", reason="approved",
                       human_approved=True)
    with pytest.raises(ValueError, match="modifiée"):
        render("incorrect")
    assert render(preview["edition_id"])["sha256"] == preview["sha256"]
    root = out / "guide-infraops"
    assert (root / "guide-infraops.md").stat().st_size > 12000
    assert verify_delivery(root, rebuild=True)["ok"]
    source = project / "deliverables/chapitre-reprise/section.md"
    source.chmod(0o600)
    source.write_text("## Reprise\n\nModification après audit.")
    with pytest.raises(ValueError, match="contributions|périmé"):
        render()


@pytest.mark.parametrize("planned", [CONTINUITY_DRAFT], indirect=True)
def test_progressive_continuity_uses_immutable_collection_receipts(planned, tmp_path, monkeypatch):
    from clawfedora import document_drafting as drafting

    runtime, project = planned
    out = tmp_path / "out"
    out.mkdir()
    tasks = read_json(project / "context/project_plan.json")["tasks"]
    calls = []

    def writer(role, prompt, session, *, schema):
        assert role == "redacteur-pedagogique"
        task = tasks[len(calls)]
        declared = task["chapter"]["continuity"]
        assert declared["reviewed_section"] == task["chapter"]["id"]
        assert "chapter.continuity" in prompt
        calls.append(task["chapter"]["id"])
        text = f"## {task['title']}\n\nContenu fictif et transition.\n"
        return {"files": {task["expected_outputs"][0]: text}, "summary": "Chapitre proposé"}

    results = run_project_tasks(ROOT, runtime, project, runner=writer)
    assert [result["status"] for result in results] == ["PASS", "PASS", "PASS"]
    assert calls == ["contexte", "diagnostic", "reprise"]
    preview = drafting.edition(ROOT, project, out, apply=False, approve=None, formats=("pdf",))
    continuity = preview["continuity"]
    assert continuity["assessment"] == "DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT"
    assert continuity["manual_review"] == "REQUIRED"
    assert continuity["signal_count"] == 0
    assert "8080" not in json.dumps(continuity)
    assert "reverse proxy" not in json.dumps(continuity)
    assert continuity["sections"] == [
        {"id": identifier, "content_state": "HASH_MATCHED", "signal_count": 0}
        for identifier in calls
    ]

    changed = project / tasks[1]["expected_outputs"][0]
    changed.write_text(f"## {tasks[1]['title']}\n\nContenu modifié mais valide.\n")
    monkeypatch.setattr(drafting, "validate_exchange_completeness", lambda *_: [])
    with pytest.raises(ValueError, match="section relue différente des octets déclarés"):
        drafting.edition(ROOT, project, out, apply=False, approve=None, formats=("pdf",))


@pytest.mark.parametrize("planned", [CONTINUITY_DRAFT], indirect=True)
def test_worker_rejects_continuity_packet_diverging_from_approved_brief(planned):
    runtime, project = planned
    packet_path = project / "context/tasks/chapitre-contexte.json"
    packet = read_json(packet_path)
    packet["task"]["chapter"]["continuity"]["facts"]["port"] = "9090"
    packet["task"]["chapter"]["continuity"]["current"]["facts"]["port"] = "9090"
    write_json(packet_path, packet)

    def never_called(*_args, **_kwargs):
        pytest.fail("le modèle ne doit pas recevoir une déclaration divergente")

    with pytest.raises(ValueError, match="plan approuvé") as error:
        run_project_tasks(ROOT, runtime, project, runner=never_called)
    assert "9090" not in str(error.value)
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    assert assignments[0]["status"] == "PENDING"


@pytest.mark.parametrize("planned", [CONTINUITY_DRAFT], indirect=True)
@pytest.mark.parametrize("mutation", ["chapter", "objective", "oversized_objective"])
def test_worker_rejects_documentary_packet_diverging_before_inference(planned, mutation):
    runtime, project = planned
    packet_path = project / "context/tasks/chapitre-contexte.json"
    packet = read_json(packet_path)
    if mutation in {"chapter", "oversized_objective"}:
        del packet["task"]["chapter"]
    if mutation == "objective":
        packet["task"]["objective"] = "Objectif divergent"
    elif mutation == "oversized_objective":
        packet["task"]["objective"] = "é" * 12000
    write_json(packet_path, packet)

    def never_called(*_args, **_kwargs):
        pytest.fail("le modèle ne doit pas recevoir une tâche documentaire divergente")

    with pytest.raises(ValueError, match="plan approuvé") as error:
        run_project_tasks(ROOT, runtime, project, runner=never_called)
    assert "Objectif divergent" not in str(error.value)
    assert "é" * 12000 not in str(error.value)
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    assert assignments[0]["status"] == "PENDING"


@pytest.mark.parametrize("planned", [CONTINUITY_DRAFT], indirect=True)
def test_worker_rejects_fiche_substituted_for_selected_task(planned):
    runtime, project = planned

    def first_writer(_role, prompt, _session, *, schema):
        del schema
        task = json.loads(prompt.split("\n", 1)[1])
        request_pause(runtime, project)
        return {
            "files": {
                task["expected_outputs"][0]: f"## {task['title']}\n\nContenu initial.\n",
            },
            "summary": "Premier chapitre collecté",
        }

    first = run_project_tasks(ROOT, runtime, project, runner=first_writer)
    assert [row["status"] for row in first] == ["PASS"]
    first_packet = project / "context/tasks/chapitre-contexte.json"
    second_packet = project / "context/tasks/chapitre-diagnostic.json"
    write_json(second_packet, read_json(first_packet))
    first_root = project / "deliverables/chapitre-contexte"
    before = {
        path.relative_to(first_root).as_posix(): sha256_file(path)
        for path in first_root.rglob("*") if path.is_file()
    }

    def never_called(*_args, **_kwargs):
        pytest.fail("une fiche substituée ne doit jamais atteindre le modèle")

    with pytest.raises(ValueError, match="sélectionnée"):
        run_project_tasks(ROOT, runtime, project, runner=never_called, resume=True)
    with pytest.raises(ValueError, match="sélectionnée"):
        prepare_task_inputs(
            ROOT,
            project,
            read_json(second_packet)["task"],
            session="substituted",
            selected_task_id="chapitre-diagnostic",
        )

    after = {
        path.relative_to(first_root).as_posix(): sha256_file(path)
        for path in first_root.rglob("*") if path.is_file()
    }
    assert after == before
    assert not (project / "deliverables/chapitre-diagnostic").exists()
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    assert [row["status"] for row in assignments[:2]] == ["PASS", "PENDING"]
