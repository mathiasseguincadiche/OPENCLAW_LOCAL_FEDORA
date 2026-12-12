"""D03d metadata fixtures are original and contain no upstream drawing payload."""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

from clawfedora.drawio_stencil_metadata import decode_metadata, stencil_entries
from clawfedora.drawio_unified_index import image_entries, unified_search, verified_bundle

COMMIT = "a" * 40


def _raw() -> bytes:
    # Parent shapes, leaf shape, name attributes, one numeric attribute, close parent.
    ops = bytes([0, 1, 0, 0, 3, 2, 0, 0, 1, 1, 255])
    strings = b"shapes\0name\0mxgraph.networks\0shape\0Firewall\0w\0"
    streams = (ops, b"", b"", b"\x02", strings)
    return struct.pack(">5I", *(len(stream) for stream in streams)) + b"".join(streams)


def _bundle(raw: bytes) -> bytes:
    encoder = zlib.compressobj(wbits=-15)
    payload = base64.b64encode(encoder.compress(raw) + encoder.flush())
    return b"f['network.xml'] = '" + payload + b"';\n"


def test_stencil_names_and_invalid_framing() -> None:
    assert decode_metadata(_raw()) == [("mxgraph.networks", "Firewall")]
    bundle = _bundle(_raw())
    index = stencil_entries(bundle, COMMIT)
    assert index == stencil_entries(bundle, COMMIT)
    assert index["collection_count"] == 1
    assert index["entries"][0]["title"] == "Firewall"
    with pytest.raises(ValueError):
        decode_metadata(_raw()[:-1])
    with pytest.raises(ValueError):
        stencil_entries(bundle + bundle, COMMIT)
    with pytest.raises(ValueError):
        stencil_entries(_bundle(b"bad"), COMMIT)


def test_bundle_verification(tmp_path: Path) -> None:
    path = tmp_path / "src/main/webapp/js/stencils.min.js"
    path.parent.mkdir(parents=True)
    raw = _bundle(_raw())
    path.write_bytes(raw)
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    lock = {"unindexed_resources": {"stencil_bundle": {
        "path": str(path.relative_to(tmp_path)), "bytes": len(raw), "git_blob_sha1": blob,
    }}}
    assert verified_bundle(lock, tmp_path) == raw
    path.write_bytes(b"x" * len(raw))
    with pytest.raises(ValueError):
        verified_bundle(lock, tmp_path)


def test_image_manifest_and_unified_search() -> None:
    manifest = {
        "schema": 1, "assessment": "SOURCE_PATH_METADATA_ONLY", "core_commit": COMMIT,
        "images": [{"path": "network/Firewall.svg", "bytes": 12, "git_blob_sha1": "b" * 40}],
    }
    images = image_entries(manifest, COMMIT)
    native = {"core_commit": COMMIT, "palettes": []}
    stencils = stencil_entries(_bundle(_raw()), COMMIT)
    complementary = {"revision": "c" * 64, "entries": [{
        "title": "Parefeu", "id": "d" * 64, "library": "libs/test.xml",
    }]}
    result = unified_search(native, images, stencils, complementary, "parefeu")
    assert result["match_count"] == 3
    assert {row["origin"] for row in result["results"]} == {
        "image_path", "compiled_stencil", "complementary",
    }
    assert all(row["activation"] == "NOT_AUTHORIZED" for row in result["results"])
    assert unified_search(native, images, stencils, None, "absent")["state"] == "NO_MATCH_IN_INDEX"
    invalid = {**manifest, "images": [
        {"path": "../Firewall.svg", "bytes": 12, "git_blob_sha1": "b" * 40},
    ]}
    with pytest.raises(ValueError):
        image_entries(invalid, COMMIT)


def test_real_image_inventory_is_bound_and_searchable() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "config/drawio/native-image-inventory.json").read_bytes())
    desktop = json.loads((root / "config/drawio/desktop-release-lock.json").read_bytes())
    assert len(image_entries(manifest, desktop["core_submodule_commit"])) == 1918
