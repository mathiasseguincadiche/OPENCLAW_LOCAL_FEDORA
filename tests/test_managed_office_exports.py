from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest
from pptx import Presentation

from clawfedora.document_exports import EXPORT_PREFIX, output_bytes
from clawfedora.file_artifacts import produce, read_artifact
from clawfedora.project_worker import _collect, _resolve_tool_files

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs/editorial-demo"
ROLE = "redacteur-pedagogique"


@pytest.mark.parametrize(("kind", "ext", "fixture"), [
    ("presentation", "pptx", "atlas-deck.json"),
    ("workbook", "xlsx", "atlas-workbook.json"),
])
def test_structured_artifact_collects_exact_binary_and_source(
    tmp_path: Path, kind: str, ext: str, fixture: str,
) -> None:
    workspace = tmp_path / "workspaces" / ROLE
    workspace.mkdir(parents=True)
    source = (DEMO / fixture).read_text(encoding="utf-8")
    result = produce(workspace, ROLE, {
        "format": kind, "content": source, "filename": "atlas.json", "exports": [ext],
    })
    refs = result["references"]
    identifier = refs[ext].split(":")[1]
    binary, proof = read_artifact(workspace, ROLE, identifier, ext)
    raw = binary.read_bytes()
    assert raw.startswith(b"PK")
    assert proof["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    outputs = {f"deliverables/office/atlas.{key}": ref for key, ref in refs.items()}
    response = {"files": outputs}
    _resolve_tool_files(workspace, set(), {"role": ROLE}, response)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "office", "role": ROLE, "expected_outputs": list(outputs)}
    _collect(ROOT, project, task, response)
    target = project / f"deliverables/office/atlas.{ext}"
    assert target.read_bytes() == raw
    assert target.with_suffix(".json").read_text() == source
    if ext == "pptx":
        assert len(Presentation(io.BytesIO(raw)).slides) == 3
    manifest = json.loads((project / "context/document-sources/office.json").read_text())
    assert manifest[f"deliverables/office/atlas.{ext}"]["export_sha256"] == (
        hashlib.sha256(raw).hexdigest()
    )
    with pytest.raises(ValueError):
        _resolve_tool_files(workspace, set(), {"role": ROLE}, {
            "files": {f"deliverables/office/atlas.{ext}": refs[ext]},
        })
    with pytest.raises(ValueError):
        read_artifact(workspace, "chef-operations", identifier, ext)


@pytest.mark.parametrize("ext", ["pptx", "xlsx"])
def test_binary_renaming_and_cross_task_sources_are_refused(ext: str) -> None:
    target = f"deliverables/task/a.{ext}"
    with pytest.raises(ValueError):
        output_bytes(target, {target: "fake"})
    with pytest.raises(ValueError):
        output_bytes(target, {
            target: EXPORT_PREFIX + "deliverables/other/a.json",
            "deliverables/other/a.json": "{}",
        })


def test_structured_source_kind_and_export_must_match(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        produce(tmp_path, ROLE, {
            "format": "presentation", "content": "{}", "exports": ["xlsx"],
        })
    assert not list(tmp_path.iterdir())
