"""Mesure sur de vrais commits : tirage fixe, petit projet et valeurs publiées."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/validation"))

import g11_reels  # noqa: E402


def test_petit_projet(capsys: pytest.CaptureFixture[str]) -> None:
    assert g11_reels.main(["PET"]) == 0
    mesure = json.loads(capsys.readouterr().out)["petits"]
    assert mesure["bilan"]["rappel"] == "9 / 12 (75.0%)"
    assert mesure["bilan"]["precision"] == "9 / 12 (75.0%)"
    assert not any(c["NOW"] for c in mesure["cas"][12:]), "un changement sans effet"


@pytest.mark.parametrize("args", [["PET", "--partie", "reglage"], ["CLF", "."]])
def test_options_refusees(args: list[str]) -> None:
    with pytest.raises(SystemExit):
        g11_reels.main(args)


def test_annotations_completes() -> None:
    jeu = json.loads(g11_reels.REFERENCE.read_text(encoding="utf-8"))
    assert len(jeu["cas"]) == 16
    assert "non indépendant" in json.dumps(jeu, ensure_ascii=False)
    for cas in jeu["cas"].values():
        assert not set(cas["obligatoires"]) & set(cas["possibles"])
