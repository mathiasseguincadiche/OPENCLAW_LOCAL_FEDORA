#!/usr/bin/env python3
"""G11-1 : construire les cas de référence, tirer les commits OpsDesk, faire le paquet neutre.

Outil de qualification hors production. Il ne modifie aucun dépôt et n'appelle jamais le moteur.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import re
import struct
import subprocess
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from clawfedora.document_states import git_history

ROOT = Path(__file__).resolve().parents[2]
DONNEES = ROOT / "tests/fixtures/g11-1"
PROTOCOLE = "1.0"
OPSDESK = "079eb1048adab265bef4e59332e361b642db09e3"
DOCUMENTS = (".md", ".mmd", ".drawio", ".svg", ".png", ".jpg", ".jpeg", ".pdf", ".docx",
             ".xlsx", ".pptx", ".odt")
IMAGES = (".png", ".jpg", ".jpeg")
ANCIENS = ("legacy/", "evidence/", "docs/archives", "docs/audits")
IDENTIFIANT = re.compile(r"G11-(SYN|OPS|RES)-\d{3}")
OPERATIONS = {"remplacer", "deplacer", "supprimer", "ajouter", "net_nul"}
Arbre = dict[str, bytes]


class DonneesInvalides(ValueError):
    """Le jeu, une annotation ou un résultat ne respecte pas le protocole."""


def empreinte(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def en_json(valeur: Any) -> bytes:
    return (json.dumps(valeur, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()


def est_document(chemin: str) -> bool:
    return chemin.lower().endswith(DOCUMENTS)


def est_ancien(chemin: str) -> bool:
    return chemin == "CHANGELOG.md" or chemin.startswith(ANCIENS)


def empreinte_arbre(arbre: Arbre) -> str:
    return empreinte(en_json({chemin: empreinte(brut) for chemin, brut in arbre.items()}))


def _chemin(valeur: Any) -> str:
    if (not isinstance(valeur, str) or not valeur or "\\" in valeur or valeur.startswith("/")
            or any(part in ("", ".", "..") for part in valeur.split("/"))):
        raise DonneesInvalides(f"chemin relatif invalide : {valeur!r}")
    return valeur


def _zip(fichiers: dict[str, bytes], methode: int = zipfile.ZIP_STORED) -> bytes:
    """Archive toujours identique : ordre, date et droits fixes, sans compression par défaut."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", methode, compresslevel=9) as archive:
        for nom in sorted(fichiers):
            info = zipfile.ZipInfo(nom, (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = methode
            archive.writestr(info, fichiers[nom])
    return tampon.getvalue()


def _docx(paragraphes: list[str]) -> bytes:
    corps = "".join(f"<w:p><w:r><w:t>{p.replace('&', '&amp;')}</w:t></w:r></w:p>"
                    for p in paragraphes)
    genre = "application/vnd.openxmlformats-"
    return _zip({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="{genre}package.relationships+xml"/>'
            '<Override PartName="/word/document.xml" ContentType='
            f'"{genre}officedocument.wordprocessingml.document.main+xml"/></Types>').encode(),
        "_rels/.rels": (
            b'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns='
            b'"http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" '
            b'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            b'officeDocument" Target="word/document.xml"/></Relationships>'),
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w='
            '"http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{corps}</w:body></w:document>").encode(),
    })


def _png() -> bytes:
    def bloc(nom: bytes, corps: bytes) -> bytes:
        return struct.pack(">I", len(corps)) + nom + corps + struct.pack(
            ">I", zlib.crc32(nom + corps))
    points = b"".join(b"\0" + b"\x78\x88\x98" * 32 for _ in range(32))
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress(points, 0)) + bloc(b"IEND", b""))


def lire_yaml(chemin: Path) -> dict[str, Any]:
    valeur = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    if not isinstance(valeur, dict):
        raise DonneesInvalides(f"{chemin.name} : objet attendu")
    return valeur


def arbre_projet(projet: dict[str, Any]) -> Arbre:
    """Tous les fichiers d'un projet inventé, sans rien écrire."""
    arbre = {_chemin(c): texte.encode() for c, texte in projet["fichiers"].items()}
    for chemin, paragraphes in projet.get("docx", {}).items():
        arbre[_chemin(chemin)] = _docx(paragraphes)
    for chemin in projet.get("png", []):
        arbre[_chemin(chemin)] = _png()
    for chemin, gros in projet.get("gros", {}).items():
        manque = gros["octets"] - len(gros["entete"].encode())
        fois = manque // len(gros["ligne"].encode()) + 1
        arbre[_chemin(chemin)] = (gros["entete"] + gros["ligne"] * fois).encode()
    serie = projet.get("serie")
    if serie:
        for numero in range(1, serie["nombre"] + 1):
            for chemin, texte in serie["modeles"].items():
                arbre[_chemin(chemin.replace("{n}", f"{numero:02d}"))] = texte.replace(
                    "{n}", f"{numero:02d}").encode()
        for numero in range(serie.get("fichiers_neutres", 0)):
            arbre[f"donnees/lot-{numero // 100:02d}/f{numero:04d}.txt"] = f"{numero}\n".encode()
    return dict(sorted(arbre.items()))


def appliquer(avant: Arbre, cas: dict[str, Any]) -> tuple[Arbre, list[str]]:
    """Arbre après le changement, et chemins modifiés (anciens et nouveaux)."""
    apres, touches = dict(avant), []
    for chemin, echanges in cas.get("remplacer", {}).items():
        texte = apres[_chemin(chemin)].decode()
        for ancien, nouveau in echanges:
            if ancien not in texte or ancien == nouveau:
                raise DonneesInvalides(f"{cas['id']} : texte à remplacer absent de {chemin}")
            texte = texte.replace(ancien, nouveau)
        apres[chemin] = texte.encode()
        touches.append(chemin)
    for ancien, nouveau in cas.get("deplacer", {}).items():
        if _chemin(nouveau) in apres:
            raise DonneesInvalides(f"{cas['id']} : {nouveau} existe déjà")
        apres[nouveau] = apres.pop(_chemin(ancien))
        touches += [ancien, nouveau]
    for chemin in cas.get("supprimer", []):
        del apres[_chemin(chemin)]
        touches.append(chemin)
    for chemin, texte in cas.get("ajouter", {}).items():
        apres[_chemin(chemin)] = texte.encode()
        touches.append(chemin)
    for chemin in cas.get("net_nul", []):
        if _chemin(chemin) not in apres:
            raise DonneesInvalides(f"{cas['id']} : {chemin} absent")
        touches.append(chemin)
    if not touches:
        raise DonneesInvalides(f"{cas['id']} : aucun changement")
    return dict(sorted(apres.items())), sorted(set(touches))


def charger_cas(donnees: Path = DONNEES) -> list[dict[str, Any]]:
    """Cas synthétiques validés, prêts à être construits."""
    jeu = lire_yaml(donnees / "cas.yaml")
    if jeu.get("schema") != 1 or not isinstance(jeu.get("cas"), list) or not jeu["cas"]:
        raise DonneesInvalides("jeu vide ou schéma inconnu")
    vus: set[str] = set()
    for cas in jeu["cas"]:
        if not isinstance(cas, dict) or not {"id", "projet", "titre"} <= set(cas):
            raise DonneesInvalides("cas incomplet : id, projet et titre requis")
        if not IDENTIFIANT.fullmatch(str(cas["id"])):
            raise DonneesInvalides(f"identifiant invalide : {cas['id']}")
        if cas["id"] in vus:
            raise DonneesInvalides(f"identifiant dupliqué : {cas['id']}")
        if not OPERATIONS & set(cas):
            raise DonneesInvalides(f"{cas['id']} : aucun changement")
        vus.add(cas["id"])
    return list(jeu["cas"])


def construire_synthetique(cas: dict[str, Any], donnees: Path = DONNEES) -> dict[str, Any]:
    projet = lire_yaml(donnees / "projets" / f"{_chemin(cas['projet'])}.yaml")
    complet = arbre_projet(projet)
    absents = {_chemin(ligne["chemin"]): ligne["raison"] for ligne in cas.get("indisponibles", [])}
    if not absents.keys() <= complet.keys():
        raise DonneesInvalides(f"{cas['id']} : document indisponible inconnu")
    apres, touches = appliquer(complet, cas)
    return _cas_construit(
        cas["id"], cas["projet"], cas["titre"],
        {c: b for c, b in complet.items() if c not in absents},
        {c: b for c, b in apres.items() if c not in absents}, touches,
        regles=projet.get("regles", []), historique=projet["historique"], absents=absents,
        net_nul=bool(cas.get("net_nul")), reference={"avant": "projet inventé",
                                                      "apres": "changement du cas"})


def _cas_construit(ident: str, projet: str, titre: str, avant: Arbre, apres: Arbre,
                   touches: list[str], *, regles: list[Any], historique: dict[str, Any],
                   absents: dict[str, str], net_nul: bool, reference: dict[str, str],
                   ) -> dict[str, Any]:
    # Un fichier modifié est la cause : il ne se propose pas lui-même.
    documents = sorted({c for c in apres if est_document(c) and c not in touches} | set(absents))
    return {"id": ident, "projet": projet, "titre": titre, "avant": avant, "apres": apres,
            "touches": touches, "documents": documents, "absents": absents, "regles": regles,
            "historique": historique, "net_nul": net_nul, "reference": reference}


# --- Historique réel d'OpsDesk, en lecture seule -------------------------------------------


def _git(clone: Path, *args: str) -> bytes:
    fait = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, check=False)
    if fait.returncode:
        raise DonneesInvalides(f"lecture Git impossible : {args[0]} (code {fait.returncode})")
    return fait.stdout


def _lignes(clone: Path, *args: str) -> list[str]:
    return [x for x in _git(clone, *args).decode("utf-8", "strict").split("\0") if x]


def _changements(clone: Path, avant: str, apres: str) -> list[tuple[str, str]]:
    champs = _lignes(clone, "diff", "--name-status", "--no-renames", "-z", avant, apres)
    return list(zip(champs[::2], champs[1::2], strict=True))


def selectionner(clone: Path) -> dict[str, Any]:
    """Tirage fixe : positions régulières, sans jamais regarder un résultat du moteur."""
    if _git(clone, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise DonneesInvalides("historique partiel : clone complet requis")
    ecartes = {"sans parent": 0, "plus de 60 fichiers": 0, "aucun fichier technique": 0}
    retenus: list[dict[str, Any]] = []
    for ligne in _git(clone, "rev-list", "--no-merges", "--reverse", "--topo-order", "--parents",
                      OPSDESK).decode().splitlines():
        commit, *parents = ligne.split()
        if not parents:
            ecartes["sans parent"] += 1
            continue
        noms = _changements(clone, parents[0], commit)
        technique = [n for n in noms if not est_document(n[1]) and not est_ancien(n[1])]
        if len(noms) > 60:
            ecartes["plus de 60 fichiers"] += 1
        elif not technique:
            ecartes["aucun fichier technique"] += 1
        else:
            avec = any(est_document(c) and not est_ancien(c) and s != "A" for s, c in noms)
            retenus.append({"avant": parents[0], "apres": commit, "technique": technique,
                            "groupe": "A" if avec else "B"})
    choisis: list[dict[str, Any]] = []
    for groupe in "AB":
        rang = [r for r in retenus if r["groupe"] == groupe]
        choisis += [rang[(2 * k + 1) * len(rang) // 12] for k in range(6)]
    infra = ("compose.yaml", "Dockerfile", "nginx.conf.template")
    diversite: list[tuple[str, Callable[[list[tuple[str, str]]], bool]]] = [
        ("C-suppression", lambda t: any(s == "D" for s, _ in t)),
        ("C-composants", lambda t: len({c.split("/")[0] for _, c in t if "/" in c}) >= 3),
        ("C-infrastructure", lambda t: any(
            s == "M" and PurePosixPath(c).name in infra for s, c in t)),
    ]
    for nom, regle in diversite:
        pris = {r["apres"] for r in choisis}
        reste = [r for r in retenus if regle(r["technique"]) and r["apres"] not in pris]
        choisis.append({**reste[len(reste) // 2], "groupe": nom})
    return {
        "depot": "mathiasseguincadiche/opsdesk", "revision": OPSDESK, "ecartes": ecartes,
        "eligibles": {g: sum(r["groupe"] == g for r in retenus) for g in "AB"},
        "cas": [{"id": f"G11-OPS-{i:03d}", "groupe": r["groupe"], "avant": r["avant"],
                 "apres": r["apres"], "technique": [list(x) for x in r["technique"]]}
                for i, r in enumerate(choisis, 1)],
    }


def _arbre_git(clone: Path, commit: str) -> Arbre:
    arbre: Arbre = {}
    for ligne in _lignes(clone, "ls-tree", "-r", "-z", commit):
        meta, chemin = ligne.split("\t", 1)
        if meta.startswith("100"):
            arbre[_chemin(chemin)] = _git(clone, "cat-file", "blob", meta.split()[2])
    return dict(sorted(arbre.items()))


def construire_opsdesk(clone: Path, cas: dict[str, Any]) -> dict[str, Any]:
    """Documents d'avant le commit, avec sa seule partie technique appliquée."""
    avant = _arbre_git(clone, cas["avant"])
    apres = dict(avant)
    for statut, chemin in cas["technique"]:
        if statut == "D":
            del apres[chemin]
        else:
            apres[chemin] = _git(clone, "cat-file", "blob", f"{cas['apres']}:{chemin}")
    construit = _cas_construit(
        cas["id"], "opsdesk", "Changement technique réel d'OpsDesk", avant,
        dict(sorted(apres.items())), sorted(c for _, c in cas["technique"]), regles=[],
        historique={"etat": "complet"}, absents={}, net_nul=False,
        reference={"avant": cas["avant"], "apres": cas["apres"]})
    # Hors du paquet figé : seulement les commits antérieurs au changement étudié.
    construit["passe"] = git_history(clone, cas["avant"])
    return construit


def tous_les_cas(clone: Path | None, donnees: Path = DONNEES) -> list[dict[str, Any]]:
    construits = [construire_synthetique(cas, donnees) for cas in charger_cas(donnees)]
    if clone is not None:
        tirage = json.loads((donnees / "opsdesk.json").read_text(encoding="utf-8"))
        construits += [construire_opsdesk(clone, cas) for cas in tirage["cas"]]
    return construits


def inventaire(construits: list[dict[str, Any]]) -> dict[str, Any]:
    """Empreintes de chaque cas : elles prouvent que la reconstruction est identique."""
    return {"schema": 1, "protocole": PROTOCOLE, "cas": [
        {"id": c["id"], "projet": c["projet"], "documents": len(c["documents"]),
         "indisponibles": len(c["absents"]), "avant_sha256": empreinte_arbre(c["avant"]),
         "apres_sha256": empreinte_arbre(c["apres"])} for c in construits]}


# --- Paquet neutre -------------------------------------------------------------------------


def _diff(cas: dict[str, Any]) -> str:
    if cas["net_nul"]:
        return ("Deux commits se suivent sur : " + ", ".join(cas["touches"])
                + ".\nLe second annule le premier. L'état final est identique au départ.\n")
    morceaux = []
    for chemin in cas["touches"]:
        ancien, nouveau = cas["avant"].get(chemin), cas["apres"].get(chemin)
        try:
            a = [] if ancien is None else ancien.decode().splitlines(keepends=True)
            b = [] if nouveau is None else nouveau.decode().splitlines(keepends=True)
        except UnicodeDecodeError:
            morceaux.append(f"Fichier binaire modifié : {chemin}\n")
            continue
        morceaux += difflib.unified_diff(
            a, b, "/dev/null" if ancien is None else f"avant/{chemin}",
            "/dev/null" if nouveau is None else f"apres/{chemin}")
    return "".join(x if x.endswith("\n") else x + "\n" for x in morceaux)


def paquet(construits: list[dict[str, Any]], guide: str) -> tuple[bytes, dict[str, Any]]:
    """Archive sans réponse, sans résultat du moteur et sans commit d'arrivée."""
    fichiers: dict[str, bytes] = {"LIRE-MOI.md": guide.encode()}
    modele: list[dict[str, Any]] = []
    projets: dict[str, str] = {}
    for cas in construits:
        # Un même état de départ n'est fourni qu'une fois.
        cle = empreinte_arbre(cas["avant"])
        dossier = projets.setdefault(cle, f"etats/{cas['projet']}-{cle[:10]}")
        images: dict[str, str] = {}
        for chemin, brut in cas["avant"].items():
            place = f"{dossier}/{chemin}"
            if chemin.lower().endswith(IMAGES):
                # Une image identique d'un état à l'autre n'est copiée qu'une fois.
                place = f"images/{empreinte(brut)[:16]}{PurePosixPath(chemin).suffix.lower()}"
                images[chemin] = place
            fichiers[place] = brut
        description = {
            "id": cas["id"], "projet": cas["projet"], "titre": cas["titre"],
            "etat_de_depart": dossier, "etat_de_depart_sha256": cle,
            "fichiers_modifies": cas["touches"], "documents_a_classer": cas["documents"],
            "documents_indisponibles": cas["absents"], "regles_declarees": cas["regles"],
            "historique": cas["historique"], "images": images,
            "provenance": ("dépôt public OpsDesk, lecture seule" if cas["projet"] == "opsdesk"
                           else "projet inventé pour G11-1"),
            "diffusion": "publique, aucune donnée privée",
        }
        fichiers[f"cas/{cas['id']}/cas.json"] = en_json(description)
        fichiers[f"cas/{cas['id']}/changement.diff"] = _diff(cas).encode()
        # Un cas laissé tel quel se lit « non traité », jamais « sans conséquence ».
        modele.append({"id": cas["id"], "examines": 0, "documents": [],
                       "autres": "NON_EXAMINES"})
    fichiers["reponse-modele.json"] = en_json({
        "schema": 1, "protocole": PROTOCOLE, "annotateur": "A_REMPLIR",
        "paquet_sha256": "A_REMPLIR", "cas": modele})
    contenu = _zip(fichiers, zipfile.ZIP_DEFLATED)
    return contenu, {
        "schema": 1, "protocole": PROTOCOLE, "sha256": empreinte(contenu), "octets": len(contenu),
        "fichiers": len(fichiers), "cas": [c["id"] for c in construits],
        "documents_a_classer": sum(len(c["documents"]) for c in construits),
        "guide_sha256": empreinte(fichiers["LIRE-MOI.md"]),
        "contenu_sha256": empreinte_arbre(fichiers)}


def ecrire_arbre(arbre: Arbre, dossier: Path) -> None:
    for chemin, brut in arbre.items():
        cible = dossier / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(brut)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    ordres = parser.add_subparsers(dest="ordre", required=True)
    tirage = ordres.add_parser("tirage", help="retrouver les commits OpsDesk retenus")
    tirage.add_argument("--opsdesk", type=Path, required=True)
    empreintes = ordres.add_parser("inventaire", help="empreintes de tous les cas")
    empreintes.add_argument("--opsdesk", type=Path)
    neutre = ordres.add_parser("paquet", help="écrire le paquet neutre")
    neutre.add_argument("--opsdesk", type=Path, required=True)
    neutre.add_argument("--sortie", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.ordre == "tirage":
            resultat: Any = selectionner(args.opsdesk)
        elif args.ordre == "inventaire":
            resultat = inventaire(tous_les_cas(args.opsdesk))
        else:
            guide = (ROOT / "docs/validation/G11_1_ANNOTATION.md").read_text(encoding="utf-8")
            contenu, resultat = paquet(tous_les_cas(args.opsdesk), guide)
            with args.sortie.open("xb") as sortie:
                sortie.write(contenu)
    except (OSError, ValueError, KeyError) as erreur:
        print(json.dumps({"etat": "REFUSE", "raison": str(erreur)}, ensure_ascii=False))
        return 2
    print(en_json(resultat).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
