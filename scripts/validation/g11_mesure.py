#!/usr/bin/env python3
"""G11-1 : valider et comparer les annotations, mesurer le moteur réel, comparer deux campagnes.

Outil de qualification hors production. Le moteur est importé tel quel et jamais modifié.
"""
from __future__ import annotations

import argparse
import copy
import datetime
import io
import json
import platform
import resource
import sys
import tempfile
import time
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

import g11_provenance
import g11_reference as ref
from g11_reference import DonneesInvalides, empreinte, en_json

from clawfedora import (
    document_impact,
    document_signals,
    document_states,
    github_document_coherence,
    github_document_links,
)

CATEGORIES = ("OBLIGATOIRE", "POSSIBLE", "NON_CONCERNE", "NON_ANALYSABLE")
NATURES = ("DETERMINISTE", "DECLAREE", "IMPLICITE")
AUTRES = ("NON_CONCERNE", "NON_EXAMINES")
CHAMPS = {"chemin", "categorie", "nature", "analysable", "element", "justification", "limite"}
JEU_RESERVE = "JEU_RESERVE"
DESACCORDS = ("ERREUR_FACTUELLE", "ERREUR_DE_CHEMIN", "REGLE_MAL_INTERPRETEE", "PERIMETRE",
              "APPRECIATION", "AMBIGUITE_DU_PROTOCOLE", "DECISION_METIER")
PROPRIETAIRE = "Mathias"
CAS_LOURD = "G11-OPS-008"  # 22 des conséquences implicites à lui seul
MOYENNE_MAX = 10
RESERVE_MAX = 50_000_000
NEUTRE = {"categorie": "NON_CONCERNE", "nature": None, "analysable": True}
Moteur = Callable[..., dict[str, Any]]


# --- Annotations ---------------------------------------------------------------------------


def lire_json(brut: bytes) -> dict[str, Any]:
    def unique(paires: list[tuple[str, Any]]) -> dict[str, Any]:
        cles = [cle for cle, _ in paires]
        if len(cles) != len(set(cles)):
            raise DonneesInvalides("clé JSON répétée")
        return dict(paires)
    valeur = json.loads(brut, object_pairs_hook=unique)
    if not isinstance(valeur, dict):
        raise DonneesInvalides("objet JSON attendu")
    return valeur


def _document(ident: str, ligne: Any, connus: set[str]) -> dict[str, Any]:
    if not isinstance(ligne, dict) or set(ligne) != CHAMPS:
        raise DonneesInvalides(f"{ident} : champs attendus {sorted(CHAMPS)}")
    ou = f"{ident}, {ligne['chemin']}"
    if ligne["chemin"] not in connus:
        raise DonneesInvalides(f"{ou} : document absent de la liste à classer")
    if ligne["categorie"] not in CATEGORIES:
        raise DonneesInvalides(f"{ou} : catégorie inconnue {ligne['categorie']!r}")
    if not isinstance(ligne["analysable"], bool):
        raise DonneesInvalides(f"{ou} : analysable vaut true ou false")
    if ligne["categorie"] == "OBLIGATOIRE":
        if ligne["nature"] not in NATURES:
            raise DonneesInvalides(f"{ou} : nature requise pour OBLIGATOIRE")
    elif ligne["nature"] is not None:
        raise DonneesInvalides(f"{ou} : nature réservée à OBLIGATOIRE")
    if ligne["categorie"] == "NON_ANALYSABLE" and ligne["analysable"]:
        raise DonneesInvalides(f"{ou} : NON_ANALYSABLE contredit analysable")
    if any(not isinstance(ligne[c], str) for c in ("element", "justification", "limite")):
        raise DonneesInvalides(f"{ou} : textes attendus")
    if not ligne["justification"].strip():
        raise DonneesInvalides(f"{ou} : justification vide")
    return dict(ligne)


def valider_annotation(brut: bytes, documents: dict[str, list[str]],
                       paquet_sha256: str) -> dict[str, Any]:
    """Annotation contrôlée. Elle peut être incomplète, mais alors elle le dit."""
    if not documents:
        raise DonneesInvalides("jeu vide")
    source = lire_json(brut)
    if set(source) != {"schema", "protocole", "annotateur", "paquet_sha256", "cas"}:
        raise DonneesInvalides("champs de tête incomplets ou inconnus")
    if source["schema"] != 1 or source["protocole"] != ref.PROTOCOLE:
        raise DonneesInvalides("schéma ou protocole différent")
    if source["paquet_sha256"] != paquet_sha256:
        raise DonneesInvalides("empreinte du paquet différente")
    if source["annotateur"] in ("", "A_REMPLIR") or not isinstance(source["annotateur"], str):
        raise DonneesInvalides("annotateur à remplir")
    if not isinstance(source["cas"], list):
        raise DonneesInvalides("liste de cas attendue")
    cas: dict[str, dict[str, Any]] = {}
    for bloc in source["cas"]:
        if not isinstance(bloc, dict) or set(bloc) != {"id", "examines", "documents", "autres"}:
            raise DonneesInvalides("cas incomplet : id, examines, documents, autres")
        ident = bloc["id"]
        if ident not in documents:
            raise DonneesInvalides(f"cas inconnu : {ident}")
        if ident in cas:
            raise DonneesInvalides(f"cas répété : {ident}")
        if bloc["autres"] not in AUTRES or not isinstance(bloc["documents"], list):
            raise DonneesInvalides(f"{ident} : autres ou documents invalide")
        total = len(documents[ident])
        if type(bloc["examines"]) is not int or not 0 <= bloc["examines"] <= total:
            raise DonneesInvalides(f"{ident} : examines hors de 0 à {total}")
        if bloc["autres"] == "NON_CONCERNE" and bloc["examines"] != total:
            raise DonneesInvalides(f"{ident} : tous les documents ne sont pas examinés")
        lignes = [_document(ident, x, set(documents[ident])) for x in bloc["documents"]]
        chemins = [x["chemin"] for x in lignes]
        if len(chemins) != len(set(chemins)):
            raise DonneesInvalides(f"{ident} : document classé deux fois")
        cas[ident] = {"documents": {x["chemin"]: x for x in lignes},
                      "examines": bloc["examines"], "complet": bloc["autres"] == "NON_CONCERNE"}
    incomplets = sorted(i for i in documents if i not in cas or not cas[i]["complet"])
    return {"annotateur": source["annotateur"], "sha256": empreinte(brut),
            "paquet_sha256": paquet_sha256, "cas": cas, "incomplets": incomplets}


def _jugement(annotation: dict[str, Any], ident: str, chemin: str) -> dict[str, Any]:
    return dict(annotation["cas"][ident]["documents"].get(chemin, NEUTRE))


def comparer_annotations(a: dict[str, Any], b: dict[str, Any],
                         documents: dict[str, list[str]]) -> dict[str, Any]:
    """Accords et désaccords. Rien n'est tranché ici."""
    if a["paquet_sha256"] != b["paquet_sha256"]:
        raise DonneesInvalides("annotations de paquets différents")
    if a["annotateur"] == b["annotateur"]:
        raise DonneesInvalides("deux annotateurs différents requis")
    if a["incomplets"] or b["incomplets"]:
        raise DonneesInvalides("annotation incomplète : "
                               + ", ".join(a["incomplets"] + b["incomplets"]))
    ecarts, identiques, utiles = [], 0, 0
    origines: dict[str, Counter[str]] = {}
    matrice = {x: dict.fromkeys(CATEGORIES, 0) for x in CATEGORIES}
    for ident, chemins in documents.items():
        for chemin in chemins:
            x, y = _jugement(a, ident, chemin), _jugement(b, ident, chemin)
            sur = [c for c in ("categorie", "nature", "analysable") if x[c] != y[c]]
            utiles += {x["categorie"], y["categorie"]} != {"NON_CONCERNE"}
            identiques += not sur
            matrice[x["categorie"]][y["categorie"]] += 1
            compte = origines.setdefault(ident.split("-")[1], Counter())
            compte["documents"] += 1
            compte["accords"] += not sur
            compte["cites"] += {x["categorie"], y["categorie"]} != {"NON_CONCERNE"}
            compte["cites_meme_categorie"] += (
                x["categorie"] == y["categorie"] != "NON_CONCERNE")
            for champ in sur:
                compte[f"desaccords_{champ}"] += 1
            if sur:
                ecarts.append({"id": ident, "chemin": chemin, "sur": sur, a["annotateur"]: x,
                               b["annotateur"]: y, "type": None, "decision": None,
                               "decide_par": "", "raison": ""})
    total = sum(map(len, documents.values()))
    return {"schema": 1, "protocole": ref.PROTOCOLE, "paquet_sha256": a["paquet_sha256"],
            "annotations": {a["annotateur"]: a["sha256"], b["annotateur"]: b["sha256"]},
            "documents": total, "accords": identiques,
            # Presque tout est « non concerné » : ce second total évite un accord flatteur.
            "documents_cites_par_au_moins_un": utiles,
            "accords_parmi_cites": utiles - len(
                [e for e in ecarts if {e[a["annotateur"]]["categorie"],
                                       e[b["annotateur"]]["categorie"]} != {"NON_CONCERNE"}]),
            "matrice": {"lignes": a["annotateur"], "colonnes": b["annotateur"], "effectifs": matrice},
            # Par classe : cités ensemble, sur tous ceux que l'un ou l'autre a cités.
            "par_categorie": {c: {"ensemble": matrice[c][c], "au_moins_un": (
                sum(matrice[c].values()) + sum(m[c] for m in matrice.values()) - matrice[c][c])}
                for c in CATEGORIES},
            "par_origine": {o: dict(sorted(n.items())) for o, n in sorted(origines.items())},
            "examines": {x["annotateur"]: sum(c["examines"] for c in x["cas"].values())
                         for x in (a, b)},
            "desaccords": ecarts}


def reconcilier(a: dict[str, Any], b: dict[str, Any], arbitrage: dict[str, Any],
                documents: dict[str, list[str]]) -> dict[str, Any]:
    """Jeu final : accords, plus décisions écrites. Un écart non tranché bloque."""
    constat = comparer_annotations(a, b, documents)
    if arbitrage.get("annotations") != constat["annotations"]:
        raise DonneesInvalides("arbitrage fait sur d'autres annotations")
    attendus = {(e["id"], e["chemin"]) for e in constat["desaccords"]}
    lignes = arbitrage.get("desaccords", [])
    recus = {(e["id"], e["chemin"]): e for e in lignes}
    if len(recus) != len(lignes) or set(recus) != attendus:
        raise DonneesInvalides("liste de désaccords modifiée")
    # L'ancienne forme reste intacte : les deux annotations ne sont jamais réécrites.
    cas = {i: dict(copy.deepcopy(bloc["documents"])) for i, bloc in a["cas"].items()}
    for (ident, chemin), ecart in recus.items():
        decision = ecart["decision"]
        if decision is None or ecart["type"] not in DESACCORDS:
            raise DonneesInvalides(f"{ident}, {chemin} : désaccord non tranché")
        if ecart["decide_par"] != PROPRIETAIRE:
            raise DonneesInvalides(f"{ident}, {chemin} : décision de {PROPRIETAIRE} requise")
        if not str(ecart["raison"]).strip():
            raise DonneesInvalides(f"{ident}, {chemin} : raison requise")
        cas[ident].pop(chemin, None)
        ligne = _document(ident, {"chemin": chemin, "element": "", "limite": "",
                                  "justification": ecart["raison"], **decision},
                          set(documents[ident]))
        if ligne["categorie"] != "NON_CONCERNE":
            cas[ident][chemin] = ligne
    return {"schema": 1, "protocole": ref.PROTOCOLE, "paquet_sha256": a["paquet_sha256"],
            "annotations": constat["annotations"], "arbitrages": len(recus),
            "cas": {i: dict(sorted(d.items())) for i, d in sorted(cas.items())}}


# --- Mesure du moteur réel -----------------------------------------------------------------


ETATS = {"complet": "COMPLETE", "partiel": "PARTIAL", "absent": "ABSENT"}


def entrees(cas: dict[str, Any], avant: Path) -> dict[str, Any]:
    """Ce qu'un vrai projet fournit : état précédent, règles, passé, trous de la copie.

    Aucune réponse attendue, aucun identifiant de cas : le moteur ne sait pas qu'il est mesuré.
    """
    passe = cas.get("passe") or {"state": ETATS[cas["historique"]["etat"]],
                                 "commits": cas["historique"].get("commits", [])}
    return {"before": avant, "history": passe, "missing": dict(cas["absents"]),
            "rules": [{"id": r["id"], "kind": "review", "when": r["quand"],
                       "review": r["relire"]} for r in cas["regles"]]}


@contextmanager
def _lectures(racine: Path) -> Iterator[set[str]]:
    """Note les fichiers que le moteur ouvre vraiment, sans rien changer à son résultat."""
    origine, ouvrir, lus = Path.read_text, Path.open, set()

    def ouverture(self: Path, *args: Any, **kwargs: Any) -> Any:
        flux = ouvrir(self, *args, **kwargs)
        if self.is_relative_to(racine):
            lus.add(self.relative_to(racine).as_posix())
        return flux

    def espion(self: Path, *args: Any, **kwargs: Any) -> str:
        texte = origine(self, *args, **kwargs)
        if self.is_relative_to(racine):
            lus.add(self.relative_to(racine).as_posix())
        return texte
    Path.read_text = espion  # type: ignore[method-assign,assignment]
    Path.open = ouverture  # type: ignore[method-assign,assignment]
    try:
        yield lus
    finally:
        Path.read_text = origine  # type: ignore[method-assign]
        Path.open = ouvrir  # type: ignore[method-assign]


def _interroger(cas: dict[str, Any], moteur: Moteur) -> dict[str, Any]:
    connus = set(cas["documents"])
    with tempfile.TemporaryDirectory() as dossier, tempfile.TemporaryDirectory() as ancien:
        racine = Path(dossier).resolve()
        ref.ecrire_arbre(cas["apres"], racine)
        fournies: dict[str, Any] = {}
        if moteur is document_impact.inspect:
            ref.ecrire_arbre(cas["avant"], Path(ancien))
            fournies = entrees(cas, Path(ancien))
        with _lectures(racine) as lus:
            debut = time.perf_counter()
            rapport, erreur = None, None
            try:
                rapport = moteur(racine, cas["touches"], **fournies)
            except (OSError, ValueError) as raison:
                erreur = str(raison)
            duree = time.perf_counter() - debut
    proposes, fantomes, nommes = set(), set(), set()
    detail: dict[str, Any] = {}
    if rapport is not None and "impacts" in rapport:
        # Depuis G11-1B : une ligne par document. « LATER » reste visible, mais ne compte pas
        # comme proposé : ni dans le rappel, ni dans la précision, ni dans la charge.
        for ligne in rapport["impacts"]:
            if ligne["queue"] == "NOW":
                (proposes if ligne["document_state"] not in ("NOT_AVAILABLE", "NOT_FOUND")
                 else fantomes).add(ligne["path"])
        nommes = {x["path"] for x in rapport["documents_not_read"]}
        declares = {x["path"] for x in rapport["coverage"]["documents"]
                    if x["state"] in ("READ", "PARTIALLY_READ", "NO_VISIBLE_TEXT")}
        if not declares <= lus:
            raise DonneesInvalides(f"lus sans avoir été ouverts : {sorted(declares - lus)}")
        # Un fichier ouvert pour son empreinte n'est pas lu : il faut les deux constats.
        lus &= declares
        detail = {
            "a_consulter": sorted({x["path"] for x in rapport["impacts"]
                                   if x["queue"] == "LATER"} & connus),
            "contradictions_affirmees": sorted({x["path"] for x in rapport["impacts"]
                                                if x["proven"]} & connus),
            "motifs_du_moteur": {x["path"]: sorted({e["code"] for e in x["evidence"]})
                                 for x in rapport["impacts"] if x["path"] in connus},
            "etats_non_lus": {x["path"]: x["state"] for x in rapport["documents_not_read"]
                              if x["path"] in connus},
            "deplacements": [{k: m[k] for k in ("from", "to", "certainty")}
                             for m in rapport["moves"]]}
    elif rapport is not None:
        for ligne in rapport["changes"]:
            proposes |= set(ligne["direct_references"])
            for item in ligne["potential_review"]:
                (proposes if item["state"] == "FOUND" else fantomes).add(item["path"])
        # Champ absent aujourd'hui : un futur moteur y nomme ce qu'il n'a pas lu.
        nommes = {x["path"] for x in rapport.get("documents_not_read", [])}
    return {"erreur": erreur, "duree_ms": round(duree * 1000, 3), "lus": sorted(lus & connus),
            "proposes": sorted(proposes & connus), "hors_liste": sorted(proposes - connus),
            "inexistants": sorted(fantomes - connus),
            "nommes_non_lus": sorted(nommes & connus), **detail}


def _motif(chemin: str, cas: dict[str, Any], erreur: str | None,
           declares: dict[str, str] | None = None) -> str:
    if declares and chemin in declares:
        return declares[chemin]
    if chemin in cas["absents"]:
        return "absent de la copie"
    if erreur is not None:
        return "analyse refusée"
    if not chemin.endswith(".md"):
        return "format non lu"
    if len(cas["apres"][chemin]) > document_impact.MAX_DOC_BYTES:
        return "trop gros"
    return "autre limite"


def ratio(haut: int, bas: int) -> float | None:
    """None veut dire « sans objet » : jamais 0, jamais 100 %."""
    return None if bas == 0 else round(haut / bas, 4)


def plafond(documents: int) -> int | None:
    return None if documents <= 4 else max(4, (documents + 3) // 4)


def plafond_annote(documents: int, implicites_lisibles: int) -> int | None:
    """Option A, validée par Mathias : ne pas punir un moteur qui aurait tout juste.

    Le second nombre vient des réponses : cette règle ne sert qu'à juger, jamais au moteur.
    """
    ordinaire = plafond(documents)
    return None if ordinaire is None else max(ordinaire, implicites_lisibles)


def evaluer(cas: dict[str, Any], reponses: dict[str, Any],
            observation: dict[str, Any]) -> dict[str, Any]:
    """Un cas, en nombres entiers et en listes. Les ratios viennent après."""
    proposes = set(observation["proposes"])
    classes = {c: reponses.get(c, NEUTRE) for c in cas["documents"]}
    attendus = {c: x for c, x in classes.items() if x["categorie"] == "OBLIGATOIRE"}
    # Un obligatoire illisible reste oublié, même nommé : il ne peut pas améliorer le score.
    trouves = {c for c, x in attendus.items() if x["analysable"] and c in proposes}
    par = Counter(classes[c]["categorie"] for c in proposes)
    # CA-602-01 : illisible, une suggestion juste ne compte ni pour ni contre la précision.
    # Une suggestion inutile reste inutile, même vers un fichier illisible.
    inutiles = sorted(c for c in proposes if classes[c]["categorie"] == "NON_CONCERNE")
    illisibles = sorted(c for c in proposes
                        if c not in inutiles and not classes[c]["analysable"])
    pertinents = sorted(proposes - set(inutiles) - set(illisibles))
    non_lus = {c: _motif(c, cas, observation["erreur"], observation.get("etats_non_lus"))
               for c in cas["documents"] if c not in observation["lus"]}
    signales = proposes | set(observation["nommes_non_lus"]) | set(
        observation.get("a_consulter", ()))
    muets = sorted(c for c in non_lus if c not in signales and observation["erreur"] is None)
    markdown = sum(c.endswith(".md") for c in (*cas["apres"], *cas["absents"]))
    limite = plafond_annote(markdown, sum(
        x["nature"] == "IMPLICITE" and x["analysable"] for x in attendus.values()))
    # Contradictions et règles déclarées sont hors plafond ; tout le reste compte.
    charge = [c for c in proposes if classes[c]["nature"] not in ("DETERMINISTE", "DECLAREE")]
    return {
        "id": cas["id"], "projet": cas["projet"], "execute": True, **observation,
        "disponibles": len(cas["documents"]) - len(cas["absents"]),
        "indisponibles": sorted(cas["absents"]), "documents_markdown": markdown,
        "attendues": len(attendus), "retrouvees": sorted(trouves),
        "oubliees": sorted(set(attendus) - trouves),
        "oubliees_non_analysables": sorted(c for c in attendus if not attendus[c]["analysable"]),
        "oubliees_signalees_non_lues": sorted(
            c for c in set(attendus) - trouves if c in observation["nommes_non_lus"]),
        "par_nature": {n: [sum(x["nature"] == n for x in attendus.values()),
                           sum(attendus[c]["nature"] == n for c in trouves)] for n in NATURES},
        "proposes_par_classe": {c: par[c] for c in CATEGORIES},
        "pertinents": pertinents, "inutiles": inutiles, "illisibles_proposes": illisibles,
        "non_lus": non_lus, "ignores_sans_le_dire": muets,
        "non_analysables": sorted(c for c, x in classes.items() if not x["analysable"]),
        "par_type": {t: [n, sum(PurePosixPath(c).suffix == t for c in observation["lus"])]
                     for t, n in sorted(Counter(
                         PurePosixPath(c).suffix for c in cas["documents"]).items())},
        "plafond_projet": plafond(markdown), "plafond": limite, "charge": len(charge),
        "plafond_depasse": limite is not None and len(charge) > limite,
        "rappel": ratio(len(trouves), len(attendus)),
        "precision": ratio(len(pertinents), len(pertinents) + len(inutiles)),
        **({} if "contradictions_affirmees" not in observation else {
            "contradictions_a_tort": sorted(
                c for c in observation["contradictions_affirmees"]
                if classes[c]["nature"] != "DETERMINISTE"),
            "deterministes_prouvees": sorted(
                c for c in observation["contradictions_affirmees"]
                if classes[c]["nature"] == "DETERMINISTE"),
            "a_consulter_par_classe": {c: sum(
                classes[x]["categorie"] == c for x in observation["a_consulter"])
                for c in CATEGORIES}}),
    }


def totaux(resultats: list[dict[str, Any]], attendus: list[str]) -> dict[str, Any]:
    """Sommes d'effectifs réels ; aucune moyenne de pourcentages."""
    faits = [r for r in resultats if r["execute"]]
    natures = {n: [sum(r["par_nature"][n][k] for r in faits) for k in (0, 1)] for n in NATURES}
    classes = {c: sum(r["proposes_par_classe"][c] for r in faits) for c in CATEGORIES}
    attendues = sum(r["attendues"] for r in faits)
    trouvees = sum(len(r["retrouvees"]) for r in faits)
    utiles = sum(len(r["pertinents"]) for r in faits)
    inutiles = sum(len(r["inutiles"]) for r in faits)
    proposes = sum(classes.values())
    charges = [r["charge"] for r in faits]
    motifs = Counter(m for r in faits for m in r["non_lus"].values())
    types: dict[str, list[int]] = {}
    tailles: dict[str, list[int]] = {}
    for r in faits:
        for nom, (n, lus) in r["par_type"].items():
            somme = types.setdefault(nom, [0, 0])
            somme[0] += n
            somme[1] += lus
        taille = r["documents_markdown"]
        groupe = ("1 à 4" if taille <= 4 else "5 à 16" if taille <= 16 else
                  "17 à 350" if taille <= 350 else "plus de 350")
        somme = tailles.setdefault(groupe, [0, 0])
        somme[0] += 1
        somme[1] += len(r["proposes"])
    manquants = sorted(set(attendus) - {r["id"] for r in faits})
    moyenne = ratio(sum(charges), len(faits))
    detailles = [r for r in faits if "contradictions_a_tort" in r]
    return {
        "campagne_complete": not manquants and bool(attendus), "cas_attendus": len(attendus),
        "cas_executes": len(faits), "cas_manquants": manquants,
        "cas_en_erreur": [r["id"] for r in faits if r["erreur"] is not None],
        "detection": {
            "attendues": attendues, "retrouvees": trouvees, "oubliees": attendues - trouvees,
            "oubliees_non_analysables": sum(len(r["oubliees_non_analysables"]) for r in faits),
            "oubliees_signalees_non_lues": sum(
                len(r["oubliees_signalees_non_lues"]) for r in faits),
            "rappel": ratio(trouvees, attendues),
            "par_nature": {n: {"attendues": a, "retrouvees": t, "rappel": ratio(t, a)}
                           for n, (a, t) in natures.items()}},
        "pertinence": {
            "proposes": proposes, "par_classe": classes, "pertinents": utiles,
            "inutiles": inutiles,
            "illisibles_proposes": sum(len(r["illisibles_proposes"]) for r in faits),
            "precision": ratio(utiles, utiles + inutiles)},
        "couverture": {
            "disponibles": sum(r["disponibles"] for r in faits),
            "lus": sum(len(r["lus"]) for r in faits),
            "non_lus": sum(len(r["non_lus"]) for r in faits),
            "indisponibles": sum(len(r["indisponibles"]) for r in faits),
            "non_analysables": sum(len(r["non_analysables"]) for r in faits),
            "ignores_sans_le_dire": sum(len(r["ignores_sans_le_dire"]) for r in faits),
            "motifs": dict(sorted(motifs.items())),
            "par_type": {t: {"documents": n, "lus": lus} for t, (n, lus) in sorted(types.items())}},
        "charge": {
            "moyenne": moyenne, "maximum": max(charges, default=None),
            "moyenne_depassee": moyenne is not None and moyenne > MOYENNE_MAX,
            "plafonds_depasses": [r["id"] for r in faits if r["plafond_depasse"]],
            "sans_plafond": [r["id"] for r in faits if r["plafond"] is None],
            "par_taille": {t: {"cas": n, "proposes": p} for t, (n, p) in sorted(tailles.items())}},
        "sans_consequence": {
            "cas": sum(r["attendues"] == 0 for r in faits),
            "sans_suggestion_inutile": sum(
                r["attendues"] == 0 and not r["inutiles"] and r["erreur"] is None for r in faits)},
        "duree_totale_ms": round(sum(r["duree_ms"] for r in faits), 3),
        # Absent des campagnes antérieures à G11-1B, qui se recalculent donc à l'identique.
        **({} if not detailles else {"signaux": {
            "contradictions_affirmees": sum(
                len(r["contradictions_affirmees"]) for r in detailles),
            "contradictions_a_tort": sum(len(r["contradictions_a_tort"]) for r in detailles),
            "deterministes_prouvees": sum(len(r["deterministes_prouvees"]) for r in detailles),
            "a_consulter": {c: sum(r["a_consulter_par_classe"][c] for r in detailles)
                            for c in CATEGORIES}}}),
    }


def sous_ensembles(resultats: list[dict[str, Any]], attendus: list[str]) -> dict[str, Any]:
    """Mêmes calculs, projets inventés et OpsDesk à part, puis sans le cas qui pèse le plus."""
    choix: dict[str, Callable[[str], bool]] = {
        "SYN": lambda i: "-SYN-" in i, "OPS": lambda i: "-OPS-" in i,
        f"sans {CAS_LOURD}": lambda i: i != CAS_LOURD,
        f"OPS sans {CAS_LOURD}": lambda i: "-OPS-" in i and i != CAS_LOURD}
    return {nom: totaux([r for r in resultats if garde(r["id"])],
                        [i for i in attendus if garde(i)]) for nom, garde in choix.items()}


def controles_existants(cas: dict[str, Any]) -> dict[str, Any]:
    """Liens et contrat du produit, à part : ils ne sont pas appelés par le moteur d'impact."""
    trouves: list[dict[str, set[str]]] = []
    for arbre in (cas["avant"], cas["apres"]):
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier).resolve()
            ref.ecrire_arbre(arbre, racine)
            for ordre in (["init", "-q"], ["add", "-A", "-f"],
                          ["-c", "user.name=g11", "-c", "user.email=g11@example.invalid",
                           "-c", "commit.gpgsign=false", "commit", "-qm", "etat"]):
                ref._git(racine, *ordre)
            commit = ref._git(racine, "rev-parse", "HEAD").decode().strip()
            etat: dict[str, set[str]] = {}
            try:
                liens = github_document_links.audit_local(racine, commit, [])
                etat["liens"] = {x["path"] for x in liens["findings"]
                                 if x["status"] in github_document_links.BROKEN}
            except ValueError as erreur:
                etat["liens_refuses"] = {str(erreur)}
            if github_document_coherence.DEFAULT_CONTRACT in arbre:
                contrat = github_document_coherence.audit_local(racine, commit)
                etat["contrat"] = {
                    d["path"] for regle in contrat["checks"]
                    for d in regle.get("declarations", []) if d["comparison"] == "version_drift"}
            trouves.append(etat)
    avant, apres = trouves
    # Seuls les défauts apparus avec le changement comptent.
    return {cle: sorted(apres[cle] - avant.get(cle, set())) for cle in sorted(apres)}


def _moteur_utilise() -> dict[str, Any]:
    fichier = Path(document_impact.__file__).resolve()
    depot = fichier.parents[2]
    parties = [Path(str(m.__file__)).resolve() for m in (
        document_impact, document_signals, document_states, github_document_coherence,
        github_document_links)]
    try:
        commit = ref._git(depot, "rev-parse", "HEAD").decode().strip()
        modifie = bool(ref._git(depot, "status", "--porcelain", "--",
                               *map(str, parties)).strip())
    except DonneesInvalides:
        # Copie sans Git, ou dépôt d'un autre compte : inconnu, jamais supposé propre.
        commit, modifie = None, None
    return {"nom": "clawfedora.document_impact.inspect",
            "fichier_sha256": empreinte(fichier.read_bytes()),
            "fichiers": {p.name: empreinte(p.read_bytes()) for p in parties},
            "commit": commit, "modifie_localement": modifie}


def mesurer(construits: list[dict[str, Any]], reponses: dict[str, Any], donnees: dict[str, str],
            *, moteur: Moteur = document_impact.inspect, genre: str = "moteur de production",
            controles: bool = False) -> dict[str, Any]:
    """Campagne complète : contexte, détail par cas et totaux."""
    if not construits:
        raise DonneesInvalides("jeu vide")
    debut = g11_provenance.etat()
    resultats = [evaluer(c, reponses[c["id"]], _interroger(c, moteur)) for c in construits
                 if c["id"] in reponses]
    if controles:
        for cas, resultat in zip([c for c in construits if c["id"] in reponses], resultats,
                                 strict=True):
            resultat["controles_existants"] = controles_existants(cas)
    return {
        "schema": 1, "protocole": ref.PROTOCOLE, "genre": genre, "moteur": _moteur_utilise(),
        "provenance": g11_provenance.sceau(debut),
        "donnees": dict(sorted(donnees.items())),
        "date": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "environnement": {
            "python": platform.python_version(), "systeme": platform.system(),
            "machine": platform.machine(),
            "memoire_max_processus_kio": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
        "commande": ["python", *sys.argv], "cas": resultats,
        "totaux": totaux(resultats, [c["id"] for c in construits]),
        "sous_ensembles": sous_ensembles(resultats, [c["id"] for c in construits])}


def comparer_campagnes(avant: dict[str, Any], apres: dict[str, Any]) -> dict[str, Any]:
    """Même jeu exigé. Chaque trouvaille utile perdue est nommée."""
    for cle in ("schema", "protocole", "donnees"):
        if avant[cle] != apres[cle]:
            raise DonneesInvalides(f"campagnes non comparables : {cle} différent")
    anciens = {r["id"]: r for r in avant["cas"]}
    nouveaux = {r["id"]: r for r in apres["cas"]}
    # Un document illisible déjà signalé doit le rester : proposé, ou nommé comme non lu.
    absentes = [{"id": i, "chemin": c} for i in sorted(anciens.keys() & nouveaux.keys())
                for c in anciens[i]["pertinents"] + anciens[i]["illisibles_proposes"]
                if c not in nouveaux[i]["proposes"] and not (
                    c in anciens[i]["illisibles_proposes"]
                    and c in nouveaux[i]["nommes_non_lus"])]
    # Encore affichée, mais dans la seconde liste : dit à part, et seulement si la relecture
    # n'était pas obligatoire. Une obligatoire reléguée est une perte.
    reculees = [x for x in absentes
                if x["chemin"] in nouveaux[x["id"]].get("a_consulter", ())
                and x["chemin"] not in nouveaux[x["id"]]["oubliees"]]
    perdues = [x for x in absentes if x not in reculees]

    def implicite(campagne: dict[str, Any]) -> Any:
        return campagne["totaux"]["detection"]["par_nature"]["IMPLICITE"]["rappel"]
    return {
        "complete": (avant["totaux"]["campagne_complete"]
                     and apres["totaux"]["campagne_complete"]),
        "moteurs": [avant["moteur"], apres["moteur"]], "perdues": perdues,
        "reculees": reculees,
        "regression": bool(perdues),
        "rappel": [c["totaux"]["detection"]["rappel"] for c in (avant, apres)],
        "rappel_implicite": [implicite(avant), implicite(apres)],
        "precision": [c["totaux"]["pertinence"]["precision"] for c in (avant, apres)]}


# --- Jeu réservé de G11-5A -----------------------------------------------------------------


def lire_reserve(archive: Path, sha256: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Vérifie l'empreinte AVANT d'ouvrir, puis lit cas et réponses au format commun."""
    if archive.stat().st_size > RESERVE_MAX:
        raise DonneesInvalides("archive réservée trop grosse")
    brut = archive.read_bytes()
    if empreinte(brut) != sha256.lower():
        raise DonneesInvalides("empreinte du jeu réservé différente : archive non ouverte")
    with zipfile.ZipFile(io.BytesIO(brut)) as lecteur:
        infos = [i for i in lecteur.infolist() if not i.is_dir()]
        noms = [ref._chemin(i.filename) for i in infos]
        if len(noms) != len(set(noms)) or sum(i.file_size for i in infos) > RESERVE_MAX:
            raise DonneesInvalides("archive réservée invalide")
        if not {"cas.yaml", "annotation.json"} <= set(noms) or any(
                n not in ("cas.yaml", "annotation.json")
                and not (n.startswith("projets/") and n.endswith(".yaml")) for n in noms):
            raise DonneesInvalides("attendu : cas.yaml, annotation.json et projets/*.yaml")
        contenu = {n: lecteur.read(n) for n in noms}
    with tempfile.TemporaryDirectory() as dossier:
        ref.ecrire_arbre(contenu, Path(dossier))
        construits = [ref.construire_synthetique(c, Path(dossier))
                      for c in ref.charger_cas(Path(dossier))]
    if len(construits) < 8 or any(not c["id"].startswith("G11-RES-") for c in construits):
        raise DonneesInvalides("huit cas G11-RES-nnn au moins")
    annotation = valider_annotation(contenu["annotation.json"], _documents(construits),
                                    JEU_RESERVE)
    if annotation["incomplets"]:
        raise DonneesInvalides("réponses incomplètes : " + ", ".join(annotation["incomplets"]))
    return construits, annotation


def _documents(construits: list[dict[str, Any]]) -> dict[str, list[str]]:
    return {c["id"]: c["documents"] for c in construits}


def _reponses(annotation: dict[str, Any]) -> dict[str, Any]:
    return {i: bloc["documents"] for i, bloc in annotation["cas"].items()}


def _verifier_jeu(construits: list[dict[str, Any]], inventaire: bytes) -> None:
    if ref.inventaire(construits) != lire_json(inventaire):
        raise DonneesInvalides("jeu reconstruit différent de l'inventaire publié")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    ordres = parser.add_subparsers(dest="ordre", required=True)
    valider = ordres.add_parser("valider", help="contrôler une annotation")
    valider.add_argument("annotation", type=Path)
    for nom, aide in (("comparer", "lister accords et désaccords"),
                      ("reconcilier", "figer après arbitrage"), ("mesurer", "mesurer le moteur")):
        ordre = ordres.add_parser(nom, help=aide)
        if nom != "mesurer":
            ordre.add_argument("annotations", type=Path, nargs=2)
        if nom != "comparer":
            ordre.add_argument("--reference" if nom == "mesurer" else "--arbitrage", type=Path,
                               required=True)
    ordres.choices["mesurer"].add_argument("--controles", action="store_true")
    for ordre in ordres.choices.values():
        ordre.add_argument("--opsdesk", type=Path, required=True)
    campagnes = ordres.add_parser("comparer-campagnes", help="avant et après")
    campagnes.add_argument("campagnes", type=Path, nargs=2)
    reserve = ordres.add_parser("reserve", help="G11-5A seulement : ouvrir le jeu réservé")
    reserve.add_argument("archive", type=Path)
    reserve.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        resultat = _executer(args)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as erreur:
        print(json.dumps({"etat": "REFUSE", "raison": str(erreur)}, ensure_ascii=False))
        return 2
    print(en_json(resultat).decode(), end="")
    return 0


def _executer(args: argparse.Namespace) -> dict[str, Any]:
    if args.ordre == "comparer-campagnes":
        return comparer_campagnes(*(lire_json(p.read_bytes()) for p in args.campagnes))
    if args.ordre == "reserve":
        construits, annotation = lire_reserve(args.archive, args.sha256)
        return mesurer(construits, _reponses(annotation),
                       {"jeu_reserve_sha256": args.sha256.lower()}, genre="jeu réservé")
    construits = ref.tous_les_cas(args.opsdesk)
    inventaire = (ref.DONNEES / "inventaire.json").read_bytes()
    _verifier_jeu(construits, inventaire)
    documents = _documents(construits)
    sha = lire_json((ref.DONNEES / "paquet.json").read_bytes())["sha256"]
    if args.ordre == "valider":
        lu = valider_annotation(args.annotation.read_bytes(), documents, sha)
        lignes = [x for bloc in lu["cas"].values() for x in bloc["documents"].values()]
        return {"etat": "INCOMPLETE" if lu["incomplets"] else "VALIDE",
                "annotateur": lu["annotateur"], "sha256": lu["sha256"],
                "incomplets": lu["incomplets"],
                "categories": dict(Counter(x["categorie"] for x in lignes)),
                "natures": dict(Counter(x["nature"] for x in lignes if x["nature"]))}
    if args.ordre == "mesurer":
        brut = args.reference.read_bytes()
        jeu = lire_json(brut)
        if jeu.get("paquet_sha256") != sha or "annotations" not in jeu:
            raise DonneesInvalides("jeu réconcilié du même paquet requis")
        return mesurer(construits, jeu["cas"], {
            "inventaire_sha256": empreinte(inventaire), "reference_sha256": empreinte(brut),
            "paquet_sha256": sha}, controles=args.controles)
    a, b = (valider_annotation(p.read_bytes(), documents, sha) for p in args.annotations)
    if args.ordre == "comparer":
        return comparer_annotations(a, b, documents)
    return reconcilier(a, b, lire_json(args.arbitrage.read_bytes()), documents)


if __name__ == "__main__":
    raise SystemExit(main())
