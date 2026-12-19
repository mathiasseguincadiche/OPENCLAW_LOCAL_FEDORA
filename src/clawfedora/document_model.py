"""Common intermediate model of printed documents (G03-1b).

Markdown and the structured contract V1 both become a list of ``(kind, value)``
parts that the PDF, DOCX and ODT renderers read. This module holds what the
three renderers share, so a rule is written once:

* inline text: a ``Rich`` value is a tuple of ``Run`` (bold, italic, code, internal
  link); a plain ``str`` is still accepted, so V1.0 text keeps its literal meaning;
* lists: one flat ``Item`` per item or continuation paragraph, with its depth, its
  list and its explicit number, so numbering survives a page, a table or a code
  block between two items;
* code: ``Code`` keeps the declared language and the list depth;
* anchors: the stable identifier of each heading (rule below) and its link
  resolution, with a diagnostic for an unknown or ambiguous target;
* the table of contents rule, applied identically to the three formats.

Heading identifiers (Markdown). The rule is GitHub's, so links written for a
repository keep working:

1. the heading's visible text, normalised to NFC and lower-cased;
2. every character that is not a letter, a combining mark, a digit, ``_``, ``-``
   or a space is removed (punctuation, apostrophes, symbols, emoji);
3. each space becomes ``-``; an empty result becomes ``section``;
4. a repeated identifier gets ``-1``, ``-2``… in document order (the first keeps the
   bare form), skipping any identifier already taken.

A link ``#cible`` (percent-encoding accepted) resolves to the identifier equal to
``cible``; otherwise to the single identifier equal to it once accents are folded
and repeated hyphens collapsed (``#procedure-de-restauration`` reaches
``procédure-de-restauration``). No match, or several, refuses the export with the
closest identifiers. Identifiers declared by the V1 contract are used as they are.
"""
from __future__ import annotations

import difflib
import hashlib
import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import unquote

from clawfedora.document_limits import (
    DOCUMENT_LIST_DEPTH,
    LINK,
    STRUCTURE,
    RenderRefused,
)

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BULLETS = ("•", "◦", "▪", "–")
# A table of contents is added when a document has enough sections to need one,
# judged on content so the three formats agree (see docs/PRINT_DOCUMENTS.md).
TOC_AUTO_ENTRIES = 8
TOC_AUTO_CHARS = 1500
TOC_DEPTH = 3  # levels listed: the section level and two below it
TOC_MODES = frozenset({"auto", "always", "never"})


@dataclass(frozen=True)
class Run:
    """A piece of text with one set of marks; ``target`` is an internal anchor."""

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    target: str | None = None


Rich = tuple[Run, ...]


@dataclass(frozen=True)
class Item:
    """One list item (``label`` set) or one continuation paragraph (``label`` empty)."""

    depth: int
    label: str
    text: Rich
    list_id: int
    ordered: bool
    number: int | None = None


@dataclass(frozen=True)
class Code:
    text: str
    language: str = ""
    depth: int = 0


@dataclass(frozen=True)
class TocEntry:
    level: int  # 0 for the section level
    text: str
    anchor: str


def runs(value: Any) -> Rich:
    """The runs of a text value; a plain string is one unmarked run."""
    if isinstance(value, str):
        return (Run(value),) if value else ()
    return tuple(value)


def plain(value: Any) -> str:
    return value if isinstance(value, str) else "".join(run.text for run in value)


def merge(pieces: Iterable[Run]) -> Rich:
    """Join neighbouring runs with the same marks; drop empty runs."""
    result: list[Run] = []
    for run in pieces:
        if not run.text:
            continue
        if result and replace(result[-1], text="") == replace(run, text=""):
            result[-1] = replace(result[-1], text=result[-1].text + run.text)
        else:
            result.append(run)
    return tuple(result)


def from_inline(children: Iterable[Any], *, line_breaks: bool = False,
                external: bool = True) -> Rich:
    """Runs from markdown-it inline tokens.

    A soft line break is a space, as in Markdown, unless ``line_breaks`` (V1.1 text
    keeps its explicit lines). An external link keeps its label and shows its URL,
    which nothing fetches; ``external=False`` refuses it instead.
    """
    bold = italic = 0
    link: list[tuple[str, str | None, int]] = []
    pieces: list[Run] = []

    def add(text: str, *, code: bool = False) -> None:
        target = next((t for _, t, _ in reversed(link) if t is not None), None)
        pieces.append(Run(text, bold > 0, italic > 0, code, target))

    for child in children:
        kind = child.type
        if kind == "text":
            add(child.content)
        elif kind == "code_inline":
            add(child.content, code=True)
        elif kind in {"softbreak", "hardbreak"}:
            add("\n" if kind == "hardbreak" or line_breaks else " ")
        elif kind == "strong_open":
            bold += 1
        elif kind == "strong_close":
            bold -= 1
        elif kind == "em_open":
            italic += 1
        elif kind == "em_close":
            italic -= 1
        elif kind == "link_open":
            href = str(child.attrGet("href") or "")
            if href.startswith("#"):
                link.append((href, unquote(href[1:]), len(pieces)))
            elif not external:
                raise ValueError(
                    f"lien externe « {href} » : seuls les liens internes #identifiant "
                    "sont acceptés dans le texte ; citer l'adresse dans les sources"
                )
            else:
                link.append((href, None, len(pieces)))
        elif kind == "link_close" and link:
            href, target, start = link.pop()
            label = "".join(run.text for run in pieces[start:])
            if target is None and href.removeprefix("mailto:") != label:
                add(f" ({href})")
        elif kind == "image":
            if not external:
                raise ValueError("image dans le texte : utiliser un bloc image déclaré")
            add(child.content)
        else:
            raise RenderRefused(
                STRUCTURE, f"élément de texte « {kind} » non pris en charge ; le retirer",
            )
    return merge(pieces)


def parse_text(text: str) -> Rich:
    """V1.1 text: Markdown inline marks only (bold, italic, code, ``#`` links)."""
    from markdown_it import MarkdownIt

    tokens = MarkdownIt("commonmark", {"html": False}).parseInline(text)
    return from_inline(tokens[0].children or [], line_breaks=True, external=False)


def slug(text: str) -> str:
    kept = []
    for character in unicodedata.normalize("NFC", text).lower():
        category = unicodedata.category(character)
        if character in "_-" or category[0] in "LMN":
            kept.append(character)
        elif character.isspace():
            kept.append("-")
    return "".join(kept) or "section"


_FOLD = str.maketrans({"œ": "oe", "æ": "ae", "ß": "ss", "ø": "o", "đ": "d", "ł": "l"})


def loose(identifier: str) -> str:
    """Accent-free, single-hyphen form used to match a hand-written link."""
    folded = unicodedata.normalize("NFKD", identifier.lower().translate(_FOLD))
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"[-_\s]+", "-", folded).strip("-")


class Anchors:
    """Identifiers of the headings of one document, and link resolution."""

    def __init__(self) -> None:
        self.ids: list[str] = []
        self.texts: dict[str, str] = {}

    def allocate(self, text: str) -> str:
        base = slug(text)
        candidate, number = base, 0
        while candidate in self.texts:
            number += 1
            candidate = f"{base}-{number}"
        self.ids.append(candidate)
        self.texts[candidate] = text
        return candidate

    def resolve(self, target: str, label: str) -> str:
        if target in self.texts:
            return target
        wanted = loose(target)
        matches = [anchor for anchor in self.ids if loose(anchor) == wanted] if wanted else []
        if len(matches) == 1:
            return matches[0]
        if matches:
            shown = ", ".join(f"#{m} (« {self.texts[m]} »)" for m in matches[:4])
            raise RenderRefused(
                LINK,
                f"lien interne « {label} » vers « #{target} » : cible ambiguë, plusieurs "
                f"titres correspondent ({shown}) ; écrire l'identifiant exact",
            )
        close = difflib.get_close_matches(target, self.ids, n=3, cutoff=0.6)
        hint = ("Identifiants proches : " + ", ".join(f"#{c}" for c in close) + ". ") if close else ""
        raise RenderRefused(
            LINK,
            f"lien interne « {label} » vers « #{target} » : aucun titre ne porte cet "
            f"identifiant. {hint}Corriger le lien, ou le titre visé ; un identifiant est "
            "le titre en minuscules, sans ponctuation, les espaces remplacés par des tirets",
        )


def dest_name(anchor: str) -> str:
    """PDF and ODT destination name: readable when safe, hashed otherwise."""
    if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", anchor):
        return "doc_" + anchor
    return "doc_h" + hashlib.sha256(anchor.encode()).hexdigest()[:32]


def docx_name(anchor: str) -> str:
    """Word bookmark names are limited to 40 characters."""
    return "doc_" + hashlib.sha256(anchor.encode()).hexdigest()[:32]


def label_for(ordered: bool, depth: int, number: int | None) -> str:
    return f"{number}." if ordered else BULLETS[depth % len(BULLETS)]


def check_depth(depth: int) -> None:
    if depth >= DOCUMENT_LIST_DEPTH:
        raise RenderRefused(
            STRUCTURE,
            f"liste imbriquée sur plus de {DOCUMENT_LIST_DEPTH} niveaux ; remonter les "
            "éléments les plus profonds ou les transformer en paragraphes",
        )


def is_heading(kind: str) -> bool:
    return kind in HEADINGS


def text_values(kind: str, value: Any) -> Iterator[Any]:
    """Every text value of a part, plain or rich, in reading order."""
    if kind in {"anchor", "print-page-break", "figure", "rule"}:
        return
    if kind == "table":
        for row in value:
            yield from row
    elif kind == "item":
        yield value.text
    elif kind == "code":
        yield value.text if isinstance(value, Code) else value
    elif kind == "callout":
        yield value[1]
        yield from value[2]
    elif kind in {"numbered-group", "bullet-group"}:
        yield from value
    elif kind == "internal-link":
        yield value[0]
    elif kind == "toc":
        for entry in value:
            yield entry.text
    else:
        yield value


def link_targets(parts: list[tuple[str, Any]]) -> list[tuple[str, str]]:
    """(label, anchor) of every internal link in reading order, TOC entries included."""
    found: list[tuple[str, str]] = []
    for kind, value in parts:
        if kind == "internal-link":
            found.append((value[0], value[1]))
        elif kind == "toc":
            found.extend((entry.text, entry.anchor) for entry in value)
        else:
            for text in text_values(kind, value):
                found.extend(_links_of(runs(text)))
    return found


def _links_of(rich: Rich) -> Iterator[tuple[str, str]]:
    current: str | None = None
    label = ""
    for run in rich:
        if run.target != current:
            if current is not None:
                yield label, current
            current, label = run.target, ""
        label += run.text
    if current is not None:
        yield label, current


def link_spans(rich: Rich) -> list[tuple[str | None, Rich]]:
    """Consecutive runs grouped by link target: one group is one logical link."""
    groups: list[tuple[str | None, list[Run]]] = []
    for run in rich:
        if groups and groups[-1][0] == run.target:
            groups[-1][1].append(run)
        else:
            groups.append((run.target, [run]))
    return [(target, tuple(items)) for target, items in groups]


def document_title(parts: list[tuple[str, Any]]) -> str:
    """The declared title, else the first level-1 heading, else nothing."""
    for kind, value in parts:
        if kind == "title":
            return plain(value)
    for kind, value in parts:
        if kind == "h1":
            return " ".join(plain(value).split())
    return ""


def heading_anchors(parts: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """Give every printed heading an anchor, for the outline and the contents."""
    result: list[tuple[str, Any]] = []
    pending = False
    for index, (kind, value) in enumerate(parts):
        if kind == "anchor":
            pending = True
        elif is_heading(kind):
            if not pending:
                result.append(("anchor", f"_h{index}"))  # never a valid link target
            pending = False
        elif kind == "title":
            pending = False
        result.append((kind, value))
    return result


def headings(parts: list[tuple[str, Any]]) -> list[tuple[int, str, str]]:
    """(level, text, anchor) of anchored headings, the banner title included."""
    found: list[tuple[int, str, str]] = []
    anchor: str | None = None
    for kind, value in parts:
        if kind == "anchor":
            anchor = value
        elif (is_heading(kind) or kind == "title") and anchor is not None:
            level = 1 if kind == "title" else int(kind[1:])
            found.append((level, " ".join(plain(value).split()), anchor))
            anchor = None
    return found


def outline_levels(levels: list[int]) -> list[int]:
    """Outline depth of each heading: a skipped level (h1 then h3) nests by one only."""
    result: list[int] = []
    stack: list[int] = []
    for level in levels:
        while stack and stack[-1] >= level:
            stack.pop()
        result.append(len(stack))
        stack.append(level)
    return result


def with_contents(parts: list[tuple[str, Any]], mode: str = "auto") -> list[tuple[str, Any]]:
    """Insert the table of contents before the first section, by the documented rule."""
    if mode not in TOC_MODES:
        raise ValueError("sommaire : auto, always ou never")
    if mode == "never" or any(kind == "toc" for kind, _ in parts):
        return parts
    first_heading = next((i for i, (k, _) in enumerate(parts) if is_heading(k)), None)
    if first_heading is None:
        return parts
    # A Markdown document opens with its title as a level-1 heading; sections follow.
    title_heading = (
        first_heading if parts[first_heading][0] == "h1"
        and not any(kind == "title" for kind, _ in parts)
        and all(k in {"anchor", "print-page-break"} for k, _ in parts[:first_heading])
        and sum(k == "h1" for k, _ in parts) == 1 else None
    )
    sections: list[tuple[int, int]] = []  # (part index, level)
    for index, (kind, _value) in enumerate(parts):
        if is_heading(kind) and index != title_heading:
            sections.append((index, int(kind[1:])))
    if not sections:
        return parts
    top = min(level for _, level in sections)
    entries: list[TocEntry] = []
    for index, level in sections:
        if level < top + TOC_DEPTH:
            anchor = parts[index - 1][1] if parts[index - 1][0] == "anchor" else None
            if anchor is None:
                continue
            text = " ".join(plain(parts[index][1]).split())
            entries.append(TocEntry(level - top, text, anchor))
    volume = sum(len(plain(t)) for k, v in parts for t in text_values(k, v))
    if mode == "auto" and (len(entries) < TOC_AUTO_ENTRIES or volume < TOC_AUTO_CHARS):
        return parts
    position = sections[0][0]
    while position > 0 and parts[position - 1][0] in {"anchor", "print-page-break"}:
        position -= 1
    return [*parts[:position], ("toc", tuple(entries)), *parts[position:]]
