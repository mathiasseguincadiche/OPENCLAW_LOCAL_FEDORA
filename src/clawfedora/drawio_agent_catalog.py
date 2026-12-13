"""D04a: operator-prepared metadata search and non-activating selection proposals."""
from __future__ import annotations

import argparse
import json
import os
import re
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from clawfedora.diagram_layouts import NODE_TYPES
from clawfedora.drawio_catalog_cache import MAX_SELECTION, _canonical, _object, _read, _sha, _unlinked
from clawfedora.drawio_catalog_index import _title, _words, build_index
from clawfedora.drawio_fixed_adapters import adapter_for
from clawfedora.drawio_native_index import ALIASES, FAMILY_TERMS, build_native_index
from clawfedora.drawio_stencil_metadata import stencil_entries
from clawfedora.drawio_unified_index import image_entries, verified_bundle
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

RELATIVE_INDEX = Path("runtime/drawio-catalog/agent-index.json")
MAX_INDEX = 24_000_000
MAX_ROWS = 100_000
MAX_HITS = 12
ORIGINS = {
    "native_palette", "native_data_metadata", "compiled_stencil", "image_path", "complementary",
}
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")


def _identity(value: Any, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError("identifiant catalogue invalide")
    return value


def snapshot(
    native: dict[str, Any], images: list[dict[str, Any]], stencils: dict[str, Any],
    complementary: dict[str, Any] | None,
) -> dict[str, Any]:
    """Project inert search fields only; no asset path, style, payload or approval."""
    core = _identity(native["core_commit"], HEX40)
    rows: list[dict[str, Any]] = []

    def add(entry: dict[str, Any], origin: str, revision: str) -> None:
        family_value = entry.get("family")
        if origin == "complementary":
            family_value = PurePosixPath(entry["library"]).stem
        title, family = _title(entry["title"]), _title(family_value)
        if title is None or family is None:
            return
        terms = _words(family) + _words(title)
        for prefix, extra in FAMILY_TERMS.items():
            if family.casefold().startswith(prefix.casefold()):
                terms.extend(_words(extra))
        for tag in entry.get("tags", []):
            terms.extend(_words(tag))
        rows.append({
            "id": entry["id"], "title": title, "family": family, "origin": origin,
            "revision": revision, "terms": sorted(set(t for t in terms if len(t) <= 64))[:64],
        })
        if len(rows) > MAX_ROWS:
            raise ValueError("budget de catalogue dépassé")

    for palette in native["palettes"]:
        for entry in palette["entries"]:
            add(entry, "native_palette", core)
        for entry in palette.get("data_entries", []):
            add(entry, "native_data_metadata", core)
    for entry in images:
        add(entry, "image_path", core)
    for entry in stencils["entries"]:
        add(entry, "compiled_stencil", core)
    if complementary is not None:
        revision = _identity(complementary["revision"], HEX64)
        for entry in complementary["entries"]:
            add(entry, "complementary", revision)
    rows.sort(key=lambda row: row["id"])
    result = {
        "schema": 1, "assessment": "METADATA_ONLY", "core_commit": core, "rows": rows,
    }
    validate_snapshot(result, core)
    return result


def validate_snapshot(index: dict[str, Any], core: str) -> None:
    if (
        set(index) != {"schema", "assessment", "core_commit", "rows"}
        or index["schema"] != 1 or index["assessment"] != "METADATA_ONLY"
        or index["core_commit"] != _identity(core, HEX40)
    ):
        raise ValueError("révision du catalogue agent divergente")
    rows = index["rows"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("catalogue agent vide ou hors budget")
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "id", "title", "family", "origin", "revision", "terms",
        }:
            raise ValueError("entrée de catalogue agent invalide")
        identifier = _identity(row["id"], HEX64)
        if identifier in seen or row["origin"] not in ORIGINS:
            raise ValueError("identifiant ou origine de catalogue invalide")
        seen.add(identifier)
        if row["origin"] == "complementary":
            _identity(row["revision"], HEX64)
        elif row["revision"] != core:
            raise ValueError("origine native divergente")
        for field in ("title", "family"):
            value = _title(row[field])
            if value is None or value != row[field]:
                raise ValueError("titre de catalogue invalide")
        terms = row["terms"]
        if (
            not isinstance(terms, list) or len(terms) > 64
            or any(not isinstance(t, str) or not 1 <= len(t) <= 64 or _words(t) != [t]
                   for t in terms)
        ):
            raise ValueError("termes de catalogue invalides")


def store_snapshot(runtime: Path, index: dict[str, Any]) -> Path:
    validate_snapshot(index, index["core_commit"])
    raw = _canonical(index)
    if len(raw) > MAX_INDEX:
        raise ValueError("catalogue agent trop volumineux")
    target = runtime / RELATIVE_INDEX
    _unlinked(target)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.parent.stat().st_dev != runtime.stat().st_dev:
        raise ValueError("catalogue agent hors volume")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
    except OSError:
        target.unlink()
        raise
    return target


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "title": row["title"], "family": row["family"],
        "origin": row["origin"], "revision": row["revision"],
        "activation": "NOT_AUTHORIZED",
        "rights": ("LOCAL_CONSULTATION_DECLARED" if row["origin"] == "complementary"
                   else "NOT_REVIEWED"),
    }


def load_snapshot(runtime: Path) -> tuple[dict[str, Any], str] | None:
    target = runtime / RELATIVE_INDEX
    _unlinked(target)
    if not target.exists():
        return None
    if target.stat().st_mode & 0o222:
        raise ValueError("catalogue agent non protégé en écriture")
    raw = _read(target, MAX_INDEX)
    index = _object(raw)
    desktop = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    validate_snapshot(index, desktop["core_submodule_commit"])
    return index, _sha(raw)


def run(runtime: Path, data: dict[str, Any]) -> dict[str, Any]:
    operation = data.get("operation")
    words: list[str] = []
    if operation == "search":
        if set(data) != {"operation", "query"}:
            raise ValueError("recherche : seuls opération et query sont acceptés")
        query = data["query"]
        if not isinstance(query, str) or not 1 <= len(query) <= 100 or not query.isprintable():
            raise ValueError("recherche catalogue invalide")
        words = _words(query)
        if not words:
            raise ValueError("recherche catalogue vide")
    elif operation == "select":
        if set(data) != {"operation", "catalog_sha256", "id", "node_index", "node_type"}:
            raise ValueError("sélection : identifiant, révision, nœud et type explicites requis")
        _identity(data["id"], HEX64)
        _identity(data["catalog_sha256"], HEX64)
        node_index, node_type = data["node_index"], data["node_type"]
        if (
            type(node_index) is not int or not 0 <= node_index <= 7
            or not isinstance(node_type, str) or node_type not in NODE_TYPES
        ):
            raise ValueError("nœud ou type déclaré invalide")
    else:
        raise ValueError("opération catalogue interdite")
    loaded = load_snapshot(runtime)
    if loaded is None:
        return {
            "state": "CATALOG_NOT_PREPARED", "activation": "NOT_AUTHORIZED",
            "fallback": "USE_GENERIC_DECLARED_TYPE", "results": [],
        }
    index, digest = loaded
    if operation == "search":
        ranked: list[tuple[int, str, str, dict[str, Any]]] = []
        aliases = [ALIASES.get(word, word) for word in words]
        for row in index["rows"]:
            terms = row["terms"]
            if all(word in terms or alias in terms
                   for word, alias in zip(words, aliases, strict=True)):
                title_words = _words(row["title"])
                rank = 0 if title_words in (words, aliases) else 1
                ranked.append((rank, row["title"].casefold(), row["id"], row))
        ranked.sort(key=lambda item: item[:3])
        origins = Counter(item[3]["origin"] for item in ranked)
        # Keep the existing lexical ranking. A separate bounded shortlist prevents
        # non-renderable metadata from hiding every stencil in the first page.
        stencils = [item[3] for item in ranked if item[3]["origin"] == "compiled_stencil"]
        fixed = [item[3] for item in ranked if adapter_for(item[3]) is not None]
        return {
            "state": "MATCHES_FOUND" if ranked else "NO_MATCH_IN_INDEX",
            "catalog_sha256": digest, "match_count": len(ranked),
            "matches_by_origin": dict(sorted(origins.items())),
            "compiled_stencil_matches": len(stencils),
            "compiled_stencil_results": [_public(row) for row in stencils[:4]],
            "compiled_stencil_status": "REGISTRY_AND_RIGHTS_REVIEW_REQUIRED",
            "fixed_adapter_matches": len(fixed),
            "fixed_adapter_results": [_public(row) for row in fixed[:4]],
            "fixed_adapter_status": "SOURCE_AND_RIGHTS_REVIEW_REQUIRED",
            "results": [_public(item[3]) for item in ranked[:MAX_HITS]],
            "activation": "NOT_AUTHORIZED", "fallback": "USE_GENERIC_DECLARED_TYPE",
        }
    if digest != data["catalog_sha256"]:
        raise ValueError("catalogue agent modifié : relancer la recherche")
    selected = next((row for row in index["rows"] if row["id"] == data["id"]), None)
    if selected is None:
        raise ValueError("identifiant absent du catalogue")
    return {
        "state": "SELECTION_PROPOSED_NOT_AUTHORIZED", "catalog_sha256": digest,
        "candidate": _public(selected), "node_index": data["node_index"],
        "node_type": data["node_type"], "activation": "NOT_AUTHORIZED",
        "fallback": "USE_GENERIC_DECLARED_TYPE", "graph_modified": False,
        "native_rendering": "NOT_TESTED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--revision", type=Path)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    try:
        config = REPO_ROOT / "config/drawio"
        source = args.source.absolute()
        lock = _object(_read(config / "native-palette-lock.json", MAX_SELECTION))
        desktop = _object(_read(config / "desktop-release-lock.json", MAX_SELECTION))
        native = build_native_index(lock, desktop, source)
        images = image_entries(
            _object(_read(config / "native-image-inventory.json", 1_000_000)),
            native["core_commit"],
        )
        stencils = stencil_entries(verified_bundle(lock, source), native["core_commit"])
        complementary = None
        if args.revision is not None:
            complementary = build_index(
                _read(config / "catalog-inventory.json", MAX_SELECTION), args.revision.absolute(),
            )
        index = snapshot(native, images, stencils, complementary)
        raw = _canonical(index)
        if len(raw) > MAX_INDEX:
            raise ValueError("catalogue agent trop volumineux")
        if args.install:
            if os.geteuid() == 0:
                raise ValueError("opérateur non root requis")
            runtime = load_settings().runtime_root
            require_storage(runtime)
            marker = runtime / ".openclaw-fedora-runtime"
            _unlinked(marker)
            if not marker.is_file():
                raise ValueError("runtime géré requis")
            store_snapshot(runtime, index)
        print(json.dumps({
            "state": "INSTALLED_METADATA_ONLY" if args.install else "PREVIEW_ONLY",
            "catalog_sha256": _sha(raw), "entries": len(index["rows"]),
            "activation": "NOT_AUTHORIZED",
        }))
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ParseError,
            DefusedXmlException, RecursionError, zlib.error) as exc:
        print(f"AGENT_CATALOG_REFUSE: {type(exc).__name__}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
