from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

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
