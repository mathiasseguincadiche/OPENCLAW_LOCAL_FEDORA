"""Contract boundaries for G03-3. The worker integration lives in test_daily_worker."""
import json
from pathlib import Path

import pytest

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
