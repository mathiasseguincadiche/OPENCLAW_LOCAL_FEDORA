"""Generate the fictitious G06 reference gallery offline, without publishing anything."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from clawfedora.agent_tools import diagram
from clawfedora.editorial_graphics import inspect_source
from clawfedora.public_boundary import public_text_problems

REFERENCES = (
    "presentation",
    "architecture-globale",
    "architecture-detaillee",
    "pipeline-cicd",
    "segmentation-reseau",
    "securite",
    "observabilite",
    "sauvegarde-restauration",
    "pedagogie-http",
    "diagnostic",
)
VARIANTS = (
    ("presentation-mobile", "presentation", {"card_columns": 1, "target_support": "telephone"}),
    ("architecture-globale-dark", "architecture-globale", {"theme": "dark"}),
    ("architecture-detaillee-dark", "architecture-detaillee", {"theme": "dark"}),
    ("architecture-globale-mobile", "architecture-globale", {
        "nested_orientation": "vertical", "target_support": "telephone",
    }),
    ("architecture-globale-mobile-dark", "architecture-globale", {
        "nested_orientation": "vertical", "target_support": "telephone", "theme": "dark",
    }),
)


def load_reference(repo: Path, name: str) -> dict[str, Any]:
    if name not in REFERENCES:
        raise ValueError("étalon graphique inconnu")
    text = (repo / "templates" / "graphique" / f"{name}.md").read_text(encoding="utf-8")
    if text.count("```json\n") != 1:
        raise ValueError("un seul objet JSON par étalon")
    spec = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
    if not isinstance(spec, dict) or spec.get("views"):
        raise ValueError("étalon graphique : objet avec une seule vue requis")
    return spec


def render_gallery(repo: Path) -> dict[str, str]:
    specs = {name: load_reference(repo, name) for name in REFERENCES}
    for variant, name, overrides in VARIANTS:
        specs[variant] = {**specs[name], **overrides}
    artifacts: dict[str, str] = {}
    manifest: dict[str, Any] = {
        "assessment": "SYNTHETIC_GALLERY_NOT_NATIVE_QUALIFICATION",
        "human_review": "NOT_RUN",
        "target_workstation": "NOT_TESTED",
        "examples": {},
    }
    for name, spec in specs.items():
        result = diagram(spec)
        source, svg = result["drawio"], result["svg"]
        regenerated, issues = inspect_source(source, "diagram")
        if regenerated != svg:
            raise ValueError(f"{name}: paire divergente")
        # Even the illustrative private profile is synthetic and safe to share.
        if public_text_problems(source) or public_text_problems(svg):
            raise ValueError(f"{name}: donnée privée interdite dans la galerie")
        if len(source.encode()) > 60_000 or len(svg.encode()) > 16_000:
            raise ValueError(f"{name}: budget de fichier dépassé")
        geometry = result["geometry_review"][0]
        if (geometry["node_overlaps"] or geometry["edge_through_nodes"]
                or geometry["non_orthogonal_edges"]
                or geometry.get("boundary_overlaps") or geometry.get("boundary_containment")):
            raise ValueError(f"{name}: défaut géométrique de base")
        for suffix, value in (("drawio", source), ("svg", svg)):
            artifacts[f"{name}.{suffix}"] = value
        manifest["examples"][name] = {
            "audience": spec["audience"],
            "theme": spec["theme"],
            "layout": spec["layout"],
            "drawio_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "svg_sha256": hashlib.sha256(svg.encode()).hexdigest(),
            "publication": result["publication"][0],
            "geometry": geometry,
            "review_signals": issues,
        }
    artifacts["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return artifacts


def write_gallery(repo: Path, output: Path) -> int:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    artifacts = render_gallery(repo)
    # Never overwrite an existing directory or write to a remote destination.
    output.mkdir(parents=True, exist_ok=False)
    for name, value in artifacts.items():
        (output / name).write_text(value, encoding="utf-8")
    return (len(artifacts) - 1) // 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    count = write_gallery(args.repo, args.output)
    print(f"G06_GALLERY=GENERATED pairs={count} native_review=NOT_RUN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
