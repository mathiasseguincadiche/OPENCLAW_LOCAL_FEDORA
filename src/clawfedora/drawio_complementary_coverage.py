"""F02c: inventory verified public library titles without rights grants or installation."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from clawfedora.drawio_catalog_cache import (
    MAX_LIBRARY,
    MAX_SELECTION,
    MAX_TOTAL,
    _canonical,
    _object,
    _read,
    _relative,
    _sha,
)
from clawfedora.drawio_catalog_index import MAX_ENTRIES, _words, entry_metadata, library_values
from clawfedora.drawio_complementary_png import normalize_png
from clawfedora.drawio_technology_gallery import references
from clawfedora.storage import REPO_ROOT

MAX_HITS = 8
MAX_LIBRARIES = 256
# Do not claim that generic GitHub or Kubernetes shapes are exact product logos.
TARGETS = ("github actions", "keycloak", "nginx")
GITHUB_ACTIONS_ID = "78cf72ce2db1d85abead921125967562e2901c966a6a5e9577c45488b7cbede2"


def scan(
    inventory_bytes: bytes, source: Path, queries: list[str], tested_commit: str,
) -> dict[str, Any]:
    """Read one bounded library at a time; hash mismatches fail closed."""
    inventory = _object(inventory_bytes)
    if inventory.get("assessment") != "UPSTREAM_TREE_INVENTORY_ONLY":
        raise ValueError("inventaire D01 requis")
    commit = next(row["commit"] for row in inventory["sources"]
                  if row["repository"] == "jgraph/drawio-libs")
    if not re.fullmatch(r"[a-f0-9]{40}", commit) or not re.fullmatch(
        r"[a-f0-9]{40}", tested_commit
    ):
        raise ValueError("révision invalide")
    if not 1 <= len(queries) <= 64 or len(set(queries)) != len(queries) or any(
        not 1 <= len(q) <= 100 or not q.isprintable() or not _words(q) for q in queries
    ):
        raise ValueError("requêtes invalides")
    records = inventory["complementary_libraries"]
    if not isinstance(records, list) or not 1 <= len(records) <= MAX_LIBRARIES:
        raise ValueError("inventaire de bibliothèques invalide")
    total = examined = indexed = skipped = 0
    seen: set[str] = set()
    reports: list[dict[str, Any]] = []
    matches: Counter[str] = Counter()
    exact: Counter[str] = Counter()
    terms = {q: _words(q) for q in queries}
    hits: dict[str, list[dict[str, Any]]] = {q: [] for q in queries}
    png_probe: dict[str, Any] | None = None
    for record in sorted(records, key=lambda row: row["path"]):
        path = _relative(record["path"])
        size = record["bytes"]
        if (path in seen or type(size) is not int or not 0 < size <= MAX_LIBRARY
                or total + size > MAX_TOTAL):
            raise ValueError("budget ou chemin de bibliothèque invalide")
        seen.add(path)
        raw = _read(source / path, size)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
        if len(raw) != size or blob.hexdigest() != record["git_blob_sha1"]:
            raise ValueError("empreinte de bibliothèque divergente")
        total += size
        # A nonstandard envelope is explicitly reported, never executed or repaired.
        try:
            values = library_values(raw)
        except (ValueError, ParseError, DefusedXmlException, RecursionError):
            reports.append({"path": path, "bytes": size, "state": "ENVELOPE_REFUSED",
                            "examined": 0, "indexed": 0, "skipped": 0})
            continue
        examined += len(values)
        if examined > MAX_ENTRIES:
            raise ValueError("budget global des entrées dépassé")
        accepted = 0
        for position, item in enumerate(values):
            entry = entry_metadata(item, commit, path, position)
            if entry is None:
                continue
            accepted += 1
            if entry["id"] == GITHUB_ACTIONS_ID:
                # The upstream README warns of missing permission for DigitalOcean artwork.
                # This diagnostic checks pixels only, never creates a D02a receipt.
                try:
                    _, proof = normalize_png(item.get("data"))
                    png_probe = {"state": "PNG_PIXELS_CHECKED", **proof}
                except ValueError:
                    png_probe = {"state": "PNG_REFUSED"}
                png_probe.update({"id": entry["id"], "rights": "NOT_REVIEWED",
                                  "activation": "NOT_AUTHORIZED"})
            title = _words(entry["title"])
            # Search titles and library names; rank exact title above family-only matches.
            family = _words(path.removesuffix(".xml"))
            for query, words in terms.items():
                if not all(word in title or word in family for word in words):
                    continue
                rank = 0 if title == words else 1 if all(w in title for w in words) else 2
                matches[query] += 1
                exact[query] += int(rank == 0)
                bucket = hits[query]
                bucket.append({
                    **entry, "rank": rank, "rights": "NOT_REVIEWED",
                    "activation": "NOT_AUTHORIZED", "adapter": "NOT_IMPLEMENTED",
                })
                bucket.sort(key=lambda hit: (
                    hit["rank"], hit["title"].casefold(), hit["library"], hit["position"],
                ))
                del bucket[MAX_HITS:]
        indexed += accepted
        skipped += len(values) - accepted
        reports.append({"path": path, "bytes": size, "state": "METADATA_READ",
                        "examined": len(values), "indexed": accepted,
                        "skipped": len(values) - accepted})
    refused = sum(row["state"] == "ENVELOPE_REFUSED" for row in reports)
    report = {
        "assessment": "PINNED_COMPLEMENTARY_METADATA_ONLY",
        "tested_commit": tested_commit, "upstream_commit": commit,
        "inventory_sha256": _sha(inventory_bytes),
        "libraries_verified": len(seen), "bytes_verified": total,
        "libraries_refused": refused, "entries_examined": examined,
        "entries_indexed": indexed, "entries_skipped": skipped,
        "libraries": reports, "queries": [{
            "query": q, "matches": matches[q], "exact_title_matches": exact[q],
            "results": hits[q],
            "state": "METADATA_FOUND" if matches[q] else
                     "NO_MATCH_IN_READABLE_METADATA" if refused else "NO_METADATA_MATCH",
        } for q in queries],
        "github_actions_png_probe": png_probe,
        "rights_verified": False, "cache_installed": False, "native_rendering": "NOT_TESTED",
        "activation": "NOT_AUTHORIZED", "publication": "NOT_AUTHORIZED",
    }
    return {**report, "report_sha256": _sha(_canonical(report))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        queries = sorted({query for case in references(REPO_ROOT).values()
                          for query in case["queries"].values()} | set(TARGETS))
        report = scan(
            _read(REPO_ROOT / "config/drawio/catalog-inventory.json", MAX_SELECTION),
            args.source.absolute(), queries, args.commit,
        )
    except (OSError, ValueError, KeyError, TypeError, StopIteration, RecursionError) as exc:
        print(f"COMPLEMENTARY_COVERAGE_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
