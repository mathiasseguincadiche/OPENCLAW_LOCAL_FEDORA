"""Public/private boundary shared by every public surface (diagrams, GitHub, Markdown).

A public text never carries secrets nor private infrastructure details: private IPv4 or
IPv6 addresses (for example the 192.168.150.0/24 lab network), internal domains such as
``opsdesk.lan`` and email addresses. The detailed view with these values stays private.

Only the kinds of what was found are returned, never the values themselves, so a refusal
message can be shown or logged without leaking what it refuses. Reserved documentation
names (``example.com``, ``example.org``, ``example.net``) and GitHub ``noreply`` addresses
are not personal and stay allowed. These are textual signals: they never prove that a
text is free of private information.
"""
from __future__ import annotations

import re

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?:ghp_|github_pat_|gho_|ghu_|ghs_|ghr_|ntn_)[A-Za-z0-9_]{24,}"),
    re.compile(r"\bsecret_[A-Za-z0-9]{40,}"),  # Notion, former format
    re.compile(r"AKIA[0-9A-Z]{16}"),
)
PRIVATE_PATTERNS = {
    "adresse_ipv4_privee": re.compile(
        r"(?<![\w.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}"
        r"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?:/\d{1,2})?(?!\w|\.\d)"
    ),
    "adresse_ipv6_locale": re.compile(r"(?<![\w:])(?:fd[0-9a-f]{2}|fe80):[0-9a-f:]{2,}", re.I),
    "domaine_interne": re.compile(
        r"(?<![\w-])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:lan|local|internal|corp|home\.arpa)(?![\w-])",
        re.I,
    ),
    "courriel": re.compile(r"(?<![\w.+-])[\w.+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)", re.I),
}
PUBLIC_MAIL_DOMAINS = frozenset({
    "example.com", "example.org", "example.net", "users.noreply.github.com",
    "noreply.github.com",
})
# Public prose: Markdown and plain text. Code and configuration keep their own reviews.
PUBLIC_TEXT_SUFFIXES = (".md", ".markdown", ".txt", ".rst", ".adoc")


def _found(kind: str, text: str) -> bool:
    pattern = PRIVATE_PATTERNS[kind]
    if kind != "courriel":
        return pattern.search(text) is not None
    return any(
        match.group(1).lower() not in PUBLIC_MAIL_DOMAINS for match in pattern.finditer(text)
    )


def private_markers(text: str) -> list[str]:
    """Kinds of private information found in visible text (never the values themselves)."""
    return sorted(kind for kind in PRIVATE_PATTERNS if _found(kind, text))


def has_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def public_text_problems(text: str) -> list[str]:
    """Reasons a text may not cross into a public surface: ``secret`` and private kinds."""
    return (["secret"] if has_secret(text) else []) + private_markers(text)


def is_public_prose(path: str) -> bool:
    return path.lower().endswith(PUBLIC_TEXT_SUFFIXES)


def refusal(label: str, problems: list[str]) -> str:
    """Refusal message naming the kinds found, never the values."""
    return f"{label} : frontière publique franchie ({', '.join(problems)})"
