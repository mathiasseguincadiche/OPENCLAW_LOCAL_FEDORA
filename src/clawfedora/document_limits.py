"""Single declaration of the documentary limits, by layer, with their units (G03-1a).

Every value is reviewed code: there is no user configuration that could widen a
protection. Modules keep their historical names (``MAX_BYTES``, ``MAX_PARTS``...) as
aliases of the values below, so callers and tests stay unchanged.

Units are explicit in each name:

* ``_BYTES``: UTF-8 bytes of the encoded text (``len(text.encode())``);
* ``_CHARS``: Unicode code points (``len(text)``), not graphemes and not bytes;
* ``_BLOCKS``, ``_ROWS``, ``_COLUMNS``, ``_ITEMS``, ``_PAGES``: counts.

Layers do not imply arithmetic between them. A per-section limit times a number of
sections does not have to equal a document limit: cumulative and individual ceilings
protect different costs (one model call, one review, one rendering).

* GENERATION: what one agent tool call may submit. 12 000 bytes is a safety bound on a
  single source, chosen below the 4 096-token output budget for French prose; it is not
  a conversion factor between bytes and tokens, which depends on the text and the model.
* SECTION: what a reviewer or a revision audit reads at once.
* DOCUMENT: an assembled Markdown or structured source handed to the renderers.
* ASSEMBLY: a sectioned edition (``document_assembly``), measured separately (G03-2):
  sections stay SECTION-sized; only the assembled edition may exceed DOCUMENT.
* CONTRACT: fields of the structured V1 contract (``document_spec``).
* RENDER: what a print engine can lay out; a PDF-only limit never refuses DOCX or ODT.
* INGESTION: hostile input read back from disk (ODT packages), a security boundary.
"""

from __future__ import annotations

from typing import Final

# GENERATION — one ``clawfedora_artifact`` call (file_artifacts.produce).
GENERATION_SOURCE_BYTES: Final = 12_000
GENERATION_OUTPUT_BYTES: Final = 2_000_000

# SECTION — review, revision audit, continuity, bundle part.
SECTION_BYTES: Final = 12_000
SECTION_REVISION_LINES: Final = 2_000
SECTION_REVISION_HUNKS: Final = 20
SECTION_REVISION_SIGNALS: Final = 24
SECTION_MAX_PARTS: Final = 16
CONTINUITY_SECTIONS: Final = 16
CONTINUITY_KEYS: Final = 12
CONTINUITY_SIGNALS: Final = 20
CONTINUITY_TASK_BYTES: Final = 12_000

# DOCUMENT — Markdown source given to document_exports, and assembled bundles.
DOCUMENT_SOURCE_BYTES: Final = 60_000
DOCUMENT_BLOCKS: Final = 500  # one block per heading, paragraph, list item, table, code
# Nesting of lists, in Markdown and in the V1.1 contract (G03-1b): four levels.
DOCUMENT_LIST_DEPTH: Final = 4
DOCUMENT_TABLE_ROWS: Final = 100  # header row included
DOCUMENT_TABLE_COLUMNS: Final = 6
DOCUMENT_TABLE_CELL_CHARS: Final = 3_000

# ASSEMBLY — sectioned edition only (``clawfedora-doc-bundle --plan``), G03-2. Measured
# on 16 sections of French prose, code and tables (170 kB, 1 936 blocks, 126 pages):
# PDF 5.2 s, DOCX 2.8 s, ODT 0.3 s, 106 MiB peak. Pathological inputs at these ceilings
# (16 x 12 kB of code lines, 96 tables of 100 rows) are refused within 2.6 s, at most
# 145 MiB. Agent tools, revision audits and ingestion keep their own limits.
ASSEMBLY_SECTIONS: Final = SECTION_MAX_PARTS
ASSEMBLY_SOURCE_BYTES: Final = SECTION_MAX_PARTS * SECTION_BYTES  # 192 000
ASSEMBLY_BLOCKS: Final = 2_400
ASSEMBLY_PDF_PAGES: Final = 200
# Private resume state of one sectioned edition (read back from disk, hostile-safe).
ASSEMBLY_STATE_BYTES: Final = 256_000
ASSEMBLY_PLAN_BYTES: Final = 16_000

# CONTRACT — structured V1 source (document_spec); V1.1 keeps the same field limits.
CONTRACT_SOURCE_BYTES: Final = 60_000
CONTRACT_BLOCKS: Final = 200
CONTRACT_HEADING_CHARS: Final = 150
CONTRACT_HEADING_LEVELS: Final = 4
CONTRACT_PARAGRAPH_CHARS: Final = 4_000
CONTRACT_LIST_ITEMS: Final = 30  # per list level
# V1.1 nested lists: all levels of one list block together (four full levels of 30).
CONTRACT_LIST_TOTAL_ITEMS: Final = 120
CONTRACT_LIST_ITEM_CHARS: Final = 1_000
CONTRACT_TABLE_HEADER_CHARS: Final = 120
CONTRACT_TABLE_COLUMNS: Final = 6
CONTRACT_TABLE_ROWS: Final = 100  # body rows, header excluded
CONTRACT_TABLE_CELL_CHARS: Final = 1_000
CONTRACT_CODE_CHARS: Final = 8_000

# RENDER — print engines. Only the PDF has a page ceiling (layout cost, review effort).
RENDER_PDF_PAGES: Final = 80
# Layout passes of a PDF with a table of contents: its page numbers must be stable.
RENDER_PDF_PASSES: Final = 4

# INGESTION — ODT packages read back for review (odt_documents.extract_text).
INGESTION_ODT_BYTES: Final = 8 * 1024 * 1024
INGESTION_ODT_MEMBERS: Final = 100
INGESTION_ODT_XML_BYTES: Final = 1024 * 1024
INGESTION_ODT_TOTAL_BYTES: Final = 4 * 1024 * 1024
INGESTION_ODT_RATIO: Final = 100
INGESTION_ODT_TEXT_CHARS: Final = 2_000_000

# Diagnostic categories of a refused rendering.
SIZE, PAGINATION, LINK, TYPOGRAPHY, STRUCTURE, ENGINE = (
    "taille", "pagination", "lien", "typographie", "structure", "moteur",
)
CATEGORIES: Final = frozenset({SIZE, PAGINATION, LINK, TYPOGRAPHY, STRUCTURE, ENGINE})


class RenderRefused(ValueError):
    """An expected refusal, with a French message that says what to change.

    It stays a ``ValueError`` so existing callers keep working; the category lets a
    caller tell a size problem from a broken link or an unprintable character.
    """

    def __init__(self, category: str, message: str) -> None:
        if category not in CATEGORIES:
            raise ValueError("catégorie de refus inconnue")
        super().__init__(message)
        self.category = category


def refuse_unexpected(kind: str, exc: BaseException) -> RenderRefused:
    """Keep the cause chained; the message never claims a size problem it cannot prove."""
    return RenderRefused(
        ENGINE,
        f"export {kind.upper()} : erreur interne du moteur de rendu "
        f"({type(exc).__name__}), cause non identifiée : réduire le document ne la corrige "
        "pas forcément ; conserver la source et signaler l'incident",
    )
