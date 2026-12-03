"""Read-only coherence review of selected managed documentary outputs.

No remote access, automatic correction, model call or semantic certification.
Report identifiers and finding codes, never document values or private paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from collections import defaultdict
from pathlib import Path
from typing import Any

from clawfedora.document_exports import export_structured
from clawfedora.document_spec import KEY, SHA, canonical_bytes, normalize
from clawfedora.presentation_documents import normalize_deck
from clawfedora.project_common import ALLOWED_OUTPUT_ROOTS, validate_task_id
from clawfedora.spreadsheet_documents import normalize_workbook
from clawfedora.structured_response import parse_response

SUPPORTS = {
    "github": "md", "notion": "notion", "docx": "docx", "pdf": "pdf",
    "odt": "odt", "pptx": "pptx", "xlsx": "xlsx",
}
MAX_ITEMS = 12
MAX_FILE = 2_000_000
MAX_REPORT_FINDINGS = 200
AUDIT_PATH = "context/audit-document-coherence.json"


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _key(value: object) -> str:
    if not isinstance(value, str) or KEY.fullmatch(value) is None:
        raise ValueError("identifiant de cohérence invalide")
    return value


def _path(value: object) -> str:
    from clawfedora.document_spec import _relative

    return _relative(value)


def _read(root: Path, relative: str, limit: int = MAX_FILE) -> bytes:
    relative = _path(relative)
    target = root / relative
    if any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError("source liée interdite")
    if not target.is_file() or target.stat().st_size > limit:
        raise ValueError("source absente ou hors limites")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(target, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("source non régulière ou hors limites")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("source hors limites")
    return data


def _object(raw: bytes) -> dict[str, Any]:
    return parse_response(raw.decode("utf-8"), {"type": "object"})


def _documents(content: str, support: str) -> list[dict[str, Any]]:
    if support == "pptx":
        return [normalize_deck(content)["document"]]
    if support == "xlsx":
        return [normalize_workbook(content)["document"]]
    if support == "notion":
        raw = parse_response(content, {"type": "object"})
        return [
            normalize(canonical_bytes(page).decode("utf-8"))
            for page in [raw["home"], *raw["spaces"].values()]
        ]
    return [normalize(content)]


def _output_source(output: str, support: str) -> str:
    if support == "notion":
        if not output.endswith(".notion.json"):
            raise ValueError("sortie studio .notion.json requise")
        return output.removesuffix(".notion.json") + ".notion-source.json"
    if Path(output).suffix != "." + SUPPORTS[support]:
        raise ValueError("extension de sortie différente du support")
    return str(Path(output).with_suffix(".json"))


def _finding(code: str, members: list[str], **extra: Any) -> dict[str, Any]:
    return {"code": code, "artifacts": sorted(set(members)), **extra}


def _entry(
    root: Path, item: dict[str, Any], findings: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    ident = _key(item["id"])
    support = item["support"]
    if not isinstance(support, str) or support not in SUPPORTS:
        raise ValueError("support documentaire inconnu")
    task = validate_task_id(item["task"])
    if task != item["task"]:
        raise ValueError("identité de tâche non canonique")
    output = _path(item["output"])
    parts = Path(output).parts
    if len(parts) < 3 or parts[0] not in ALLOWED_OUTPUT_ROOTS or parts[1] != task:
        raise ValueError("sortie hors tâche sélectionnée")
    source = _output_source(output, support)
    receipt = _object(_read(root, f"context/document-sources/{task}.json", 160_000))
    record = receipt.get(output)
    if not isinstance(record, dict) or set(record) != {
        "source", "source_sha256", "export_sha256",
    } or record["source"] != source or any(
        not isinstance(record[key], str) or SHA.fullmatch(record[key]) is None
        for key in ("source_sha256", "export_sha256")
    ):
        raise ValueError("reçu de dérivé absent ou invalide")
    raw = _read(root, source, 60_000)
    actual = _read(root, output)
    row: dict[str, Any] = {"id": ident, "support": support, "state": "MATCH"}
    if _hash(raw) != record["source_sha256"]:
        findings.append(_finding("SOURCE_CHANGED_SINCE_COLLECTION", [ident]))
        row["state"] = "DIVERGENT"
    if _hash(actual) != record["export_sha256"]:
        findings.append(_finding("EXPORT_CHANGED_SINCE_COLLECTION", [ident]))
        row["state"] = "DIVERGENT"
    content = raw.decode("utf-8")
    media: str | None = None
    if support in {"docx", "pdf", "odt", "pptx"}:
        media_path = Path(output).with_suffix(".media.json")
        candidate = root / media_path
        if candidate.exists() or candidate.is_symlink():
            media = _read(root, media_path.as_posix(), 200_000).decode("utf-8")
    try:
        reproduced = export_structured(content, SUPPORTS[support], media_pack=media)
        documents = _documents(content, support)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError):
        findings.append(_finding("SOURCE_OR_RENDER_INVALID", [ident]))
        row["state"] = "DIVERGENT"
        return row, []
    if reproduced != actual:
        findings.append(_finding("EXPORT_NOT_REPRODUCIBLE", [ident]))
        row["state"] = "DIVERGENT"
    row["document_count"] = len(documents)
    return row, documents


def _compare(
    entries: dict[str, list[dict[str, Any]]], findings: list[dict[str, Any]],
) -> None:
    versions: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    refs: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for artifact, documents in entries.items():
        for doc in documents:
            project = doc["identity"]["project"]
            versions[(project, doc["document_id"])].append((artifact, doc))
            for source in doc["sources"]:
                refs[(project, source["path"])].append((artifact, source["sha256"]))
    for members in versions.values():
        if len({ident for ident, _doc in members}) < 2:
            continue
        if len({_hash(canonical_bytes(doc)) for _, doc in members}) > 1:
            findings.append(_finding("DOCUMENT_VERSION_DIVERGENCE", [i for i, _ in members]))
        blocks: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for ident, doc in members:
            for block in doc["blocks"]:
                blocks[block["id"]].append((ident, _hash(canonical_bytes(block))))
        for values in blocks.values():
            if len({digest for _, digest in values}) > 1:
                findings.append(_finding("SHARED_BLOCK_DIVERGENCE", [i for i, _ in values]))
            if len({i for i, _ in values}) < len({i for i, _ in members}):
                findings.append(_finding("BLOCK_MISSING_IN_VERSION", [i for i, _ in members]))
    for values in refs.values():
        if len({digest for _, digest in values}) > 1:
            findings.append(_finding("DECLARED_SOURCE_VERSION_DIVERGENCE", [i for i, _ in values]))


def _current_sources(
    root: Path, entries: dict[str, list[dict[str, Any]]], observations: object,
    findings: list[dict[str, Any]],
) -> int:
    if not isinstance(observations, list) or len(observations) > 24:
        raise ValueError("observations de sources hors limites")
    seen = set()
    for item in observations:
        if not isinstance(item, dict) or set(item) != {"project", "declared_path", "local_path"}:
            raise ValueError("observation de source invalide")
        project = item["project"]
        if not isinstance(project, str) or not 1 <= len(project) <= 100:
            raise ValueError("projet de source invalide")
        declared = _path(item["declared_path"])
        local = _path(item["local_path"])
        if (project, declared) in seen:
            raise ValueError("observation de source dupliquée")
        seen.add((project, declared))
        matches = [
            (ident, source["sha256"])
            for ident, documents in entries.items() for doc in documents
            if doc["identity"]["project"] == project
            for source in doc["sources"] if source["path"] == declared
        ]
        if not matches:
            raise ValueError("observation non reliée à une source déclarée")
        actual = _hash(_read(root, local, 160_000))
        affected = [ident for ident, digest in matches if digest != actual]
        if affected:
            findings.append(_finding("DECLARED_SOURCE_OUTDATED", affected))
    return len(seen)


def inspect(root: Path, manifest: str) -> dict[str, Any]:
    """Inspect an operator-selected project snapshot and explicit current source files."""
    if not root.is_dir() or any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError("racine de revue non liée requise")
    root = root.resolve(strict=True)
    return _inspect_selection(root, _object(_read(root, manifest, 30_000)))


def _inspect_selection(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    if set(spec) != {"schema", "artifacts", "current_sources"} or type(spec["schema"]) is not int:
        raise ValueError("contrat de revue multiformat invalide")
    items = spec["artifacts"]
    if spec["schema"] != 1 or not isinstance(items, list) or not 2 <= len(items) <= MAX_ITEMS:
        raise ValueError("deux à douze livrables requis")
    findings: list[dict[str, Any]] = []
    entries: dict[str, list[dict[str, Any]]] = {}
    rows = []
    selected = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"id", "support", "task", "output"}:
            raise ValueError("sélection de livrable invalide")
        ident = _key(item["id"])
        output = _path(item["output"])
        if ident in entries or output in selected:
            raise ValueError("sélection de livrable dupliquée")
        selected.add(output)
        row, documents = _entry(root, item, findings)
        rows.append(row)
        entries[ident] = documents
    if len({row["support"] for row in rows}) < 2:
        raise ValueError("deux supports distincts requis")
    _compare(entries, findings)
    observed = _current_sources(root, entries, spec["current_sources"], findings)
    return {
        "schema": 1, "classification": "private_local_only",
        "assessment": "DIVERGENCES_FOUND" if findings else "NO_DETECTED_DIVERGENCE",
        "artifacts": rows, "findings": findings[:MAX_REPORT_FINDINGS],
        "finding_count": len(findings), "truncated": len(findings) > MAX_REPORT_FINDINGS,
        "explicit_current_sources_checked": observed,
        "semantic_review": "REQUIRED", "visual_review": "REQUIRED",
        "native_office_recalculation": "NOT_CHECKED", "remote_state": "NOT_CHECKED",
        "publication_approved": False, "remote_write": False,
    }


def managed_review(root: Path, tasks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Derive a closed selection from the approved plan and collector receipts.

    Legacy Markdown-to-Office recipes and unrelated outputs are not V1 documents.
    Never silently sample an oversized multiformat selection.
    """
    if not root.is_dir() or any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError("racine de revue non liée requise")
    root = root.resolve(strict=True)
    items: list[dict[str, Any]] = []
    directory = root / "context/document-sources"
    if any(p.is_symlink() for p in (directory, directory.parent)):
        raise ValueError("reçus documentaires liés")
    if not directory.exists():
        return None
    if not directory.is_dir():
        raise ValueError("répertoire de reçus documentaires invalide")
    for task in sorted(tasks, key=lambda value: value["id"]):
        ident = validate_task_id(task["id"])
        expected = set(task["expected_outputs"])
        path = f"context/document-sources/{ident}.json"
        candidate = root / path
        if not candidate.exists() and not candidate.is_symlink():
            continue
        records = _object(_read(root, path, 160_000))
        for output, record in sorted(records.items()):
            if output not in expected or not isinstance(record, dict):
                raise ValueError("reçu documentaire hors plan")
            source = record.get("source")
            if source not in expected:
                raise ValueError("source documentaire hors plan")
            support = (
                "notion" if output.endswith(".notion.json") else
                next((key for key, ext in SUPPORTS.items()
                      if Path(output).suffix == "." + ext), None)
            )
            if support is None:
                continue
            if support in {"docx", "pdf", "odt"} and source == str(
                Path(output).with_suffix(".md")
            ):
                continue
            if source != _output_source(output, support):
                raise ValueError("source structurée documentaire invalide")
            items.append({
                "id": f"artifact-{len(items) + 1:03d}",
                "support": support, "task": ident, "output": output,
            })
    if len({item["support"] for item in items}) < 2:
        return None
    selection = {"schema": 1, "artifacts": items, "current_sources": []}
    report = _inspect_selection(root, selection)
    # This mapping is private to the independent auditor's snapshot.
    return {"selection": selection, "report": report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Revue multiformat locale en lecture seule")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args(argv)
    try:
        report = inspect(args.root, args.manifest)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("DOCUMENT_COHERENCE=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 1 if report["finding_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
