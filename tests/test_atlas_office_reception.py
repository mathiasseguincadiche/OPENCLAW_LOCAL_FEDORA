from __future__ import annotations

import os
from pathlib import Path

import pytest

from clawfedora import atlas_office_reception as office
from clawfedora.document_bundle import build_workbook_bundle

ROOT = Path(__file__).resolve().parents[1]


def test_unavailable_binary_is_not_success(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(office.shutil, "which", lambda _name: None)
    assert office.run_office(ROOT)["office_native"] == "UNAVAILABLE"
    with pytest.raises(SystemExit) as exc:
        office.main(["--root", str(ROOT), "--require-office"])
    assert exc.value.code == 2
    assert "LibreOffice requis" in capsys.readouterr().err


def test_recalculation_probe_zeros_only_formula_caches(tmp_path: Path) -> None:
    src = ROOT / "docs" / "editorial-demo" / "atlas-workbook.json"
    build_workbook_bundle(src, tmp_path, "atlas", apply=True)
    original, probe = tmp_path / "atlas.xlsx", tmp_path / "probe.xlsx"
    original_bytes = original.read_bytes()
    office._erase_cache(original, probe)
    assert office._formula_cache(original) == office._EXPECTED
    assert office._formula_cache(probe) == {
        "B9": ("SUM(B5:B7)", "0"), "B10": ("AVERAGE(B5:B7)", "0"),
    }
    assert original.read_bytes() == original_bytes
    with pytest.raises(FileExistsError):
        office._erase_cache(original, probe)
    with pytest.raises(ValueError, match="initiales inattendues"):
        office._erase_cache(probe, tmp_path / "probe2.xlsx")


@pytest.mark.skipif(
    os.environ.get("CLAWFEDORA_RUN_ATLAS_OFFICE") != "1", reason="LibreOffice natif opt-in",
)
def test_atlas_native_rehearsal() -> None:
    report = office.run_office(ROOT, render_pdf=True)
    assert report["office_native"] == "PASS"
    assert report["renders"]["pptx"]["pages"] == 3
    assert report["calc"]["formulas_recomputed"] == 2
    assert report["human_review"] == "NOT_RUN"
    assert report["target_workstation"] == "NOT_TESTED"
    for ext in ("docx", "odt", "pptx"):
        render = report["renders"][ext]["pdf_render"]
        if Path("/usr/bin/pdftoppm").is_file():
            assert render["state"] == "RENDERED"
            assert render["visual_quality"] == "NOT_EVALUATED"
            assert len(render["page_signals"]) == report["renders"][ext]["pages"]
        else:
            assert render["state"] == "UNAVAILABLE"
