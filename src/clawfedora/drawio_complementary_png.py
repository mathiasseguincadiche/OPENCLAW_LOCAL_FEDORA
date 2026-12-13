"""F02d: small, private, individually reviewed PNG candidates from a D02a revision."""
from __future__ import annotations

import base64
import binascii
import io
import re
import struct
import zlib
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from PIL import Image

from clawfedora.drawio_catalog_cache import MAX_SELECTION, _read, _sha
from clawfedora.drawio_catalog_index import (
    MAX_ENTRIES,
    entry_metadata,
    library_values,
    verified_revision,
)

PREFIX = "data:image/png;base64,"
SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_INPUT = 1_000_000
MAX_OUTPUT = 9_000
MAX_REVISION = 8_000_000
MAX_SIDE = 512
MAX_ICON = 64
# Preserve only chunks needed for pixels. No text, profiles, EXIF or animation.
PIXEL_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


def _pixels_only(raw: bytes) -> bytes:
    if not raw.startswith(SIGNATURE):
        raise ValueError("signature PNG complémentaire invalide")
    pos = len(SIGNATURE)
    kept = [SIGNATURE]
    count = 0
    while pos + 12 <= len(raw):
        count += 1
        size, kind = struct.unpack_from(">I4s", raw, pos)
        end = pos + 12 + size
        if count > 2048 or end > len(raw) or not re.fullmatch(rb"[A-Za-z]{4}", kind):
            raise ValueError("structure PNG complémentaire invalide")
        if zlib.crc32(raw[pos + 4:end - 4]) != struct.unpack_from(">I", raw, end - 4)[0]:
            raise ValueError("CRC PNG complémentaire divergent")
        if count == 1:
            if kind != b"IHDR" or size != 13:
                raise ValueError("en-tête PNG complémentaire requis")
            width, height = struct.unpack_from(">II", raw, pos + 8)
            if not 1 <= width <= MAX_SIDE or not 1 <= height <= MAX_SIDE:
                raise ValueError("dimensions PNG complémentaire hors budget")
        elif kind == b"IHDR" or kind in {b"acTL", b"fcTL", b"fdAT"}:
            raise ValueError("PNG animé ou ambigu interdit")
        if kind in PIXEL_CHUNKS:
            kept.append(raw[pos:end])
        elif not kind[0] & 32:
            raise ValueError("chunk PNG critique inconnu")
        pos = end
        if kind == b"IEND":
            if size or pos != len(raw):
                raise ValueError("fin PNG complémentaire ambiguë")
            return b"".join(kept)
    raise ValueError("fin PNG complémentaire absente")


def normalize_png(data: Any) -> tuple[bytes, dict[str, Any]]:
    """Accept an exact PNG data URI; return only freshly encoded, bounded pixels."""
    if not isinstance(data, str) or not data.startswith(PREFIX):
        raise ValueError("seul un PNG embarqué est admissible")
    encoded = data[len(PREFIX):]
    if not encoded or len(encoded) > 4 * ((MAX_INPUT + 2) // 3):
        raise ValueError("PNG complémentaire hors budget")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_INPUT or base64.b64encode(raw).decode("ascii") != encoded:
            raise ValueError("base64 PNG complémentaire non canonique")
        pixels = _pixels_only(raw)
        with Image.open(io.BytesIO(pixels)) as image:
            if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
                raise ValueError("PNG complémentaire non statique")
            image.verify()
        with Image.open(io.BytesIO(pixels)) as image:
            original = image.size
            icon = image.convert("RGBA")
            icon.thumbnail((MAX_ICON, MAX_ICON), Image.Resampling.LANCZOS)
            clean = Image.new("RGBA", icon.size)
            clean.paste(icon)
            output = io.BytesIO()
            clean.save(output, format="PNG", optimize=True)
    except (OSError, SyntaxError, binascii.Error, Image.DecompressionBombError) as exc:
        raise ValueError("PNG complémentaire illisible") from exc
    result = output.getvalue()
    if not 0 < len(result) <= MAX_OUTPUT:
        raise ValueError("icône PNG normalisée hors budget")
    return result, {
        "source_png_sha256": _sha(raw), "normalized_png_sha256": _sha(result),
        "original_dimensions": list(original), "icon_dimensions": list(clean.size),
        "normalized_bytes": len(result),
    }


def prepare_png(runtime: Path, config: Path, row: dict[str, Any]) -> dict[str, Any]:
    """Find the exact cached entry by stable ID; never accept an agent path or style."""
    revision = row.get("revision")
    if row.get("origin") != "complementary" or not isinstance(revision, str) or not re.fullmatch(
        r"[a-f0-9]{64}", revision
    ):
        raise ValueError("révision complémentaire invalide")
    root = runtime / "runtime/drawio-catalog" / revision
    inventory = _read(config / "catalog-inventory.json", MAX_SELECTION)
    checked, contents = verified_revision(inventory, root, max_bytes=MAX_REVISION)
    found: list[dict[str, Any]] = []
    examined = 0
    for library in checked["libraries"]:
        path = library["path"]
        try:
            values = library_values(contents[path])
        except (ParseError, DefusedXmlException, RecursionError) as exc:
            raise ValueError("enveloppe complémentaire refusée") from exc
        examined += len(values)
        if examined > MAX_ENTRIES:
            raise ValueError("budget des entrées dépassé")
        for position, item in enumerate(values):
            metadata = entry_metadata(item, checked["commit"], path, position)
            if metadata is None or metadata["id"] != row.get("id"):
                continue
            if (metadata["title"] != row.get("title")
                    or PurePosixPath(path).stem.strip() != row.get("family")
                    or metadata["payload_kind"] != "data"):
                raise ValueError("métadonnées PNG complémentaires divergentes")
            png, evidence = normalize_png(item["data"])
            encoded = base64.b64encode(png).decode("ascii")
            # Draw.io cell styles omit the ';base64' separator in data image URIs.
            found.append({
                "adapter": "COMPLEMENTARY_PNG_NORMALIZED",
                "source_path": path, "source_sha256": _sha(contents[path]),
                "source_revision": revision, "entry_position": position, **evidence,
                "style": (
                    "shape=label", f"image=data:image/png,{encoded}", "imageWidth=40",
                    "imageHeight=40", "imageAlign=left", "imageVerticalAlign=middle",
                    "spacingLeft=48", "align=left",
                ),
            })
    if len(found) != 1:
        raise ValueError("entrée PNG complémentaire absente ou ambiguë")
    return found[0]
