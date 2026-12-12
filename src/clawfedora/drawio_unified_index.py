"""Operator-only unified search of metadata, with separate provenance and rights states."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zlib
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from clawfedora.drawio_catalog_cache import MAX_SELECTION, _object, _read, _sha
from clawfedora.drawio_catalog_index import _title, _words, build_index
from clawfedora.drawio_native_index import ALIASES, FAMILY_TERMS, build_native_index
from clawfedora.drawio_stencil_metadata import stencil_entries
from clawfedora.storage import REPO_ROOT

IMAGE_PREFIX = "src/main/webapp/img/lib/"
NOTICE = "src/main/webapp/stencils/LICENSE"


def image_entries(manifest: dict[str, Any], commit: str) -> list[dict[str, Any]]:
    if (
        manifest.get("schema") != 1 or manifest.get("core_commit") != commit
        or manifest.get("assessment") != "SOURCE_PATH_METADATA_ONLY"
    ):
        raise ValueError("inventaire image divergent")
    records = manifest["images"]
    if not isinstance(records, list) or not 1 <= len(records) <= 10_000:
        raise ValueError("inventaire image invalide")
    entries = []
    seen: set[str] = set()
    for record in records:
        path = record["path"]
        if not isinstance(path, str) or not re.fullmatch(r"[A-Za-z0-9_./ (),-]+\.(svg|png)", path):
            raise ValueError("chemin image invalide")
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts or str(p) != path or path in seen:
            raise ValueError("chemin image non canonique")
        if type(record["bytes"]) is not int or not 0 < record["bytes"] <= 1_000_000:
            raise ValueError("taille image invalide")
        if not re.fullmatch(r"[0-9a-f]{40}", record["git_blob_sha1"]):
            raise ValueError("empreinte image invalide")
        seen.add(path)
        title = _title(p.stem.replace("_", " "))
        if title is None:
            continue
        entries.append({
            "id": _sha(f"{commit}\0image\0{path}".encode()),
            "title": title, "family": p.parts[0], "path": IMAGE_PREFIX + path,
            "git_blob_sha1": record["git_blob_sha1"], "bytes": record["bytes"],
            "activation": "NOT_AUTHORIZED", "rights": "NOT_REVIEWED",
            "availability": "SOURCE_PATH_ONLY_NOT_VERIFIED_LOCALLY",
        })
    return entries


def verified_bundle(lock: dict[str, Any], source: Path) -> bytes:
    record = lock["unindexed_resources"]["stencil_bundle"]
    path = "src/main/webapp/js/stencils.min.js"
    size = record["bytes"]
    if record["path"] != path or type(size) is not int or not 0 < size <= 8_000_000:
        raise ValueError("verrou stencil invalide")
    raw = _read(source / path, size)
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    if len(raw) != size or blob != record["git_blob_sha1"]:
        raise ValueError("empreinte stencil divergente")
    return raw


def unified_search(
    native: dict[str, Any], images: list[dict[str, Any]], stencils: dict[str, Any],
    complementary: dict[str, Any] | None, query: str, limit: int = 20,
) -> dict[str, Any]:
    if not 1 <= len(query) <= 100 or not query.isprintable() or not 1 <= limit <= 30:
        raise ValueError("recherche invalide")
    original = _words(query)
    if not original:
        raise ValueError("recherche vide")
    words = [ALIASES.get(word, word) for word in original]
    ranked: list[tuple[int, str, str, dict[str, Any]]] = []
    counts = dict.fromkeys((
        "native_palette", "native_data_metadata", "image_path", "compiled_stencil", "complementary",
    ), 0)
    commit = native["core_commit"]

    def add(entry: dict[str, Any], origin: str, revision: str) -> None:
        counts[origin] += 1
        title = _words(entry["title"])
        family = entry.get("family", entry.get("library", ""))
        vocabulary = title + _words(family) + entry.get("tags", [])
        for prefix, terms in FAMILY_TERMS.items():
            if family.casefold().startswith(prefix.casefold()):
                vocabulary.extend(_words(terms))
        if not all(word in vocabulary or alias in vocabulary
                   for word, alias in zip(original, words, strict=True)):
            return
        rank = 0 if title in (original, words) else 1 if all(
            word in title or alias in title for word, alias in zip(original, words, strict=True)
        ) else 2
        item = {
            **entry, "origin": origin, "revision": revision, "activation": "NOT_AUTHORIZED",
            "rights": ("OPERATOR_DECLARED_LOCAL_CONSULTATION_ONLY" if origin == "complementary"
                       else "NOT_REVIEWED"),
            "rights_reference": ("D02a verified cache receipt" if origin == "complementary"
                                 else f"{commit}:{NOTICE}"),
        }
        ranked.append((rank, entry["title"].casefold(), entry["id"], item))

    for palette in native["palettes"]:
        for entry in palette["entries"]:
            add(entry, "native_palette", commit)
        for entry in palette.get("data_entries", []):
            add(entry, "native_data_metadata", commit)
    for entry in images:
        add(entry, "image_path", commit)
    for entry in stencils["entries"]:
        add(entry, "compiled_stencil", commit)
    if complementary is not None:
        for entry in complementary["entries"]:
            add(entry, "complementary", complementary["revision"])
    ranked.sort(key=lambda row: row[:3])
    return {
        "assessment": "UNIFIED_METADATA_SEARCH_ONLY", "core_commit": commit,
        "state": "MATCHES_FOUND" if ranked else "NO_MATCH_IN_INDEX",
        "match_count": len(ranked), "indexed_by_origin": counts,
        "complementary_state": "INDEXED" if complementary is not None else "NOT_REQUESTED",
        "stencil_collections": stencils["collection_count"],
        "palette_coverage": [
            {key: value for key, value in palette.items() if key not in {"entries", "data_entries"}}
            for palette in native["palettes"]
        ],
        "results": [row[3] for row in ranked[:limit]], "activation": "NOT_AUTHORIZED",
        "native_rendering": "NOT_TESTED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--revision", type=Path)
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    try:
        config = REPO_ROOT / "config/drawio"
        source = args.source.absolute()
        lock = _object(_read(config / "native-palette-lock.json", MAX_SELECTION))
        desktop = _object(_read(config / "desktop-release-lock.json", MAX_SELECTION))
        native = build_native_index(lock, desktop, source)
        manifest = _object(_read(config / "native-image-inventory.json", 1_000_000))
        images = image_entries(manifest, native["core_commit"])
        stencils = stencil_entries(verified_bundle(lock, source), native["core_commit"])
        complementary = None
        if args.revision is not None:
            inventory = _read(config / "catalog-inventory.json", MAX_SELECTION)
            complementary = build_index(inventory, args.revision.absolute())
        result = unified_search(native, images, stencils, complementary, args.query)
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ParseError,
            DefusedXmlException, RecursionError, zlib.error) as exc:
        print(f"UNIFIED_INDEX_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
