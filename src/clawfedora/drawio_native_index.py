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
from clawfedora.drawio_fixed_adapters import CORE, INGRESS_ID
from clawfedora.storage import REPO_ROOT

PREFIX = "src/main/webapp/js/diagramly/sidebar/"
MAX_SOURCE = 1_000_000
# Literal strings and simple concatenations only; opaque style is never returned.
# Escaped characters are scanned, not interpreted as JavaScript.
LITERAL = r"'(?:[^'\\\r\n]|\\[^\r\n])*'"
PART = rf"(?:[A-Za-z_][A-Za-z_0-9]*|{LITERAL})"
DIMENSION = r"[A-Za-z0-9.* /+\-]{1,60}"
ENTRY = re.compile(
    rf"^[ \t]*this\.createVertexTemplateEntry\(\s*{PART}(?:[ \t]*\+[ \t]*{PART}){{0,8}},"
    rf"\s*{DIMENSION},\s*{DIMENSION},\s*({LITERAL}),\s*({LITERAL}|null),"
    rf"\s*null,\s*null,\s*(?:this\.getTagsForStencil\(gn,\s*({LITERAL}),"
    rf"\s*dt(?:[ \t]*\+[ \t]*({LITERAL}))?\)\.join\(' '\)|dt[ \t]*\+[ \t]*({LITERAL}))\)",
    re.MULTILINE,
)
DATA_ENTRY = re.compile(
    rf"^[ \t]*this\.addDataEntry\(\s*dt[ \t]*\+[ \t]*({LITERAL}),"
    rf"\s*{DIMENSION},\s*{DIMENSION},\s*({LITERAL}),\s*{LITERAL}\s*\)",
    re.MULTILINE,
)
MAX_TOTAL_SOURCE = 8_000_000
FAMILY_TERMS = {
    "AWS": "aws amazon web services", "Azure": "azure microsoft cloud",
    "GCP": "gcp google cloud", "Cisco": "cisco",
}

ALIASES = {
    "k8s": "kubernetes", "reseau": "network", "parefeu": "firewall",
    "commutateur": "switch", "routeur": "router", "serveur": "server",
}


def _literal(value: str | None) -> str:
    if value is None or value == "null":
        return ""
    # Only normalize a literal newline used by palette labels. Other escapes stay unsupported.
    return value[1:-1].replace(r"\n", " ")


def index_palette(raw: bytes, family: str, commit: str) -> dict[str, Any]:
    source = raw.decode("utf-8")
    entries: list[dict[str, Any]] = []
    line = 1
    previous = 0
    for match in ENTRY.finditer(source):
        line += source.count("\n", previous, match.start())
        previous = match.start()
        literal = _literal(match[2] if match[2] != "null" else match[1])
        tags = " ".join(_literal(match[i]) for i in (3, 4, 5)).strip()
        title = _title(literal)
        if title is None or "\\" in literal or "\\" in tags or len(tags) > 320:
            continue
        if tags and _title(tags) is None:
            continue
        identifier = _sha(f"{commit}\0{family}\0{line}".encode())
        words = _words(tags)
        # Exact reviewed upstream entry uses the abbreviated name ING.
        if commit == CORE and identifier == INGRESS_ID and title == "ING":
            words.append("ingress")
        entries.append({
            "id": identifier, "title": title, "family": family, "tags": words,
            "source_line": line, "activation": "NOT_AUTHORIZED",
            "rights": "NOT_REVIEWED",
        })
    data_entries = []
    for match in DATA_ENTRY.finditer(source):
        data_title, data_tags = _title(_literal(match[2])), _title(_literal(match[1]))
        if data_title is None or data_tags is None or "\\" in data_title or "\\" in data_tags:
            continue
        data_line = source.count("\n", 0, match.start()) + 1
        data_entries.append({
            "id": _sha(f"{commit}\0{family}\0data\0{data_line}".encode()),
            "title": data_title, "family": family, "tags": _words(data_tags),
            "source_line": data_line, "activation": "NOT_AUTHORIZED", "rights": "NOT_REVIEWED",
        })
    # Textual call markers, not counts of unique or available shapes.
    return {
        "family": family, "entries": entries, "data_entries": data_entries,
        "indexed_data": len(data_entries),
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
    if not isinstance(records, list) or not 1 <= len(records) <= 128:
        raise ValueError("liste de palettes invalide")
    families: set[str] = set()
    reports: list[dict[str, Any]] = []
    total = 0
    for record in records:
        family, size = record["family"], record["bytes"]
        if (
            not isinstance(family, str) or not re.fullmatch(r"[A-Za-z0-9]+", family)
            or family in families or type(size) is not int or not 0 < size <= MAX_SOURCE
        ):
            raise ValueError("palette invalide")
        total += size
        if total > MAX_TOTAL_SOURCE:
            raise ValueError("budget des palettes dépassé")
        families.add(family)
        raw = _read(source / f"{PREFIX}Sidebar-{family}.js", size)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw,
                            usedforsecurity=False).hexdigest()
        if len(raw) != size or blob != record["git_blob_sha1"]:
            raise ValueError("empreinte de palette divergente")
        reports.append(index_palette(raw, family, commit))
    return {
        "core_commit": commit, "palettes": reports,
        "unindexed_resources": lock.get("unindexed_resources", {}),
    }


def search_native(index: dict[str, Any], query: str, limit: int = 20) -> dict[str, Any]:
    if not 1 <= len(query) <= 100 or not query.isprintable() or not 1 <= limit <= 30:
        raise ValueError("recherche invalide")
    words = [ALIASES.get(word, word) for word in _words(query)]
    if not words:
        raise ValueError("recherche vide")
    ranked: list[tuple[int, str, str, dict[str, Any]]] = []
    coverage = []
    for palette in index["palettes"]:
        coverage.append({k: v for k, v in palette.items() if k not in {"entries", "data_entries"}})
        family = palette["family"]
        family_words = _words(family)
        for prefix, terms in FAMILY_TERMS.items():
            if family.startswith(prefix):
                family_words.extend(_words(terms))
        for entry in palette["entries"]:
            title = _words(entry["title"])
            vocabulary = title + entry["tags"] + family_words
            if all(word in vocabulary for word in words):
                rank = 0 if title == words else 1 if all(w in title for w in words) else 2
                ranked.append((rank, entry["title"].casefold(), entry["id"], entry))
    ranked.sort(key=lambda row: row[:3])
    return {
        "assessment": "NATIVE_SOURCE_METADATA_SEARCH_ONLY",
        "core_commit": index["core_commit"], "coverage": coverage,
        "unindexed_resources": index.get("unindexed_resources", {}),
        "rights": "NOT_REVIEWED",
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
