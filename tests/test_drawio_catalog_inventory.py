"""D01 records inventory, not permission to install or use third-party artwork."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA1 = re.compile(r"[0-9a-f]{40}")


def test_inventory_is_pinned_and_non_authorizing() -> None:
    data = json.loads(
        (ROOT / "config/drawio/catalog-inventory.json").read_text(encoding="utf-8")
    )
    assert data["schema"] == 1
    assert data["assessment"] == "UPSTREAM_TREE_INVENTORY_ONLY"
    assert data["installation_authorized"] is data["asset_use_authorized"] is False
    assert data["native_rendering"] == "NOT_TESTED"
    sources = {item["repository"]: item for item in data["sources"]}
    assert set(sources) == {"jgraph/drawio", "jgraph/drawio-libs", "jgraph/drawio-desktop"}
    for item in sources.values():
        for key in ("commit", "tree", "readme_blob_sha1"):
            assert SHA1.fullmatch(item[key])
        assert item["tree_entries"] > 0
    assert SHA1.fullmatch(data["desktop_core_submodule_commit"])
    assert data["desktop_core_submodule_commit"] != sources["jgraph/drawio"]["commit"]


def test_catalogue_counts_and_library_rights_are_explicit() -> None:
    data = json.loads(
        (ROOT / "config/drawio/catalog-inventory.json").read_text(encoding="utf-8")
    )
    groups = data["core_image_families"]
    libraries = data["complementary_libraries"]
    core = data["core_stencil_and_sidebar_files"]
    assert sum(item["files"] for item in groups.values()) == 1918
    assert len(groups) == 10
    assert len(libraries) == 103
    assert len(core) == 73
    for items in (core, libraries):
        assert len({item["path"] for item in items}) == len(items)
        assert all(item["bytes"] >= 0 and SHA1.fullmatch(item["git_blob_sha1"]) for item in items)
    assert all(item["path"].startswith("libs/") and item["path"].endswith(".xml")
               for item in libraries)
    assert all(item["rights_review"] == "PENDING" and item["enabled"] is False
               for item in libraries)
    assert any(item["path"].endswith("/stencils.min.js") for item in core)
