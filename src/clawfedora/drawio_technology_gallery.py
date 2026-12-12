"""D06: fixed fictitious graphs and explicit native selection preparation, never render assets."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any

from clawfedora.agent_tools import diagram
from clawfedora.drawio_catalog_cache import _canonical, _object, _read, _sha, _unlinked
from clawfedora.drawio_selection_plan import MAX_APPROVAL, assess
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

VARIANTS = ("light", "dark", "mobile")
GALLERY = "config/drawio/technology-gallery.json"


def references(repo: Path) -> dict[str, Any]:
    value = _object(_read(repo / GALLERY, 60_000))
    if value["schema"] != 1 or value["assessment"] != "FICTITIOUS_SCENARIOS_NOT_RENDERED":
        raise ValueError("galerie technologique inconnue")
    cases = value["cases"]
    if not isinstance(cases, dict) or not cases:
        raise ValueError("scénarios de galerie invalides")
    return cases


def reference(repo: Path, case: str, variant: str) -> tuple[dict[str, Any], dict[str, Any]]:
    cases = references(repo)
    if case not in cases or variant not in VARIANTS:
        raise ValueError("cas ou variante de galerie inconnu")
    item = cases[case]
    graph = {**item["graph"], "theme": "dark" if variant == "dark" else "light"}
    if variant == "mobile":
        graph["target_support"] = "telephone"
        if graph["layout"] == "nested":
            graph["nested_orientation"] = "vertical"
        else:
            graph["layout"] = "column"
    return graph, item


def prepare(
    repo: Path, runtime: Path, case: str, variant: str, requests: Any = None,
) -> dict[str, bytes]:
    graph, item = reference(repo, case, variant)
    rendered = diagram(graph)
    source, svg = rendered["drawio"], rendered["svg"]
    report: dict[str, Any] = {
        "assessment": "FICTITIOUS_GENERIC_REFERENCE_NOT_NATIVE_RENDER",
        "case": case, "variant": variant, "question": item["question"],
        "audience": "private", "queries_by_node": item["queries"],
        "graph_sha256": _sha(_canonical(graph)), "drawio_sha256": _sha(source.encode()),
        "svg_sha256": _sha(svg.encode()), "geometry": rendered["geometry_review"][0],
        "publication_review": rendered["publication"][0],
        "native_rendering": "NOT_TESTED", "human_review": "NOT_RUN",
        "publication": "NOT_AUTHORIZED", "selection": "NOT_REQUESTED",
    }
    artifacts = {
        "graph.json": _canonical(graph), "generic.drawio": source.encode(),
        "generic.svg": svg.encode(),
    }
    if requests is not None:
        review = assess(runtime, source, requests)
        # Exact node/shape association is still a human choice; never choose from search rank.
        requested = {str(row["node_index"]) for row in review["plan"]["selections"]}
        if not requested <= item["queries"].keys():
            raise ValueError("sélection hors des nœuds technologiques de l'étalon")
        report["selection"] = review
        artifacts["requests.json"] = _canonical({"selections": requests})
    artifacts["manifest.json"] = _canonical(report)
    return artifacts


def write_reference(
    runtime: Path, case: str, variant: str, artifacts: dict[str, bytes],
) -> Path:
    if case not in references(REPO_ROOT) or variant not in VARIANTS:
        raise ValueError("cas ou variante de galerie inconnu")
    required = {"graph.json", "generic.drawio", "generic.svg", "manifest.json"}
    if set(artifacts) not in (required, required | {"requests.json"}):
        raise ValueError("inventaire de galerie inattendu")
    if os.geteuid() == 0:
        raise ValueError("opérateur non root requis")
    require_storage(runtime)
    marker = runtime / ".openclaw-fedora-runtime"
    _unlinked(marker)
    if not marker.is_file():
        raise ValueError("runtime géré requis")
    parent = runtime / "runtime/drawio-catalog/technology-gallery"
    _unlinked(parent)
    parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if parent.stat().st_mode & 0o077 or parent.stat().st_dev != runtime.stat().st_dev:
        raise ValueError("galerie privée sur le volume requis")
    destination = parent / f"{case}-{variant}"
    destination.mkdir(mode=0o700)
    try:
        for name, payload in artifacts.items():
            (destination / name).write_bytes(payload)
            (destination / name).chmod(0o400)
    except OSError:
        shutil.rmtree(destination)
        raise
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(references(REPO_ROOT)), required=True)
    parser.add_argument("--variant", choices=VARIANTS, default="light")
    parser.add_argument("--requests", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        runtime = load_settings().runtime_root
        requests = None
        if args.requests is not None:
            requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
        artifacts = prepare(REPO_ROOT, runtime, args.case, args.variant, requests)
        report = _object(artifacts["manifest.json"])
        if args.apply:
            destination = write_reference(runtime, args.case, args.variant, artifacts)
            report["output"] = str(destination.relative_to(runtime))
        print(json.dumps(report, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"TECHNOLOGY_GALLERY_REFUSE: {type(exc).__name__}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
