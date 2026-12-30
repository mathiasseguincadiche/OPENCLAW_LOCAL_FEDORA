#!/usr/bin/env python3
"""G11-6 : mesurer un moteur de repérage sur de vrais commits, avec une règle de tirage fixe.

« VAR » : petits projets variés inventés, une moitié pour régler, une moitié pour contrôler.
Sur de vrais dépôts, deux essais. « annotes » : 16 commits lus par le développeur, avec les documents concernés.
« auteurs » : le moteur désigne-t-il les documents que l'auteur a changés dans le même commit ?
Outil de qualification hors production, en lecture seule. Le moteur mesuré est celui du
PYTHONPATH : on compare deux moteurs en changeant seulement ce chemin.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import g11_reference as ref

from clawfedora import document_impact, document_signals

CLAWFEDORA = "270cad1148647a9bea449c80ef36a0dd71db8e71"
REFERENCE = ref.ROOT / "tests/fixtures/g11-6/annotations.json"
REVUE = ref.ROOT / "tests/fixtures/g11-6/annotations-revue.json"
PETITS = ref.ROOT / "tests/fixtures/g11-6/petits.json"
VARIES = ref.ROOT / "tests/fixtures/g11-6/varies"
PAR_GROUPE = 4
AUTEURS_MAX = 40


def eligibles(clone: Path, revision: str) -> list[dict[str, Any]]:
    """Commits sans fusion, de 60 fichiers au plus, touchant au moins un fichier technique."""
    retenus = []
    for ligne in ref._git(clone, "rev-list", "--no-merges", "--reverse", "--topo-order",
                          "--parents", revision).decode().splitlines():
        commit, *parents = ligne.split()
        if not parents:
            continue
        noms = ref._changements(clone, parents[0], commit)
        technique = [n for n in noms if not ref.est_document(n[1]) and not ref.est_ancien(n[1])]
        if technique and len(noms) <= 60:
            documents = [c for s, c in noms
                         if s == "M" and ref.est_document(c) and not ref.est_ancien(c)]
            avec = any(ref.est_document(c) and not ref.est_ancien(c) and s != "A"
                       for s, c in noms)
            retenus.append({"avant": parents[0], "apres": commit, "technique": technique,
                            "groupe": "A" if avec else "B", "auteur": documents})
    return retenus


def tirage(clone: Path, nom: str) -> dict[str, list[dict[str, Any]]]:
    """Positions régulières, décidées avant toute mesure. Les cas déjà connus sont exclus."""
    connus = {c["apres"] for c in json.loads(
        (ref.DONNEES / "opsdesk.json").read_text(encoding="utf-8"))["cas"]}
    tous = [c for c in eligibles(clone, ref.OPSDESK if nom == "OPS" else CLAWFEDORA)
            if c["apres"] not in connus]
    annotes = []
    for groupe in "AB":
        rang = [c for c in tous if c["groupe"] == groupe]
        annotes += [rang[(2 * k + 1) * len(rang) // (2 * PAR_GROUPE)] for k in range(PAR_GROUPE)]
    pris = {c["apres"] for c in annotes}
    reste = [c for c in tous if c["auteur"] and c["apres"] not in pris]
    auteurs = {}
    for partie, debut in (("reglage", 0), ("controle", 1)):
        moitie = reste[debut::2]
        nombre = min(AUTEURS_MAX, len(moitie))
        auteurs[partie] = [moitie[(2 * k + 1) * len(moitie) // (2 * nombre)]
                           for k in range(nombre)]
    return {"annotes": [{**c, "id": f"G11-{nom}V-{i:03d}"} for i, c in enumerate(annotes, 1)],
            **auteurs}


def interroger(clone: Path, cas: dict[str, Any]) -> dict[str, Any]:
    construit = ref.construire_opsdesk(clone, {"id": "", **cas})
    with tempfile.TemporaryDirectory() as avant, tempfile.TemporaryDirectory() as apres:
        ref.ecrire_arbre(construit["avant"], Path(avant).resolve())
        ref.ecrire_arbre(construit["apres"], Path(apres).resolve())
        debut = time.perf_counter()
        # Sans liste de fichiers : le moteur trouve lui-même les écarts, au-delà de 25 aussi.
        rapport = document_impact.inspect(Path(apres).resolve(), before=Path(avant).resolve(),
                                          history=construit["passe"])
        duree = time.perf_counter() - debut
    listes: dict[str, dict[str, list[str]]] = {"NOW": {}, "LATER": {}}
    for ligne in rapport["impacts"]:
        listes[ligne["queue"]][ligne["path"]] = sorted({e["code"] for e in ligne["evidence"]})
    markdown = sum(c.endswith(".md") for c in construit["documents"])
    return {**listes, "duree_ms": round(duree * 1000), "documents": construit["documents"],
            "plafond": document_impact.ordinary_limit(markdown)}


def _taux(haut: int, bas: int) -> str:
    return f"{haut} / {bas}" + (f" ({haut / bas:.1%})" if bas else "")


def _bilan(lignes: list[dict[str, Any]]) -> dict[str, Any]:
    def somme(cle: str) -> int:
        return sum(len(x[cle]) for x in lignes)
    justes, faux = somme("retrouves"), somme("inutiles")
    return {"cas": len(lignes), "rappel": _taux(justes, justes + somme("oublies")),
            "oublies_en_seconde_liste": sum(len(set(x["oublies"]) & set(x["LATER"]))
                                            for x in lignes),
            "precision": _taux(justes + somme("possibles"), justes + somme("possibles") + faux),
            "lecture_moyenne": round(sum(len(x["NOW"]) for x in lignes) / max(1, len(lignes)), 2),
            "lecture_maximum": max((len(x["NOW"]) for x in lignes), default=0),
            "duree_totale_ms": sum(x["duree_ms"] for x in lignes),
            "duree_maximum_ms": max((x["duree_ms"] for x in lignes), default=0)}


def mesurer(clone: Path, nom: str, parties: list[str]) -> dict[str, Any]:
    choisis, resultat = tirage(clone, nom), {}
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["cas"]
    corrections = json.loads(REVUE.read_text(encoding="utf-8"))["corrections"]
    for partie in parties:
        lignes, revues = [], []
        for cas in choisis[partie]:
            vu = interroger(clone, {k: cas[k] for k in ("avant", "apres", "technique")})
            connus = set(vu.pop("documents"))
            if partie == "annotes":
                fiche = reference[cas["id"]]
                if fiche["apres"] != cas["apres"]:
                    raise ref.DonneesInvalides(f"{cas['id']} : tirage différent de l'annotation")
                obligatoires, possibles = set(fiche["obligatoires"]), set(fiche["possibles"])
                if not obligatoires | possibles <= connus:
                    raise ref.DonneesInvalides(f"{cas['id']} : document annoté inconnu")
            else:
                obligatoires, possibles = set(cas["auteur"]) & connus, set()
            demandes = set(vu["NOW"]) & connus
            lignes.append({"id": cas.get("id", cas["apres"][:12]), "apres": cas["apres"], **vu,
                           "retrouves": sorted(demandes & obligatoires),
                           "possibles": sorted(demandes & possibles),
                           "oublies": sorted(obligatoires - demandes),
                           "inutiles": sorted(demandes - obligatoires - possibles)})
            deplaces = {c["document"] for c in corrections if c["cas"] == cas.get("id")}
            revues.append({**lignes[-1], "retrouves": sorted(demandes & obligatoires - deplaces),
                           "possibles": sorted(demandes & (possibles | deplaces)),
                           "oublies": sorted(obligatoires - deplaces - demandes)})
        resultat[partie] = {"bilan": _bilan(lignes), "cas": lignes}
        if partie == "annotes":
            # Les annotations initiales restent la mesure de référence.
            resultat[partie]["bilan_revu"] = _bilan(revues)
    return resultat


def petits() -> dict[str, Any]:
    """Petit projet inventé, jeu de réglage : surtout des ajouts."""
    jeu, lignes = json.loads(PETITS.read_text(encoding="utf-8")), []
    base = {**jeu["documents"], **jeu["technique"]}
    for cas in jeu["cas"]:
        chemin = cas["fichier"]
        if cas["avant"] not in base[chemin]:
            raise ref.DonneesInvalides(f"{cas['id']} : texte à remplacer absent")
        suite = base | {chemin: base[chemin].replace(cas["avant"], cas["apres"])}
        with tempfile.TemporaryDirectory() as un, tempfile.TemporaryDirectory() as deux:
            avant, apres = Path(un).resolve(), Path(deux).resolve()
            ref.ecrire_arbre({p: t.encode() for p, t in base.items()}, avant)
            ref.ecrire_arbre({p: t.encode() for p, t in suite.items()}, apres)
            debut = time.perf_counter()
            rapport = document_impact.inspect(apres, before=avant)
            duree = round((time.perf_counter() - debut) * 1000)
        files: dict[str, dict[str, list[str]]] = {"NOW": {}, "LATER": {}}
        for x in rapport["impacts"]:
            files[x["queue"]][x["path"]] = sorted({e["code"] for e in x["evidence"]})
        demandes, obligatoires = set(files["NOW"]), set(cas["obligatoires"])
        possibles = set(cas["possibles"])
        lignes.append({"id": cas["id"], **files, "duree_ms": duree,
                       "retrouves": sorted(demandes & obligatoires),
                       "possibles": sorted(demandes & possibles),
                       "oublies": sorted(obligatoires - demandes),
                       "inutiles": sorted(demandes - obligatoires - possibles)})
    return {"petits": {"bilan": _bilan(lignes), "cas": lignes}}


def cas_varies(partie: str) -> list[dict[str, Any]]:
    """Projets de tailles et de langages divers : chaque texte remplacé doit exister."""
    construits = []
    for fiche in sorted((VARIES / partie).glob("*.yaml")):
        projet = ref.lire_yaml(fiche)
        base = projet["fichiers"]
        for cas in projet["cas"]:
            suite = base | cas.get("ajouter", {})
            for chemin, paires in cas.get("remplacer", {}).items():
                for ancien, nouveau in paires:
                    if suite[chemin].count(ancien) != 1:
                        raise ref.DonneesInvalides(f"{cas['id']} : texte absent ou répété")
                    suite[chemin] = suite[chemin].replace(ancien, nouveau)
            if not {*cas["implicites"], *cas.get("possibles", [])} <= base.keys():
                raise ref.DonneesInvalides(f"{cas['id']} : document annoté inconnu")
            construits.append({"id": cas["id"], "avant": base, "apres": suite,
                               "obligatoires": set(cas["implicites"]),
                               "possibles": set(cas.get("possibles", []))})
    return construits


def varies(partie: str) -> dict[str, Any]:
    lignes = []
    for cas in cas_varies(partie):
        with tempfile.TemporaryDirectory() as un, tempfile.TemporaryDirectory() as deux:
            avant, apres = Path(un).resolve(), Path(deux).resolve()
            ref.ecrire_arbre({p: t.encode() for p, t in cas["avant"].items()}, avant)
            ref.ecrire_arbre({p: t.encode() for p, t in cas["apres"].items()}, apres)
            debut = time.perf_counter()
            rapport = document_impact.inspect(apres, before=avant)
            duree = round((time.perf_counter() - debut) * 1000)
        files: dict[str, dict[str, list[str]]] = {"NOW": {}, "LATER": {}}
        for x in rapport["impacts"]:
            files[x["queue"]][x["path"]] = sorted({e["code"] for e in x["evidence"]})
        demandes = set(files["NOW"])
        lignes.append({"id": cas["id"], **files, "duree_ms": duree,
                       "retrouves": sorted(demandes & cas["obligatoires"]),
                       "possibles": sorted(demandes & cas["possibles"]),
                       "oublies": sorted(cas["obligatoires"] - demandes),
                       "inutiles": sorted(demandes - cas["obligatoires"] - cas["possibles"])})
    return {partie: {"bilan": _bilan(lignes), "cas": lignes}}


def main(argv: list[str] | None = None) -> int:
    lecteur = argparse.ArgumentParser(description=__doc__)
    lecteur.add_argument("depot", choices=("OPS", "CLF", "PET", "VAR"))
    lecteur.add_argument("clone", type=Path, nargs="?", default=Path("."))
    lecteur.add_argument("--partie", action="append", default=[],
                         choices=("annotes", "reglage", "controle"))
    args = lecteur.parse_args(argv)
    if (args.depot == "PET") is bool(args.partie):
        lecteur.error("--partie est requis, sauf pour PET où il est refusé")
    if args.depot == "VAR" and "annotes" in args.partie:
        lecteur.error("VAR n'a que « reglage » et « controle »")
    resultat = {"depot": args.depot, "moteur": {
        m.__name__: ref.empreinte(Path(m.__file__).read_bytes())
        for m in (document_impact, document_signals)},
        **(petits() if args.depot == "PET" else
           {k: v for partie in args.partie for k, v in varies(partie).items()}
           if args.depot == "VAR" else mesurer(args.clone, args.depot, args.partie))}
    print(json.dumps(resultat, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
