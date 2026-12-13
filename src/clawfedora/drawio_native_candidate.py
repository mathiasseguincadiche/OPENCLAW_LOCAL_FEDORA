"""D05a: prepare an approved native Draw.io candidate, never run the desktop editor."""
from __future__ import annotations

import argparse
import json
import re
import zlib
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from clawfedora.agent_tools import diagram
from clawfedora.drawio import _document, inspect_diagram
from clawfedora.drawio_agent_catalog import load_snapshot
from clawfedora.drawio_catalog_cache import MAX_SELECTION, _object, _read, _sha
from clawfedora.drawio_catalog_index import _title
from clawfedora.drawio_complementary_png import prepare_png
from clawfedora.drawio_fixed_adapters import verify_adapter
from clawfedora.drawio_selection_plan import MAX_APPROVAL, assess
from clawfedora.drawio_stencil_metadata import stencil_entries
from clawfedora.drawio_unified_index import verified_bundle
from clawfedora.storage import REPO_ROOT, load_settings

# Draw.io Graph.js parseStencilSet lowercases the package and replaces spaces in the name.
# Restrict the first adapter to ASCII registry identifiers, without any style delimiters.
REGISTRY = re.compile(r"mxgraph\.[a-z0-9_]+(?:\.[a-z0-9_]+)+")
GRAPH_KEYS = {
    "title", "nodes", "edges", "boundaries", "boundary_paths", "nested_orientation",
    "boundary_style", "technical_pictograms", "edge_labels", "layout", "card_columns",
    "cards", "routing", "edge_label_mode", "node_types", "edge_types", "audience",
    "theme", "visual_profile", "alt_description", "target_support", "subtitle",
    "status_badge", "footnote",
}


def _registry(entry: dict[str, Any]) -> str | None:
    name = entry["family"].lower() + "." + entry["title"].replace(" ", "_").lower()
    return name if REGISTRY.fullmatch(name) and len(name) <= 200 else None


def _graph_data(data: dict[str, Any]) -> None:
    if set(data) - (GRAPH_KEYS | {"views"}):
        raise ValueError("paramètre de graphe natif inconnu")
    views = data.get("views", [])
    if not isinstance(views, list) or any(
        not isinstance(view, dict) or set(view) - GRAPH_KEYS for view in views
    ):
        raise ValueError("paramètre de vue native inconnu")


def prepare_candidate(
    runtime: Path, data: dict[str, Any], requests: Any, source: Path,
) -> dict[str, Any]:
    """Recreate the generic graph and revalidate the exact approval and pinned bundle."""
    _graph_data(data)
    generic = diagram(data)["drawio"]
    review = assess(runtime, generic, requests)
    if review["state"] != "SELECTION_APPROVED_NATIVE_RENDERER_REQUIRED":
        raise ValueError("accord de sélection requis")
    lock = _object(_read(REPO_ROOT / "config/drawio/native-palette-lock.json", MAX_SELECTION))
    desktop = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    commit = desktop["core_submodule_commit"]
    if lock["core_commit"] != commit:
        raise ValueError("révision du bundle divergente")
    bundle = verified_bundle(lock, source)
    entries = stencil_entries(bundle, commit, raw_names=True)["entries"]
    loaded = load_snapshot(runtime)
    if loaded is None or loaded[1] != review["plan"]["catalog_sha256"]:
        raise ValueError("catalogue modifié pendant la préparation")
    rows = {row["id"]: row for row in loaded[0]["rows"]}
    actual = {entry["id"]: entry for entry in entries}
    fixed: dict[str, dict[str, Any]] = {}
    for selection in review["plan"]["selections"]:
        identifier = selection["id"]
        row, entry = rows.get(identifier), actual.get(identifier)
        if row is None:
            raise ValueError("métadonnées de sélection absentes")
        if selection["origin"] == "complementary":
            fixed[identifier] = prepare_png(runtime, REPO_ROOT / "config/drawio", row)
            continue
        if selection["origin"] != "compiled_stencil":
            fixed[identifier] = verify_adapter(row, REPO_ROOT / "config/drawio", source)
            continue
        if entry is None or any(
            row[field] != _title(entry[field]) for field in ("title", "family")
        ):
            raise ValueError("métadonnées de stencil divergentes du bundle")
    if assess(runtime, generic, requests) != review:
        raise ValueError("accord modifié pendant la préparation")
    return _apply(generic, review, entries, commit, _sha(bundle), fixed=fixed)


def _apply(
    generic: str, review: dict[str, Any], entries: list[dict[str, Any]],
    commit: str, bundle_sha256: str, *, fixed: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    document = _document(generic)
    pages = document.findall("diagram")
    by_id = {entry["id"]: entry for entry in entries}
    counts: dict[str, int] = {}
    for indexed_entry in entries:
        registry_name = _registry(indexed_entry)
        if registry_name is not None:
            counts[registry_name] = counts.get(registry_name, 0) + 1
    changes: list[dict[str, Any]] = []
    for selection in review["plan"]["selections"]:
        page = pages[selection["view_index"]]
        if (
            page.get("clawfedoraPresentation") == "cards"
            or page.get("clawfedoraTechnicalPictograms") == "1"
        ):
            raise ValueError("candidat natif incompatible avec cartes ou pictogrammes")
        adapter = (fixed or {}).get(selection["id"])
        if selection.get("origin") == "complementary":
            if (adapter is None or selection.get("audience") != "private"
                    or adapter.get("source_revision") != selection["revision"]):
                raise ValueError("révision PNG complémentaire divergente")
        elif selection["revision"] != commit:
            raise ValueError("révision native divergente")
        cell = page.find(f"mxGraphModel/root/mxCell[@id='n{selection['node_index']}']")
        if cell is None:
            raise ValueError("nœud natif absent")
        if adapter is not None:
            recipe = adapter["style"]
            keys = {field.partition("=")[0] for field in recipe} | {"rounded", "aspect"}
            fields = [part for part in cell.get("style", "").split(";") if part and
                      part.partition("=")[0] not in keys]
            cell.set("style", ";".join([*recipe, *fields]) + ";")
            page.set("clawfedoraNativeCandidate", "1")
            change: dict[str, Any] = {
                "view_index": selection["view_index"], "node_index": selection["node_index"],
                "id": selection["id"], "adapter": adapter["adapter"],
                "source_path": adapter["source_path"], "source_sha256": adapter["source_sha256"],
            }
            for key in (
                "source_revision", "entry_position", "source_png_sha256",
                "normalized_png_sha256", "original_dimensions", "icon_dimensions",
                "normalized_bytes",
            ):
                if key in adapter:
                    change[key] = adapter[key]
            changes.append(change)
            continue
        entry = by_id.get(selection["id"])
        if entry is None:
            raise ValueError("stencil absent de la révision vérifiée")
        name = _registry(entry)
        if name is None or counts[name] != 1 or _title(entry["title"]) is None:
            raise ValueError("nom de stencil non admissible ou ambigu")
        old = cell.get("style", "")
        fields = [part for part in old.split(";") if part and
                  part.partition("=")[0] not in {"shape", "rounded", "aspect"}]
        cell.set("style", ";".join([f"shape={name}", "aspect=fixed", *fields]) + ";")
        page.set("clawfedoraNativeCandidate", "1")
        changes.append({
            "view_index": selection["view_index"], "node_index": selection["node_index"],
            "id": selection["id"], "registry_name": name, "collection": entry["collection"],
        })
    candidate = ET.tostring(document, encoding="unicode")
    inspect_diagram(candidate)
    # Reverse exactly the permitted attributes and compare the entire serialized graph.
    restored = _document(candidate)
    original = _document(generic)
    original_pages, restored_pages = original.findall("diagram"), restored.findall("diagram")
    for change in changes:
        before = original_pages[change["view_index"]]
        after = restored_pages[change["view_index"]]
        locator = f"mxGraphModel/root/mxCell[@id='n{change['node_index']}']"
        prior, current = before.find(locator), after.find(locator)
        if prior is None or current is None:
            raise ValueError("topologie native divergente")
        current.set("style", prior.attrib["style"])
        after.attrib.pop("clawfedoraNativeCandidate", None)
    if ET.tostring(restored) != ET.tostring(original):
        raise ValueError("topologie ou contenu natif divergent")
    return {
        "state": "NATIVE_SOURCE_CANDIDATE_NOT_RENDERED",
        "drawio": candidate, "drawio_sha256": _sha(candidate.encode()),
        "generic_sha256": _sha(generic.encode()), "plan_sha256": review["plan_sha256"],
        "approval_sha256": review["approval_sha256"], "core_commit": commit,
        "bundle_sha256": bundle_sha256, "changes": changes,
        "graph_preserved": True, "native_rendering": "NOT_TESTED",
        "publication": "NOT_AUTHORIZED", "generic_preview": "NOT_APPLICABLE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    args = parser.parse_args()
    try:
        runtime = load_settings().runtime_root
        graph = _object(_read(args.graph.absolute(), MAX_APPROVAL))
        requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
        result = prepare_candidate(runtime, graph, requests, args.source.absolute())
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, zlib.error, RecursionError) as exc:
        print(f"NATIVE_CANDIDATE_REFUSE: {type(exc).__name__}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
