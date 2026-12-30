"""CA-611-12 : un rapprochement par sujet ne coûte jamais une conséquence établie au dossier.

Chaque essai suit le parcours réel : analyse, dossier validé, écrit, puis relu sur le disque.
Projets inventés, sans rapport avec un jeu de référence.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from test_change_analysis import analyse, only_dossier, project, state

from clawfedora import change_dossier as cd
from clawfedora import document_impact

SUJET = document_impact.SUBJECT
PAGE = "docs/a.md"
COUPON = "def apply(coupon):\n    return coupon\n"
NEUTRE = "def apply(value):\n    return value\n"
FOND = {PAGE: "# Tarifs\n\nRéduction, coupon et promotion.\n",
        "docs/b.md": "# Rideau\n\nLe rideau est rouge.\n",
        "docs/c.md": "# Salle\n\nCent sièges.\n"}
REFUS = "motifs de conséquence invalides"


def sources(nombre: int) -> list[str]:
    return [f"app/solid{i:03}.py" for i in range(nombre)]


def regles(nombre: int) -> list[dict[str, Any]]:
    return [{"id": f"r{i}", "kind": "review", "when": ["app/solid*.py"], "review": [PAGE],
             "strict": True} for i in range(nombre)]


class Suivi:
    """Un projet et ses versions successives."""

    def __init__(self, racine: Path, fichiers: dict[str, str], cartes: list[dict[str, Any]]) -> None:
        racine.mkdir()
        self.racine, self.cartes, self.rang = racine, cartes, 0
        self.projet = project(racine)
        self.fichiers = fichiers
        self.etat = state(racine, "v0", fichiers)

    def passe(self, changes: dict[str, str]) -> dict[str, Any]:
        self.rang += 1
        fichiers = self.fichiers | changes
        apres = state(self.racine, f"v{self.rang}", fichiers)
        resultat = analyse(self.projet, self.racine, f"n{self.rang}", self.etat, apres, self.cartes)
        self.dernier = self.etat, apres
        self.fichiers, self.etat = fichiers, apres
        return resultat

    def rejoue(self) -> dict[str, Any]:
        return analyse(self.projet, self.racine, f"n{self.rang}", *self.dernier, self.cartes)

    def dossier(self) -> dict[str, Any]:
        return only_dossier(self.projet)

    def octets(self) -> bytes:
        (fichier,) = (self.projet / cd.CHANGES).glob("*.json")
        return fichier.read_bytes()


def depart(racine: Path, fichiers: int, cartes: int) -> Suivi:
    return Suivi(racine, FOND | {s: "x = 1\n" for s in sources(fichiers)}, regles(cartes))


def modifies(fichiers: int) -> dict[str, str]:
    return {s: "x = 2\n" for s in sources(fichiers)}


def ligne(dossier: dict[str, Any], page: str = PAGE) -> dict[str, Any]:
    (trouvee,) = [item for item in dossier["items"] if item["target"] == page]
    return trouvee


def etablis(item: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in item["reasons"] if r["code"] != SUJET]


def range_(item: dict[str, Any]) -> dict[str, Any]:
    """Toute nouvelle analyse trie les motifs, avec ou sans rapprochement."""
    return item | {"reasons": sorted(item["reasons"], key=cd._reason_identity)}


def ecartes(dossier: dict[str, Any]) -> list[str]:
    return [x for x in dossier["coverage"]["limitations"] if "sujet proche" in x]


# 999 = 27 x 37, 1 000 = 25 x 40 ou 250 x 4, 1 001 = 91 x 11.
@pytest.mark.parametrize(("fichiers", "cartes", "sujet", "garde"), [
    (27, 37, False, 0), (27, 37, True, 1), (25, 40, False, 0), (25, 40, True, 0),
    (250, 4, False, 0), (250, 4, True, 0)])
def test_les_motifs_etablis_passent_avant_le_rapprochement(
        tmp_path: Path, fichiers: int, cartes: int, sujet: bool, garde: int) -> None:
    suivi = depart(tmp_path / "p", fichiers, cartes)
    resultat = suivi.passe(modifies(fichiers) | {"app/zone.py": COUPON if sujet else NEUTRE})
    assert resultat["status"] == "ANALYSED" and resultat["items"] == 1
    dossier = suivi.dossier()
    item = ligne(dossier)
    # Les motifs attendus, un par un, et pas seulement leur nombre.
    assert sorted((r["code"], r["kind"], r["rule"], r["source"], r["strict"])
                  for r in etablis(item)) == sorted(
        ("REVIEW_RULE", "DECLARED", f"r{i}", s, True)
        for i in range(cartes) for s in sources(fichiers))
    assert len(item["reasons"]) == fichiers * cartes + garde
    assert item["reasons"][0]["code"] == "REVIEW_RULE"
    # Un rapprochement écarté n'est nulle part présenté comme enregistré, et il est annoncé.
    assert ("app/zone.py" in item["observed_context"]["sources"]) is bool(garde)
    assert dossier["coverage"] == resultat["coverage"]
    assert ecartes(dossier) == (
        [f"1 motif(s) au sujet proche non ajouté(s) à `{PAGE}` : limite de 1000 motifs atteinte"]
        if sujet and not garde else [])
    # Le fichier écrit est valide et se relit à l'identique.
    assert cd.validate_dossier(json.loads(suivi.octets())) == dossier
    assert suivi.rejoue()["status"] == "DUPLICATE"


@pytest.mark.parametrize("extra", [NEUTRE, COUPON])
def test_trop_de_motifs_etablis_restent_refuses(tmp_path: Path, extra: str) -> None:
    suivi = depart(tmp_path / "p", 91, 11)
    with pytest.raises(cd.SchemaError, match=REFUS):
        suivi.passe(modifies(91) | {"app/zone.py": extra})
    assert cd.list_dossiers(suivi.projet) == []


def test_une_partie_seulement_des_rapprochements(tmp_path: Path) -> None:
    """998 motifs établis, trois rapprochements : les deux premiers entrent, toujours les mêmes."""
    gardes = []
    for essai in ("un", "deux"):
        cartes = [*regles(39), {**regles(1)[0], "id": "r39", "when": [
            "app/solid00*.py", "app/solid01*.py", *sources(23)[20:]]}]
        suivi = Suivi(tmp_path / essai, FOND | {s: "x = 1\n" for s in sources(25)}, cartes)
        suivi.passe(modifies(25) | {f"app/zone{i}.py": COUPON for i in range(3)})
        dossier = suivi.dossier()
        assert len(etablis(ligne(dossier))) == 998 and len(ligne(dossier)["reasons"]) == 1000
        gardes.append([r["source"] for r in ligne(dossier)["reasons"] if r["code"] == SUJET])
        assert ecartes(dossier)[0].startswith("1 motif(s)")
    assert gardes == [["app/zone0.py", "app/zone1.py"]] * 2


def test_une_ligne_deja_pleine_et_decidee_ne_bouge_pas(tmp_path: Path) -> None:
    suivi = depart(tmp_path / "p", 25, 40)
    suivi.passe(modifies(25))
    dossier = suivi.dossier()
    cd.decide(suivi.projet, dossier["id"], ligne(dossier)["id"], "VERIFIE", "Page relue")
    avant = suivi.dossier()
    assert suivi.passe({"app/zone.py": COUPON})["status"] == "ANALYSED"
    dossier = suivi.dossier()
    assert range_(ligne(dossier)) == range_(ligne(avant))  # motifs, décision, contexte et preuves
    assert cd.effective_state(ligne(dossier)) == "VERIFIE"
    assert dossier["history"][:len(avant["history"])] == avant["history"]
    assert len(ecartes(dossier)) == 1
    fige = suivi.octets()
    assert suivi.rejoue()["status"] == "DUPLICATE" and suivi.octets() == fige
    # L'annonce vaut pour la dernière analyse : elle disparaît quand rien n'est plus écarté.
    suivi.passe({"app/zone.py": COUPON, "autre.txt": "note\n"})
    assert ligne(suivi.dossier()) == ligne(dossier) and not ecartes(suivi.dossier())


def test_un_rapprochement_deja_enregistre_n_est_ni_double_ni_perdu(tmp_path: Path) -> None:
    suivi = depart(tmp_path / "p", 27, 37)
    suivi.passe(modifies(27) | {"app/zone.py": COUPON})
    avant = {cd._reason_identity(r) for r in ligne(suivi.dossier())["reasons"]}
    assert len(avant) == 1000
    # Le même rapprochement revient, avec un second pour lequel il n'y a plus de place.
    suivi.passe({"app/zone.py": COUPON + "\n\ndef again(coupon):\n    return coupon\n",
                 "app/zone2.py": COUPON})
    dossier = suivi.dossier()
    assert {cd._reason_identity(r) for r in ligne(dossier)["reasons"]} == avant
    assert ecartes(dossier)[0].startswith("1 motif(s)")


def test_l_historique_plein_n_est_jamais_purge(tmp_path: Path) -> None:
    """Un nouveau motif établi ne chasse pas un motif enregistré : refus dit, rien n'est touché."""
    suivi = depart(tmp_path / "p", 27, 37)
    suivi.passe(modifies(27) | {"app/zone.py": COUPON})
    fige = suivi.octets()
    with pytest.raises(cd.SchemaError, match=REFUS + " : plus de 1000"):
        suivi.passe({"app/solid900.py": "x = 1\n"})
    assert suivi.octets() == fige


def test_une_ligne_reportee_d_un_dossier_clos(tmp_path: Path) -> None:
    suivi = depart(tmp_path / "p", 25, 40)
    suivi.cartes = [carte | {"strict": False} for carte in suivi.cartes]
    suivi.passe(modifies(25))
    ancien = suivi.dossier()
    cd.decide(suivi.projet, ancien["id"], ligne(ancien)["id"], "DIFFERENCE_VOULUE", "Voulu")
    cd.close_dossier(suivi.projet, ancien["id"], "Relu")
    clos = suivi.octets()
    suivi.passe({"app/zone.py": COUPON})
    (nouveau,) = cd.list_dossiers(suivi.projet, include_closed=False)
    item = ligne(nouveau)
    assert item["carried_from"] == {"dossier": ancien["id"], "item": ligne(ancien)["id"]}
    assert item["decision"] == ligne(cd.load_dossier(suivi.projet, ancien["id"]))["decision"]
    assert len(etablis(item)) == len(item["reasons"]) == 1000 and len(ecartes(nouveau)) == 1
    assert cd.dossier_path(suivi.projet, ancien["id"]).read_bytes() == clos


@pytest.mark.parametrize("nombre", [199, 200, 201])
@pytest.mark.parametrize("extra", [NEUTRE, COUPON])
def test_capacite_globale_du_dossier(tmp_path: Path, nombre: int, extra: str) -> None:
    pages = [f"docs/p{i:03}.md" for i in range(nombre)]
    cartes = [{"id": f"r{i}", "kind": "review", "when": ["app/first.py"],
               "review": pages[i:i + 20], "strict": True} for i in range(0, nombre, 20)]
    suivi = Suivi(tmp_path / "p", FOND | {"app/first.py": "x = 1\n"} | {
        p: "# Guide\n\nTexte.\n" for p in pages}, cartes)
    changes = {"app/first.py": "x = 2\n", "app/zone.py": extra}
    if nombre > 200:
        with pytest.raises(cd.ChangeError, match="plus de 200 conséquences"):
            suivi.passe(changes)
        return
    suivi.passe(changes)
    dossier = suivi.dossier()
    trouvees = {item["target"] for item in dossier["items"]}
    assert trouvees - {PAGE} == set(pages)
    assert (PAGE in trouvees) is (extra == COUPON and nombre == 199)
    assert len(ecartes(dossier)) == (extra == COUPON and nombre == 200)


SUJETS = {"coupon": "réduction", "refund": "remboursement", "invoice": "facture",
          "backup": "sauvegarde", "currency": "devise"}


def hasard(graine: int) -> tuple[dict[str, str], list[dict[str, Any]], list[dict[str, str]]]:
    """Un petit projet, ses règles et deux changements successifs."""
    tire = random.Random(graine)
    pages = [f"docs/p{i}.md" for i in range(tire.choice((3, 5, 8)))]
    fichiers = {p: f"# Page {i}\n\n{tire.choice(['Rideau.', *SUJETS.values()])}\n\n"
                   f"{tire.choice(['', 'Voir `app/s0.py`.', 'Voir `app/s1.py`.'])}\n"
                for i, p in enumerate(pages)} | {f"app/s{i}.py": "x = 0\n" for i in range(4)}
    cartes = [{"id": f"r{i}", "kind": "review", "when": ["app/s*.py"], "strict": True,
               "review": tire.sample(pages, tire.randint(1, 3))} for i in range(tire.randint(0, 3))]
    changes = [{f"app/s{i}.py": f"x = {tour}\n" for i in tire.sample(range(4), tire.randint(1, 3))}
               | {f"app/z{tour}{s}.py": f"def {s}(value):\n    return value\n"
                  for s in tire.sample(sorted(SUJETS), tire.randint(1, 3))} for tour in (1, 2)]
    return fichiers, cartes, changes


@pytest.mark.parametrize("graine", range(12))
def test_avec_et_sans_rapprochement_a_toutes_les_limites(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, graine: int) -> None:
    """Limites réduites pour l'essai seulement : le témoin est la même analyse sans rapprochement."""
    fichiers, cartes, changes = hasard(graine)
    for motifs, lignes in ((1, 200), (2, 200), (3, 200), (5, 200), (8, 200), (1000, 1),
                           (1000, 2), (1000, 4), (3, 3)):
        monkeypatch.setattr(cd, "MAX_REASONS", motifs)
        monkeypatch.setattr(cd, "MAX_ITEMS", lignes)
        nom = f"{motifs}-{lignes}"
        avec = Suivi(tmp_path / f"avec{nom}", fichiers, cartes)
        temoin = Suivi(tmp_path / f"sans{nom}", fichiers, cartes)
        for change in changes:
            with monkeypatch.context() as coupe:
                coupe.setattr(document_impact._Analysis, "same_notions", lambda *a: None)
                try:
                    temoin.passe(change)
                    attendu = cd.list_dossiers(temoin.projet)
                except cd.ChangeError:
                    attendu = None
            anciens = cd.list_dossiers(avec.projet)
            deja = any(r["code"] == SUJET for d in anciens for i in d["items"]
                       for r in i["reasons"])
            if attendu is None:  # un refus légitime le reste
                with pytest.raises(cd.ChangeError):
                    avec.passe(change)
                break
            try:
                avec.passe(change)
            except cd.ChangeError:
                assert deja  # seul un historique déjà plein, jamais purgé, peut encore refuser
                assert cd.list_dossiers(avec.projet) == anciens
                break
            obtenu = {i["target"]: i for d in cd.list_dossiers(avec.projet) for i in d["items"]}
            for item in (i for d in attendu for i in d["items"]):
                assert sorted(map(cd._reason_identity, item["reasons"])) == sorted(
                    map(cd._reason_identity, etablis(obtenu[item["target"]])))
            assert all(len(i["reasons"]) <= motifs for i in obtenu.values())
            assert len(obtenu) <= lignes
