"""Bounded local raster assets, explicitly supplied and hash-checked before embedding."""

from __future__ import annotations

import hashlib
import io
import os
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from clawfedora.document_diagram_media import verify_diagram_pair

MAX_RAW = 2_000_000
MAX_PNG = 2_000_000
MAX_PIXELS = 4_000_000


@dataclass(frozen=True)
class Figure:
    png: bytes
    width: int
    height: int
    caption: str
    alt: str

    def dimensions_cm(self) -> tuple[float, float]:
        scale = min(16 / self.width, 8 / self.height)
        return self.width * scale, self.height * scale


def _read(root: Path, relative: str, extensions: set[str]) -> bytes:
    target = root / relative
    if not root.is_dir() or any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError("média absent ou lié")
    if target.suffix.lower() not in extensions:
        raise ValueError("extension du média non autorisée")
    if not target.is_file() or target.stat().st_size > MAX_RAW:
        raise ValueError("média absent ou hors limites")
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("média non régulier")
        data = handle.read(MAX_RAW + 1)
    if not data or len(data) > MAX_RAW:
        raise ValueError("média hors limites")
    return data


def _png(data: bytes, suffix: str) -> tuple[bytes, int, int]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            expected = "PNG" if suffix == ".png" else "JPEG"
            if (
                image.format != expected or image.width * image.height > MAX_PIXELS
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ValueError("format ou dimensions du média refusés")
            image.load()
            oriented = ImageOps.exif_transpose(image).convert("RGBA")
            clean = Image.new("RGB", oriented.size, "white")
            clean.paste(oriented, mask=oriented.getchannel("A"))
            clean.thumbnail((1600, 1200))
            out = io.BytesIO()
            clean.save(out, format="PNG")
            return out.getvalue(), clean.width, clean.height
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("média raster illisible") from exc


def load_figures(
    spec: dict[str, Any], root: Path | None,
    *, assets: dict[str, bytes] | None = None,
) -> tuple[dict[str, Figure], dict[str, bytes]]:
    blocks = [b for b in spec["blocks"] if b["kind"] == "image"]
    if not blocks:
        return {}, {}
    if (root is None) == (assets is None):
        raise ValueError("répertoire média ou paquet explicitement requis")
    sources = {s["id"]: s for s in spec["sources"]}
    figures: dict[str, Figure] = {}
    originals: dict[str, bytes] = {}
    raw_total = png_total = 0

    def load(ident: str, extensions: set[str]) -> bytes:
        nonlocal raw_total
        source = sources[ident]
        relative = source["path"]
        if Path(relative).suffix.lower() not in extensions:
            raise ValueError("extension du média non autorisée")
        if relative not in originals:
            if assets is not None:
                if relative not in assets or not 0 < len(assets[relative]) <= MAX_RAW:
                    raise ValueError("média absent du paquet autorisé")
                originals[relative] = assets[relative]
            else:
                assert root is not None
                originals[relative] = _read(root, relative, extensions)
            raw_total += len(originals[relative])
            if raw_total > MAX_RAW:
                raise ValueError("budget total des médias source dépassé")
        data = originals[relative]
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("empreinte média divergente")
        return data

    for block in blocks:
        ident = block["asset"]
        relative = sources[ident]["path"]
        data = load(ident, {".png", ".jpg", ".jpeg"})
        if "diagram" in block:
            editable, vector = (block["diagram"][key] for key in ("editable", "vector"))
            if Path(sources[editable]["path"]).with_suffix("") != (
                Path(sources[vector]["path"]).with_suffix("")
            ):
                raise ValueError("diagramme : un nom de base commun est requis")
            verify_diagram_pair(load(editable, {".drawio"}), load(vector, {".svg"}))
        png, width, height = _png(data, Path(relative).suffix.lower())
        png_total += len(png)
        if png_total > MAX_PNG:
            raise ValueError("budget total des médias intégrés dépassé")
        figures[block["id"]] = Figure(png, width, height, block["caption"], block["alt"])
    return figures, originals


def source_archive(originals: dict[str, bytes]) -> bytes:
    """Preserve original relative paths and bytes for repeatable offline exports."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for path, data in sorted(originals.items()):
            entry = zipfile.ZipInfo(path, (2000, 1, 1, 0, 0, 0))
            entry.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(entry, data)
    return out.getvalue()
