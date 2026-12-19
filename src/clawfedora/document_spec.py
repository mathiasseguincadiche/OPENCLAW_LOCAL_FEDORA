"""Versioned, offline source contract for documentary renderers."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from clawfedora import document_limits as L
from clawfedora.editorial_identity import render
from clawfedora.structured_response import parse_response

MAX_BYTES = L.CONTRACT_SOURCE_BYTES
SUPPORTS = frozenset({"github", "notion", "docx", "pdf", "odt", "pptx", "xlsx"})
KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")
SHA = re.compile(r"[0-9a-f]{64}")
PATH = re.compile(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*")
DATE = re.compile(r"20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])")
CALLOUT_TONES = frozenset({
    "objectif", "en_bref", "analogie", "attention", "irreversible", "preuve",
})


def _object(value: object, fields: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("contrat documentaire : champs divergents")
    return value


def _text(value: object, limit: int, *, multiline: bool = False) -> str:
    if (
        not isinstance(value, str) or not value.strip() or len(value) > limit
        or any(not c.isprintable() and not (multiline and c == "\n") for c in value)
    ):
        raise ValueError("contrat documentaire : texte invalide ou hors limites")
    return value


def _key(value: object) -> str:
    result = _text(value, 64)
    if KEY.fullmatch(result) is None:
        raise ValueError("contrat documentaire : identifiant invalide")
    return result


def _choice(value: object, allowed: set[str] | frozenset[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("contrat documentaire : valeur inconnue")
    return value


def _list(value: object, low: int, high: int) -> list[Any]:
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ValueError("contrat documentaire : liste hors limites")
    return value


def _relative(value: object) -> str:
    path = _text(value, 240)
    if PATH.fullmatch(path) is None or any(
        part in {".", ".."} for part in path.split("/")
    ):
        raise ValueError("contrat documentaire : chemin local non canonique")
    return path


def _references(values: object, known: dict[str, str], visibility: str) -> list[str]:
    refs = [_key(value) for value in _list(values, 0, 12)]
    if len(set(refs)) != len(refs) or any(ref not in known for ref in refs):
        raise ValueError("contrat documentaire : référence inconnue ou dupliquée")
    if visibility == "public" and any(known[ref] == "private" for ref in refs):
        raise ValueError("contrat documentaire : référence privée dans contenu public")
    return refs


VERSIONS = frozenset({"1.0.0", "1.1.0"})


def _rich(value: object, limit: int, *, multiline: bool = False, rich: bool) -> str:
    """V1.1 text: Markdown inline marks, validated here, kept as written."""
    text = _text(value, limit, multiline=multiline)
    if rich:
        from clawfedora.document_model import parse_text

        parse_text(text)  # refuses an external link, an image or an unknown element
    return text


def _items(value: object, rich: bool, depth: int, count: list[int]) -> list[Any]:
    items: list[Any] = []
    for item in _list(value, 1, L.CONTRACT_LIST_ITEMS):
        count[0] += 1
        if count[0] > L.CONTRACT_LIST_TOTAL_ITEMS:
            raise ValueError(
                f"liste : {L.CONTRACT_LIST_TOTAL_ITEMS} éléments maximum, niveaux compris"
            )
        if isinstance(item, dict) and rich:
            entry = _object(item, {"text", "list"})
            items.append({
                "text": _rich(entry["text"], L.CONTRACT_LIST_ITEM_CHARS, rich=True),
                "list": _list_block(entry["list"], rich, depth + 1, count),
            })
        else:
            items.append(_rich(item, L.CONTRACT_LIST_ITEM_CHARS, rich=rich))
    return items


def _list_block(value: object, rich: bool, depth: int, count: list[int]) -> dict[str, Any]:
    """A nested V1.1 list: ``ordered``, ``items`` and an optional ``start``."""
    if depth >= L.DOCUMENT_LIST_DEPTH:
        raise ValueError(f"liste : {L.DOCUMENT_LIST_DEPTH} niveaux maximum")
    if not isinstance(value, dict):
        raise ValueError("liste imbriquée : objet ordered, items attendu")
    raw = _object(value, {"ordered", "items"} | ({"start"} & set(value)))
    if type(raw["ordered"]) is not bool:
        raise ValueError("contrat documentaire : type de liste invalide")
    result: dict[str, Any] = {"ordered": raw["ordered"]}
    if "start" in raw:
        result["start"] = _start(raw["start"], raw["ordered"])
    result["items"] = _items(raw["items"], rich, depth, count)
    return result


def _start(value: object, ordered: bool) -> int:
    if not ordered or type(value) is not int or not 0 <= value <= 9_999:
        raise ValueError("liste : start entier de 0 à 9999, liste numérotée uniquement")
    return value


def _block(value: object, sources: dict[str, str], rich: bool = False) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("contrat documentaire : bloc invalide")
    kind = _choice(value.get("kind"), {
        "heading", "paragraph", "list", "table", "code", "image", "link", "callout",
    })
    common = {"id", "kind", "visibility", "sources"}
    specific = {
        "heading": {"level", "text"}, "paragraph": {"text"},
        "list": {"ordered", "items"}, "table": {"headers", "rows"},
        "code": {"language", "text"}, "image": {"asset", "caption", "alt", "placement"},
        "link": {"text", "target"}, "callout": {"tone", "text"},
    }
    fields = common | specific[kind]
    if kind == "heading" and "print_page_break_before" in value:
        fields = fields | {"print_page_break_before"}
    if kind == "callout" and "items" in value:
        fields = fields | {"items"}
    if kind == "image" and "diagram" in value:
        fields = fields | {"diagram"}
    if kind == "list" and rich and "start" in value:
        fields = fields | {"start"}
    block = _object(value, fields)
    visibility = _choice(block["visibility"], {"public", "private"})
    result: dict[str, Any] = {
        "id": _key(block["id"]), "kind": kind, "visibility": visibility,
        "sources": _references(block["sources"], sources, visibility),
    }
    if kind == "heading":
        level = block["level"]
        if type(level) is not int or not 1 <= level <= L.CONTRACT_HEADING_LEVELS:
            raise ValueError("contrat documentaire : niveau de titre invalide")
        result.update(level=level, text=_text(block["text"], L.CONTRACT_HEADING_CHARS))
        if "print_page_break_before" in block:
            if level != 1 or block["print_page_break_before"] is not True:
                raise ValueError("saut imprimé : true et titre de niveau 1 requis")
            result["print_page_break_before"] = True
    elif kind == "paragraph":
        result["text"] = _rich(
            block["text"], L.CONTRACT_PARAGRAPH_CHARS, multiline=True, rich=rich,
        )
    elif kind == "list":
        if type(block["ordered"]) is not bool:
            raise ValueError("contrat documentaire : type de liste invalide")
        result["ordered"] = block["ordered"]
        if "start" in block:
            result["start"] = _start(block["start"], block["ordered"])
        result["items"] = _items(block["items"], rich, 0, [0])
    elif kind == "table":
        headers = [
            _text(item, L.CONTRACT_TABLE_HEADER_CHARS)
            for item in _list(block["headers"], 1, L.CONTRACT_TABLE_COLUMNS)
        ]
        rows = [
            [
                _rich(item, L.CONTRACT_TABLE_CELL_CHARS, rich=rich)
                for item in _list(row, len(headers), len(headers))
            ]
            for row in _list(block["rows"], 1, L.CONTRACT_TABLE_ROWS)
        ]
        result.update(headers=headers, rows=rows)
    elif kind == "image":
        asset = _key(block["asset"])
        if asset not in result["sources"]:
            raise ValueError("image : source déclarée obligatoire")
        result.update(
            asset=asset, caption=_text(block["caption"], 220), alt=_text(block["alt"], 300),
            placement=_choice(block["placement"], {"cover", "inline"}),
        )
        if "diagram" in block:
            diagram = _object(block["diagram"], {"editable", "vector"})
            editable = _key(diagram["editable"])
            vector = _key(diagram["vector"])
            if len({asset, editable, vector}) != 3 or any(
                ref not in result["sources"] for ref in (editable, vector)
            ):
                raise ValueError("image : références Draw.io et SVG distinctes requises")
            result["diagram"] = {"editable": editable, "vector": vector}
    elif kind == "link":
        result.update(text=_text(block["text"], 150), target=_key(block["target"]))
    elif kind == "callout":
        result.update(tone=_choice(block["tone"], CALLOUT_TONES), text=_text(block["text"], 300))
        if "items" in block:
            result["items"] = [
                _rich(item, 400, rich=rich) for item in _list(block["items"], 1, 5)
            ]
    else:
        result.update(
            language=_key(block["language"]),
            text=_text(block["text"], L.CONTRACT_CODE_CHARS, multiline=True),
        )
    return result


def _signature(value: object) -> dict[str, str]:
    """Who signs the document; the date is declared, never taken from the clock."""
    if not isinstance(value, dict) or "author" not in value or not set(value) <= {
        "author", "role", "date",
    }:
        raise ValueError("contrat documentaire : signature author, role, date")
    result = {key: _text(value[key], 120) for key in ("author", "role") if key in value}
    if "date" in value:
        date = _text(value["date"], 10)
        if DATE.fullmatch(date) is None:
            raise ValueError("contrat documentaire : date de signature AAAA-MM-JJ")
        result["date"] = date
    return result


def block_texts(block: dict[str, Any]) -> list[str]:
    """Every V1.1 text of a block that may carry inline marks or links."""
    if block["kind"] == "paragraph":
        return [block["text"]]
    if block["kind"] == "table":
        return [cell for row in block["rows"] for cell in row]
    if block["kind"] == "callout":
        return list(block.get("items", []))
    if block["kind"] == "list":
        found: list[str] = []
        stack = [block]
        while stack:
            for item in stack.pop()["items"]:
                if isinstance(item, dict):
                    found.append(item["text"])
                    stack.append(item["list"])
                else:
                    found.append(item)
        return found
    return []


def _targets(text: str) -> list[str]:
    from clawfedora.document_model import parse_text

    return [run.target for run in parse_text(text) if run.target is not None]


def uses_v11(spec: dict[str, Any]) -> bool:
    """Whether a document needs V1.1 rendering: marks, links, nesting, start or toc."""
    if spec["schema_version"] != "1.1.0":
        return False
    from clawfedora.document_model import Run, parse_text

    if "toc" in spec:
        return True
    for block in spec["blocks"]:
        if block["kind"] == "list" and (
            "start" in block or any(isinstance(item, dict) for item in block["items"])
        ):
            return True
        if any(parse_text(text) not in {(Run(text),), ()} for text in block_texts(block)):
            return True
    return False


def require_v10_features(spec: dict[str, Any], support: str) -> None:
    """Supports without inline marks refuse a V1.1 document that relies on them."""
    if uses_v11(spec):
        raise ValueError(
            f"{support} : mise en forme V1.1 (marques, liens dans le texte, listes "
            "imbriquées, numérotation de départ ou sommaire) non prise en charge par ce "
            "support ; produire un export imprimé (PDF, DOCX, ODT) ou GitHub, ou une "
            "source V1.0 sans ces éléments"
        )


def canonical_bytes(spec: dict[str, Any]) -> bytes:
    return json.dumps(
        spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def normalize(content: str) -> dict[str, Any]:
    """Validate syntax, structure, palette and declared data classification."""
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_BYTES:
        raise ValueError("contrat documentaire : budget source dépassé")
    parsed = parse_response(content, {"type": "object"})
    fields = {
        "schema_version", "document_id", "title", "language", "visibility",
        "identity", "sources", "blocks",
    }
    version = parsed.get("schema_version") if isinstance(parsed, dict) else None
    rich = version == "1.1.0"
    optional = {"signature"} | ({"toc"} if rich else set())
    raw = _object(parsed, fields | (optional & set(parsed)))
    if raw["schema_version"] not in VERSIONS:
        raise ValueError("contrat documentaire : version inconnue")
    visibility = _choice(raw["visibility"], {"public", "private"})
    identity, _svg = render(raw["identity"])
    sources: list[dict[str, str]] = []
    known: dict[str, str] = {}
    paths: set[str] = set()
    for item in _list(raw["sources"], 0, 40):
        source = _object(item, {"id", "path", "sha256", "visibility"})
        ident = _key(source["id"])
        path = _relative(source["path"])
        digest = _text(source["sha256"], 64)
        scope = _choice(source["visibility"], {"public", "private"})
        if ident in known or path in paths or SHA.fullmatch(digest) is None:
            raise ValueError("contrat documentaire : source dupliquée ou empreinte invalide")
        if visibility == "public" and scope == "private":
            raise ValueError("contrat documentaire : source privée dans document public")
        known[ident] = scope
        paths.add(path)
        sources.append({"id": ident, "path": path, "sha256": digest, "visibility": scope})
    blocks = [
        _block(item, known, rich) for item in _list(raw["blocks"], 1, L.CONTRACT_BLOCKS)
    ]
    if len({item["id"] for item in blocks}) != len(blocks):
        raise ValueError("contrat documentaire : bloc dupliqué")
    if visibility == "public" and any(item["visibility"] == "private" for item in blocks):
        raise ValueError("contrat documentaire : bloc privé dans document public")
    breaks = [index for index, block in enumerate(blocks) if block.get("print_page_break_before")]
    if len(breaks) > 12 or any(
        index == 0 or index == len(blocks) - 1
        or blocks[index - 1]["kind"] == "heading" or blocks[index + 1]["kind"] == "heading"
        for index in breaks
    ):
        raise ValueError("saut imprimé : section avec contenu, douze sauts maximum")
    headings = {b["id"]: b for b in blocks if b["kind"] == "heading"}
    images = [b for b in blocks if b["kind"] == "image"]
    covers = [b for b in images if b["placement"] == "cover"]
    if len(images) > 8 or len(covers) > 1 or (covers and covers[0] != blocks[0]):
        raise ValueError("image : huit maximum, couverture en première position uniquement")
    for block in blocks:
        targets = [block["target"]] if block["kind"] == "link" else (
            [target for text in block_texts(block) for target in _targets(text)] if rich else []
        )
        for target_id in targets:
            target = headings.get(target_id)
            if target is None or (
                block["visibility"] == "public" and target["visibility"] != "public"
            ):
                raise ValueError(
                    f"lien interne « #{target_id} » : cible absente ou privée ; "
                    "viser l'identifiant d'un titre du document"
                )
    result: dict[str, Any] = {
        "schema_version": raw["schema_version"], "document_id": _key(raw["document_id"]),
        "title": _text(raw["title"], 180), "language": _choice(raw["language"], {"fr", "en"}),
        "visibility": visibility, "identity": identity, "sources": sources, "blocks": blocks,
    }
    if "signature" in raw:
        result["signature"] = _signature(raw["signature"])
    if "toc" in raw:
        result["toc"] = _choice(raw["toc"], {"auto", "always", "never"})
    if len(canonical_bytes(result)) > MAX_BYTES:
        raise ValueError("contrat documentaire : source normalisée hors limites")
    return result


def inspect(content: str, support: str) -> dict[str, Any]:
    """Check declared eligibility only; never resolve paths, publish or verify facts."""
    target = _choice(support, SUPPORTS)
    spec = normalize(content)
    if target == "github" and spec["visibility"] != "public":
        raise ValueError("contrat documentaire : publication GitHub privée interdite")
    return {
        "schema_version": spec["schema_version"],
        "document_id": spec["document_id"],
        "support": target,
        "source_sha256": hashlib.sha256(canonical_bytes(spec)).hexdigest(),
        "blocks": len(spec["blocks"]),
        "sources": len(spec["sources"]),
        "verdict": "STRUCTURE_VALID",
        "source_bytes_verified": False,
        "publication_approved": False,
        "rendered": False,
    }
