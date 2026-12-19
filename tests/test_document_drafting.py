"""Contract boundaries for G03-3. The worker integration lives in test_daily_worker."""
import hashlib
import json
from pathlib import Path

import pytest

from clawfedora import document_assembly as assembly
from clawfedora import document_drafting as drafting
from clawfedora import project_engine as engine
from clawfedora.document_drafting import check_chapter, compile_brief
from clawfedora.project_engine import _validate_plan
from clawfedora.project_worker import _collection_targets

ROOT = Path(__file__).resolve().parents[1]


def brief():
    path = ROOT / "tests/fixtures/g03-3/infraops.json"
    return json.loads(path.read_text(encoding="utf-8"))["document_draft"]


def test_sixteen_chapters_are_bounded_and_sequential():
    data = brief()
    data["sections"] = [
        {"id": f"partie-{i}", "heading": "Chapitre", "objective": f"Expliquer le cas {i}"}
        for i in range(16)
    ]
    tasks = compile_brief(data)["tasks"]
    _validate_plan(tasks, require_role_reason=True)
    assert len(tasks) == 16
    for i, task in enumerate(tasks):
        assert task["depends_on"] == ([tasks[i - 1]["id"]] if i else [])
        assert task["expected_outputs"] == [f"deliverables/chapitre-partie-{i}/section.md"]
    data["sections"].append({"id": "extra", "heading": "Autre", "objective": "Suite"})
    with pytest.raises(ValueError, match="16"):
        compile_brief(data)


@pytest.mark.parametrize("change", [
    {"id": "../section"}, {"id": "diagnostic"}, {"id": "fin-"}, {"heading": "a\nb"},
    {"objective": "x" * 501}, {"role": "chef-operations"}, {"depends_on": ["reprise"]},
    {"expected_outputs": ["work/other/x.md"]},
])
def test_operator_outline_cannot_supply_extra_permissions(change):
    data = brief()
    data["sections"][0].update(change)
    with pytest.raises(ValueError):
        compile_brief(data)


@pytest.mark.parametrize("text", [
    "## Autre\n\nContenu", "## Contexte\n\n", "## Contexte\n\n### Vide",
    "## Contexte\n\nTexte\n\n## Diagnostic\n\nAutre",
    "## Contexte\n\n```bash\nls", "## Contexte\n\n" + "é" * 6000,
])
def test_collector_rejects_bad_chapter_before_any_write(tmp_path, text):
    task = compile_brief(brief())["tasks"][0]
    with pytest.raises(ValueError):
        _collection_targets(ROOT, tmp_path, task, {"files": {task["expected_outputs"][0]: text}})
    assert not list(tmp_path.iterdir())


def test_section_boundary_is_bytes_and_forward_links_wait_for_assembly():
    task = compile_brief(brief())["tasks"][0]
    raw = b"## Contexte\n\n[Suite](#diagnostic)\n\n"
    check_chapter(task, raw.ljust(12000, b"x"))
    with pytest.raises(ValueError, match="octets"):
        check_chapter(task, raw.ljust(12001, b"x"))


@pytest.mark.parametrize(("mutation", "message"), [
    ("assignments", "chapitres non collectés"),
    ("package", "modifié pendant le rendu"),
    ("status", "modifié pendant le rendu"),
])
def test_publication_revalidates_state_after_render(tmp_path, monkeypatch, mutation, message):
    data = brief()
    data["sections"] = data["sections"][:1]
    tasks = compile_brief(data)["tasks"]
    project = tmp_path / "project"
    output = tmp_path / "out"
    output.mkdir()
    section = project / tasks[0]["expected_outputs"][0]
    section.parent.mkdir(parents=True)
    raw = f"## {tasks[0]['title']}\n\nContenu.\n".encode()
    section.write_bytes(raw)
    context = project / "context"
    context.mkdir()
    project_json = project / "project.json"
    project_json.write_text(json.dumps({"status": "COMPLETE"}), encoding="utf-8")
    (context / "project_plan.json").write_text(
        json.dumps({"document_draft": data, "tasks": tasks}), encoding="utf-8",
    )
    assignments_path = context / "task_assignments.json"
    assignments_path.write_text(
        json.dumps({"tasks": [{"task_id": tasks[0]["id"], "status": "PASS"}]}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        engine, "current_status",
        lambda path: json.loads((path / "project.json").read_text(encoding="utf-8"))["status"],
    )
    monkeypatch.setattr(engine, "_assert_input_integrity", lambda _: None)
    monkeypatch.setattr(
        engine, "all_tasks_pass",
        lambda *_: all(
            row["status"] == "PASS"
            for row in json.loads(assignments_path.read_text(encoding="utf-8"))["tasks"]
        ),
    )
    monkeypatch.setattr(drafting, "validate_exchange_completeness", lambda *_: [])
    monkeypatch.setattr(engine, "stale_audits", lambda *_: [])
    monkeypatch.setattr(
        engine, "validate_package",
        lambda *_: ["invalide"] if (project / "package-invalid").exists() else [],
    )
    sealed = {tasks[0]["expected_outputs"][0]: hashlib.sha256(raw).hexdigest()}
    monkeypatch.setattr(engine, "_require", lambda *_: {"sealed_inventory": sealed})
    published = []
    monkeypatch.setattr(assembly, "publish", lambda *_: published.append(True))
    armed = False

    def render(_edition, kind):
        nonlocal armed
        if armed:
            armed = False
            if mutation == "assignments":
                assignments_path.write_text(
                    json.dumps({"tasks": [{"task_id": tasks[0]["id"], "status": "FAIL"}]}),
                    encoding="utf-8",
                )
            elif mutation == "package":
                (project / "package-invalid").write_text("1", encoding="utf-8")
            else:
                project_json.write_text(json.dumps({"status": "REVISION"}), encoding="utf-8")
        return kind.encode()

    monkeypatch.setattr(assembly, "render", render)
    preview = drafting.edition(
        ROOT, project, output, apply=False, approve=None, formats=("pdf",),
    )
    armed = True
    with pytest.raises(ValueError, match=message):
        drafting.edition(
            ROOT, project, output, apply=True, approve=preview["edition_id"], formats=("pdf",),
        )
    assert not published
