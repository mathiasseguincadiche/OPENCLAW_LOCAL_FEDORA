"""Metadata is searched without decoding or activating the opaque artwork."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from defusedxml.common import DefusedXmlException

from clawfedora.drawio_catalog_cache import prepare, store
from clawfedora.drawio_catalog_index import build_index, search

PATH = "libs/example.xml"


def _revision(tmp_path: Path, data: bytes) -> tuple[bytes, Path]:
    source = tmp_path / "source"
    library = source / PATH
    library.parent.mkdir(parents=True)
    library.write_bytes(data)
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data,
                        usedforsecurity=False).hexdigest()
    inventory = json.dumps({
        "assessment": "UPSTREAM_TREE_INVENTORY_ONLY",
        "sources": [{"repository": "jgraph/drawio-libs", "commit": "a" * 40}],
        "complementary_libraries": [{"path": PATH, "bytes": len(data), "git_blob_sha1": blob}],
    }).encode()
    selection = json.dumps({
        "schema": 1, "inventory_sha256": hashlib.sha256(inventory).hexdigest(),
        "commit": "a" * 40, "libraries": [{
            "path": PATH, "sha256": hashlib.sha256(data).hexdigest(), "license": "MIT",
            "rights_reference": "Référence fictive", "notice": "Notice fictive",
            "scope": "local_consultation",
        }],
    }).encode()
    receipt, contents = prepare(inventory, selection, source)
    return inventory, store(tmp_path / "cache", receipt, contents)


def test_search_exact_accent_and_family_without_payload(tmp_path: Path) -> None:
    data = b'<mxlibrary title="Test">' + json.dumps([
        {"title": "Serveur", "xml": "OPAQUE_COMPRESSED"},
        {"title": "Serveur virtuel", "data": "https://example.invalid/never-fetch"},
        {"title": "Réseau", "data": "OPAQUE_IMAGE"},
        {"xml": "untitled"},
    ], ensure_ascii=False).encode() + b"</mxlibrary>"
    inventory, revision = _revision(tmp_path, data)
    index = build_index(inventory, revision)
    assert index == build_index(inventory, revision)
    assert index["entry_count"] == 3 and index["skipped_entries"] == 1
    assert index["native_shapes"] == "NOT_INDEXED"
    result = search(index, "serveur")
    assert [row["title"] for row in result["results"]] == ["Serveur", "Serveur virtuel"]
    assert result["activation"] == "NOT_AUTHORIZED"
    assert search(index, "reseau example")["match_count"] == 1
    assert search(index, "Docker")["state"] == "NO_MATCH_IN_INDEX"
    assert "OPAQUE" not in str(index)
    assert "https://" not in str(index)


def test_refuse_tampering(tmp_path: Path) -> None:
    inventory, revision = _revision(tmp_path, b"<mxlibrary>[]</mxlibrary>")
    library = revision / PATH
    library.chmod(0o600)
    library.write_bytes(b"<mxlibrary>[ ]</mxlibrary>")
    with pytest.raises(ValueError):
        build_index(inventory, revision)


def test_refuse_dtd_even_with_matching_hashes(tmp_path: Path) -> None:
    inventory, revision = _revision(tmp_path, b"<!DOCTYPE mxlibrary><mxlibrary>[]</mxlibrary>")
    with pytest.raises(DefusedXmlException):
        build_index(inventory, revision)


def test_refuse_invalid_envelope(tmp_path: Path) -> None:
    inventory, revision = _revision(tmp_path, b"<svg>[]</svg>")
    with pytest.raises(ValueError, match="mxlibrary"):
        build_index(inventory, revision)
