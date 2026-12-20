from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from clawfedora import knowledge
from clawfedora.knowledge import build_index, search, store_note
from clawfedora.project_common import read_json, sha256_file
from clawfedora.project_intake import create_project

ROOT = Path(__file__).resolve().parents[1]
DATED_SOURCE = {
    "url": "https://example.org",
    "accessed_at": "2024-01-01T00:00:00+00:00",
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
    assert search(ROOT, project, "périmée")[0]["stale"] is True
    assert search(ROOT, project, "périmée")[0]["sources"][0]["url"].startswith("https://")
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
