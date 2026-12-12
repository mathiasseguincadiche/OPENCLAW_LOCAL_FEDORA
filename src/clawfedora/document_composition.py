"""R06: locate composition blocks for review; no automatic editorial verdict."""
from __future__ import annotations

from typing import Any

from markdown_it import MarkdownIt

BLOCKS = {
    "paragraph_open": "paragraph",
    "bullet_list_open": "bullet_list",
    "ordered_list_open": "ordered_list",
    "table_open": "table",
    "blockquote_open": "quotation",
    "fence": "fenced_code",
    "code_block": "indented_code",
    "html_block": "html_not_reviewed",
}
MAX_BLOCKS = 80


def composition_review(content: str) -> dict[str, Any]:
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(content)
    counts: dict[str, int] = {}
    blocks: list[dict[str, Any]] = []
    total = 0
    for index, token in enumerate(tokens):
        if token.level != 0 or token.map is None or token.type not in BLOCKS:
            continue
        kind = BLOCKS[token.type]
        if kind == "paragraph" and any(
            child.type == "image" for child in (tokens[index + 1].children or [])
        ):
            kind = "paragraph_with_image"
        counts[kind] = counts.get(kind, 0) + 1
        total += 1
        if len(blocks) < MAX_BLOCKS:
            blocks.append({
                "kind": kind, "start_line": token.map[0] + 1, "end_line": token.map[1],
            })
    return {
        "assessment": "COMPOSITION_INVENTORY_ONLY_NO_EDITORIAL_VERDICT",
        "scope": "top_level_commonmark_blocks",
        "counts": counts, "blocks": blocks, "block_count": total,
        "truncated": total > MAX_BLOCKS,
        "questions": [
            "Les relations causales restent-elles expliquées par la prose ?",
            "Les listes ordonnées correspondent-elles à une séquence réelle ?",
            "Les tableaux facilitent-ils une comparaison plutôt que de fragmenter le texte ?",
            "Les figures ont-elles une fonction, une légende et une alternative utiles ?",
            "Les avertissements et preuves restent-ils repérables sur le support réel ?",
        ],
    }
