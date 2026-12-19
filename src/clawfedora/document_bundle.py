"""Deterministic, offline export of reviewed Markdown sections.

A human-only CLI: no agent tool, no network, no shell execution.

* ``--plan``: the sectioned edition of G03-2 (``document_assembly``): stable section
  identifiers, resume, approval bound to the edition, one-step publication of an
  edition directory, its own measured limits (192 000 bytes).
* ``--part``: the historical flat mode, kept byte for byte: sections joined by a rule,
  files published one by one next to each other, 60 000 bytes.
* ``--spec``, ``--deck``, ``--workbook``: structured sources, flat files.
* ``--verify``: offline check of a delivery; ``--clean``: interrupted preparations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import stat
import tempfile
from pathlib import Path
from typing import Any

from clawfedora import document_limits
from clawfedora.document_exports import export
from clawfedora.document_media import load_figures, source_archive
from clawfedora.document_premium import PRINT_FORMATS, render_validated
from clawfedora.document_spec import canonical_bytes, normalize
from clawfedora.presentation_documents import MAX_DECK_BYTES, normalize_deck, render_validated_deck
from clawfedora.presentation_pdf import convert_generated_deck
from clawfedora.spreadsheet_documents import (
    MAX_SHEET_BYTES,
    normalize_workbook,
    render_validated_workbook,
)

MAX_PARTS = document_limits.SECTION_MAX_PARTS
MAX_PART_BYTES = document_limits.SECTION_BYTES
MAX_COMBINED_BYTES = document_limits.DOCUMENT_SOURCE_BYTES
_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")


def _regular_private_source(path: Path) -> tuple[str, bytes]:
    """Text and raw bytes of one section, from a single bounded read (F15, G03-2).

    The hash in the manifest is computed on these very bytes: a file changed after
    the read cannot be declared in place of what was assembled. Symbolic links and
    non-regular files are refused; the text is decoded as before (universal line
    endings, trailing whitespace removed), so flat bundles keep their bytes.
    """
    from clawfedora.document_assembly import _read_regular

    if path.suffix.lower() != ".md":
        raise ValueError("section Markdown .md régulière requise")
    if any(segment.is_symlink() for segment in (path, *path.parents)):
        raise ValueError("lien symbolique dans le chemin d'une section")
    try:
        raw = _read_regular(path, MAX_PART_BYTES, "section")
    except ValueError as exc:
        raise ValueError(
            "section absente, non régulière ou dépassant 12 000 octets"
        ) from exc
    try:
        value = raw.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ValueError("Markdown non UTF-8") from exc
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    if not value.strip() or "\x00" in value:
        raise ValueError("section Markdown vide, binaire ou trop grande")
    return value.rstrip(), raw


def assemble(parts: list[Path]) -> tuple[str, list[dict[str, str]]]:
    if not 1 <= len(parts) <= MAX_PARTS:
        raise ValueError("entre 1 et 16 sections Markdown requises")
    if len({str(p.absolute()) for p in parts}) != len(parts):
        raise ValueError("section Markdown répétée")
    chunks: list[str] = []
    sources: list[dict[str, str]] = []
    for part in parts:
        text, raw = _regular_private_source(part)
        chunks.append(text)
        sources.append({"name": part.name, "sha256": hashlib.sha256(raw).hexdigest()})
    joined = "\n\n---\n\n".join(chunks) + "\n"
    if len(joined.encode()) > MAX_COMBINED_BYTES:
        raise ValueError(
            "document combiné au-delà de 60 000 octets ; pour un dossier plus long, "
            "utiliser le parcours sectionné --plan (192 000 octets, voir "
            "docs/ASSEMBLAGE_DOCUMENTS.md)"
        )
    return joined, sources


def _destination(directory: Path, name: str) -> Path:
    if not _NAME.fullmatch(name):
        raise ValueError("nom d'export invalide")
    if not directory.is_dir():
        raise ValueError("dossier de destination existant requis")
    for parent in (directory, *directory.parents):
        if parent.is_symlink():
            raise ValueError("destination liée interdite")
    if not stat.S_ISDIR(directory.stat().st_mode):
        raise ValueError("destination non régulière")
    return directory


def build_bundle(parts: list[Path], dest: Path, name: str, *, apply: bool = False) -> dict[str, Any]:
    destination = _destination(dest, name)
    source, sources = assemble(parts)
    result = {
        f"{name}.md": source.encode("utf-8"),
        f"{name}.pdf": export(source, "pdf"),
        f"{name}.docx": export(source, "docx"),
        f"{name}.odt": export(source, "odt"),
    }
    hashes = {file: hashlib.sha256(data).hexdigest() for file, data in result.items()}
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "name": name,
        "sources": sources,
        "exports": hashes,
        "provenance": "offline-reviewed-markdown-sections",
        "scope": "not-proof-of-technical-correctness",
    }
    return _publish_bundle(destination, name, result, manifest, apply=apply)


def build_spec_bundle(
    source: Path, dest: Path, name: str, *, apply: bool = False,
    media_dir: Path | None = None,
) -> dict[str, Any]:
    destination = _destination(dest, name)
    if source.suffix.lower() != ".json" or not source.is_file() or any(
        p.is_symlink() for p in (source, *source.parents)
    ):
        raise ValueError("source JSON régulière non liée requise")
    if source.stat().st_size > MAX_COMBINED_BYTES:
        raise ValueError("source JSON hors limites")
    with source.open("rb") as handle:
        raw = handle.read(MAX_COMBINED_BYTES + 1)
    if len(raw) > MAX_COMBINED_BYTES:
        raise ValueError("source JSON hors limites")
    spec = normalize(raw.decode("utf-8"))
    canonical = canonical_bytes(spec)
    figures, originals = load_figures(spec, media_dir)
    result = {f"{name}.json": canonical}
    if originals:
        result[f"{name}.media.zip"] = source_archive(originals)
    for kind in sorted(PRINT_FORMATS):
        result[f"{name}.{kind}"] = render_validated(spec, kind, figures)
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "name": name,
        "document_id": spec["document_id"],
        "source_sha256": hashlib.sha256(canonical).hexdigest(),
        "exports": {file: hashlib.sha256(data).hexdigest() for file, data in result.items()},
        "provenance": "offline-structured-document-v1",
        "source_bytes_verified": False,
        "media_sha256": {path: hashlib.sha256(data).hexdigest()
                         for path, data in sorted(originals.items())},
        "visual_qualification": False,
        "publication_approved": False,
    }
    return _publish_bundle(destination, name, result, manifest, apply=apply)


def build_deck_bundle(
    source: Path, dest: Path, name: str, *, apply: bool = False,
    media_dir: Path | None = None, include_pdf: bool = False,
) -> dict[str, Any]:
    destination = _destination(dest, name)
    if source.suffix.lower() != ".json" or not source.is_file() or any(
        p.is_symlink() for p in (source, *source.parents)
    ):
        raise ValueError("source présentation JSON régulière non liée requise")
    if source.stat().st_size > MAX_DECK_BYTES:
        raise ValueError("source présentation hors limites")
    with source.open("rb") as handle:
        raw = handle.read(MAX_DECK_BYTES + 1)
    if len(raw) > MAX_DECK_BYTES:
        raise ValueError("source présentation hors limites")
    deck = normalize_deck(raw.decode("utf-8"))
    canonical = canonical_bytes(deck)
    figures, originals = load_figures(deck["document"], media_dir)
    result = {
        f"{name}.json": canonical,
        f"{name}.pptx": render_validated_deck(deck, figures),
    }
    pdf_receipt = None
    if include_pdf:
        pdf_data, pdf_receipt = convert_generated_deck(result[f"{name}.pptx"], deck)
        result[f"{name}.pdf"] = pdf_data
    if originals:
        result[f"{name}.media.zip"] = source_archive(originals)
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "name": name,
        "document_id": deck["document"]["document_id"],
        "source_sha256": hashlib.sha256(canonical).hexdigest(),
        "exports": {file: hashlib.sha256(data).hexdigest() for file, data in result.items()},
        "provenance": "offline-presentation-v1",
        "source_bytes_verified": False,
        "media_sha256": {path: hashlib.sha256(data).hexdigest()
                         for path, data in sorted(originals.items())},
        "visual_qualification": False,
        "publication_approved": False,
    }
    if pdf_receipt is not None:
        manifest["pdf_conversion"] = pdf_receipt
    return _publish_bundle(destination, name, result, manifest, apply=apply)


def build_workbook_bundle(
    source: Path, dest: Path, name: str, *, apply: bool = False,
) -> dict[str, Any]:
    destination = _destination(dest, name)
    if source.suffix.lower() != ".json" or not source.is_file() or any(
        p.is_symlink() for p in (source, *source.parents)
    ):
        raise ValueError("source classeur JSON régulière non liée requise")
    if source.stat().st_size > MAX_SHEET_BYTES:
        raise ValueError("source classeur hors limites")
    with source.open("rb") as handle:
        raw = handle.read(MAX_SHEET_BYTES + 1)
    if len(raw) > MAX_SHEET_BYTES:
        raise ValueError("source classeur hors limites")
    workbook = normalize_workbook(raw.decode("utf-8"))
    canonical = canonical_bytes(workbook)
    payload, receipt = render_validated_workbook(workbook)
    result = {f"{name}.json": canonical, f"{name}.xlsx": payload}
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "name": name,
        "document_id": workbook["document"]["document_id"],
        "source_sha256": hashlib.sha256(canonical).hexdigest(),
        "exports": {file: hashlib.sha256(data).hexdigest() for file, data in result.items()},
        "provenance": "offline-workbook-v1",
        "calculation_receipt": receipt,
        "source_bytes_verified": False,
        "visual_qualification": False,
        "publication_approved": False,
    }
    return _publish_bundle(destination, name, result, manifest, apply=apply)


def _publish_bundle(
    destination: Path, name: str, result: dict[str, bytes],
    manifest: dict[str, Any], *, apply: bool,
) -> dict[str, Any]:
    result[f"{name}.manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    # Fail before writing a byte if even one target exists or is a link.
    if any((destination / fname).exists() or (destination / fname).is_symlink()
           for fname in result):
        raise ValueError("un fichier de destination existe déjà : export non modifié")
    if not apply:
        return {"dry_run": True, **manifest, "files": sorted(result)}
    staged: list[Path] = []
    written: list[tuple[Path, int]] = []
    try:
        for _fname, data in result.items():
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=destination, prefix=".clawfedora-bundle-",
                delete=False,
            ) as handle:
                temp = Path(handle.name)
                staged.append(temp)
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        for (fname, _data), temp in zip(result.items(), staged, strict=True):
            target = destination / fname
            # Hardlink creation is no-clobber (unlike os.replace). The target is
            # recorded first, with the inode of our private copy: an interruption
            # right after the link still withdraws it, and a file of the same name
            # that is not ours (another inode) is never touched.
            written.append((target, os.stat(temp).st_ino))
            os.link(temp, target, follow_symlinks=False)
    except BaseException:
        # Error, Ctrl-C or SIGTERM: withdraw what this call linked, and only that
        # (same inode as its private copy), so no foreign file is ever removed. Files
        # appear one by one: a reader may see a partial set while this runs, and a
        # killed process can leave one; the sectioned mode (--plan) has neither.
        for created, inode in written:
            try:
                if os.lstat(created).st_ino == inode:
                    created.unlink()
            except FileNotFoundError:
                pass
        raise
    finally:
        for temp in staged:
            temp.unlink(missing_ok=True)
    return {"dry_run": False, **manifest, "files": sorted(result)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assembler des sections Markdown validées")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--plan", type=Path, help="plan JSON d'une édition sectionnée")
    inputs.add_argument("--part", type=Path, action="append")
    inputs.add_argument("--spec", type=Path)
    inputs.add_argument("--deck", type=Path)
    inputs.add_argument("--workbook", type=Path)
    inputs.add_argument("--verify", type=Path, help="vérifier une livraison (hors ligne)")
    inputs.add_argument("--clean", action="store_true",
                        help="retirer les préparations interrompues de --output-dir")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--media-dir", type=Path)
    parser.add_argument("--pdf", action="store_true", help="convertir le PPTX localement")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--approve", help="identifiant de l'édition relue (--plan)")
    parser.add_argument("--state-dir", type=Path, help="état de reprise privé (--plan)")
    parser.add_argument("--formats", default="pdf,docx,odt",
                        help="formats imprimés de l'édition (--plan) ; md toujours")
    parser.add_argument("--rebuild", action="store_true",
                        help="avec --verify : reconstruire en mémoire et comparer")
    args = parser.parse_args(argv)
    previous = signal.getsignal(signal.SIGTERM)

    def terminated(_signum: int, _frame: object) -> None:
        from clawfedora.document_assembly import Interrupted

        raise Interrupted

    signal.signal(signal.SIGTERM, terminated)
    try:
        return _run(parser, args)
    except KeyboardInterrupt:
        parser.exit(130, "EXPORT_INTERRUPTED: Ctrl-C ; aucune édition incomplète publiée\n")
    except BaseException as exc:
        from clawfedora.document_assembly import Interrupted

        if isinstance(exc, Interrupted):
            parser.exit(143, "EXPORT_INTERRUPTED: SIGTERM ; aucune édition incomplète publiée\n")
        raise
    finally:
        signal.signal(signal.SIGTERM, previous)
    return 0


def _run(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    from clawfedora import document_assembly

    if args.verify is not None:
        verdict = document_assembly.verify_delivery(args.verify, rebuild=args.rebuild)
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
        return 0 if verdict["ok"] else 1
    if args.output_dir is None or (args.name is None and not args.clean):
        parser.error("--output-dir et --name requis")
    try:
        if args.clean:
            report = document_assembly.clean(args.output_dir, args.name)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.plan is not None:
            if args.media_dir is not None or args.pdf:
                raise ValueError("--media-dir et --pdf ne s'appliquent pas à --plan")
            formats = tuple(f for f in args.formats.split(",") if f)
            if not formats or len(set(formats)) != len(formats) or (
                set(formats) - set(document_assembly.PRINT_KINDS)
            ):
                raise ValueError("--formats : liste de pdf, docx, odt sans répétition")
            ordered = tuple(k for k in document_assembly.PRINT_KINDS if k in formats)
            report = document_assembly.run_plan(
                args.plan, args.output_dir, args.name, apply=args.apply,
                approve=args.approve, formats=ordered, state_dir=args.state_dir,
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.approve is not None or args.state_dir is not None:
            raise ValueError("--approve et --state-dir s'appliquent à --plan")
        if args.pdf and args.deck is None:
            raise ValueError("--pdf nécessite --deck")
        if args.workbook is not None:
            if args.media_dir is not None:
                raise ValueError("--media-dir nécessite --spec ou --deck")
            report = build_workbook_bundle(
                args.workbook, args.output_dir, args.name, apply=args.apply,
            )
        elif args.deck is not None:
            report = build_deck_bundle(
                args.deck, args.output_dir, args.name, apply=args.apply,
                media_dir=args.media_dir, include_pdf=args.pdf,
            )
        elif args.spec is not None:
            report = build_spec_bundle(
                args.spec, args.output_dir, args.name, apply=args.apply, media_dir=args.media_dir,
            )
        else:
            if args.media_dir is not None:
                raise ValueError("--media-dir nécessite --spec ou --deck")
            report = build_bundle(args.part, args.output_dir, args.name, apply=args.apply)
    except (ValueError, OSError) as exc:
        detail = getattr(exc, "report", None)
        if detail:
            print(json.dumps({"sections": detail}, ensure_ascii=False, indent=2))
        parser.exit(2, f"EXPORT_REFUSED: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
