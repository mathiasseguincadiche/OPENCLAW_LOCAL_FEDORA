from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from clawfedora.document_exports import EXPORT_PREFIX, output_bytes
from clawfedora.file_artifacts import produce, read_artifact
from clawfedora.odt_documents import extract_text
from clawfedora.project_worker import _collect, _resolve_tool_files

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "docs/editorial-demo/atlas-document-spec.json"
ROLE = "redacteur-pedagogique"


def test_print_bundle_managed_collection(tmp_path: Path) -> None:
    workspace = tmp_path / "workspaces" / ROLE
    workspace.mkdir(parents=True)
    source = FIXTURE.read_text(encoding="utf-8")
    result = produce(workspace, ROLE, {
        "format": "document", "content": source, "filename": "guide.json",
        "exports": ["docx", "pdf", "odt"],
    })
    refs = result["references"]
    assert set(refs) == {"json", "docx", "pdf", "odt"}
    identifier = refs["json"].split(":")[1]
    raw = {}
    for ext in refs:
        artifact, proof = read_artifact(workspace, ROLE, identifier, ext)
        raw[ext] = artifact.read_bytes()
        assert proof["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
        assert proof["visual_qualification"] is False
        assert proof["publication_approved"] is False
    title = json.loads(source)["title"]
    assert title in Document(io.BytesIO(raw["docx"])).paragraphs[0].text
    assert title in "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(raw["pdf"])).pages)
    assert title in extract_text(raw["odt"])
    assert Document(io.BytesIO(raw["docx"])).tables
    outputs = {f"deliverables/office/guide.{ext}": ref for ext, ref in refs.items()}
    response = {"files": outputs}
    _resolve_tool_files(workspace, set(), {"role": ROLE}, response)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "office", "role": ROLE, "expected_outputs": list(outputs)}
    _collect(ROOT, project, task, response)
    manifest = json.loads((project / "context/document-sources/office.json").read_text())
    for ext, value in raw.items():
        relative = f"deliverables/office/guide.{ext}"
        assert (project / relative).read_bytes() == value
        if ext != "json":
            assert manifest[relative]["export_sha256"] == hashlib.sha256(value).hexdigest()


@pytest.mark.parametrize("ext", ["pdf", "docx", "odt"])
def test_source_from_same_receipt_required(tmp_path: Path, ext: str) -> None:
    source = FIXTURE.read_text(encoding="utf-8")
    args = {"format": "document", "content": source, "exports": [ext]}
    first = produce(tmp_path, ROLE, args)["references"]
    second = produce(tmp_path, ROLE, args)["references"]
    for missing in ({}, {"deliverables/office/a.json": second["json"]}):
        with pytest.raises(ValueError):
            _resolve_tool_files(tmp_path, set(), {"role": ROLE}, {
                "files": {"deliverables/office/a." + ext: first[ext], **missing},
            })


@pytest.mark.parametrize("exports", [[], ["pptx"], ["docx", "docx"], ["txt"]])
def test_invalid_print_exports_refused(tmp_path: Path, exports: list[str]) -> None:
    with pytest.raises(ValueError):
        produce(tmp_path, ROLE, {
            "format": "document", "content": FIXTURE.read_text(), "exports": exports,
        })
    assert not list(tmp_path.iterdir())


def test_unapproved_media_and_cross_task_sources_refused(tmp_path: Path) -> None:
    spec = json.loads(FIXTURE.read_text())
    spec["sources"].append({
        "id": "figure", "path": "figure.png", "sha256": "0" * 64, "visibility": "public",
    })
    spec["blocks"].append({
        "id": "figure", "kind": "image", "visibility": "public", "sources": ["figure"],
        "asset": "figure", "caption": "Image", "alt": "Description", "placement": "inline",
    })
    with pytest.raises(ValueError):
        produce(tmp_path, ROLE, {
            "format": "document", "content": json.dumps(spec), "exports": ["pdf"],
        })
    assert not list(tmp_path.iterdir())
    target = "deliverables/office/a.pdf"
    with pytest.raises(ValueError):
        output_bytes(target, {
            target: EXPORT_PREFIX + "deliverables/other/a.json",
            "deliverables/other/a.json": FIXTURE.read_text(),
        })
