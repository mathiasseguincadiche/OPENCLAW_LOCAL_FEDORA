"""What a person reads before approving: all of it, and exactly it (CA-581-01).

Two different contents never give the same text: nothing is cut, a character that cannot
be seen is named, an absent value is told apart from an empty one. A long content is
split into pages, because a client may cut a long message; the code comes with the last
page only, and each page tells the word that opens the next one.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any

PAGE_CHARS = 6000  # the host's history keeps 8000 characters of a message
MAX_QUOTE_BYTES = 28_000  # below the toolkit's 32 000 byte buffer
CUT = "⟨suite⟩"  # starts the rest of a line that was cut
_MARKUP = frozenset("\\`*_[]<>|#!~&$")
# Letters and symbols that are drawn as nothing.
_BLANK = frozenset("\u115f\u1160\u2800\u3164\uffa0")
LABELS = {
    "summary": "Résumé", "objectives": "Objectifs", "constraints": "Contraintes",
    "deliverables": "Livrables", "ambiguities": "Ambiguïtés",
    "missing_information": "Informations manquantes", "risks": "Risques",
    "decisions_required": "Décisions à prendre",
    "source_coverage": "Lecture des documents (déclarée par le modèle, à vérifier)",
    "workstreams": "Chantiers", "tasks": "Tâches", "id": "Identifiant", "title": "Titre",
    "role": "Rôle", "role_reason": "Pourquoi ce rôle", "task_tier": "Niveau de criticité",
    "objective": "Objectif", "depends_on": "Dépend de", "expected_outputs": "Sorties attendues",
    "acceptance_criteria": "Critères de vérification", "learning_mode": "Mode d'apprentissage",
    "practice_opt_in": "Pratique guidée acceptée", "writing_scope": "Portée de rédaction",
    "question": "Question", "blocking": "Bloquante", "document_id": "Document",
    "status": "État", "method": "Méthode",
}


def exact(text: str, *, markdown: bool = True) -> str:
    """The text as it is. A client may interpret Markdown, so markup is escaped."""
    out = []
    for index, char in enumerate(text):
        if char == "\n":
            out.append("⏎")
        elif char == " ":
            edge = index in (0, len(text) - 1) or text[index - 1] == " "
            out.append("␣" if edge else " ")
        elif char in "⟨⏎␣" or char in _BLANK or unicodedata.category(char)[0] in "CZM":
            out.append(f"⟨U+{ord(char):04X}⟩")
        else:
            markup = char in _MARKUP or (char == "(" and text[:index].endswith("]"))
            out.append("\\" + char if markdown and markup else char)
    # A phrase copied from model text must not work as an approval: break the word.
    return re.sub(r"(?i)approuver", lambda m: m.group(0) + "\u200b", "".join(out))


def _scalar(value: Any) -> str | None:
    if isinstance(value, str):
        return exact(value) if value else "⟨vide⟩"
    if value is None or isinstance(value, bool):
        return {None: "⟨null⟩", True: "⟨oui⟩", False: "⟨non⟩"}[value]
    if isinstance(value, int | float):
        return f"⟨{json.dumps(value)}⟩"
    return None if value else ("⟨liste vide⟩" if isinstance(value, list) else "⟨objet vide⟩")


def _name(key: str) -> str:
    return exact(key).replace("»", "⟨U+00BB⟩")


def quoted(text: str) -> list[str]:
    """One quoted row per line of the text: no list or title comes from the text."""
    return ["> " + re.sub(r"^([0-9]*)([-+=.)])", r"\1\\\2", exact(row))
            for row in text.split("\n")]


def quote(text: str) -> str:
    """A text typed or kept with its own lines, shown whole."""
    shown = "\\\n".join(quoted(text))  # one line of the text is one line on screen
    if len(json.dumps(shown, ensure_ascii=False).encode()) > MAX_QUOTE_BYTES:
        raise ValueError("ce texte contient trop de caractères spéciaux pour être montré en "
                         "entier : simplifiez-le")
    return shown


def lines(value: Any, *, depth: int = 0) -> list[str]:
    """Every field of ``value``, one per line, known fields first and named in French."""
    pad, rows = "  " * depth, []
    if isinstance(value, dict):
        known = [key for key in LABELS if key in value]
        items = [(f"**{LABELS[key]}** : ", value[key]) for key in known]
        items += [(f"**Champ « {_name(key)} »** : ", value[key])
                  for key in sorted(set(value) - set(known))]
    else:
        items = [(f"({number}) ", item) for number, item in enumerate(value, 1)]
    for head, item in items:
        shown = _scalar(item)
        rows.append(f"{pad}- {head}{shown or ''}".rstrip())
        if shown is None:
            rows += lines(item, depth=depth + 1)
    return rows


def _split(row: str) -> list[str]:
    """Parts of at most a page. A cut steps back by less than one escape, from at least
    half a page: each turn removes much more than the mark it adds, so it always ends.
    The mark cannot come from the text (``exact`` names ⟨); a space follows it only when the
    cut fell on one. Spaces at the end of a row are a line break, never a place to cut."""
    parts, ending = [], row[len(row.rstrip(" ")):]
    row = row.rstrip(" ")
    while len(row) > PAGE_CHARS:
        cut = row.rfind(" ", PAGE_CHARS // 2, PAGE_CHARS) + 1 or PAGE_CHARS
        head = row[:cut]
        if (len(head) - len(head.rstrip("\\"))) % 2:  # the character it escapes comes next
            cut -= 1
        elif opened := re.search(r"⟨[^⟨⟩]{0,10}$", head):  # a character's name, unfinished
            cut = opened.start()
        parts.append(row[:cut])
        row = (CUT + " " if row[cut - 1] == " " else CUT) + row[cut:]
    return [*parts, row + ending]


def _word(digest: str, number: int) -> str:
    return hashlib.sha256(f"{digest}:{number}".encode()).hexdigest()[:6].upper()


def page(rows: list[str], digest: str, args: str, command: str, *, sign: str = "!",
         coded: bool = True) -> tuple[str, bool]:
    """The page asked by ``args`` and whether it is the last one. A page after the first is
    opened by the word the previous page gave, for this exact content. ``sign`` starts a
    command here; ``coded`` tells that a code follows: nobody has to edit the result."""
    pages: list[list[str]] = [[]]
    for part in (part for row in rows for part in _split(row)):
        if pages[-1] and sum(len(r) + 1 for r in pages[-1]) + len(part) > PAGE_CHARS:
            pages.append([])
        pages[-1].append(part)
    number, words = 1, args.split()
    if words:
        number = int(words[0]) if re.fullmatch(r"[0-9]{1,3}", words[0]) else 0
        if (len(words) != 2 or not 2 <= number <= len(pages)
                or words[1].upper() != _word(digest, number)):
            raise ValueError("cette page ne correspond pas au contenu actuel : reprenez depuis "
                             f"`{sign}{command}`")
    text = "\n".join(pages[number - 1])
    if len(pages) == 1:
        return text, True
    text = f"*Page {number} sur {len(pages)}*\n\n{text}"
    if number == len(pages):
        return text, True
    following = f"{number + 1} {_word(digest, number + 1)}"
    return (f"{text}\n\nLa suite : `{sign}{command} {following}`."
            + (" Le code d'approbation est donné après la dernière page." if coded else "")), False
