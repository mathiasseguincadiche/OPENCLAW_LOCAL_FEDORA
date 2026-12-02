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
            footer=f"{identity['project']} · {label}",
        )
