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
    assert mesure["bilan"]["rappel"] == "11 / 12 (91.7%)"
    assert mesure["bilan"]["precision"] == "11 / 15 (73.3%)"
    assert not any(c["NOW"] for c in mesure["cas"][12:]), "un changement sans effet"


@pytest.mark.parametrize(("partie", "rappel", "precision"), [
    ("reglage", "29 / 34 (85.3%)", "30 / 36 (83.3%)"),
    ("controle", "19 / 32 (59.4%)", "21 / 29 (72.4%)")])
def test_projets_varies(partie: str, rappel: str, precision: str,
                        capsys: pytest.CaptureFixture[str]) -> None:
    """Ces chiffres sont ceux du développeur ; le jeu réservé seul les juge."""
    assert g11_reels.main(["VAR", "--partie", partie]) == 0
    bilan = json.loads(capsys.readouterr().out)[partie]["bilan"]
    assert (bilan["rappel"], bilan["precision"]) == (rappel, precision)
    assert bilan["lecture_maximum"] <= 3


def test_projets_varies_figes() -> None:
    """Cas et annotations figés avant tout réglage : ils ne suivent pas les résultats."""
    fiches = dict(reversed(x.split("  ")) for x in (
        g11_reels.VARIES / "empreintes.sha256").read_text(encoding="utf-8").splitlines())
    vus = {f.relative_to(g11_reels.VARIES).as_posix(): g11_reels.ref.empreinte(f.read_bytes())
           for f in g11_reels.VARIES.glob("*/*.yaml")}
    assert vus == fiches and len(vus) == 10


@pytest.mark.parametrize("args", [["PET", "--partie", "reglage"], ["CLF", "."],
                                  ["VAR", "--partie", "annotes"]])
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
