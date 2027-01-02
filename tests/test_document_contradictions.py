"""G11-6-FINAL-01 : une contradiction n'est affirmée qu'avec une preuve suffisante.

Chaque famille donne un cas affirmé, un cas faux et un cas incertain. Un cas incertain garde son
document visible. Projets inventés pour ces essais, sans rapport avec un jeu réservé.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from test_document_impact import CONTRAT, Tree, codes, compare, contrat, lignes, poser

from clawfedora import change_dossier, document_impact
from clawfedora.document_impact import as_text, brief, inspect_git
from clawfedora.github_document_links import _document

CORPS = "set -eu\necho bonjour\nrm -rf cache\n"
BASE: Tree = {"outils/purge.sh": CORPS, "outils/reste.sh": "true\n", "docs/z.md": "# Z\n"}
RETRAIT: dict[str, str | bytes | None] = {"outils/purge.sh": None}
LIEN = "Voir [la purge](../outils/purge.sh)."
CITE = "Lancer `outils/purge.sh` chaque soir."


def page(texte: str) -> Tree:
    return {"docs/a.md": f"# A\n\n{texte}\n"}


def preuve(rapport: dict[str, Any], code: str, chemin: str = "docs/a.md") -> dict[str, Any]:
    """La seule preuve de ce code ; son rang, sa file et le résumé d'agent doivent s'accorder."""
    ligne = lignes(rapport)[chemin]
    (vue,) = [e for e in ligne["evidence"] if e["code"] == code]
    affirmee = any(e["impact"] == "CONTRADICTION" for e in ligne["evidence"])
    assert ligne["proven"] is affirmee and ligne["evidence"][0]["impact"] == ligne["impact"]
    (courte,) = [r for r in brief(rapport)["impacts"] if r["path"] == chemin]
    assert (courte["impact"], courte["queue"]) == (ligne["impact"], ligne["queue"])
    assert vue["impact"] in {e["impact"] for e in courte["evidence"]}
    entete = next(x for x in as_text(rapport).splitlines() if x.startswith(f"- {chemin} — "))
    assert entete.endswith("Contradiction démontrée") is affirmee
    return vue | {"queue": ligne["queue"]}


def affirme(rapport: dict[str, Any], code: str) -> dict[str, Any]:
    vue = preuve(rapport, code)
    assert (vue["impact"], vue["weight"], vue["queue"]) == ("CONTRADICTION", "CONTRADICTION", "NOW")
    return vue


def a_relire(rapport: dict[str, Any], code: str = "BROKEN_REFERENCE",
             impact: str = "OBSERVED") -> dict[str, Any]:
    vue = preuve(rapport, code)
    assert (vue["impact"], vue["weight"], vue["queue"]) == (impact, "STRONG", "NOW")
    return vue


# --- Fichier supprimé ou déplacé ------------------------------------------------------------


@pytest.mark.parametrize("texte", [
    LIEN, "Autrefois, [la purge](../outils/purge.sh).", "[p][r]\n\n[r]: ../outils/purge.sh",
    '<a href="../outils/purge.sh">la purge</a>', "[la purge](/outils/purge.sh)",
    "[p](../outils/purge.sh) et `outils/purge.sh`, autrefois.",
])
def test_un_lien_vers_un_fichier_supprime_est_demontre(tmp_path: Path, texte: str) -> None:
    vue = affirme(compare(tmp_path, {**BASE, **page(texte)}, RETRAIT), "BROKEN_REFERENCE")
    assert vue["old_path"] == "outils/purge.sh" and "a été supprimé" in vue["reason"]


@pytest.mark.parametrize("texte", [
    CITE, "Le script `outils/purge.sh` n'existe plus.", "`outils/purge.sh` a été retiré en mai.",
    "The file `outils/purge.sh` no longer exists.",
    "`outils/purge.sh` est remplacé par `outils/reste.sh`.",
    "## Historique\n\n- 2024 : ajout de `outils/purge.sh`.",
    "Par exemple, un script nommé `outils/purge.sh` irait ici.",
    "```bash\ncp outils/reste.sh outils/purge.sh\n```",
    "```bash\nmake purge > outils/purge.sh\n```",
    "```text\ndeleted outils/purge.sh\n```",
    "Écrire `[x](../outils/purge.sh)` donne un lien.",
    "```md\n[x](../outils/purge.sh)\n```", "<!-- [x](../outils/purge.sh) -->",
])
def test_une_simple_mention_se_relit_sans_etre_affirmee(tmp_path: Path, texte: str) -> None:
    """La phrase peut demander d'employer, de créer ou d'oublier ce fichier : au lecteur."""
    vue = a_relire(compare(tmp_path, {**BASE, **page(texte)}, RETRAIT))
    assert vue["reason"].endswith("simple mention, à relire") and vue["lines"]


def test_une_phrase_au_passe_garde_son_motif(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, **page("Autrefois, `outils/purge.sh` servait.")}, RETRAIT)
    assert codes(rapport, "docs/a.md") == {"PAST_REFERENCE"}


@pytest.mark.parametrize("apres,nouveau,dit", [
    ({"bin/purge.sh": CORPS}, "bin/purge.sh", "a été déplacé vers `bin/purge.sh`"),
    ({"bin/purge.sh": CORPS, "b2/purge.sh": CORPS}, None, "à confirmer"),
    ({"bin/purge.sh": CORPS + "echo fin\n"}, "bin/purge.sh", "à confirmer"),
])
def test_deplacement_certain_ambigu_ou_probable(
        tmp_path: Path, apres: Tree, nouveau: str | None, dit: str) -> None:
    """Un lien vers l'ancien chemin est cassé dans tous les cas ; seule la suite est incertaine."""
    for nom, texte in (("lien", LIEN), ("mention", CITE)):
        (tmp_path / nom).mkdir()
        rapport = compare(tmp_path / nom, {**BASE, **page(texte)}, {**RETRAIT, **apres})
        vue = affirme(rapport, "BROKEN_REFERENCE") if nom == "lien" else a_relire(rapport)
        assert vue["new_path"] == nouveau and dit in vue["reason"]


def test_page_modifiee_citant_une_page_supprimee_reste_a_relire(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, **page("Voir `docs/z.md`.")},
                      {"docs/z.md": None, **page("Voir `docs/z.md` et la suite.")})
    a_relire(rapport)


@pytest.mark.parametrize("texte,poids", [
    ("Les scripts sont expliqués ici.", "WEAK"), ("Voir le dossier `scripts`.", "STRONG"),
    ("Voir le dossier scripts/ du projet.", "STRONG")])
def test_un_mot_ordinaire_n_est_pas_un_dossier_disparu(
        tmp_path: Path, texte: str, poids: str) -> None:
    rapport = compare(tmp_path, {**BASE, "scripts/a.sh": "1\n", **page(texte)},
                      {"scripts/a.sh": None})
    vue = preuve(rapport, "BROKEN_REFERENCE")
    assert (vue["impact"], vue["weight"]) == ("OBSERVED", poids)


def test_lien_vers_un_dossier_disparu(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, "k/v/a.sh": "1\n", **page("[p](../k/v/)")},
                      {"k/v/a.sh": None})
    assert "dossier `k/v`" in affirme(rapport, "BROKEN_REFERENCE")["reason"]


@pytest.mark.parametrize("avant,apres,lien,dit", [
    ("LICENCES", "LICENCES/MIT.txt", "../LICENCES", "du même nom"),
    ("conf/a.sh", "conf", "../conf", "du même nom"),
    ("docs/g.html", "docs/g.md", "g.html", "produite par le site"),
])
def test_un_chemin_encore_occupe_ne_casse_pas_le_lien(
        tmp_path: Path, avant: str, apres: str, lien: str, dit: str) -> None:
    rapport = compare(tmp_path, {**BASE, avant: "a\n", **page(f"[x]({lien})")},
                      {avant: None, apres: "b\n"})
    assert dit in a_relire(rapport)["reason"]


# --- Copie incomplète, fichier illisible ----------------------------------------------------


def origine(total: int, nommes: list[str] | None) -> Tree:
    return {".source-provenance.json": json.dumps({"skipped": total} | (
        {} if nommes is None else
        {"excluded_files": [{"path": p, "reason": "format non textuel"} for p in nommes]}))}


@pytest.mark.parametrize("copie", [
    origine(3, None), origine(3, []),
    origine(1500, [f"images/{n}.png" for n in range(1000)]),
])
def test_une_copie_qui_ne_nomme_pas_ses_manques_ne_prouve_pas_une_absence(
        tmp_path: Path, copie: Tree) -> None:
    for nom, texte in (("lien", LIEN), ("mention", CITE)):
        (tmp_path / nom).mkdir()
        rapport = compare(tmp_path / nom, {**BASE, **page(texte)}, {**RETRAIT, **copie})
        assert "absence non établie" in a_relire(rapport, impact="NOT_CHECKED")["reason"]


def test_les_noms_prives_comptes_ne_cachent_pas_un_fichier_ordinaire(tmp_path: Path) -> None:
    """Un import compte sans le nommer un fichier privé. Lui seul reste alors incertain."""
    avant = {**BASE, ".env.modele": "A=1\n", **page(LIEN + "\n[réglages](../.env.modele)")}
    rapport = compare(tmp_path, avant,
                      {**RETRAIT, ".env.modele": None, **origine(2, ["images/a.png"])})
    vues = {e["change"]: e["impact"] for e in lignes(rapport)["docs/a.md"]["evidence"]
            if e["code"] == "BROKEN_REFERENCE"}
    assert vues == {"outils/purge.sh": "CONTRADICTION", ".env.modele": "NOT_CHECKED"}


def test_un_dossier_dont_un_fichier_est_hors_copie_n_a_pas_disparu(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, "gros/a.sh": "1\n", "gros/b.bin": "2\n",
                                 **page("Tout est dans `gros/`.")},
                      {"gros/a.sh": None, "gros/b.bin": None}, missing={"gros/b.bin": "trop gros"})
    a_relire(rapport, impact="NOT_CHECKED")
    (note,) = [c["note"] for c in rapport["changes"] if c["changed"] == "gros/b.bin"]
    assert note == "hors de la copie étudiée : suppression non établie"


def test_un_dossier_devenu_lien_symbolique_n_est_pas_lu(tmp_path: Path) -> None:
    avant = poser(tmp_path / "avant", {**BASE, **page(LIEN)})
    apres = poser(tmp_path / "apres", {"vrais/purge.sh": "echo neuf\n", **page(LIEN)})
    (apres / "outils").symlink_to("vrais")
    a_relire(document_impact.inspect(apres, before=avant), impact="NOT_CHECKED")


def test_un_commit_exact_prouve_aussi_l_absence_d_un_nom_prive(tmp_path: Path) -> None:
    def git(*ordre: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=essai", "-c", "commit.gpgsign=false",
             "-c", "user.email=essai@example.invalid", *ordre],
            check=True, capture_output=True, text=True).stdout.strip()
    poser(tmp_path, {**BASE, ".env.modele": "A=1\n", **page("[r](../.env.modele)")})
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "un")
    base = git("rev-parse", "HEAD")
    git("rm", "-q", ".env.modele")
    git("commit", "-qm", "deux")
    affirme(inspect_git(tmp_path, base, git("rev-parse", "HEAD")), "BROKEN_REFERENCE")


# --- Ancres ---------------------------------------------------------------------------------


GUIDE: Tree = {**BASE, "docs/g.md": "# G\n\n## Rendre\n\nT.\n", **page("[r](g.md#rendre)")}


@pytest.mark.parametrize("suite", [
    "## Autre\n", '```html\n<a id="rendre"></a>\n```\n', '<!-- <a id="rendre"></a> -->\n',
    "<h2>Autre</h2>\n"])
def test_ancre_vraiment_perdue(tmp_path: Path, suite: str) -> None:
    vue = affirme(compare(tmp_path, GUIDE, {"docs/g.md": "# G\n\n" + suite}), "BROKEN_ANCHOR")
    assert vue["lines"] == [3]


@pytest.mark.parametrize("suite", [
    '<a name="rendre"></a>\n\n## Autre\n', '<a id="rendre"></a>\n\n## Autre\n',
    '<h2 id="rendre">Rendre un livre</h2>\n', '<h2 align="center">Rendre</h2>\n',
    '<details id="rendre"><summary>x</summary></details>\n', "Rendre\n------\n",
    'Texte <span id="rendre">suivi</span>.\n'])
def test_ancre_gardee_sous_une_autre_ecriture(tmp_path: Path, suite: str) -> None:
    rapport = compare(tmp_path, GUIDE, {"docs/g.md": "# G\n\n" + suite})
    assert "BROKEN_ANCHOR" not in codes(rapport, "docs/a.md")
    assert not lignes(rapport)["docs/a.md"]["proven"]


def test_ancre_propre_a_un_generateur_de_site(tmp_path: Path) -> None:
    rapport = compare(tmp_path, GUIDE, {"docs/g.md": "# G\n\n## Rendre un livre {#rendre}\n"})
    assert preuve(rapport, "BROKEN_ANCHOR")["impact"] == "NOT_CHECKED"


def test_identifiant_html_retire(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**GUIDE, "docs/g.md": '# G\n\n<a id="rendre"></a>T.\n'},
                      {"docs/g.md": "# G\n\nT.\n"})
    affirme(rapport, "BROKEN_ANCHOR")


def test_titres_html_et_markdown_partagent_leur_numerotation() -> None:
    lu = _document("# Un\n\n<h2>Un</h2>\n\n## Un\n\n<h3></h3>\n")
    assert lu.anchors == {"un", "un-1", "un-2"}


# --- Lien cassé par la page elle-même -------------------------------------------------------


DEPART: Tree = {**BASE, **page("T.")}


@pytest.mark.parametrize("texte", ["[x](rien.md)", "![x](rien.png)", "[x](Z.md)"])
def test_lien_neuf_vers_rien(tmp_path: Path, texte: str) -> None:
    affirme(compare(tmp_path, DEPART, page(texte)), "BROKEN_LINK")


@pytest.mark.parametrize("texte", [
    "```md\n[x](rien.md)\n```", "Écrire `[x](rien.md)`.", "<!-- [x](rien.md) -->",
    "[x](z(1).md)", "[x](<a b.md>)", '[x](z.md "titre")', "[x](../../issues)",
    "[x]({{ url }})", "[retour](..)", "[retour](../)", "[x](..\\outils\\reste.sh)"])
def test_ce_qui_n_est_pas_un_lien_casse(tmp_path: Path, texte: str) -> None:
    avant = {**DEPART, "docs/z(1).md": "#\n", "docs/a b.md": "#\n"}
    assert "docs/a.md" not in lignes(compare(tmp_path, avant, page(texte)))


@pytest.mark.parametrize("texte,ajout,dit", [
    ("[x](z)", {}, "produite par le site"), ("[x](z.html)", {}, "produite par le site"),
    ("[x]({{url}})", {}, "produite par le site"),
    ("[x](../.env.modele)", {}, "copie incomplète"),
    ("[x](../node_modules/x.js)", {"node_modules/x.js": "1\n"}, "copie incomplète"),
    ("[x](../.ruff_cache/x)", {".ruff_cache/x": "1\n"}, "copie incomplète"),
    ("[x](rien.pdf)", origine(3, None), "copie incomplète"),
])
def test_lien_neuf_non_verifiable(tmp_path: Path, texte: str, ajout: Tree, dit: str) -> None:
    vue = preuve(compare(tmp_path, DEPART, {**page(texte), **ajout}), "BROKEN_LINK")
    assert (vue["impact"], vue["weight"]) == ("NOT_CHECKED", "WEAK") and dit in vue["reason"]


def test_cible_exclue_de_la_seule_nouvelle_copie(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**DEPART, "docs/gros.csv": "1\n"},
                      {**page("[x](gros.csv)"), "docs/gros.csv": None},
                      missing={"docs/gros.csv": "trop gros"})
    assert preuve(rapport, "BROKEN_LINK")["impact"] == "NOT_CHECKED"


# --- Versions -------------------------------------------------------------------------------


def versions(tmp_path: Path, source: str, copie: str) -> dict[str, Any]:
    regle = {"id": "moteur", "kind": "version",
             "authority": {"path": "m.json", "format": "json", "select": ["v"]},
             "declarations": [{"path": "docs/a.md", "format": "markdown_table",
                               "select": ["V", "M"]}]}
    return compare(tmp_path, {
        **BASE, "m.json": '{"v": "0.1"}', CONTRAT: contrat(regle),
        **page(f"## V\n\n| N | V |\n| --- | --- |\n| M | {copie} |")},
        {"m.json": json.dumps({"v": source})})


@pytest.mark.parametrize("source,copie", [
    ("3.3.0", "3.2.0"), ("3.3.0", "v3.2.0"), ("3.10.0", "3.1.0"), ("3.3", "3.2.9"),
    ("3.3.0", "3.3.0-rc1"), ("3.3.0-rc2", "3.3.0-rc1"), ("4.x", "3.x"), ("17", "16-alpine")])
def test_versions_incompatibles(tmp_path: Path, source: str, copie: str) -> None:
    vue = affirme(versions(tmp_path, source, copie), "VERSION_DRIFT")
    assert (vue["value"], vue["expected"], vue["lines"]) == (copie, source, [7])


@pytest.mark.parametrize("source,copie", [
    ("v3.3.0", "3.3.0"), ("3.3.0", "v3.3.0"), ("3.3.0", "3.3"), ("3.3.1", "3.3"),
    ("3.3.0", "3.x"), ("3.3.0+b1", "3.3.0"), ("17.6", "17.6-alpine"),
    ("2026.1", "2026.01")])
def test_versions_peut_etre_identiques(tmp_path: Path, source: str, copie: str) -> None:
    vue = preuve(versions(tmp_path, source, copie), "VERSION_RULE")
    assert (vue["impact"], vue["queue"], vue["lines"]) == ("DECLARED", "NOW", [7])
    assert copie in vue["reason"] and source in vue["reason"]


def test_version_illisible_reste_declaree(tmp_path: Path) -> None:
    assert "non vérifiable" in preuve(versions(tmp_path, "3.3.0", "≥ 3"), "VERSION_RULE")["reason"]


# --- Classement et suite --------------------------------------------------------------------


def test_une_mention_ne_prend_la_place_d_aucun_indice(tmp_path: Path) -> None:
    """Douze pages : la limite est de quatre indices moyens, avec ou sans fichier disparu."""
    avant: Tree = {"app/x.py": "a = 1\n", "app/vieux.py": "b = 2\n",
                   **{f"docs/m{n}.md": f"# M{n}\n\nVoir `app/x.py`.\n" for n in range(6)},
                   **{f"docs/v{n}.md": f"# V{n}\n\nVoir `app/vieux.py`.\n" for n in range(6)}}
    (tmp_path / "un").mkdir()
    (tmp_path / "deux").mkdir()
    sans = compare(tmp_path / "un", avant, {"app/x.py": "a = 3\n"})
    avec = compare(tmp_path / "deux", avant, {"app/x.py": "a = 3\n", "app/vieux.py": None})
    moyens = [p for p in lignes(sans, "NOW")]
    assert len(moyens) == 4
    assert [r["path"] for r in avec["impacts"]][:6] == [f"docs/v{n}.md" for n in range(6)]
    assert set(lignes(avec, "NOW")) == {*moyens, *(f"docs/v{n}.md" for n in range(6))}


def test_un_fichier_disparu_passe_avant_plusieurs_indices_forts(tmp_path: Path) -> None:
    avant: Tree = {**BASE, "Makefile": "build:\n\tx\n\ntest:\n\tx\n",
                   "net.ini": "adresse = 10.20.30.0/24\n", "docs/z.md": f"# Z\n\n{CITE}\n",
                   **page("`make build` écrit sur 10.20.30.4.")}
    rapport = compare(tmp_path, avant, {**RETRAIT, "Makefile": "test:\n\tx\n",
                                        "net.ini": "adresse = 10.99.0.0/24\n"})
    forts = [e["code"] for e in lignes(rapport)["docs/a.md"]["evidence"] if e["weight"] == "STRONG"]
    assert set(forts) >= {"RETIRED_COMMAND", "RETIRED_NETWORK"}
    assert [r["path"] for r in rapport["impacts"]][:2] == ["docs/z.md", "docs/a.md"]


def test_le_lien_casse_passe_avant_la_mention(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, **page(CITE), "docs/b.md": f"# B\n\n{LIEN}\n"}, RETRAIT)
    assert [(r["path"], r["proven"]) for r in rapport["impacts"]] == [
        ("docs/b.md", True), ("docs/a.md", False)]


def test_le_dossier_de_changement_accepte_chaque_niveau(tmp_path: Path) -> None:
    rapport = compare(tmp_path, {**BASE, ".env.modele": "A=1\n", **page(CITE),
                                 "docs/b.md": f"# B\n\n{LIEN}\n",
                                 "docs/c.md": "# C\n\n[r](../.env.modele)\n"},
                      {**RETRAIT, ".env.modele": None})
    groupes = change_dossier._impact_groups(rapport)
    assert {p: groupes[p]["reasons"][0]["kind"] for p in groupes} == {
        "docs/a.md": "OBSERVED", "docs/b.md": "CONTRADICTION", "docs/c.md": "NOT_CHECKED"}
