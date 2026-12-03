"""Lot I: real managed documentary renderers and collector, synthetic Atlas only."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_coherence import managed_review
from clawfedora.document_spec import canonical_bytes
from clawfedora.file_artifacts import produce
from clawfedora.github_document_render import render_markdown
from clawfedora.notion_document_render import SPACES
from clawfedora.project_worker import _collect, _resolve_tool_files, _tool_receipts

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs/editorial-demo"
ROLE = "redacteur-pedagogique"
PRIVATE = "Repere prive synthetique Atlas I"
SUPPORTS = {"github", "notion", "docx", "pdf", "odt", "pptx", "xlsx"}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _guide() -> dict[str, Any]:
    return json.loads((DEMO / "atlas-document-spec.json").read_text())


def _wiki() -> dict[str, Any]:
    def page(ident: str, title: str) -> dict[str, Any]:
        doc = _guide()
        doc.update(document_id=ident, title=title, visibility="private")
        doc["blocks"] = [{
            "id": "intro", "kind": "heading", "level": 1,
            "text": "Installation des outils" if ident == "preparer" else "Objectif",
            "visibility": "private", "sources": [],
        }, {
            "id": "text", "kind": "paragraph", "text": PRIVATE,
            "visibility": "private", "sources": [],
        }]
        return doc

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


def _collect_formats(
    workspace: Path, project: Path, ident: str, kind: str, spec: dict[str, Any],
    exports: list[str],
) -> dict[str, Any]:
    before = _tool_receipts(workspace)
    filename = "atlas.notion-source.json" if kind == "notion-wiki" else "atlas.json"
    content = canonical_bytes(spec).decode("utf-8")
    receipt = produce(workspace, ROLE, {
        "format": kind, "content": content, "filename": filename, "exports": exports,
    })
    refs = receipt["references"]
    folder = f"deliverables/{ident}"
    source = f"{folder}/{filename}"
    files = {source: refs["json"]}
    for ext in exports:
        name = "atlas.notion.json" if ext == "notion" else f"atlas.{ext}"
        files[f"{folder}/{name}"] = refs[ext]
    task = {"id": ident, "role": ROLE, "expected_outputs": list(files)}
    response = {"files": files}
    _resolve_tool_files(workspace, before, task, response)
    assert set(_collect(ROOT, project, task, response)) == set(files)
    assert (project / source).read_bytes() == content.encode()
    stored = json.loads((project / f"context/document-sources/{ident}.json").read_text())
    assert len(stored) == len(exports)
    for output, record in stored.items():
        assert record == {
            "source": source, "source_sha256": _digest(content.encode()),
            "export_sha256": _digest((project / output).read_bytes()),
        }
    return task


def _review(project: Path, tasks: list[dict[str, Any]]) -> dict[str, Any]:
    result = managed_review(project, tasks)
    assert result is not None
    assert {row["support"] for row in result["report"]["artifacts"]} == SUPPORTS
    assert len(result["report"]["artifacts"]) == 7
    assert result["report"]["publication_approved"] is False
    assert result["report"]["remote_write"] is False
    return result


def test_atlas_managed_multiformat_campaign(tmp_path: Path) -> None:
    workspace, project = tmp_path / "workspace", tmp_path / "project"
    workspace.mkdir()
    project.mkdir()
    guide = _guide()
    tasks = [
        _collect_formats(workspace, project, "github", "github-document", guide, ["md"]),
        _collect_formats(workspace, project, "print", "document", guide, ["docx", "pdf", "odt"]),
        _collect_formats(workspace, project, "notion", "notion-wiki", _wiki(), ["notion"]),
        _collect_formats(workspace, project, "slides", "presentation",
                         json.loads((DEMO / "atlas-deck.json").read_text()), ["pptx"]),
        _collect_formats(workspace, project, "sheet", "workbook",
                         json.loads((DEMO / "atlas-workbook.json").read_text()), ["xlsx"]),
    ]
    baseline = _review(project, tasks)
    assert baseline["report"]["finding_count"] == 0
    assert baseline == _review(project, tasks[::-1])
    public = project / "deliverables/github/atlas.md"
    private = project / "deliverables/notion/atlas.notion.json"
    assert PRIVATE in private.read_text() and PRIVATE not in public.read_text()
    wiki = json.loads(private.read_text())
    assert [page["title"] for page in wiki["pages"]] == [v[0] for v in SPACES.values()]
    assert "Installation des outils" in private.read_text()
    assert wiki["curriculum"]["modules"][0]["activities"]
    leaked = _guide()
    leaked["visibility"] = "private"
    with pytest.raises(ValueError):
        render_markdown(json.dumps(leaked))

    # Change bytes without a collector receipt, then restore exactly.
    original = public.read_bytes()
    public.write_bytes(original + b"\nmodified\n")
    tampered = _review(project, tasks)
    codes = {item["code"] for item in tampered["report"]["findings"]}
    assert {"EXPORT_CHANGED_SINCE_COLLECTION", "EXPORT_NOT_REPRODUCIBLE"} <= codes
    public.write_bytes(original)
    assert _review(project, tasks) == baseline

    # A legitimate new export still cannot silently diverge from the other supports.
    changed = _guide()
    changed["blocks"][1]["text"] = "Version synthétique modifiée."
    _collect_formats(workspace, project, "print", "document", changed, ["docx", "pdf", "odt"])
    drift = _review(project, tasks)
    codes = {item["code"] for item in drift["report"]["findings"]}
    assert {"DOCUMENT_VERSION_DIVERGENCE", "SHARED_BLOCK_DIVERGENCE"} <= codes
    assert all(row["state"] == "MATCH" for row in drift["report"]["artifacts"])
    _collect_formats(workspace, project, "print", "document", guide, ["docx", "pdf", "odt"])
    restored = _review(project, tasks)
    assert restored == baseline

    # The collected proof is bound to the exact source of the current tool invocation.
    before = _tool_receipts(workspace)
    fresh = produce(workspace, ROLE, {
        "format": "github-document", "content": canonical_bytes(guide).decode(),
        "filename": "atlas.json", "exports": ["md"],
    })["references"]
    with pytest.raises(ValueError):
        _resolve_tool_files(workspace, before, {"role": ROLE}, {
            "files": {"deliverables/github/atlas.md": fresh["md"]},
        })
    assert public.read_bytes() == original

    report = {
        "schema": 1, "assessment": "ATLAS_I_SYNTHETIC_PASS",
        "tested_commit": os.environ.get("GITHUB_SHA"), "supports": sorted(SUPPORTS),
        "cases": {
            "all_formats": _digest(canonical_bytes(baseline)),
            "byte_tamper": _digest(canonical_bytes(tampered)),
            "semantic_candidate_drift": _digest(canonical_bytes(drift)),
            "restored": _digest(canonical_bytes(restored)),
        },
        "privacy_boundary_checked": True, "missing_source_refused": True,
        "real_remote_write": False, "native_office": "NOT_TESTED",
        "human_review": "NOT_RUN", "target_workstation": "NOT_TESTED",
    }
    commit = report["tested_commit"]
    assert commit is None or re.fullmatch(r"[a-f0-9]{40}", commit)
    evidence = canonical_bytes({**report, "report_sha256": _digest(canonical_bytes(report))})
    assert PRIVATE.encode() not in evidence and b"deliverables/" not in evidence
    if output := os.environ.get("ATLAS_DOCUMENTARY_I_EVIDENCE"):
        Path(output).write_bytes(evidence + b"\n")
