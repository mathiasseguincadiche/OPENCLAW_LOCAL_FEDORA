"""D03b: literal title/tag metadata in pinned native palette source, never JS execution."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from clawfedora.drawio_catalog_cache import _object, _read, _sha
from clawfedora.drawio_catalog_index import _title, _words
from clawfedora.storage import REPO_ROOT

PREFIX = "src/main/webapp/js/diagramly/sidebar/"
MAX_SOURCE = 1_000_000
# Narrow grammar: empty label, simple dimensions, literal title and tags.
# Never evaluate expressions or return the style argument.
ENTRY = re.compile(
    r"^[ \t]*this\.createVertexTemplateEntry\([ \t]*[a-zA-Z0-9+ \t]+ '[^'\r\n]*',"
    r"[ \t\r\n]*[0-9wh.* \t]+,[ \t]*[0-9wh.* \t]+,[ \t]*'',[ \t]*"
    r"'([^'\r\n]{1,160})',[ \t]*null,[ \t]*null,[ \t]*"
    r"this\.getTagsForStencil\(gn,[ \t]*'([^'\r\n]{1,160})',[ \t]*dt\)\.join\(' '\)\),?",
    re.MULTILINE,
)
ALIASES = {
    "k8s": "kubernetes", "reseau": "network", "parefeu": "firewall",
    "commutateur": "switch", "routeur": "router", "serveur": "server",
}


def index_palette(raw: bytes, family: str, commit: str) -> dict[str, Any]:
    source = raw.decode("utf-8")
    entries: list[dict[str, Any]] = []
    for match in ENTRY.finditer(source):
        title, tags = _title(match[1]), _title(match[2])
        if title is None or tags is None:
            continue
        line = source.count("\n", 0, match.start()) + 1
        identifier = _sha(f"{commit}\0{family}\0{line}".encode())
        entries.append({
            "id": identifier, "title": title, "family": family, "tags": _words(tags),
            "source_line": line, "activation": "NOT_AUTHORIZED",
        })
    # Textual call markers, not counts of unique or available shapes.
    return {
        "family": family, "entries": entries,
        "vertex_markers": source.count("this.createVertexTemplateEntry("),
        "edge_markers": source.count("this.createEdgeTemplateEntry("),
        "data_markers": source.count("this.addDataEntry("),
        "indexed": len(entries),
    }


def build_native_index(lock: dict[str, Any], desktop: dict[str, Any],
                       source: Path) -> dict[str, Any]:
    commit = lock["core_commit"]
    if (
        lock.get("assessment") != "PINNED_SOURCE_METADATA_ONLY" or lock.get("schema") != 1
        or commit != desktop["core_submodule_commit"]
        or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit)
    ):
        raise ValueError("verrou de palettes divergent")
    records = lock["palettes"]
    if not isinstance(records, list) or not 1 <= len(records) <= 64:
        raise ValueError("liste de palettes invalide")
    families: set[str] = set()
    reports: list[dict[str, Any]] = []
    for record in records:
        family, size = record["family"], record["bytes"]
        if (
            not isinstance(family, str) or not re.fullmatch(r"[A-Za-z0-9]+", family)
            or family in families or type(size) is not int or not 0 < size <= MAX_SOURCE
        ):
            raise ValueError("palette invalide")
        families.add(family)
        raw = _read(source / f"{PREFIX}Sidebar-{family}.js", size)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw,
                            usedforsecurity=False).hexdigest()
        if len(raw) != size or blob != record["git_blob_sha1"]:
            raise ValueError("empreinte de palette divergente")
        reports.append(index_palette(raw, family, commit))
    return {"core_commit": commit, "palettes": reports}


def search_native(index: dict[str, Any], query: str, limit: int = 20) -> dict[str, Any]:
    if not 1 <= len(query) <= 100 or not query.isprintable() or not 1 <= limit <= 30:
        raise ValueError("recherche invalide")
    words = [ALIASES.get(word, word) for word in _words(query)]
    if not words:
        raise ValueError("recherche vide")
    ranked: list[tuple[int, str, str, dict[str, Any]]] = []
    coverage = []
    for palette in index["palettes"]:
        coverage.append({k: v for k, v in palette.items() if k != "entries"})
        for entry in palette["entries"]:
            title = _words(entry["title"])
            vocabulary = title + entry["tags"] + _words(entry["family"])
            if all(word in vocabulary for word in words):
                rank = 0 if title == words else 1 if all(w in title for w in words) else 2
                ranked.append((rank, entry["title"].casefold(), entry["id"], entry))
    ranked.sort(key=lambda row: row[:3])
    return {
        "assessment": "NATIVE_SOURCE_METADATA_SEARCH_ONLY",
        "core_commit": index["core_commit"], "coverage": coverage,
        "state": "MATCHES_FOUND" if ranked else "NO_MATCH_IN_INDEX",
        "match_count": len(ranked), "results": [row[3] for row in ranked[:limit]],
        "activation": "NOT_AUTHORIZED", "native_rendering": "NOT_TESTED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    try:
        config = REPO_ROOT / "config/drawio"
        lock = _object(_read(config / "native-palette-lock.json", 200_000))
        desktop = _object(_read(config / "desktop-release-lock.json", 200_000))
        result = search_native(build_native_index(lock, desktop, args.source.absolute()),
                               args.query)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"NATIVE_INDEX_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
