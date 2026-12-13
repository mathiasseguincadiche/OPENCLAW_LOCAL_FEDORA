"""F02d: only cached, individually approved and normalized PNG pixels enter a candidate."""
from __future__ import annotations

import base64
import hashlib
import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, PngImagePlugin

from clawfedora import drawio_native_candidate, drawio_selection_plan
from clawfedora.agent_tools import diagram
from clawfedora.drawio import _document, export_page_svg
from clawfedora.drawio_agent_catalog import run, snapshot, store_snapshot
from clawfedora.drawio_catalog_cache import _canonical, _sha, prepare, store
from clawfedora.drawio_catalog_index import build_index
from clawfedora.drawio_complementary_png import PREFIX, normalize_png, prepare_png

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = "libs/example.xml"
COMMIT = "a" * 40


def _png(size: tuple[int, int] = (400, 400), *, animated: bool = False) -> bytes:
    image = Image.new("RGBA", size, (50, 100, 150, 255))
    info = PngImagePlugin.PngInfo()
    info.add_text("untrusted", "metadata not copied into candidate")
    out = io.BytesIO()
    image.save(out, format="PNG", pnginfo=info, save_all=animated,
               append_images=[Image.new("RGBA", size, "red")] if animated else [])
    return out.getvalue()


def _uri(raw: bytes) -> str:
    return PREFIX + base64.b64encode(raw).decode("ascii")


def test_png_reencoded_without_metadata() -> None:
    raw = _png()
    cleaned, evidence = normalize_png(_uri(raw))
    assert normalize_png(_uri(raw)) == (cleaned, evidence)
    assert evidence["source_png_sha256"] == _sha(raw)
    assert evidence["normalized_png_sha256"] == _sha(cleaned)
    assert evidence["original_dimensions"] == [400, 400]
    assert evidence["icon_dimensions"] == [64, 64]
    with Image.open(io.BytesIO(cleaned)) as image:
        assert image.size == (64, 64)
        assert image.getpixel((0, 0)) == (50, 100, 150, 255)
        assert "untrusted" not in image.info


@pytest.mark.parametrize("data", [
    "https://example.invalid/icon.png", "data:image/svg+xml;base64,AAAA",
    PREFIX + "not base64", _uri(b"not png"), _uri(_png((513, 1))),
    _uri(_png(animated=True)), _uri(_png() + b"trailing"),
    _uri(_png()[:-1]), _uri(_png()[:29] + b"xxxx" + _png()[33:]),
])
def test_png_rejects_noncanonical_or_unsupported_input(data: str) -> None:
    with pytest.raises(ValueError):
        normalize_png(data)


def _cached(tmp_path: Path) -> tuple[Path, Path, dict[str, Any], Path]:
    config = tmp_path / "config/drawio"
    config.mkdir(parents=True)
    desktop = (ROOT / "config/drawio/desktop-release-lock.json").read_bytes()
    core = json.loads(desktop)["core_submodule_commit"]
    (config / "desktop-release-lock.json").write_bytes(desktop)
    (config / "native-palette-lock.json").write_bytes(_canonical({"core_commit": core}))
    source = tmp_path / "source"
    library = source / LIBRARY
    library.parent.mkdir(parents=True)
    raw = ("<mxlibrary>" + json.dumps([
        {"title": "Sample", "data": _uri(_png())},
        {"title": "Unsafe SVG", "data": "data:image/svg+xml;base64,AAAA"},
        {"title": "External", "data": "https://example.invalid/image.png"},
    ]) + "</mxlibrary>").encode()
    library.write_bytes(raw)
    inventory = _canonical({
        "assessment": "UPSTREAM_TREE_INVENTORY_ONLY",
        "sources": [{"repository": "jgraph/drawio-libs", "commit": COMMIT}],
        "complementary_libraries": [{
            "path": LIBRARY, "bytes": len(raw), "git_blob_sha1": hashlib.sha1(
                f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False,
            ).hexdigest(),
        }],
    })
    (config / "catalog-inventory.json").write_bytes(inventory)
    selection = _canonical({
        "schema": 1, "inventory_sha256": _sha(inventory), "commit": COMMIT,
        "libraries": [{
            "path": LIBRARY, "sha256": _sha(raw), "license": "synthetic fixture",
            "rights_reference": "test only", "notice": "not a real license",
            "scope": "local_consultation",
        }],
    })
    receipt, contents = prepare(inventory, selection, source)
    revision = store(tmp_path / "runtime/drawio-catalog", receipt, contents)
    index = snapshot({"core_commit": core, "palettes": []}, [], {"entries": []},
                     build_index(inventory, revision))
    store_snapshot(tmp_path, index)
    return config, revision, index, source


def test_private_candidate_requires_cache_and_exact_individual_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, revision, index, source = _cached(tmp_path)
    monkeypatch.setattr(drawio_selection_plan, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(drawio_native_candidate, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(drawio_native_candidate, "verified_bundle", lambda *_: b"fixture")
    monkeypatch.setattr(drawio_native_candidate, "stencil_entries", lambda *_, **_kw: {"entries": []})
    row = next(r for r in index["rows"] if r["title"] == "Sample")
    search = run(tmp_path, {"operation": "search", "query": "sample"})
    assert search["results"][0]["activation"] == "NOT_AUTHORIZED"
    assert PREFIX not in str(search)
    graph: dict[str, Any] = {
        "nodes": ["Sample", "Service"], "node_types": ["service", "service"],
        "edges": [[0, 1]], "audience": "private",
    }
    request = {
        "id": row["id"], "catalog_sha256": search["catalog_sha256"],
        "view_index": 0, "node_index": 0, "node_type": "service",
    }
    generic = diagram(graph)["drawio"]
    review = drawio_selection_plan.assess(tmp_path, generic, [request])
    assert review["state"] == "OPERATOR_REVIEW_REQUIRED"
    assert "image=data:" not in str(review)
    with pytest.raises(ValueError, match="accord"):
        drawio_native_candidate.prepare_candidate(tmp_path, graph, [request], source)
    with pytest.raises(ValueError, match="privée"):
        drawio_selection_plan.assess(
            tmp_path, diagram({**graph, "audience": "public"})["drawio"], [request],
        )
    for other in (r for r in index["rows"] if r["id"] != row["id"]):
        with pytest.raises(ValueError):
            drawio_selection_plan.assess(tmp_path, generic, [{**request, "id": other["id"]}])
    with pytest.raises(ValueError):
        prepare_png(tmp_path, config, {**row, "title": "Wrong"})
    approval = {
        "schema": 1, "plan_sha256": review["plan_sha256"],
        "decision": "APPROVE_NATIVE_SELECTION_ONLY",
        "rights": [{
            "id": row["id"], "audience": "private", "license": "synthetic fixture",
            "rights_reference": "test only", "notice": "not a real license", "decision": "PERMITTED",
        }],
    }
    approved = drawio_selection_plan.store_approval(tmp_path, review["plan"], approval)
    candidate = drawio_native_candidate.prepare_candidate(tmp_path, graph, [request], source)
    assert candidate["graph_preserved"] is True
    assert candidate["publication"] == "NOT_AUTHORIZED"
    assert candidate["native_rendering"] == "NOT_TESTED"
    change = candidate["changes"][0]
    assert change["adapter"] == "COMPLEMENTARY_PNG_NORMALIZED"
    assert change["source_revision"] == revision.name
    assert change["entry_position"] == 0
    assert change["icon_dimensions"] == [64, 64]
    page = _document(candidate["drawio"]).find("diagram")
    assert page is not None
    node = page.find("mxGraphModel/root/mxCell[@id='n0']")
    assert node is not None and node.get("value") == "Sample"
    style = node.attrib["style"]
    assert "image=data:image/png," in style and ";base64," not in style
    with pytest.raises(ValueError, match="export natif"):
        export_page_svg(page)
    approved.unlink()
    with pytest.raises(ValueError, match="accord"):
        drawio_native_candidate.prepare_candidate(tmp_path, graph, [request], source)
    library = revision / LIBRARY
    library.chmod(0o600)
    library.write_bytes(b"tampered")
    with pytest.raises(ValueError):
        prepare_png(tmp_path, config, row)
