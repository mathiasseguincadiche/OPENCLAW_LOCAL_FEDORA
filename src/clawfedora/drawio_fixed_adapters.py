"""F02b: two reviewed, fixed native adapter recipes; no arbitrary palette styles."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from clawfedora.drawio_catalog_cache import _object, _read, _sha

CORE = "87d742c0a2dd2b730fac6a19d1896434367b6dbd"
INGRESS_ID = _sha(f"{CORE}\0Kubernetes\0{34}".encode())
DOCKER_ID = _sha(f"{CORE}\0image\0mscae/Docker.svg".encode())
PALETTE_PATH = "src/main/webapp/js/diagramly/sidebar/Sidebar-Kubernetes.js"
DOCKER_PATH = "src/main/webapp/img/lib/mscae/Docker.svg"
PALETTE_BLOB = "338b91b5639f9a305bff4f076703642336864958"
DOCKER_BLOB = "4af6bffbf5567e6877de6f86204bfa20cadb4ec4"

# Fixed literals, never taken from agent input or executed JavaScript.
ADAPTERS: dict[str, dict[str, Any]] = {
    INGRESS_ID: {
        "origin": "native_palette", "title": "ING", "family": "Kubernetes",
        "path": PALETTE_PATH, "bytes": 13755, "git_blob_sha1": PALETTE_BLOB,
        "style": (
            "shape=mxgraph.kubernetes.icon2", "prIcon=ing", "aspect=fixed",
            "fillColor=#2875E2", "strokeColor=#FFFFFF",
            "verticalLabelPosition=bottom", "verticalAlign=top",
        ),
        "adapter": "KUBERNETES_INGRESS_FIXED",
    },
    DOCKER_ID: {
        "origin": "image_path", "title": "Docker", "family": "mscae",
        "path": DOCKER_PATH, "bytes": 7601, "git_blob_sha1": DOCKER_BLOB,
        "style": (
            "shape=label", "image=img/lib/mscae/Docker.svg", "imageWidth=40",
            "imageHeight=40", "imageAlign=left", "imageVerticalAlign=middle",
            "spacingLeft=48", "align=left",
        ),
        "adapter": "DOCKER_PACKAGED_IMAGE_FIXED",
    },
}


def adapter_for(row: dict[str, Any]) -> dict[str, Any] | None:
    candidate = ADAPTERS.get(row.get("id", ""))
    if candidate is None or row.get("revision") != CORE or any(
        row.get(key) != candidate[key] for key in ("origin", "family", "title")
    ):
        return None
    return candidate


def verify_adapter(
    row: dict[str, Any], config: Path, source: Path,
) -> dict[str, Any]:
    """Bind the allowlisted recipe to the locked source bytes, not a model style."""
    adapter = adapter_for(row)
    if adapter is None:
        raise ValueError("adaptateur graphique fixe inconnu")
    if row["id"] == INGRESS_ID:
        lock = _object(_read(config / "native-palette-lock.json", 200_000))
        records = [r for r in lock["palettes"] if r["family"] == "Kubernetes"]
    else:
        lock = _object(_read(config / "native-image-inventory.json", 1_000_000))
        records = [r for r in lock["images"] if r["path"] == "mscae/Docker.svg"]
    if lock["core_commit"] != CORE or len(records) != 1 or any(
        records[0][key] != adapter[key] for key in ("bytes", "git_blob_sha1")
    ):
        raise ValueError("verrou d'adaptateur divergent")
    raw = _read(source / adapter["path"], adapter["bytes"])
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
    if len(raw) != adapter["bytes"] or blob.hexdigest() != adapter["git_blob_sha1"]:
        raise ValueError("empreinte d'adaptateur divergente")
    return {
        "adapter": adapter["adapter"], "source_path": adapter["path"],
        "source_sha256": _sha(raw), "style": adapter["style"],
    }
