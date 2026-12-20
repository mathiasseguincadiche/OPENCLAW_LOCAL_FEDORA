from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from clawfedora import knowledge
from clawfedora.knowledge import build_index, note_indexed, search, store_note
from clawfedora.project_common import read_json, sha256_file
from clawfedora.project_intake import create_project
from clawfedora.research_plan import canonical_source_url

ROOT = Path(__file__).resolve().parents[1]
DATED_SOURCE = {
    "url": "https://example.org",
    "accessed_at": "2024-01-01T00:00:00+00:00",
}


def _plan(
    *identifiers: str,
    max_receipts: int = 4,
    required_independent_sources: int | None = None,
    contradiction_review: bool | None = None,
    max_calls: int | None = None,
) -> dict[str, Any]:
    plan = {
        "question": "QUESTION_PRIVEE_DU_PLAN",
        "subquestions": [
            {"id": identifier, "question": f"Question {identifier}"}
            for identifier in identifiers
        ],
        "max_receipts": max_receipts,
    }
    if required_independent_sources is not None:
        plan["required_independent_sources"] = required_independent_sources
    if contradiction_review is not None:
        plan["contradiction_review"] = contradiction_review
    if max_calls is not None:
        plan["max_calls"] = max_calls
    return plan


def _receipt(
    passage: str,
    identifier: str | None = None,
    *,
    url: str = "https://example.org/source",
) -> dict[str, str]:
    source = {
        **DATED_SOURCE,
        "url": url,
        "passage": passage,
        "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
    }
    if identifier is not None:
        source["subquestion_id"] = identifier
    return source


def _assessed_receipt(
    passage: str,
    identifier: str,
    group: str,
    *,
    kind: str = "primary",
    url: str = "https://example.org/source",
) -> dict[str, str]:
    return {
        **_receipt(passage, identifier, url=url),
        "source_kind": kind,
        "independence_id": group,
    }


def _claimed_receipt(
    passage: str,
    group: str,
    stance: str,
    *,
    claim_id: str = "validate-deployment",
    identifier: str = "q1",
    kind: str = "primary",
    url: str = "https://example.org/source",
) -> dict[str, str]:
    return {
        **_assessed_receipt(passage, identifier, group, kind=kind, url=url),
        "claim_id": claim_id,
        "claim_stance": stance,
    }


def _research_call(
    call_id: str,
    *,
    kind: str = "query",
    identifier: str = "q1",
    outcome: str = "DECLARED_SUCCEEDED",
) -> dict[str, str]:
    return {
        "call_id": call_id,
        "kind": kind,
        "subquestion_id": identifier,
        "outcome": outcome,
    }


@pytest.fixture
def project(tmp_path: Path) -> Path:
    source = tmp_path / "configuration.md"
    source.write_text("# Configuration\nIntel Arc B580 avec Vulkan.\nMémoire DDR5.\n" * 100)
    return create_project(
        ROOT, tmp_path / "runtime", "knowledge-test", "Documents", intake_items=[source]
    )


def test_search_is_bounded_cited_and_incremental(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = build_index(ROOT, project)
    hits = search(ROOT, project, 'Vulkan OR " ; DROP TABLE chunks; --')
    assert first["changed"] == 1 and hits
    assert len(hits) <= 4 and sum(len(hit["text"]) for hit in hits) <= 4000
    assert hits[0]["path"] == "intake/configuration.md" and hits[0]["page"] == 1
    for hit in hits:
        assert hit["source_sha256"] == sha256_file(project / hit["path"])
        assert hit["representation_sha256"] == sha256_file(project / hit["representation_path"])
    monkeypatch.setattr(
        knowledge, "_extract", lambda *_args: pytest.fail("unchanged source extracted twice")
    )
    assert build_index(ROOT, project)["changed"] == 0
    assert search(ROOT, project, "B580")


def test_decisions_and_dated_research_keep_provenance(project: Path) -> None:
    decision = store_note(
        ROOT, project, "Décision retenue", "Une seule inférence pour préserver les jeux."
    )
    research = store_note(
        ROOT,
        project,
        "Recherche ancienne",
        "La recherche périmée doit être actualisée.",
        kind="research",
        sources=[{"url": "https://example.org/source", "accessed_at": "2020-01-01T12:00:00+00:00"}],
    )
    build_index(ROOT, project)
    assert read_json(decision)["origin"] == "human"
    assert read_json(research)["origin"] == "untrusted"
    assert "research_coverage" not in read_json(research)
    hit = search(ROOT, project, "périmée")[0]
    assert hit["stale"] is True
    assert hit["sources"][0]["url"].startswith("https://")
    assert "research_coverage" not in hit
    decision.unlink()
    build_index(ROOT, project)
    assert not search(ROOT, project, "inférence")


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [{"url": "file:///etc/passwd", "accessed_at": "2020-01-01T00:00:00+00:00"}],
        [{"url": "https://example.org", "accessed_at": "2020-01-01"}],
    ],
)
def test_research_requires_real_dated_url_metadata(
    project: Path, sources: list[dict[str, str]]
) -> None:
    with pytest.raises(ValueError):
        store_note(ROOT, project, "Recherche", "texte", kind="research", sources=sources)


def test_research_citation_hash_dedupes_and_limits_search_metadata(project: Path) -> None:
    passage = "La documentation officielle distingue validate de apply."
    other_passage = "Une seconde section documente le plan d'exécution."
    source = {
        "url": "https://example.org/terraform#validate",
        "accessed_at": "2024-01-01T00:00:00+00:00",
        "version": "1.0",
        "section": "validate",
        "passage": passage,
        "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
    }
    other = {
        "url": "https://example.org/terraform#validate",
        "accessed_at": "2024-01-01T00:00:00+00:00",
        "passage": other_passage,
        "passage_sha256": hashlib.sha256(other_passage.encode("utf-8")).hexdigest(),
    }
    note = store_note(
        ROOT,
        project,
        "Recherche citation",
        "Documentation officielle et citation vérifiable.",
        kind="research",
        sources=[
            source,
            dict(source, accessed_at="2020-01-01T00:00:00+00:00"),
            other,
        ],
    )

    stored = read_json(note)
    assert stored["web_fetch_verification"] == "NOT_RUN"
    assert stored["expires_at"] == "2020-01-02T00:00:00+00:00"
    assert len(stored["sources"]) == 2
    assert stored["sources"][0]["passage"] == passage
    assert stored["sources"][0]["citation_status"] == "HASH_MATCHED_NOT_FETCH_VERIFIED"

    build_index(ROOT, project)
    hits = search(ROOT, project, "citation")
    assert hits
    metadata = hits[0]["sources"]
    assert len(metadata) == 2
    assert all("passage" not in item for item in metadata)
    assert metadata[0]["passage_sha256"] == source["passage_sha256"]
    assert metadata[0]["citation_status"] == "HASH_MATCHED_NOT_FETCH_VERIFIED"


def test_legacy_research_note_is_marked_not_verified(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche ancienne",
        "Une ancienne citation sans reçu.",
        kind="research",
        sources=[{"url": "https://example.org/old", "accessed_at": "2020-01-01T00:00:00+00:00"}],
    )
    payload = read_json(note)
    del payload["sources"][0]["citation_status"]
    del payload["web_fetch_verification"]
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "ancienne")[0]
    assert hit["sources"][0]["citation_status"] == "NOT_VERIFIED"


@pytest.mark.parametrize("null_receipt", [False, True])
def test_tampered_citation_is_invalid_at_read(
    project: Path, null_receipt: bool
) -> None:
    passage = "Le passage original est exact."
    note = store_note(
        ROOT,
        project,
        "Recherche altérée",
        "Une citation à revérifier.",
        kind="research",
        sources=[{
            "url": "https://example.org/source",
            "accessed_at": "2024-01-01T00:00:00+00:00",
            "passage": passage,
            "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
        }],
    )
    payload = read_json(note)
    if null_receipt:
        payload["sources"][0]["passage"] = None
        payload["sources"][0]["passage_sha256"] = None
    else:
        payload["sources"][0]["passage"] = "Le passage a été modifié."
    payload["sources"][0]["citation_status"] = "HASH_MATCHED_NOT_FETCH_VERIFIED"
    payload["sources"][0]["fetch_verified"] = True
    payload["web_fetch_verification"] = "FETCH_VERIFIED"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "revérifier")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "fetch_verified" not in hit["sources"][0]
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        raw = db.execute(
            "SELECT metadata FROM chunks WHERE path LIKE '%notes%' LIMIT 1"
        ).fetchone()[0]
    assert json.loads(raw)["web_fetch_verification"] == "NOT_RUN"


def test_non_utf8_citation_is_invalid_without_blocking_index(project: Path) -> None:
    passage = "Le passage initial est encodable."
    note = store_note(
        ROOT,
        project,
        "Recherche Unicode invalide",
        "Une citation avec un surrogate.",
        kind="research",
        sources=[{
            "url": "https://example.org/source",
            "accessed_at": "2024-01-01T00:00:00+00:00",
            "passage": passage,
            "passage_sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest(),
        }],
    )
    payload = read_json(note)
    payload["sources"][0]["passage"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "surrogate")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert search(ROOT, project, "Vulkan")


def test_non_utf8_citation_receipt_is_refused(project: Path) -> None:
    with pytest.raises(ValueError, match="UTF-8"):
        store_note(
            ROOT,
            project,
            "Recherche Unicode invalide",
            "Texte",
            kind="research",
            sources=[{
                **DATED_SOURCE,
                "passage": "\ud800",
                "passage_sha256": "0" * 64,
            }],
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_malformed_source_container_is_invalid_and_sanitized(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche malformée",
        "Une citation au conteneur invalide.",
        kind="research",
        sources=[{
            "url": "https://example.org/source",
            "accessed_at": "2024-01-01T00:00:00+00:00",
        }],
    )
    payload = read_json(note)
    payload["sources"] = {"passage": "passage-secret-injecte"}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "conteneur")[0]
    assert hit["sources"] == [{"citation_status": "INVALID"}]
    assert "passage-secret-injecte" not in json.dumps(hit)


@pytest.mark.parametrize(
    "source",
    [
        {**DATED_SOURCE, "passage": "texte"},
        {**DATED_SOURCE, "passage_sha256": "0" * 64},
        {**DATED_SOURCE, "passage": None, "passage_sha256": None},
        {**DATED_SOURCE, "passage": "texte", "passage_sha256": "0" * 64},
        {
            **DATED_SOURCE,
            "passage": "",
            "passage_sha256": hashlib.sha256(b"").hexdigest(),
        },
        {**DATED_SOURCE, "passage": "texte", "passage_sha256": "ABC"},
        {
            **DATED_SOURCE,
            "passage": "x" * 4001,
            "passage_sha256": hashlib.sha256(b"x" * 4001).hexdigest(),
        },
        {**DATED_SOURCE, "citation_status": "HASH_MATCHED_NOT_FETCH_VERIFIED"},
    ],
)
def test_invalid_citation_receipts_are_refused(project: Path, source: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        store_note(ROOT, project, "Recherche", "texte", kind="research", sources=[source])
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize("sources", [{}, "", False, 0])
def test_decision_rejects_falsy_non_list_sources(
    project: Path, sources: object
) -> None:
    with pytest.raises(ValueError):
        store_note(ROOT, project, "Décision", "Texte", sources=sources)
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_research_plan_coverage_links_and_index_sanitization(project: Path) -> None:
    plan = _plan("q1", "q2", max_receipts=2)
    note = store_note(
        ROOT,
        project,
        "Recherche planifiée",
        "texteindexable plan",
        kind="research",
        sources=[
            _receipt("PASSAGE_PRIVE_PARTAGE", "q1"),
            _receipt("PASSAGE_PRIVE_PARTAGE", "q2"),
        ],
        research_plan=plan,
    )

    stored = read_json(note)
    assert stored["research_plan"]["question"] == "QUESTION_PRIVEE_DU_PLAN"
    assert len(stored["sources"]) == 2
    coverage = stored["research_coverage"]
    assert coverage["status"] == "RECEIPTS_COVERED"
    assert coverage["covered_subquestion_ids"] == ["q1", "q2"]
    assert coverage["receipts_used"] == 2
    assert coverage["web_fetch_verification"] == "NOT_RUN"

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"] == coverage
    assert [source["subquestion_id"] for source in hit["sources"]] == ["q1", "q2"]
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        rows = db.execute("SELECT text, metadata FROM chunks").fetchall()
    assert rows
    assert all(
        "QUESTION_PRIVEE_DU_PLAN" not in text + metadata
        and "PASSAGE_PRIVE_PARTAGE" not in text + metadata
        for text, metadata in rows
    )


@pytest.mark.parametrize(
    ("budget", "expected"),
    [(2, "BUDGET_EXHAUSTED"), (3, "INCOMPLETE")],
)
def test_research_plan_reports_missing_and_unverified_coverage(
    project: Path,
    budget: int,
    expected: str,
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche incomplète",
        "Texte",
        kind="research",
        sources=[
            {
                **DATED_SOURCE,
                "url": "https://example.org/legacy",
                "subquestion_id": "q1",
            },
            _receipt("Preuve q2", "q2"),
        ],
        research_plan=_plan("q1", "q2", "q3", max_receipts=budget),
    )

    coverage = read_json(note)["research_coverage"]
    assert coverage["status"] == expected
    assert coverage["covered_subquestion_ids"] == ["q2"]
    assert coverage["unverified_subquestion_ids"] == ["q1"]
    assert coverage["missing_subquestion_ids"] == ["q3"]
    assert coverage["receipts_used"] == 2


def test_research_plan_refuses_budget_overflow(project: Path) -> None:
    with pytest.raises(ValueError, match="budget"):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[_receipt("Preuve q1", "q1"), _receipt("Preuve q2", "q2")],
            research_plan=_plan("q1", "q2", max_receipts=1),
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize(
    ("plan", "source"),
    [
        (None, _receipt("Preuve", "q1")),
        (_plan("q1"), _receipt("Preuve")),
        (_plan("q1"), _receipt("Preuve", "inconnue")),
    ],
)
def test_research_plan_refuses_invalid_source_links(
    project: Path,
    plan: dict[str, Any] | None,
    source: dict[str, str],
) -> None:
    with pytest.raises(ValueError):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[source],
            research_plan=plan,
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize(
    "plan",
    [
        {},
        _plan(),
        _plan("q1", "q1"),
        _plan("q1", "q2", "q3", "q4", "q5"),
        _plan("identifiant invalide"),
        {**_plan("q1"), "max_receipts": True},
        {**_plan("q1"), "max_receipts": 0},
        {**_plan("q1"), "max_receipts": 5},
        {**_plan("q1"), "unknown": True},
        {**_plan("q1"), "question": "\ud800"},
    ],
)
def test_invalid_research_plans_are_refused(
    project: Path,
    plan: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[_receipt("Preuve", "q1")],
            research_plan=plan,
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_decision_refuses_research_plan(project: Path) -> None:
    with pytest.raises(ValueError, match="réservé"):
        store_note(
            ROOT,
            project,
            "Décision",
            "Texte",
            research_plan=_plan("q1"),
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_research_coverage_is_recomputed_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche à revérifier",
        "texteindexable coverage",
        kind="research",
        sources=[_receipt("Preuve initiale", "q1")],
        research_plan=_plan("q1", "q2", max_receipts=2),
    )
    payload = read_json(note)
    assert payload["research_coverage"]["status"] == "INCOMPLETE"
    payload["research_coverage"]["status"] = "RECEIPTS_COVERED"
    payload["research_coverage"]["missing_subquestion_ids"] = []
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INCOMPLETE"
    assert hit["research_coverage"]["missing_subquestion_ids"] == ["q2"]

    payload["sources"][0]["passage"] = "\ud800"
    payload["research_coverage"]["status"] = "RECEIPTS_COVERED"
    note.write_text(json.dumps(payload), encoding="utf-8")
    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_coverage"]["web_fetch_verification"] == "NOT_RUN"


def test_research_coverage_refuses_overflow_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche avec budget altéré",
        "texteindexable budget",
        kind="research",
        sources=[_receipt("Preuve initiale", "q1")],
        research_plan=_plan("q1", max_receipts=1),
    )
    payload = read_json(note)
    payload["sources"].append(_receipt("Reçu ajouté", "q1", url="https://example.org/other"))
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"] == {
        "status": "INVALID",
        "web_fetch_verification": "NOT_RUN",
    }


def test_orphan_subquestion_link_is_invalid_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche sans plan",
        "texteindexable orphelin",
        kind="research",
        sources=[_receipt("Preuve initiale")],
    )
    payload = read_json(note)
    payload["sources"][0]["subquestion_id"] = "q1"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "subquestion_id" not in hit["sources"][0]
    assert "research_coverage" not in hit


def test_invalid_subquestion_id_is_not_copied_to_search_metadata(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche avec lien altéré",
        "texteindexable lien",
        kind="research",
        sources=[_receipt("Preuve initiale", "q1")],
        research_plan=_plan("q1", max_receipts=1),
    )
    payload = read_json(note)
    payload["sources"][0]["subquestion_id"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "subquestion_id" not in hit["sources"][0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert json.dumps(hit, ensure_ascii=False)


def test_declared_primary_independence_satisfied_and_sanitized(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche indépendante",
        "texteindexable independence",
        kind="research",
        sources=[
            _assessed_receipt("PASSAGE_PRIVE_ZETA", "q1", "zeta", url="https://z.example"),
            _assessed_receipt("PASSAGE_PRIVE_ALPHA", "q1", "alpha", url="https://a.example"),
        ],
        research_plan=_plan("q1", max_receipts=2, required_independent_sources=2),
    )

    stored = read_json(note)
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    independence = stored["research_independence"]
    assert independence["status"] == "DECLARED_SATISFIED"
    assert independence["required_independent_sources"] == 2
    assert independence["subquestions"] == [{
        "subquestion_id": "q1",
        "declared_primary_independent_ids": ["alpha", "zeta"],
        "satisfied": True,
    }]
    assert independence["web_fetch_verification"] == "NOT_RUN"

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_independence"] == independence
    assert [source["independence_id"] for source in hit["sources"]] == ["zeta", "alpha"]
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        rows = db.execute("SELECT text, metadata FROM chunks").fetchall()
    assert all(
        "QUESTION_PRIVEE_DU_PLAN" not in text + metadata
        and "PASSAGE_PRIVE_" not in text + metadata
        for text, metadata in rows
    )


@pytest.mark.parametrize(
    ("kind", "groups", "expected_ids"),
    [
        ("primary", ["docs", "docs"], ["docs"]),
        ("secondary", ["docs", "vendor"], []),
    ],
)
def test_declared_independence_counts_distinct_primary_groups(
    project: Path,
    kind: str,
    groups: list[str],
    expected_ids: list[str],
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche groupes",
        "Texte",
        kind="research",
        sources=[
            _assessed_receipt(
                f"Preuve {index}",
                "q1",
                group,
                kind=kind,
                url=f"https://example.org/{index}",
            )
            for index, group in enumerate(groups)
        ],
        research_plan=_plan("q1", max_receipts=2, required_independent_sources=2),
    )

    independence = read_json(note)["research_independence"]
    assert independence["status"] == "DECLARED_INSUFFICIENT"
    assert independence["subquestions"][0]["declared_primary_independent_ids"] == expected_ids
    assert independence["subquestions"][0]["satisfied"] is False


def test_unverified_primary_does_not_count_for_independence(project: Path) -> None:
    unverified = _assessed_receipt("Preuve non vérifiée", "q1", "legacy")
    del unverified["passage"]
    del unverified["passage_sha256"]
    note = store_note(
        ROOT,
        project,
        "Recherche non vérifiée",
        "Texte",
        kind="research",
        sources=[
            unverified,
            _assessed_receipt("Preuve vérifiée", "q1", "docs", url="https://example.org/docs"),
        ],
        research_plan=_plan("q1", max_receipts=2, required_independent_sources=2),
    )

    stored = read_json(note)
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    independence = stored["research_independence"]
    assert independence["status"] == "DECLARED_INSUFFICIENT"
    assert independence["subquestions"][0]["declared_primary_independent_ids"] == ["docs"]


@pytest.mark.parametrize(
    "second",
    [
        _assessed_receipt("Autre groupe", "q1", "vendor"),
        _assessed_receipt("Autre type", "q1", "docs", kind="secondary"),
        _assessed_receipt(
            "Autre fragment",
            "q1",
            "vendor",
            url="https://example.org/source#autre",
        ),
    ],
)
def test_independence_rejects_conflicting_url_declarations(
    project: Path,
    second: dict[str, str],
) -> None:
    first = _assessed_receipt("Preuve initiale", "q1", "docs")
    with pytest.raises(ValueError, match="divergentes"):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[first, second],
            research_plan=_plan("q1", max_receipts=2, required_independent_sources=2),
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize(
    ("plan", "source"),
    [
        (_plan("q1"), _assessed_receipt("Preuve", "q1", "docs")),
        (_plan("q1", required_independent_sources=2), _receipt("Preuve", "q1")),
        (
            _plan("q1", required_independent_sources=2),
            _assessed_receipt("Preuve", "q1", "docs", kind="invalid"),
        ),
        (_plan("q1", max_receipts=2, required_independent_sources=3), _receipt("Preuve", "q1")),
        (_plan("q1", required_independent_sources=True), _receipt("Preuve", "q1")),
    ],
)
def test_independence_declarations_are_validated(
    project: Path,
    plan: dict[str, Any],
    source: dict[str, str],
) -> None:
    with pytest.raises(ValueError):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[source],
            research_plan=plan,
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_independence_is_recomputed_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche indépendance altérée",
        "texteindexable independence",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=2, required_independent_sources=2),
    )
    payload = read_json(note)
    assert payload["research_independence"]["status"] == "DECLARED_INSUFFICIENT"
    payload["research_independence"]["status"] = "DECLARED_SATISFIED"
    payload["research_independence"]["subquestions"][0]["satisfied"] = True
    payload["research_independence"]["subquestions"][0]["declared_primary_independent_ids"] = ["fake"]
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_independence"]["status"] == "DECLARED_INSUFFICIENT"
    assert hit["research_independence"]["subquestions"][0][
        "declared_primary_independent_ids"
    ] == ["docs"]

    payload["sources"].append(
        _assessed_receipt("Conflit", "q1", "vendor")
    )
    note.write_text(json.dumps(payload), encoding="utf-8")
    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_independence"]["status"] == "INVALID"


def test_independence_refuses_budget_overflow_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche indépendance hors budget",
        "texteindexable independence budget",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=1, required_independent_sources=1),
    )
    payload = read_json(note)
    payload["sources"].append(
        _assessed_receipt("Reçu ajouté", "q1", "vendor", url="https://example.org/other")
    )
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_independence"] == {
        "status": "INVALID",
        "web_fetch_verification": "NOT_RUN",
    }


def test_invalid_receipt_invalidates_independence(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche reçu invalide",
        "texteindexable reçu",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=1, required_independent_sources=1),
    )
    payload = read_json(note)
    payload["sources"][0]["passage"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_independence"]["status"] == "INVALID"


def test_invalid_independence_id_is_not_copied_to_search_metadata(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche groupe altéré",
        "texteindexable groupe",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=1, required_independent_sources=1),
    )
    payload = read_json(note)
    payload["sources"][0]["independence_id"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "independence_id" not in hit["sources"][0]
    assert hit["research_independence"]["status"] == "INVALID"
    assert json.dumps(hit, ensure_ascii=False)


def test_independence_fields_without_threshold_are_invalid_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche sans seuil",
        "texteindexable seuil",
        kind="research",
        sources=[_receipt("Preuve initiale", "q1")],
        research_plan=_plan("q1", max_receipts=1),
    )
    payload = read_json(note)
    payload["sources"][0]["source_kind"] = "primary"
    payload["sources"][0]["independence_id"] = "docs"
    payload["research_independence"] = {"status": "DECLARED_SATISFIED"}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "source_kind" not in hit["sources"][0]
    assert "independence_id" not in hit["sources"][0]
    assert "research_independence" not in hit


def test_declared_contradiction_is_recomputed_and_sanitized(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche contradictoire",
        "texteindexable contradiction",
        kind="research",
        sources=[
            _claimed_receipt("PASSAGE_PRIVE_SUPPORT", "docs", "supports"),
            _claimed_receipt(
                "PASSAGE_PRIVE_CONTRAST",
                "vendor",
                "contradicts",
                url="https://vendor.example/source",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )

    stored = read_json(note)
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert stored["research_independence"]["status"] == "DECLARED_SATISFIED"
    contradictions = stored["research_contradictions"]
    assert contradictions == {
        "status": "DECLARED_CONTRADICTION_PRESENT",
        "subquestions": [{
            "subquestion_id": "q1",
            "claims": [{
                "claim_id": "validate-deployment",
                "status": "DECLARED_CONTESTED",
                "supporting_independent_ids": ["docs"],
                "contradicting_independent_ids": ["vendor"],
            }],
        }],
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_contradictions"] == contradictions
    assert [source["claim_stance"] for source in hit["sources"]] == [
        "supports",
        "contradicts",
    ]
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        rows = db.execute("SELECT text, metadata FROM chunks").fetchall()
    assert all(
        "PASSAGE_PRIVE_" not in text + metadata
        for text, metadata in rows
    )


@pytest.mark.parametrize(
    ("group", "stance", "kind", "verified", "supporting", "contradicting"),
    [
        ("vendor", "supports", "primary", True, ["docs", "vendor"], []),
        ("docs", "supports", "primary", True, ["docs"], []),
        ("vendor", "contradicts", "secondary", True, ["docs"], []),
        ("vendor", "contradicts", "primary", False, ["docs"], []),
    ],
)
def test_contradiction_counts_only_distinct_verified_primary_groups(
    project: Path,
    group: str,
    stance: str,
    kind: str,
    verified: bool,
    supporting: list[str],
    contradicting: list[str],
) -> None:
    second = _claimed_receipt(
        "Seconde preuve",
        group,
        stance,
        kind=kind,
        url="https://example.org/other",
    )
    if not verified:
        del second["passage"]
        del second["passage_sha256"]
    note = store_note(
        ROOT,
        project,
        "Recherche unilatérale",
        "Texte",
        kind="research",
        sources=[_claimed_receipt("Preuve initiale", "docs", "supports"), second],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )

    report = read_json(note)["research_contradictions"]
    assert report["status"] == "DECLARED_CONTRADICTION_NOT_ESTABLISHED"
    claim = report["subquestions"][0]["claims"][0]
    assert claim["status"] == "DECLARED_ONE_SIDED"
    assert claim["supporting_independent_ids"] == supporting
    assert claim["contradicting_independent_ids"] == contradicting


def test_unverified_claim_is_reported_without_counting(project: Path) -> None:
    source = _claimed_receipt("Preuve non vérifiée", "docs", "supports")
    del source["passage"]
    del source["passage_sha256"]
    note = store_note(
        ROOT,
        project,
        "Recherche claim non vérifié",
        "Texte",
        kind="research",
        sources=[source],
        research_plan=_plan(
            "q1",
            max_receipts=1,
            required_independent_sources=1,
            contradiction_review=True,
        ),
    )

    report = read_json(note)["research_contradictions"]
    assert report["status"] == "DECLARED_CONTRADICTION_NOT_ESTABLISHED"
    assert report["subquestions"][0]["claims"] == [{
        "claim_id": "validate-deployment",
        "status": "DECLARED_UNVERIFIED",
        "supporting_independent_ids": [],
        "contradicting_independent_ids": [],
    }]


@pytest.mark.parametrize(
    "second",
    [
        _claimed_receipt(
            "Autre groupe",
            "docs",
            "contradicts",
            url="https://example.org/other",
        ),
        _claimed_receipt(
            "Autre fragment",
            "docs",
            "contradicts",
            url="https://example.org/source#autre",
        ),
    ],
)
def test_contradiction_rejects_group_and_url_conflicts(
    project: Path,
    second: dict[str, str],
) -> None:
    with pytest.raises(ValueError, match="divergentes"):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[_claimed_receipt("Preuve initiale", "docs", "supports"), second],
            research_plan=_plan(
                "q1",
                max_receipts=2,
                required_independent_sources=2,
                contradiction_review=True,
            ),
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_contradiction_rejects_claim_shared_across_subquestions(project: Path) -> None:
    with pytest.raises(ValueError, match="sous-questions divergentes"):
        store_note(
            ROOT,
            project,
            "Recherche claim partagé",
            "Texte",
            kind="research",
            sources=[
                _claimed_receipt(
                    "Position A",
                    "docs",
                    "supports",
                    claim_id="claim-partage",
                    identifier="q1",
                    url="https://example.org/a",
                ),
                _claimed_receipt(
                    "Position B",
                    "vendor",
                    "contradicts",
                    claim_id="claim-partage",
                    identifier="q2",
                    url="https://example.org/b",
                ),
            ],
            research_plan=_plan(
                "q1",
                "q2",
                max_receipts=2,
                required_independent_sources=1,
                contradiction_review=True,
            ),
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_contradiction_invalidates_claim_shared_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche claim partagé à la lecture",
        "texteindexable claimpartage",
        kind="research",
        sources=[
            _claimed_receipt(
                "Position A",
                "docs",
                "supports",
                claim_id="claim-a",
                identifier="q1",
                url="https://example.org/a",
            ),
            _claimed_receipt(
                "Position B",
                "vendor",
                "supports",
                claim_id="claim-b",
                identifier="q2",
                url="https://example.org/b",
            ),
        ],
        research_plan=_plan(
            "q1",
            "q2",
            max_receipts=2,
            required_independent_sources=1,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"][1]["claim_id"] = "claim-a"
    payload["sources"][1]["claim_stance"] = "contradicts"
    payload["research_contradictions"]["status"] = "DECLARED_CONTRADICTION_PRESENT"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert hit["research_independence"]["status"] == "DECLARED_SATISFIED"
    assert hit["research_contradictions"] == {
        "status": "INVALID",
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }


@pytest.mark.parametrize(
    ("plan", "source"),
    [
        (
            _plan("q1", max_receipts=1, required_independent_sources=1),
            _claimed_receipt("Preuve", "docs", "supports"),
        ),
        (
            _plan("q1", max_receipts=1, contradiction_review=True),
            _claimed_receipt("Preuve", "docs", "supports"),
        ),
        (
            _plan(
                "q1",
                max_receipts=1,
                required_independent_sources=1,
                contradiction_review=False,
            ),
            _claimed_receipt("Preuve", "docs", "supports"),
        ),
        (
            _plan(
                "q1",
                max_receipts=1,
                required_independent_sources=1,
                contradiction_review=True,
            ),
            _assessed_receipt("Preuve", "q1", "docs"),
        ),
        (
            _plan(
                "q1",
                max_receipts=1,
                required_independent_sources=1,
                contradiction_review=True,
            ),
            _claimed_receipt("Preuve", "docs", "neutral"),
        ),
        (
            _plan(
                "q1",
                max_receipts=1,
                required_independent_sources=1,
                contradiction_review=True,
            ),
            _claimed_receipt("Preuve", "docs", "supports", claim_id="bad id"),
        ),
    ],
)
def test_contradiction_declarations_are_validated(
    project: Path,
    plan: dict[str, Any],
    source: dict[str, str],
) -> None:
    with pytest.raises(ValueError):
        store_note(
            ROOT,
            project,
            "Recherche",
            "Texte",
            kind="research",
            sources=[source],
            research_plan=plan,
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_contradictions_are_recomputed_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche contradictions altérées",
        "texteindexable contradictions",
        kind="research",
        sources=[
            _claimed_receipt("Preuve initiale", "docs", "supports"),
            _claimed_receipt(
                "Seconde preuve",
                "vendor",
                "supports",
                url="https://example.org/other",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["research_contradictions"]["status"] = "DECLARED_CONTRADICTION_PRESENT"
    payload["research_contradictions"]["subquestions"][0]["claims"][0] = {
        "claim_id": "validate-deployment",
        "status": "DECLARED_CONTESTED",
        "supporting_independent_ids": ["fake"],
        "contradicting_independent_ids": ["fake"],
    }
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    report = hit["research_contradictions"]
    assert report["status"] == "DECLARED_CONTRADICTION_NOT_ESTABLISHED"
    claim = report["subquestions"][0]["claims"][0]
    assert claim["status"] == "DECLARED_ONE_SIDED"
    assert claim["supporting_independent_ids"] == ["docs", "vendor"]
    assert claim["contradicting_independent_ids"] == []

    payload["sources"][1]["claim_stance"] = "contradicts"
    note.write_text(json.dumps(payload), encoding="utf-8")
    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    report = hit["research_contradictions"]
    assert report["status"] == "DECLARED_CONTRADICTION_PRESENT"
    claim = report["subquestions"][0]["claims"][0]
    assert claim["status"] == "DECLARED_CONTESTED"
    assert claim["supporting_independent_ids"] == ["docs"]
    assert claim["contradicting_independent_ids"] == ["vendor"]


def test_contradiction_budget_overflow_invalidates_all_reports_at_read(
    project: Path,
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche contradictions hors budget",
        "texteindexable contradiction budget",
        kind="research",
        sources=[
            _claimed_receipt("Preuve initiale", "docs", "supports"),
            _claimed_receipt(
                "Seconde preuve",
                "vendor",
                "contradicts",
                url="https://example.org/other",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"].append(
        _claimed_receipt(
            "Reçu ajouté",
            "mirror",
            "supports",
            url="https://example.org/third",
        )
    )
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_independence"]["status"] == "INVALID"
    assert hit["research_contradictions"] == {
        "status": "INVALID",
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }


def test_invalid_claim_id_is_not_copied_to_search_metadata(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche claim altéré",
        "texteindexable claim",
        kind="research",
        sources=[_claimed_receipt("Preuve initiale", "docs", "supports")],
        research_plan=_plan(
            "q1",
            max_receipts=1,
            required_independent_sources=1,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"][0]["claim_id"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "claim_id" not in hit["sources"][0]
    assert "claim_stance" not in hit["sources"][0]
    assert hit["research_contradictions"]["status"] == "INVALID"
    assert json.dumps(hit, ensure_ascii=False)


def test_contradiction_fields_without_review_are_invalid_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche sans revue",
        "texteindexable revue",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=1, required_independent_sources=1),
    )
    payload = read_json(note)
    payload["sources"][0]["claim_id"] = "validate-deployment"
    payload["sources"][0]["claim_stance"] = "supports"
    payload["research_contradictions"] = {"status": "DECLARED_CONTRADICTION_PRESENT"}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["sources"][0]["citation_status"] == "INVALID"
    assert "claim_id" not in hit["sources"][0]
    assert "claim_stance" not in hit["sources"][0]
    assert "research_contradictions" not in hit


def test_invalid_receipt_invalidates_contradictions(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche reçu contradictoire invalide",
        "texteindexable reçu contradiction",
        kind="research",
        sources=[
            _claimed_receipt("Preuve initiale", "docs", "supports"),
            _claimed_receipt(
                "Seconde preuve",
                "vendor",
                "contradicts",
                url="https://example.org/other",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"][0]["passage"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_independence"]["status"] == "INVALID"
    assert hit["research_contradictions"]["status"] == "INVALID"


def test_call_budget_counts_declared_calls_and_is_sanitized(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche avec journal",
        "texteindexable calls",
        kind="research",
        sources=[_receipt("PASSAGE_PRIVE_CALL", "q1")],
        research_plan=_plan("q1", max_receipts=1, max_calls=2),
        research_calls=[
            _research_call("query-private-1"),
            _research_call(
                "fetch-private-1",
                kind="fetch",
                outcome="DECLARED_FAILED",
            ),
        ],
    )

    stored = read_json(note)
    assert stored["research_coverage"]["status"] == "RECEIPTS_COVERED"
    report = stored["research_call_budget"]
    assert report == {
        "status": "RECEIPTS_COVERED",
        "calls_used": 2,
        "max_calls": 2,
        "budget_exhausted": True,
        "queries_used": 1,
        "fetches_used": 1,
        "outcomes": {
            "DECLARED_SUCCEEDED": 1,
            "DECLARED_FAILED": 1,
        },
        "web_fetch_verification": "NOT_RUN",
    }
    assert [call["call_id"] for call in stored["research_calls"]] == [
        "query-private-1",
        "fetch-private-1",
    ]

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_call_budget"] == report
    assert "research_calls" not in hit
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        rows = db.execute("SELECT text, metadata FROM chunks").fetchall()
    assert all(
        "PASSAGE_PRIVE_CALL" not in text + metadata
        and "query-private-1" not in text + metadata
        and "fetch-private-1" not in text + metadata
        and "QUESTION_PRIVEE_DU_PLAN" not in text + metadata
        for text, metadata in rows
    )


@pytest.mark.parametrize(
    ("calls", "expected_status", "expected_exhausted"),
    [
        ([_research_call("query-1")], "CALLS_REMAINING", False),
        (
            [
                _research_call("query-1"),
                _research_call(
                    "fetch-2",
                    kind="fetch",
                    identifier="q2",
                    outcome="DECLARED_FAILED",
                ),
            ],
            "BUDGET_EXHAUSTED",
            True,
        ),
    ],
)
def test_call_budget_distinguishes_remaining_and_exhausted(
    project: Path,
    calls: list[dict[str, str]],
    expected_status: str,
    expected_exhausted: bool,
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche budget d'appels",
        "Texte",
        kind="research",
        sources=[_receipt("Preuve q1", "q1")],
        research_plan=_plan("q1", "q2", max_receipts=2, max_calls=2),
        research_calls=calls,
    )

    stored = read_json(note)
    assert stored["research_coverage"]["status"] == "INCOMPLETE"
    report = stored["research_call_budget"]
    assert report["status"] == expected_status
    assert report["calls_used"] == len(calls)
    assert report["budget_exhausted"] is expected_exhausted


def test_call_budget_refuses_overflow_at_write(project: Path) -> None:
    with pytest.raises(ValueError, match="budget d'appels dépassé"):
        store_note(
            ROOT,
            project,
            "Recherche trop d'appels",
            "Texte",
            kind="research",
            sources=[_receipt("Preuve", "q1")],
            research_plan=_plan("q1", max_receipts=1, max_calls=1),
            research_calls=[
                _research_call("query-1"),
                _research_call("query-2"),
            ],
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_call_budget_overflow_invalidates_only_call_report_at_read(
    project: Path,
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche budget altéré",
        "texteindexable budget calls",
        kind="research",
        sources=[_receipt("Preuve", "q1")],
        research_plan=_plan("q1", max_receipts=1, max_calls=1),
        research_calls=[_research_call("query-1")],
    )
    payload = read_json(note)
    payload["research_calls"].append(_research_call("query-2"))
    payload["research_call_budget"]["status"] = "CALLS_REMAINING"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert hit["research_call_budget"] == {
        "status": "INVALID",
        "web_fetch_verification": "NOT_RUN",
    }
    assert "research_calls" not in hit


def test_call_budget_recomputes_falsified_report_and_stale_index(
    project: Path,
) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche rapport d'appels falsifié",
        "texteindexable falsified calls",
        kind="research",
        sources=[_receipt("Preuve q1", "q1")],
        research_plan=_plan("q1", "q2", max_receipts=2, max_calls=2),
        research_calls=[_research_call("query-1")],
    )
    build_index(ROOT, project)
    initial = search(ROOT, project, "texteindexable")[0]
    assert initial["research_call_budget"]["status"] == "CALLS_REMAINING"

    payload = read_json(note)
    payload["research_calls"][0]["outcome"] = "DECLARED_FAILED"
    payload["research_call_budget"] = {
        "status": "RECEIPTS_COVERED",
        "calls_used": 99,
        "private": "NE_Doit_PAS_Indexer",
    }
    note.write_text(json.dumps(payload), encoding="utf-8")
    assert search(ROOT, project, "texteindexable") == []

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    report = hit["research_call_budget"]
    assert report["status"] == "CALLS_REMAINING"
    assert report["calls_used"] == 1
    assert report["outcomes"] == {
        "DECLARED_SUCCEEDED": 0,
        "DECLARED_FAILED": 1,
    }
    assert "private" not in report
    assert "research_calls" not in hit


@pytest.mark.parametrize(
    ("plan", "calls"),
    [
        (_plan("q1", max_receipts=1, max_calls=1), None),
        (_plan("q1", max_receipts=1), None),
        (_plan("q1", max_receipts=1, max_calls=1), {}),
        (_plan("q1", max_receipts=1), [_research_call("query-1")]),
        (
            _plan("q1", max_receipts=1, max_calls=2),
            [_research_call("duplicate"), _research_call("duplicate")],
        ),
        (
            _plan("q1", max_receipts=1, max_calls=1),
            [_research_call("query-1", kind="web")],
        ),
        (
            _plan("q1", max_receipts=1, max_calls=1),
            [_research_call("query-1", outcome="SUCCEEDED")],
        ),
        (
            _plan("q1", max_receipts=1, max_calls=1),
            [_research_call("query-1", identifier="unknown")],
        ),
        (
            _plan("q1", max_receipts=1, max_calls=1),
            [{**_research_call("query-1"), "query": "secret"}],
        ),
        (
            _plan("q1", max_receipts=1, max_calls=1),
            [_research_call("bad id")],
        ),
    ],
)
def test_research_calls_are_validated(
    project: Path,
    plan: dict[str, Any],
    calls: Any,
) -> None:
    with pytest.raises(ValueError):
        store_note(
            ROOT,
            project,
            "Recherche appels invalides",
            "Texte",
            kind="research",
            sources=[_receipt("Preuve", "q1")],
            research_plan=plan,
            research_calls=calls,
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


@pytest.mark.parametrize("value", [0, 9, True, "2"])
def test_call_budget_rejects_invalid_max_calls(project: Path, value: Any) -> None:
    plan = _plan("q1", max_receipts=1)
    plan["max_calls"] = value
    with pytest.raises(ValueError, match="budget d'appels invalide"):
        store_note(
            ROOT,
            project,
            "Recherche budget invalide",
            "Texte",
            kind="research",
            sources=[_receipt("Preuve", "q1")],
            research_plan=plan,
            research_calls=[],
        )
    assert not list((project / "context/knowledge/notes").glob("*.json"))


def test_call_field_without_budget_is_invalid_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche sans budget d'appels",
        "texteindexable no call budget",
        kind="research",
        sources=[_receipt("Preuve", "q1")],
        research_plan=_plan("q1", max_receipts=1),
    )
    payload = read_json(note)
    payload["research_calls"] = [_research_call("query-1")]
    payload["research_call_budget"] = {"status": "RECEIPTS_COVERED"}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "RECEIPTS_COVERED"
    assert hit["research_call_budget"] == {
        "status": "INVALID",
        "web_fetch_verification": "NOT_RUN",
    }
    assert "research_calls" not in hit


def test_invalid_call_id_is_not_leaked_at_read(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche identifiant d'appel altéré",
        "texteindexable invalid call id",
        kind="research",
        sources=[_receipt("Preuve", "q1")],
        research_plan=_plan("q1", max_receipts=1, max_calls=1),
        research_calls=[_research_call("query-1")],
    )
    payload = read_json(note)
    payload["research_calls"][0]["call_id"] = "\ud800"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_call_budget"]["status"] == "INVALID"
    assert "research_calls" not in hit
    assert json.dumps(hit, ensure_ascii=False)


def test_non_list_sources_invalidates_call_budget(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche sources non-liste avec appels",
        "texteindexable non list calls",
        kind="research",
        sources=[_receipt("Preuve", "q1")],
        research_plan=_plan("q1", max_receipts=1, max_calls=1),
        research_calls=[_research_call("query-1")],
    )
    payload = read_json(note)
    payload["sources"] = {"falsified": True}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_call_budget"]["status"] == "INVALID"
    assert "research_calls" not in hit


def test_corrupted_sources_cannot_be_indexed(project: Path) -> None:
    source = project / "intake/configuration.md"
    source.chmod(0o600)
    source.write_text("Autre contenu")
    with pytest.raises(ValueError, match="intégrité"):
        build_index(ROOT, project)


def test_pdf_text_retrieval_keeps_page_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "report.pdf"
    source.write_bytes(b"%PDF-1.4 placeholder")
    project = create_project(ROOT, tmp_path / "runtime", "pdf-project", "PDF", intake_items=[source])
    monkeypatch.setattr(knowledge.shutil, "which", lambda _name: "/usr/bin/pdftotext")

    def convert(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        assert args[1:5] == ["-f", "1", "-l", "20"]
        return subprocess.CompletedProcess(args, 0, "Première page\fRésultat Vulkan page deux", "")

    monkeypatch.setattr(knowledge.subprocess, "run", convert)
    assert build_index(ROOT, project)["documents"] == 1
    assert search(ROOT, project, "Vulkan")[0]["page"] == 2
    # Text indexing never claims that a PDF's visual content was read.
    assert (
        read_json(project / "context/ingestion/index.json")["documents"][0]["status"]
        == "TOOL_REQUIRED"
    )


def test_pdf_without_converter_is_reported_not_silently_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "report.pdf"
    source.write_bytes(b"%PDF-1.4 placeholder")
    project = create_project(ROOT, tmp_path / "runtime", "pdf-project", "PDF", intake_items=[source])
    monkeypatch.setattr(knowledge.shutil, "which", lambda _name: None)
    result = build_index(ROOT, project)
    assert result["documents"] == 0 and "poppler-utils" in result["skipped"][0]["reason"]


def test_symlinked_database_refused(project: Path, tmp_path: Path) -> None:
    root = project / "context/knowledge"
    root.mkdir()
    (root / "search.sqlite").symlink_to(tmp_path / "outside.sqlite")
    with pytest.raises(ValueError, match="symbolique"):
        search(ROOT, project, "secret")


def test_index_records_no_duplicate_note_text_per_chunk(project: Path) -> None:
    store_note(ROOT, project, "Décision", "payload " * 1000)
    build_index(ROOT, project)
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        raw = db.execute("SELECT metadata FROM chunks WHERE path LIKE '%notes%' LIMIT 1").fetchone()[
            0
        ]
    assert "text" not in json.loads(raw)


def test_search_includes_multiple_relevant_files_before_duplicate_chunks(
    tmp_path: Path,
) -> None:
    """Multi-file IaC questions should not be answered from one file exclusively."""
    primary = tmp_path / "module-main.md"
    secondary = tmp_path / "ansible-setup.md"
    primary.write_text(
        "# Module Terraform Azure\n"
        + ("Terraform pipeline state provider variables output.\n" * 300),
        encoding="utf-8",
    )
    secondary.write_text(
        "# Mise en place Ansible et Terraform\n"
        + ("Terraform pipeline state provider variables output.\n" * 12),
        encoding="utf-8",
    )
    project = create_project(
        ROOT,
        tmp_path / "runtime",
        "iac-multi-source",
        "Terraform et Ansible",
        intake_items=[primary, secondary],
    )
    build_index(ROOT, project)
    hits = search(ROOT, project, "Terraform pipeline state provider")
    assert len(hits) == 4
    paths = {hit["path"] for hit in hits}
    assert "intake/module-main.md" in paths
    assert "intake/ansible-setup.md" in paths
    assert all(hit["page"] == 1 and hit["line"] >= 1 for hit in hits)
    assert sum(len(hit["text"]) for hit in hits) <= 4000


def test_single_source_still_fills_multiple_result_slots(project: Path) -> None:
    build_index(ROOT, project)
    hits = search(ROOT, project, "Intel Vulkan mémoire")
    assert len(hits) >= 2
    assert len(hits) <= 4
    assert {hit["path"] for hit in hits} == {"intake/configuration.md"}


def test_obsolete_index_never_returns_passages_from_changed_source(project: Path) -> None:
    build_index(ROOT, project)
    source = project / "intake/configuration.md"
    source.chmod(0o600)
    source.write_text("Autre contenu")
    assert not search(ROOT, project, "Vulkan")


def test_old_index_requires_rebuild_before_citing(project: Path) -> None:
    build_index(ROOT, project)
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db, db:
        db.execute("UPDATE chunks SET metadata='{}'")
        # Mimic a previous schema fingerprint: the next build must regenerate passages.
        db.execute("UPDATE documents SET digest='old'")
    assert not search(ROOT, project, "Vulkan")
    assert build_index(ROOT, project)["changed"] == 1
    assert search(ROOT, project, "Vulkan")


def test_nonoverlapping_ranked_passages_preferred(project: Path) -> None:
    build_index(ROOT, project)
    hits = search(ROOT, project, "Vulkan")
    assert len(hits) >= 2
    a, b = hits[:2]
    assert (
        a["start_char"] + len(a["text"]) <= b["start_char"]
        or b["start_char"] + len(b["text"]) <= a["start_char"]
    )


def test_modified_note_without_reindex_is_not_citable(project: Path) -> None:
    note = store_note(ROOT, project, "Décision", "Kubernetes initial")
    build_index(ROOT, project)
    assert search(ROOT, project, "Kubernetes")
    note.write_text('{"text":"contenu remplacé"}')
    assert not search(ROOT, project, "Kubernetes")


def _long_note(project: Path, title: str = "Note longue") -> Path:
    text = "\n\n".join(("alpha " * 180, "beta " * 180, "gamma " * 180, "delta " * 180))
    return store_note(ROOT, project, title, text)


def _diverge_note_chunks(project: Path, note: Path, mutation: str) -> None:
    relative = note.relative_to(project).as_posix()
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db, db:
        if mutation == "missing":
            db.execute(
                "DELETE FROM chunks WHERE rowid=(SELECT max(rowid) FROM chunks WHERE path=?)",
                (relative,),
            )
        elif mutation == "altered":
            db.execute(
                "UPDATE chunks SET text='CORRUPTED' "
                "WHERE rowid=(SELECT max(rowid) FROM chunks WHERE path=?)",
                (relative,),
            )
        elif mutation == "duplicate":
            db.execute(
                "INSERT INTO chunks(text,path,page,line,metadata) "
                "SELECT text,path,page,line,metadata FROM chunks WHERE path=? "
                "ORDER BY rowid LIMIT 1",
                (relative,),
            )
        elif mutation == "extra":
            db.execute(
                "INSERT INTO chunks(text,path,page,line,metadata) "
                "SELECT 'EXTRA',path,page,line,metadata FROM chunks WHERE path=? LIMIT 1",
                (relative,),
            )
        elif mutation != "valid":
            raise AssertionError(mutation)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "extra", "altered"])
def test_search_rejects_every_note_chunk_divergence(project: Path, mutation: str) -> None:
    note = _long_note(project)
    build_index(ROOT, project)
    relative = note.relative_to(project).as_posix()
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM chunks WHERE path=?", (relative,)).fetchone()[0] >= 4
    _diverge_note_chunks(project, note, mutation)

    assert note_indexed(ROOT, project, note) is False
    assert all(hit["path"] != relative for hit in search(ROOT, project, "alpha"))


@pytest.mark.parametrize("mutation", ["valid", "missing", "duplicate", "extra", "altered"])
def test_build_index_repairs_note_chunks_and_preserves_valid_fast_path(
    project: Path,
    mutation: str,
) -> None:
    note = _long_note(project)
    build_index(ROOT, project)
    _diverge_note_chunks(project, note, mutation)
    assert note_indexed(ROOT, project, note) is (mutation == "valid")

    report = build_index(ROOT, project)

    assert report["changed"] == (0 if mutation == "valid" else 1)
    assert note_indexed(ROOT, project, note) is True
    relative = note.relative_to(project).as_posix()
    assert any(hit["path"] == relative for hit in search(ROOT, project, "alpha"))


def test_malformed_note_metadata_does_not_interrupt_valid_search(project: Path) -> None:
    corrupted = store_note(ROOT, project, "Corrompue", "shared " + "alpha " * 180)
    valid = store_note(ROOT, project, "Valide", "shared " + "beta " * 180)
    build_index(ROOT, project)
    corrupted_relative = corrupted.relative_to(project).as_posix()
    valid_relative = valid.relative_to(project).as_posix()
    with closing(sqlite3.connect(project / "context/knowledge/search.sqlite")) as db, db:
        db.execute(
            "UPDATE chunks SET metadata='{malformed' WHERE path=?",
            (corrupted_relative,),
        )

    hits = search(ROOT, project, "shared")

    assert [hit["path"] for hit in hits] == [valid_relative]
    assert note_indexed(ROOT, project, corrupted) is False
    assert note_indexed(ROOT, project, valid) is True


@pytest.mark.skipif(os.name != "posix", reason="FIFO Unix requis")
@pytest.mark.parametrize("mode", ["read", "rebuild"])
def test_non_regular_note_is_refused_without_blocking(project: Path, mode: str) -> None:
    note = store_note(ROOT, project, "Décision", "Texte original")
    note.unlink()
    os.mkfifo(note, 0o600)
    program = """
import json
import sys
from pathlib import Path
from clawfedora.knowledge import build_index, note_indexed
root = Path(sys.argv[1])
project = Path(sys.argv[2])
note = Path(sys.argv[3])
mode = sys.argv[4]
try:
    value = note_indexed(root, project, note) if mode == 'read' else build_index(root, project)
    print(json.dumps({'value': value}))
except (OSError, ValueError) as exc:
    print(json.dumps({'error': str(exc)}))
"""
    completed = subprocess.run(
        [sys.executable, "-c", program, str(ROOT), str(project), str(note), mode],
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT / "src"),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    payload = json.loads(completed.stdout)
    if mode == "read":
        assert payload == {"value": False}
    else:
        assert "non régulière" in payload.get("error", "")


@pytest.mark.parametrize("anomaly", ["url", "accessed_at", "passage", "version"])
def test_persistent_receipt_contract_is_reapplied_at_read(project: Path, anomaly: str) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche persistante",
        "texteindexable persistant",
        kind="research",
        sources=[_assessed_receipt("Preuve initiale", "q1", "docs")],
        research_plan=_plan("q1", max_receipts=1, required_independent_sources=1),
    )
    payload = read_json(note)
    source = payload["sources"][0]
    if anomaly == "url":
        source["url"] = "file:///etc/passwd"
    elif anomaly == "accessed_at":
        source["accessed_at"] = "date-invalide"
    elif anomaly == "passage":
        source["passage"] = "x" * 4001
        source["passage_sha256"] = hashlib.sha256(b"x" * 4001).hexdigest()
    else:
        source["version"] = {"nested": "CONTENU_INDESIRABLE"}
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    relative = note.relative_to(project).as_posix()
    hit = next(item for item in search(ROOT, project, "texteindexable") if item["path"] == relative)

    assert hit["sources"] == [{"citation_status": "INVALID"}]
    assert hit["research_coverage"]["status"] == "INVALID"
    assert hit["research_independence"]["status"] == "INVALID"
    assert "CONTENU_INDESIRABLE" not in json.dumps(hit)


def test_canonical_url_conflict_is_rejected(project: Path) -> None:
    with pytest.raises(ValueError, match="divergentes"):
        store_note(
            ROOT,
            project,
            "Recherche canonique",
            "Texte",
            kind="research",
            sources=[
                _claimed_receipt(
                    "Support",
                    "docs",
                    "supports",
                    url="https://docs.test/a#one",
                ),
                _claimed_receipt(
                    "Contradiction",
                    "vendor",
                    "contradicts",
                    url="https://DOCS.TEST/a#two",
                ),
            ],
            research_plan=_plan(
                "q1",
                max_receipts=2,
                required_independent_sources=2,
                contradiction_review=True,
            ),
        )


def test_canonical_url_equivalents_keep_original_urls(project: Path) -> None:
    urls = ["https://docs.test/a#one", "https://DOCS.TEST:443/a#two"]
    note = store_note(
        ROOT,
        project,
        "Recherche canonique légitime",
        "Texte",
        kind="research",
        sources=[
            _claimed_receipt("Support initial", "docs", "supports", url=urls[0]),
            _claimed_receipt("Support miroir", "docs", "supports", url=urls[1]),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )

    payload = read_json(note)
    assert [source["url"] for source in payload["sources"]] == urls
    assert payload["research_independence"]["status"] == "DECLARED_INSUFFICIENT"
    assert payload["research_contradictions"]["status"] == "DECLARED_CONTRADICTION_NOT_ESTABLISHED"


def test_canonical_url_conflict_invalidates_persistent_reports(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche canonique altérée",
        "texteindexable canonique",
        kind="research",
        sources=[
            _claimed_receipt(
                "Support",
                "docs",
                "supports",
                url="https://docs.test/a",
            ),
            _claimed_receipt(
                "Contradiction",
                "vendor",
                "contradicts",
                url="https://vendor.test/other",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"][1]["url"] = "https://DOCS.TEST:443/a#two"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    relative = note.relative_to(project).as_posix()
    hit = next(item for item in search(ROOT, project, "texteindexable") if item["path"] == relative)

    assert hit["research_independence"]["status"] == "INVALID"
    assert hit["research_contradictions"]["status"] == "INVALID"
    assert payload["sources"][1]["url"] == "https://DOCS.TEST:443/a#two"


def test_invalid_expiry_is_skipped_and_valid_notes_remain_searchable(project: Path) -> None:
    invalid = store_note(ROOT, project, "Invalid expiry", "sharedexpires invalid")
    valid = store_note(ROOT, project, "Valid expiry", "sharedexpires valid")
    payload = read_json(invalid)
    payload["expires_at"] = "not-a-date"
    invalid.write_text(json.dumps(payload), encoding="utf-8")
    payload = read_json(valid)
    payload["expires_at"] = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    valid.write_text(json.dumps(payload), encoding="utf-8")

    report = build_index(ROOT, project)
    hits = search(ROOT, project, "sharedexpires")

    invalid_relative = invalid.relative_to(project).as_posix()
    valid_relative = valid.relative_to(project).as_posix()
    assert {
        "path": invalid_relative,
        "reason": "expires_at invalide",
    } in report["skipped"]
    assert [hit["path"] for hit in hits] == [valid_relative]
    assert hits[0]["stale"] is False


def test_invalid_expiry_in_old_index_does_not_interrupt_valid_notes(project: Path) -> None:
    invalid = store_note(ROOT, project, "Invalid expiry", "sharedexpires invalid")
    valid = store_note(ROOT, project, "Valid expiry", "sharedexpires valid")
    build_index(ROOT, project)
    payload = read_json(invalid)
    payload["expires_at"] = "not-a-date"
    invalid.write_text(json.dumps(payload), encoding="utf-8")

    hits = search(ROOT, project, "sharedexpires")

    assert [hit["path"] for hit in hits] == [valid.relative_to(project).as_posix()]


def test_canonical_source_url_preserves_significant_components() -> None:
    assert canonical_source_url("HTTPS://DOCS.TEST:443/a?X=One#fragment") == (
        "https://docs.test/a?X=One"
    )
    assert canonical_source_url("http://DOCS.TEST:80/a") == "http://docs.test/a"
    assert canonical_source_url("https://docs.test:8443/a") == "https://docs.test:8443/a"
    assert canonical_source_url("https://docs.test") == "https://docs.test/"
    assert canonical_source_url("https://docs.test/#fragment") == "https://docs.test/"
    assert canonical_source_url("https://docs.test/a") != canonical_source_url(
        "https://docs.test/A"
    )
    assert canonical_source_url("https://docs.test/a") != canonical_source_url(
        "https://docs.test/a/"
    )
    assert canonical_source_url("https://docs.test/a?x=1") != canonical_source_url(
        "https://docs.test/a?x=2"
    )


@pytest.mark.parametrize("anomaly", ["subquestions", "id"])
def test_invalid_persistent_plan_does_not_block_other_notes(
    project: Path, anomaly: str
) -> None:
    invalid = store_note(
        ROOT,
        project,
        "Plan persistant invalide",
        "sharedplan invalid",
        kind="research",
        sources=[
            _claimed_receipt(
                "Support",
                "docs",
                "supports",
                url="https://docs.test/a",
            ),
            _claimed_receipt(
                "Contradiction",
                "vendor",
                "contradicts",
                url="https://vendor.test/a",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    valid = store_note(ROOT, project, "Note valide", "sharedplan valid")
    payload = read_json(invalid)
    if anomaly == "subquestions":
        del payload["research_plan"]["subquestions"]
    else:
        del payload["research_plan"]["subquestions"][0]["id"]
    invalid.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hits = {hit["path"]: hit for hit in search(ROOT, project, "sharedplan")}

    invalid_relative = invalid.relative_to(project).as_posix()
    valid_relative = valid.relative_to(project).as_posix()
    assert set(hits) == {invalid_relative, valid_relative}
    assert hits[invalid_relative]["sources"] == [{"citation_status": "INVALID"}]
    assert hits[invalid_relative]["research_coverage"]["status"] == "INVALID"
    assert hits[invalid_relative]["research_independence"]["status"] == "INVALID"
    assert hits[invalid_relative]["research_contradictions"]["status"] == "INVALID"
    assert hits[valid_relative]["sources"] == []


def test_canonical_root_url_conflict_is_rejected_at_write(project: Path) -> None:
    with pytest.raises(ValueError, match="divergentes"):
        store_note(
            ROOT,
            project,
            "Recherche racine canonique",
            "Texte",
            kind="research",
            sources=[
                _claimed_receipt(
                    "Support",
                    "docs",
                    "supports",
                    url="https://docs.test",
                ),
                _claimed_receipt(
                    "Contradiction",
                    "vendor",
                    "contradicts",
                    url="https://docs.test/",
                ),
            ],
            research_plan=_plan(
                "q1",
                max_receipts=2,
                required_independent_sources=2,
                contradiction_review=True,
            ),
        )


def test_canonical_root_url_conflict_invalidates_persistent_reports(project: Path) -> None:
    note = store_note(
        ROOT,
        project,
        "Recherche racine altérée",
        "texteindexable racine",
        kind="research",
        sources=[
            _claimed_receipt(
                "Support",
                "docs",
                "supports",
                url="https://docs.test/a",
            ),
            _claimed_receipt(
                "Contradiction",
                "vendor",
                "contradicts",
                url="https://vendor.test/other",
            ),
        ],
        research_plan=_plan(
            "q1",
            max_receipts=2,
            required_independent_sources=2,
            contradiction_review=True,
        ),
    )
    payload = read_json(note)
    payload["sources"][0]["url"] = "https://docs.test"
    payload["sources"][1]["url"] = "https://docs.test/"
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, "texteindexable")[0]

    assert [source["url"] for source in hit["sources"]] == [
        "https://docs.test",
        "https://docs.test/",
    ]
    assert hit["research_independence"]["status"] == "INVALID"
    assert hit["research_contradictions"]["status"] == "INVALID"


@pytest.mark.parametrize("count", [0, 5])
def test_persistent_source_collection_limits_are_reapplied(
    project: Path, count: int
) -> None:
    note = store_note(
        ROOT,
        project,
        "Collection persistante altérée",
        f"sharedcollection{count}",
        kind="research",
        sources=[_receipt("Passage initial")],
    )
    payload = read_json(note)
    payload["sources"] = [
        _receipt(f"Passage {index}", url=f"https://example.org/{index}")
        for index in range(count)
    ]
    note.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hit = search(ROOT, project, f"sharedcollection{count}")[0]

    assert hit["sources"] == [{"citation_status": "INVALID"}]


def test_persistent_source_collection_preserves_legitimate_notes(project: Path) -> None:
    decision = store_note(
        ROOT,
        project,
        "Décision sans source",
        "sharedcollectioncontrol decision",
    )
    legacy = store_note(
        ROOT,
        project,
        "Ancienne recherche légitime",
        "sharedcollectioncontrol legacy",
        kind="research",
        sources=[DATED_SOURCE],
    )
    payload = read_json(legacy)
    del payload["sources"][0]["citation_status"]
    legacy.write_text(json.dumps(payload), encoding="utf-8")

    build_index(ROOT, project)
    hits = {hit["path"]: hit for hit in search(ROOT, project, "sharedcollectioncontrol")}

    assert hits[decision.relative_to(project).as_posix()]["sources"] == []
    legacy_hit = hits[legacy.relative_to(project).as_posix()]
    assert legacy_hit["sources"][0]["citation_status"] == "NOT_VERIFIED"
