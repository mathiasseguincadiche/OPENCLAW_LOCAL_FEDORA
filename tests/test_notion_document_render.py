from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora import github_pr, notion_premium_tools
from clawfedora.document_exports import EXPORT_PREFIX, output_bytes
from clawfedora.file_artifacts import produce
from clawfedora.notion_document_render import SPACES, render_wiki
from clawfedora.project_worker import _collect, _resolve_tool_files

ROOT = Path(__file__).resolve().parents[1]
ROLE = "redacteur-pedagogique"


def sample() -> dict[str, Any]:
    fixture = ROOT / "docs/editorial-demo/atlas-document-spec.json"

    def page(ident: str, title: str) -> dict[str, Any]:
        document = json.loads(fixture.read_text())
        document.update(document_id=ident, title=title, visibility="private")
        document["blocks"] = [{
            "id": "intro", "kind": "heading", "level": 1,
            "text": "Installation des outils" if ident == "preparer" else "Objectif",
            "visibility": "private", "sources": [],
        }, {
            "id": "text", "kind": "paragraph", "text": "Expliquer puis vérifier.",
            "visibility": "private", "sources": [],
        }]
        return document

    return {
        "schema_version": "1.0.0", "classification": "private_local_only",
        "home": page("home", "Atlas — Wiki pédagogique"),
        "spaces": {key: page(key, title) for key, (title, _) in SPACES.items()},
        "tracker": None, "navigation": {"title": "Explorer le parcours"},
        "curriculum": {
            "modules": [{
                "title": "Préparer le laboratoire", "objective": "Inventorier les outils",
                "page": "Préparer",
                "activities": [{"title": "Inventaire", "objective": "Vérifier les versions"}],
            }],
        },
    }


def test_wiki_bridge_compiles_six_pages_without_remote_plan() -> None:
    source = json.dumps(sample(), ensure_ascii=False)
    result = render_wiki(source)
    assert result == render_wiki(source)
    spec = json.loads(result)
    assert len(spec["pages"]) == 5
    assert spec["pages"][1]["title"] == "Préparer"
    assert spec["tracker"] is None and spec["curriculum"]["modules"]
    assert spec["navigation"]["title"] == "Explorer le parcours"
    checked = notion_premium_tools.studio_check(result)
    assert checked["issues"] == []
    assert checked["remote_write"] is False
    assert checked["native_render_verified"] is False


@pytest.mark.parametrize("case", ["missing", "install", "identity", "public", "image", "progress"])
def test_wiki_bridge_rejects_invalid_structure(case: str) -> None:
    data = sample()
    if case == "missing":
        del data["spaces"]["suivre"]
    elif case == "install":
        data["spaces"]["preparer"]["blocks"][0]["text"] = "Prérequis"
    elif case == "identity":
        data["spaces"]["suivre"]["identity"]["project"] = "Autre"
    elif case == "public":
        data["classification"] = "public"
    elif case == "image":
        data["home"]["blocks"].append({
            "id": "figure", "kind": "image", "asset": "adr", "caption": "Image",
            "alt": "Description", "placement": "inline", "sources": ["adr"],
            "visibility": "private",
        })
    else:
        data["curriculum"]["modules"][0]["activities"][0]["validated"] = True
    with pytest.raises(ValueError):
        render_wiki(json.dumps(data))


def test_managed_wiki_source_and_studio_collected_together(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    content = json.dumps(sample(), ensure_ascii=False)
    refs = produce(workspace, ROLE, {
        "format": "notion-wiki", "content": content,
        "filename": "atlas.notion-source.json", "exports": ["notion"],
    })["references"]
    source = "deliverables/wiki/atlas.notion-source.json"
    target = "deliverables/wiki/atlas.notion.json"
    response = {"files": {source: refs["json"], target: refs["notion"]}}
    _resolve_tool_files(workspace, set(), {"role": ROLE}, response)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "wiki", "role": ROLE, "expected_outputs": [source, target]}
    _collect(ROOT, project, task, response)
    expected = render_wiki(content).encode()
    assert (project / source).read_text() == content
    assert (project / target).read_bytes() == expected
    receipt = json.loads((project / "context/document-sources/wiki.json").read_text())
    assert receipt[target]["export_sha256"] == hashlib.sha256(expected).hexdigest()
    with pytest.raises(ValueError):
        _resolve_tool_files(workspace, set(), {"role": ROLE}, {
            "files": {target: refs["notion"]},
        })
    with pytest.raises(ValueError):
        output_bytes(target, {target: EXPORT_PREFIX + "deliverables/other/atlas.json"})
    with pytest.raises(ValueError):
        github_pr.collect_files(project / "deliverables/wiki")
    with pytest.raises(ValueError):
        produce(workspace, "chef-operations", {
            "format": "notion-wiki", "content": content,
            "filename": "atlas.notion-source.json", "exports": ["notion"],
        })
