"""Read-only queue of documents to review when a project changes.

Facts, declared relations and hints are kept apart. The engine writes nothing, calls no
model and no network, and names every document it could not read.
"""
from __future__ import annotations

import argparse
import contextlib
import fnmatch
import hashlib
import json
import math
import posixpath
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from clawfedora import document_signals as sig
from clawfedora import github_document_coherence as coherence
from clawfedora import github_document_links as doc_links
from clawfedora import source_connectors as sources
from clawfedora.document_states import (
    MAX_COMMIT_FILES,
    FolderState,
    GitState,
    Move,
    State,
    differences,
    git_history,
    moves,
)
from clawfedora.notion_inventory_diff import _json_object

LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
MAX_DOCS = 5_000
MAX_DOC_BYTES = 1_000_000
MAX_SCAN_BYTES = 24_000_000
MAX_CHANGES = 25
MAX_DETECTED = 500
MAX_LINES = 8
MAX_VALUES = 400
MAX_INCLUDED = 200
PROVENANCE = ".source-provenance.json"
# Only wording that cannot be an instruction: « supprimer x » is still about the present.
PAST = re.compile(r"\b(?:ancien(?:ne)?(?:s|ment)?|autrefois|jadis|formerly|previously|deprecated|"
                  r"obsoletes?|a ete (?:supprime|remplace|renomme|deplace)e?|"
                  r"(?:was|were|has been) (?:removed|replaced|renamed|moved))\b")
MAJOR = re.compile(r"\b(?:versions? majeures?|major (?:versions?|upgrades?)|montees? de version)\b")
DELIVERY = re.compile(r"\b(?:ci|cd|ci/cd|livraisons?|integration continue|pipelines?|workflows?|"
                      r"continuous integration|delivery)\b")
RELEASE = re.compile(r"\d+(?:\.\d+){2,}")
GENERAL = {"readme", "status", "changelog", "index", "summary"}
# Usual pages of any repository: their title names a field without describing the project.
USUAL = GENERAL | {"security", "roadmap", "contributing", "license", "code_of_conduct"}
MAX_THEME_PAGES = 2
MAX_SUBJECT_PAGES = 6
NOTIONS_NEEDED = 1.1
MAX_NOTION_PAGES = 3
# Work allowed to the comparison by subject: characters of pages, then notions met in passages.
MAX_SUBJECT_TEXT = 6_000_000
MAX_COMPARISONS = 3_000_000
NOT_COMPARED = "contenu non comparé : binaire, illisible ou trop gros"
NOT_SEARCHED = "recherche par sujet incomplète : trop de texte à comparer"
SUBJECT = "SAME_NOTIONS"
SUBJECT_LIMIT = "Subject comparison incomplete"
FORMER_AMOUNT = 1.5
GONE = "BROKEN_REFERENCE"
# An unfinished version says so; another ending (« -alpine ») only names a variant.
UNFINISHED = re.compile(r"(?:a|alpha|b|beta|rc|dev|pre|preview|snapshot|\d)(?![a-z])", re.I)
# Order of the review queue. STRONG hints are always shown first; the others fill the
# usual reading limit and the rest stays listed under « LATER ».
ORDER = {"CONTRADICTION": 0, "DECLARED": 1, "STRONG": 2, "MEDIUM": 3, "WEAK": 4}
LIMITATIONS = [
    "Text occurrence or Markdown link does not prove a factual inconsistency",
    "Missing source or document can be excluded from an imported snapshot",
    "Notion live pages, their images and access rights were not inspected",
    "No publishing, Git mutations or cloud access",
]


def _relative(value: str) -> str:
    if not isinstance(value, str) or len(value) > 240 or not value.strip():
        raise ValueError("chemin relatif non vide requis")
    if "\\" in value or "\x00" in value or Path(value).is_absolute():
        raise ValueError("chemin de source invalide")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts) or value.startswith("-"):
        raise ValueError("chemin de source hors périmètre")
    return value


def _safe(root: Path, relative: str) -> Path | None:
    try:
        parts = Path(relative).parts
        if any(part in (".", "..") for part in parts):
            return None
        target = root / relative
        if not target.resolve().is_relative_to(root):
            return None
        if any(path.is_symlink() for path in (target, *target.parents) if path != root):
            return None
        return target
    except (OSError, ValueError):
        return None


def _links(doc: str, text: str) -> set[str]:
    linked: set[str] = set()
    for item in LINK.findall(text):
        raw = item.split(" ", 1)[0].strip("<>")
        if raw.startswith(("#", "/", "//")):
            continue
        parsed = urlsplit(raw)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        target = posixpath.normpath(posixpath.join(posixpath.dirname(doc),
                                                   unquote(parsed.path)))
        if target != ".." and not target.startswith("../"):
            linked.add(target)
    return linked


def _compatible(one: str, two: str) -> bool:
    """« v3.2 », « 3.2.0 » and « 3.x » may name one version: no drift is demonstrated."""
    parts = []
    for value in (one, two):
        core, _, ending = value.lower().removeprefix("v").partition("+")[0].partition("-")
        # « 2026.01 » and « 2026.1 » are written differently, no more.
        parts.append(([x.lstrip("0") or "0" for x in core.split(".")], ending))
    (left, first), (right, second) = parts
    return (all(a == b or "x" in (a, b) for a, b in zip(left, right, strict=False))
            and (first == second or not (first and second)
                 and not UNFINISHED.match(first or second)))


def ordinary_limit(documents: int) -> int | None:
    """Usual reading size of one change: it orders the queue, it never removes a line."""
    return None if documents <= 4 else max(4, (documents + 3) // 4)


class _Reader:
    """Documents of the current state, with one explicit status each."""

    def __init__(self, state: State, missing: dict[str, str]) -> None:
        self.state = state
        self.documents: dict[str, sig.Document] = {}
        self.status: dict[str, dict[str, str]] = {}
        names = [p for p in sorted(state.sizes) if sig.is_document(p)]
        for path, reason in {**state.refused, **missing}.items():
            if sig.is_document(path) and path not in state.sizes:
                self._note(path, "NOT_AVAILABLE" if path in missing else "NOT_READ", reason)
        budget = MAX_SCAN_BYTES
        readable: list[str] = []
        for path in names:
            size = state.sizes[path]
            if sig.suffix(path) in sig.BINARY_DOCS:
                self._note(path, "UNSUPPORTED_FORMAT", "contenu binaire non lu")
            elif len(readable) >= MAX_DOCS or min(size, MAX_DOC_BYTES) > budget:
                self._note(path, "GLOBAL_LIMIT", "limite globale de lecture atteinte")
            else:
                budget -= min(size, MAX_DOC_BYTES)
                readable.append(path)
        state.load([p for p in readable if state.sizes[p] <= MAX_DOC_BYTES])
        for path in readable:
            self._open(path)

    def _note(self, path: str, status: str, reason: str) -> None:
        self.status[path] = {"path": path, "state": status, "reason": reason}

    def _open(self, path: str) -> None:
        raw = self.state.read(path, MAX_DOC_BYTES)
        size = self.state.sizes[path]
        if raw is None:
            return self._note(path, "READ_ERROR", "ouverture refusée")
        graphic, partial = sig.suffix(path) in sig.GRAPHIC_DOCS, size > MAX_DOC_BYTES
        if graphic and partial:
            return self._note(path, "TOO_LARGE", f"schéma de {size} octets")
        try:
            # A cut inside one character is not an encoding error.
            text = raw.decode("utf-8-sig", errors="ignore" if partial else "strict")
            if "\0" in text:
                raise ValueError("octet nul")
            if graphic:
                text = sig.graphic_text(path, text)
        except ValueError as error:
            return self._note(path, "UNREADABLE_CONTENT",
                              "schéma non lisible" if graphic else str(error)[:80])
        self.documents[path] = sig.Document(path, text, "labels" if graphic else "text")
        if partial:
            self._note(path, "PARTIALLY_READ", f"{MAX_DOC_BYTES} premiers octets sur {size}")
        elif graphic and not text:
            self._note(path, "NO_VISIBLE_TEXT", "aucun libellé lisible dans ce schéma")
        else:
            self._note(path, "READ", "")


class _ContractAudit(coherence.Audit):
    """Same comparisons as the commit audit, on a state that may not be a Git commit."""

    def read(self, path: str) -> str | None:
        if path not in self.files:
            return None
        if path not in self.cache:
            data, text = self.blob(path), None
            if data is not None:
                self.read_bytes += len(data)
                if self.read_bytes > coherence.MAX_READ:
                    raise ValueError("budget de lecture du contrat dépassé")
                with contextlib.suppress(UnicodeError):
                    text = data.decode("utf-8-sig")
            self.cache[path] = None if text is None or "\0" in text else text
        return self.cache[path]


@dataclass
class _Commands:
    """What one folder offers, from which files; unsure when an inclusion cannot be read."""

    commands: set[str] = field(default_factory=set)
    files: set[str] = field(default_factory=set)
    unsure: bool = False


class _Analysis:
    def __init__(self, after: State, before: State | None, changed: list[str],
                 rules: list[dict[str, Any]], history: dict[str, Any] | None,
                 missing: dict[str, str], unnamed: Iterable[str] = ()) -> None:
        self.after, self.before, self.rules, self.missing = after, before, rules, missing
        self.unnamed = set(unnamed)
        self.history = history or {"state": "ABSENT", "commits": []}
        self.reader = _Reader(after, missing)
        self.docs = self.reader.documents
        self.links = {p: _links(p, d.text) for p, d in self.docs.items()
                      if sig.suffix(p) in sig.MARKDOWN}
        self.changed = changed
        # A name cut by the import is the start of one path or more.
        self._cut = tuple(p for p in missing if len(p) >= sources.MAX_EXCLUDED_PATH)
        # A file left out of the copy is not a deleted file.
        self.kinds = {p: k for p, k in differences(before, after).items()
                      if k != "REMOVED" or not self._left_out(p)
                      } if before is not None else {}
        self.moves = moves(before, after, self.kinds) if before is not None else []
        self.moved_from: dict[str, Move] = {str(m["from"]): m for m in self.moves}
        self.moved_to = {m["to"]: m for m in self.moves if m["to"] and m["certainty"] == "CERTAIN"}
        self.found: dict[str, list[dict[str, Any]]] = {}
        self.direct: dict[str, set[str]] = {path: set() for path in changed}
        self.old_mentions: dict[str, set[str]] = {}
        self.notes: dict[str, str] = {}
        self.limits: list[str] = []
        self.rule_errors: list[dict[str, str]] = []
        self.common = max(8, min(15, len(self.docs) * 3 // 10))
        self._targets: dict[str, set[str]] = {}
        self._technical: list[bytes] | None = None
        self._folders: set[str] | None = None
        # Folders that still hold a file, whatever its depth.
        self._filled = {parent.as_posix() for p in after.sizes for parent in PurePosixPath(p).parents}
        self._everywhere: list[set[str]] | None = None
        self._named: dict[tuple[str, str], bool] = {}
        self._projects: dict[int, dict[tuple[str, str], _Commands]] = {}

    # --- evidence ---------------------------------------------------------------------

    def add(self, document: str, change: str, impact: str, weight: str, code: str, reason: str,
            lines: list[int] | None = None, **details: Any) -> None:
        # A page about the past stays true. Only an explicit rule can designate it.
        if sig.is_historical(document) and "rule" not in details:
            self.old_mentions.setdefault(change, set()).add(document)
            return
        # A page changed at the same time may still carry the old value; weaker hints about it
        # would only repeat that it changed.
        if document in self.changed and code != GONE and impact in ("OBSERVED", "COMPUTED") and (
                weight != "STRONG" or sig.is_document(change)):
            return
        item = {"impact": impact, "weight": weight, "code": code, "change": change,
                "reason": reason, "lines": (lines or [])[:MAX_LINES], **details}
        known = self.found.setdefault(document, [])
        if not any(k["code"] == code and k["change"] == change and k["reason"] == reason
                   for k in known):
            known.append(item)

    def spread(self, hits: dict[str, list[int]], change: str, code: str, reason: str,
               weight: str, *, most: int | None = None, **details: Any) -> None:
        """The same words almost everywhere do not designate anything."""
        current = [p for p in hits if not sig.is_historical(p)]
        level = "WEAK" if len(current) > (most or self.common) else weight
        for path, lines in hits.items():
            self.add(path, change, "COMPUTED", level, code, reason, lines, **details)

    # --- content ----------------------------------------------------------------------

    def text(self, state: State, path: str) -> str | None:
        if state.sizes.get(path, 0) > MAX_DOC_BYTES:
            return None
        raw = state.read(path, MAX_DOC_BYTES)
        if raw is None or b"\0" in raw:
            return None
        try:
            text = raw.decode("utf-8-sig")
            return sig.graphic_text(path, text) if sig.suffix(path) in sig.GRAPHIC_DOCS else text
        except ValueError:
            return None

    def run(self) -> None:
        pairs: dict[str, tuple[str, str]] = {}
        if self.before is not None:
            for path in self.changed:
                if self.kinds.get(path) == "MODIFIED":
                    old, new = self.text(self.before, path), self.text(self.after, path)
                    if old is None or new is None:
                        self.notes[path] = NOT_COMPARED
                    else:
                        pairs[path] = (old, new)
            for move in self.moves:
                if move["certainty"] == "PROBABLE" and move["to"] in self.changed:
                    old, new = self.text(self.before, move["from"]), self.text(
                        self.after, move["to"])
                    if old is not None and new is not None:
                        pairs[move["to"]] = (old, new)
        # A page that still writes the old value must not hide its removal from the source.
        technical = sig.current_pieces([new for p, (_, new) in pairs.items()
                                        if not sig.is_document(p)])
        everything = technical | sig.current_pieces([new for _, new in pairs.values()])
        signals = {p: sig.analyse(p, old, new, everything if sig.is_document(p) else technical)
                   for p, (old, new) in pairs.items()}
        for path in self.changed:
            kind = self.kinds.get(path)
            if self.before is None:
                self.path_only(path)
            elif kind == "REMOVED":
                self.removed(path)
            elif kind == "MODIFIED":
                self.citations(path, signals.get(path))
                if path in signals:
                    self.modified(signals[path])
            elif kind == "ADDED" and path in signals:
                self.modified(signals[path])
            elif kind is None:
                self.notes[path] = (
                    "aucun écart entre les deux états" if path in self.after.sizes else
                    "hors de la copie étudiée : suppression non établie"
                    if self.before is not None and path in self.before.sizes else
                    "absent des deux états")
            if kind is not None or self.before is None:
                self.paired(path)
        self.anchors(pairs)
        self.new_links()
        self.contract()
        self.co_changes(signals)
        self.named(pairs)
        self.themes(signals)
        self.same_notions(pairs, signals)

    def _searchable(self, path: str) -> bool:
        """A technical source: not a page, dated evidence, a lock file or our own records.

        The documentary contract names pages by nature: its rules already apply.
        """
        return not (sig.is_document(path) or sig.is_historical(path)
                    or path in (coherence.DEFAULT_CONTRACT, PROVENANCE)
                    or sig.LOCKS.fullmatch(PurePosixPath(path).name))

    def named(self, pairs: dict[str, tuple[str, str]]) -> None:
        """A control or a script that starts naming a page, or its folder, concerns it."""
        pages = [p for p in self.docs if sig.suffix(p) in sig.MARKDOWN]
        folders = {name: [f.as_posix() for f in PurePosixPath(name).parents if len(f.parts) >= 2]
                   for name in pages}
        known = {*pages, *(f for found in folders.values() for f in found)}
        for path in self.changed:
            if not self._searchable(path) or self.kinds.get(path) not in ("ADDED", "MODIFIED"):
                continue
            if self.kinds[path] == "MODIFIED" and path not in pairs:
                continue  # Without both versions, nothing says that the name is new.
            old, new = pairs.get(path) or ("", self.text(self.after, path) or "")
            if not known & self._names(old, new):
                continue
            # A comment about a page changes nothing for it.
            named = self._names(sig.without_comments(path, old), sig.without_comments(path, new))
            for name in pages if known & named else ():
                if name in named:
                    self.add(name, path, "OBSERVED", "MEDIUM", "NAMED_BY_SOURCE",
                             f"`{path}` nomme maintenant cette page")
                elif folder := next((f for f in folders[name] if f in named), None):
                    self.add(name, path, "OBSERVED", "MEDIUM", "NAMED_BY_SOURCE",
                             f"`{path}` nomme maintenant le dossier `{folder}`")

    @staticmethod
    def _names(old: str, new: str) -> set[str]:
        """A path with a folder counts anywhere; a page at the root only between quotes."""
        paths, short = sig.named_paths("\n".join(sig.split_lines(old, new)[1]))
        return paths | {name for name in short if "/" not in name}

    def themes(self, signals: dict[str, sig.Signals]) -> None:
        """« backup.yaml » concerns the page about « Sauvegardes », when few pages are."""
        about = {}
        for name, document in self.docs.items():
            stem = PurePosixPath(name).stem
            if (document.kind == "text" and not sig.is_historical(name)
                    and stem.casefold() not in USUAL):
                title = next((x for x in document.lines if x.startswith(("# ", "= "))), "")
                about[name] = sig.themes(f"{stem} {title}")
        by_theme: dict[str, list[str]] = defaultdict(list)
        for name, found in about.items():
            for theme in found:
                by_theme[theme].append(name)
        for path in self.changed:
            known = signals.get(path)
            if (not self._searchable(path) or sig.TESTS.search(path) or path not in self.kinds
                    or known is not None and not known.functional):
                continue
            for theme in sorted(sig.themes(PurePosixPath(path).stem)):
                pages = by_theme.get(theme, [])
                for name in pages if len(pages) <= MAX_THEME_PAGES else ():
                    self.add(name, path, "COMPUTED", "MEDIUM", "SAME_THEME",
                             f"page consacrée au même sujet que `{path}` : {theme}")

    def _silent(self, pairs: dict[str, tuple[str, str]],
                signals: dict[str, sig.Signals]) -> list[tuple[str, sig.Change]]:
        """Technical changes without any answer: no rule, contradiction, strong or medium hint.

        An unreadable version is not an empty one: such a file is never compared by subject.
        """
        silent = []
        answered = {e["change"] for found in self.found.values() for e in found
                    if e["weight"] != "WEAK"}
        # A file only moved says nothing new.
        answered |= {*self.moved_to, *(str(m["from"]) for m in self.moved_to.values())}
        for path in self.changed:
            known = signals.get(path)
            if (path in answered or path not in self.kinds or not self._searchable(path)
                    or sig.TESTS.search(path) or known is not None and not known.functional):
                continue
            old, new = pairs.get(path) or (
                self.text(state, path) if state is not None and path in state.sizes else ""
                for state in (self.before, self.after))
            if old is None or new is None:
                self.notes[path] = NOT_COMPARED
            # A corrective release alone: versions have their own hints.
            elif RELEASE.sub("", old) != RELEASE.sub("", new):
                silent.append((path, sig.change_notions(path, old, new)))
        return silent

    def same_notions(self, pairs: dict[str, tuple[str, str]],
                     signals: dict[str, sig.Signals]) -> None:
        """Safety net: a change no other hint explains is compared with every passage.

        The rarest shared notions win; a former quantity in the passage helps. The reason
        names notions of the file path only, and counts the others: no word coming from the
        content of the changed file is ever shown.
        """
        silent = self._silent(pairs, signals)
        if not silent:
            return
        wanted = {n for _, change in silent for n in change.weights}
        amounts = {a for _, change in silent for a in change.amounts}
        names = [name for name in self.docs
                 if sig.suffix(name) in sig.MARKDOWN and not sig.is_historical(name)]
        room, kept = MAX_SUBJECT_TEXT, set()
        for name in sorted(names, key=lambda n: (len(self.docs[n].text), n)):
            if (room := room - len(self.docs[name].text)) < 0:
                break
            kept.add(name)
        pages = [(name, *sig.passages(self.docs[name], wanted, amounts))
                 for name in names if name in kept]
        spread = Counter(notion for _, title, parts in pages
                         for notion in set(title).union(*(about for _, about, _ in parts)))
        rare = {notion: math.log((len(pages) + 1) / (count + 0.5))
                * (0.5 if notion[1] and notion[0] in sig.USUAL_NOTIONS else 1)
                for notion, count in spread.items() if count <= max(2, len(pages) / 2)}
        where: dict[sig.Notion, list[tuple[int, int, float]]] = defaultdict(list)
        for index, (_, title, parts) in enumerate(pages):
            for number, (_, about, _) in enumerate(parts):
                for notion in rare.keys() & (about.keys() | title.keys()):
                    where[notion].append((index, number, max(about.get(notion, 0),
                                                             title.get(notion, 0))))
        # The least costly changes first: as many as possible are compared.
        work = {path: sum(len(where.get(n, ())) for n in change.weights)
                for path, change in silent}
        left, skipped = MAX_COMPARISONS, set()
        for path in sorted(work, key=lambda p: (work[p], p)):
            if (left := left - work[path]) < 0:
                skipped.add(path)
        self._incomplete(len(names) - len(kept), skipped, [path for path, _ in silent])
        # A little more than one notion found on a single page, whatever the project size.
        needed = NOTIONS_NEEDED * math.log((len(pages) + 1) / 1.5) if pages else 0.0
        ranked = []
        for path, change in silent:
            if path in skipped:
                continue
            scores: dict[tuple[int, int], float] = defaultdict(float)
            shared: dict[tuple[int, int], set[sig.Notion]] = defaultdict(set)
            for notion, weight in sorted(change.weights.items()):
                for index, number, value in where.get(notion, ()):
                    scores[index, number] += weight * value * rare[notion]
                    shared[index, number].add(notion)
            best: dict[str, tuple[float, int, set[sig.Notion]]] = {}
            for (index, number), score in sorted(scores.items()):
                name, _, parts = pages[index]
                line, _, found = parts[number]
                common = shared[index, number]
                if not any(public for _, public in change.core & common):
                    continue
                score += FORMER_AMOUNT if change.amounts & found else 0
                if PurePosixPath(name).stem.casefold() in GENERAL:
                    score *= 0.6
                if name not in best or score > best[name][0]:
                    best[name] = score, line, common
            order = sorted(((-score, name, line, common) for name, (score, line, common)
                            in best.items()), key=lambda x: x[:3])
            if order and -order[0][0] >= needed:
                ranked += [(*x, path) for x in order[:2] if x[0] <= 0.75 * order[0][0]
                           and -x[0] >= needed]
        for _, name, line, common, path in sorted(ranked, key=lambda x: (*x[:3], x[4]))[
                :MAX_NOTION_PAGES]:
            subjects = sorted({n for n, public in common if public}
                              & {n for n, public in sig.notions(path.replace("/", " "))
                                 if public})
            count = sum(public for _, public in common)
            self.add(name, path, "COMPUTED", "MEDIUM", SUBJECT,
                     f"passage au sujet proche de `{path}`"
                     + (f" ({', '.join(subjects[:3])})" if subjects else "")
                     + f" : {count} notion{'s' * (count > 1)} en commun avec le changement ; "
                     "simple rapprochement, à vérifier", [line])

    def _incomplete(self, pages: int, skipped: set[str], silent: list[str]) -> None:
        """A limit reached by the comparison by subject is said, never hidden."""
        if not pages and not skipped:
            return
        self.limits.append(f"{SUBJECT_LIMIT}: {pages} page(s) and {len(skipped)} "
                           "changed file(s) left out, too much text to compare")
        for path in silent if pages else sorted(skipped):
            self.notes[path] = " ; ".join(filter(None, (self.notes.get(path), NOT_SEARCHED)))

    def cited(self, path: str) -> dict[str, tuple[list[int], bool]]:
        """Documents naming this exact path, by link or by text."""
        result = {}
        for name, document in self.docs.items():
            if name == path:
                continue
            lines = document.find(path)
            if path in self.links.get(name, ()):
                target = PurePosixPath(path).name.casefold()
                lines = sorted({*lines, *(n for n, line in enumerate(document.lines, 1)
                                          if target in unquote(line).casefold() and "](" in line)})
                result[name] = (lines, True)
            elif lines:
                result[name] = (lines, False)
        return result

    def citations(self, path: str, signals: sig.Signals | None) -> None:
        is_doc = sig.is_document(path)
        for name, (lines, _) in self.cited(path).items():
            self.direct[path].add(name)
            if signals is not None and not signals.functional:
                self.add(name, path, "OBSERVED", "WEAK", "CITES_UNCHANGED_BEHAVIOUR",
                         f"cite `{path}`, dont seul un détail a changé : {signals.why_not}", lines)
            elif is_doc and sig.suffix(path) not in sig.GRAPHIC_DOCS:
                self.add(name, path, "OBSERVED", "WEAK", "LINKS_TO_CHANGED_DOCUMENT",
                         f"renvoie à `{path}`, dont le texte a changé mais pas l'emplacement", lines)
            else:
                self.add(name, path, "OBSERVED", "MEDIUM", "CITES_CHANGED_FILE",
                         f"cite `{path}`, qui a changé", lines)

    def still_used(self, value: str) -> bool:
        """A value removed here but alive in another technical file is not a retired value."""
        if self._technical is None:
            names, budget = [], MAX_SCAN_BYTES
            for path, size in sorted(self.after.sizes.items()):
                if not sig.is_document(path) and size <= min(MAX_DOC_BYTES, budget) and (
                        not sig.is_historical(path)
                        and not sig.LOCKS.fullmatch(PurePosixPath(path).name)):
                    names.append(path)
                    budget -= size
            self.after.load(names)
            self._technical = [self.after.read(p, MAX_DOC_BYTES) or b"" for p in names]
        raw = value.encode()
        pattern = re.compile(rb"(?<![\w.-])" + re.escape(raw) + rb"(?![\w-]|\.\w)", re.I)
        return any(pattern.search(text) for text in self._technical)

    def path_only(self, path: str) -> None:
        """Without the previous state, only names are known: say so and stay modest."""
        for name, (lines, _) in self.cited(path).items():
            self.direct[path].add(name)
            self.add(name, path, "OBSERVED", "MEDIUM", "CITES_CHANGED_FILE",
                     f"cite `{path}`", lines)
        lower, likely = path.lower(), []
        if (lower.endswith(("compose.yml", "compose.yaml", ".tf", ".tfvars", ".j2"))
                or lower.startswith("ansible/")):
            likely = ["README.md", "STATUS.md", "docs/architecture.md", "docs/installation.md"]
        elif lower.startswith(".github/workflows/"):
            likely = ["README.md", "STATUS.md", "docs/ci-cd.md"]
        for name in likely:
            if name in self.docs:
                self.add(name, path, "COMPUTED", "MEDIUM", "USUAL_DOCUMENT",
                         "page générale souvent concernée par ce type de fichier ; "
                         "contenu du changement inconnu")

    def _left_out(self, path: str) -> bool:
        return path in self.missing or path.startswith(self._cut)

    def _exists(self, path: str) -> bool:
        """A file or a folder of the studied state. An empty folder is one."""
        return path in self.after.sizes or path in self.after.folders or path in self._filled

    def _absent(self, path: str, folder: bool) -> bool:
        """Nothing at this path, established. Out of this copy or unreadable is not absent."""
        if (sources.ANY_FILE in self.unnamed or folder and sources.ANY_FOLDER in self.unnamed
                or isinstance(self.after, FolderState) and not sources._listed(path)):
            return False
        return not self._left_out(path) and not any(
            path == known or path.startswith(known + "/") or known.startswith(path + "/")
            for known in (*self.missing, *self.after.refused, *self.after.pruned))

    def _linked(self, document: str, path: str) -> bool:
        """A real Markdown link: an example in code or in a comment leads nowhere."""
        if document not in self._targets:
            self._targets[document] = {
                target.rstrip("/") for _, href in doc_links._document(
                    self.docs[document].text).links
                for status, target, _ in [doc_links._destination(href, document, None, "")]
                if status == "internal" and target
            } if sig.suffix(document) in sig.MARKDOWN else set()
        return path in self._targets[document]

    def _spelled(self, document: str, folder: str) -> bool:
        page = self.docs[document]
        return bool(page.in_code(folder)) or sig.fold(folder) + "/" in page.folded

    def removed(self, path: str) -> None:
        move = self.moved_from.get(path)
        if move and move["to"] and move["certainty"] == "CERTAIN":
            what, target = f"a été déplacé vers `{move['to']}`", move["to"]
        elif move:
            what = "n'existe plus ; déplacement possible, à confirmer"
            target = move["to"]
        else:
            what, target = "a été supprimé", None
        names = [path]
        # A folder that vanished with its last file is a broken reference as well.
        for parent in PurePosixPath(path).parents:
            folder = parent.as_posix()
            if folder in self.after.folders and folder not in self._filled:
                self.emptied(path, folder)
            elif folder != "." and folder not in self._filled:
                names.append(folder)
        for name in names:
            for document, (lines, _) in self.cited(name).items():
                self.direct[path].add(document)
                past = [n for n in lines if n <= len(self.docs[document].lines)
                        and PAST.search(self.docs[document].rows[n - 1])]
                subject = f"`{path}`" if name == path else f"le dossier `{name}`"
                linked = self._linked(document, name)
                if linked or set(lines) - set(past):
                    said = (f"{'lien vers' if linked else 'cite'} {subject}, qui {what}"
                            if name == path else f"cite {subject}, qui n'existe plus")
                    # A link to nothing is wrong by itself. What a sentence says of a file that
                    # is gone (use it, create it, remember it) belongs to the reader.
                    impact, weight = "OBSERVED", "STRONG"
                    if self._exists(name):
                        said = f"cite {subject}, remplacé par un dossier ou un fichier du même nom"
                    elif self._generated(name):
                        said += " ; page peut-être produite par le site"
                    elif not self._absent(name, name != path):
                        impact = "NOT_CHECKED"
                        said = f"cite {subject}, hors de la copie étudiée : absence non établie"
                    elif linked:
                        impact = weight = "CONTRADICTION"
                    elif name != path and "/" not in name and not self._spelled(document, name):
                        weight = "WEAK"  # « les scripts » is a word before being a folder
                    if impact == "OBSERVED":
                        said += " ; à relire" if linked else " ; simple mention, à relire"
                    self.add(document, path, impact, weight, GONE, said, lines,
                             old_path=path, new_path=target)
                else:
                    self.add(document, path, "OBSERVED", "MEDIUM", "PAST_REFERENCE",
                             f"cite {subject} au passé ; il {what}", lines,
                             old_path=path, new_path=target)

    def emptied(self, path: str, folder: str) -> None:
        """The folder is still there: a link to it is right, what the page says of it may not be."""
        for document, (lines, _) in self.cited(folder).items():
            self.direct[path].add(document)
            named = (self._linked(document, folder) or "/" in folder
                     or self._spelled(document, folder))
            self.add(document, path, "OBSERVED", "MEDIUM" if named else "WEAK",
                     "CITES_CHANGED_FILE",
                     f"cite le dossier `{folder}`, qui ne contient plus de fichier lisible", lines)

    def paired(self, path: str) -> None:
        """One level only: a diagram source, its export, and the pages showing them."""
        if sig.suffix(path) not in sig.GRAPHIC_DOCS | {".mmd"} or path in self.moved_to:
            return
        stem = path[:-len(sig.suffix(path))]
        source = sig.suffix(path) != ".svg"
        for ending in (".svg", ".png", ".jpg", ".pdf") if source else (".drawio", ".mmd"):
            twin = stem + ending
            known = twin in self.after.sizes or twin in self.missing
            # From names alone, a missing export may simply be outside this copy.
            expected = self.before is None and ending == ".svg"
            if twin == path or twin in self.changed or not (known or expected):
                continue
            self.add(twin, path, "COMPUTED", "STRONG", "DIAGRAM_PAIR",
                     "export de ce schéma, à refaire si le dessin a changé" if source
                     else "source de cet export, à garder identique")
            for page in self.cited(twin):
                self.add(page, path, "COMPUTED", "MEDIUM", "SHOWS_DIAGRAM",
                         f"montre `{twin}`, qui suit `{path}`")

    def modified(self, signals: sig.Signals) -> None:
        path = signals.path
        if not signals.functional:
            self.notes[path] = signals.why_not
            return
        docs = {p: d for p, d in self.docs.items() if p != path}
        values = sorted(signals.values)
        if len(values) > MAX_VALUES:
            self.notes[path] = (f"{len(values)} valeurs retirées : seules les {MAX_VALUES} "
                                "premières sont recherchées")
        for value in values[:MAX_VALUES]:
            hits = {p: lines for p, d in docs.items() if (lines := d.find(value))}
            self.retired(hits, path, "RETIRED_VALUE", "écrit encore", value)
        for name in sorted(signals.names):
            hits = {p: lines for p, d in docs.items()
                    if (lines := d.find(name) if len(name) >= 4 else d.in_code(name))}
            self.retired(hits, path, "RETIRED_NAME", "nomme encore", name)
        for p, document in docs.items():
            if network := sig.network_hits(document, signals.networks):
                self.add(p, path, "COMPUTED", "STRONG", "RETIRED_NETWORK",
                         "donne une adresse de l'ancien réseau", [n for n, _ in network],
                         value=network[0][1])
        self.quantities(signals, docs)
        self.upgrades(signals, docs)
        self.collections(signals, docs)
        self.settings(signals, docs)
        self.commands(signals, docs)
        self.delivery(path, docs)
        self.subjects(signals, docs)

    def retired(self, hits: dict[str, list[int]], path: str, code: str, verb: str,
                value: str) -> None:
        if not hits:
            return
        # A short name lives in many files for other reasons: only a full value is checked.
        alive = code == "RETIRED_VALUE" and self.still_used(value)
        self.spread(hits, path, code, f"{verb} « {value} », retiré de `{path}`"
                    + (" mais encore employé ailleurs" if alive else ""),
                    "WEAK" if alive else "STRONG", value=value)

    def quantities(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        for kind, value in sorted(signals.amounts):
            hits: dict[str, list[int]] = {}
            for p, document in docs.items():
                # Without a unit, only the same sentence tells what the number counts.
                lines = sorted({n for n, k, v in document.quantities() if (k, v) == (kind, value)
                                and document.near(n, signals.context, 0 if kind == "raw" else 6)})
                if lines:
                    hits[p] = lines
            # One digit is everywhere.
            weight = "WEAK" if kind == "raw" and value < 10 else "STRONG"
            shown = f"{value:g}" + {"time": " s", "size": " Mio", "share": " %"}.get(kind, "")
            self.spread(hits, signals.path, "RETIRED_QUANTITY",
                        f"donne encore l'ancienne valeur ({shown}) près du même sujet", weight,
                        most=6, value=shown)

    def upgrades(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        path = signals.path
        for name, old, new in signals.upgrades:
            major = old.split(".")[0] != new.split(".")[0] and "." in old + new
            exact = re.compile(r"(?<![\w.])" + re.escape(old) + r"(?![\w]|\.\d)")
            short = re.compile(r"(?<!\w)" + re.escape(sig.fold(name)) + r"\w*\W{0,3}v?"
                               + re.escape(old.split(".")[0]) + r"(?![\w]|\.\d)")
            named, written = {}, {}
            for p, document in docs.items():
                if not (lines := document.find(name, prefix=len(name) >= 5)):
                    continue
                named[p] = lines
                wrong = [n for n, line in enumerate(document.rows, 1)
                         if "." in old and exact.search(line) or major and short.search(line)]
                if wrong:
                    written[p] = wrong
            self.spread(written, path, "OLD_VERSION",
                        f"écrit encore {name} {old} ; la source dit {new}", "STRONG", value=old)
            if major:
                self.spread(named, path, "MAJOR_VERSION",
                            f"parle de {name}, qui change de version majeure ({old} → {new})",
                            "MEDIUM", value=name)
                self.spread({p: lines for p, d in docs.items()
                             if (lines := [n for n, line in enumerate(d.rows, 1)
                                           if MAJOR.search(line)])},
                            path, "MAJOR_PROCEDURE",
                            f"procédure qui dépend d'une version majeure ; {name} passe de "
                            f"{old} à {new}", "STRONG", value=name)

    def collections(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        for group in signals.collections:
            members, size = group["members"], group["size"]
            what = " et ".join(x for x in (
                "ajout de " + ", ".join(group["added"][:3]) if group["added"] else "",
                "retrait de " + ", ".join(group["removed"][:3]) if group["removed"] else "") if x)
            hits, counted = {}, {}
            words = [w for w, n in sig.NUMBERS.items() if n == size]
            number = re.compile(r"\b(?:" + "|".join([str(size), *words]) + r")\s+(\w{3,}[sx])\b")
            for p, document in docs.items():
                seen = [lines for names in members if (lines := sorted(
                    {n for name in names for n in (document.find(name, prefix=len(name) >= 5)
                     if len(name) >= 3 else document.in_code(name))}))]
                if len(seen) * 3 >= size * 2:
                    hits[p] = sorted({lines[0] for lines in seen})
                elif group["alike"]:
                    lines = [document.line(m.start()) for m in number.finditer(document.folded)
                             if m[1] not in sig._UNITS]
                    if lines:
                        counted[p] = lines
            reason = f"énumère les éléments de « {group['name']} » ; {what}"
            # After an addition a drawing is incomplete, not wrong: text comes first.
            drawn = {p for p in hits if docs[p].kind == "labels" and not group["removed"]}
            self.spread({p: h for p, h in hits.items() if p not in drawn}, signals.path,
                        "LISTS_SIBLINGS", reason, "STRONG")
            self.spread({p: h for p, h in hits.items() if p in drawn}, signals.path,
                        "LISTS_SIBLINGS", reason, "MEDIUM")
            self.spread(counted, signals.path, "COUNTS_SIBLINGS",
                        f"compte {size} éléments ; « {group['name']} » en avait {size} ({what})",
                        "STRONG", most=6)

    def settings(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        """A page listing the settings of a file is incomplete when one is added."""
        known, came = sorted(signals.settings), sorted(signals.new_settings)
        if len(known) < 2 or not came:
            return
        hits = {}
        for p, document in docs.items():
            seen = [lines[0] for name in known if (lines := document.find(name))]
            if len(seen) >= 2 and len(seen) * 3 >= len(known) * 2 and not all(
                    document.find(name) for name in came):
                hits[p] = sorted(set(seen))
        self.spread(hits, signals.path, "LISTS_SETTINGS",
                    f"énumère les réglages de `{signals.path}` ; ajout de "
                    + ", ".join(came[:3]), "STRONG")

    def projects(self, state: State) -> dict[tuple[str, str], _Commands]:
        """Commands each folder offers: its own file and the files really included from it."""
        if (known := self._projects.get(id(state))) is not None:
            return known
        names = [p for p in state.sizes if not sig.is_historical(p) and sig.offers_commands(p)]
        state.load(names)
        mains: dict[tuple[str, str], tuple[int, str]] = {}
        for path in names:
            folder, name = posixpath.split(path)
            for tool, files in sig.MAIN_FILES.items():
                if name in files:
                    rank = (files.index(name), path)
                    mains[tool, folder] = min(rank, mains.get((tool, folder), rank))
        found = self._projects[id(state)] = {}
        texts: dict[str, tuple[set[str], list[str], bool]] = {}
        for (tool, folder), (_, main) in mains.items():
            offer = found[tool, folder] = _Commands()
            queue = [main]
            while queue:
                path = queue.pop()
                if path in offer.files:
                    continue
                if len(offer.files) >= MAX_INCLUDED:
                    offer.unsure = True
                    break
                offer.files.add(path)
                if path not in texts:
                    text = self.text(state, path) or ""
                    texts[path] = (sig.targets(sig.MAIN_FILES[tool][0], text),
                                   *sig.included(tool, text))
                commands, names, unsure = texts[path]
                offer.commands |= commands
                offer.unsure |= unsure or len(names) > MAX_INCLUDED
                # Make reads an included name from the folder where it runs, Just from the file.
                start = folder if tool == "make" else posixpath.dirname(path)
                for name in names[:MAX_INCLUDED]:
                    target = posixpath.normpath(posixpath.join(start, name))
                    if target in state.sizes:
                        queue.append(target)
                    elif any(c in name for c in "*?["):
                        queue += [p for p in state.sizes if posixpath.dirname(p)
                                  == posixpath.dirname(target) and fnmatch.fnmatchcase(p, target)]
        return found

    def command_folders(self, command: str, path: str) -> tuple[set[str], set[str], bool]:
        """Folders where a command stopped working, those where it still works, and whether an
        unreadable inclusion may still give it."""
        assert self.before is not None
        tool = command.split()[0]
        origin = next((str(m["from"]) for m in self.moves if m["to"] == path), path)
        old, new = self.projects(self.before), self.projects(self.after)
        kept = {folder for (kind, folder), offer in new.items()
                if kind == tool and sig.offered(command, offer.commands)}
        users = {folder for (kind, folder), offer in old.items()
                 if kind == tool and origin in offer.files}
        # Included by nobody we can read: the file stands for its own folder.
        gone = (users or {posixpath.dirname(origin)}) - kept
        loose = any(offer.unsure for (kind, folder), offer in new.items()
                    if kind == tool and folder in gone) or not users
        if loose and self._everywhere is None:
            self._everywhere = [sig.targets(p, self.text(self.after, p) or "")
                                for p in self.after.sizes
                                if sig.offers_commands(p) and not sig.is_historical(p)]
        return gone, kept, loose and any(
            sig.offered(command, known) for known in self._everywhere or ())

    def typed_in(self, tool: str, folder: str) -> str:
        """Folder whose command file is used from here. Make does not look further up."""
        known = {f for state in (self.before, self.after) if state is not None
                 for kind, f in self.projects(state) if kind == tool}
        while folder and folder not in known:
            folder = posixpath.dirname(folder)
        return folder

    def retired_command(self, command: str, path: str, docs: dict[str, sig.Document]) -> None:
        gone, kept, loose = self.command_folders(command, path)
        if not gone:
            return
        if self._folders is None:
            self._folders = {""} | {str(parent) for p in self.after.sizes
                                    for parent in PurePosixPath(p).parents if str(parent) != "."}
        exact, tool = sig.command_pattern(command), command.split()[0]
        sure: dict[str, list[int]] = {}
        unsure: dict[str, list[int]] = {}
        for p, document in docs.items():
            if not any(exact.search(span) for span in document.code):
                continue
            base = self.typed_in(tool, posixpath.dirname(p))
            others = (kept if base in gone else gone if base in kept else kept | gone) - {base, ""}
            for folder in others:
                if (p, folder) not in self._named:
                    self._named[p, folder] = bool(document.find(folder))
            named = any(self._named[p, folder] for folder in others)
            for number, folder, said in sig.command_uses(document, exact, base, self._folders):
                folder = folder if tool == "make" and said else self.typed_in(tool, folder)
                if folder in kept:
                    if not said and named:
                        unsure.setdefault(p, []).append(number)
                elif loose or kept and not said and (named or folder not in gone):
                    unsure.setdefault(p, []).append(number)
                else:
                    sure.setdefault(p, []).append(number)
        reason = f"donne encore la commande « {command[:80]} », retirée de `{path}`"
        self.spread(sure, path, "RETIRED_COMMAND", reason, "STRONG")
        self.spread({p: lines for p, lines in unsure.items() if p not in sure}, path,
                    "RETIRED_COMMAND", reason + " ; une commande du même nom existe ailleurs : "
                    "à vérifier selon le dossier", "MEDIUM")

    def commands(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        for command in sorted(signals.commands):
            if not sig.is_document(signals.path):
                self.retired_command(command, signals.path, docs)
                continue
            hits = {p: d.find(command) for p, d in docs.items() if command in d.code}
            self.spread(hits, signals.path, "RETIRED_COMMAND",
                        f"donne encore la commande « {command[:80]} », retirée de "
                        f"`{signals.path}`", "STRONG")
        if signals.words:
            for p, (lines, linked) in self.cited(signals.path).items():
                rows = self.docs[p].rows
                shared = [(n, w) for n in lines if n <= len(rows)
                          for w in sorted(signals.words) if re.search(rf"\b{re.escape(w)}\b",
                                                                      rows[n - 1])]
                if linked and shared:
                    self.add(p, signals.path, "COMPUTED", "STRONG", "SUMMARY_OUTDATED",
                             f"résume `{signals.path}` avec « {shared[0][1]} », mot retiré du "
                             "texte", [n for n, _ in shared])

    def delivery(self, path: str, docs: dict[str, sig.Document]) -> None:
        """A delivery chain behaves differently: pages describing it, not every mention."""
        if not path.startswith(".github/workflows/") or self._only_actions(path):
            return
        hits = {}
        for p, document in docs.items():
            name = PurePosixPath(p).stem.casefold()
            title = document.rows[0] if document.rows else ""
            lines = [n for n, line in enumerate(document.rows, 1) if DELIVERY.search(line)]
            if lines and (name == "status" or DELIVERY.search(name.replace("_", " "))
                          or DELIVERY.search(title)):
                hits[p] = lines
        self.spread(hits, path, "DESCRIBES_DELIVERY",
                    f"décrit la chaîne de contrôle ou de livraison ; `{path}` change", "MEDIUM",
                    most=4)

    def _only_actions(self, path: str) -> bool:
        assert self.before is not None
        old, new = (self.text(s, path) or "" for s in (self.before, self.after))
        def bare(text: str) -> list[str]:
            return [re.sub(r"(uses:\s*[^@\s]+)@\S+.*", r"\1", line) for line in text.splitlines()]
        return bare(old) == bare(new)

    def subjects(self, signals: sig.Signals, docs: dict[str, sig.Document]) -> None:
        for subject in sorted(signals.subjects):
            pattern = re.compile(r"\b" + re.escape(subject))
            hits = {p: [n for n, line in enumerate(d.rows, 1) if pattern.search(line)]
                    for p, d in docs.items() if pattern.search(d.folded)}
            current = [p for p in hits if not sig.is_historical(p)]
            # A rare word designates a subject; a frequent one does not.
            if 0 < len(current) <= max(3, min(MAX_SUBJECT_PAGES, len(docs) // 12)):
                self.spread(hits, signals.path, "SAME_SUBJECT",
                            f"parle du réglage modifié (« {subject}… »)", "MEDIUM")

    # --- whole project ----------------------------------------------------------------

    def anchors(self, pairs: dict[str, tuple[str, str]]) -> None:
        for path, (old, new) in pairs.items():
            if sig.suffix(path) not in sig.MARKDOWN:
                continue
            current = doc_links._document(new)
            lost = doc_links._document(old).anchors - current.anchors
            for name, document in self.docs.items():
                if not lost or path not in self.links.get(name, ()) and name != path:
                    continue
                for line, href in doc_links._document(document.text).links:
                    status, target, anchor = doc_links._destination(href, name, None, "")
                    if status == "internal" and target == path and anchor in lost:
                        self.direct[path].add(name)
                        # Declared for a site generator. Shown in code or a comment is not.
                        own = anchor in current.declared
                        self.add(name, path, "NOT_CHECKED" if own else "CONTRADICTION",
                                 "WEAK" if own else "CONTRADICTION", "BROKEN_ANCHOR",
                                 f"lien vers `{path}#{anchor}`, "
                                 + ("ancre propre au générateur du site" if own
                                    else "titre qui n'existe plus"), [line])

    def new_links(self) -> None:
        """Links that a changed or moved page breaks itself."""
        if self.before is None:
            return
        for path in self.changed:
            if path not in self.links:
                continue
            origin = str(self.moved_to[path]["from"]) if path in self.moved_to else path
            old = self.text(self.before, origin)
            # Already leading nowhere before this change.
            known = {posixpath.relpath(t, posixpath.dirname(origin) or ".")
                     for t in _links(origin, old or "")
                     if t not in self.before.sizes and t not in self.before.folders}
            for target in sorted(self.links[path]):
                spelled = posixpath.relpath(target, posixpath.dirname(path) or ".")
                if self._exists(target) or spelled in known:
                    continue
                if not self._linked(path, target):
                    continue
                before = target in self.before.sizes
                # Only a text or a document is surely not the name of a folder.
                folder = not (before or sig.is_document(target)
                              or sources._is_text(PurePosixPath(target)))
                proven = (self._absent(target, folder) and not self._generated(target)
                          and (before or target in self.before.folders or not self.missing))
                self.add(path, path, "CONTRADICTION" if proven else "NOT_CHECKED",
                         "CONTRADICTION" if proven else "WEAK", "BROKEN_LINK",
                         f"lien vers `{target}`, absent de l'état étudié"
                         + ("" if proven else " (page peut-être produite par le site)"
                            if self._generated(target) else " (copie incomplète)"))

    def _generated(self, target: str) -> bool:
        """« guide » or « guide.html » may be made from « guide.md », « {{ x }} » from a model."""
        stem = target.removesuffix(".html").removesuffix(".htm")
        return "{" in target or PurePosixPath(stem).suffix == "" and any(
            stem + kind in self.after.sizes for kind in sig.TEXT_DOCS)

    def contract(self) -> None:
        files = [{"path": p, "git_blob": p} for p in self.after.sizes]
        limit = coherence.MAX_READ

        def blob_of(state: State) -> Any:
            return lambda path: (state.read(path, limit)
                                 if state.sizes.get(path, limit) <= MAX_DOC_BYTES else None)
        audit = _ContractAudit({"files": files}, blob_of(self.after))
        earlier = None if self.before is None else _ContractAudit(
            {"files": [{"path": p, "git_blob": p} for p in self.before.sizes]},
            blob_of(self.before))
        for rule in self.rules:
            if rule["kind"] == "review":
                self._review(rule)
            elif rule["kind"] == "version":
                self._version(rule, audit, earlier)

    def _review(self, rule: dict[str, Any]) -> None:
        for target in rule["review"]:
            if target not in self.after.sizes and target not in self.missing:
                self.rule_errors.append({"id": rule["id"], "document": target,
                                         "reason": "document de la règle introuvable"})
        for path in self.changed:
            if self.before is not None and path not in self.kinds:
                continue
            if not any(coherence.matches(pattern, path) for pattern in rule["when"]):
                continue
            if rule["contains"] is not None:
                texts = [self.text(s, path) or "" for s in (self.before, self.after)
                         if s is not None]
                if self.before is None:
                    self.rule_errors.append({
                        "id": rule["id"], "document": path,
                        "reason": "valeur déclencheuse non comparée : état précédent absent"})
                else:
                    lost, gained = sig.split_lines(*texts)
                    if not any(rule["contains"] in x for x in [*(t for _, t in lost), *gained]):
                        continue
            for target in rule["review"]:
                self.add(target, path, "DECLARED", "DECLARED", "REVIEW_RULE",
                         f"règle « {rule['id']} » : `{path}` change, relire cette page",
                         rule=rule["id"], strict=rule["strict"])

    def _version(self, rule: dict[str, Any], audit: _ContractAudit,
                 earlier: _ContractAudit | None) -> None:
        source = rule["authority"]["path"]
        paths = [d["path"] for d in rule["declarations"]]
        touched = [p for p in (source, *paths) if p in self.changed
                   and (self.before is None or p in self.kinds)]
        if not touched:
            return
        result = audit.compare(rule)
        previous = {} if earlier is None else {
            i: d for i, d in enumerate(earlier.compare(rule)["declarations"])}
        value = result["authority"].get("value")
        for index, item in enumerate(result["declarations"]):
            if item["comparison"] == "match" or not (source in touched or item["path"] in touched):
                continue
            if item["comparison"] == "version_drift" and _compatible(item["value"], str(value)):
                self.add(item["path"], touched[0], "DECLARED", "DECLARED", "VERSION_RULE",
                         f"règle « {rule['id']} » : {item['value']} écrit ici, {value} dans "
                         f"`{source}` ; peut-être la même version, à relire",
                         [item["line"]] if item["line"] else [], rule=rule["id"],
                         value=item["value"], expected=value)
            elif item["comparison"] == "version_drift":
                old = previous.get(index, {})
                extra = " (écart déjà présent avant)" if (
                    old.get("comparison") == "version_drift") else ""
                self.add(item["path"], touched[0], "CONTRADICTION", "CONTRADICTION",
                         "VERSION_DRIFT", f"règle « {rule['id']} » : {item['value']} écrit ici, "
                         f"{value} dans `{source}`{extra}",
                         [item["line"]] if item["line"] else [], rule=rule["id"],
                         value=item["value"], expected=value)
            else:
                self.add(item["path"], touched[0], "DECLARED", "DECLARED", "VERSION_RULE",
                         f"règle « {rule['id']} » : copie de la version de `{source}`, "
                         f"non vérifiable ({item['status']})", rule=rule["id"])

    def co_changes(self, signals: dict[str, sig.Signals]) -> None:
        # A wide commit mixes subjects: it says nothing about one pair of files.
        commits = [set(c) for c in self.history["commits"] if 2 <= len(c) <= MAX_COMMIT_FILES]
        if not commits:
            return
        counts = Counter(p for c in commits for p in c)
        for path in self.changed:
            origin = str(self.moved_to[path]["from"]) if path in self.moved_to else path
            if (path in signals and not signals[path].functional or sig.is_historical(path)
                    or self.before is not None and self.kinds.get(path) != "MODIFIED"):
                continue
            mine = [c for c in commits if origin in c]
            for name, together in Counter(p for c in mine for p in c if p != origin).items():
                if name not in self.reader.status or together < 2 or together * 2 < len(mine):
                    continue
                # A page touched by every commit follows the calendar, not this file.
                if counts[name] * 2 > len(commits) and len(commits) >= 6:
                    continue
                steady = PurePosixPath(name).stem.casefold() not in GENERAL
                self.add(name, path, "COMPUTED", "MEDIUM" if steady else "WEAK",
                         "CHANGED_TOGETHER",
                         f"modifié avec `{path}` dans {together} commits sur {len(mine)} "
                         "déjà connus", observations=together, commits=len(mine))

    # --- report -----------------------------------------------------------------------

    def report(self) -> list[dict[str, Any]]:
        rows = []
        for path, items in self.found.items():
            items.sort(key=lambda x: (ORDER[x["weight"]], x["code"] == SUBJECT,
                                      x["code"], x["change"], x["reason"]))
            best = items[0]
            status = self.reader.status.get(path)
            if status is None and path not in self.after.sizes:
                status = {"state": "NOT_FOUND", "reason": "document introuvable"}
            rows.append({
                "path": path, "impact": best["impact"], "weight": best["weight"],
                "proven": best["impact"] == "CONTRADICTION", "queue": "LATER",
                "document_state": status["state"] if status else "READ",
                "document_sha256": self._digest(path),
                "reason": best["reason"], "evidence": items,
            })
        rows.sort(key=_rank)
        limit = ordinary_limit(sum(sig.suffix(p) in sig.MARKDOWN for p in self.reader.status))
        room = float("inf") if limit is None else limit
        for row in rows:
            if row["weight"] in ("CONTRADICTION", "DECLARED"):
                row["queue"] = "NOW"
            elif row["weight"] == "STRONG" or row["weight"] == "MEDIUM" and room > 0:
                row["queue"] = "NOW"
                # A page naming a file that is gone never takes the place of another hint.
                room -= row["evidence"][0]["code"] != GONE
        return rows

    def _digest(self, path: str) -> str | None:
        raw = self.after.read(path, MAX_DOC_BYTES)
        return None if raw is None or self.after.sizes[path] > MAX_DOC_BYTES else (
            hashlib.sha256(raw).hexdigest())


def _rank(row: dict[str, Any]) -> tuple[Any, ...]:
    """At equal weight: more independent reasons, then a fact before a calculation.

    The comparison by subject only takes the room the other hints leave: it neither ranks a
    page before theirs nor counts as one more reason. Evidence is already sorted.
    """
    same = [e for e in row["evidence"] if e["weight"] == row["weight"]]
    return (ORDER[row["weight"]], row["evidence"][0]["code"] == SUBJECT,
            row["weight"] != "STRONG" or row["evidence"][0]["code"] != GONE,
            -len({e["code"] for e in same if e["code"] != SUBJECT}),
            all(e["impact"] != "OBSERVED" for e in same), row["path"])


def load_rules(state: State, extra: object = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Repository contract, then private relations. An invalid contract is said, not guessed."""
    summary: dict[str, Any] = {"state": "ABSENT", "path": coherence.DEFAULT_CONTRACT, "count": 0}
    rules: list[dict[str, Any]] = []
    raw = state.read(coherence.DEFAULT_CONTRACT, MAX_DOC_BYTES)
    if raw is not None:
        try:
            rules = coherence._rules(json.loads(raw.decode("utf-8-sig"),
                                                object_pairs_hook=_json_object))
            summary["state"] = "APPLIED"
        except (ValueError, RecursionError) as error:
            summary.update(state="INVALID", reason=str(error)[:200])
    if extra:
        added = coherence._rules({"schema": 1, "checks": extra})
        if {r["id"] for r in added} & {r["id"] for r in rules}:
            raise ValueError("identifiant de règle déjà employé par le contrat du dépôt")
        rules = rules + added
        if summary["state"] == "ABSENT":
            summary["state"] = "APPLIED"
    return rules, {**summary, "count": len(rules)}


def _closed(before: State, after: State) -> dict[str, str]:
    """Earlier files under a folder that can no longer be opened: unknown, not deleted."""
    shut = {path for path, reason in after.refused.items() if reason == "READ_ERROR"}
    return {path: "dossier illisible" for path in before.sizes if path not in after.sizes and any(
        parent.as_posix() in shut for parent in PurePosixPath(path).parents)} if shut else {}


def _provenance(state: State) -> tuple[dict[str, str], int]:
    """What the GitHub import left out of this copy."""
    raw = state.read(PROVENANCE, MAX_DOC_BYTES)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}, 0
    if not isinstance(data, dict):
        return {}, 0
    skipped = data.get("skipped")
    return sources.left_out(data), skipped if type(skipped) is int else 0


def analyse(after: State, changed: list[str] | None = None, *, before: State | None = None,
            rules: object = None, history: dict[str, Any] | None = None,
            missing: dict[str, str] | None = None) -> dict[str, Any]:
    """Compare two states when both exist; otherwise report from names only."""
    actual = differences(before, after) if before is not None else {}
    if changed is None:
        if before is None:
            raise ValueError("chemins modifiés ou état précédent requis")
        if len(actual) > MAX_DETECTED:
            raise ValueError(f"plus de {MAX_DETECTED} fichiers modifiés : réduire l'écart")
        changed = list(actual)
    elif (not isinstance(changed, list) or not 1 <= len(changed) <= MAX_CHANGES
          or any(not isinstance(path, str) for path in changed)
          or len(changed) != len(set(changed))):
        raise ValueError("1 à 25 chemins différents requis")
    changed = [_relative(path) for path in changed]
    imported, skipped = _provenance(after)
    absent = {**(_closed(before, after) if before is not None else {}), **imported,
              **(missing or {})}
    rows, contract = load_rules(after, rules)
    unnamed = absent.keys() & {sources.ANY_FILE, sources.ANY_FOLDER}
    for mark in unnamed:
        del absent[mark]
        imported.pop(mark, None)
    work = _Analysis(after, before, changed, rows, history, absent, unnamed)
    work.run()
    impacts = work.report()
    states = [work.reader.status[p] for p in sorted(work.reader.status)]
    complete = {"READ", "NO_VISIBLE_TEXT"}
    findings = []
    for path in changed:
        direct = sorted(p for p in work.direct[path] if not sig.is_historical(p))
        others = [r for r in impacts if r["path"] not in work.direct[path]
                  and any(e["change"] == path for e in r["evidence"])]
        findings.append({
            "changed": path,
            "source_state": "FOUND" if path in after.sizes else "NOT_CHECKED",
            "change": work.kinds.get(path, "UNCHANGED" if before is not None else "NOT_COMPARED"),
            "note": work.notes.get(path, ""),
            "direct_references": direct,
            "potential_review": [
                {"path": r["path"], "state": "FOUND" if r["path"] in after.sizes
                 else "NOT_CHECKED"} for r in others],
            "historical_references": sorted(work.old_mentions.get(path, ())),
            "notion": "NOT_CHECKED_EXPLICIT_EXPORT_REQUIRED",
        })
    limits = list(LIMITATIONS)
    if before is None:
        limits.append("Previous state not provided: old values, moves and deletions are unknown")
    if work.history["state"] != "COMPLETE":
        limits.append(f"Commit history {work.history['state']}: past co-changes may be missing")
    if contract["state"] != "APPLIED":
        limits.append(f"Documentary contract {contract['state']}: no declared relation applied")
    limits += work.limits
    return {
        "schema": 2, "assessment": "REVIEW_QUEUE_NOT_SYNCHRONIZATION",
        "mode": "COMPARED" if before is not None else "NAMES_ONLY",
        "documents_scanned": len(work.docs), "impacts": impacts, "changes": findings,
        "moves": work.moves,
        "changes_not_requested": sorted(set(actual) - set(changed)),
        "documents_not_read": [s for s in states if s["state"] not in complete],
        "coverage": {
            "documents": states,
            "by_state": dict(sorted(Counter(s["state"] for s in states).items())),
            "historical_documents": sorted(p for p in work.reader.status if sig.is_historical(p)),
            "other_files": sum(not sig.is_document(p) for p in after.sizes),
            "folders_not_entered": sorted(after.pruned),
            "import_exclusions": skipped,
            "import_exclusions_not_named": max(0, skipped - len(imported)) if skipped else 0,
            "history": {"state": work.history["state"],
                        "commits": len(work.history["commits"])},
            "contract": {**contract, "errors": work.rule_errors},
            "usual_reading_limit": ordinary_limit(
                sum(sig.suffix(p) in sig.MARKDOWN for p in work.reader.status)),
        },
        "sources": [{"path": p, "before": before.identity(p) if before else None,
                     "after": after.identity(p)} for p in changed],
        "limitations": limits,
    }


def inspect(root: Path, changed: list[str] | None = None, *, before: Path | None = None,
            rules: object = None, history: dict[str, Any] | None = None,
            missing: dict[str, str] | None = None) -> dict[str, Any]:
    """Local folders. ``before`` is the previous copy of the same project."""
    return analyse(FolderState(root), changed, rules=rules, history=history, missing=missing,
                   before=None if before is None else FolderState(before))


def inspect_git(root: Path, base: str, target: str, changed: list[str] | None = None, *,
                rules: object = None) -> dict[str, Any]:
    """Two exact commits of a local clone, without touching its files."""
    return analyse(GitState(root, target), changed, before=GitState(root, base), rules=rules,
                   history=git_history(root, base))


def _established(report: dict[str, Any]) -> dict[str, Any]:
    """The report as it would be if nothing had been compared by subject."""
    rows = []
    for row in report["impacts"]:
        if solid := [e for e in row["evidence"] if e["code"] != SUBJECT]:
            best = solid[0]
            rows.append({**row, "evidence": solid, "queue": "LATER" if best["weight"] == "WEAK"
                         else row["queue"], **{k: best[k] for k in ("impact", "weight", "reason")}})
    rows.sort(key=_rank)
    named: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        for change in {e["change"] for e in row["evidence"]}:
            named[change].append(row["path"])
    changes = []
    for change in report["changes"]:
        note = change["note"].removesuffix(NOT_SEARCHED).removesuffix(" ; ")
        # Only this comparison reads a file added or removed: without it, no such note.
        if change["change"] in ("ADDED", "REMOVED"):
            note = note.removesuffix(NOT_COMPARED)
        known = {x["path"]: x for x in change["potential_review"]}
        changes.append({**change, "note": note, "potential_review": [
            known[path] for path in named[change["changed"]] if path in known]})
    return {**report, "impacts": rows, "changes": changes, "limitations": [
        x for x in report["limitations"] if not x.startswith(SUBJECT_LIMIT)]}


def _with_subjects(report: dict[str, Any], firm: dict[str, Any], lines: int, reasons: int,
                   chosen: list[tuple[str, str]], notes: bool, limit: bool) -> dict[str, Any]:
    """``firm`` once cut, then the ``chosen`` (page, change) pairs that still find a place."""
    solid = {r["path"]: r["evidence"][:reasons] for r in firm["impacts"][:lines]}
    rows, shown = [], set()
    free = lines - len(solid)
    for row in report["impacts"]:
        path = row["path"]
        kept = solid.get(path, [])
        extra = [e for e in row["evidence"] if e["code"] == SUBJECT
                 and (path, e["change"]) in chosen][:reasons - len(kept)]
        if path not in solid:
            if not extra or not free:
                continue
            free -= 1
        shown |= {(path, e["change"]) for e in extra}
        evidence = [e for e in row["evidence"] if e in extra or e in kept]
        rows.append({**row, "evidence": evidence,
                     "impact": evidence[0]["impact"], "reason": evidence[0]["reason"]})
    changes = []
    for change, plain in zip(report["changes"], firm["changes"], strict=True):
        kept = {x["path"] for x in plain["potential_review"][:lines]}
        more = [x["path"] for x in change["potential_review"] if x["path"] not in kept
                and (x["path"], change["changed"]) in shown][:lines - len(kept)]
        changes.append({**change, "note": change["note"] if notes else plain["note"],
                        "potential_review": [x for x in change["potential_review"]
                                             if x["path"] in kept or x["path"] in more]})
    return {**report, "impacts": rows, "changes": changes,
            "limitations": report["limitations"] if limit else firm["limitations"]}


def _shorten(view: dict[str, Any], whole: dict[str, Any], lines: int,
             reasons: int) -> dict[str, Any]:
    """What an agent receives of ``view``. Totals and cuts are those of the ``whole`` report."""
    lists = ("direct_references", "potential_review", "historical_references")
    counts = {r["path"]: len(r["evidence"]) for r in whole["impacts"]}
    rows = [{**{k: r[k] for k in ("path", "queue", "impact", "document_state", "reason")},
             "evidence": [{k: e[k] for k in ("impact", "code", "change", "reason", "lines")}
                          for e in r["evidence"][:reasons]],
             "evidence_total": counts[r["path"]]} for r in view["impacts"][:lines]]
    coverage = {k: v for k, v in view["coverage"].items()
                if k not in ("documents", "historical_documents", "folders_not_entered")}
    changes = [{**c, **{k: c[k][:lines] for k in lists}} for c in view["changes"][:lines]]
    result = {**{k: view[k] for k in ("schema", "assessment", "mode", "documents_scanned",
                                      "limitations")},
              "impacts": rows, "changes": changes, "moves": view["moves"][:lines],
              "documents_not_read": view["documents_not_read"][:lines],
              "changes_not_requested": view["changes_not_requested"][:lines],
              "coverage": coverage,
              "totals": {k: len(whole[k]) for k in ("impacts", "changes", "moves",
                         "documents_not_read", "changes_not_requested")}}
    result["shortened"] = (
        any(len(result[k]) < result["totals"][k] for k in result["totals"])
        or any(len(r["evidence"]) < r["evidence_total"] for r in rows)
        or len(view["limitations"]) < len(whole["limitations"])
        or any(short["note"] != c["note"] or any(len(short[k]) < len(c[k]) for k in lists)
               for short, c in zip(changes, whole["changes"], strict=False)))
    return result


def brief(report: dict[str, Any], budget: int = 24_000) -> dict[str, Any]:
    """Same report for an agent, whose answer is limited. Every cut is counted.

    The cut is decided on the established consequences alone. What the comparison by subject
    adds then fills the bytes that remain, or is left out: it can never cost one of them.
    """
    def fits(result: dict[str, Any]) -> bool:
        return len(json.dumps(result, ensure_ascii=False).encode()) <= budget

    firm = _established(report)
    for lines, reasons in ((60, 4), (30, 3), (15, 2), (6, 1), (2, 1)):
        if fits(_shorten(firm, firm, lines, reasons)):
            break
    else:
        raise ValueError("rapport trop long pour l'outil : réduire les chemins modifiés")
    pairs = [(r["path"], e["change"]) for r in report["impacts"] for e in r["evidence"]
             if e["code"] == SUBJECT]
    for count, notes, limit in ((len(pairs), True, True), *(
            (n, False, True) for n in range(len(pairs), -1, -1)), (0, False, False)):
        result = _shorten(_with_subjects(report, firm, lines, reasons, pairs[:count], notes,
                                         limit), report, lines, reasons)
        if fits(result):
            return result
    # The true totals may take a few more digits than those of the established part.
    del result["coverage"]["other_files"]
    result["shortened"] = True
    return result


def as_text(report: dict[str, Any]) -> str:
    """The queue in plain sentences."""
    names = {"CONTRADICTION": "Contradiction démontrée", "DECLARED": "Relecture obligatoire",
             "OBSERVED": "Citation constatée", "COMPUTED": "Indice", "NOT_CHECKED": "Non vérifié"}
    lines = []
    for queue, title in (("NOW", "À relire maintenant"), ("LATER", "À consulter ensuite")):
        rows = [r for r in report["impacts"] if r["queue"] == queue]
        lines += [f"{title} : {len(rows)}"]
        for row in rows:
            lines.append(f"- {row['path']} — {names[row['impact']]}")
            seen: set[str] = set()
            for item in row["evidence"]:
                if item["reason"] in seen:
                    continue
                seen.add(item["reason"])
                where = f" (ligne {', '.join(map(str, item['lines']))})" if item["lines"] else ""
                lines.append(f"    {item['reason']}{where}")
    notes = [f"- {c['changed']} : {c['note']}" for c in report["changes"] if c["note"]]
    lines += ["Remarques sur les fichiers modifiés :", *notes] if notes else []
    lines.append(f"Non lus en entier : {len(report['documents_not_read'])}")
    lines += [f"- {x['path']} — {x['state']} : {x['reason']}"
              for x in report["documents_not_read"]]
    coverage = report["coverage"]
    lines.append(f"Historique : {coverage['history']['state']}. "
                 f"Règles : {coverage['contract']['state']}. Mode : {report['mode']}.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Préparer une revue d'impact documentaire locale")
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--changed", action="append")
    parser.add_argument("--before", type=Path, help="copie précédente du même projet")
    parser.add_argument("--base", help="commit de départ (SHA complet), dans un clone")
    parser.add_argument("--target", help="commit d'arrivée (SHA complet)")
    parser.add_argument("--rules", type=Path, help="relations privées, même format que le contrat")
    parser.add_argument("--text", action="store_true", help="phrases simples au lieu du JSON")
    args = parser.parse_args(argv)
    try:
        if bool(args.base) != bool(args.target) or args.base and args.before:
            raise ValueError("--base et --target vont ensemble, sans --before")
        extra = None
        if args.rules:
            extra = json.loads(args.rules.read_text(encoding="utf-8"),
                               object_pairs_hook=_json_object)["checks"]
        result = (inspect_git(args.path, args.base, args.target, args.changed, rules=extra)
                  if args.base else
                  inspect(args.path, args.changed, before=args.before, rules=extra))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"assessment": "REFUSED", "reason": str(error)},
                         ensure_ascii=False))
        return 2
    print(as_text(result) if args.text else json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
