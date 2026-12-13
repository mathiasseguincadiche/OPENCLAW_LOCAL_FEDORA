"""D03a: offline metadata search of verified complementary libraries, not activation."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from clawfedora.drawio_catalog_cache import (
    MAX_SELECTION,
    _canonical,
    _object,
    _read,
    _sha,
    prepare,
)
from clawfedora.storage import REPO_ROOT

MAX_ENTRIES = 100_000
MAX_RESULTS = 30
SELECTION_FIELDS = ("path", "sha256", "license", "rights_reference", "notice", "scope")


def _words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c)))


def _title(value: Any) -> str | None:
    if (
        not isinstance(value, str) or not 1 <= len(value) <= 160
        or not value.isprintable() or not value.strip()
        or any(c in value for c in "<>")
    ):
        return None
    return value.strip()


def library_values(raw: bytes) -> list[Any]:
    """Parse the bounded envelope, never decode or follow the inner payloads."""
    root = fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    if root.tag != "mxlibrary" or len(root) or root.text is None:
        raise ValueError("catalogue : enveloppe mxlibrary non prise en charge")
    values = json.loads(root.text)
    if not isinstance(values, list):
        raise ValueError("catalogue : liste mxlibrary requise")
    return values


def entry_metadata(item: Any, commit: str, path: str, position: int) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    title = _title(item.get("title"))
    payloads = [key for key in ("xml", "data") if isinstance(item.get(key), str) and item[key]]
    if title is None or len(payloads) != 1:
        return None
    return {
        "id": _sha(f"{commit}\0{path}\0{position}".encode()), "title": title,
        "library": path, "position": position, "payload_kind": payloads[0],
    }


def verified_revision(
    inventory: bytes, revision: Path, *, max_bytes: int | None = None,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Revalidate the exact D02a receipt and locked bytes, optionally with a lower budget."""
    raw = _read(revision / "receipt.json", MAX_SELECTION)
    receipt = _object(raw)
    if revision.name != _sha(raw) or receipt.get("activation") != "NOT_AUTHORIZED":
        raise ValueError("catalogue : révision ou reçu invalide")
    selection = {
        "schema": 1, "inventory_sha256": receipt["inventory_sha256"],
        "commit": receipt["commit"],
        "libraries": [{k: entry[k] for k in SELECTION_FIELDS}
                      for entry in receipt["libraries"]],
    }
    if max_bytes is not None:
        sizes = {row["path"]: row["bytes"] for row in _object(inventory)["complementary_libraries"]}
        if sum(sizes[row["path"]] for row in selection["libraries"]) > max_bytes:
            raise ValueError("catalogue : révision trop grande pour cet adaptateur")
    checked, contents = prepare(inventory, _canonical(selection), revision)
    if _canonical(checked) != raw:
        raise ValueError("catalogue : reçu divergent")
    return checked, contents


def build_index(inventory: bytes, revision: Path) -> dict[str, Any]:
    """Revalidate the complete D02a receipt and bytes before indexing titles."""
    checked, contents = verified_revision(inventory, revision)
    entries: list[dict[str, Any]] = []
    skipped = 0
    examined = 0
    for library in checked["libraries"]:
        path = library["path"]
        values = library_values(contents[path])
        examined += len(values)
        if examined > MAX_ENTRIES:
            raise ValueError("catalogue : trop d'entrées à indexer")
        for position, item in enumerate(values):
            metadata = entry_metadata(item, checked["commit"], path, position)
            if metadata is None:
                skipped += 1
                continue
            entries.append({
                **metadata,
                "license": library["license"], "scope": library["scope"],
                "activation": "NOT_AUTHORIZED",
            })
    return {
        "assessment": "METADATA_INDEX_ONLY", "revision": revision.name,
        "commit": checked["commit"], "entry_count": len(entries),
        "skipped_entries": skipped, "examined_entries": examined,
        "native_shapes": "NOT_INDEXED", "entries": entries,
    }


def search(index: dict[str, Any], query: str, limit: int = 20) -> dict[str, Any]:
    if not isinstance(query, str) or not 1 <= len(query) <= 100 or not query.isprintable():
        raise ValueError("catalogue : recherche invalide")
    words = _words(query)
    if not words or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("catalogue : recherche ou limite invalide")
    ranked: list[tuple[int, str, str, dict[str, Any]]] = []
    for entry in index["entries"]:
        title = _words(entry["title"])
        family = _words(entry["library"].removesuffix(".xml"))
        if not all(word in title or word in family for word in words):
            continue
        rank = 0 if title == words else 1 if all(word in title for word in words) else 2
        ranked.append((rank, entry["title"].casefold(), entry["id"], entry))
    ranked.sort(key=lambda row: row[:3])
    return {
        "assessment": "METADATA_SEARCH_ONLY", "revision": index["revision"],
        "native_shapes": index["native_shapes"], "match_count": len(ranked),
        "indexed_entries": index["entry_count"], "skipped_entries": index["skipped_entries"],
        "state": "MATCHES_FOUND" if ranked else "NO_MATCH_IN_INDEX",
        "results": [row[3] for row in ranked[:limit]], "activation": "NOT_AUTHORIZED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", type=Path, required=True)
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    try:
        inventory = _read(REPO_ROOT / "config/drawio/catalog-inventory.json", MAX_SELECTION)
        index = build_index(inventory, args.revision.absolute())
        result = search(index, args.query)
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ParseError,
            DefusedXmlException, RecursionError) as exc:
        # Never echo opaque upstream payloads or parser exceptions to agent-facing output.
        print(f"CATALOGUE_INDEX_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
