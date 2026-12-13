"""D04b: operator-reviewed, graph-bound stencil selection; never applies a native style."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from clawfedora.diagram_layouts import NODE_TYPES
from clawfedora.diagram_publication import publication_check
from clawfedora.drawio import _document, inspect_diagram
from clawfedora.drawio_agent_catalog import HEX64, _identity, load_snapshot
from clawfedora.drawio_catalog_cache import _canonical, _object, _read, _review_text, _sha, _unlinked
from clawfedora.drawio_complementary_png import prepare_png
from clawfedora.drawio_fixed_adapters import adapter_for
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

APPROVALS = Path("runtime/drawio-catalog/approvals")
MAX_APPROVAL = 24_000
MAX_SELECTIONS = 8


def build_plan(runtime: Path, drawio: str, requests: Any) -> dict[str, Any]:
    """Bind exact generated source, view, declared node type, candidate and audience."""
    if not isinstance(requests, list) or not 1 <= len(requests) <= MAX_SELECTIONS:
        raise ValueError("1 à 8 sélections catalogue requises")
    inspect_diagram(drawio)
    pages = _document(drawio).findall("diagram")
    if not pages:
        raise ValueError("source Draw.io multipage native requise")
    audiences = {page.get("clawfedoraAudience") for page in pages}
    if len(audiences) != 1 or not audiences <= {"public", "private"}:
        raise ValueError("toutes les vues doivent déclarer la même diffusion")
    for page in pages:
        publication_check(page, {"audience": page.get("clawfedoraAudience")})
    loaded = load_snapshot(runtime)
    if loaded is None:
        raise ValueError("catalogue non préparé : conserver la forme générique")
    index, digest = loaded
    candidates = {row["id"]: row for row in index["rows"]}
    selected: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    complementary: set[str] = set()
    for request in requests:
        if not isinstance(request, dict) or set(request) != {
            "catalog_sha256", "id", "view_index", "node_index", "node_type",
        }:
            raise ValueError("sélection catalogue invalide")
        identifier = _identity(request["id"], HEX64)
        if _identity(request["catalog_sha256"], HEX64) != digest:
            raise ValueError("catalogue modifié : relancer la recherche")
        view, node, kind = request["view_index"], request["node_index"], request["node_type"]
        if (
            type(view) is not int or not 0 <= view < len(pages)
            or type(node) is not int or not 0 <= node <= 7
            or not isinstance(kind, str) or kind not in NODE_TYPES or (view, node) in seen
        ):
            raise ValueError("vue, nœud ou type de sélection invalide ou dupliqué")
        seen.add((view, node))
        page = pages[view]
        audience = page.get("clawfedoraAudience")
        if audience not in {"public", "private"}:
            raise ValueError("diffusion explicite requise pour la sélection")
        cell = page.find(f"mxGraphModel/root/mxCell[@id='n{node}'][@vertex='1']")
        if cell is None or cell.get("clawfedoraKind") != kind:
            raise ValueError("type déclaré ou nœud divergent de la vue")
        candidate = candidates.get(identifier)
        if candidate is None:
            raise ValueError("identifiant catalogue inconnu")
        if candidate["origin"] == "complementary":
            if audience != "private":
                raise ValueError("adaptateur complémentaire limité à la diffusion privée")
            if identifier not in complementary:
                if complementary:
                    raise ValueError("un seul PNG complémentaire distinct par plan")
                prepare_png(runtime, REPO_ROOT / "config/drawio", candidate)
                complementary.add(identifier)
        elif candidate["origin"] != "compiled_stencil" and adapter_for(candidate) is None:
            raise ValueError("stencil compilé ou adaptateur fixe connu requis")
        selected.append({
            **request, "audience": audience, "origin": candidate["origin"],
            "revision": candidate["revision"],
        })
    selected.sort(key=lambda row: (row["view_index"], row["node_index"]))
    # The entire source digest includes all pages, boundaries, geometry and edge endpoints.
    return {
        "schema": 1, "drawio_sha256": _sha(drawio.encode()), "catalog_sha256": digest,
        "selections": selected,
    }


def review_approval(plan: dict[str, Any], approval: dict[str, Any]) -> None:
    """Validate an explicit operator declaration, not the legal correctness of its claims."""
    if (
        set(approval) != {"schema", "plan_sha256", "decision", "rights"}
        or approval["schema"] != 1 or approval["plan_sha256"] != _sha(_canonical(plan))
        or approval["decision"] != "APPROVE_NATIVE_SELECTION_ONLY"
    ):
        raise ValueError("accord opérateur divergent")
    rights = approval["rights"]
    expected = {(row["id"], row["audience"]) for row in plan["selections"]}
    if not isinstance(rights, list) or len(rights) != len(expected):
        raise ValueError("droits individuels requis")
    seen: set[tuple[str, str]] = set()
    for row in rights:
        if not isinstance(row, dict) or set(row) != {
            "id", "audience", "license", "rights_reference", "notice", "decision",
        }:
            raise ValueError("déclaration de droits invalide")
        key = (_identity(row["id"], HEX64), _review_text(row["audience"], 12))
        if key not in expected or key in seen or row["decision"] != "PERMITTED":
            raise ValueError("droits ou diffusion non approuvés")
        seen.add(key)
        for field in ("license", "rights_reference", "notice"):
            _review_text(row[field], 500)


def approval_path(runtime: Path, plan: dict[str, Any]) -> Path:
    return runtime / APPROVALS / f"{_sha(_canonical(plan))}.json"


def store_approval(runtime: Path, plan: dict[str, Any], approval: dict[str, Any]) -> Path:
    review_approval(plan, approval)
    raw = _canonical(approval)
    if len(raw) > MAX_APPROVAL:
        raise ValueError("accord trop volumineux")
    path = approval_path(runtime, plan)
    _unlinked(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.stat().st_dev != runtime.stat().st_dev:
        raise ValueError("accord hors volume")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
    except OSError:
        path.unlink()
        raise
    return path


def assess(runtime: Path, drawio: str, requests: Any) -> dict[str, Any]:
    plan = build_plan(runtime, drawio, requests)
    path = approval_path(runtime, plan)
    _unlinked(path)
    result = {
        "plan": plan, "plan_sha256": _sha(_canonical(plan)),
        "state": "OPERATOR_REVIEW_REQUIRED", "activation": "NOT_AUTHORIZED",
        "rendering": "GENERIC_ONLY", "graph_modified": False,
    }
    if path.exists():
        if path.stat().st_mode & 0o222:
            raise ValueError("accord opérateur modifiable")
        raw = _read(path, MAX_APPROVAL)
        review_approval(plan, _object(raw))
        result.update({
            "state": "SELECTION_APPROVED_NATIVE_RENDERER_REQUIRED",
            "activation": "NOT_AUTHORIZED",
            "approval_sha256": _sha(raw),
        })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drawio", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--approval", type=Path)
    args = parser.parse_args()
    try:
        runtime = load_settings().runtime_root
        drawio = _read(args.drawio.absolute(), 60_000).decode()
        requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
        plan = build_plan(runtime, drawio, requests)
        if args.approval is not None:
            if os.geteuid() == 0:
                raise ValueError("opérateur non root requis")
            require_storage(runtime)
            marker = runtime / ".openclaw-fedora-runtime"
            _unlinked(marker)
            if not marker.is_file():
                raise ValueError("runtime géré requis")
            approval = _object(_read(args.approval.absolute(), MAX_APPROVAL))
            store_approval(runtime, plan, approval)
        print(json.dumps(assess(runtime, drawio, requests), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"SELECTION_PLAN_REFUSE: {type(exc).__name__}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
