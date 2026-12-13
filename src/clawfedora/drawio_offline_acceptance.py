"""D08: local byte verification and receipt replay; never a native qualification."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import zlib
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from clawfedora.drawio_agent_catalog import load_snapshot, snapshot
from clawfedora.drawio_catalog_cache import MAX_SELECTION, _canonical, _object, _read, _sha, _unlinked
from clawfedora.drawio_catalog_index import _words, build_index
from clawfedora.drawio_desktop_release import verify_rpm
from clawfedora.drawio_fixed_adapters import adapter_for, verify_adapter
from clawfedora.drawio_native_candidate import _registry
from clawfedora.drawio_native_export import _image, _probe
from clawfedora.drawio_native_index import ALIASES, build_native_index
from clawfedora.drawio_native_review import FORMATS, compare_exports, inspect_export
from clawfedora.drawio_selection_plan import MAX_APPROVAL
from clawfedora.drawio_stencil_metadata import stencil_entries
from clawfedora.drawio_technology_gallery import VARIANTS, reference, references
from clawfedora.drawio_unified_index import IMAGE_PREFIX, NOTICE, image_entries, verified_bundle
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

SHA = re.compile(r"[0-9a-f]{64}")


def _blob(source: Path, relative: str, record: dict[str, Any]) -> int:
    size = record["bytes"]
    if type(size) is not int or not 0 < size <= 1_000_000:
        raise ValueError("taille de ressource invalide")
    raw = _read(source / relative, size)
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    if len(raw) != size or actual != record["git_blob_sha1"]:
        raise ValueError("octets de ressource divergents")
    return size


def coverage(
    cases: dict[str, Any], index: dict[str, Any], raw_stencils: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Count all matches, not just the first twelve; registry eligibility is not rights."""
    registry_counts = Counter(_registry(row) for row in raw_stencils)
    eligible = {
        row["id"] for row in raw_stencils
        if _registry(row) is not None and registry_counts[_registry(row)] == 1
    }
    result = []
    for case, item in sorted(cases.items()):
        for node, query in sorted(item["queries"].items()):
            words = _words(query)
            aliases = [ALIASES.get(word, word) for word in words]
            counts: Counter[str] = Counter()
            selectable = 0
            fixed = 0
            for row in index["rows"]:
                terms = row["terms"]
                if all(word in terms or alias in terms
                       for word, alias in zip(words, aliases, strict=True)):
                    counts[row["origin"]] += 1
                    if row["origin"] == "compiled_stencil" and row["id"] in eligible:
                        selectable += 1
                    if adapter_for(row) is not None:
                        fixed += 1
            result.append({
                "case": case, "node_index": int(node), "query": query,
                "matches": sum(counts.values()), "origins": dict(sorted(counts.items())),
                "registry_candidates": selectable, "fixed_adapter_candidates": fixed,
                "state": "REVIEW_REQUIRED" if selectable or fixed else "NO_ELIGIBLE_STENCIL",
                "coverage_reason": (
                    "UNIQUE_REGISTRY_CANDIDATE" if selectable else
                    "FIXED_ADAPTER_CANDIDATE" if fixed else
                    "STENCIL_NAME_AMBIGUOUS_OR_UNSUPPORTED" if counts["compiled_stencil"] else
                    "METADATA_ONLY_OTHER_ORIGINS" if sum(counts.values()) else "NO_METADATA_MATCH"
                ),
                "rights": "NOT_REVIEWED",
            })
    return result


def verify_catalog(
    repo: Path, runtime: Path, source: Path, revision: str | None = None,
) -> dict[str, Any]:
    """Rebuild the complete metadata index from pinned local inputs and check actual images."""
    config = repo / "config/drawio"
    desktop = _object(_read(config / "desktop-release-lock.json", MAX_SELECTION))
    lock = _object(_read(config / "native-palette-lock.json", MAX_SELECTION))
    native = build_native_index(lock, desktop, source)
    manifest = _object(_read(config / "native-image-inventory.json", 1_000_000))
    images = image_entries(manifest, native["core_commit"])
    records = manifest["images"]
    if len(records) != lock["unindexed_resources"]["image_file_count"]:
        raise ValueError("inventaire image incomplet")
    total = sum(_blob(source, IMAGE_PREFIX + row["path"], row) for row in records)
    notice = lock["unindexed_resources"]["stencil_notice"]
    if notice["path"] != NOTICE:
        raise ValueError("notice stencil divergente")
    _blob(source, NOTICE, notice)
    bundle = verified_bundle(lock, source)
    stencils = stencil_entries(bundle, native["core_commit"])
    raw = stencil_entries(bundle, native["core_commit"], raw_names=True)
    complementary = None
    if revision is not None:
        if not SHA.fullmatch(revision):
            raise ValueError("révision complémentaire invalide")
        complementary = build_index(
            _read(config / "catalog-inventory.json", MAX_SELECTION),
            runtime / "runtime/drawio-catalog" / revision,
        )
    expected = snapshot(native, images, stencils, complementary)
    loaded = load_snapshot(runtime)
    expected_sha = _sha(_canonical(expected))
    if loaded is None:
        state = "INDEX_NOT_INSTALLED"
    elif loaded[0] != expected or loaded[1] != expected_sha:
        state = "INSTALLED_INDEX_DIVERGENT"
    else:
        state = "INSTALLED_INDEX_MATCHES_LOCAL_INPUTS"
    adapters = [
        verify_adapter(row, config, source)["adapter"]
        for row in expected["rows"] if adapter_for(row) is not None
    ]
    queries = coverage(references(repo), expected, raw["entries"])
    return {
        "core_commit": native["core_commit"], "catalog_sha256": expected_sha,
        "index_state": state, "palettes_verified": len(native["palettes"]),
        "image_files_verified": len(records), "image_bytes_verified": total,
        "stencil_collections": stencils["collection_count"], "notice_bytes_verified": True,
        "entries_by_origin": dict(sorted(Counter(
            row["origin"] for row in expected["rows"]
        ).items())),
        "complementary_revision": revision, "queries": queries,
        "query_count": len(queries),
        "queries_without_registry_candidate": sum(
            row["registry_candidates"] == 0 for row in queries
        ),
        "fixed_adapters_verified": sorted(adapters),
        "queries_without_adapter_candidate": sum(
            row["registry_candidates"] == 0 and row["fixed_adapter_candidates"] == 0
            for row in queries
        ),
        "rights_verified": False, "activation": "NOT_AUTHORIZED",
        "scope": "PINNED_SOURCE_BYTES_AND_METADATA_ONLY",
    }


def source_coverage(repo: Path, source: Path, tested_commit: str) -> dict[str, Any]:
    """Exercise all pinned core readers without an installed index, RPM or Fedora."""
    if not re.fullmatch(r"[a-f0-9]{40}", tested_commit):
        raise ValueError("révision de test invalide")
    with TemporaryDirectory(prefix="drawio-source-coverage-") as directory:
        catalogue = verify_catalog(repo, Path(directory), source)
    if catalogue["index_state"] != "INDEX_NOT_INSTALLED":
        raise ValueError("preuve de lecture source sans installation requise")
    reasons = Counter(row["coverage_reason"] for row in catalogue["queries"])
    report = {
        "assessment": "PINNED_UPSTREAM_SOURCE_READERS_CHECKED",
        "tested_commit": tested_commit,
        "catalogue": catalogue, "query_reasons": dict(sorted(reasons.items())),
        "complementary_libraries": "NOT_REQUESTED",
        "native_qualification": False, "native_rendering": "NOT_TESTED",
        "human_review": "NOT_RUN", "target_workstation": "NOT_TESTED",
        "publication": "NOT_AUTHORIZED",
    }
    return {**report, "report_sha256": _sha(_canonical(report))}


def _target(runtime: Path, image: str) -> dict[str, Any]:
    if os.geteuid() == 0:
        raise ValueError("opérateur non root requis")
    release = platform.freedesktop_os_release()
    if release.get("ID") != "fedora" or release.get("VERSION_ID") != "45":
        raise ValueError("Fedora 45 requis")
    if platform.machine() != "x86_64":
        raise ValueError("architecture x86_64 requise")
    if Path("/sys/fs/selinux/enforce").read_text().strip() != "1":
        raise ValueError("SELinux enforcing requis")
    require_storage(runtime)
    marker = runtime / ".openclaw-fedora-runtime"
    _unlinked(marker)
    if not marker.is_file():
        raise ValueError("runtime géré requis")
    podman = shutil.which("podman")
    if podman is None:
        raise ValueError("Podman local requis")
    _probe(podman, _image(image))
    return {
        "fedora": "45", "architecture": "x86_64", "selinux": "ENFORCING",
        "storage": "CHECKED", "rootless_local_image": image,
        "gnome_wayland": "MANUAL_REVIEW_REQUIRED", "host_offline": "NOT_ATTESTED",
    }


def preflight(runtime: Path, source: Path, rpm: Path, image: str,
              revision: str | None = None) -> dict[str, Any]:
    target = _target(runtime, image)
    desktop = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    package = verify_rpm(rpm, desktop)
    catalogue = verify_catalog(REPO_ROOT, runtime, source, revision)
    return {
        "assessment": "READY_FOR_CASE_TESTS" if catalogue["index_state"]
        == "INSTALLED_INDEX_MATCHES_LOCAL_INPUTS" else "INDEX_REQUIRES_OPERATOR_ACTION",
        "target": target, "rpm": package, "catalogue": catalogue,
        "native_qualification": False, "publication": "NOT_AUTHORIZED",
    }


def plan(repo: Path) -> dict[str, Any]:
    return {
        "assessment": "NOT_RUN",
        "cases": [{"case": case, "variant": variant, "formats": list(FORMATS),
                   "state": "NOT_RUN"} for case in references(repo) for variant in VARIANTS],
        "native_qualification": False, "publication": "NOT_AUTHORIZED",
    }


def review_case(runtime: Path, source: Path, case: str, variant: str,
                requests: Any, runs: list[str]) -> dict[str, Any]:
    graph, item = reference(REPO_ROOT, case, variant)
    if not isinstance(requests, list) or not requests or any(
        not isinstance(row, dict) for row in requests
    ):
        raise ValueError("sélections explicites requises")
    requested = {str(row["node_index"]) for row in requests}
    if not requested <= item["queries"].keys() or any(
        row["view_index"] != 0 for row in requests
    ):
        raise ValueError("sélection hors scénario")
    if not 1 <= len(runs) <= 3 or len(set(runs)) != len(runs):
        raise ValueError("un à trois exports distincts requis")
    reviews = [inspect_export(runtime, run, graph, requests, source) for run in runs]
    comparison = compare_exports(reviews) if len(reviews) > 1 else None
    present = {row["format"] for row in reviews}
    missing = sorted(set(item["queries"]) - requested, key=int)
    return {
        "assessment": "CASE_RECEIPTS_CHECKED_MANUAL_REVIEW_REQUIRED",
        "case": case, "variant": variant, "graph_sha256": _sha(_canonical(graph)),
        "missing_technology_nodes": missing,
        "missing_formats": sorted(set(FORMATS) - present),
        "exports": reviews, "comparison": comparison,
        "native_qualification": False, "visual_fidelity": "NOT_EVALUATED",
        "publication": "NOT_AUTHORIZED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("plan")
    coverage_parser = sub.add_parser("source-coverage")
    coverage_parser.add_argument("--source", type=Path, required=True)
    coverage_parser.add_argument("--commit", required=True)
    check = sub.add_parser("preflight")
    check.add_argument("--source", type=Path, required=True)
    check.add_argument("--rpm", type=Path, required=True)
    check.add_argument("--image", required=True)
    check.add_argument("--revision")
    case = sub.add_parser("case")
    case.add_argument("--source", type=Path, required=True)
    case.add_argument("--case", choices=tuple(references(REPO_ROOT)), required=True)
    case.add_argument("--variant", choices=VARIANTS, required=True)
    case.add_argument("--requests", type=Path, required=True)
    case.add_argument("--run", action="append", required=True)
    args = parser.parse_args()
    try:
        if args.action == "plan":
            report = plan(REPO_ROOT)
        elif args.action == "source-coverage":
            report = source_coverage(REPO_ROOT, args.source.absolute(), args.commit)
        else:
            runtime = load_settings().runtime_root
            if args.action == "preflight":
                report = preflight(runtime, args.source.absolute(), args.rpm.absolute(),
                                   args.image, args.revision)
            else:
                require_storage(runtime)
                requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
                report = review_case(runtime, args.source.absolute(), args.case, args.variant,
                                     requests, args.run)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, SyntaxError,
            StopIteration, ParseError, DefusedXmlException, zlib.error,
            subprocess.SubprocessError) as exc:
        print(f"DRAWIO_D08_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    if report["assessment"] == "INDEX_REQUIRES_OPERATOR_ACTION" or (
        args.action == "case" and (report["missing_formats"] or report["missing_technology_nodes"])
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
