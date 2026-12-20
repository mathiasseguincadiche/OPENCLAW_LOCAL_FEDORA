"""Sectioned Markdown edition: plan, provenance, one rendering, resume, publication (G03-2).

A human-only path of ``clawfedora-doc-bundle --plan``: no agent tool, no network, no
external process. Its stages, each refused with the section concerned:

1. **Plan** — a JSON file names the document and lists its sections in order, each
   with a stable identifier (``id``) distinct from its file and its title.
2. **Sections** — each file is opened once, without following links, and its bytes
   are read once within the SECTION limit. The SHA-256 of these raw bytes, their
   decoded and normalized text (line endings, final blank lines, byte-order mark)
   and the assembled source all come from that single read.
3. **Boundaries** — a section must not run into the next one (unclosed code fence,
   list, table or paragraph continued): it would change the next section's meaning.
4. **One edition** — the sections are parsed as one document: one title, one table
   of contents (G03-1b rule), continuous pages, nested bookmarks. Heading identifiers
   do not depend on the order of the sections, and a link that could designate two
   sections is refused instead of being redirected.
5. **Resume** — a private state, apart from the deliverables, keeps each section's
   validation and the rendered files of the last edition. Unchanged sections are
   reused; any change of a section, of the order, of the parameters or of the engine
   gives a new edition, rendered again in full.
6. **Approval** — the dry run shows an edition identifier; ``--apply`` publishes only
   with ``--approve`` naming that same edition. Changed sources need a new review.
7. **Publication** — the whole edition is prepared in a private directory next to the
   destination, checked, then renamed in one step without replacing anything
   (``renameat2(RENAME_NOREPLACE)``). Either the edition directory exists, complete,
   or it does not; an interruption leaves at most a hidden, private preparation
   directory, reported and removable with ``--clean``.
8. **Verification** — ``--verify`` rereads a delivery offline: missing, extra or
   modified file, incompatible version, and optionally a rebuild from the embedded
   sources with the same engine. It never regenerates a delivery.

A hash identifies bytes; it never proves the quality or the correctness of a text.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from clawfedora import document_limits as L
from clawfedora.document_limits import LINK, SIZE, STRUCTURE, RenderRefused

PLAN_VERSION = "1.0.0"
STATE_SCHEMA = "clawfedora.assembly-state"
STATE_VERSION = "1.0.0"
MANIFEST_VERSION = "2.0.0"
MANIFEST_KIND = "sectioned-markdown-edition"
# Changes whenever the rendering of a sectioned edition intentionally changes bytes.
RENDER_PROFILE = "g03-2.1"
PRINT_KINDS = ("pdf", "docx", "odt")
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
_STAGE = ".clawfedora-edition-"
_SENTINEL = "clawfedora-fin-de-section"
# mkdtemp: prefix, then eight characters from [a-z0-9_].
_STAGE_PATTERN = (
    re.escape(_STAGE) + r"(?P<name>[A-Za-z0-9][A-Za-z0-9_-]{0,63}?)-(?P<pid>\d+)-[a-z0-9_]{8}"
)


class Interrupted(BaseException):
    """SIGTERM turned into an exception, so that private files are removed."""


# --- Plan --------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    base: Path
    document_id: str
    title: str
    language: str
    toc: str
    sections: tuple[tuple[str, str], ...]  # (id, path relative to the plan, POSIX)


def _no_symlink(path: Path, what: str) -> None:
    for segment in (path, *path.parents):
        if segment.is_symlink():
            raise ValueError(f"{what} : lien symbolique dans le chemin ({segment.name})")


def _read_regular(path: Path, limit: int, what: str) -> bytes:
    """One bounded read of a regular file opened without following a final link."""
    _no_symlink(path, what)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError(f"{what} : fichier absent ou illisible ({path.name})") from exc
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{what} : fichier non régulier ({path.name})")
        with os.fdopen(os.dup(descriptor), "rb") as handle:
            data = handle.read(limit + 1)
    finally:
        os.close(descriptor)
    if len(data) > limit:
        raise ValueError(f"{what} : {path.name} dépasse {limit} octets")
    return data


def _strict_json(data: bytes, what: str) -> Any:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in items]
        if len(keys) != len(set(keys)):
            raise ValueError(f"{what} : clé JSON dupliquée")
        return dict(items)

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f"{what} : JSON UTF-8 invalide") from exc


def _relative(value: object, plan_dir: Path) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError("plan : chemin de section invalide")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".md" or (
        path.as_posix() != value or value.startswith("./")
    ):
        raise ValueError(
            f"plan : chemin « {value} » refusé ; chemin relatif au plan, sans « .. », "
            "fichier .md"
        )
    return value


def read_plan(path: Path) -> Plan:
    """The plan: ordered sections with stable identifiers, title, language, contents."""
    if path.suffix.lower() != ".json":
        raise ValueError("plan : fichier .json requis")
    raw = _strict_json(_read_regular(path, L.ASSEMBLY_PLAN_BYTES, "plan"), "plan")
    return _parse_plan(path, raw)


def _parse_plan(path: Path, raw: Any) -> Plan:
    allowed = {"schema_version", "document_id", "title", "language", "toc", "sections"}
    if not isinstance(raw, dict) or not {"schema_version", "document_id", "sections"} <= set(
        raw
    ) or set(raw) - allowed:
        raise ValueError(
            "plan : champs schema_version, document_id et sections requis ; title, "
            "language et toc facultatifs ; aucun autre champ"
        )
    if raw["schema_version"] != PLAN_VERSION:
        raise ValueError(f"plan : version {raw['schema_version']!r} inconnue ({PLAN_VERSION})")
    document_id = raw["document_id"]
    if not isinstance(document_id, str) or not _ID.fullmatch(document_id):
        raise ValueError("plan : document_id en minuscules, chiffres et tirets (48 au plus)")
    title = raw.get("title", "")
    if not isinstance(title, str) or len(title) > 180 or (
        title != " ".join(title.split())
    ):
        raise ValueError("plan : titre d'une ligne, 180 caractères au plus")
    language = raw.get("language", "")
    if language not in {"", "fr", "en"}:
        raise ValueError("plan : langue fr ou en")
    toc = raw.get("toc", "auto")
    if toc not in {"auto", "always", "never"}:
        raise ValueError("plan : toc auto, always ou never")
    entries = raw["sections"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= L.ASSEMBLY_SECTIONS:
        raise ValueError(f"plan : 1 à {L.ASSEMBLY_SECTIONS} sections")
    sections: list[tuple[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"id", "path"}:
            raise ValueError("plan : chaque section a exactement id et path")
        identifier = entry["id"]
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
            raise ValueError(
                f"plan : identifiant de section {identifier!r} invalide (minuscules, "
                "chiffres, tirets)"
            )
        sections.append((identifier, _relative(entry["path"], path.parent)))
    ids = [identifier for identifier, _ in sections]
    if len(set(ids)) != len(ids):
        duplicated = sorted({i for i in ids if ids.count(i) > 1})
        raise ValueError(f"plan : identifiant de section répété ({', '.join(duplicated)})")
    paths = [relative for _, relative in sections]
    if len(set(paths)) != len(paths):
        raise ValueError("plan : un même fichier est listé deux fois")
    return Plan(path.parent, document_id, title, language, toc, tuple(sections))


# --- Sections ----------------------------------------------------------------------


@dataclass(frozen=True)
class Section:
    id: str
    path: str
    raw: bytes
    raw_sha256: str
    text: str  # normalized: LF endings, no byte-order mark, no trailing blank line
    normalized_sha256: str
    line_endings: str
    bom: bool


def normalize(raw: bytes, label: str) -> tuple[str, str, bool]:
    """Decode the bytes read once; return (text, line endings found, byte-order mark).

    Kept: every character, trailing spaces of a line (a Markdown hard break), tabs.
    Changed, and recorded: CRLF or CR become LF; a UTF-8 byte-order mark is removed
    (it would hide a first-line heading); blank lines at the end are removed.
    """
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ValueError(f"section « {label} » : Markdown non UTF-8") from exc
    bom = text.startswith("\ufeff")
    text = text.removeprefix("\ufeff")
    if "\x00" in text:
        raise ValueError(f"section « {label} » : caractère NUL (fichier binaire ?)")
    crlf = text.count("\r\n")
    cr = text.count("\r") - crlf
    lf = text.count("\n") - crlf
    endings = "mixed" if sum(map(bool, (crlf, cr, lf))) > 1 else (
        "crlf" if crlf else "cr" if cr else "lf"
    )
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        raise ValueError(f"section « {label} » : section vide")
    return "\n".join(lines) + "\n", endings, bom


def read_section(plan: Plan, identifier: str, relative: str) -> Section:
    raw = _read_regular(plan.base / relative, L.SECTION_BYTES, f"section « {identifier} »")
    text, endings, bom = normalize(raw, identifier)
    return Section(
        identifier, relative, raw, hashlib.sha256(raw).hexdigest(), text,
        hashlib.sha256(text.encode()).hexdigest(), endings, bom,
    )


_BLOCK_NAMES = {
    "fence": ("bloc de code non fermé", "ajouter la clôture ``` à la fin de la section"),
    "code_block": ("bloc de code indenté prolongé", "terminer par une ligne non indentée"),
    "bullet_list_open": ("liste prolongée", "terminer la liste ou commencer par un titre"),
    "ordered_list_open": ("liste prolongée", "terminer la liste ou commencer par un titre"),
    "table_open": ("tableau prolongé", "laisser une ligne vide après le tableau"),
    "blockquote_open": ("citation prolongée", "laisser une ligne vide après la citation"),
    "paragraph_open": ("paragraphe prolongé", "laisser une ligne vide entre les sections"),
}


def _top_blocks(markdown: str) -> Iterator[tuple[str, int, int]]:
    from markdown_it import MarkdownIt

    for token in MarkdownIt("commonmark", {"html": False}).enable("table").parse(markdown):
        if token.level == 0 and token.nesting >= 0 and token.map:
            yield token.type, token.map[0], token.map[1]


def check_boundaries(sections: list[Section], offset: int = 0) -> None:
    """A section must end where it ends: what follows it keeps its own meaning.

    Each section alone, followed by a sentinel paragraph, must leave the sentinel
    alone (an unclosed fence would swallow it); in the assembled source, no
    top-level block may start in one section and end in another.
    """
    for section in sections:
        probe = section.text + "\n" + _SENTINEL + "\n"
        sentinel_line = probe.count("\n") - 1
        last = list(_top_blocks(probe))[-1]
        if last[1] != sentinel_line:
            reason, fix = _BLOCK_NAMES.get(last[0], ("bloc prolongé", "le fermer"))
            raise RenderRefused(
                STRUCTURE,
                f"section « {section.id} » ({section.path}) : {reason} jusqu'à la "
                f"section suivante ; {fix}",
            )
    starts = []
    line = offset
    for section in sections:
        starts.append(line)
        line += section.text.count("\n") + 1  # the blank line between sections

    def owner(index: int) -> int:
        return max(i for i, start in enumerate(starts) if start <= index)

    joined = "\n" * offset + "\n".join(section.text for section in sections)
    for kind, first, end in _top_blocks(joined):
        if first < offset:
            continue
        a, b = owner(first), owner(max(first, end - 1))
        if a != b:
            reason, fix = _BLOCK_NAMES.get(kind, ("bloc prolongé", "le fermer"))
            raise RenderRefused(
                STRUCTURE,
                f"section « {sections[a].id} » : {reason} dans la section "
                f"« {sections[b].id} » ; {fix}",
            )


# --- Identifiers and links across sections -----------------------------------------


class SectionAnchors:
    """Heading identifiers that do not depend on the order of the sections.

    Within a section, identifiers follow the G03-1b rule (``objectif``,
    ``objectif-1``). An identifier found in one section only is used as is; found in
    several, it is qualified by the section in every one of them
    (``exploitation.objectif``), so moving a section never changes an identifier.
    The document title (plan) owns its identifier. A link must designate one heading:
    exact identifier, qualified identifier, or a single accent-free match; a target
    present in two sections is refused with the qualified choices.
    """

    def __init__(self, local: dict[str, list[tuple[str, str]]], title: tuple[str, str] | None):

        self.section = ""
        self.ids: list[str] = []
        self.texts: dict[str, str] = {}
        self.owner: dict[str, tuple[str, str]] = {}  # identifier -> (section, local)
        found: dict[str, int] = {}
        for headings in local.values():
            for local_id in {name for name, _text in headings}:
                found[local_id] = found.get(local_id, 0) + 1
        self._queue: dict[str, list[str]] = {}
        if title is not None:
            identifier, text = title
            self._add(identifier, text, "", identifier)
        for section, headings in local.items():
            queue = self._queue.setdefault(section, [])
            for local_id, text in headings:
                # Never depends on the order of the sections: only on where it occurs.
                taken = found[local_id] > 1 or (title is not None and local_id == title[0])
                identifier = f"{section}.{local_id}" if taken else local_id
                self._add(identifier, text, section, local_id)
                queue.append(identifier)

    def _add(self, identifier: str, text: str, section: str, local_id: str) -> None:
        if identifier in self.texts:
            raise RenderRefused(LINK, f"identifiant de titre « {identifier} » en double")
        self.ids.append(identifier)
        self.texts[identifier] = text
        self.owner[identifier] = (section, local_id)

    def allocate(self, _text: str) -> str:
        """Identifiers were fixed in __init__, in document order of each section."""
        return self._queue[self.section].pop(0)

    def resolve(self, target: str, label: str) -> str:
        from clawfedora.document_model import loose

        wanted = unquote(target)
        where = f"section « {self.section} » : lien « {label} » vers « #{wanted} »"
        if wanted in self.texts:
            return wanted
        if "." in wanted:
            section, local_id = wanted.split(".", 1)
            matches = [i for i, (s, loc) in self.owner.items()
                       if s == section and loose(loc) == loose(local_id)]
        else:
            matches = [i for i, (_s, loc) in self.owner.items() if loc == wanted]
            if not matches:
                matches = [i for i, (_s, loc) in self.owner.items()
                           if loose(loc) == loose(wanted) and loose(wanted)]
        if len(matches) == 1:
            return matches[0]
        if matches:
            shown = ", ".join(f"#{m} (« {self.texts[m]} »)" for m in matches[:6])
            raise RenderRefused(
                LINK,
                f"{where} : titre présent dans plusieurs sections ({shown}) ; écrire "
                "l'identifiant qualifié par la section",
            )
        import difflib

        close = difflib.get_close_matches(wanted, self.ids, n=3, cutoff=0.6)
        hint = (" Identifiants proches : " + ", ".join(f"#{c}" for c in close) + ".") if close else ""
        raise RenderRefused(LINK, f"{where} : aucun titre ne porte cet identifiant.{hint}")


def _escape_title(title: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", title)


@dataclass(frozen=True)
class Edition:
    plan: Plan
    sections: tuple[Section, ...]
    markdown: str
    parts: tuple[tuple[str, Any], ...]
    lines: tuple[tuple[int, int], ...]  # first and last line (from 1) of each section
    formats: tuple[str, ...]
    engine: dict[str, str]
    digest: str

    @property
    def edition_id(self) -> str:
        return self.digest[:16]


def assemble(plan: Plan, sections: list[Section]) -> tuple[str, list[tuple[str, Any]],
                                                           list[tuple[int, int]]]:
    """One Markdown source and one part model for the whole edition."""
    from clawfedora.document_exports import count_blocks, parse_blocks, resolve_links
    from clawfedora.document_model import Anchors, slug

    header = f"# {_escape_title(plan.title)}\n\n" if plan.title else ""
    offset = header.count("\n")
    check_boundaries(sections, offset)
    markdown = header + "\n".join(section.text for section in sections)
    if len(markdown.encode()) > L.ASSEMBLY_SOURCE_BYTES:
        raise RenderRefused(
            SIZE,
            f"édition assemblée de {len(markdown.encode())} octets, au-delà de "
            f"{L.ASSEMBLY_SOURCE_BYTES} ; publier le dossier en plusieurs éditions",
        )
    local: dict[str, list[tuple[str, str]]] = {}
    for section in sections:
        recorder = Anchors()
        parsed = parse_blocks(section.text, recorder)
        local[section.id] = [
            (identifier, recorder.texts[identifier]) for identifier in recorder.ids
        ]
        del parsed
    title = (slug(plan.title), plan.title) if plan.title else None
    anchors = SectionAnchors(local, title)
    parts: list[tuple[str, Any]] = []
    if title is not None:
        parts += [("anchor", title[0]), ("title", plan.title)]
    lines: list[tuple[int, int]] = []
    line = offset + 1
    for section in sections:
        anchors.section = section.id
        section_parts = parse_blocks(section.text, anchors)
        parts += resolve_links(section_parts, anchors)
        count = section.text.count("\n")
        lines.append((line, line + count - 1))
        line += count + 1
    count_blocks(parts, L.ASSEMBLY_BLOCKS)
    return markdown, parts, lines


def engine() -> dict[str, str]:
    """What the bytes of an edition depend on, besides its sources and parameters."""
    from importlib import metadata

    from clawfedora import __version__, document_fonts

    def version(name: str) -> str:
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return "absent"

    fonts = hashlib.sha256(
        "".join(digest for _file, digest in sorted(document_fonts.FONTS.values())).encode()
    ).hexdigest()
    return {
        "clawfedora": __version__, "render_profile": RENDER_PROFILE,
        "python": ".".join(map(str, sys.version_info[:2])),
        "reportlab": version("reportlab"), "python-docx": version("python-docx"),
        "markdown-it-py": version("markdown-it-py"), "fonts_sha256": fonts,
    }


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def edition_digest(plan: Plan, sections: list[Section], formats: tuple[str, ...],
                   fingerprint: dict[str, str]) -> str:
    return hashlib.sha256(_canonical({
        "manifest": MANIFEST_VERSION, "engine": fingerprint,
        "document_id": plan.document_id, "title": plan.title, "language": plan.language,
        "toc": plan.toc, "formats": list(formats),
        "sections": [[s.id, s.raw_sha256, s.normalized_sha256] for s in sections],
    })).hexdigest()


def build_edition(plan: Plan, sections: list[Section], formats: tuple[str, ...]) -> Edition:
    markdown, parts, lines = assemble(plan, sections)
    fingerprint = engine()
    return Edition(
        plan, tuple(sections), markdown, tuple(parts), tuple(lines), formats, fingerprint,
        edition_digest(plan, sections, formats, fingerprint),
    )


def render(edition: Edition, kind: str) -> bytes:
    from clawfedora.document_exports import render_print
    from clawfedora.document_model import document_title
    from clawfedora.document_pdf import locate_in
    from clawfedora.document_theme import DocumentTheme

    if kind == "md":
        return edition.markdown.encode()
    parts = list(edition.parts)
    theme = DocumentTheme.neutral(document_title(parts))
    if edition.plan.language:
        theme = replace(theme, language=edition.plan.language)
    locate = locate_in(edition.markdown)

    def where(character: str) -> str | None:
        found = locate(character)
        if found is None:
            return None
        line = int(found.split()[1].rstrip(","))
        for section, (first, last) in zip(edition.sections, edition.lines, strict=True):
            if first <= line <= last:
                return f"section « {section.id} », ligne {line - first + 1}"
        return found

    return render_print(
        parts, kind, theme, locate=where, toc=edition.plan.toc,
        max_pages=L.ASSEMBLY_PDF_PAGES,
    )


def section_check(section: Section, *, pdf: bool = True) -> dict[str, Any]:
    """What can be validated on a section alone (kept in the resume state).

    The glyph check of the embedded PDF font only applies when the PDF is asked for:
    DOCX and ODT keep every character (``--formats docx,odt``).
    """
    from clawfedora.document_exports import check_text, parse_blocks
    from clawfedora.document_model import Anchors
    from clawfedora.document_pdf import locate_in, require_glyphs

    check_boundaries([section])
    anchors = Anchors()
    parts = parse_blocks(section.text, anchors)
    check_text(parts)
    if pdf:
        locate = locate_in(section.text)
        require_glyphs(parts, locate=lambda c: f"section « {section.id} », {locate(c) or '?'}")
    return {"headings": len(anchors.ids), "blocks": sum(k != "anchor" for k, _ in parts),
            "pdf_glyphs": pdf}


# --- Private resume state ----------------------------------------------------------


def _private_dir(path: Path, what: str) -> Path:
    _no_symlink(path, what)
    if path.exists():
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"{what} : répertoire privé attendu ({path.name})")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError(f"{what} : répertoire {path.name} accessible à d'autres comptes")
        return path
    try:
        path.mkdir(mode=0o700, parents=False)
    except FileExistsError:
        if not path.is_dir() or path.is_symlink():
            raise ValueError(f"{what} : dossier privé attendu") from None
        return _private_dir(path, what)
    return path


def _write_private(path: Path, data: bytes) -> None:
    """Atomic replacement of one private file of the state (never a deliverable)."""
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=".tmp-", delete=False) as h:
        temporary = Path(h.name)
        try:
            os.fchmod(h.fileno(), 0o600)
            h.write(data)
            h.flush()
            os.fsync(h.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


@dataclass
class State:
    directory: Path
    data: dict[str, Any]
    notes: list[str]

    @property
    def path(self) -> Path:
        return self.directory / "state.json"

    def save(self) -> None:
        _write_private(self.path, _canonical(self.data) + b"\n")


@contextmanager
def _locked(directory: Path) -> Iterator[None]:
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _owned(directory: Path, identity: str) -> None:
    marker = directory / ".clawfedora-owner"
    expected = (identity + "\n").encode()
    if not any(directory.iterdir()):
        _write_new(marker, expected)
    elif _read_regular(marker, 256, "état privé non reconnu") != expected:
        raise ValueError("répertoire de travail étranger, choisir un dossier vide")


def _retire(state: State, record: dict[str, Any]) -> None:
    """Only retire the previous recorded cache, never scan neighbouring directories."""
    digest = record.get("digest")
    files = record.get("files")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        return
    old = state.directory / ("render-" + digest[:16])
    if not old.exists() or not isinstance(files, dict):
        return
    try:
        _no_symlink(old, "cache")
        marker = old / ".clawfedora-owner"
        if _read_regular(marker, 256, "cache") != (digest + "\n").encode():
            raise ValueError
        if not set(files) <= {"md", *PRINT_KINDS}:
            raise ValueError
        paths = {old / f"edition.{k}": v for k, v in files.items()}
        if set(old.iterdir()) != {marker, *paths}:
            raise ValueError
        for path, expected in paths.items():
            raw = _read_regular(path, 64 * 1024 * 1024, "cache")
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError
        for path in paths:
            path.unlink()
        marker.unlink()
        old.rmdir()
    except (ValueError, OSError):
        state.notes.append(f"cache {old.name} conservé : contenu non reconnu")


def open_state(directory: Path, document_id: str, fingerprint: dict[str, str]) -> State:
    """Load the state, or start a new one when it is absent, unreadable or foreign."""
    parent = _private_dir(directory.parent, "état de reprise")
    directory = _private_dir(parent / directory.name, "état de reprise")
    fresh = {
        "schema": STATE_SCHEMA, "schema_version": STATE_VERSION,
        "document_id": document_id, "engine": fingerprint, "sections": {}, "edition": None,
    }
    path = directory / "state.json"
    notes: list[str] = []
    if not path.exists():
        return State(directory, fresh, notes)
    try:
        data = _strict_json(_read_regular(path, L.ASSEMBLY_STATE_BYTES, "état"), "état")
        if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA or not isinstance(
            data.get("sections"), dict
        ):
            raise ValueError("schéma inconnu")
    except ValueError as exc:
        notes.append(f"état de reprise illisible ou tronqué ({exc}) : ignoré, recalcul complet")
        return State(directory, fresh, notes)
    cached = data.get("edition")
    if (not all(isinstance(v, dict) for v in data["sections"].values())
            or cached is not None and (not isinstance(cached, dict)
                                       or not isinstance(cached.get("files"), dict))):
        notes.append("état incomplet : recalcul complet")
        return State(directory, fresh, notes)
    if data.get("schema_version") != STATE_VERSION or data.get("document_id") != document_id:
        notes.append("état de reprise d'une autre version ou d'un autre document : ignoré")
        return State(directory, fresh, notes)
    if data.get("engine") != fingerprint:
        notes.append("moteur ou paramètres de rendu modifiés : validations recalculées")
        return State(directory, fresh, notes)
    return State(directory, data, notes)


def default_state_dir(plan_path: Path, plan: Plan) -> Path:
    return plan_path.parent / ".clawfedora-state" / plan.document_id


def validate_sections(plan: Plan, state: State, formats: tuple[str, ...] = PRINT_KINDS
                      ) -> tuple[list[Section], list[dict[str, Any]]]:
    """Read every section once; reuse what the state already validated for these bytes.

    The state is saved after each section, so an interruption keeps the work done.
    All sections are examined before a refusal, which lists each refused section.
    """
    sections: list[Section] = []
    report: list[dict[str, Any]] = []
    refused: list[str] = []
    known = state.data["sections"]
    for identifier in [i for i in known if i not in dict(plan.sections)]:
        report.append({"id": identifier, "action": "retirée du plan"})
        del known[identifier]
    for identifier, relative in plan.sections:
        entry: dict[str, Any] = {"id": identifier, "path": relative}
        try:
            section = read_section(plan, identifier, relative)
        except ValueError as exc:
            entry |= {"action": "refusée", "reason": str(exc)}
            refused.append(str(exc))
            report.append(entry)
            known.pop(identifier, None)
            state.save()
            continue
        entry["raw_sha256"] = section.raw_sha256
        previous = known.get(identifier)
        pdf = "pdf" in formats
        if previous and previous.get("raw_sha256") == section.raw_sha256 and (
            previous.get("status") == "validée"
        ) and (previous.get("pdf_glyphs") or not pdf):
            entry["action"] = "réutilisée"
            if previous.get("path") != relative:
                entry["moved_from"] = previous.get("path")
                previous["path"] = relative
        else:
            try:
                details = section_check(section, pdf=pdf)
                known[identifier] = {
                    "path": relative, "raw_sha256": section.raw_sha256,
                    "normalized_sha256": section.normalized_sha256, "status": "validée",
                    **details,
                }
                entry["action"] = "recalculée" if previous else "validée"
            except ValueError as exc:
                known[identifier] = {"path": relative, "raw_sha256": section.raw_sha256,
                                     "status": "refusée", "reason": str(exc)}
                entry |= {"action": "refusée", "reason": str(exc)}
                refused.append(str(exc))
        report.append(entry)
        sections.append(section)
        state.save()
        _checkpoint(identifier)
    if refused:
        raise SectionsRefused(report, refused)
    return sections, report


class SectionsRefused(ValueError):
    def __init__(self, report: list[dict[str, Any]], reasons: list[str]) -> None:
        super().__init__(
            f"{len(reasons)} section(s) refusée(s) : " + " | ".join(reasons)
            + " ; corriger puis relancer : les sections inchangées seront réutilisées"
        )
        self.report = report


def _checkpoint(_identifier: str) -> None:
    """Called once a section is recorded in the state (an interruption point)."""


def rendered_files(edition: Edition, state: State) -> tuple[dict[str, bytes], dict[str, str]]:
    """The edition's files, from the state when this very edition was already rendered.

    Each format is kept in the private state as soon as it is produced, with its hash;
    a cached file whose bytes changed is rendered again. A refusal of any format
    refuses the edition (nothing is published).
    """
    cache = _private_dir(state.directory / ("render-" + edition.edition_id), "rendu en cache")
    _owned(cache, edition.digest)
    record = state.data.get("edition") or {}
    if record.get("digest") != edition.digest:
        _retire(state, record)
        record = {"digest": edition.digest, "files": {}}
        state.data["edition"] = record
        state.save()
    files: dict[str, bytes] = {}
    actions: dict[str, str] = {}
    for kind in ("md", *edition.formats):
        path = cache / f"edition.{kind}"
        digest = record["files"].get(kind)
        if digest and path.is_file() and not path.is_symlink():
            data = _read_regular(path, 64 * 1024 * 1024, "rendu en cache")
            if hashlib.sha256(data).hexdigest() == digest:
                files[kind], actions[kind] = data, "réutilisé"
                continue
        data = render(edition, kind)
        _write_private(path, data)
        record["files"][kind] = hashlib.sha256(data).hexdigest()
        state.save()
        files[kind], actions[kind] = data, "rendu"
    return files, actions


# --- Manifest, publication and verification ----------------------------------------


def manifest(edition: Edition, name: str, files: dict[str, bytes]) -> dict[str, Any]:
    from clawfedora.document_model import heading_anchors, headings

    found = headings(heading_anchors(list(edition.parts)))
    return {
        "schema_version": MANIFEST_VERSION, "kind": MANIFEST_KIND, "name": name,
        "document_id": edition.plan.document_id, "title": edition.plan.title,
        "language": edition.plan.language, "toc": edition.plan.toc,
        "formats": ["md", *edition.formats], "edition_id": edition.edition_id,
        "edition_sha256": edition.digest, "engine": edition.engine,
        "limits": {
            "section_bytes": L.SECTION_BYTES, "sections": L.ASSEMBLY_SECTIONS,
            "source_bytes": L.ASSEMBLY_SOURCE_BYTES, "blocks": L.ASSEMBLY_BLOCKS,
            "pdf_pages": L.ASSEMBLY_PDF_PAGES,
        },
        "sections": [
            {
                "order": order, "id": s.id, "path": s.path, "raw_bytes": len(s.raw),
                "raw_sha256": s.raw_sha256, "normalized_sha256": s.normalized_sha256,
                "line_endings": s.line_endings, "byte_order_mark": s.bom,
                "assembled_lines": list(lines), "source": f"sources/{s.id}.md",
            }
            for order, (s, lines) in enumerate(zip(edition.sections, edition.lines,
                                                   strict=True), 1)
        ],
        "headings": len(found),
        "files": {file: hashlib.sha256(data).hexdigest() for file, data in sorted(files.items())},
        "provenance": "offline-reviewed-markdown-sections",
        "scope": "not-proof-of-technical-correctness",
        "human_approval": {"edition_id": edition.edition_id},
        "visual_qualification": False,
    }


def _rename_noreplace(source: Path, target: Path) -> None:
    """Rename a directory only if the target name is free (Linux renameat2)."""
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "renameat2", None)
    if function is None:
        raise OSError(errno.ENOSYS, "renameat2 indisponible")
    at_fdcwd, noreplace = -100, 1
    result = function(at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(target), noreplace)
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(target))


def _fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _remove_stage(stage: Path, expected: dict[str, str]) -> bool:
    """Delete only the snapshot we checked. Leave uncertain or partial writes alone."""
    try:
        children = list(stage.iterdir())
        files: list[Path] = []
        sources = stage / "sources"
        for child in children:
            if child == sources and not child.is_symlink() and child.is_dir():
                files.extend(child.iterdir())
            else:
                files.append(child)
        for path in files:
            digest = expected.get(path.relative_to(stage).as_posix())
            if not digest:
                return False
            raw = _read_regular(path, 64 * 1024 * 1024, "préparation")
            if hashlib.sha256(raw).hexdigest() != digest:
                return False
        for path in files:
            path.unlink()
        if sources in children:
            sources.rmdir()
        stage.rmdir()
        return True
    except (OSError, ValueError):
        return False


def stale_stages(directory: Path, name: str | None = None) -> list[Path]:
    """Preparation directories left by a process that no longer runs."""
    found = []
    pattern = re.compile(_STAGE_PATTERN)
    for entry in sorted(directory.iterdir()):
        match = pattern.fullmatch(entry.name)
        if not match or entry.is_symlink() or not entry.is_dir():
            continue
        if name is not None and match["name"] != name:
            continue
        if entry.lstat().st_uid != os.getuid():
            continue
        try:
            os.kill(int(match["pid"]), 0)
        except ProcessLookupError:
            found.append(entry)
        except PermissionError:
            continue
        else:
            continue
    return found


def publish(edition: Edition, files: dict[str, bytes], destination: Path,
            name: str) -> dict[str, Any]:
    """Publish the whole edition in one rename, or nothing; never replace a file."""
    if not _NAME.fullmatch(name):
        raise ValueError("nom d'export invalide")
    _no_symlink(destination, "destination")
    if not destination.is_dir():
        raise ValueError("dossier de destination existant requis")
    target = destination / name
    if target.exists() or target.is_symlink():
        raise ValueError(f"l'édition « {name} » existe déjà : rien n'est modifié")
    deliverables = {f"{name}.{kind}": data for kind, data in files.items()}
    sources = {f"sources/{s.id}.md": s.raw for s in edition.sections}
    record = manifest(edition, name, {**deliverables, **sources})
    manifest_bytes = (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True)
                      + "\n").encode()
    stage = Path(tempfile.mkdtemp(prefix=f"{_STAGE}{name}-{os.getpid()}-", dir=destination))
    published = False
    try:
        (stage / "sources").mkdir(mode=0o700)
        for relative, data in {**deliverables, **sources,
                               f"{name}.manifest.json": manifest_bytes}.items():
            _write_new(stage / relative, data)
        _fsync_dir(stage / "sources")
        _fsync_dir(stage)
        _check_staged(stage, record, name, manifest_bytes)
        _before_publish(stage)
        _check_staged(stage, record, name, manifest_bytes)
        try:
            _rename_noreplace(stage, target)
        except OSError as exc:
            if exc.errno == errno.EEXIST or exc.errno == errno.ENOTEMPTY:
                raise ValueError(
                    f"l'édition « {name} » est apparue pendant la préparation (autre "
                    "publication ?) : rien n'est remplacé ; choisir un autre nom"
                ) from exc
            if exc.errno in {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP}:
                raise ValueError(
                    "ce système de fichiers ne permet pas une publication sans écrasement "
                    "en une étape ; choisir une destination locale (ext4, xfs, btrfs, tmpfs)"
                ) from exc
            raise
        published = True
        _fsync_dir(destination)
    finally:
        if not published and stage.exists():
            _remove_stage(stage, {
                **record["files"], f"{name}.manifest.json": hashlib.sha256(manifest_bytes).hexdigest()
            })
    return record


def _write_new(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _check_staged(stage: Path, record: dict[str, Any], name: str, manifest_bytes: bytes) -> None:
    for relative, digest in record["files"].items():
        data = _read_regular(stage / relative, 64 * 1024 * 1024, "préparation")
        if hashlib.sha256(data).hexdigest() != digest:
            raise OSError(errno.EIO, f"préparation : {relative} relu différent")
    if (stage / f"{name}.manifest.json").read_bytes() != manifest_bytes:
        raise OSError(errno.EIO, "préparation : manifeste relu différent")


def _before_publish(_stage: Path) -> None:
    """The edition is complete and checked, not yet visible (an interruption point)."""


def _inventory(record: dict[str, Any], root: Path) -> tuple[set[str], Plan | None]:
    name = record["name"]
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError("nom de livraison invalide")
    if record["schema_version"] == "1.0.0":
        kinds = {
            "offline-reviewed-markdown-sections": {"md", *PRINT_KINDS},
            "offline-structured-document-v1": {"json", *PRINT_KINDS},
            "offline-presentation-v1": {"json", "pptx"},
            "offline-workbook-v1": {"json", "xlsx"},
        }[record["provenance"]]
        if record.get("media_sha256"):
            kinds.add("media.zip")
        if "pdf_conversion" in record:
            kinds.add("pdf")
        return {f"{name}.{kind}" for kind in kinds}, None

    entries = record["sections"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= L.ASSEMBLY_SECTIONS:
        raise ValueError("liste des sections invalide")
    plan = _parse_plan(root / "plan.json", {
        "schema_version": PLAN_VERSION, "document_id": record["document_id"],
        "title": record["title"], "language": record["language"], "toc": record["toc"],
        "sections": [{"id": e["id"], "path": e["path"]} for e in entries],
    })
    formats = record["formats"]
    if not isinstance(formats, list) or len(formats) < 2 or (
        formats != ["md", *(kind for kind in PRINT_KINDS if kind in formats)]
    ):
        raise ValueError("formats absents, inconnus, dupliqués ou désordonnés")
    required = {f"{name}.{kind}" for kind in formats}
    for entry in entries:
        source = f"sources/{entry['id']}.md"
        if entry["source"] != source:
            raise ValueError("chemin de source incohérent")
        required.add(source)
    return required, plan


def _check_provenance(root: Path, record: dict[str, Any], plan: Plan,
                      sources: dict[str, bytes], rebuild: bool) -> list[str]:
    fingerprint = record["engine"]
    if (not isinstance(fingerprint, dict) or set(fingerprint) != set(engine())
            or not all(isinstance(v, str) and v for v in fingerprint.values())):
        raise ValueError("description du moteur invalide")
    sections = []
    for identifier, path in plan.sections:
        raw = sources[f"sources/{identifier}.md"]
        text, endings, bom = normalize(raw, identifier)
        sections.append(Section(identifier, path, raw, hashlib.sha256(raw).hexdigest(),
                                text, hashlib.sha256(text.encode()).hexdigest(), endings, bom))
    formats = tuple(record["formats"][1:])
    edition = build_edition(plan, sections, formats)
    digest = edition_digest(plan, sections, formats, fingerprint)
    edition = replace(edition, engine=fingerprint, digest=digest)
    expected = manifest(edition, record["name"], sources)
    expected["files"] = record["files"]
    problems = []
    for actual, computed in zip(record["sections"], expected["sections"], strict=True):
        if _canonical(actual) != _canonical(computed):
            problems.append(f"provenance incohérente : section {computed['id']}")
    if set(expected) != set(record):
        problems.append("champs du manifeste incomplets ou inconnus")
    for key in expected.keys() - {"sections", "files"}:
        if _canonical(record.get(key)) != _canonical(expected[key]):
            problems.append(f"manifeste incohérent : {key}")
    name = record["name"]
    for kind in record["formats"]:
        if kind == "md" or rebuild:
            relative = f"{name}.{kind}"
            if hashlib.sha256(render(edition, kind)).hexdigest() != record["files"][relative]:
                problems.append(f"export non reproductible : {relative}")
    return problems


def verify_delivery(path: Path, *, rebuild: bool = False) -> dict[str, Any]:
    """Invalid or incomplete deliveries are reported as data errors, never repaired."""
    try:
        return _verify_delivery(path, rebuild)
    except (ValueError, KeyError, TypeError, RecursionError, OSError) as exc:
        return {"ok": False, "problems": [f"livraison ou manifeste invalide : {exc}"]}


def _verify_delivery(path: Path, rebuild: bool) -> dict[str, Any]:
    _no_symlink(path, "livraison")
    if path.is_dir():
        manifests = list(path.glob("*.manifest.json"))
        if len(manifests) != 1:
            raise ValueError("manifeste absent ou multiple dans l'édition")
        path = manifests[0]
    root = path.parent
    record = _strict_json(_read_regular(path, 1024 * 1024, "manifeste"), "manifeste")
    version = record.get("schema_version") if isinstance(record, dict) else None
    if version == "1.0.0":
        declared = record["exports"]
    elif version == MANIFEST_VERSION and record.get("kind") == MANIFEST_KIND:
        declared = record["files"]
    else:
        raise ValueError(f"version de manifeste incompatible ({version!r})")
    required, plan = _inventory(record, root)
    if path.name != record["name"] + ".manifest.json":
        raise ValueError("nom du manifeste incohérent")
    if not isinstance(declared, dict) or required != set(declared):
        raise ValueError("inventaire du manifeste incomplet ou inattendu")
    problems: list[str] = []
    notes: list[str] = []
    sources: dict[str, bytes] = {}
    for relative, digest in sorted(declared.items()):
        file = root / relative
        source = relative.startswith("sources/")
        try:
            _no_symlink(file, "livraison")
            if not file.exists():
                problems.append(f"fichier manquant : {relative}")
                continue
            data = _read_regular(file, L.SECTION_BYTES if source else 64 * 1024 * 1024,
                                 "livraison")
            if hashlib.sha256(data).hexdigest() != digest:
                problems.append(f"contenu modifié : {relative}")
            elif source:
                sources[relative] = data
        except ValueError as exc:
            problems.append(str(exc))
    if plan is None:
        notes.append("manifeste 1.0.0 : empreintes seules, sans reconstruction")
    else:
        present = {p.name for p in root.iterdir()}
        if (root / "sources").is_dir() and not (root / "sources").is_symlink():
            present.update("sources/" + p.name for p in (root / "sources").iterdir())
        extras = present - required - {path.name, "sources"}
        problems.extend(f"fichier inattendu : {extra}" for extra in sorted(extras))
        if not problems:
            same = record["engine"] == engine()
            problems.extend(_check_provenance(root, record, plan, sources, rebuild and same))
            if not same:
                notes.append("moteur différent : reproductibilité non vérifiable ici")
            elif rebuild:
                notes.append("reconstruction en mémoire depuis les sources jointes : comparée")
    return {"ok": not problems, "manifest": path.name, "schema_version": version,
            "problems": problems, "notes": notes}


def run_plan(plan_path: Path, destination: Path, name: str, *, apply: bool,
             approve: str | None, formats: tuple[str, ...], state_dir: Path | None,
             notify: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Validate, render (or reuse), then publish when approved. Returns the report."""
    if not _NAME.fullmatch(name):
        raise ValueError("nom d'export invalide")
    _no_symlink(destination, "destination")
    if not destination.is_dir():
        raise ValueError("dossier de destination existant requis")
    if (destination / name).exists() or (destination / name).is_symlink():
        raise ValueError(f"l'édition « {name} » existe déjà : rien n'est modifié")
    plan = read_plan(plan_path)
    fingerprint = engine()
    directory = state_dir or default_state_dir(plan_path, plan)
    _no_symlink(directory, "état")
    work = directory.resolve()
    out = destination.resolve()
    inputs = [plan_path, *(plan.base / rel for _, rel in plan.sections)]
    if (out.is_relative_to(work) or work.is_relative_to(out)
            or any(path.resolve().is_relative_to(work) for path in inputs)):
        raise ValueError("état de reprise : chevauchement avec les sources ou la destination")
    _private_dir(directory.parent, "état")
    _private_dir(directory, "état")
    with _locked(directory):
        _owned(directory, STATE_SCHEMA + ":" + plan.document_id)
        state = open_state(directory, plan.document_id, fingerprint)
        return _run_locked(plan, state, destination, name, apply, approve, formats)


def _run_locked(plan: Plan, state: State, destination: Path, name: str, apply: bool,
                approve: str | None, formats: tuple[str, ...]) -> dict[str, Any]:
    sections, report = validate_sections(plan, state, formats)
    edition = build_edition(plan, sections, formats)
    files, actions = rendered_files(edition, state)
    result: dict[str, Any] = {
        "dry_run": not apply, "document_id": plan.document_id, "title": plan.title,
        "edition_id": edition.edition_id, "sections": report, "rendering": actions,
        "files": sorted([f"{name}/{name}.{kind}" for kind in files]
                        + [f"{name}/{name}.manifest.json"]
                        + [f"{name}/sources/{s.id}.md" for s in sections]),
        "preview_dir": str(state.directory / ("render-" + edition.edition_id)),
        "state_notes": state.notes,
        "stale_preparations": [p.name for p in stale_stages(destination, name)],
    }
    if not apply:
        result["next"] = (f"relire l'édition, puis relancer avec --apply --approve "
                          f"{edition.edition_id}")
        return result
    if approve != edition.edition_id:
        raise ValueError(
            "validation humaine liée à l'édition : "
            + (f"l'édition a changé depuis la prévisualisation ({approve} → "
               f"{edition.edition_id}) ; relire la nouvelle édition avant de publier"
               if approve else "--approve <édition> requis ; prévisualiser d'abord")
        )
    record = publish(edition, files, destination, name)
    result["published"] = f"{name}/"
    result["manifest"] = {k: record[k] for k in ("edition_id", "files")}
    return result


def clean(destination: Path, name: str | None) -> dict[str, Any]:
    """Remove preparation directories of dead processes; leave anything foreign."""
    _no_symlink(destination, "destination")
    removed: list[str] = []
    kept: list[str] = []
    for stage in stale_stages(destination, name):
        match = re.fullmatch(_STAGE_PATTERN, stage.name)
        assert match is not None
        try:
            with _locked(stage):
                expected = stage / (match["name"] + ".manifest.json")
                raw = _read_regular(expected, 1024 * 1024, "manifeste")
                verdict = verify_delivery(stage)
                if (verdict["ok"] and verdict["schema_version"] == MANIFEST_VERSION
                        and _remove_stage(stage, {
                            **_strict_json(raw, "manifeste")["files"],
                            expected.name: hashlib.sha256(raw).hexdigest(),
                        })):
                    removed.append(stage.name)
                else:
                    kept.append(stage.name)
        except (OSError, ValueError):
            kept.append(stage.name)
    return {"removed": removed, "kept_foreign_content": kept}
