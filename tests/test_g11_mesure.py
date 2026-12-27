"""G11-1 : la mesure elle-même est mesurée, sur des nombres connus d'avance."""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "validation"))

import g11_mesure as mes  # noqa: E402
import g11_reference as ref  # noqa: E402

from clawfedora import document_impact  # noqa: E402

DOCS = {"G11-SYN-901": ["a.md", "b.md", "c.md", "d.md", "e.png"], "G11-SYN-902": ["a.md"]}
SHA = "0" * 64
CHATGPT = "1730c73a0e3b64e3999043c6609a9e390dbedab93d7d2688ef6ab75a9c90bc83"
DONNEES = {"reference_sha256": "1"}


def ligne(chemin: str, categorie: str = "OBLIGATOIRE", nature: str | None = "IMPLICITE",
          analysable: bool = True, **autres: Any) -> dict[str, Any]:
    return {"chemin": chemin, "categorie": categorie, "nature": nature, "analysable": analysable,
            "element": "x", "justification": "parce que", "limite": "", **autres}


def annotation(lignes: list[dict[str, Any]], nom: str = "claude", **tete: Any) -> bytes:
    return json.dumps({
        "schema": 1, "protocole": ref.PROTOCOLE, "annotateur": nom, "paquet_sha256": SHA,
        "cas": [{"id": "G11-SYN-901", "examines": 5, "documents": lignes,
                 "autres": "NON_CONCERNE"},
                {"id": "G11-SYN-902", "examines": 1, "documents": [],
                 "autres": "NON_CONCERNE"}], **tete}).encode()


def construit(ident: str, documents: list[str], absents: dict[str, str] | None = None,
              ) -> dict[str, Any]:
    arbre = {c: b"texte\n" for c in documents if c not in (absents or {})}
    arbre["app.py"] = b"x\n"
    return {"id": ident, "projet": "essai", "titre": "x", "avant": arbre, "apres": dict(arbre),
            "touches": ["app.py"], "documents": sorted(documents), "absents": absents or {}}


def moteur(*proposes: str, non_lus: tuple[str, ...] = (), lire: tuple[str, ...] = ()) -> Any:
    def repondre(racine: Path, changed: list[str]) -> dict[str, Any]:
        for chemin in lire:
            if (racine / chemin).exists():
                (racine / chemin).read_text(encoding="utf-8")
        return {"changes": [{"direct_references": list(proposes), "potential_review": [
            {"path": "fantome.md", "state": "NOT_CHECKED"}]}],
            "documents_not_read": [{"path": c} for c in non_lus]}
    return repondre


def campagne(reponses: dict[str, Any], outil: Any, **options: Any) -> dict[str, Any]:
    jeu = [construit(i, DOCS[i], options.get("absents")) for i in reponses]
    return mes.mesurer(jeu, reponses, options.get("donnees", DONNEES), moteur=outil)


# --- Format des annotations ----------------------------------------------------------------


def test_annotation_valide_lue() -> None:
    lu = mes.valider_annotation(annotation([ligne("a.md"), ligne("b.md", "POSSIBLE", None)]),
                                DOCS, SHA)
    assert lu["incomplets"] == [] and set(lu["cas"]["G11-SYN-901"]["documents"]) == {"a.md", "b.md"}


@pytest.mark.parametrize("lignes,raison", [
    ([ligne("absent.md")], "absent de la liste"),
    ([ligne("a.md", "PEUT_ETRE")], "catégorie inconnue"),
    ([ligne("a.md", nature=None)], "nature requise"),
    ([ligne("a.md", "POSSIBLE")], "nature réservée"),
    ([ligne("e.png", "NON_ANALYSABLE", None, True)], "contredit"),
    ([ligne("a.md"), ligne("a.md", "POSSIBLE", None)], "classé deux fois"),
    ([ligne("a.md", justification=" ")], "justification vide"),
    ([ligne("a.md", analysable="oui")], "true ou false"),
    ([{"chemin": "a.md"}], "champs attendus"),
])
def test_annotation_contradictoire_refusee(lignes: list[dict[str, Any]], raison: str) -> None:
    with pytest.raises(ref.DonneesInvalides, match=raison):
        mes.valider_annotation(annotation(lignes), DOCS, SHA)


@pytest.mark.parametrize("tete,raison", [
    ({"paquet_sha256": "f" * 64}, "empreinte"),
    ({"protocole": "0.9"}, "protocole"),
    ({"annotateur": "A_REMPLIR"}, "annotateur"),
    ({"extra": 1}, "tête"),
    ({"cas": [{"id": "G11-SYN-901"}]}, "incomplet"),
    ({"cas": [{"id": "G11-SYN-999", "examines": 0, "documents": [],
               "autres": "NON_EXAMINES"}]}, "inconnu"),
    ({"cas": [{"id": "G11-SYN-902", "examines": 1, "documents": [],
               "autres": "NON_CONCERNE"}] * 2}, "répété"),
    ({"cas": [{"id": "G11-SYN-902", "examines": 0, "documents": [],
               "autres": "NON_CONCERNE"}]}, "pas examinés"),
])
def test_annotation_de_tete_refusee(tete: dict[str, Any], raison: str) -> None:
    with pytest.raises(ref.DonneesInvalides, match=raison):
        mes.valider_annotation(annotation([], **tete), DOCS, SHA)


def test_jeu_vide_et_cle_repetee_refuses() -> None:
    with pytest.raises(ref.DonneesInvalides, match="jeu vide"):
        mes.valider_annotation(annotation([]), {}, SHA)
    with pytest.raises(ref.DonneesInvalides, match="jeu vide"):
        mes.mesurer([], {}, {}, moteur=moteur())
    with pytest.raises(ref.DonneesInvalides, match="répétée"):
        mes.lire_json(b'{"a": 1, "a": 2}')


def test_annotation_incomplete_le_dit_et_ne_se_compare_pas() -> None:
    partielle = mes.valider_annotation(annotation([], cas=[
        {"id": "G11-SYN-901", "examines": 2, "documents": [], "autres": "NON_EXAMINES"}]),
        DOCS, SHA)
    assert partielle["incomplets"] == ["G11-SYN-901", "G11-SYN-902"]
    entiere = mes.valider_annotation(annotation([], "chatgpt"), DOCS, SHA)
    with pytest.raises(ref.DonneesInvalides, match="incomplète"):
        mes.comparer_annotations(partielle, entiere, DOCS)


# --- Comparaison et arbitrage --------------------------------------------------------------


def _deux() -> tuple[dict[str, Any], dict[str, Any]]:
    a = annotation([ligne("a.md"), ligne("b.md", "POSSIBLE", None), ligne("c.md")])
    b = annotation([ligne("a.md"), ligne("b.md"), ligne("c.md", nature="DETERMINISTE")], "chatgpt")
    return (mes.valider_annotation(a, DOCS, SHA), mes.valider_annotation(b, DOCS, SHA))


def test_desaccords_listes_sans_les_trancher() -> None:
    a, b = _deux()
    constat = mes.comparer_annotations(a, b, DOCS)
    assert (constat["documents"], constat["accords"]) == (6, 4)
    assert (constat["documents_cites_par_au_moins_un"], constat["accords_parmi_cites"]) == (3, 1)
    assert constat["matrice"]["effectifs"]["POSSIBLE"]["OBLIGATOIRE"] == 1
    assert constat["matrice"]["effectifs"]["OBLIGATOIRE"]["OBLIGATOIRE"] == 2
    assert constat["par_categorie"]["OBLIGATOIRE"] == {"ensemble": 2, "au_moins_un": 3}
    assert constat["par_origine"] == {"SYN": {
        "accords": 4, "cites": 3, "cites_meme_categorie": 2, "desaccords_categorie": 1,
        "desaccords_nature": 2, "documents": 6}}
    assert constat["examines"] == {"claude": 6, "chatgpt": 6}
    assert [(e["chemin"], e["sur"]) for e in constat["desaccords"]] == [
        ("b.md", ["categorie", "nature"]), ("c.md", ["nature"])]
    assert all(e["decision"] is None for e in constat["desaccords"])
    with pytest.raises(ref.DonneesInvalides, match="différents"):
        mes.comparer_annotations(a, a, DOCS)
    with pytest.raises(ref.DonneesInvalides, match="paquets"):
        mes.comparer_annotations(a, {**b, "paquet_sha256": "f" * 64}, DOCS)


def test_arbitrage_garde_les_originaux() -> None:
    a, b = _deux()
    temoins = copy.deepcopy((a, b))
    constat = mes.comparer_annotations(a, b, DOCS)
    with pytest.raises(ref.DonneesInvalides, match="non tranché"):
        mes.reconcilier(a, b, constat, DOCS)
    b_md, c_md = constat["desaccords"]
    b_md |= {"type": "APPRECIATION", "decide_par": "Mathias",
             "raison": "relecture inutile", "decision": {
        "categorie": "NON_CONCERNE", "nature": None, "analysable": True}}
    c_md |= {"type": "ERREUR_FACTUELLE", "raison": "lien cassé", "decision": {
        "categorie": "OBLIGATOIRE", "nature": "DETERMINISTE", "analysable": True}}
    with pytest.raises(ref.DonneesInvalides, match="Mathias requise"):
        mes.reconcilier(a, b, constat, DOCS)
    c_md["decide_par"] = "Mathias"
    final = mes.reconcilier(a, b, constat, DOCS)
    assert {c: x["nature"] for c, x in final["cas"]["G11-SYN-901"].items()} == {
        "a.md": "IMPLICITE", "c.md": "DETERMINISTE"}
    assert final["annotations"] == {"claude": a["sha256"], "chatgpt": b["sha256"]}
    assert (a, b) == temoins
    with pytest.raises(ref.DonneesInvalides, match="modifiée"):
        mes.reconcilier(a, b, {**constat, "desaccords": [b_md]}, DOCS)
    with pytest.raises(ref.DonneesInvalides, match="autres annotations"):
        mes.reconcilier(a, b, {**constat, "annotations": {}}, DOCS)


REFERENCE = "4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52"


def test_annotations_publiees_intactes_et_arbitrage_fidele() -> None:
    """Les originaux gardent leur empreinte ; l'arbitrage reprend exactement leurs écarts."""
    publie = json.loads((ref.DONNEES / "inventaire.json").read_text())["cas"]
    paquet = json.loads((ref.DONNEES / "paquet.json").read_text())["sha256"]
    lues = []
    for nom, sha in (("claude", (ref.DONNEES / "annotation-claude.sha256").read_text().strip()),
                     ("chatgpt", CHATGPT)):
        brut = (ref.DONNEES / f"annotations/{nom}.json").read_bytes()
        assert ref.empreinte(brut) == sha
        # La liste des documents est contrôlée par l'inventaire ; ici, seuls les cités comptent.
        lues.append(json.loads(brut))
    documents = {c["id"]: sorted({x["chemin"] for lu in lues for b in lu["cas"]
                                  if b["id"] == c["id"] for x in b["documents"]})
                 for c in publie}
    valides = []
    for lu in lues:
        for bloc in lu["cas"]:
            bloc["examines"] = len(documents[bloc["id"]])
        valides.append(mes.valider_annotation(json.dumps(lu).encode(), documents, paquet))
    ecarts = mes.comparer_annotations(valides[0], valides[1], documents)["desaccords"]
    arbitrage = json.loads((ref.DONNEES / "arbitrage.json").read_text())
    assert arbitrage["annotations"]["chatgpt"] == CHATGPT
    champs = ("id", "chemin", "sur", "claude", "chatgpt")
    assert [{c: e[c] for c in champs} for e in arbitrage["desaccords"]] == [
        {c: e[c] for c in champs} for e in ecarts]
    assert len(ecarts) == 154
    # Mathias a suivi chaque recommandation : aucune décision ne s'en écarte sans le dire.
    assert all(e["type"] in mes.DESACCORDS and e["elements"] and e["groupe"]
               and e["decision"] == e["recommandation"] and e["groupe"] in e["raison"]
               for e in arbitrage["desaccords"])
    # Le jeu figé se refait à l'octet près, avec les vraies empreintes des originaux.
    for lu in valides:
        lu["sha256"] = arbitrage["annotations"][lu["annotateur"]]
    brut = (ref.DONNEES / "reference.json").read_bytes()
    assert ref.empreinte(brut) == REFERENCE
    assert ref.en_json(mes.reconcilier(valides[0], valides[1], arbitrage, documents)) == brut


def test_effectifs_du_jeu_reconcilie() -> None:
    cas = json.loads((ref.DONNEES / "reference.json").read_text())["cas"]
    attendus = [x for d in cas.values() for x in d.values() if x["categorie"] == "OBLIGATOIRE"]
    assert len(cas) == 54 and len(attendus) == 138
    assert [sum(x["nature"] == n for x in attendus) for n in mes.NATURES] == [10, 18, 110]
    assert sum(not x["analysable"] for x in attendus) == 9


def test_campagne_publiee_se_recalcule() -> None:
    """Les totaux publiés viennent du détail par cas, sur le jeu figé."""
    campagne_ = json.loads((ref.DONNEES / "campagne-initiale.json").read_text())
    assert campagne_["donnees"]["reference_sha256"] == REFERENCE
    assert campagne_["moteur"]["modifie_localement"] is False
    ids = [r["id"] for r in campagne_["cas"]]
    assert campagne_["totaux"] == mes.totaux(campagne_["cas"], ids)
    assert campagne_["sous_ensembles"] == mes.sous_ensembles(campagne_["cas"], ids)
    parts = campagne_["sous_ensembles"]
    assert [parts[n]["cas_executes"] for n in (
        "SYN", "OPS", "sans G11-OPS-008", "OPS sans G11-OPS-008")] == [39, 15, 53, 14]


def test_campagne_g11_1b_se_recalcule_et_se_rejoue() -> None:
    publiee = json.loads((ref.DONNEES / "campagne-g11-1b.json").read_text())
    initiale = json.loads((ref.DONNEES / "campagne-initiale.json").read_text())
    ids = [r["id"] for r in publiee["cas"]]
    assert publiee["donnees"] == initiale["donnees"]
    assert publiee["moteur"]["modifie_localement"] is False
    assert publiee["totaux"] == mes.totaux(publiee["cas"], ids)
    assert publiee["sous_ensembles"] == mes.sous_ensembles(publiee["cas"], ids)
    assert mes.comparer_campagnes(initiale, publiee)["perdues"] == []
    reponses = json.loads((ref.DONNEES / "reference.json").read_text())["cas"]
    rejouee = mes.mesurer(ref.tous_les_cas(None), reponses, publiee["donnees"])
    natures = [r["par_nature"] for r in rejouee["cas"]]
    for nature in ("DETERMINISTE", "DECLAREE"):
        assert all(n[nature][0] == n[nature][1] for n in natures)
    assert rejouee["totaux"]["couverture"]["ignores_sans_le_dire"] == 0
    assert rejouee["totaux"]["signaux"]["contradictions_a_tort"] == 0
    assert rejouee["totaux"]["charge"]["plafonds_depasses"] == []
    if rejouee["moteur"]["fichiers"] == publiee["moteur"]["fichiers"]:
        volatils = {"duree_ms", "controles_existants"}
        anciens = {r["id"]: r for r in publiee["cas"]}
        for r in rejouee["cas"]:
            assert {k: v for k, v in r.items() if k not in volatils} == {
                k: v for k, v in anciens[r["id"]].items() if k not in volatils}


def test_option_a_ne_sert_qu_a_juger() -> None:
    assert [mes.plafond_annote(d, n) for d, n in (
        (3, 9), (4, 9), (5, 0), (16, 3), (16, 7), (46, 7), (46, 22), (362, 10))] == [
        None, None, 4, 4, 7, 12, 22, 91]
    # Le moteur n'a que le plafond ordinaire : la règle des réponses n'y entre jamais.
    assert document_impact.ordinary_limit(16) == mes.plafond(16) == 4
    publiee = json.loads((ref.DONNEES / "campagne-g11-1b.json").read_text())
    assert {r["id"][4:]: [r["plafond_projet"], r["plafond"]] for r in publiee["cas"]
            if r["plafond_projet"] != r["plafond"]} == {
        "SYN-003": [4, 6], "SYN-004": [4, 7], "SYN-005": [4, 6], "SYN-013": [4, 8],
        "OPS-008": [14, 22]}


def test_conclusion_obligatoire_releguee_est_une_perte() -> None:
    def faire(proposes: list[str], suite: list[str], oubliees: list[str]) -> dict[str, Any]:
        cas = {"id": "G11-SYN-901", "pertinents": proposes, "illisibles_proposes": [],
               "proposes": proposes, "nommes_non_lus": [], "a_consulter": suite,
               "oubliees": oubliees}
        total = {"campagne_complete": True, "pertinence": {"precision": 1},
                 "detection": {"rappel": 1, "par_nature": {"IMPLICITE": {"rappel": 1}}}}
        return {"schema": 1, "protocole": "1", "donnees": {}, "moteur": {}, "cas": [cas],
                "totaux": total}
    avant = faire(["a.md", "b.md", "c.md"], [], [])
    ecart = mes.comparer_campagnes(avant, faire([], ["a.md", "b.md"], ["a.md"]))
    assert [x["chemin"] for x in ecart["perdues"]] == ["a.md", "c.md"]
    assert [x["chemin"] for x in ecart["reculees"]] == ["b.md"] and ecart["regression"]


def test_moteur_ne_perd_rien_depuis_la_campagne() -> None:
    """Projets inventés rejoués : les oublis connus sont permis, une perte ne l'est pas."""
    publiee = json.loads((ref.DONNEES / "campagne-initiale.json").read_text())
    reponses = json.loads((ref.DONNEES / "reference.json").read_text())["cas"]
    rejouee = mes.mesurer(ref.tous_les_cas(None), reponses, publiee["donnees"])
    assert rejouee["totaux"]["cas_executes"] == 39
    ecart = mes.comparer_campagnes(publiee, rejouee)
    assert ecart["perdues"] == []
    # Une seule suggestion facultative est passée en seconde liste, où elle reste affichée.
    assert ecart["reculees"] == [{"id": "G11-SYN-001", "chemin": "docs/architecture.md"}]
    if rejouee["moteur"]["fichier_sha256"] == publiee["moteur"]["fichier_sha256"]:
        anciens = {r["id"]: r for r in publiee["cas"]}
        for r in rejouee["cas"]:
            volatils = {"duree_ms", "controles_existants"}
            assert {k: v for k, v in r.items() if k not in volatils} == {
                k: v for k, v in anciens[r["id"]].items() if k not in volatils}


# --- Calculs -------------------------------------------------------------------------------


def test_rappel_precision_et_totaux_connus() -> None:
    reponses = {"G11-SYN-901": {
        "a.md": ligne("a.md"), "b.md": ligne("b.md", nature="DETERMINISTE"),
        "c.md": ligne("c.md", "POSSIBLE", None),
        "e.png": ligne("e.png", analysable=False)}, "G11-SYN-902": {}}
    bilan = campagne(reponses, moteur("a.md", "c.md", "d.md", "e.png", lire=("a.md", "d.md")))
    un, deux = bilan["cas"]
    # 3 attendues, 1 retrouvée : e.png est proposé mais illisible, donc oublié.
    assert (un["attendues"], un["retrouvees"], un["oubliees"]) == (3, ["a.md"], ["b.md", "e.png"])
    assert un["rappel"] == round(1 / 3, 4) and un["precision"] == round(2 / 3, 4)
    assert un["inutiles"] == ["d.md"] and un["lus"] == ["a.md", "d.md"]
    assert un["inexistants"] == ["fantome.md"]
    assert deux["rappel"] is None and deux["precision"] == 0
    t = bilan["totaux"]
    assert t["detection"]["rappel"] == round(1 / 3, 4)
    assert t["detection"]["par_nature"]["DETERMINISTE"] == {
        "attendues": 1, "retrouvees": 0, "rappel": 0.0}
    assert t["detection"]["par_nature"]["DECLAREE"]["rappel"] is None
    # Second cas : seul a.md existe et il est inutile. e.png, illisible, sort du calcul.
    assert t["pertinence"]["proposes"] == 5 and t["pertinence"]["precision"] == 0.5
    assert t["pertinence"]["illisibles_proposes"] == 1
    assert t["sans_consequence"] == {"cas": 1, "sans_suggestion_inutile": 0}
    assert t["campagne_complete"] is True and t["charge"]["maximum"] == 4


@pytest.mark.parametrize("categorie,nature,analysable,rappel,precision", [
    ("OBLIGATOIRE", "IMPLICITE", True, 1.0, 0.5),
    ("OBLIGATOIRE", "IMPLICITE", False, 0.0, 0.0),
    ("POSSIBLE", None, True, None, 0.5),
    ("POSSIBLE", None, False, None, 0.0),
    ("NON_ANALYSABLE", None, False, None, 0.0),
    ("NON_CONCERNE", None, True, None, 0.0),
    ("NON_CONCERNE", None, False, None, 0.0),
])
def test_illisible_n_ameliore_aucun_score(categorie: str, nature: str | None, analysable: bool,
                                          rappel: float | None, precision: float) -> None:
    """CA-602-01 : a.md varie, b.md est toujours une suggestion inutile."""
    reponses = {"G11-SYN-901": {"a.md": ligne("a.md", categorie, nature, analysable)}}
    bilan = campagne(reponses, moteur("a.md", "b.md"))
    cas, total = bilan["cas"][0], bilan["totaux"]
    assert (cas["rappel"], cas["precision"]) == (rappel, precision)
    assert (total["detection"]["rappel"], total["pertinence"]["precision"]) == (rappel, precision)
    # Chaque proposé est rangé une fois, et la charge de lecture le compte toujours.
    rangs = cas["pertinents"] + cas["inutiles"] + cas["illisibles_proposes"]
    assert sorted(rangs) == cas["proposes"] == ["a.md", "b.md"] and cas["charge"] == 2


def test_illisible_seul_propose_donne_une_precision_sans_objet() -> None:
    reponses = {"G11-SYN-901": {"a.md": ligne("a.md", analysable=False)}}
    bilan = campagne(reponses, moteur("a.md"))
    assert bilan["cas"][0]["precision"] is None and bilan["cas"][0]["rappel"] == 0.0


def test_illisible_signale_puis_tu_est_une_regression() -> None:
    reponses = {"G11-SYN-901": {"a.md": ligne("a.md", analysable=False)}}
    avant = campagne(reponses, moteur("a.md"))
    assert mes.comparer_campagnes(avant, campagne(reponses, moteur()))["regression"] is True
    nomme = campagne(reponses, moteur(non_lus=("a.md",)))
    assert mes.comparer_campagnes(avant, nomme)["regression"] is False


def test_rien_propose_et_rien_attendu() -> None:
    bilan = campagne({"G11-SYN-901": {"a.md": ligne("a.md")}, "G11-SYN-902": {}}, moteur())
    un, deux = bilan["cas"]
    assert (un["rappel"], un["precision"]) == (0.0, None)
    assert (deux["rappel"], deux["precision"]) == (None, None)
    assert bilan["totaux"]["sans_consequence"] == {"cas": 1, "sans_suggestion_inutile": 1}


def test_obligatoire_absent_reste_oublie_meme_nomme() -> None:
    jeu = [construit("G11-SYN-901", DOCS["G11-SYN-901"], {"a.md": "absent de la copie"})]
    reponses = {"G11-SYN-901": {"a.md": ligne("a.md", analysable=False)}}
    bilan = mes.mesurer(jeu, reponses, {}, moteur=moteur(non_lus=("a.md", "e.png")))
    cas = bilan["cas"][0]
    assert cas["rappel"] == 0.0 and cas["oubliees_signalees_non_lues"] == ["a.md"]
    assert cas["non_lus"]["a.md"] == "absent de la copie"
    assert "a.md" not in cas["ignores_sans_le_dire"] and "b.md" in cas["ignores_sans_le_dire"]
    assert bilan["totaux"]["detection"]["oubliees_non_analysables"] == 1


def test_erreur_du_moteur_comptee_en_oubli() -> None:
    def refus(racine: Path, changed: list[str]) -> dict[str, Any]:
        raise ValueError("trop de documents")
    bilan = campagne({"G11-SYN-901": {"a.md": ligne("a.md")}, "G11-SYN-902": {}}, refus)
    assert bilan["cas"][0]["erreur"] == "trop de documents" and bilan["cas"][0]["rappel"] == 0.0
    assert set(bilan["cas"][0]["non_lus"].values()) == {"analyse refusée"}
    assert bilan["totaux"]["cas_en_erreur"] == ["G11-SYN-901", "G11-SYN-902"]
    # Un refus ne vaut jamais « rien d'inutile proposé ».
    assert bilan["totaux"]["sans_consequence"]["sans_suggestion_inutile"] == 0


@pytest.mark.parametrize("documents,attendu", [
    (0, None), (3, None), (4, None), (5, 4), (8, 4), (16, 4), (17, 5), (46, 12), (350, 88),
    (362, 91)])
def test_plafonds(documents: int, attendu: int | None) -> None:
    assert mes.plafond(documents) == attendu


def test_plafond_depasse_signale_sans_couper() -> None:
    documents = [f"d{i}.md" for i in range(8)]
    jeu = [construit("G11-SYN-901", documents)]
    reponses = {"G11-SYN-901": {"d0.md": ligne("d0.md", nature="DECLAREE")}}
    cinq = mes.mesurer(jeu, reponses, {}, moteur=moteur(*documents[:5]))["cas"][0]
    assert (cinq["charge"], cinq["plafond"], cinq["plafond_depasse"]) == (4, 4, False)
    tous = mes.mesurer(jeu, reponses, {}, moteur=moteur(*documents))
    assert tous["cas"][0]["plafond_depasse"] and len(tous["cas"][0]["proposes"]) == 8
    assert tous["totaux"]["charge"]["plafonds_depasses"] == ["G11-SYN-901"]


def test_campagne_incomplete_affichee() -> None:
    jeu = [construit(i, DOCS[i]) for i in DOCS]
    bilan = mes.mesurer(jeu, {"G11-SYN-901": {}}, {}, moteur=moteur())
    assert bilan["totaux"]["campagne_complete"] is False
    assert bilan["totaux"]["cas_manquants"] == ["G11-SYN-902"]


def test_moteur_identifie_meme_si_git_refuse(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Copie sans Git, ou dépôt d'un autre compte comme dans le conteneur Fedora de la CI."""
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "absent"))
    lu = campagne({"G11-SYN-901": {}}, moteur("a.md"))["moteur"]
    assert lu["commit"] is None and lu["modifie_localement"] is None
    assert lu["fichier_sha256"] == ref.empreinte(
        Path(mes.document_impact.__file__).read_bytes())


def test_regression_et_references_differentes() -> None:
    reponses = {"G11-SYN-901": {"a.md": ligne("a.md"), "b.md": ligne("b.md")}, "G11-SYN-902": {}}
    avant, apres = campagne(reponses, moteur("a.md")), campagne(reponses, moteur("b.md"))
    temoin = copy.deepcopy(avant)
    constat = mes.comparer_campagnes(avant, apres)
    # Même rappel des deux côtés, mais une trouvaille a disparu : c'est une régression.
    assert constat["rappel"] == [0.5, 0.5] and constat["regression"] is True
    assert constat["perdues"] == [{"id": "G11-SYN-901", "chemin": "a.md"}]
    assert avant == temoin and constat["complete"]
    assert mes.comparer_campagnes(avant, avant)["regression"] is False
    autre = campagne(reponses, moteur("a.md"), donnees={"reference_sha256": "2"})
    with pytest.raises(ref.DonneesInvalides, match="non comparables"):
        mes.comparer_campagnes(avant, autre)


# --- Vrai moteur et contrôles existants, sur un petit projet à part -------------------------


def _petit(tmp_path: Path, nombre: int = 1, prefixe: str = "SYN") -> Path:
    """FAUX jeu, écrit pour ce test. Il ne ressemble pas au vrai jeu réservé."""
    (tmp_path / "projets").mkdir(parents=True)
    (tmp_path / "projets/faux.yaml").write_text(yaml.safe_dump({
        "historique": {"etat": "absent"}, "fichiers": {
            "outil.sh": "echo 1\n", "LISEZ.md": "[outil](outil.sh)\n", "autre.md": "rien\n"}}))
    (tmp_path / "cas.yaml").write_text(yaml.safe_dump({"schema": 1, "cas": [
        {"id": f"G11-{prefixe}-{i:03d}", "projet": "faux", "titre": "FAUX CAS",
         "supprimer": ["outil.sh"]} for i in range(1, nombre + 1)]}))
    return tmp_path


def test_vrai_moteur_appele_sans_le_modifier(tmp_path: Path) -> None:
    from clawfedora import document_impact

    cas = ref.construire_synthetique(ref.charger_cas(_petit(tmp_path))[0], tmp_path)
    lecture = Path.read_text
    bilan = mes.mesurer([cas], {"G11-SYN-001": {
        "LISEZ.md": ligne("LISEZ.md", nature="DETERMINISTE")}}, {}, controles=True)
    assert Path.read_text is lecture
    resultat = bilan["cas"][0]
    assert resultat["proposes"] == ["LISEZ.md"] and resultat["lus"] == ["LISEZ.md", "autre.md"]
    assert resultat["controles_existants"] == {"liens": ["LISEZ.md"]}
    assert bilan["moteur"]["fichier_sha256"] == hashlib.sha256(
        Path(document_impact.__file__).read_bytes()).hexdigest()
    # Le commit est celui que donne Git, ou « inconnu » si Git refuse ce dépôt.
    git = subprocess.run(["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"],
                         capture_output=True, text=True, check=False)
    assert bilan["moteur"]["commit"] == (git.stdout.strip() if git.returncode == 0 else None)


def _reserve(tmp_path: Path, nombre: int = 8, extra: str | None = None) -> tuple[Path, str]:
    source = _petit(tmp_path / "source", nombre, "RES")
    reponse = {"schema": 1, "protocole": ref.PROTOCOLE, "annotateur": "FAUX",
               "paquet_sha256": mes.JEU_RESERVE, "cas": [
                   {"id": f"G11-RES-{i:03d}", "examines": 2, "autres": "NON_CONCERNE",
                    "documents": [ligne("LISEZ.md", nature="DETERMINISTE")]}
                   for i in range(1, nombre + 1)]}
    archive = tmp_path / "FAUX-JEU-RESERVE.zip"
    with zipfile.ZipFile(archive, "w") as sortie:
        for nom in ("cas.yaml", "projets/faux.yaml"):
            sortie.write(source / nom, nom)
        sortie.writestr("annotation.json", json.dumps(reponse))
        if extra:
            sortie.writestr(extra, "x")
    return archive, hashlib.sha256(archive.read_bytes()).hexdigest()


def test_faux_jeu_reserve_lu_et_mesure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    archive, sha = _reserve(tmp_path)
    assert mes.main(["reserve", str(archive), "--sha256", sha]) == 0
    bilan = json.loads(capsys.readouterr().out)
    assert bilan["genre"] == "jeu réservé"
    assert bilan["totaux"]["detection"]["rappel"] == 1.0
    assert bilan["donnees"] == {"jeu_reserve_sha256": sha}


def test_jeu_reserve_mauvais_refuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for i, (nombre, extra, raison) in enumerate((
            (7, None, "huit cas"), (8, "../dehors.yaml", "invalide"),
            (8, "programme.py", "attendu"))):
        archive, sha = _reserve(tmp_path / str(i), nombre, extra)
        with pytest.raises(ref.DonneesInvalides, match=raison):
            mes.lire_reserve(archive, sha)

    def interdit(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("archive ouverte avant la vérification")
    monkeypatch.setattr(mes.zipfile, "ZipFile", interdit)
    with pytest.raises(ref.DonneesInvalides, match="non ouverte"):
        mes.lire_reserve(archive, "f" * 64)


def test_refus_en_ligne_de_commande(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    absent = tmp_path / "absent.json"
    assert mes.main(["comparer-campagnes", str(absent), str(absent)]) == 2
    assert json.loads(capsys.readouterr().out)["etat"] == "REFUSE"
