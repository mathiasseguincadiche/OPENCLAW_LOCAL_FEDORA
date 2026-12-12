from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_coherence import inspect, managed_review
from clawfedora.document_exports import export_structured
from clawfedora.document_support_review import PROFILES, prepare_review

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs/editorial-demo"


def _write(root: Path, path: str, data: bytes) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _add(
    root: Path, ident: str, support: str, content: str, extension: str,
) -> dict[str, Any]:
    output = f"deliverables/{ident}/atlas.{extension}"
    source = f"deliverables/{ident}/atlas.json"
    raw = content.encode()
    derived = export_structured(content, extension)
    _write(root, source, raw)
    _write(root, output, derived)
    receipt = {output: {
        "source": source, "source_sha256": hashlib.sha256(raw).hexdigest(),
        "export_sha256": hashlib.sha256(derived).hexdigest(),
    }}
    _write(root, f"context/document-sources/{ident}.json", json.dumps(receipt).encode())
    return {"id": ident, "support": support, "task": ident, "output": output}


def _manifest(root: Path, artifacts: list[dict[str, Any]], current: list[dict[str, str]]) -> None:
    _write(root, "review.json", json.dumps({
        "schema": 1, "artifacts": artifacts, "current_sources": current,
    }).encode())


def test_coherent_exports_and_native_limits(tmp_path: Path) -> None:
    content = (DEMO / "atlas-document-spec.json").read_text()
    entries = [_add(tmp_path, support, support, content, extension) for support, extension in (
        ("github", "md"), ("docx", "docx"), ("pdf", "pdf"), ("odt", "odt"),
    )]
    _manifest(tmp_path, entries, [])
    report = inspect(tmp_path, "review.json")
    assert report["assessment"] == "NO_DETECTED_DIVERGENCE"
    assert report["finding_count"] == 0
    assert report["semantic_review"] == report["visual_review"] == "REQUIRED"
    assert not report["publication_approved"]


def test_changed_block_and_declared_source_and_modified_export(tmp_path: Path) -> None:
    source = (DEMO / "atlas-document-spec.json").read_text()
    spec = json.loads(source)
    spec["blocks"][1]["text"] = "Un autre contenu privé à ne pas restituer"
    spec["sources"][0]["sha256"] = "b" * 64
    entries = [
        _add(tmp_path, "github", "github", source, "md"),
        _add(tmp_path, "word", "docx", json.dumps(spec), "docx"),
    ]
    _write(tmp_path, "current/adr.md", b"actual current source")
    _manifest(tmp_path, entries, [{
        "project": "Atlas", "declared_path": "docs/adr.md", "local_path": "current/adr.md",
    }])
    _write(tmp_path, entries[0]["output"], b"modified")
    report = inspect(tmp_path, "review.json")
    codes = {row["code"] for row in report["findings"]}
    assert {
        "DOCUMENT_VERSION_DIVERGENCE", "SHARED_BLOCK_DIVERGENCE",
        "DECLARED_SOURCE_VERSION_DIVERGENCE", "DECLARED_SOURCE_OUTDATED",
        "EXPORT_CHANGED_SINCE_COLLECTION", "EXPORT_NOT_REPRODUCIBLE",
    } <= codes
    assert report["explicit_current_sources_checked"] == 1
    assert "autre contenu" not in json.dumps(report)
    assert "current/adr.md" not in json.dumps(report)


def test_deck_and_workbook_are_reproduced_without_assuming_same_document(tmp_path: Path) -> None:
    entries = [
        _add(tmp_path, "slides", "pptx", (DEMO / "atlas-deck.json").read_text(), "pptx"),
        _add(tmp_path, "sheet", "xlsx", (DEMO / "atlas-workbook.json").read_text(), "xlsx"),
    ]
    _manifest(tmp_path, entries, [])
    report = inspect(tmp_path, "review.json")
    assert all(row["state"] == "MATCH" for row in report["artifacts"])


def test_reject_cross_task_receipt_and_symlink(tmp_path: Path) -> None:
    content = (DEMO / "atlas-document-spec.json").read_text()
    entries = [
        _add(tmp_path, "github", "github", content, "md"),
        _add(tmp_path, "word", "docx", content, "docx"),
    ]
    bad = {**entries[0], "task": "word"}
    _manifest(tmp_path, [bad, entries[1]], [])
    with pytest.raises(ValueError):
        inspect(tmp_path, "review.json")
    _manifest(tmp_path, entries, [])
    target = tmp_path / entries[0]["output"]
    target.rename(target.with_suffix(".original"))
    target.symlink_to(target.with_suffix(".original"))
    with pytest.raises(ValueError):
        inspect(tmp_path, "review.json")


def _planned(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"id": item["task"], "expected_outputs": [
            item["output"], str(Path(item["output"]).with_suffix(".json")),
        ]}
        for item in entries
    ]


def test_managed_review_selects_all_structured_outputs(tmp_path: Path) -> None:
    content = (DEMO / "atlas-document-spec.json").read_text()
    entries = [
        _add(tmp_path, "github", "github", content, "md"),
        _add(tmp_path, "word", "docx", content, "docx"),
    ]
    assert managed_review(tmp_path, _planned(entries[:1])) is None
    review = managed_review(tmp_path, _planned(entries))
    assert review is not None
    assert review["report"]["finding_count"] == 0
    assert review["selection"]["current_sources"] == []
    assert len(review["selection"]["artifacts"]) == 2
    assert review == managed_review(tmp_path, _planned(entries[::-1]))
    _write(tmp_path, entries[0]["output"], b"modified")
    changed = managed_review(tmp_path, _planned(entries))
    assert changed is not None and changed["report"]["finding_count"] > 0


def test_managed_review_excludes_legacy_and_refuses_outside_plan(tmp_path: Path) -> None:
    content = (DEMO / "atlas-document-spec.json").read_text()
    entries = [_add(tmp_path, "github", "github", content, "md")]
    legacy = "deliverables/legacy/guide.pdf"
    source = "deliverables/legacy/guide.md"
    _write(tmp_path, "context/document-sources/legacy.json", json.dumps({
        legacy: {"source": source, "source_sha256": "a" * 64, "export_sha256": "b" * 64},
    }).encode())
    tasks = [*_planned(entries), {"id": "legacy", "expected_outputs": [legacy, source]}]
    assert managed_review(tmp_path, tasks) is None
    tasks[-1]["expected_outputs"] = [legacy]
    with pytest.raises(ValueError, match="hors plan"):
        managed_review(tmp_path, tasks)


def test_support_review_reuses_real_coherence_without_native_claim(tmp_path: Path) -> None:
    content = (DEMO / "atlas-document-spec.json").read_text()
    entries = [
        _add(tmp_path, "github", "github", content, "md"),
        _add(tmp_path, "word", "docx", content, "docx"),
        _add(tmp_path, "sheet", "xlsx", (DEMO / "atlas-workbook.json").read_text(), "xlsx"),
    ]
    _manifest(tmp_path, entries, [])
    report = prepare_review(tmp_path, "review.json")
    assert set(report["coverage"]) == set(PROFILES)
    assert len(PROFILES) == 7
    assert report["coverage"]["notion"] == "NOT_SELECTED"
    assert report["coverage"]["xlsx"] == "SELECTED"
    assert report["coherence_assessment"] == "NO_DETECTED_DIVERGENCE"
    assert report["native_review"] == "NOT_RUN" and report["editorial_score"] is None
    assert all(
        question["verdict"] == "NOT_EVALUATED"
        for row in report["artifacts"] for question in row["questions"]
    )
    assert not report["publication_approved"]
    assert "deliverables/" not in json.dumps(report)
    _write(tmp_path, entries[0]["output"], b"modified")
    changed = prepare_review(tmp_path, "review.json")
    assert changed["coherence_finding_count"] > 0
    assert changed["coherence_sha256"] != report["coherence_sha256"]
    assert changed["artifacts"][0]["coherence_state"] == "DIVERGENT"
