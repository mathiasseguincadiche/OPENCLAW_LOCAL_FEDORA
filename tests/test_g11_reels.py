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


def test_revue_des_annotations() -> None:
    """Chaque document obligatoire est justifié ; chaque correction garde sa trace."""
    initial = json.loads(g11_reels.REFERENCE.read_text(encoding="utf-8"))["cas"]
    revue = json.loads(g11_reels.REVUE.read_text(encoding="utf-8"))
    assert "non indépendant" in revue["annotateur"]
    assert set(revue["cas"]) == set(initial)
    anciennes = set()
    for cas, fiche in revue["cas"].items():
        assert set(fiche.get("obligatoires", {})) == set(initial[cas]["obligatoires"])
        assert fiche.get("obligatoires") or fiche["aucune"]
        for page, motif in fiche.get("obligatoires", {}).items():
            assert motif["consequence"] and "passage" in motif
            if motif["nature"] == "PREEXISTANTE":
                anciennes.add((cas, page))
    assert anciennes == {(c["cas"], c["document"]) for c in revue["corrections"]}
