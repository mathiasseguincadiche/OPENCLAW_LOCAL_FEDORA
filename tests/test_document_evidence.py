"""CA-616-01 à 03 : ce qui prouve une absence, et ce qui ne la prouve pas.

Un dossier vide existe. Un fichier laissé hors de la copie existe peut-être. Une ancre montrée en
exemple n'en est pas une. Projets inventés pour ces essais, sans rapport avec un jeu réservé.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from test_document_contradictions import a_relire, affirme, preuve
from test_document_impact import Tree, codes, compare, lignes, poser

from clawfedora import change_dossier, source_connectors
from clawfedora.document_impact import brief, inspect, inspect_git
from clawfedora.github_document_links import _document

CASSE = ("BROKEN_REFERENCE", "BROKEN_LINK")


def page(texte: str) -> Tree:
    return {"docs/a.md": f"# A\n\n{texte}\n"}


def etats(racine: Path, avant: Tree, apres: Tree, *, vides: tuple[str, ...] = (),
          vides_avant: tuple[str, ...] = ()) -> tuple[Path, Path]:
    """Deux copies complètes, avec leurs dossiers vides."""
    copies = poser(racine / "avant", avant), poser(racine / "apres", apres)
    for copie, dossiers in zip(copies, (vides_avant, vides), strict=True):
        for dossier in dossiers:
            (copie / dossier).mkdir(parents=True)
    return copies


def rien_de_casse(rapport: dict[str, Any], chemin: str = "docs/a.md") -> None:
    """Ni dans le rapport complet, ni dans le résumé remis aux agents."""
    for vue in (rapport, brief(rapport)):
        for ligne in vue["impacts"]:
            if ligne["path"] == chemin:
                assert not ligne.get("proven") and ligne["impact"] != "CONTRADICTION"
                assert not any(e["impact"] == "CONTRADICTION" for e in ligne["evidence"])


# --- CA-616-01 : les dossiers ---------------------------------------------------------------


REPERTOIRE = page("[Répertoire](../depot/)")
SEUL: Tree = {"depot/un.txt": "un\n"}


@pytest.mark.parametrize("lien", ["../depot/", "../depot", "/depot/", "../depot/#x", "./../depot/."])
def test_un_dossier_vide_existe_encore(tmp_path: Path, lien: str) -> None:
    texte = page(f"[Répertoire]({lien})")
    avant, apres = etats(tmp_path, {**SEUL, **texte}, texte, vides=("depot",))
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    assert "BROKEN_REFERENCE" not in codes(rapport, "docs/a.md")


def test_un_dossier_vide_cite_reste_signale(tmp_path: Path) -> None:
    avant, apres = etats(tmp_path, {**SEUL, **REPERTOIRE}, REPERTOIRE, vides=("depot",))
    vue = preuve(inspect(apres, before=avant), "CITES_CHANGED_FILE")
    assert (vue["impact"], vue["queue"]) == ("OBSERVED", "NOW")
    assert vue["reason"] == "cite le dossier `depot`, qui ne contient plus de fichier lisible"


def test_un_dossier_ne_gardant_que_des_sous_dossiers_vides(tmp_path: Path) -> None:
    texte = page("[un](../depot/) et [deux](../depot/sous/)")
    avant, apres = etats(tmp_path, {"depot/sous/un.txt": "un\n", **texte}, texte,
                         vides=("depot/sous",))
    rien_de_casse(inspect(apres, before=avant))


@pytest.mark.parametrize("vides_avant", [(), ("depot",)])
def test_lien_neuf_vers_un_dossier_vide(tmp_path: Path, vides_avant: tuple[str, ...]) -> None:
    avant, apres = etats(tmp_path, page("T."), REPERTOIRE, vides=("depot",),
                         vides_avant=vides_avant)
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    assert not set(CASSE) & set(codes(rapport, "docs/a.md"))


def test_dossier_vraiment_supprime(tmp_path: Path) -> None:
    avant, apres = etats(tmp_path, {**SEUL, **REPERTOIRE}, REPERTOIRE)
    affirme(inspect(apres, before=avant), "BROKEN_REFERENCE")


def test_sous_dossier_supprime_dans_un_dossier_garde_vide(tmp_path: Path) -> None:
    texte = page("[un](../depot/) et [deux](../depot/sous/)")
    avant, apres = etats(tmp_path, {"depot/sous/un.txt": "un\n", **texte}, texte, vides=("depot",))
    vue = affirme(inspect(apres, before=avant), "BROKEN_REFERENCE")
    assert "`depot/sous`" in vue["reason"]


def test_lien_neuf_vers_un_dossier_absent(tmp_path: Path) -> None:
    avant, apres = etats(tmp_path, page("T."), REPERTOIRE)
    affirme(inspect(apres, before=avant), "BROKEN_LINK")


def test_page_deplacee_dont_le_lien_de_dossier_ne_mene_plus_a_rien(tmp_path: Path) -> None:
    """Le dossier existait : le lien n'était pas déjà cassé avant le déplacement."""
    texte = "# A\n\n[Répertoire](../depot/)\n"
    avant, apres = etats(tmp_path, {**SEUL, "docs/a.md": texte}, {**SEUL, "docs/sous/b.md": texte})
    assert preuve(inspect(apres, before=avant), "BROKEN_LINK", "docs/sous/b.md")[
        "impact"] == "CONTRADICTION"


@pytest.mark.parametrize("avant,apres,vides,lien", [
    ({"depot/un.txt": "un\n"}, {"depot": "texte\n"}, (), "../depot"),
    ({"depot": "texte\n"}, {"depot/un.txt": "un\n"}, (), "../depot"),
    ({"depot": "texte\n"}, {}, ("depot",), "../depot"),
])
def test_dossier_et_fichier_du_meme_nom(
        tmp_path: Path, avant: Tree, apres: Tree, vides: tuple[str, ...], lien: str) -> None:
    texte = page(f"[x]({lien})")
    copies = etats(tmp_path, {**avant, **texte}, {**apres, **texte}, vides=vides)
    rapport = inspect(copies[1], before=copies[0])
    rien_de_casse(rapport)
    assert "remplacé" in a_relire(rapport)["reason"]


@pytest.fixture
def illisible(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Un dossier que le système refuse de lister, même quand les essais tournent en root."""
    def fermer(dossier: Path) -> None:
        ouvrir = os.scandir

        def refuse(chemin: Any) -> Any:
            if Path(os.fspath(chemin)) == dossier:
                raise PermissionError(13, "refusé", str(chemin))
            return ouvrir(chemin)
        monkeypatch.setattr(os, "scandir", refuse)
    return fermer


def test_un_dossier_illisible_n_est_pas_vide(tmp_path: Path, illisible: Any) -> None:
    tout = {**SEUL, "depot/guide.md": "# G\n",
            **page("[a](../depot/), [b](../depot/un.txt) et [c](../depot/guide.md)")}
    avant, apres = etats(tmp_path, tout, tout)
    illisible(apres.resolve() / "depot")
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    # Rien n'est annoncé supprimé, et le document qu'on n'a pas pu lire est nommé.
    assert not any(c["change"] == "REMOVED" for c in rapport["changes"])
    assert {"path": "depot/guide.md", "state": "NOT_AVAILABLE",
            "reason": "dossier illisible"} in rapport["documents_not_read"]


def test_lien_neuf_vers_un_dossier_illisible(tmp_path: Path, illisible: Any) -> None:
    avant, apres = etats(tmp_path, {**SEUL, **page("T.")},
                         {**SEUL, **page("[a](../depot/) et [b](../depot/autre.txt)")})
    illisible(apres.resolve() / "depot")
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    assert preuve(rapport, "BROKEN_LINK")["impact"] == "NOT_CHECKED"


def test_un_dossier_dont_les_noms_se_lisent_mais_rien_d_autre(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Droit de lister sans droit d'entrer : Python 3.12 lève alors une erreur."""
    tout = {**SEUL, "depot/sous/b.txt": "b\n",
            **page("[a](../depot/), [b](../depot/un.txt) et [c](../depot/sous/)")}
    avant, apres = etats(tmp_path, tout, tout)
    ferme, lien = apres.resolve() / "depot", Path.is_symlink

    def refuse(chemin: Path) -> bool:
        if ferme in chemin.parents:
            raise PermissionError(13, "refusé", str(chemin))
        return lien(chemin)
    monkeypatch.setattr(Path, "is_symlink", refuse)
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    assert not any(c["change"] == "REMOVED" for c in rapport["changes"])


def test_un_projet_illisible_est_refuse(tmp_path: Path, illisible: Any) -> None:
    """Rien n'a pu être lu : le dire vaut mieux que d'annoncer un projet vide."""
    avant, apres = etats(tmp_path, page("T."), page("T."))
    illisible(apres.resolve())
    with pytest.raises(ValueError, match="dossier de projet illisible"):
        inspect(apres, before=avant)


@pytest.mark.skipif(os.geteuid() == 0, reason="root lit tous les dossiers")
@pytest.mark.parametrize("mode", [0o000, 0o400, 0o100])
def test_un_dossier_vraiment_interdit(tmp_path: Path, mode: int) -> None:
    tout = {**SEUL, **REPERTOIRE}
    avant, apres = etats(tmp_path, tout, tout)
    (apres / "depot").chmod(mode)
    try:
        rien_de_casse(inspect(apres, before=avant))
    finally:
        (apres / "depot").chmod(0o700)


@pytest.mark.parametrize("nom", ["node_modules", ".venv"])
def test_un_dossier_ecarte_de_l_inventaire_n_est_pas_absent(tmp_path: Path, nom: str) -> None:
    avant, apres = etats(tmp_path, page("T."), page(f"[x](../{nom}/)"), vides=(nom,))
    rien_de_casse(inspect(apres, before=avant))


@pytest.mark.parametrize("cible", ["vrai", "nulle-part"])
def test_un_lien_symbolique_n_est_ni_suivi_ni_absent(tmp_path: Path, cible: str) -> None:
    avant, apres = etats(tmp_path, {**SEUL, **REPERTOIRE, "vrai/x.txt": "x\n"},
                         {**REPERTOIRE, "vrai/x.txt": "x\n"})
    (apres / "depot").symlink_to(cible)
    rapport = inspect(apres, before=avant)
    rien_de_casse(rapport)
    a_relire(rapport, impact="NOT_CHECKED")


def depot_git(racine: Path, *versions: Tree) -> list[str]:
    def git(*ordre: str) -> str:
        return subprocess.run(
            ["git", "-C", str(racine), "-c", "user.name=essai", "-c", "commit.gpgsign=false",
             "-c", "user.email=essai@example.invalid", *ordre],
            check=True, capture_output=True, text=True).stdout.strip()
    racine.mkdir()
    git("init", "-q")
    commits = []
    for version in versions:
        git("rm", "-rq", "--ignore-unmatch", ".")
        poser(racine, version)
        git("add", "-A")
        git("commit", "-qm", "etape")
        commits.append(git("rev-parse", "HEAD"))
    return commits


def test_un_commit_ne_contient_pas_de_dossier_vide(tmp_path: Path) -> None:
    """Le dossier reste vide sur le disque : le commit, lui, ne l'a plus."""
    un, deux = depot_git(tmp_path / "g", {**SEUL, **REPERTOIRE}, REPERTOIRE)
    (tmp_path / "g" / "depot").mkdir(exist_ok=True)
    affirme(inspect_git(tmp_path / "g", un, deux), "BROKEN_REFERENCE")


def test_un_dossier_du_commit_est_connu_par_son_arbre(tmp_path: Path) -> None:
    un, deux = depot_git(tmp_path / "g", {**SEUL, **page("T.")}, {**SEUL, **REPERTOIRE})
    rien_de_casse(inspect_git(tmp_path / "g", un, deux))


def test_un_dossier_du_commit_qui_ne_garde_qu_un_lien_symbolique(tmp_path: Path) -> None:
    racine = tmp_path / "g"
    (un,) = depot_git(racine, {**SEUL, **page("T.")})
    (racine / "depot/un.txt").unlink()
    (racine / "depot/raccourci").symlink_to("../docs/a.md")
    poser(racine, REPERTOIRE)
    for ordre in (["add", "-A"], ["-c", "user.name=e", "-c", "user.email=e@example.invalid",
                                  "-c", "commit.gpgsign=false", "commit", "-qm", "b"]):
        subprocess.run(["git", "-C", str(racine), *ordre], check=True)
    deux = subprocess.run(["git", "-C", str(racine), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()
    assert "BROKEN_LINK" not in codes(inspect_git(racine, un, deux), "docs/a.md")


def test_un_dossier_supprime_reste_prouve_malgre_une_exclusion_ailleurs(tmp_path: Path) -> None:
    avant, apres = etats(tmp_path, {**SEUL, **page("T.")}, REPERTOIRE)
    rapport = inspect(apres, ["docs/a.md"], before=avant, missing={"image.png": "trop gros"})
    affirme(rapport, "BROKEN_LINK")


# --- CA-616-02 : ce qu'un import laisse de côté ---------------------------------------------


def long(taille: int, fin: str = "note.yaml") -> str:
    """Un chemin valide de cette longueur exacte, en dossiers de 77 caractères au plus."""
    reste, morceaux = taille - len(fin), []
    while reste:
        pris = min(78, reste) if reste != 79 else 70
        morceaux.append("abcdefgh"[len(morceaux)] * (pris - 1))
        reste -= pris
    chemin = "/".join([*morceaux, fin])
    assert len(chemin) == taille
    return chemin


def importer(monkeypatch: pytest.MonkeyPatch, dest: Path, contenu: dict[str, Any],
             paths: list[str] | None = None) -> dict[str, Any]:
    """Le vrai import, avec des réponses GitHub inventées : texte lu, entier pour une taille."""
    blobs, arbre = {}, []
    for rang, (chemin, valeur) in enumerate(contenu.items()):
        sha = f"{rang:040x}"
        if valeur == "sous-module":
            arbre.append({"type": "commit", "mode": "160000", "sha": sha, "path": chemin})
            continue
        brut = valeur.encode() if isinstance(valeur, str) else b""
        blobs[sha] = brut
        arbre.append({"type": "blob", "mode": "100644", "sha": sha, "path": chemin,
                      "size": valeur if isinstance(valeur, int) else len(brut)})
    monkeypatch.setattr(source_connectors, "_github_tree",
                        lambda *_: ("b" * 40, {"tree": arbre}))
    monkeypatch.setattr(source_connectors, "_github", lambda route: {
        "encoding": "base64",
        "content": base64.b64encode(blobs[route.rsplit("/", 1)[1]]).decode()})
    dest.mkdir(parents=True)
    source = source_connectors._github_snapshot(dest, "essai/projet", "c" * 40, paths)
    (dest / ".source-provenance.json").write_text(json.dumps(source), encoding="utf-8")
    return source


GROS = 10**9


def copies(monkeypatch: pytest.MonkeyPatch, racine: Path, avant: Tree,
           apres: dict[str, Any], **options: Any) -> dict[str, Any]:
    """Une première copie complète, puis ce que l'import garde de la seconde."""
    poser(racine / "avant", avant)
    importer(monkeypatch, racine / "apres", apres, **options)
    return inspect(racine / "apres", ["docs/a.md"], before=racine / "avant")


@pytest.mark.parametrize("taille", [239, 240, 241, 251, 330])
def test_un_fichier_trop_gros_au_long_chemin_n_est_pas_absent(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, taille: int) -> None:
    chemin = long(taille)
    rapport = copies(monkeypatch, tmp_path, {chemin: "a: 1\n", **page("T.")},
                     {chemin: GROS, **page(f"[x](../{chemin})")})
    rien_de_casse(rapport)
    assert preuve(rapport, "BROKEN_LINK")["impact"] == "NOT_CHECKED"


@pytest.mark.parametrize("chemin", [
    long(250, "annexe-technique.yaml"),  # coupé dans le nom du fichier
    long(300),                           # coupé dans le nom d'un dossier
    long(251, "schema.bin"),             # écarté pour son format
])
def test_une_exclusion_coupee_n_importe_ou(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chemin: str) -> None:
    valeur = "x" if chemin.endswith(".bin") else GROS
    rapport = copies(monkeypatch, tmp_path, {chemin: "x", **page("T.")},
                     {chemin: valeur, **page(f"[x](../{chemin})")})
    rien_de_casse(rapport)
    assert preuve(rapport, "BROKEN_LINK")["impact"] == "NOT_CHECKED"


def test_une_exclusion_hors_du_perimetre_demande(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chemin = long(251)
    rapport = copies(monkeypatch, tmp_path, {chemin: "a: 1\n", **page("T.")},
                     {chemin: "a: 1\n", **page(f"[x](../{chemin})")}, paths=["docs/"])
    rien_de_casse(rapport)
    assert preuve(rapport, "BROKEN_LINK")["impact"] == "NOT_CHECKED"


def test_deux_exclusions_au_meme_debut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    un, deux = long(251, "a.yaml"), long(251, "b.yaml")
    assert un[:240] == deux[:240]
    source = importer(monkeypatch, tmp_path / "i", {un: GROS, deux: GROS, **page("T.")})
    # Un même nom coupé n'est écrit qu'une fois ; les deux fichiers restent comptés.
    assert [row["path"] for row in source["excluded_files"]] == [un[:240]]
    assert source["skipped"] == 2
    rapport = copies(monkeypatch, tmp_path, {un: "x", deux: "x", **page("T.")},
                     {un: GROS, deux: GROS, **page(f"[x](../{un}) [y](../{deux})")})
    rien_de_casse(rapport)


@pytest.mark.parametrize("cible,impact", [
    ("archive/rien.yaml", "CONTRADICTION"), (long(251), "NOT_CHECKED"),
    (long(251)[:200], "NOT_CHECKED"), (long(251)[:-20] + "z/note.yaml", "NOT_CHECKED")])
def test_anciennes_metadonnees_sans_indication_de_coupure(
        tmp_path: Path, cible: str, impact: str) -> None:
    """Un nom de 240 caractères peut en cacher un plus long. Lui seul, et ce qu'il contient."""
    nomme = {"path": long(251)[:240], "reason": "plus de 1 octets"}
    avant, apres = etats(tmp_path, {**page("[v](../archive/rien.yaml)"),
                                    "archive/rien.yaml": "a\n", cible + ".d/x": "x\n"},
                         {**page(f"[v](../archive/rien.yaml) [x](../{cible})"),
                          ".source-provenance.json": json.dumps(
                              {"skipped": 1, "excluded_files": [nomme]})})
    vues = {e["reason"].split("`")[1]: e["impact"]
            for e in lignes(inspect(apres, ["docs/a.md"], before=avant))["docs/a.md"]["evidence"]
            if e["code"] == "BROKEN_LINK"}
    assert vues[cible] == impact


def test_un_nom_plus_court_ne_cache_que_lui(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Une exclusion entière n'est pas un début de nom : l'absence d'un voisin reste prouvée."""
    avant: Tree = {"data/note.yaml": "a: 1\n", "data/n.bin": "x", **page("T.")}
    rapport = copies(monkeypatch, tmp_path, avant,
                     {"data/n.bin": "x", "data/note": "x", **page("[x](../data/note.yaml)")})
    affirme(rapport, "BROKEN_LINK")


def test_un_fichier_vraiment_absent_le_reste(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chemin = long(251)
    rapport = copies(monkeypatch, tmp_path, {chemin: "a: 1\n", **page("T.")},
                     page(f"[x](../{chemin})"))
    affirme(rapport, "BROKEN_LINK")


def test_un_chemin_coupe_n_est_pas_un_fichier_supprime(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chemin = long(251)
    texte = page(f"[x](../{chemin})\n\nT.")
    rapport = copies(monkeypatch, tmp_path, {chemin: "a: 1\n", **texte},
                     {chemin: GROS, "copie.yaml": "a: 1\n",
                      **page(f"[x](../{chemin})\n\nU.")})
    rien_de_casse(rapport)
    assert not rapport["moves"]


def test_une_liste_pleine_de_noms_coupes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Deux noms identiques une fois coupés ne font pas croire que la liste est entière."""
    jumeaux = [long(251, "a.yaml"), long(251, "b.yaml")]
    monkeypatch.setattr(source_connectors, "MAX_EXCLUDED_NAMED", 4)
    sortis = {**dict.fromkeys(jumeaux, GROS), **{f"images/{n}.png": "x" for n in range(6)}}
    source = importer(monkeypatch, tmp_path / "i", {**sortis, **page("T.")})
    assert len({row["path"] for row in source["excluded_files"]}) == 4
    rapport = copies(monkeypatch, tmp_path, {"images/5.png": "x", **page("T.")},
                     {**sortis, **page("[x](../images/5.png)")})
    rien_de_casse(rapport)


PRIVE: Tree = {"reglages/.env.local": "A=1\n"}


def test_un_dossier_qui_ne_contient_qu_un_fichier_prive(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Le fichier privé est compté sans être nommé ; le dossier qui le porte existe."""
    texte = page("[Réglages](../reglages/)")
    rapport = copies(monkeypatch, tmp_path, {**PRIVE, **page("T.")}, {**PRIVE, **texte})
    rien_de_casse(rapport)
    source = json.loads((tmp_path / "apres/.source-provenance.json").read_text())
    assert source["skipped"] == 1 and source["unnamed_folders"] == 1
    assert "reglages" not in json.dumps({k: v for k, v in source.items() if k != "selection"})
    importer(monkeypatch, tmp_path / "x", {**PRIVE, "reglages/a.sh": "true\n", **texte})
    importer(monkeypatch, tmp_path / "y", {**PRIVE, **texte})
    vue = a_relire(inspect(tmp_path / "y", ["reglages/a.sh"], before=tmp_path / "x"),
                   impact="NOT_CHECKED")
    assert "absence non établie" in vue["reason"]


@pytest.mark.parametrize("prive", [".env.modele", "outils/.env.modele"])
def test_un_fichier_prive_visible_par_son_dossier_ne_cache_rien(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prive: str) -> None:
    """Aucun dossier n'est caché : une vraie absence garde son niveau de preuve."""
    commun = {prive: "A=1\n", "outils/a.sh": "true\n"}
    rapport = copies(monkeypatch, tmp_path, {**commun, **SEUL, **page("T.")},
                     {**commun, **page("[x](../depot/)")})
    affirme(rapport, "BROKEN_LINK")


def test_un_dossier_cache_n_empeche_pas_de_prouver_l_absence_d_un_texte(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rapport = copies(monkeypatch, tmp_path, page("T."), {**PRIVE, **page("[x](../rien.sh)")})
    affirme(rapport, "BROKEN_LINK")


def test_un_dossier_au_nom_prive_n_est_pas_compte(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Son nom est déjà reconnu comme privé : il ne rend pas les autres incertains."""
    source = importer(monkeypatch, tmp_path / "i", {".ssh/cle.txt": "x", **page("T.")})
    assert (source["skipped"], source["unnamed_folders"]) == (1, 0)


def test_une_liste_pleine_sans_total_est_peut_etre_coupee() -> None:
    lignes_ = [{"path": f"i/{n}.png"} for n in range(source_connectors.MAX_EXCLUDED_NAMED)]
    for source, attendu in (({}, True), ({"skipped": len(lignes_)}, False),
                            ({"skipped": len(lignes_) + 1}, True)):
        connus = source_connectors.left_out({**source, "excluded_files": lignes_})
        assert (source_connectors.ANY_FILE in connus) is attendu


@pytest.mark.parametrize("lien,impact", [("../depot/", "NOT_CHECKED"),
                                         ("../rien.sh", "CONTRADICTION")])
def test_ancienne_copie_avec_un_fichier_prive(tmp_path: Path, lien: str, impact: str) -> None:
    """Elle ne dit pas où est le fichier sans nom : il peut cacher un dossier, pas un script."""
    origine = {".source-provenance.json": json.dumps({"skipped": 2, "excluded_files": [
        {"path": "image.png", "reason": "format non textuel"}]})}
    avant = {"rien.sh": "true\n", **SEUL, **page("T.")}
    rapport = compare(tmp_path, avant, {"rien.sh": None, "depot/un.txt": None, **origine,
                                        **page(f"[x]({lien})")})
    assert preuve(rapport, "BROKEN_LINK")["impact"] == impact


def test_un_sous_module_est_nomme_et_n_est_pas_absent(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rapport = copies(monkeypatch, tmp_path, {"lib/outil/LISEZ.md": "# O\n", **page("T.")},
                     {"lib/outil": "sous-module", **page("[x](../lib/outil)")})
    rien_de_casse(rapport)
    source = importer(monkeypatch, tmp_path / "i", {"lib/outil": "sous-module", **page("T.")},
                      ["docs/", "lib/outil"])
    assert source["selection"]["absent"] == []
    assert source["selection"]["not_imported"] == [
        {"path": "lib/outil", "reason": "sous-module Git"}]


@pytest.mark.parametrize("contenu,texte", [
    (dict(PRIVE), "[Réglages](../reglages/)"),
    ({f"images/{n}.png": "x" for n in range(6)}, "[x](../images/5.png)"),
    ({long(251): GROS}, f"[x](../{long(251)})"),
])
def test_le_dossier_de_changement_connait_les_memes_limites(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contenu: dict[str, Any],
        texte: str) -> None:
    """Il retire la fiche d'origine des fichiers analysés, pas ce qu'elle apprend."""
    monkeypatch.setattr(source_connectors, "MAX_EXCLUDED_NAMED", 4)
    poser(tmp_path / "avant", {**dict.fromkeys(contenu, "x"), **page("T.")})
    importer(monkeypatch, tmp_path / "apres", {**contenu, **page(texte)})
    avant, apres = (change_dossier._folder_state(tmp_path / nom) for nom in ("avant", "apres"))
    connus = change_dossier._missing(tmp_path / "apres")
    rapport = change_dossier.document_impact.analyse(
        apres, ["docs/a.md"], before=avant, missing=connus)
    rien_de_casse(rapport)
    # Le manifeste d'une copie portable garde la même connaissance.
    portable = tmp_path / "p"
    (portable / "files").mkdir(parents=True)
    (portable / "manifest.json").write_text(json.dumps({"excluded_files": [
        {"path": path, "reason": reason} for path, reason in sorted(connus.items())]}))
    assert change_dossier._missing(portable / "files") == connus
    assert not any("*" in row["path"] for row in rapport["documents_not_read"])


# --- CA-616-03 : les ancres -----------------------------------------------------------------


SOMMAIRE: Tree = {"docs/g.md": "# G\n\n## Rendre\n\nT.\n", **page("[r](g.md#rendre)")}


@pytest.mark.parametrize("suite", [
    "<!-- {#rendre} -->", "<!--\n\n{#rendre}\n\n-->", "<!--\n## Autre {#rendre}\n-->",
    "Texte <!-- {#rendre} --> suivi.", "```\n## Titre {#rendre}\n```", "~~~\n{#rendre}\n~~~",
    "```text\n{: #rendre}\n```", "    ## Titre {#rendre}", "> ```\n> {#rendre}\n> ```",
    "Écrire `{#rendre}` après le titre.", "`## Titre {#rendre}`", r"Écrire \{#rendre\} ici.",
    r"\{#rendre}", "&#123;#rendre}", "Écrire {#rendre} après le titre.",
    "Par exemple {#rendre}, sans espace.", "<pre>\n{#rendre}\n</pre>", "{#rendre-un-livre}",
    "## Titre {#rendre-un-livre}", "{#un}\n\n## Deux {#deux}", "## Rendre `{#rendre}`",
    "## Deux <!-- {#rendre} -->", "{/* #rendre */}", "{{#rendre}}",
    '<div markdown="1">\n<!-- ## Revu {#rendre} -->\n</div>', "<div>\n## Revu {#rendre}\n</div>"])
def test_un_exemple_ne_cache_pas_une_ancre_perdue(tmp_path: Path, suite: str) -> None:
    rapport = compare(tmp_path, SOMMAIRE, {"docs/g.md": f"# G\n\n## Revu\n\n{suite}\n"})
    affirme(rapport, "BROKEN_ANCHOR")


@pytest.mark.parametrize("suite", [
    "## Revu {#rendre}", "## Revu {: #rendre }", "## Revu {#rendre .note}", "## Revu {.note #rendre}",
    "## Revu {/* #rendre */}", '## Revu {id="rendre"}', "Revu {#rendre}\n------",
    "## Revu\n{: #rendre}", "Un paragraphe.\n{: #rendre }", "[un mot]{#rendre}",
    "*un mot*{#rendre}", "`mot`{#rendre}", "![x](y.png){#rendre}", "::: {#rendre .note}\nT.\n:::",
    ":::note[Titre]{#rendre}\nT.\n:::", "``` {#rendre .python}\nx = 1\n```",
    "| a {#rendre} | b |\n| --- | --- |", "Terme {#rendre}\n: Sa définition.",
    "## Revu {#rendre} <!-- à revoir -->", "- un\n  {: #rendre}", "> ## Revu {#rendre}",
    "Un paragraphe {#rendre}", "Voir [un mot]{#rendre} ici.", "Un *mot*{#rendre} ici.",
    "Un `mot`{#rendre} ici.", "- un {#rendre}\n- deux",
    '<div markdown="1">\n## Revu {#rendre}\n</div>'])
def test_une_ancre_de_generateur_reste_incertaine(tmp_path: Path, suite: str) -> None:
    rapport = compare(tmp_path, SOMMAIRE, {"docs/g.md": f"# G\n\n{suite}\n"})
    rien_de_casse(rapport)
    assert preuve(rapport, "BROKEN_ANCHOR")["impact"] == "NOT_CHECKED"


@pytest.mark.parametrize("suite", [
    '<a id="rendre"></a>', '<a name="rendre"></a>', '<div id="rendre">x</div>', "<h3>Rendre</h3>",
    "### Rendre", "Rendre\n======"])
def test_une_vraie_ancre_suffit(tmp_path: Path, suite: str) -> None:
    rapport = compare(tmp_path, SOMMAIRE, {
        "docs/g.md": f"# G\n\n<!-- {{#rendre}} -->\n\n{suite}\n"})
    assert "BROKEN_ANCHOR" not in codes(rapport, "docs/a.md")


def test_ancres_voisines_et_repetees(tmp_path: Path) -> None:
    avant = {"docs/g.md": "# G\n\n## Rendre\n\n## Rendre\n\n## Rendre un livre\n",
             **page("[a](g.md#rendre)\n\n[b](g.md#rendre-1)\n\n[c](g.md#rendre-un-livre)")}
    rapport = compare(tmp_path, avant, {
        "docs/g.md": "# G\n\n## Rendre\n\n## Revu {#rendre-un-livre}\n\n<!-- {#rendre-1} -->\n"})
    vues = {e["reason"].split("`")[1]: (e["impact"], e["lines"])
            for e in lignes(rapport)["docs/a.md"]["evidence"] if e["code"] == "BROKEN_ANCHOR"}
    assert vues == {"docs/g.md#rendre-1": ("CONTRADICTION", [5]),
                    "docs/g.md#rendre-un-livre": ("NOT_CHECKED", [7])}


def test_un_caractere_echappe_reste_dans_le_titre() -> None:
    assert _document(r"## Un nom\_court &amp; deux" + "\n").anchors == {"un-nom_court--deux"}


def test_une_ancre_entre_soulignes(tmp_path: Path) -> None:
    avant = {"docs/g.md": '# G\n\n<a id="_rendre_"></a>\n', **page("[r](g.md#_rendre_)")}
    rapport = compare(tmp_path, avant, {"docs/g.md": "# G\n\n## Revu {#_rendre_}\n"})
    assert preuve(rapport, "BROKEN_ANCHOR")["impact"] == "NOT_CHECKED"
