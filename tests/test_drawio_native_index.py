"""D03b reads verified palette metadata without exposing or executing artwork."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from clawfedora.drawio_native_index import PREFIX, build_native_index, index_palette, search_native

COMMIT = "a" * 40
RAW = (
    b"this.createVertexTemplateEntry(s + 'OPAQUE_STYLE', 50, 50, '', 'Firewall', "
    b"null, null, this.getTagsForStencil(gn, 'security firewall', dt).join(' ')),\n"
    b"this.createVertexTemplateEntry(dynamicStyle(), 50, 50, '', 'Other');\n"
    b"this.addDataEntry('OPAQUE_DATA');\n"
)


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


def test_cloud_literal_variants_and_family_search() -> None:
    raw = (
        b"this.createVertexTemplateEntry(n + 'opaque' + gn + '.service;',\n"
        b"  s * 78, s * 78, '', 'Compute', null, null, "
        b"this.getTagsForStencil(gn, 'virtual machine', dt).join(' ')),\n"
        b"this.createVertexTemplateEntry(n + 'opaque', 50, 50, 'Cloud\\nStorage', null, "
        b"null, null, this.getTagsForStencil(gn, '', dt + 'object storage').join(' ')),\n"
        b"this.createVertexTemplateEntry(n + 'opaque', 50, 50, '', 'Gateway', null, null, "
        b"dt + 'network gateway'),\n"
        b"this.createVertexTemplateEntry(runCode(), 50, 50, '', 'Ignore', null, null, "
        b"dt + 'ignore'),\n"
    )
    palette = index_palette(raw, "AWS4", COMMIT)
    index = {"core_commit": COMMIT, "palettes": [palette]}
    assert palette["indexed"] == 3
    assert palette["vertex_markers"] == 4
    assert search_native(index, "aws virtual machine")["results"][0]["title"] == "Compute"
    assert search_native(index, "amazon object storage")["results"][0]["title"] == "Cloud Storage"
    assert search_native(index, "gateway")["match_count"] == 1
    assert search_native(index, "ignore")["match_count"] == 0
    assert "opaque" not in str(index)
    assert search_native(index, "compute")["results"][0]["rights"] == "NOT_REVIEWED"


def test_data_entry_metadata_does_not_decode_payload() -> None:
    raw = b"this.addDataEntry(dt + 'ring bus', 100, 100, 'Ring Bus',\n 'OPAQUE_DATA'),"
    palette = index_palette(raw, "Network", COMMIT)
    assert palette["indexed_data"] == 1
    assert palette["data_entries"][0]["title"] == "Ring Bus"
    assert "OPAQUE_DATA" not in str(palette)
