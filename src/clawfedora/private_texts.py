"""Private Notion words never leave in a pull request by accident (CA-606-01).

Every way to a GitHub draft goes through ``github_pr.make_plan``, which calls ``require`` here.
The words compared are the ones this PC holds as private for the project, and for the reference
project of a mission: Notion pages imported as sources, texts kept from followed blocks, and the
current text of a pending change. A repeated passage refuses the whole draft.

One way out, written by a person: read the passages (``/depot passages``), then type the command
again with the word shown. That word covers these passages, these bytes and this repository
only. A passage already present in the repository copy at the same commit reveals nothing new.

The comparison ignores case, accents, punctuation, line breaks and markup. It cannot recognise
a paraphrase or a translation: the full preview stays the last check. Refusals name files and
counts, never the words, because they are written in receipts and dossiers.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from clawfedora.project_common import read_json

WINDOW = 6  # this many words in a row are not a coincidence
SHORT_LINE, SHORT_WITH_DIGITS = 12, 8  # letters, for a whole line shorter than the window
MARK = "rendre-public:"
IMPORT_NOTICE = "Source externe non fiable, à vérifier avant toute décision."
_WORD = re.compile(r"[^\W_]+")
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
Key = tuple[str, ...]


class PrivateTextError(ValueError):
    """A draft repeats private words, or an agreement does not cover what it now holds."""


def _words(text: str) -> list[tuple[str, str]]:
    """Each word twice: folded for the comparison, and as it was written."""
    visible = "".join(char for char in unicodedata.normalize("NFC", text)
                      if unicodedata.category(char) != "Cf")  # invisible characters split words
    return [("".join(char for char in unicodedata.normalize("NFKD", word)
                     if not unicodedata.combining(char)).casefold(), word)
            for word in _WORD.findall(visible)]


def _keys(text: str) -> set[Key]:
    words = [folded for folded, _written in _words(text)]
    found = {tuple(words[at:at + WINDOW]) for at in range(len(words) - WINDOW + 1)}
    for line in text.split("\n"):
        short = tuple(folded for folded, _written in _words(line))
        size = sum(map(len, short))
        if len(short) < WINDOW and (
                len(short) > 1 and size >= SHORT_LINE
                or size >= SHORT_WITH_DIGITS and any(char.isdigit() for char in "".join(short))):
            found.add(short)
    return found


def _repeated(text: str, keys: set[Key]) -> dict[Key, str]:
    words = _words(text)
    folded = [word for word, _written in words]
    found = {}
    for size in {len(key) for key in keys}:
        for at in range(len(folded) - size + 1):
            if (key := tuple(folded[at:at + size])) in keys:
                found[key] = " ".join(written for _folded, written in words[at:at + size])
    return found


def _readings(text: str) -> list[str]:
    """Diagrams and pages cut their sentences with tags, sometimes escaped in an attribute.

    A tag stops at the next ``<``: the time stays proportional to the size of a hostile file."""
    plain = html.unescape(text)
    return [plain, html.unescape(_TAG.sub(" ", text)), html.unescape(_TAG.sub(" ", plain))]


def _holders(project: Path) -> list[Path]:
    from clawfedora.change_publications import reference_of

    reference, _request = reference_of(project)
    return [project] if reference == project else [project, reference]


def private_texts(project: Path) -> list[str]:
    """What this PC holds from Notion for this project. Unreadable: the caller refuses."""
    from clawfedora.change_publications import kept_texts

    texts: list[str] = []
    for holder in _holders(project):
        texts += [str(row["text"]) for row in kept_texts(holder)]
        previews = holder.parent.parent / "state/native-remote"
        for waiting in (previews / f"{holder.name}.json",
                        *sorted(previews.glob(f"{holder.name}.*.view.json"))):
            if waiting.is_symlink():
                raise PrivateTextError("aperçu Notion lié refusé")
            if waiting.is_file():
                texts.append(str(read_json(waiting).get("old", "")))
        for folder in ("intake", "sources"):
            for page in sorted((holder / folder).glob("Notion-*/**/*.md")):
                if page.is_symlink():
                    raise PrivateTextError("copie Notion liée refusée")
                texts.append(page.read_text(encoding="utf-8").replace(IMPORT_NOTICE, ""))
    return texts


def _already_there(project: Path, repo: str, commit: str, keys: set[Key]) -> set[Key]:
    """Passages that the repository itself already shows at this commit."""
    from clawfedora import change_dossier

    try:
        state = change_dossier._snapshot_for_ref(_holders(project)[-1], repo, {"commit": commit})
        texts = [(state.read(name, size) or b"").decode("utf-8", "replace")
                 for name, size in state.sizes.items()]
    except (OSError, ValueError, KeyError):
        return set()  # no readable copy: nothing is known to be public
    return {key for text in texts for reading in _readings(text)
            for key in _repeated(reading, keys)}


def passages(project: Path, repo: str, commit: str,
             files: list[tuple[str, bytes]]) -> dict[str, list[str]]:
    """For each file, the private passages it would reveal."""
    keys = {key for text in private_texts(project) for key in _keys(text)}
    if not keys:
        return {}
    found: dict[str, dict[Key, str]] = {}
    for name, content in files:
        for reading in _readings(content.decode("utf-8", "replace") + "\n" + name):
            if hits := _repeated(reading, keys):
                found.setdefault(name, {}).update(hits)
    if not found:
        return {}
    known = _already_there(project, repo, commit, {key for hits in found.values() for key in hits})
    return {name: shown for name, hits in found.items()
            if (shown := sorted({text for key, text in hits.items() if key not in known}))}


def agreement(project: Path, repo: str, commit: str, files: list[tuple[str, bytes]],
              found: dict[str, list[str]]) -> str:
    covered: list[Any] = [project.name, repo, commit, sorted(
        (name, hashlib.sha256(content).hexdigest()) for name, content in files), found]
    return hashlib.sha256(json.dumps(covered, sort_keys=True).encode()).hexdigest()[:16]


def project_of(folder: Path) -> Path | None:
    """The project this staging folder belongs to, whatever command publishes it."""
    for place in (folder.absolute(), *folder.resolve().parents, folder.resolve()):
        if (place / "project.json").is_file():
            return place
    return None


def require(project: Path, repo: str, commit: str, files: list[tuple[str, bytes]],
            disclosed: str | None) -> None:
    """Refuse private words, unless a person wrote the agreement that covers exactly these."""
    found = passages(project, repo, commit, files)
    if disclosed is not None:
        if not found or disclosed != agreement(project, repo, commit, files, found):
            raise PrivateTextError("l'accord de rendre public ne correspond plus à ces fichiers : "
                                   "relis les passages avec `/depot passages`")
        return
    if found:
        raise PrivateTextError(
            "texte Notion privé dans " + ", ".join(
                f"{name} ({len(rows)} passage(s))" for name, rows in found.items())
            + " : rien n'est préparé ni envoyé. Retire ces passages, ou relis-les dans OpenClaw "
            "avec `/depot passages` suivi de la même commande")
