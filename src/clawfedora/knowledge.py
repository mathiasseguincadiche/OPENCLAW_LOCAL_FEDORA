"""Bounded project retrieval on the CPU; no embeddings or external service."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import uuid
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from clawfedora.core_config import core_contract
from clawfedora.project_common import assert_no_symlinks, now, read_json, sha256_file, write_json
from clawfedora.project_intake import _format_kind, validate_input_integrity
from clawfedora.research_calls import (
    UNSET_RESEARCH_CALLS,
    build_call_budget,
    validate_research_calls,
)
from clawfedora.research_contradictions import build_contradictions, validate_contradiction
from clawfedora.research_independence import build_independence, validate_assessment
from clawfedora.research_plan import (
    build_coverage,
    validate_identifier,
    validate_plan,
    validate_source_link,
)


def _policy(repo_root: Path) -> dict[str, Any]:
    return core_contract(repo_root, "knowledge_policy.yaml")


def _database(project: Path) -> Path:
    path = project / "context/knowledge/search.sqlite"
    assert_no_symlinks(project / "context/knowledge", label="index documentaire")
    return path


def _passage_digest(passage: str) -> str | None:
    try:
        return hashlib.sha256(passage.encode("utf-8")).hexdigest()
    except UnicodeEncodeError:
        return None


def _citation_status(source: dict[str, Any]) -> str:
    has_passage = "passage" in source
    has_digest = "passage_sha256" in source
    if not has_passage and not has_digest:
        return "NOT_VERIFIED"
    passage = source.get("passage")
    digest = source.get("passage_sha256")
    if (
        not has_passage
        or not has_digest
        or not isinstance(passage, str)
        or not passage.strip()
        or not isinstance(digest, str)
    ):
        return "INVALID"
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return "INVALID"
    if _passage_digest(passage) != digest:
        return "INVALID"
    return "HASH_MATCHED_NOT_FETCH_VERIFIED"


def _validated_source(
    source: Any,
    max_passage_chars: int,
    research_plan: dict[str, Any] | None = None,
    max_identifier_chars: int = 64,
) -> dict[str, Any]:
    allowed = {
        "url",
        "accessed_at",
        "version",
        "section",
        "passage",
        "passage_sha256",
        "subquestion_id",
        "source_kind",
        "independence_id",
        "claim_id",
        "claim_stance",
    }
    if not isinstance(source, dict) or not {"url", "accessed_at"} <= source.keys():
        raise ValueError("source: url et accessed_at requis")
    if source.keys() - allowed:
        raise ValueError("source: champ de citation inconnu")
    if any(not isinstance(source.get(key), str) or not source[key].strip()
           for key in ("url", "accessed_at")):
        raise ValueError("source: url et accessed_at requis")
    if any(not isinstance(source[k], str) or not 0 < len(source[k].strip()) <= 250
           for k in ("section", "version") if k in source):
        raise ValueError("source: section ou version invalide")
    raw_url = source["url"].strip()
    try:
        url = urlsplit(raw_url)
        hostname = url.hostname
    except ValueError as exc:
        raise ValueError("source: URL invalide") from exc
    if (url.scheme not in {"https", "http"} or not hostname or url.username or url.password
            or any(ord(char) < 32 or ord(char) == 127 for char in raw_url)):
        raise ValueError("source: URL invalide")
    try:
        stamp = datetime.fromisoformat(source["accessed_at"])
    except (TypeError, ValueError) as exc:
        raise ValueError("source: date passée avec fuseau requise") from exc
    if stamp.tzinfo is None or stamp.utcoffset() is None or stamp > datetime.now(UTC):
        raise ValueError("source: date passée avec fuseau requise")
    has_passage = "passage" in source
    has_digest = "passage_sha256" in source
    if has_passage != has_digest:
        raise ValueError("source: passage et empreinte requis ensemble")
    passage = source.get("passage")
    digest = source.get("passage_sha256")
    if has_passage:
        if (
            not isinstance(passage, str)
            or not passage.strip()
            or len(passage) > max_passage_chars
        ):
            raise ValueError("source: passage vide ou trop long")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("source: empreinte du passage invalide")
        computed = _passage_digest(passage)
        if computed is None:
            raise ValueError("source: passage UTF-8 invalide")
        if computed != digest:
            raise ValueError("source: empreinte du passage divergente")
    normalized = dict(source)
    normalized["url"] = raw_url
    link = validate_source_link(source, research_plan)
    if link is not None:
        normalized["subquestion_id"] = link
    assessment = validate_assessment(source, research_plan, max_identifier_chars)
    if assessment is not None:
        normalized.update(assessment)
    contradiction = validate_contradiction(source, research_plan, max_identifier_chars)
    if contradiction is not None:
        normalized.update(contradiction)
    normalized["citation_status"] = _citation_status(normalized)
    return normalized


def _deduplicate_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, ...]] = set()
    for source in sources:
        identity = (
            source["url"],
            source.get("passage", ""),
            source.get("subquestion_id", ""),
            source.get("source_kind", ""),
            source.get("independence_id", ""),
            source.get("claim_id", ""),
            source.get("claim_stance", ""),
        )
        if identity not in seen:
            seen.add(identity)
            unique.append(source)
    return unique


def store_note(
    repo_root: Path,
    project: Path,
    title: str,
    text: str,
    *,
    kind: str = "decision",
    sources: list[dict[str, Any]] | None = None,
    research_plan: dict[str, Any] | None = None,
    research_calls: Any = UNSET_RESEARCH_CALLS,
) -> Path:
    policy = _policy(repo_root)
    source_items = [] if sources is None else sources
    if (
        kind not in {"decision", "research"}
        or not isinstance(title, str)
        or not title.strip()
        or len(title) > 200
    ):
        raise ValueError("note: titre ou type invalide")
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > int(policy["notes"]["max_chars"])
    ):
        raise ValueError("note: texte vide ou trop long")
    if research_plan is not None and kind != "research":
        raise ValueError("recherche: plan réservé aux notes de recherche")
    if research_calls is not UNSET_RESEARCH_CALLS and kind != "research":
        raise ValueError("recherche: journal réservé aux notes de recherche")
    plan = (
        validate_plan(
            research_plan,
            policy["research"],
            int(policy["notes"]["max_sources"]),
        )
        if research_plan is not None
        else None
    )
    normalized_calls = validate_research_calls(
        plan,
        research_calls,
        int(policy["research"]["max_subquestion_id_chars"]),
        int(policy["research"]["max_research_calls"]),
    )
    if not isinstance(source_items, list) or len(source_items) > int(
        policy["notes"]["max_sources"]
    ):
        raise ValueError("note: trop de sources")
    if kind == "research" and not source_items:
        raise ValueError("recherche: sources datées requises")
    validated = [
        _validated_source(
            source,
            int(policy["notes"]["max_passage_chars"]),
            plan,
            int(policy["research"]["max_subquestion_id_chars"]),
        )
        for source in source_items
    ]
    normalized = _deduplicate_sources(validated)
    if plan is not None and len(normalized) > plan["max_receipts"]:
        raise ValueError("recherche: budget de reçus dépassé")
    _database(project)
    expiry = None
    if kind == "research":
        oldest = min(datetime.fromisoformat(s["accessed_at"]) for s in validated)
        expiry = (
            oldest + timedelta(hours=int(policy["notes"]["research_ttl_hours"]))
        ).isoformat()
    path = project / "context/knowledge/notes" / f"{uuid.uuid4()}.json"
    payload: dict[str, Any] = {
        "title": title.strip(),
        "text": text.strip(),
        "kind": kind,
        "origin": "human" if kind == "decision" else "untrusted",
        "observed_at": now(),
        "expires_at": expiry,
        "sources": normalized,
        "web_fetch_verification": "NOT_RUN",
    }
    if plan is not None:
        payload["research_plan"] = plan
        coverage = build_coverage(plan, normalized, _citation_status)
        payload["research_coverage"] = coverage
        if normalized_calls is not None:
            payload["research_calls"] = normalized_calls
        independence = build_independence(
            plan,
            normalized,
            _citation_status,
            int(policy["research"]["max_subquestion_id_chars"]),
        )
        if independence is not None:
            payload["research_independence"] = independence
        contradictions = build_contradictions(
            plan,
            normalized,
            _citation_status,
            int(policy["research"]["max_subquestion_id_chars"]),
        )
        if contradictions is not None:
            payload["research_contradictions"] = contradictions
        if normalized_calls is not None:
            payload["research_call_budget"] = build_call_budget(
                plan,
                normalized_calls,
                coverage,
            )
    write_json(path, payload)
    return path


def _extract(source: Path, kind: str, limits: dict[str, Any]) -> str:
    if kind == "text":
        return source.read_text(encoding="utf-8", errors="replace")[: int(limits["max_text_chars"])]
    if kind == "pdf":
        converter = shutil.which("pdftotext")
        if not converter:
            raise ValueError("PDF: installer poppler-utils pour la recherche textuelle")
        result = subprocess.run(
            [converter, "-f", "1", "-l", str(limits["pdf_max_pages"]), "-layout", str(source), "-"],
            capture_output=True,
            text=True,
            check=False,
            timeout=int(limits["pdf_timeout_seconds"]),
        )
        if result.returncode or not result.stdout.strip():
            raise ValueError("PDF: texte indisponible; lecture visuelle/OCR nécessaire")
        return result.stdout[: int(limits["max_text_chars"])]
    raise ValueError("format sans représentation textuelle")


def _invalid_coverage() -> dict[str, str]:
    return {"status": "INVALID", "web_fetch_verification": "NOT_RUN"}


def _coverage_at_read(
    raw_plan: Any,
    raw_sources: list[Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    try:
        plan = validate_plan(
            raw_plan,
            policy["research"],
            int(policy["notes"]["max_sources"]),
        )
        return build_coverage(plan, raw_sources, _citation_status)
    except (TypeError, ValueError):
        return _invalid_coverage()


def _invalid_independence() -> dict[str, str]:
    return {"status": "INVALID", "web_fetch_verification": "NOT_RUN"}


def _independence_at_read(
    raw_plan: Any,
    raw_sources: list[Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    try:
        plan = validate_plan(
            raw_plan,
            policy["research"],
            int(policy["notes"]["max_sources"]),
        )
        independence = build_independence(
            plan,
            raw_sources,
            _citation_status,
            int(policy["research"]["max_subquestion_id_chars"]),
        )
        if independence is None:
            raise ValueError("recherche: seuil d'indépendance absent")
        return independence
    except (TypeError, ValueError):
        return _invalid_independence()


def _invalid_contradictions() -> dict[str, str]:
    return {
        "status": "INVALID",
        "semantic_detection": "NOT_RUN",
        "resolution": "NOT_RUN",
        "web_fetch_verification": "NOT_RUN",
    }


def _contradictions_at_read(
    raw_plan: Any,
    raw_sources: list[Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    try:
        plan = validate_plan(
            raw_plan,
            policy["research"],
            int(policy["notes"]["max_sources"]),
        )
        contradictions = build_contradictions(
            plan,
            raw_sources,
            _citation_status,
            int(policy["research"]["max_subquestion_id_chars"]),
        )
        if contradictions is None:
            raise ValueError("recherche: revue de contradictions absente")
        return contradictions
    except (TypeError, ValueError):
        return _invalid_contradictions()


def _invalid_call_budget() -> dict[str, str]:
    return {"status": "INVALID", "web_fetch_verification": "NOT_RUN"}


def _call_budget_at_read(
    raw_plan: Any,
    raw_calls: Any,
    raw_sources: list[Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    try:
        plan = validate_plan(
            raw_plan,
            policy["research"],
            int(policy["notes"]["max_sources"]),
        )
        calls = validate_research_calls(
            plan,
            raw_calls,
            int(policy["research"]["max_subquestion_id_chars"]),
            int(policy["research"]["max_research_calls"]),
        )
        if calls is None:
            raise ValueError("recherche: budget d'appels absent")
        coverage = build_coverage(plan, raw_sources, _citation_status)
        return build_call_budget(plan, calls, coverage)
    except (TypeError, ValueError):
        return _invalid_call_budget()


def _note_metadata(note: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    metadata = dict(note)
    metadata["web_fetch_verification"] = "NOT_RUN"
    metadata.pop("research_coverage", None)
    metadata.pop("research_independence", None)
    metadata.pop("research_contradictions", None)
    metadata.pop("research_call_budget", None)
    has_call_field = "research_calls" in metadata
    raw_calls = metadata.pop("research_calls", None)
    has_plan = "research_plan" in metadata
    raw_plan = metadata.pop("research_plan", None)
    has_independence = (
        has_plan
        and isinstance(raw_plan, dict)
        and "required_independent_sources" in raw_plan
    )
    has_contradictions = (
        has_plan
        and isinstance(raw_plan, dict)
        and "contradiction_review" in raw_plan
    )
    has_call_budget = (
        has_plan
        and isinstance(raw_plan, dict)
        and "max_calls" in raw_plan
    )
    raw_sources = metadata.get("sources", [])
    if not isinstance(raw_sources, list):
        metadata["sources"] = [{"citation_status": "INVALID"}]
        if has_plan:
            metadata["research_coverage"] = _invalid_coverage()
        if has_independence:
            metadata["research_independence"] = _invalid_independence()
        if has_contradictions:
            metadata["research_contradictions"] = _invalid_contradictions()
        if has_call_budget or has_call_field:
            metadata["research_call_budget"] = _invalid_call_budget()
        return metadata
    sources: list[dict[str, Any]] = []
    for source in raw_sources:
        if not isinstance(source, dict):
            sources.append({"citation_status": "INVALID"})
            continue
        marked = {
            key: source[key]
            for key in (
                "url",
                "accessed_at",
                "version",
                "section",
                "passage_sha256",
            )
            if key in source
        }
        if has_plan or "subquestion_id" in source:
            try:
                link = validate_identifier(
                    source.get("subquestion_id"),
                    int(policy["research"]["max_subquestion_id_chars"]),
                )
                if not has_plan:
                    raise ValueError("recherche: subquestion_id sans plan")
            except ValueError:
                marked["citation_status"] = "INVALID"
            else:
                marked["subquestion_id"] = link
                marked["citation_status"] = _citation_status(source)
        else:
            marked["citation_status"] = _citation_status(source)
        if has_independence or "source_kind" in source or "independence_id" in source:
            try:
                assessment = validate_assessment(
                    source,
                    raw_plan if has_independence else None,
                    int(policy["research"]["max_subquestion_id_chars"]),
                )
            except ValueError:
                marked["citation_status"] = "INVALID"
            else:
                if assessment is not None:
                    marked.update(assessment)
        if has_contradictions or "claim_id" in source or "claim_stance" in source:
            try:
                contradiction = validate_contradiction(
                    source,
                    raw_plan if has_contradictions else None,
                    int(policy["research"]["max_subquestion_id_chars"]),
                )
            except ValueError:
                marked["citation_status"] = "INVALID"
            else:
                if contradiction is not None:
                    marked.update(contradiction)
        sources.append(marked)
    metadata["sources"] = sources
    if has_plan:
        metadata["research_coverage"] = _coverage_at_read(raw_plan, raw_sources, policy)
    if has_independence:
        metadata["research_independence"] = _independence_at_read(
            raw_plan,
            raw_sources,
            policy,
        )
    if has_contradictions:
        metadata["research_contradictions"] = _contradictions_at_read(
            raw_plan,
            raw_sources,
            policy,
        )
    if has_call_budget or has_call_field:
        metadata["research_call_budget"] = _call_budget_at_read(
            raw_plan,
            raw_calls,
            raw_sources,
            policy,
        )
    return metadata


def _documents(project: Path, repo_root: Path) -> list[tuple[Path, str, dict[str, Any]]]:
    documents: list[tuple[Path, str, dict[str, Any]]] = []
    policy = _policy(repo_root)
    formats = core_contract(repo_root, "document_ingestion_policy.yaml")
    index = project / "context/ingestion/index.json"
    for entry in read_json(index).get("documents", []) if index.is_file() else []:
        relative = Path(str(entry["path"]))
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] != "intake":
            raise ValueError("index: source hors intake")
        source = project / relative
        if sha256_file(source) != entry["sha256"]:
            raise ValueError("index: identité documentaire divergente")
        if not re.fullmatch(r"doc-\d+-[a-f0-9]{12}", str(entry["document_id"])):
            raise ValueError("index: identifiant documentaire invalide")
        representation = project / "context/ingestion" / str(entry["document_id"]) / "extracted.txt"
        if representation.is_file():
            documents.append(
                (representation, "text", {"path": relative.as_posix(), "kind": entry["kind"]})
            )
        else:
            documents.append(
                (source, str(entry["kind"]), {"path": relative.as_posix(), "kind": entry["kind"]})
            )
    for source in sorted((project / "sources").rglob("*")):
        if source.is_file():
            kind, _ = _format_kind(source, formats)
            documents.append((source, kind, {"path": source.relative_to(project).as_posix()}))
    for source in sorted((project / "context/knowledge/notes").glob("*.json")):
        note = _note_metadata(read_json(source), policy)
        documents.append((source, "note", {**note, "path": source.relative_to(project).as_posix()}))
    return documents


def _document_provenance(
    project: Path,
    source: Path,
    relative: str,
    metadata: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    representation_sha = sha256_file(source)
    original = project / relative
    source_sha = representation_sha if original == source else sha256_file(original)
    return representation_sha, {
        **metadata,
        "source_sha256": source_sha,
        "representation_path": source.relative_to(project).as_posix(),
        "representation_sha256": representation_sha,
    }


def _document_digest(
    limits: dict[str, Any],
    provenance: dict[str, Any],
    representation_sha: str,
) -> str:
    return hashlib.sha256(
        (
            representation_sha
            + json.dumps(limits, sort_keys=True)
            + json.dumps(provenance, sort_keys=True)
            + "fts-v3"
        ).encode()
    ).hexdigest()


def _document_rows(
    text: str,
    relative: str,
    provenance: dict[str, Any],
    limits: dict[str, Any],
) -> list[tuple[str, str, int, int, str]]:
    citation = {key: value for key, value in provenance.items() if key != "text"}
    rows: list[tuple[str, str, int, int, str]] = []
    chunk_size, overlap = int(limits["chunk_chars"]), int(limits["overlap_chars"])
    for page, content in enumerate(text.split("\f"), 1):
        line, previous_start = 1, 0
        for start in range(0, len(content), chunk_size - overlap):
            line += content.count("\n", previous_start, start)
            previous_start = start
            rows.append(
                (
                    content[start : start + chunk_size],
                    relative,
                    page,
                    line,
                    json.dumps({**citation, "start_char": start}),
                )
            )
    return rows


_NoteExpectation = tuple[str, int, list[tuple[str, str, int, int, str]]]


def _note_expectation(
    repo_root: Path,
    project: Path,
    relative: str,
) -> _NoteExpectation:
    path = Path(relative)
    if (
        path.is_absolute()
        or ".." in path.parts
        or path.parts[:-1] != ("context", "knowledge", "notes")
        or path.suffix != ".json"
    ):
        raise ValueError("index: chemin de note invalide")
    note = project / path
    if any(part.is_symlink() for part in (note, *note.parents)):
        raise ValueError("index: note liée")
    policy = _policy(repo_root)
    limits = dict(policy["limits"])
    if note.stat().st_size > int(limits["max_file_bytes"]):
        raise ValueError("index: note trop volumineuse")
    metadata = {**_note_metadata(read_json(note), policy), "path": relative}
    representation_sha, provenance = _document_provenance(
        project,
        note,
        relative,
        metadata,
    )
    digest = _document_digest(limits, provenance, representation_sha)
    text = str(metadata["title"]) + "\n" + str(metadata["text"])
    if not text.strip() or len(text) > int(limits["max_total_chars"]):
        raise ValueError("index: texte de note invalide")
    rows = _document_rows(text, relative, provenance, limits)
    if len(rows) > int(limits["max_chunks"]):
        raise ValueError("index: trop de chunks de note")
    return digest, len(text), rows


def build_index(repo_root: Path, project: Path) -> dict[str, Any]:
    if validate_input_integrity(project):
        raise ValueError("index: intégrité des entrées invalide")
    assert_no_symlinks(project, label="projet à indexer")
    limits = dict(_policy(repo_root)["limits"])
    path = _database(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    skipped: list[dict[str, str]] = []
    changed, total, chunks = 0, 0, 0
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS documents "
            "(path TEXT PRIMARY KEY, digest TEXT, chars INTEGER DEFAULT 0)"
        )
        if "chars" not in {row[1] for row in db.execute("PRAGMA table_info(documents)")}:
            db.execute("ALTER TABLE documents ADD COLUMN chars INTEGER DEFAULT 0")
        db.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5("
            "text, path UNINDEXED, page UNINDEXED, line UNINDEXED, metadata UNINDEXED)"
        )
        seen: set[str] = set()
        for number, (source, kind, metadata) in enumerate(_documents(project, repo_root)):
            relative = str(metadata["path"])
            if number >= int(limits["max_documents"]) or source.stat().st_size > int(
                limits["max_file_bytes"]
            ):
                skipped.append({"path": relative, "reason": "limite documentaire"})
                continue
            representation_sha, provenance = _document_provenance(
                project,
                source,
                relative,
                metadata,
            )
            digest = _document_digest(limits, provenance, representation_sha)
            previous = db.execute(
                "SELECT digest,chars FROM documents WHERE path=?", (relative,)
            ).fetchone()
            if previous and previous[0] == digest and previous[1] > 0:
                count = db.execute(
                    "SELECT count(*) FROM chunks WHERE path=?", (relative,)
                ).fetchone()[0]
                size = previous[1]
                if chunks + count <= int(limits["max_chunks"]) and total + size <= int(
                    limits["max_total_chars"]
                ):
                    chunks += count
                    total += size
                    seen.add(relative)
                    continue
            try:
                text = (
                    (str(metadata["title"]) + "\n" + str(metadata["text"]))
                    if kind == "note"
                    else _extract(source, kind, limits)
                )
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                skipped.append({"path": relative, "reason": str(exc)})
                continue
            if not text.strip() or total + len(text) > int(limits["max_total_chars"]):
                skipped.append({"path": relative, "reason": "texte vide ou limite totale atteinte"})
                continue
            total += len(text)
            rows = _document_rows(text, relative, provenance, limits)
            if chunks + len(rows) > int(limits["max_chunks"]):
                skipped.append({"path": relative, "reason": "limite de passages atteinte"})
                continue
            chunks += len(rows)
            seen.add(relative)
            db.execute("DELETE FROM chunks WHERE path=?", (relative,))
            db.executemany("INSERT INTO chunks(text,path,page,line,metadata) VALUES(?,?,?,?,?)", rows)
            db.execute(
                "INSERT OR REPLACE INTO documents VALUES(?,?,?)", (relative, digest, len(text))
            )
            changed += 1
        for (relative,) in db.execute("SELECT path FROM documents").fetchall():
            if relative not in seen:
                db.execute("DELETE FROM chunks WHERE path=?", (relative,))
                db.execute("DELETE FROM documents WHERE path=?", (relative,))
    report = {
        "indexed_at": now(),
        "documents": len(seen),
        "chunks": chunks,
        "changed": changed,
        "skipped": skipped,
        "backend": "sqlite-fts5",
        "limitations": "Recherche textuelle; PDF limité à 20 pages, sans OCR. "
        "Ne remplace pas la couverture d’analyse.",
    }
    write_json(path.parent / "index-status.json", report)
    return report


def _verified_pair(
    project: Path, relative: str, source_sha: str, representation: str, representation_sha: str,
) -> bool:
    """Revalidate the exact original and indexed representation, without following links."""
    for name, digest in dict.fromkeys(((relative, source_sha), (representation, representation_sha))):
        path = Path(name)
        if not name or path.is_absolute() or ".." in path.parts:
            return False
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            return False
        target = project / path
        if any(part.is_symlink() for part in (target, *target.parents)):
            return False
        try:
            if not target.is_file() or sha256_file(target) != digest:
                return False
        except OSError:
            return False
    return True


def note_indexed(repo_root: Path, project: Path, note: Path) -> bool:
    try:
        relative = note.relative_to(project).as_posix()
        digest, chars, expected_rows = _note_expectation(repo_root, project, relative)
        path = _database(project)
        if not path.is_file():
            return False
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            document = db.execute(
                "SELECT digest,chars FROM documents WHERE path=?",
                (relative,),
            ).fetchone()
            rows = db.execute(
                "SELECT text,path,page,line,metadata FROM chunks WHERE path=? ORDER BY rowid",
                (relative,),
            ).fetchall()
        return document == (digest, chars) and rows == expected_rows
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error):
        return False


def _overlap(first: tuple[Any, ...], second: tuple[Any, ...]) -> bool:
    if first[1:3] != second[1:3]:
        return False
    a = int(json.loads(first[4])["start_char"])
    b = int(json.loads(second[4])["start_char"])
    return a < b + len(second[0]) and b < a + len(first[0])


def search(
    repo_root: Path, project: Path, query: str, *,
    excluded_prefixes: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    path = _database(project)
    if not path.is_file():
        return []
    limits = _policy(repo_root)["limits"]
    # Treat query syntax as words, never as SQL or FTS operators.
    stop = {"les", "des", "une", "pour", "dans", "avec", "sur", "que", "qui", "the", "and"}
    terms = list(dict.fromkeys(
        word
        for word in re.findall(r"[^\W_]+", query[:2000].casefold())
        if len(word) > 2 and word not in stop
    ))[:12]
    if not terms:
        return []
    match = " OR ".join('"' + term + '"' for term in terms)
    max_results = int(limits["max_results"])
    # BM25 alone can return four near-identical passages from one document and
    # hide a second relevant Terraform/Ansible file. Fetch bounded candidates,
    # then prefer one passage per source before filling spare slots by rank.
    candidates = min(128, max_results * 16)
    # The exclusion must happen BEFORE LIMIT. Otherwise hundreds of chunks
    # from an obsolete GitHub intake can exhaust the candidates and hide Notion.
    if len(excluded_prefixes) > 20 or any(
        not prefix or len(prefix) > 240 for prefix in excluded_prefixes
    ):
        raise ValueError("préfixes d'exclusion documentaire hors limites")
    exclusion = "".join(" AND substr(path, 1, ?) <> ?" for _ in excluded_prefixes)
    args: list[Any] = [match]
    for prefix in excluded_prefixes:
        args.extend((len(prefix), prefix))
    args.append(candidates)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        rows = db.execute(
            "SELECT text,path,page,line,metadata FROM chunks WHERE chunks MATCH ? "
            + exclusion + " ORDER BY bm25(chunks), path, page, line LIMIT ?",
            args,
        ).fetchall()
        note_documents = {
            relative: db.execute(
                "SELECT digest,chars FROM documents WHERE path=?",
                (relative,),
            ).fetchone()
            for relative in {
                str(row[1]) for row in rows
                if str(row[1]).startswith("context/knowledge/notes/")
            }
        }
    # Old indexes and modified/deleted sources must not produce unverified citations.
    # Check each file at most once per retrieval, before choosing the ranked passages.
    checked: dict[tuple[str, str, str, str], bool] = {}
    note_expectations: dict[str, _NoteExpectation | None] = {}
    verified = []
    for row in rows:
        relative = str(row[1])
        if relative.startswith(excluded_prefixes):
            continue  # A newer approved GitHub SHA supersedes this initial intake source.
        meta = json.loads(row[4])
        if relative.startswith("context/knowledge/notes/"):
            if relative not in note_expectations:
                try:
                    note_expectations[relative] = _note_expectation(
                        repo_root,
                        project,
                        relative,
                    )
                except (OSError, KeyError, TypeError, ValueError, sqlite3.Error):
                    note_expectations[relative] = None
            expectation = note_expectations[relative]
            if (
                expectation is not None
                and note_documents.get(relative) == expectation[:2]
                and tuple(row) in expectation[2]
                and type(meta.get("start_char")) is int
            ):
                verified.append(row)
            continue
        key = (
            relative, str(meta.get("source_sha256", "")),
            str(meta.get("representation_path", "")), str(meta.get("representation_sha256", "")),
        )
        if key not in checked:
            checked[key] = _verified_pair(project, *key)
        if checked[key] and type(meta.get("start_char")) is int:
            verified.append(row)
    rows = verified
    preferred: list[tuple[Any, ...]] = []
    selected_indexes: set[int] = set()
    seen_sources: set[str] = set()
    for index, row in enumerate(rows):
        source = str(row[1])
        if source in seen_sources:
            continue
        preferred.append(row)
        selected_indexes.add(index)
        seen_sources.add(source)
        if len(preferred) == max_results:
            break
    if len(preferred) < max_results:
        # Prefer non-overlapping passages from the same page; do not spend a slot
        # repeating the sliding-window overlap when a distinct passage is available.
        for avoid_overlap in (True, False):
            for index, row in enumerate(rows):
                if index in selected_indexes:
                    continue
                if avoid_overlap and any(_overlap(row, other) for other in preferred):
                    continue
                preferred.append(row)
                selected_indexes.add(index)
                if len(preferred) == max_results:
                    break
            if len(preferred) == max_results:
                break
    hits: list[dict[str, Any]] = []
    remaining = int(limits["max_result_chars"])
    for text, relative, page, line, raw in preferred:
        metadata = json.loads(raw)
        expiry = metadata.get("expires_at")
        stale = bool(expiry and datetime.fromisoformat(expiry) < datetime.now(UTC))
        excerpt = str(text)[:remaining]
        if not excerpt:
            break
        remaining -= len(excerpt)
        hit = {
            "path": relative,
            "page": page,
            "line": line,
            "text": excerpt,
            "source_sha256": metadata["source_sha256"],
            "representation_path": metadata["representation_path"],
            "representation_sha256": metadata["representation_sha256"],
            "start_char": metadata["start_char"],
            "excerpt_sha256": hashlib.sha256(excerpt.encode()).hexdigest(),
            "kind": metadata.get("kind", "source"),
            "title": metadata.get("title", ""),
            "stale": stale,
            "sources": metadata.get("sources", []),
        }
        if "research_coverage" in metadata:
            hit["research_coverage"] = metadata["research_coverage"]
        if "research_independence" in metadata:
            hit["research_independence"] = metadata["research_independence"]
        if "research_contradictions" in metadata:
            hit["research_contradictions"] = metadata["research_contradictions"]
        if "research_call_budget" in metadata:
            hit["research_call_budget"] = metadata["research_call_budget"]
        hits.append(hit)
    return hits
