"""Deterministic public GitHub Markdown from the common documentary contract."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from clawfedora import public_boundary
from clawfedora.document_spec import normalize
from clawfedora.document_theme import signature_line
from clawfedora.github_pr import SUSPECT_CONTENT, _safe_relative

# Encode markup punctuation in prose, including mention and autolink delimiters.
# Only this renderer introduces Markdown structure and local fragment links.
_MARKUP = re.compile(r"[\\\x60*_[\]{}()#!|~<>&@:.+=-]")


def _literal(value: str) -> str:
    return _MARKUP.sub(lambda match: f"&#{ord(match[0])};", " ".join(value.split()))


def render_markdown(content: str) -> str:
    spec = normalize(content)
    if spec["visibility"] != "public":
        raise ValueError("GitHub : document privé interdit")
    if any(pattern.search(content) for pattern in SUSPECT_CONTENT):
        raise ValueError("GitHub : contenu potentiellement sensible")
    markers = public_boundary.private_markers(content)
    if markers:
        raise ValueError(public_boundary.refusal("GitHub", markers))
    for source in spec["sources"]:
        _safe_relative(PurePosixPath(source["path"]), allow_workflows=False)
    if any(block["kind"] == "image" for block in spec["blocks"]):
        raise ValueError("GitHub : images à traiter dans le parcours graphique contrôlé")
    french = spec["language"] == "fr"
    lines = [
        "# " + _literal(spec["title"]), "",
        "*" + _literal(spec["identity"]["tagline"]) + "*", "",
    ]
    for block in spec["blocks"]:
        kind = block["kind"]
        if kind == "heading":
            lines.extend([
                f'<a name="doc-{block["id"]}"></a>',
                "#" * (block["level"] + 1) + " " + _literal(block["text"]),
            ])
        elif kind == "paragraph":
            lines.append(_literal(block["text"]))
        elif kind == "list":
            lines.extend(
                (f"{index}. " if block["ordered"] else "- ") + _literal(item)
                for index, item in enumerate(block["items"], 1)
            )
        elif kind == "table":
            lines.append("| " + " | ".join(map(_literal, block["headers"])) + " |")
            lines.append("| " + " | ".join("---" for _ in block["headers"]) + " |")
            lines.extend("| " + " | ".join(map(_literal, row)) + " |" for row in block["rows"])
        elif kind == "code":
            text = block["text"]
            fence = "~" * max(3, 1 + max(map(len, re.findall(r"~+", text)), default=0))
            lines.extend([fence + block["language"], text.rstrip("\n"), fence])
        elif kind == "link":
            lines.append(f'[{_literal(block["text"])}](#doc-{block["target"]})')
        elif kind == "callout":
            lines.append("> **" + _literal(block["text"]) + "**")
            if block.get("items"):
                lines.append(">")
                lines.extend("> - " + _literal(item) for item in block["items"])
        else:
            raise ValueError("GitHub : bloc non pris en charge")
        if block["sources"]:
            label = "Références déclarées" if french else "Declared references"
            lines.extend(["", label + " : " + ", ".join(map(_literal, block["sources"]))])
        lines.append("")
    if "signature" in spec:
        signed = signature_line(spec["signature"], spec["language"])
        lines.extend(["*" + _literal(signed) + "*", ""])
    if spec["sources"]:
        label = "Sources déclarées (non vérifiées)" if french else "Declared sources (unverified)"
        lines.extend(["## " + label, ""])
        for source in spec["sources"]:
            lines.append(f'- {_literal(source["id"])} — {_literal(source["path"])}')
    result = "\n".join(lines).rstrip() + "\n"
    if len(result.encode("utf-8")) > 256_000:
        raise ValueError("GitHub : rendu Markdown hors limites")
    if any(pattern.search(result) for pattern in SUSPECT_CONTENT):
        raise ValueError("GitHub : contenu potentiellement sensible")
    return result
