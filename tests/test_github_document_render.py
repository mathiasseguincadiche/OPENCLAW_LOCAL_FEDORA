from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

from clawfedora.document_exports import EXPORT_PREFIX, output_bytes
from clawfedora.file_artifacts import produce
from clawfedora.github_document_render import render_markdown
from clawfedora.project_worker import _collect, _resolve_tool_files

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "docs/editorial-demo/atlas-document-spec.json"
ROLE = "redacteur-pedagogique"


def test_public_markdown_has_native_structure_and_is_deterministic() -> None:
    content = FIXTURE.read_text()
    result = render_markdown(content)
    assert result == render_markdown(content)
    html = MarkdownIt("commonmark", {"html": True}).enable("table").render(result)
    assert "<h1>Atlas — Guide de découverte</h1>" in html
    assert "<table>" in html and "<ol>" in html and "echo atlas" in html
    assert "Sources déclarées (non vérifiées)" in result


def test_render_does_not_interpret_prose_as_markdown_or_html() -> None:
    spec = json.loads(FIXTURE.read_text())
    spec["blocks"][1]["text"] = "![remote](https://example.invalid/x) <img src=x>\n# faux"
    spec["blocks"][-1]["text"] = "~~~\n# code\n~~~~\n"
    spec["blocks"].append({
        "id": "jump", "kind": "link", "text": "Introduction",
        "target": "intro", "sources": [], "visibility": "public",
    })
    result = render_markdown(json.dumps(spec))
    html = MarkdownIt("commonmark", {"html": True}).enable("table").render(result)
    assert "<img" not in html
    assert 'href="https://' not in html
    assert '<a href="#doc-intro">Introduction</a>' in html
    assert "<h1>faux</h1>" not in html and "<h1>code</h1>" not in html
    assert "~~~~~bash" in result


@pytest.mark.parametrize("case", ["private", "source", "secret", "image"])
def test_public_boundary_rejects_invalid_material(case: str) -> None:
    spec = json.loads(FIXTURE.read_text())
    if case == "private":
        spec["visibility"] = "private"
    elif case == "source":
        spec["sources"][0]["path"] = "private/notes.md"
    elif case == "secret":
        spec["blocks"][1]["text"] = "-----BEGIN PRIVATE KEY-----"
    else:
        spec["blocks"].append({
            "id": "figure", "kind": "image", "asset": "adr", "caption": "Image",
            "alt": "Description", "placement": "inline", "sources": ["adr"],
            "visibility": "public",
        })
    with pytest.raises(ValueError):
        render_markdown(json.dumps(spec))


def test_managed_github_source_and_markdown_collected_together(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    content = FIXTURE.read_text()
    refs = produce(workspace, ROLE, {
        "format": "github-document", "content": content,
        "filename": "README.json", "exports": ["md"],
    })["references"]
    source = "deliverables/docs/README.json"
    target = "deliverables/docs/README.md"
    response = {"files": {source: refs["json"], target: refs["md"]}}
    _resolve_tool_files(workspace, set(), {"role": ROLE}, response)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "docs", "role": ROLE, "expected_outputs": [source, target]}
    _collect(ROOT, project, task, response)
    assert (project / source).read_text() == content
    expected = render_markdown(content).encode()
    assert (project / target).read_bytes() == expected
    receipt = json.loads((project / "context/document-sources/docs.json").read_text())
    assert receipt[target]["export_sha256"] == hashlib.sha256(expected).hexdigest()
    with pytest.raises(ValueError):
        _resolve_tool_files(workspace, set(), {"role": ROLE}, {
            "files": {target: refs["md"]},
        })
    with pytest.raises(ValueError):
        output_bytes(target, {target: EXPORT_PREFIX + "deliverables/other/README.json"})
