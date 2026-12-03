from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from clawfedora.agent_tools import diagram
from clawfedora.file_artifacts import produce
from clawfedora.managed_document_media import create_pack, decode_pack, render_with_pack
from clawfedora.project_worker import _collect, _resolve_tool_files

ROOT = Path(__file__).resolve().parents[1]
ROLE = "redacteur-pedagogique"
SCOPE = "projects/atlas/office/11111111-1111-1111-1111-111111111111"


def sample(root: Path, *, pptx: bool) -> tuple[str, str]:
    doc = json.loads((ROOT / "docs/editorial-demo" / (
        "atlas-deck.json" if pptx else "atlas-document-spec.json"
    )).read_text())
    spec = doc["document"] if pptx else doc
    graph = diagram({"title": "Atlas", "nodes": ["A", "B"], "edges": [[0, 1]]})
    Image.new("RGB", (240, 100), "#175A78").save(root / "atlas.png")
    (root / "atlas.drawio").write_text(graph["drawio"])
    (root / "atlas.svg").write_text(graph["svg"])
    records = []
    for ext in ("png", "drawio", "svg"):
        asset = root / f"atlas.{ext}"
        record = {
            "path": asset.name, "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
            "visibility": "public",
        }
        records.append(record)
        spec["sources"].append({"id": f"atlas-{ext}", **record})
    spec["blocks"].append({
        "id": "graph", "kind": "image", "visibility": "public",
        "sources": ["atlas-png", "atlas-drawio", "atlas-svg"], "asset": "atlas-png",
        "caption": "Schéma de principe", "alt": "Deux composants liés", "placement": "inline",
        "diagram": {"editable": "atlas-drawio", "vector": "atlas-svg"},
    })
    if pptx:
        doc["slides"].append({
            "id": "graph", "layout": "image", "title": "Schéma Atlas",
            "blocks": ["graph"], "notes": "Exemple synthétique.",
        })
    return json.dumps(doc), create_pack(root, records)


@pytest.mark.parametrize("pptx", [True, False])
def test_managed_pack_round_trip_and_collection(tmp_path: Path, pptx: bool) -> None:
    source, pack = sample(tmp_path, pptx=pptx)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    ext = "pptx" if pptx else "docx"
    result = produce(workspace, ROLE, {
        "format": "presentation" if pptx else "document", "content": source,
        "exports": [ext],
    }, media_pack=pack, media_scope=SCOPE)
    refs = result["references"]
    files = {
        "deliverables/office/atlas.json": refs["json"],
        f"deliverables/office/atlas.{ext}": refs[ext],
        "deliverables/office/atlas.media.json": refs["media"],
    }
    response: dict[str, Any] = {"files": dict(files)}
    _resolve_tool_files(workspace, set(), {"role": ROLE}, response, scope=SCOPE)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "office", "role": ROLE, "expected_outputs": list(files)}
    _collect(ROOT, project, task, response)
    payload = (project / f"deliverables/office/atlas.{ext}").read_bytes()
    assert payload == render_with_pack(source, ext, pack)
    saved_pack = (project / "deliverables/office/atlas.media.json").read_text()
    assets, _metadata = decode_pack(saved_pack)
    assert assets["atlas.drawio"] == (tmp_path / "atlas.drawio").read_bytes()
    assert assets["atlas.svg"] == (tmp_path / "atlas.svg").read_bytes()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert any("/media/" in name and name.endswith(".png") for name in archive.namelist())
    for bad_scope in (None, "projects/other/office/other"):
        with pytest.raises(ValueError):
            _resolve_tool_files(workspace, set(), {"role": ROLE},
                                {"files": dict(files)}, scope=bad_scope)
    raw = {**files, "deliverables/office/atlas.media.json": pack}
    with pytest.raises(ValueError):
        _resolve_tool_files(workspace, set(), {"role": ROLE}, {"files": raw}, scope=SCOPE)


def test_pack_tampering_and_private_as_public_refused(tmp_path: Path) -> None:
    source, pack = sample(tmp_path, pptx=False)
    value = json.loads(pack)
    value["assets"][0]["data"] = "AAAA"
    with pytest.raises(ValueError, match="empreinte"):
        render_with_pack(source, "pdf", json.dumps(value))
    value = json.loads(pack)
    value["assets"][0]["visibility"] = "private"
    with pytest.raises(ValueError, match="classification"):
        render_with_pack(source, "pdf", json.dumps(value))


def test_media_path_rejected_before_read(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        create_pack(tmp_path, [
            {"path": "../secret.png", "sha256": "0" * 64, "visibility": "private"},
        ])
