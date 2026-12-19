"""Print identity shared by document renderers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocumentTheme:
    title: str
    project: str
    language: str
    primary: str
    secondary: str
    accent: str
    footer: str
    author: str = ""

    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> DocumentTheme:
        identity = spec["identity"]
        primary, secondary, accent = identity["palette"]
        label = "PRIVÉ" if spec["language"] == "fr" else "PRIVATE"
        if spec["visibility"] == "public":
            label = "PUBLIC"
        return cls(
            title=spec["title"], project=identity["project"], language=spec["language"],
            primary=primary, secondary=secondary, accent=accent,
            footer=f"{identity['project']} · {label}", author=identity["project"],
        )

    @classmethod
    def neutral(cls, title: str) -> DocumentTheme:
        """Identity of a Markdown document: its own title and nothing invented (N5).

        No project, author, language, date or classification is assumed; the footer
        carries the title (if any) and the page number, the header stays empty.
        """
        return cls(
            title=title, project="", language="", primary="#1E293B",
            secondary="#126B74", accent="#5B9AA0", footer=title,
        )


# V26 fixed-meaning callouts for print: label colour on a light fill, left rule.
# Print fonts carry no colour emoji, so the meaning rides on the label and colour.
CALLOUT_TONES: dict[str, tuple[str, str]] = {
    "objectif": ("#1D4ED8", "#EFF6FF"),
    "en_bref": ("#15803D", "#F0FDF4"),
    "analogie": ("#475569", "#F1F5F9"),
    "attention": ("#B45309", "#FFFBEB"),
    "irreversible": ("#B91C1C", "#FEF2F2"),
    "preuve": ("#6D28D9", "#F5F3FF"),
}
# Avancement × Contrôle (docs/SOCLE_EDITORIAL.md): the word always comes with the colour.
STATE_COLORS: dict[str, str] = {
    "Prévu": "#475569", "En cours": "#B45309", "Réalisé": "#1D4ED8",
    "Abandonné": "#334155", "Non vérifié": "#475569", "Vérifié": "#15803D",
    "Échec constaté": "#B91C1C",
    "Planned": "#475569", "In progress": "#B45309", "Done": "#1D4ED8",
    "Abandoned": "#334155", "Not verified": "#475569", "Verified": "#15803D",
    "Failed check": "#B91C1C",
}
MONTHS = {
    "fr": ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"),
}


def state_color(cell: str) -> str | None:
    """Colour of a cell that holds exactly one state word, else None."""
    return STATE_COLORS.get(cell.strip())


def running_header(theme: DocumentTheme) -> str:
    """Header from page 2: the title alone when it already names the project.

    A document without a declared project (Markdown) has no running header: its
    title is already in the footer.
    """
    if not theme.project:
        return ""
    if theme.project.casefold() in theme.title.casefold():
        return theme.title
    return f"{theme.project} · {theme.title}"


def signature_line(signature: dict[str, str], language: str) -> str:
    """« Rédigé par … · rôle · 9 décembre 2026 » from the declared signature."""
    pieces = [("Rédigé par " if language == "fr" else "Written by ") + signature["author"]]
    if "role" in signature:
        pieces.append(signature["role"])
    if "date" in signature:
        year, month, day = (int(part) for part in signature["date"].split("-"))
        pieces.append(f"{day} {MONTHS[language][month - 1]} {year}")
    return " · ".join(pieces)
