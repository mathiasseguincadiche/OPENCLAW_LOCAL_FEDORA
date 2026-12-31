"""Un dossier que ClawFedora ne pourrait plus relire est refusé avant d'être écrit."""
from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_change_dossier_capacity import (
    COUPON,
    FOND,
    NEUTRE,
    PAGE,
    SUJET,
    Suivi,
    depart,
    ecartes,
    ligne,
    modifies,
)

from clawfedora import change_dossier as cd
from clawfedora import change_publications
from clawfedora.project_common import serialize_json, write_json

REFUS = "trop volumineux pour être relu : rien n'a été écrit"


def fichiers(suivi: Suivi) -> dict[str, bytes]:
    """Sans la carte documentaire, que l'aide `analyse` des essais écrit elle-même."""
    return {p.name: p.read_bytes() for p in (suivi.projet / "context").rglob("*.json")
            if p.name != cd.MAP.name}


def limite(monkeypatch: pytest.MonkeyPatch, octets: int) -> None:
    """Pour l'essai seulement."""
    monkeypatch.setattr(cd, "MAX_FILE_BYTES", octets)


def poids(dossier: dict[str, Any]) -> int:
    muet = copy.deepcopy(dossier)
    muet["coverage"]["limitations"] = []
    return len(serialize_json(muet))


def test_la_vraie_limite_de_seize_megaoctets(tmp_path: Path) -> None:
    """Aucune limite changée ici : 200 pages au plus, 1 000 motifs au plus, et pourtant trop gros."""
    pages = [f"docs/{'page' * 20}{i:03}.md" for i in range(100)]
    cartes = [{"id": f"r{i}", "kind": "review", "when": ["app/solid*.py"],
               "review": pages[i:i + 20], "strict": True} for i in range(0, 100, 20)]
    changes = modifies(490)
    suivi = Suivi(tmp_path / "p", FOND | dict.fromkeys(changes, "x = 1\n") | dict.fromkeys(
        pages, "# Guide\n\nTexte.\n"), cartes)
    avant = fichiers(suivi)
    with pytest.raises(cd.ChangeError, match=REFUS):
        suivi.passe(changes)
    assert fichiers(suivi) == avant
    assert cd.list_dossiers(suivi.projet) == []


@pytest.mark.parametrize("suite", [False, True], ids=["nouveau", "existant"])
def test_un_rapprochement_ne_fait_jamais_franchir_la_limite(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suite: bool) -> None:
    """À l'octet près : ce qui passe sans rapprochement passe avec, le reste est refusé."""
    def joue(nom: str, extra: str) -> tuple[Suivi, dict[str, str]]:
        suivi = depart(tmp_path / nom, 5, 3)
        if suite:
            suivi.passe(modifies(5))
            dossier = suivi.dossier()
            cd.decide(suivi.projet, dossier["id"], ligne(dossier)["id"], "VERIFIE", "Page relue")
            return suivi, {"app/zone.py": extra}
        return suivi, modifies(5) | {"app/zone.py": extra}

    temoin, change = joue("temoin", NEUTRE)
    temoin.passe(change)
    plein, change = joue("plein", COUPON)
    plein.passe(change)
    juste, large = poids(temoin.dossier()), poids(plein.dossier())
    assert juste < large - 200

    for octets, gardes in ((juste, 0), (large - 1, 0), (large, 1)):
        suivi, change = joue(f"a{octets}", COUPON)
        with monkeypatch.context() as serre:
            limite(serre, octets)
            resultat = suivi.passe(change)
            dossier = suivi.dossier()
        item = ligne(dossier)
        assert [r["code"] for r in item["reasons"]].count(SUJET) == gardes
        assert len(item["reasons"]) == 15 + gardes
        assert ecartes(dossier) == ([] if gardes else [
            "1 motif(s) au sujet proche non ajouté(s) : dossier trop volumineux"])
        assert resultat["coverage"] == dossier["coverage"]
        assert len(dossier["analyses"]) == 1 + suite
        if not gardes:
            attendu = ligne(temoin.dossier())
            assert item["reasons"] == attendu["reasons"]
            assert item["invalidations"] == attendu["invalidations"] == []
            assert (item["decision"] or {}).get("state") == ("VERIFIE" if suite else None)
        assert cd.validate_dossier(json.loads(suivi.octets())) == dossier

    for nom, extra in (("n", NEUTRE), ("c", COUPON)):
        suivi, change = joue(nom, extra)
        avant = fichiers(suivi)
        with monkeypatch.context() as serre:
            limite(serre, juste - 1)
            with pytest.raises(cd.ChangeError, match=REFUS):
                suivi.passe(change)
        assert fichiers(suivi) == avant


def _enregistre(projet: Path, dossier: dict[str, Any]) -> None:
    dossier["title"] += " bis"
    cd.save_dossier(projet, dossier)


ECRITURES: dict[str, Callable[[Path, dict[str, Any]], object]] = {
    "decider": lambda p, d: cd.decide(p, d["id"], ligne(d)["id"], "VERIFIE", "Relu"),
    "niveau": lambda p, d: cd.set_level(p, d["id"], "structurant", "Plus large"),
    "enregistrer": _enregistre,
    "publication": lambda p, d: change_publications._save(p, d | {"title": d["title"] + " bis"}),
}


@pytest.mark.parametrize("nom", ECRITURES)
def test_un_dossier_plein_refuse_mais_se_ferme(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nom: str) -> None:
    suivi = depart(tmp_path / "p", 5, 3)
    suivi.passe(modifies(5))
    dossier = suivi.dossier()
    avant = fichiers(suivi)
    limite(monkeypatch, poids(dossier))
    with pytest.raises(cd.ChangeError, match=REFUS):
        ECRITURES[nom](suivi.projet, copy.deepcopy(dossier))
    assert fichiers(suivi) == avant
    # Le projet n'est jamais bloqué par un dossier plein : l'abandon s'écrit sans indentation.
    cd.abandon_dossier(suivi.projet, dossier["id"], "Écart trop large")
    assert len(suivi.octets()) <= cd.MAX_FILE_BYTES
    relu = cd.load_dossier(suivi.projet, dossier["id"])
    assert relu["closed"]["state"] == "ABANDONNE"
    assert {**relu, "closed": None, "history": relu["history"][:-1]} == dossier


def test_un_dossier_plein_et_decide_se_clot(tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    suivi = depart(tmp_path / "p", 5, 3)
    suivi.passe(modifies(5))
    dossier = suivi.dossier()
    cd.decide(suivi.projet, dossier["id"], ligne(dossier)["id"], "VERIFIE", "Relu")
    limite(monkeypatch, poids(suivi.dossier()))
    cd.close_dossier(suivi.projet, dossier["id"], "Terminé")
    assert suivi.dossier()["closed"]["state"] == "CLOS"
    assert len(suivi.octets()) <= cd.MAX_FILE_BYTES


def test_un_dossier_existant_presque_plein_reste_utilisable(tmp_path: Path) -> None:
    """Vraie limite : 15,7 Mo, puis à 200 octets du bord. Rien de ce qui marchait n'est refusé."""
    for nom, cible in (("a", 15_700_000), ("b", cd.MAX_FILE_BYTES - 200)):
        suivi = depart(tmp_path / nom, 5, 3)
        suivi.passe(modifies(5))
        dossier = suivi.dossier()
        dossier["title"] += "x" * (cible - len(serialize_json(dossier)))
        write_json(cd.dossier_path(suivi.projet, dossier["id"]), dossier, mode=0o600)
        assert len(suivi.octets()) == cible
        if nom == "a":
            change_publications._save(suivi.projet, suivi.dossier())
            suivi.passe({"autre.txt": "note\n"})
            cd.decide(suivi.projet, dossier["id"], ligne(dossier)["id"], "VERIFIE", "Relu")
            cd.close_dossier(suivi.projet, dossier["id"], "Terminé")
            assert suivi.dossier()["closed"]["state"] == "CLOS"
        else:
            cd.abandon_dossier(suivi.projet, dossier["id"], "Trop large")
            assert suivi.dossier()["closed"]["state"] == "ABANDONNE"
        # Un dossier ordinaire suivant s'ouvre normalement, avec son indentation.
        suivi.passe({"app/solid000.py": "x = 9\n"})
        (nouveau,) = cd.list_dossiers(suivi.projet, include_closed=False)
        assert b'\n  "id"' in cd.dossier_path(suivi.projet, nouveau["id"]).read_bytes()


def test_export_et_import_trop_gros(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    suivi = depart(tmp_path / "p", 5, 3)
    suivi.passe(modifies(5))
    sortie = tmp_path / "export.json"
    monkeypatch.setattr(cd, "_repositories", lambda p: {"example/ops": (p, "")})
    with monkeypatch.context() as serre:
        serre.setattr(cd, "MAX_FILE_BYTES", 3000)
        with pytest.raises(cd.ChangeError, match=REFUS):
            cd.export_project(suivi.projet, sortie)
    assert not sortie.exists()
    cd.export_project(suivi.projet, sortie)
    ailleurs = Suivi(tmp_path / "q", FOND, [])
    avant = fichiers(ailleurs)
    with monkeypatch.context() as serre:
        limite(serre, poids(suivi.dossier()) - 200)
        with pytest.raises(cd.ChangeError, match=REFUS):
            cd.import_project(ailleurs.projet, sortie)
    assert fichiers(ailleurs) == avant
    assert cd.import_project(ailleurs.projet, sortie)["dossiers"] == 1
    assert ligne(ailleurs.dossier())["target"] == PAGE
