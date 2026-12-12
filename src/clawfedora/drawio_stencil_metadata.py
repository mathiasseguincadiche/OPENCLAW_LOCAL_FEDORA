"""Read names from the pinned five-stream stencil codec without creating drawing nodes."""
from __future__ import annotations

import base64
import re
import struct
import zlib
from typing import Any

from clawfedora.drawio_catalog_cache import _sha
from clawfedora.drawio_catalog_index import _title

ASSIGNMENT = re.compile(rb"^f\['([A-Za-z0-9_./-]+\.xml)'\] = '([A-Za-z0-9+/=]+)';$", re.M)
MAX_EXPANDED = 24_000_000
MAX_TOTAL = 96_000_000
MAX_NODES = 1_000_000


def decode_metadata(raw: bytes, *, raw_names: bool = False) -> list[tuple[str, str]]:
    """Consume opcode and string streams; count numeric varints without using geometry."""
    if len(raw) < 20:
        raise ValueError("en-tête stencil tronqué")
    sizes = struct.unpack_from(">5I", raw)
    if sum(sizes) != len(raw) - 20:
        raise ValueError("longueurs stencil divergentes")
    offset = 20
    streams = []
    for size in sizes:
        streams.append(raw[offset:offset + size])
        offset += size
    ops = streams[0]
    strings = streams[4].decode("utf-8").split("\0")
    numeric = 0
    for stream in streams[1:4]:
        width = 0
        for byte in stream:
            width += 1
            if width > 10:
                raise ValueError("varint stencil trop long")
            if byte < 128:
                numeric += 1
                width = 0
        if width:
            raise ValueError("varint stencil tronqué")
    cursor = string_index = nodes = used_numeric = roots = 0
    names: list[str] = []
    attributes: list[str] = []
    parents: list[tuple[str, str]] = []
    result: list[tuple[str, str]] = []

    def next_string() -> str:
        nonlocal string_index
        if string_index >= len(strings):
            raise ValueError("chaîne stencil absente")
        value = strings[string_index]
        string_index += 1
        return value

    def next_byte() -> int:
        nonlocal cursor
        if cursor >= len(ops):
            raise ValueError("opcode stencil tronqué")
        value = ops[cursor]
        cursor += 1
        return value

    while cursor < len(ops):
        op = next_byte()
        if op == 255:
            if not parents:
                raise ValueError("fermeture stencil inattendue")
            parents.pop()
            continue
        nodes += 1
        if nodes > MAX_NODES or len(parents) > 64:
            raise ValueError("budget structure stencil dépassé")
        code = op >> 1
        if code == len(names):
            names.append(next_string())
        if code >= len(names):
            raise ValueError("nom de nœud stencil absent")
        node = names[code]
        label = ""
        for _ in range(next_byte()):
            attr = next_byte()
            if attr == len(attributes):
                attributes.append(next_string())
            if attr >= len(attributes):
                raise ValueError("nom d'attribut stencil absent")
            flag = next_byte()
            if flag == 0:
                value = next_string()
                if attributes[attr] == "name":
                    label = value
            elif flag == 1:
                used_numeric += 1
            else:
                raise ValueError("attribut stencil inconnu")
        if not parents:
            roots += 1
            if roots != 1 or node not in {"shapes", "stencils"}:
                raise ValueError("racine stencil inconnue")
        if node == "shape" and parents and parents[-1][0] == "shapes":
            family = _title(parents[-1][1])
            title = _title(label)
            if family is not None and title is not None:
                result.append((parents[-1][1], label) if raw_names else (family, title))
        if not op & 1:
            parents.append((node, label))
    if parents or roots != 1 or used_numeric != numeric:
        raise ValueError("structure stencil incomplète")
    if any(strings[string_index:]):
        raise ValueError("chaînes stencil non consommées")
    return result


def stencil_entries(bundle: bytes, commit: str, *, raw_names: bool = False) -> dict[str, Any]:
    """Only literal assignments; never evaluate the decoder or load any stencil."""
    entries: list[dict[str, Any]] = []
    collections: set[str] = set()
    total = 0
    for match in ASSIGNMENT.finditer(bundle):
        collection = match[1].decode("ascii")
        if collection in collections or ".." in collection.split("/") or len(collections) >= 512:
            raise ValueError("collection stencil invalide")
        collections.add(collection)
        decoder = zlib.decompressobj(-15)
        raw = decoder.decompress(base64.b64decode(match[2], validate=True), MAX_EXPANDED + 1)
        total += len(raw)
        if (
            len(raw) > MAX_EXPANDED or total > MAX_TOTAL or not decoder.eof
            or decoder.unused_data or decoder.unconsumed_tail
        ):
            raise ValueError("budget ou flux stencil invalide")
        for position, (family, title) in enumerate(decode_metadata(raw, raw_names=raw_names)):
            entries.append({
                "id": _sha(f"{commit}\0stencil\0{collection}\0{position}".encode()),
                "title": title, "family": family, "collection": collection,
                "position": position, "activation": "NOT_AUTHORIZED", "rights": "NOT_REVIEWED",
            })
            if len(entries) > 100_000:
                raise ValueError("trop de noms stencil")
    markers = len(re.findall(rb"^f\[", bundle, re.M))
    if not collections or markers != len(collections):
        raise ValueError("affectations stencil non reconnues")
    return {"entries": entries, "collection_count": len(collections), "expanded_bytes": total}
