from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from clawfedora import document_reception as reception

ROOT = Path(__file__).resolve().parents[1]


def test_real_atlas_artifacts_checked_without_claiming_native() -> None:
    report = reception.run_atlas(ROOT)
    assert report == reception.run_atlas(ROOT)
    assert report["structural_checks"] == "PASS"
    assert report["pdf_pages"] == 1
    assert report["pptx_slides"] == 3
    assert report["xlsx_cached_formulas_verified"] == 2
    assert len(report["artifacts_sha256"]) == 8
    assert report["pdf_render"]["state"] == "NOT_REQUESTED"
    assert report["office_native"] == report["human_review"] == report["vision_model_review"] == (
        "NOT_RUN"
    )


def test_local_png_render_if_poppler_present() -> None:
    if not Path("/usr/bin/pdftoppm").is_file():
        pytest.skip("Poppler facultatif non installé")
    report = reception.run_atlas(ROOT, render_pdf=True)
    assert report["pdf_render"]["state"] == "RENDERED"
    assert len(report["pdf_render"]["images_sha256"]) == report["pdf_pages"]
    assert report["pdf_render"]["visual_quality"] == "NOT_EVALUATED"
    assert set(report["pdf_render"]["page_signals"]) == set(report["pdf_render"]["images_sha256"])
    assert report["human_review"] == "NOT_RUN"


def test_requested_render_reports_absent_tool(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(reception, "_PDFTOPPM", tmp_path / "not-installed")
    report = reception.run_atlas(ROOT, render_pdf=True)
    assert report["pdf_render"]["state"] == "UNAVAILABLE"
    assert report["structural_checks"] == "PASS"


def test_modified_bundle_is_not_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    original = reception.build_spec_bundle

    def corrupt(source: Path, dest: Path, name: str, *, apply: bool = False) -> dict[str, Any]:
        result = original(source, dest, name, apply=apply)
        (dest / f"{name}.pdf").write_bytes(b"altered")
        return result

    monkeypatch.setattr(reception, "build_spec_bundle", corrupt)
    with pytest.raises(ValueError, match="empreinte divergente"):
        reception.run_atlas(ROOT)


def test_declared_commit_and_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    commit = "a" * 40
    assert reception.main(["--root", str(ROOT), "--commit", commit]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["declared_commit"] == commit
    with pytest.raises(SystemExit) as err:
        reception.main(["--root", str(ROOT), "--commit", "main"])
    assert err.value.code == 2
    assert "ATLAS_G1_REFUSED" in capsys.readouterr().err


def test_e05_sparse_body_and_edge_ink_are_advisory_and_correctable() -> None:
    with Image.new("RGB", (400, 600), "white") as page:
        draw = ImageDraw.Draw(page)
        # A footer makes the page non-uniform despite an otherwise empty body.
        draw.rectangle((150, 570, 250, 575), fill="black")
        draw.rectangle((0, 100, 4, 500), fill="black")
        initial = reception._page_signals(page)
    assert "BODY_SPARSE" in initial["alerts"]
    assert "EDGE_INK" in initial["alerts"]
    with Image.new("RGB", (400, 600), "white") as corrected:
        draw = ImageDraw.Draw(corrected)
        for y in range(100, 400, 20):
            draw.rectangle((50, y, 350, y + 3), fill="black")
        final = reception._page_signals(corrected)
    assert final["alerts"] == []
    assert final["body_ink_ratio"] > initial["body_ink_ratio"]
    assert final["edge_ink_ratio"] == 0


def test_e05_dense_body_and_tiny_image() -> None:
    with Image.new("RGB", (400, 600), "white") as page:
        ImageDraw.Draw(page).rectangle((25, 80, 375, 520), fill="black")
        assert "BODY_DENSE" in reception._page_signals(page)["alerts"]
    with (
        Image.new("RGB", (10, 10), "white") as tiny,
        pytest.raises(ValueError, match="trop petit"),
    ):
        reception._page_signals(tiny)


def test_pdf_render_refuses_existing_images(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    tool = tmp_path / "fake-pdftoppm"
    tool.touch()
    monkeypatch.setattr(reception, "_PDFTOPPM", tool)
    (tmp_path / "atlas-guide.pdf").touch()
    (tmp_path / "page-1.png").touch()
    with pytest.raises(ValueError, match="déjà utilisé"):
        reception._render_pdf(tmp_path, 1)
