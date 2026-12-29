#!/usr/bin/env python3
"""Provenance d'un essai G11 : quel commit, quels fichiers, quel environnement.

Un essai porte le commit sur lequel il a **vraiment** été joué. Un commit suivant peut seulement
s'appuyer dessus s'il ne change que la documentation ; il n'est jamais dit « essayé ».
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MATRICE = "docs/validation/G11_MATRICE_QUALIFICATION.md"
PREUVES = "docs/validation/preuves/"
CANDIDAT = "config/npm-tar8-candidate"
DETERMINANTES = ("code", "tests", "configuration", "matrice")
FAMILLES = (*DETERMINANTES, "documentation")


class ProvenanceRefusee(ValueError):
    """Une preuve que rien ne rattache à la version qualifiée."""


def git(*args: str, racine: Path | None = None) -> str:
    """Lecture seule : ``--no-optional-locks`` n'écrit pas même l'index."""
    racine = racine or ROOT
    fait = subprocess.run(["git", "--no-optional-locks", "-c", f"safe.directory={racine}", "-C",
                           str(racine), *args], capture_output=True, text=True, check=False)
    if fait.returncode:
        raise ProvenanceRefusee(f"git {args[0]} : {fait.stderr.strip()[:200]}")
    return fait.stdout


def famille(chemin: str) -> str:
    """Ce qu'un fichier peut changer. Dans le doute, il est déterminant."""
    if chemin == MATRICE:
        return "matrice"
    texte = chemin.endswith(".md") and (chemin.startswith("docs/") or "/" not in chemin)
    if texte or chemin.startswith(PREUVES) or chemin == "LICENSE":
        return "documentation"
    if chemin.startswith(("tests/", "scripts/validation/", "docs/")):
        return "tests"
    if chemin.startswith(("src/", "plugins/", "native/", "scripts/")) or chemin == "menu.sh":
        return "code"
    return "configuration"


def empreintes(commit: str, racine: Path | None = None) -> dict[str, str]:
    """Une empreinte par famille, calculée sur les objets Git du commit, jamais déclarée."""
    totaux = {nom: hashlib.sha256() for nom in FAMILLES}
    for ligne in git("ls-tree", "-r", "-z", commit, racine=racine).split("\0"):
        if ligne:
            objet, _, chemin = ligne.partition("\t")
            totaux[famille(chemin)].update(f"{objet}\0{chemin}\0".encode())
    return {nom: total.hexdigest() for nom, total in totaux.items()}


def etat(racine: Path | None = None) -> dict[str, Any]:
    """Commit et propreté de la copie, maintenant. Inconnu n'est jamais « propre »."""
    try:
        return {"commit": git("rev-parse", "HEAD", racine=racine).strip(),
                "propre": not git("status", "--porcelain", "--untracked-files=all",
                                  racine=racine).strip()}
    except (ProvenanceRefusee, OSError):
        return {"commit": None, "propre": False}


def paquets() -> dict[str, str]:
    return dict(sorted((str(d.metadata["Name"]).lower(), d.version)
                       for d in metadata.distributions()))


def sceau(debut: dict[str, Any], racine: Path | None = None) -> dict[str, Any]:
    """À écrire à la fin d'un essai, avec l'état lu avant lui : la copie n'a pas bougé."""
    import clawfedora

    fin, versions = etat(racine), paquets()
    return {
        "commit": debut["commit"], "propre": bool(debut["propre"] and fin["propre"]),
        "inchange": debut["commit"] is not None and debut["commit"] == fin["commit"],
        "code_de_cette_copie": Path(clawfedora.__file__).resolve().is_relative_to(
            (racine or ROOT) / "src"),
        "empreintes": empreintes(debut["commit"], racine) if debut["commit"] else {},
        "python": platform.python_version(), "systeme": platform.system(),
        "machine": platform.machine(),
        "paquets_sha256": hashlib.sha256(json.dumps(versions).encode()).hexdigest()}


def rattacher(nom: str, vu: Any, qualifie: str, racine: Path | None = None) -> dict[str, Any]:
    """Relie une preuve au commit qualifié, ou la refuse en disant pourquoi."""
    if not isinstance(vu, dict) or not vu.get("commit"):
        raise ProvenanceRefusee(f"{nom} : aucun commit d'origine, preuve refusée")
    if not (vu.get("propre") is True and vu.get("inchange") is True):
        raise ProvenanceRefusee(f"{nom} : copie modifiée avant ou pendant l'essai, preuve refusée")
    if vu.get("code_de_cette_copie") is not True:
        raise ProvenanceRefusee(f"{nom} : le code joué vient d'une autre copie, preuve refusée")
    joue = str(vu["commit"])
    ici = empreintes(joue, racine)
    if vu.get("empreintes") != ici:
        raise ProvenanceRefusee(f"{nom} : empreintes différentes de celles du commit {joue[:12]}")
    voulu = empreintes(qualifie, racine)
    change = [famille for famille in FAMILLES if ici[famille] != voulu[famille]]
    lourd = [famille for famille in change if famille != "documentation"]
    if lourd:
        raise ProvenanceRefusee(
            f"{nom} : joué sur {joue[:12]}, et {qualifie[:12]} change depuis : "
            f"{', '.join(lourd)}. Essai à rejouer")
    return {"commit_joue": joue, "changement_depuis": "documentation" if change else "aucun",
            "empreintes": ici, **{cle: vu.get(cle) for cle in (
                "python", "systeme", "machine", "paquets_sha256")}}


def candidat_attendu(commit: str, racine: Path | None = None) -> dict[str, Any]:
    """Ce que le commit qualifié approuve, lu dans ce commit."""
    politique = json.loads(git("show", f"{commit}:{CANDIDAT}/policy.json", racine=racine))
    verrou = git("show", f"{commit}:{CANDIDAT}/package-lock.json", racine=racine)
    paquet = json.loads(verrou)["packages"]["node_modules/openclaw"]
    return {"lock_sha256": politique["candidate"]["lock_sha256"],
            "version": politique["candidate"]["openclaw"], "integrity": paquet["integrity"]}


def candidat(nom: str, vu: Any, attendu: dict[str, Any]) -> dict[str, Any]:
    """L'OpenClaw de l'essai est exactement celui qui est approuvé."""
    vu = vu if isinstance(vu, dict) else {}
    paquet = vu.get("openclaw") or {}
    lu = {"lock_sha256": vu.get("lock_sha256"), "version": paquet.get("version"),
          "integrity": paquet.get("integrity")}
    if vu.get("distribution") != "npm-tar8-candidate" or lu != attendu \
            or vu.get("installed_version") != attendu["version"]:
        raise ProvenanceRefusee(
            f"{nom} : candidat OpenClaw différent de celui du commit qualifié, preuve refusée")
    if not vu.get("installed_sha256"):
        raise ProvenanceRefusee(f"{nom} : fichiers installés d'OpenClaw sans empreinte")
    return {**attendu, "installed_sha256": vu["installed_sha256"]}


def installe(cli: str) -> dict[str, Any]:
    """Les fichiers réellement installés : un verrou décrit, il ne prouve pas ce qui est là."""
    modules = Path(cli).resolve().parents[1]
    total = hashlib.sha256()
    for chemin in sorted(modules.rglob("*")):
        nom = chemin.relative_to(modules).as_posix().encode()
        if chemin.is_symlink():
            total.update(nom + b"\0L" + str(chemin.readlink()).encode() + b"\0")
        elif chemin.is_file():
            with chemin.open("rb") as flux:
                total.update(nom + b"\0F" + hashlib.file_digest(flux, "sha256").digest())
    version = json.loads((modules / "openclaw/package.json").read_text(encoding="utf-8"))
    return {"installed_version": version["version"], "installed_sha256": total.hexdigest()}


if __name__ == "__main__":
    print(json.dumps({**etat(), "empreintes": empreintes(sys.argv[1] if len(sys.argv) > 1
                                                       else "HEAD")}, indent=1))
