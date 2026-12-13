"""Verify read-only complementary coverage without fabricated approvals."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest

from clawfedora.drawio_catalog_cache import _canonical, _sha
from clawfedora.drawio_complementary_coverage import scan

COMMIT = "a" * 40


def _inventory(root: Path, resources: dict[str, bytes]) -> bytes:
    records = []
    for path, raw in resources.items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
        records.append({"path": path, "bytes": len(raw), "git_blob_sha1": blob.hexdigest()})
    return json.dumps({
        "assessment": "UPSTREAM_TREE_INVENTORY_ONLY",
        "sources": [{"repository": "jgraph/drawio-libs", "commit": COMMIT}],
        "complementary_libraries": records,
    }).encode()


def _library(entries: list[dict[str, Any]]) -> bytes:
    return ("<mxlibrary>" + escape(json.dumps(entries)) + "</mxlibrary>").encode()


def test_verified_metadata_matches_do_not_grant_rights(tmp_path: Path) -> None:
    entries = [
        {"title": "NGINX Proxy", "xml": "OPAQUE_COMPRESSED"},
        {"title": "NGINX", "data": "https://example.invalid/never-fetch"},
        {"title": "NGINX", "xml": "one", "data": "two"},
        {"xml": "untitled"},
    ]
    inventory = _inventory(tmp_path, {
        "libs/example.xml": _library(entries),
        "libs/github-actions.xml": _library([{"title": "Runner", "xml": "opaque"}]),
    })
    report = scan(inventory, tmp_path, ["nginx", "keycloak", "github actions"], COMMIT)
    assert report == scan(inventory, tmp_path, ["nginx", "keycloak", "github actions"], COMMIT)
    assert report.pop("report_sha256") == _sha(_canonical(report))
    assert report["libraries_verified"] == 2
    assert report["entries_examined"] == 5 and report["entries_indexed"] == 3
    assert report["entries_skipped"] == 2
    nginx, keycloak, github = report["queries"]
    assert nginx["matches"] == 2 and nginx["exact_title_matches"] == 1
    assert [row["title"] for row in nginx["results"]] == ["NGINX", "NGINX Proxy"]
    assert keycloak["state"] == "NO_METADATA_MATCH"
    assert github["results"][0]["rank"] == 2
    assert nginx["results"][0]["id"] == _sha(f"{COMMIT}\0libs/example.xml\0{1}".encode())
    assert all(row["activation"] == "NOT_AUTHORIZED" for row in nginx["results"])
    assert report["cache_installed"] is False and report["rights_verified"] is False
    assert "OPAQUE" not in str(report) and "https://" not in str(report)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["libs"]


def test_refused_envelope_is_not_reported_as_proof_of_absence(tmp_path: Path) -> None:
    inventory = _inventory(tmp_path, {
        "libs/example.xml": b"<!DOCTYPE mxlibrary><mxlibrary>[]</mxlibrary>",
        "libs/valid.xml": _library([{"title": "NGINX", "xml": "opaque"}]),
    })
    report = scan(inventory, tmp_path, ["keycloak"], COMMIT)
    assert report["libraries_verified"] == 2 and report["libraries_refused"] == 1
    assert report["libraries"][0]["state"] == "ENVELOPE_REFUSED"
    assert report["queries"][0]["state"] == "NO_MATCH_IN_READABLE_METADATA"


def test_tampering_aborts_even_when_no_query_matches(tmp_path: Path) -> None:
    inventory = _inventory(tmp_path, {"libs/example.xml": b"<mxlibrary>[]</mxlibrary>"})
    (tmp_path / "libs/example.xml").write_bytes(b"<mxlibrary>[ ]</mxlibrary>")
    with pytest.raises(ValueError):
        scan(inventory, tmp_path, ["keycloak"], COMMIT)


def test_bounded_shortlist_counts_all_matches(tmp_path: Path) -> None:
    inventory = _inventory(tmp_path, {"libs/example.xml": _library([
        {"title": f"NGINX {i}", "xml": "opaque"} for i in range(20)
    ])})
    result = scan(inventory, tmp_path, ["nginx"], COMMIT)["queries"][0]
    assert result["matches"] == 20 and len(result["results"]) == 8
