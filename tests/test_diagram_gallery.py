"""G06 reference library: reproducible geometry, never a native visual verdict."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from clawfedora.agents import SKILL_RESOURCES, deploy_workspaces
from clawfedora.diagram_gallery import REFERENCES, load_reference, render_gallery, write_gallery
from clawfedora.editorial_graphics import inspect_source

ROOT = Path(__file__).resolve().parents[1]


def test_gallery_is_reproducible_and_pairs_match() -> None:
    artifacts = render_gallery(ROOT)
    assert artifacts == render_gallery(ROOT)
    manifest = json.loads(artifacts["manifest.json"])
    assert manifest["assessment"] == "SYNTHETIC_GALLERY_NOT_NATIVE_QUALIFICATION"
    assert manifest["human_review"] == "NOT_RUN"
    assert len(manifest["examples"]) == 15 and len(artifacts) == 31
    for name, entry in manifest["examples"].items():
        source, svg = artifacts[f"{name}.drawio"], artifacts[f"{name}.svg"]
        assert inspect_source(source, "diagram")[0] == svg
        assert hashlib.sha256(source.encode()).hexdigest() == entry["drawio_sha256"]
        assert hashlib.sha256(svg.encode()).hexdigest() == entry["svg_sha256"]
    assert manifest["examples"]["architecture-detaillee"]["audience"] == "private"
    assert manifest["examples"]["architecture-globale-dark"]["theme"] == "dark"
    mobile = manifest["examples"]["presentation-mobile"]["publication"]["target_readability"]
    assert mobile["min_text_px"] >= 11


def test_architecture_views_share_the_same_graph() -> None:
    global_view = load_reference(ROOT, "architecture-globale")
    detailed = load_reference(ROOT, "architecture-detaillee")
    for field in ("nodes", "edges", "node_types", "edge_types"):
        assert global_view[field] == detailed[field]
    assert global_view["boundary_paths"] == detailed["boundary_paths"]
    assert global_view["edge_labels"] != detailed["edge_labels"]
    assert global_view["audience"] == "public" and detailed["audience"] == "private"
    network = load_reference(ROOT, "segmentation-reseau")
    assert network["boundaries"] == ["Segment accès", "", "Segment applicatif", "Segment applicatif"]
    assert network["edges"] == [[0, 1], [1, 2], [2, 3]]


def test_references_are_installed_on_demand(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    folder = tmp_path / "workspaces" / "architecte-solutions"
    prompt = (folder / "AGENTS.md").read_text(encoding="utf-8")
    skill = folder / "skills" / "schemas-drawio"
    for name in REFERENCES:
        path = f"templates/graphique/{name}.md"
        assert path in SKILL_RESOURCES["schemas-drawio"]
        source = (ROOT / path).read_text(encoding="utf-8")
        assert "fictif" in source and source not in prompt
        assert (skill / "modeles" / f"{name}.md").read_text(encoding="utf-8") == source
        assert f"modeles/{name}.md" in (skill / "SKILL.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="inconnu"):
        load_reference(ROOT, "../other")


def test_gallery_output_is_new_and_never_overwritten(tmp_path: Path) -> None:
    output = tmp_path / "gallery"
    assert write_gallery(ROOT, output) == 15
    saved = (output / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        write_gallery(ROOT, output)
    assert (output / "manifest.json").read_bytes() == saved
