"""D05c: test conservative vector intake, not actual Desktop rendering."""
from __future__ import annotations

import io
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import NameObject

from clawfedora.drawio_native_export import _command
from clawfedora.drawio_vector_validation import validate_pdf, validate_svg

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 80">%s</svg>'


def test_svg_subset_and_external_resources() -> None:
    result = validate_svg(SVG % b'<path d="M 0 0 L 10 10"/>')
    assert result["validation"] == "RESTRICTED_SVG_SUBSET_ONLY"
    for payload in (
        b'<script>alert(1)</script>', b'<foreignObject/>',
        b'<svg width="99999999"/>', b'<path style="fill:u/**/rl(x)"/>',
        b'<image href="https://example.invalid/icon.svg"/>',
        b'<path onload="a()"/>', b'<path style="fill:url(https://example.invalid/a)"/>',
        b'<path fill="url(#missing)"/>', b'<style>@import "x";</style>',
        b'<use href="#self" id="self"/>', b'<?xml-stylesheet href="x"?>',
    ):
        with pytest.raises(ValueError):
            validate_svg(SVG % payload)
    with pytest.raises(ValueError):
        validate_svg(b'<!DOCTYPE svg>' + SVG % b"")


def _pdf(pages: int, active: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=100)
    if active:
        writer.root_object[NameObject("/OpenAction")] = NameObject("/Launch")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_metadata_rejects_multiple_pages_and_actions() -> None:
    result = validate_pdf(_pdf(1))
    assert result["pages"] == 1
    assert result["validation"] == "REACHABLE_PDF_METADATA_ONLY"
    for raw in (_pdf(2), _pdf(1, active=True), b"%PDF-1.7\n"):
        with pytest.raises(ValueError):
            validate_pdf(raw)


def test_native_vector_commands_keep_isolation_and_page_selection(tmp_path: Path) -> None:
    for kind in ("svg", "pdf"):
        args = _command("podman", "sha256:" + "a" * 64, "test",
                        tmp_path / "input", tmp_path / "output", 2, kind=kind)
        assert "--network=none" in args and "--read-only" in args
        script = args[-3]
        assert f"/output/view.{kind}" in script
        assert "--no-sandbox" not in script
        assert ("--embed-svg-fonts false" if kind == "svg" else '-g "$1..$1"') in script
    with pytest.raises(ValueError):
        _command("podman", "sha256:" + "a" * 64, "test",
                 tmp_path / "input", tmp_path / "output", 2, kind="html")
