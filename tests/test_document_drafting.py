"""Contract boundaries for G03-3. The worker integration lives in test_daily_worker."""
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from clawfedora import document_assembly as assembly
from clawfedora import document_drafting as drafting
from clawfedora import project_engine as engine
from clawfedora.document_drafting import check_chapter, compile_brief
from clawfedora.project_engine import _validate_plan
from clawfedora.project_intake import _inventory
from clawfedora.project_worker import _collection_targets

ROOT = Path(__file__).resolve().parents[1]


def brief():
    path = ROOT / "tests/fixtures/g03-3/infraops.json"
    return json.loads(path.read_text(encoding="utf-8"))["document_draft"]


def continuity_brief():
    path = ROOT / "tests/fixtures/g03-3/infraops-continuity.json"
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
    data = brief()
    tasks = compile_brief(data)["tasks"]
    task = tasks[0]
    project = tmp_path / "project"
    context = project / "context"
    context.mkdir(parents=True)
    (context / "project_plan.json").write_text(
        json.dumps({"document_draft": data, "tasks": tasks}), encoding="utf-8",
    )
    with pytest.raises(ValueError):
        _collection_targets(ROOT, project, task, {"files": {task["expected_outputs"][0]: text}})
    assert not (project / "deliverables").exists()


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
    ("intake", "intégrité des entrées invalide"),
    ("sources", "intégrité des entrées invalide"),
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
    for label in ("intake", "sources"):
        root = project / label
        root.mkdir()
        (root / f"{label}.md").write_text(f"Contenu initial {label}.\n", encoding="utf-8")
        inventory = project / "evidence" / label / "inventory.json"
        inventory.parent.mkdir(parents=True)
        inventory.write_text(json.dumps(_inventory(root)), encoding="utf-8")

    monkeypatch.setattr(
        engine, "current_status",
        lambda path: json.loads((path / "project.json").read_text(encoding="utf-8"))["status"],
    )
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
            elif mutation == "status":
                project_json.write_text(json.dumps({"status": "REVISION"}), encoding="utf-8")
            else:
                changed = project / mutation / f"{mutation}.md"
                changed.chmod(0o600)
                changed.write_text("Contenu modifié pendant le rendu.\n", encoding="utf-8")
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


def test_legacy_brief_does_not_gain_continuity_fields():
    task = compile_brief(brief())["tasks"][0]
    assert "continuity" not in task["chapter"]
    assert "chapter.continuity" not in drafting.instructions(task)


def test_continuity_brief_preserves_sequential_worker_dependencies():
    tasks = compile_brief(continuity_brief())["tasks"]
    _validate_plan(tasks, require_role_reason=True)
    assert [task["depends_on"] for task in tasks] == [
        [], [tasks[0]["id"]], [tasks[1]["id"]],
    ]
    for task in tasks:
        declared = task["chapter"]["continuity"]
        assert declared["reviewed_section"] == task["chapter"]["id"]
        assert declared["current"]["id"] == task["chapter"]["id"]
        assert "sha256" not in declared["current"]
        assert len(declared["order"]) == len(tasks)
        assert "chapter.continuity" in drafting.instructions(task)
    assert tasks[2]["chapter"]["continuity"]["current"]["depends_on"] == [
        "contexte", "diagnostic",
    ]


@pytest.mark.parametrize(("mutation", "message"), [
    ("missing_registry", "chapitre"),
    ("bad_root", "registres facts et terms"),
    ("unknown_fact", "fact_not_in_registry"),
    ("different_term", "term_differs_from_registry"),
    ("future_dependency", "prerequisite_not_preceding"),
    ("duplicate_dependency", "dépendance dupliquée"),
])
def test_continuity_rejects_inconsistent_declarations(mutation, message):
    data = continuity_brief()
    if mutation == "missing_registry":
        del data["continuity"]
    elif mutation == "bad_root":
        data["continuity"]["extra"] = {}
    elif mutation == "unknown_fact":
        data["sections"][0]["facts"]["inconnu"] = "valeur"
    elif mutation == "different_term":
        data["sections"][0]["terms"]["proxy"] = "mandataire"
    elif mutation == "future_dependency":
        data["sections"][0]["depends_on"] = ["diagnostic"]
    else:
        data["sections"][1]["depends_on"] = ["contexte", "contexte"]
    with pytest.raises(ValueError, match=message):
        compile_brief(data)


def test_continuity_section_declarations_are_optional():
    data = continuity_brief()
    for section in data["sections"]:
        del section["depends_on"]
        del section["facts"]
        del section["terms"]
    tasks = compile_brief(data)["tasks"]
    declarations = [task["chapter"]["continuity"]["current"] for task in tasks]
    assert [row["depends_on"] for row in declarations] == [
        [], ["contexte"], ["diagnostic"],
    ]
    assert all(row["facts"] == row["terms"] == {} for row in declarations)


def _maximum_continuity_brief(value: str) -> dict:
    data = {
        "document_id": "guide-max",
        "title": "T" * 120,
        "audience": "A" * 160,
        "continuity": {
            "facts": {f"f{i:02d}": value * 160 for i in range(12)},
            "terms": {f"t{i:02d}": value * 160 for i in range(12)},
        },
        "sections": [],
    }
    for index in range(16):
        data["sections"].append({
            "id": f"section-{index:02d}",
            "heading": "H" * 120,
            "objective": "O" * 500,
            "depends_on": [f"section-{item:02d}" for item in range(index)],
            "facts": {f"f{item:02d}": value * 160 for item in range(12)},
            "terms": {f"t{item:02d}": value * 160 for item in range(12)},
        })
    return data


def test_continuity_task_json_stays_bounded_at_r09_maximum():
    tasks = compile_brief(_maximum_continuity_brief("F"))["tasks"]
    for task in tasks:
        declared = task["chapter"]["continuity"]
        assert set(declared) == {"facts", "terms", "current", "order", "reviewed_section"}
        assert declared["current"]["id"] == task["chapter"]["id"]
        payload = json.dumps(task, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        assert len(payload.encode("utf-8")) <= 12000
        assert drafting.task_json(task) == payload


@pytest.mark.parametrize("value", ["é", "界", "😀"])
def test_continuity_task_json_rejects_unicode_over_budget(value):
    with pytest.raises(ValueError, match="tâche JSON trop volumineuse") as error:
        compile_brief(_maximum_continuity_brief(value))
    assert value * 160 not in str(error.value)


def test_collection_rejects_chapter_diverging_from_approved_brief(tmp_path):
    data = continuity_brief()
    tasks = compile_brief(data)["tasks"]
    project = tmp_path / "project"
    context = project / "context"
    context.mkdir(parents=True)
    (context / "project_plan.json").write_text(
        json.dumps({"document_draft": data, "tasks": tasks}), encoding="utf-8",
    )
    task = deepcopy(tasks[0])
    task["chapter"]["continuity"]["facts"]["port"] = "9090"
    task["chapter"]["continuity"]["current"]["facts"]["port"] = "9090"
    raw = f"## {task['title']}\n\nContenu fictif.\n"
    with pytest.raises(ValueError, match="plan approuvé") as error:
        _collection_targets(ROOT, project, task, {"files": {task["expected_outputs"][0]: raw}})
    assert "9090" not in str(error.value)


def test_collection_revalidates_continuity_declarations():
    task = compile_brief(continuity_brief())["tasks"][0]
    task["chapter"]["continuity"]["current"]["facts"]["port"] = "9090"
    raw = f"## {task['title']}\n\nContenu fictif.\n".encode()
    with pytest.raises(ValueError, match="fact_differs_from_registry") as error:
        check_chapter(task, raw)
    assert "9090" not in str(error.value)


def test_collection_rejects_chapter_field_removed_from_approved_task(tmp_path):
    data = continuity_brief()
    tasks = compile_brief(data)["tasks"]
    project = tmp_path / "project"
    context = project / "context"
    context.mkdir(parents=True)
    (context / "project_plan.json").write_text(
        json.dumps({"document_draft": data, "tasks": tasks}), encoding="utf-8",
    )
    task = deepcopy(tasks[0])
    del task["chapter"]
    raw = f"## {task['title']}\n\nContenu fictif.\n"

    with pytest.raises(ValueError, match="plan approuvé"):
        _collection_targets(ROOT, project, task, {"files": {task["expected_outputs"][0]: raw}})
    assert not (project / "deliverables").exists()


def test_collection_rejects_fiche_substituted_for_selected_task(tmp_path):
    data = continuity_brief()
    tasks = compile_brief(data)["tasks"]
    project = tmp_path / "project"
    context = project / "context"
    context.mkdir(parents=True)
    (context / "project_plan.json").write_text(
        json.dumps({"document_draft": data, "tasks": tasks}), encoding="utf-8",
    )
    task = deepcopy(tasks[0])
    raw = f"## {task['title']}\n\nContenu fictif.\n"

    with pytest.raises(ValueError, match="sélectionnée"):
        _collection_targets(
            ROOT,
            project,
            task,
            {"files": {task["expected_outputs"][0]: raw}},
            selected_task_id=tasks[1]["id"],
        )
    assert not (project / "deliverables").exists()
