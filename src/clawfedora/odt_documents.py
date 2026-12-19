"""Small, deterministic ODF 1.3 text exports and bounded offline text extraction.

Only document text is read. Embedded objects, styles, macros and external resources
are never executed or fetched. No office process or additional package is needed.
"""

from __future__ import annotations

import io
import re
import stat
import zipfile
import zlib
from pathlib import PurePosixPath
from typing import Any
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring

from clawfedora import document_limits
from clawfedora.document_model import (
    BULLETS,
    Code,
    Run,
    dest_name,
    is_heading,
    link_spans,
    plain,
    runs,
)
from clawfedora.document_theme import (
    CALLOUT_TONES,
    STATE_COLORS,
    DocumentTheme,
    running_header,
    state_color,
)

MIME = "application/vnd.oasis.opendocument.text"
MAX_INPUT = document_limits.INGESTION_ODT_BYTES
MAX_MEMBERS = document_limits.INGESTION_ODT_MEMBERS
MAX_XML = document_limits.INGESTION_ODT_XML_BYTES
MAX_TOTAL = document_limits.INGESTION_ODT_TOTAL_BYTES
MAX_RATIO = document_limits.INGESTION_ODT_RATIO
NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "svg": "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
    "dc": "http://purl.org/dc/elements/1.1/",
    "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
}


def _node(parent: ET.Element, tag: str, attrs: dict[str, str] | None = None) -> ET.Element:
    return ET.SubElement(parent, tag, attrs or {})


def _root(tag: str) -> ET.Element:
    return ET.Element(
        tag, {f"xmlns:{key}": value for key, value in NS.items()} | {"office:version": "1.3"}
    )


def _literal(parent: ET.Element, value: str) -> None:
    # XML 1.0 rejects these controls even if Python's serializer accepts them.
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError("ODT : caractère XML interdit")
    previous: ET.Element | None = parent[-1] if len(parent) else None
    for token in re.split(r"( +|\t|\n)", value):
        if not token:
            continue
        if token.isspace():
            tag = "text:line-break" if token == "\n" else "text:tab" if token == "\t" else "text:s"
            attrs = {"text:c": str(len(token))} if tag == "text:s" else {}
            previous = _node(parent, tag, attrs)
        elif previous is None:
            parent.text = (parent.text or "") + token
        else:
            previous.tail = (previous.tail or "") + token


def _styles(theme: DocumentTheme) -> bytes:
    root = _root("office:document-styles")
    fonts = _node(root, "office:font-face-decls")
    for name in ("DejaVu Sans", "DejaVu Sans Mono"):
        _node(fonts, "style:font-face", {"style:name": name, "svg:font-family": name})
    styles = _node(root, "office:styles")
    normal = _node(styles, "style:default-style", {"style:family": "paragraph"})
    _node(normal, "style:paragraph-properties", {"fo:margin-bottom": "0.25cm"})
    _node(
        normal, "style:text-properties", {"style:font-name": "DejaVu Sans", "fo:font-size": "10.5pt"}
    )
    _node(styles, "style:style", {"style:name": "Standard", "style:family": "paragraph"})
    for level in range(1, 7):
        heading = _node(
            styles,
            "style:style",
            {
                "style:name": f"H{level}",
                "style:family": "paragraph",
                "style:parent-style-name": "Standard",
                "style:next-style-name": "Standard",
                "style:default-outline-level": str(level),
            },
        )
        _node(
            heading,
            "style:paragraph-properties",
            {"fo:keep-with-next": "always", "fo:margin-top": "0.4cm"},
        )
        _node(
            heading,
            "style:text-properties",
            {
                "fo:font-weight": "bold",
                "fo:font-size": f"{19 if level == 1 else 15 if level == 2 else 12}pt",
                "fo:color": theme.secondary,
            },
        )
    for name, font, size in (("Code", "DejaVu Sans Mono", "8pt"), ("Quote", "DejaVu Sans", "10.5pt")):
        style = _node(
            styles,
            "style:style",
            {"style:name": name, "style:family": "paragraph", "style:parent-style-name": "Standard"},
        )
        _node(style, "style:paragraph-properties", {"fo:margin-left": "0.5cm"})
        _node(style, "style:text-properties", {"style:font-name": font, "fo:font-size": size})
    language = _node(styles, "style:style", {
        "style:name": "CodeLanguage", "style:family": "paragraph",
        "style:parent-style-name": "Standard",
    })
    _node(language, "style:paragraph-properties", {
        "fo:margin-left": "0.5cm", "fo:margin-bottom": "0.05cm", "fo:keep-with-next": "always",
    })
    _node(language, "style:text-properties", {"fo:font-size": "7.5pt", "fo:color": "#5f7480"})
    link = _node(styles, "style:style", {
        "style:name": "Internal_20_Link", "style:display-name": "Internal Link",
        "style:family": "text",
    })
    _node(link, "style:text-properties", {
        "fo:color": "#1d4ed8", "style:text-underline-style": "solid",
        "style:text-underline-width": "auto", "style:text-underline-color": "font-color",
    })
    inherited = _node(styles, "style:style", {
        "style:name": "Inherited_20_Link", "style:display-name": "Inherited Link",
        "style:family": "text",
    })
    _node(inherited, "style:text-properties", {
        "style:text-underline-style": "solid", "style:text-underline-width": "auto",
        "style:text-underline-color": "font-color",
    })
    for name, display, size, weight in (
        ("Contents_20_Heading", "Contents Heading", "14pt", "bold"),
        ("Contents_20_1", "Contents 1", "10pt", "bold"),
        ("Contents_20_2", "Contents 2", "9.5pt", "normal"),
        ("Contents_20_3", "Contents 3", "9.5pt", "normal"),
    ):
        contents = _node(styles, "style:style", {
            "style:name": name, "style:display-name": display, "style:family": "paragraph",
            "style:parent-style-name": "Standard", "style:class": "index",
        })
        suffix = name[-1]
        properties = _node(contents, "style:paragraph-properties", {
            "fo:margin-left": f"{0.5 * (int(suffix) - 1):.1f}cm" if suffix.isdigit() else "0cm",
            "fo:margin-bottom": "0.1cm",
        })
        if suffix.isdigit():
            stops = _node(properties, "style:tab-stops")
            _node(stops, "style:tab-stop", {
                "style:position": "17cm", "style:type": "right", "style:leader-style": "dotted",
                "style:leader-text": ".",
            })
        _node(contents, "style:text-properties", {
            "fo:font-size": size, "fo:font-weight": weight,
            **({"fo:color": theme.secondary} if not suffix.isdigit() else {}),
        })
    for name, ordered in (("Bullet", False), ("Numbered", True)):
        list_style = _node(styles, "text:list-style", {"style:name": name})
        for level in range(1, document_limits.DOCUMENT_LIST_DEPTH + 1):
            attrs = {"text:level": str(level)}
            if ordered:
                attrs |= {"style:num-format": "1", "style:num-suffix": "."}
                tag = "text:list-level-style-number"
            else:
                attrs["text:bullet-char"] = BULLETS[(level - 1) % len(BULLETS)]
                tag = "text:list-level-style-bullet"
            level_node = _node(list_style, tag, attrs)
            _node(level_node, "style:list-level-properties", {
                # Room for a label up to "999.", as in the DOCX (0.95 cm per level).
                "text:space-before": f"{0.95 * (level - 1) + 0.2:.2f}cm",
                "text:min-label-width": "0.95cm",
            })
    outline = _node(styles, "text:outline-style", {"style:name": "Outline"})
    for level in range(1, 11):
        _node(outline, "text:outline-level-style", {
            "text:level": str(level), "style:num-format": "",
        })
    for name, size, color in (
        ("Title", "26pt", theme.primary), ("Subtitle", "12pt", theme.secondary),
        ("Reference", "8pt", theme.secondary),
    ):
        style = _node(styles, "style:style", {
            "style:name": name, "style:family": "paragraph",
            "style:parent-style-name": "Standard",
        })
        if name == "Subtitle":
            _node(style, "style:paragraph-properties", {
                "fo:keep-with-next": "always", "fo:border-bottom": f"1pt solid {theme.accent}",
                "fo:padding-bottom": "0.15cm", "fo:margin-bottom": "0.6cm",
            })
        elif name != "Reference":
            _node(style, "style:paragraph-properties", {"fo:keep-with-next": "always"})
        _node(style, "style:text-properties", {
            "fo:font-size": size, "fo:color": color,
            "fo:font-weight": "bold" if name == "Title" else "normal",
        })
    auto = _node(root, "office:automatic-styles")
    page = _node(auto, "style:page-layout", {"style:name": "A4"})
    _node(
        page,
        "style:page-layout-properties",
        {
            "fo:page-width": "21cm",
            "fo:page-height": "29.7cm",
            "style:print-orientation": "portrait",
            "fo:margin": "2cm",
        },
    )
    masters = _node(root, "office:master-styles")
    master = _node(
        masters, "style:master-page", {"style:name": "Standard", "style:page-layout-name": "A4"}
    )
    header = running_header(theme)
    if header:
        # Page 1 carries the title banner alone; the running header starts on page 2.
        _literal(_node(_node(master, "style:header"), "text:p"), header)
        _node(_node(master, "style:header-first"), "text:p")
    # With a first-page header, ODF 1.3 also takes the first page's footer from
    # ``style:footer-first``: without it, page 1 would print no footer at all.
    for tag in ("style:footer", *(("style:footer-first",) if header else ())):
        paragraph = _node(_node(master, tag), "text:p")
        if theme.footer:
            _literal(paragraph, theme.footer + "  ·  ")
        _node(paragraph, "text:page-number", {"text:select-page": "current"}).text = "1"
    serialized: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized


def _meta(theme: DocumentTheme) -> bytes:
    """Declared identity only: no date, no user name, no machine information."""
    root = _root("office:document-meta")
    meta = _node(root, "office:meta")
    _node(meta, "meta:generator").text = "ClawFedora"
    if theme.title:
        _node(meta, "dc:title").text = theme.title
    if theme.language:
        _node(meta, "dc:language").text = theme.language
    if theme.author:
        _node(meta, "meta:initial-creator").text = theme.author
        _node(meta, "dc:creator").text = theme.author
    serialized: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized


def _rich(parent: ET.Element, value: Any, styles: dict[tuple[bool, bool, bool], str],
          auto: ET.Element, *, inherit: bool = False) -> None:
    """Marks as automatic text styles; an internal link as ``text:a`` to a bookmark.

    Every internal link is a ``text:a``, in headings and header cells too; with
    ``inherit`` it keeps the surrounding colour and is only underlined.
    """
    link_style = "Inherited_20_Link" if inherit else "Internal_20_Link"
    for target, group in link_spans(runs(value)):
        container = parent
        if target is not None:
            container = _node(parent, "text:a", {
                "xlink:type": "simple", "xlink:href": "#" + dest_name(target),
                "text:style-name": link_style, "text:visited-style-name": link_style,
            })
        for run in group:
            key = (run.bold, run.italic, run.code)
            if not any(key):
                _literal(container, run.text)
                continue
            if key not in styles:
                name = "T" + "".join(flag for flag, on in zip("bic", key, strict=True) if on)
                style = _node(auto, "style:style", {"style:name": name, "style:family": "text"})
                properties: dict[str, str] = {}
                if run.bold:
                    properties["fo:font-weight"] = "bold"
                if run.italic:
                    properties["fo:font-style"] = "italic"
                if run.code:
                    properties |= {
                        "style:font-name": "DejaVu Sans Mono", "fo:font-size": "9pt",
                        "fo:background-color": "#eef3f6",
                    }
                _node(style, "style:text-properties", properties)
                styles[key] = name
            _literal(_node(container, "text:span", {"text:style-name": styles[key]}), run.text)


def render(parts: list[tuple[str, Any]], theme: DocumentTheme | None = None) -> bytes:
    """Render the common part model; ODT is an export, never model text."""
    from clawfedora.document_model import headings
    from clawfedora.document_pdf import TOC_TITLES

    theme = theme or DocumentTheme.neutral("")
    root = _root("office:document-content")
    auto = _node(root, "office:automatic-styles")
    text_styles: dict[tuple[bool, bool, bool], str] = {}
    if any(kind == "print-page-break" for kind, _ in parts):
        heading_break = _node(auto, "style:style", {
            "style:name": "H1PageBreak", "style:family": "paragraph",
            "style:parent-style-name": "H1", "style:next-style-name": "Standard",
        })
        _node(heading_break, "style:paragraph-properties", {
            "fo:break-before": "page", "fo:keep-with-next": "always",
            "fo:margin-top": "0.4cm",
        })
    rule_style = _node(auto, "style:style", {
        "style:name": "Rule", "style:family": "paragraph", "style:parent-style-name": "Standard",
    })
    _node(rule_style, "style:paragraph-properties", {
        "fo:border-bottom": f"0.6pt solid {theme.accent}", "fo:padding-bottom": "0.05cm",
    })
    for depth in range(1, document_limits.DOCUMENT_LIST_DEPTH + 1):
        nested = _node(auto, "style:style", {
            "style:name": f"CodeDepth{depth}", "style:family": "paragraph",
            "style:parent-style-name": "Code",
        })
        _node(nested, "style:paragraph-properties", {"fo:margin-left": f"{0.5 + 0.6 * depth:.1f}cm"})
    table_style = _node(auto, "style:style", {"style:name": "DocTable", "style:family": "table"})
    _node(table_style, "style:table-properties", {"style:width": "17cm", "table:align": "left"})
    for name, header in (("Cell", False), ("HeaderCell", True)):
        cell = _node(auto, "style:style", {"style:name": name, "style:family": "table-cell"})
        _node(
            cell,
            "style:table-cell-properties",
            {
                "fo:border": "0.5pt solid #8497a0",
                "fo:padding": "0.15cm",
                "fo:background-color": theme.secondary if header else "#ffffff",
            },
        )
        if header:
            _node(cell, "style:text-properties", {"fo:font-weight": "bold", "fo:color": "#ffffff"})
    for tone, (ink, fill) in CALLOUT_TONES.items():
        box = _node(auto, "style:style", {
            "style:name": f"Callout_{tone}", "style:family": "paragraph",
            "style:parent-style-name": "Standard",
        })
        _node(box, "style:paragraph-properties", {
            "fo:background-color": fill, "fo:border-left": f"3pt solid {ink}",
            "fo:padding-left": "0.3cm", "fo:margin-bottom": "0cm",
            "fo:keep-with-next": "always",
        })
        ink_style = _node(auto, "style:style", {
            "style:name": f"Ink_{tone}", "style:family": "text",
        })
        _node(ink_style, "style:text-properties", {"fo:color": ink, "fo:font-weight": "bold"})
    for index, color in enumerate(dict.fromkeys(STATE_COLORS.values())):
        state_style = _node(auto, "style:style", {
            "style:name": f"State{index}", "style:family": "text",
        })
        _node(state_style, "style:text-properties", {"fo:color": color, "fo:font-weight": "bold"})
    state_names = {
        color: f"State{i}" for i, color in enumerate(dict.fromkeys(STATE_COLORS.values()))
    }
    signature = _node(auto, "style:style", {
        "style:name": "Signature", "style:family": "paragraph",
        "style:parent-style-name": "Standard",
    })
    _node(signature, "style:paragraph-properties", {
        "fo:margin-top": "0.6cm", "fo:padding-top": "0.15cm",
        "fo:border-top": f"0.5pt solid {theme.accent}",
    })
    _node(signature, "style:text-properties", {
        "fo:font-style": "italic", "fo:color": theme.secondary,
    })
    body = _node(_node(root, "office:body"), "office:text")
    # Open lists, outermost first: (list id, text:list, last text:list-item).
    open_lists: list[list[Any]] = []
    tables = 0
    pictures: dict[str, bytes] = {}
    pending_anchor: str | None = None
    page_break_before = False
    levels = {anchor: level for level, _text, anchor in headings(parts)}

    def rich(parent: ET.Element, value: Any, *, inherit: bool = False) -> None:
        _rich(parent, value, text_styles, auto, inherit=inherit)

    for kind, value in parts:
        if kind == "item":
            del open_lists[value.depth + 1:]
            if len(open_lists) == value.depth + 1 and open_lists[-1][0] != value.list_id:
                open_lists.pop()
            if len(open_lists) < value.depth + 1:
                holder = open_lists[-1][2] if open_lists else body
                if holder is None:
                    holder = _node(open_lists[-1][1], "text:list-item")
                    open_lists[-1][2] = holder
                listing = _node(holder, "text:list", {
                    "text:style-name": "Numbered" if value.ordered else "Bullet",
                })
                open_lists.append([value.list_id, listing, None])
            if value.label or open_lists[-1][2] is None:
                attrs = (
                    {"text:start-value": str(value.number)} if value.number is not None else {}
                )
                open_lists[-1][2] = _node(open_lists[-1][1], "text:list-item", attrs)
            rich(_node(open_lists[-1][2], "text:p"), value.text)
            continue
        if isinstance(value, Code) and value.depth and len(open_lists) >= value.depth:
            holder = open_lists[value.depth - 1][2]
            del open_lists[value.depth:]
            if value.language:
                _literal(_node(holder, "text:p", {"text:style-name": "CodeLanguage"}),
                         value.language)
            _literal(_node(holder, "text:p", {"text:style-name": "Code"}), value.text)
            continue
        open_lists = []
        if kind == "print-page-break":
            page_break_before = True
        elif kind == "anchor":
            pending_anchor = value
        elif kind == "toc":
            top = min(levels[entry.anchor] for entry in value)
            title = TOC_TITLES["en" if theme.language == "en" else "fr"]
            toc_node = _node(body, "text:table-of-content", {
                "text:name": "Sommaire1", "text:protected": "true",
            })
            source = _node(toc_node, "text:table-of-content-source", {
                "text:outline-level": str(top + 2), "text:use-outline-level": "true",
            })
            _node(source, "text:index-title-template", {
                "text:style-name": "Contents_20_Heading",
            }).text = title
            for level in range(1, top + 3):
                template = _node(source, "text:table-of-content-entry-template", {
                    "text:outline-level": str(level),
                    "text:style-name": f"Contents_20_{min(max(level - top + 1, 1), 3)}",
                })
                _node(template, "text:index-entry-link-start", {
                    "text:style-name": "Internal_20_Link",
                })
                _node(template, "text:index-entry-text")
                _node(template, "text:index-entry-tab-stop", {
                    "style:type": "right", "style:leader-char": ".",
                })
                _node(template, "text:index-entry-page-number")
                _node(template, "text:index-entry-link-end")
            index_body = _node(toc_node, "text:index-body")
            head = _node(index_body, "text:index-title", {"text:name": "Sommaire1_Head"})
            _literal(_node(head, "text:p", {"text:style-name": "Contents_20_Heading"}), title)
            # Cached entries: clickable at once; no page number is invented, the
            # office suite computes them when the index is updated.
            for entry in value:
                line = _node(index_body, "text:p", {
                    "text:style-name": f"Contents_20_{entry.level + 1}",
                })
                _literal(_node(line, "text:a", {
                    "xlink:type": "simple", "xlink:href": "#" + dest_name(entry.anchor),
                    "text:style-name": "Internal_20_Link",
                    "text:visited-style-name": "Internal_20_Link",
                }), entry.text)
        elif kind == "rule":
            _node(body, "text:p", {"text:style-name": "Rule"})
        elif kind == "figure":
            path = f"Pictures/figure-{len(pictures) + 1}.png"
            pictures[path] = value.png
            width, height = value.dimensions_cm()
            paragraph = _node(body, "text:p")
            frame = _node(paragraph, "draw:frame", {
                "draw:name": f"Figure{len(pictures)}", "text:anchor-type": "as-char",
                "svg:width": f"{width:.3f}cm", "svg:height": f"{height:.3f}cm",
            })
            _node(frame, "svg:title").text = value.alt
            _node(frame, "svg:desc").text = value.caption
            _node(frame, "draw:image", {
                "xlink:href": path, "xlink:type": "simple",
                "xlink:show": "embed", "xlink:actuate": "onLoad",
            })
            _literal(_node(body, "text:p", {"text:style-name": "Reference"}), value.caption)
        elif kind == "internal-link":
            label, target = value
            rich(_node(body, "text:p"), (Run(label, target=target),))
        elif kind in {"numbered-group", "bullet-group"}:
            for position, item in enumerate(value, 1):
                prefix = f"{position}. " if kind == "numbered-group" else "• "
                _literal(_node(body, "text:p"), prefix + item)
        elif kind in {"title", "subtitle", "reference"}:
            paragraph = _node(body, "text:p", {"text:style-name": kind.title()})
            if kind == "title" and pending_anchor is not None:
                # G03-A01: the deduplicated first heading keeps its anchor on the banner.
                _node(paragraph, "text:bookmark", {"text:name": dest_name(pending_anchor)})
                pending_anchor = None
            _literal(paragraph, value)
        elif kind == "callout":
            tone, label, items = value
            head_line = _node(body, "text:p", {"text:style-name": f"Callout_{tone}"})
            _literal(_node(head_line, "text:span", {"text:style-name": f"Ink_{tone}"}), label)
            for item in items:
                line = _node(body, "text:p", {"text:style-name": f"Callout_{tone}"})
                _literal(line, "• ")
                rich(line, item)
            _node(body, "text:p")
        elif kind == "signature":
            _literal(_node(body, "text:p", {"text:style-name": "Signature"}), value)
        elif kind == "table":
            tables += 1
            columns = max(map(len, value))
            column = _node(
                auto,
                "style:style",
                {"style:name": f"Columns{tables}", "style:family": "table-column"},
            )
            _node(
                column,
                "style:table-column-properties",
                {"style:column-width": f"{17 / columns:.4f}cm"},
            )
            table = _node(
                body, "table:table", {"table:name": f"Table{tables}", "table:style-name": "DocTable"}
            )
            _node(
                table,
                "table:table-column",
                {
                    "table:style-name": f"Columns{tables}",
                    "table:number-columns-repeated": str(columns),
                },
            )
            for index, row in enumerate(value):
                parent = _node(table, "table:table-header-rows") if index == 0 else table
                tr = _node(parent, "table:table-row")
                for cell_text in [*row, *([""] * (columns - len(row)))]:
                    cell = _node(
                        tr,
                        "table:table-cell",
                        {
                            "office:value-type": "string",
                            "table:style-name": "HeaderCell" if index == 0 else "Cell",
                        },
                    )
                    cell_ink = state_color(plain(cell_text)) if index else None
                    target = _node(cell, "text:p")
                    if cell_ink:
                        target = _node(
                            target, "text:span", {"text:style-name": state_names[cell_ink]},
                        )
                        rich(target, cell_text, inherit=True)
                    else:
                        rich(target, cell_text, inherit=index == 0)
        elif kind == "code":
            code = value if isinstance(value, Code) else Code(value)
            if code.language:
                _literal(_node(body, "text:p", {"text:style-name": "CodeLanguage"}), code.language)
            _literal(_node(body, "text:p", {"text:style-name": "Code"}), code.text)
        else:
            heading = is_heading(kind)
            attrs = (
                {"text:outline-level": kind[1:], "text:style-name": kind.upper()}
                if heading
                else {"text:style-name": "Quote" if kind == "quote" else "Standard"}
            )
            if heading and page_break_before:
                attrs["text:style-name"] = "H1PageBreak"
                page_break_before = False
            paragraph = _node(body, "text:h" if heading else "text:p", attrs)
            if heading and pending_anchor is not None:
                _node(paragraph, "text:bookmark", {"text:name": dest_name(pending_anchor)})
                pending_anchor = None
            rich(paragraph, value, inherit=heading)
    manifest = ET.Element(
        "manifest:manifest", {"xmlns:manifest": NS["manifest"], "manifest:version": "1.3"}
    )
    for path, mime in (
        ("/", MIME), ("content.xml", "text/xml"), ("styles.xml", "text/xml"),
        ("meta.xml", "text/xml"),
    ):
        _node(
            manifest, "manifest:file-entry", {"manifest:full-path": path, "manifest:media-type": mime}
        )
    for path in pictures:
        _node(manifest, "manifest:file-entry", {
            "manifest:full-path": path, "manifest:media-type": "image/png",
        })
    files = {
        "mimetype": MIME.encode(),
        "content.xml": ET.tostring(root, encoding="utf-8", xml_declaration=True),
        "styles.xml": _styles(theme),
        "meta.xml": _meta(theme),
        "META-INF/manifest.xml": ET.tostring(manifest, encoding="utf-8", xml_declaration=True),
        **pictures,
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            # Stored XML keeps even highly repetitive generated text within the import ratio limit.
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(entry, data)
    return out.getvalue()


def extract_text(
    data: bytes, *, max_chars: int = document_limits.INGESTION_ODT_TEXT_CHARS,
) -> str:
    """Read only text paragraphs/headings in a checked package, without extraction to disk."""
    if len(data) > MAX_INPUT or max_chars < 1:
        raise ValueError("ODT : taille ou budget hors limites")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if not 1 <= len(infos) <= MAX_MEMBERS:
                raise ValueError("ODT : trop de membres")
            total, seen = 0, set()
            for info in infos:
                path = PurePosixPath(info.filename)
                mode = (info.external_attr >> 16) & 0o170000
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in info.filename
                    or not path.parts
                    or info.filename.casefold() in seen
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or info.flag_bits & 1
                ):
                    raise ValueError("ODT : membre interdit, dupliqué, lié ou chiffré")
                seen.add(info.filename.casefold())
                total += info.file_size
                if total > MAX_TOTAL or info.file_size / max(1, info.compress_size) > MAX_RATIO:
                    raise ValueError("ODT : limites de décompression dépassées")
                if (
                    info.filename in {"content.xml", "META-INF/manifest.xml"}
                    and info.file_size > MAX_XML
                ):
                    raise ValueError("ODT : XML trop volumineux")
            if (
                archive.getinfo("mimetype").file_size != len(MIME)
                or archive.read("mimetype") != MIME.encode()
            ):
                raise ValueError("ODT : type MIME invalide")
            manifest = fromstring(
                archive.read("META-INF/manifest.xml"),
                forbid_dtd=True,
                forbid_entities=True,
                forbid_external=True,
            )
            if manifest.tag != f"{{{NS['manifest']}}}manifest":
                raise ValueError("ODT : manifeste invalide")
            if manifest.find(".//manifest:encryption-data", NS) is not None:
                raise ValueError("ODT : document chiffré")
            entries = {
                e.get(f"{{{NS['manifest']}}}full-path"): e.get(f"{{{NS['manifest']}}}media-type")
                for e in manifest.findall("manifest:file-entry", NS)
            }
            if entries.get("/") != MIME or entries.get("content.xml") != "text/xml":
                raise ValueError("ODT : manifeste incompatible")
            content = fromstring(
                archive.read("content.xml"),
                forbid_dtd=True,
                forbid_entities=True,
                forbid_external=True,
            )
    except (
        zipfile.BadZipFile,
        OSError,
        KeyError,
        RuntimeError,
        NotImplementedError,
        ET.ParseError,
        EOFError,
        zlib.error,
    ) as exc:
        raise ValueError("ODT : document illisible ou incomplet") from exc
    if content.tag != f"{{{NS['office']}}}document-content":
        raise ValueError("ODT : contenu incompatible")
    body = content.find("office:body/office:text", NS)
    if body is None:
        raise ValueError("ODT : corps texte absent")
    chunks: list[str] = []
    size = 0

    def add(value: str) -> None:
        nonlocal size
        size += len(value)
        if size > max_chars:
            raise ValueError("ODT : texte dépasse le budget autorisé")
        chunks.append(value)

    def walk(node: ET.Element, depth: int = 0) -> None:
        if depth > 64:
            raise ValueError("ODT : XML trop imbriqué")
        # Refuse compressed logical repetitions instead of silently omitting source text.
        for key in ("number-columns-repeated", "number-rows-repeated"):
            if (
                node.tag != f"{{{NS['table']}}}table-column"
                and int(node.get(f"{{{NS['table']}}}{key}", "1")) != 1
            ):
                raise ValueError("ODT : répétition de cellules non prise en charge")
        if node.text:
            add(node.text)
        for child in node:
            if child.tag == f"{{{NS['text']}}}s":
                count = int(child.get(f"{{{NS['text']}}}c", "1"))
                if not 1 <= count <= max_chars - size:
                    raise ValueError("ODT : répétition d'espaces hors limites")
                add(" " * count)
            elif child.tag == f"{{{NS['text']}}}tab":
                add("\t")
            elif child.tag == f"{{{NS['text']}}}line-break":
                add("\n")
            elif child.tag in {f"{{{NS['office']}}}scripts", f"{{{NS['text']}}}tracked-changes"}:
                continue
            else:
                walk(child, depth + 1)
            if child.tail:
                add(child.tail)
        if node.tag in {f"{{{NS['text']}}}p", f"{{{NS['text']}}}h"}:
            add("\n")

    walk(body)
    result = "".join(chunks).strip()
    if not result:
        raise ValueError("ODT : sans texte exploitable")
    return result
