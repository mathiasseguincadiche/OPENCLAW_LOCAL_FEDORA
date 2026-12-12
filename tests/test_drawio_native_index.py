"""D03b reads verified palette metadata without exposing or executing artwork."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from clawfedora.drawio_native_index import PREFIX, build_native_index, search_native

COMMIT = "a" * 40
RAW = (
    "this.createVertexTemplateEntry(s + 'OPAQUE_STYLE', 50, 50, '', 'Firewall', "
    "null, null, this.getTagsForStencil(gn, 'security firewall', dt).join(' ')),\n"
    "this.createVertexTemplateEntry(dynamicStyle(), 50, 50, '', 'Other');\n"
    "this.addDataEntry('OPAQUE_DATA');\n"
).encode()


def test_verified_native_metadata_and_alias(tmp_path: Path) -> None:
    path = tmp_path / f"{PREFIX}Sidebar-Network.js"
    path.parent.mkdir(parents=True)
    path.write_bytes(RAW)
    blob = hashlib.sha1(f"blob {len(RAW)}\0".encode() + RAW,
                        usedforsecurity=False).hexdigest()
    lock = {
        "schema": 1, "assessment": "PINNED_SOURCE_METADATA_ONLY", "core_commit": COMMIT,
        "palettes": [{"family": "Network", "bytes": len(RAW), "git_blob_sha1": blob}],
    }
    desktop = {"core_submodule_commit": COMMIT}
    index = build_native_index(lock, desktop, tmp_path)
    assert index == build_native_index(lock, desktop, tmp_path)
    result = search_native(index, "réseau parefeu")
    assert result["match_count"] == 1
    assert result["results"][0]["title"] == "Firewall"
    assert result["coverage"][0]["indexed"] == 1
    assert result["coverage"][0]["vertex_markers"] == 2
    assert result["coverage"][0]["data_markers"] == 1
    assert result["activation"] == "NOT_AUTHORIZED"
    assert "OPAQUE" not in str(index)
    assert search_native(index, "Other")["state"] == "NO_MATCH_IN_INDEX"
    with pytest.raises(ValueError):
        build_native_index(lock, {"core_submodule_commit": "b" * 40}, tmp_path)
    path.write_bytes(RAW.replace(b"Firewall", b"Tampered"))
    with pytest.raises(ValueError):
        build_native_index(lock, desktop, tmp_path)
    path.unlink()
    path.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        build_native_index(lock, desktop, tmp_path)
