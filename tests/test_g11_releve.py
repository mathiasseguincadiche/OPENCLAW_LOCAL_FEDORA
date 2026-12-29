"""Le relevé G11-5A cite de vrais essais et ne transforme jamais un manque en réussite."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from xml.sax.saxutils import quoteattr

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "g11_releve", ROOT / "scripts/validation/g11_releve.py")
assert SPEC and SPEC.loader
rel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rel)
prov = rel.prov
ESSAI = rel.ESSAIS[9][0]
PREUVES = ROOT / "docs/validation/preuves/G11_5A_PREUVES.json"


def _git(racine: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=essai", "-c", "user.email=essai@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(racine), *args],
        check=True, capture_output=True, text=True).stdout.strip()


def _commit(racine: Path, fichiers: dict[str, str]) -> str:
    for nom, texte in fichiers.items():
        chemin = racine / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(texte, encoding="utf-8")
    _git(racine, "add", "-A")
    _git(racine, "commit", "-qm", "essai")
    return _git(racine, "rev-parse", "HEAD")


class Banc:
    """Un petit dépôt inventé, ses preuves JUnit et OpenClaw, et leur relevé."""

    def __init__(self, racine: Path, preuves: Path) -> None:
        self.racine, self.junit, self.natif = racine, preuves / "junit", preuves / "natif"
        self.junit.mkdir(parents=True)
        self.natif.mkdir()
        self.commit = _commit(racine, {
            "src/a.py": "a", "tests/test_a.py": "a", "config/a.yaml": "a", "docs/a.md": "a",
            prov.MATRICE: "a",
            f"{prov.CANDIDAT}/policy.json": json.dumps(
                {"candidate": {"lock_sha256": "1" * 64, "openclaw": "2026.12.21"}}),
            f"{prov.CANDIDAT}/package-lock.json": json.dumps(
                {"packages": {"node_modules/openclaw": {"integrity": "sha512-x"}}})})

    def sceau(self, **change: Any) -> dict[str, Any]:
        return {"commit": self.commit, "propre": True, "inchange": True,
                "code_de_cette_copie": True,
                "empreintes": prov.empreintes(self.commit, self.racine), **change}

    def tests(self, *, nom: str = "s", change: dict[str, list[str]] | None = None,
              prevus: dict[str, int] | None = None, choix: str = "complete",
              sceau: dict[str, Any] | None = None) -> None:
        """Tout réussit, sauf ``change`` : les issues de chaque variante d'un essai."""
        cites = {n: ["reussi"] for noms in rel.ESSAIS.values() for n in noms}
        cites |= change or {}
        balises = {"reussi": "", "echec": "<failure/>", "erreur": "<error/>",
                   "ignore": "<skipped/>"}
        cas = "".join(
            f'<testcase classname="tests.{n.partition("::")[0]}" '
            f'name="{n.partition("::")[2]}[{rang}]">{balises[issue]}</testcase>'
            for n, issues in cites.items() for rang, issue in enumerate(issues))
        compte = {n: max(1, len(issues)) for n, issues in cites.items()} | (prevus or {})
        dits = {"g11_provenance": json.dumps(sceau or self.sceau()), "g11_selection": choix,
                "g11_prevus": json.dumps(compte)}
        (self.junit / f"{nom}.xml").write_text(
            "<testsuites><testsuite><properties>" + "".join(
                f"<property name={quoteattr(cle)} value={quoteattr(valeur)}/>"
                for cle, valeur in dits.items())
            + f"</properties>{cas}</testsuite></testsuites>", encoding="utf-8")

    def parcours(self, etape: str, *, nom: str = "", change: dict[str, str | None] | None = None,
                 candidat: dict[str, Any] | None = None, **plus: Any) -> None:
        noms = [n for v in rel.NATIFS.values() for n in v if n.startswith(etape + ".")]
        noms += [f"{etape}.{n}" for n in (*rel.COMMUNES, *rel.TRANSVERSES[etape])]
        verdicts = {**dict.fromkeys(noms, "PASS"),
                    **{f"{etape}.{n}": v for n, v in (change or {}).items()}}
        (self.natif / f"{nom or etape}.json").write_text(json.dumps({
            "step": etape, "provenance": self.sceau(), "seconds": 1, "cleanup": {},
            "candidate": {"distribution": "npm-tar8-candidate", "lock_sha256": "1" * 64,
                          "installed_version": "2026.12.21", "installed_sha256": "2" * 64,
                          "openclaw": {"version": "2026.12.21", "integrity": "sha512-x"},
                          **(candidat or {})},
            "verdicts": {n: v for n, v in verdicts.items() if v is not None}, **plus}),
            encoding="utf-8")

    def tout(self) -> None:
        self.tests()
        for etape in rel.TRANSVERSES:
            self.parcours(etape)

    def bilan(self, commit: str = "HEAD") -> dict[str, str]:
        return dict(rel.rendre(self.preuves(commit))[1])

    def preuves(self, commit: str = "HEAD") -> dict[str, Any]:
        return dict(rel.reunir(self.junit, self.natif, None, commit))


@pytest.fixture
def banc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Banc:
    racine = tmp_path / "depot"
    racine.mkdir()
    _git(racine, "init", "-q")
    monkeypatch.setattr(prov, "ROOT", racine)
    un = Banc(racine, tmp_path / "preuves")
    un.tout()
    return un


# --- Ce que le relevé cite ------------------------------------------------------------------


def test_les_74_scenarios_ont_une_ligne_et_des_essais_qui_existent() -> None:
    assert list(rel.scenarios()) == sorted(rel.ESSAIS) and set(rel.ESSAIS) == set(range(1, 75))
    assert {n for n, noms in rel.ESSAIS.items() if not noms} == {40, 73}
    for nom in {n for noms in rel.ESSAIS.values() for n in noms}:
        module, _, essai = nom.partition("::")
        texte = (ROOT / f"tests/{module}.py").read_text(encoding="utf-8")
        assert re.search(rf"^def {essai}\(", texte, re.MULTILINE), nom


def test_chaque_verdict_natif_attendu_existe_dans_le_controle() -> None:
    source = (ROOT / "scripts/validation/check_native_changes.py").read_text(encoding="utf-8")
    attendus = {n.partition(".")[2] for noms in rel.NATIFS.values() for n in noms}
    attendus |= {n for noms in rel.TRANSVERSES.values() for n in noms} | set(rel.COMMUNES)
    assert all(f'"{nom}"' in source or f".{nom}\"" in source for nom in attendus)
    assert set(rel.NATIFS) >= {
        n for n, ligne in rel.scenarios().items() if re.search(r"\bC\b", ligne[3])}


# --- CA-610-01 : un verdict par état --------------------------------------------------------


def test_tout_present_et_reussi_puis_les_reserves_restent(banc: Banc) -> None:
    bilan = banc.bilan()
    assert {v for k, v in bilan.items() if k not in ("37S", "73S") and k[-1] != "P"} == {"PASS"}
    assert (bilan["37S"], bilan["73S"], bilan["9P"]) == ("PARTIAL", "NOT_RUN", "NOT_RUN")


def test_un_echec_passe_avant_un_essai_absent(banc: Banc) -> None:
    autre = rel.ESSAIS[9][1]
    banc.tests(change={ESSAI: ["echec"], autre: []})
    assert banc.bilan()["9S"] == "FAIL"
    banc.tests(change={ESSAI: ["erreur"], autre: ["ignore"]})
    assert banc.bilan()["9S"] == "FAIL"


@pytest.mark.parametrize(("issues", "prevu", "dit", "attendu"), [
    ([], 1, "0/1 (1 non joué(s))", "INCOMPLET"),
    (["ignore"], 1, "0/1 (1 ignoré(s))", "INCOMPLET"),
    (["reussi", "ignore"], 2, "1/2 (1 ignoré(s))", "INCOMPLET"),
    (["reussi", "reussi"], 3, "2/3 (1 non joué(s))", "INCOMPLET"),
    (["reussi", "echec", "ignore"], 3, "1/3 (1 en échec, 1 ignoré(s))", "FAIL"),
])
def test_une_partie_seulement_n_est_jamais_une_reussite(
        banc: Banc, issues: list[str], prevu: int, dit: str, attendu: str) -> None:
    banc.tests(change={ESSAI: issues}, prevus={ESSAI: prevu})
    texte, bilan = rel.rendre(banc.preuves())
    assert bilan["9S"] == attendu and dit in texte


def test_rien_de_joue_et_tout_ignore_ont_leurs_propres_mots(banc: Banc) -> None:
    noms = rel.ESSAIS[9]
    banc.tests(change=dict.fromkeys(noms, []))
    assert banc.bilan()["9S"] == "NOT_RUN"
    banc.tests(change=dict.fromkeys(noms, ["ignore"]))
    assert banc.bilan()["9S"] == "IGNORE"


def test_deux_passages_du_meme_essai_qui_se_contredisent(banc: Banc) -> None:
    banc.tests(nom="deux", change={ESSAI: ["echec"]})
    texte, bilan = rel.rendre(banc.preuves())
    assert bilan["9S"] == "CONTRADICTOIRE" and "1 contradictoire(s)" in texte
    banc.tests(change={ESSAI: ["echec"]})
    assert banc.bilan()["9S"] == "FAIL"


def test_un_module_qui_ne_se_charge_pas_est_un_echec_visible(banc: Banc) -> None:
    chemin = banc.junit / "s.xml"
    chemin.write_text(chemin.read_text(encoding="utf-8").replace(
        "</testsuite>", '<testcase classname="" name="tests.test_perdu"><error/></testcase>'
        "</testsuite>"), encoding="utf-8")
    preuves = banc.preuves()
    assert list(preuves["autres"]["a_voir"].values()) == ["FAIL"]
    assert "test_perdu" in rel.rendre(preuves)[0]


@pytest.mark.parametrize("nom", ["cleanup_complete", "token_in_its_own_files_only",
                                 "no_code_kept_in_a_project"])
@pytest.mark.parametrize(("valeur", "attendu"), [
    ("FAIL", "FAIL"), (None, "INCOMPLET"), ("SKIPPED", "INCOMPLET")])
def test_une_garantie_du_parcours_compte_pour_chacun_de_ses_scenarios(
        banc: Banc, nom: str, valeur: str | None, attendu: str) -> None:
    banc.parcours("lost", change={nom: valeur})
    texte, bilan = rel.rendre(banc.preuves())
    assert (bilan["48C"], bilan["71C"], bilan["25C"]) == (attendu, attendu, "PASS")
    assert f"garantie `lost.{nom}`" in texte


def test_les_conditions_d_envoi_comptent_aussi(banc: Banc) -> None:
    banc.parcours("chain", change={"group_shows_all_then_sends_once": "FAIL"})
    bilan = banc.bilan()
    assert {bilan[n] for n in ("25C", "61C", "64C", "74C")} == {"FAIL"}


def test_une_garantie_inconnue_du_releve_qui_echoue_se_voit(banc: Banc) -> None:
    banc.parcours("lost", change={"nouvelle_garantie": "FAIL"})
    assert banc.bilan()["48C"] == "FAIL"


@pytest.mark.parametrize("noms", [("lost", "z"), ("a", "lost")])
def test_deux_resultats_natifs_contradictoires(banc: Banc, noms: tuple[str, str]) -> None:
    """Quel que soit l'ordre des fichiers, le dernier lu n'efface pas l'autre."""
    (banc.natif / "lost.json").unlink()
    nom = rel.NATIFS[48][0].partition(".")[2]
    banc.parcours("lost", nom=noms[0])
    banc.parcours("lost", nom=noms[1], change={nom: "FAIL"})
    texte, bilan = rel.rendre(banc.preuves())
    assert bilan["48C"] == "CONTRADICTOIRE" and bilan["71C"] == "PASS"
    assert "PASS puis FAIL" in texte or "FAIL puis PASS" in texte


def test_un_parcours_absent_ou_incomplet(banc: Banc) -> None:
    (banc.natif / "lost.json").unlink()
    bilan = banc.bilan()
    assert bilan["48C"] == "NOT_RUN" and bilan["71C"] == "INCOMPLET"
    banc.parcours("lost", change={rel.NATIFS[48][1].partition(".")[2]: None})
    assert banc.bilan()["48C"] == "INCOMPLET"


# --- CA-610-02 : la provenance --------------------------------------------------------------


@pytest.mark.parametrize(("fichier", "famille"), [
    ("src/a.py", "code"), ("tests/test_a.py", "tests"), ("config/a.yaml", "configuration"),
    (prov.MATRICE, "matrice"), ("scripts/validation/g11_releve.py", "tests"),
    ("un_fichier_inconnu", "configuration"), ("docs/exemples/a.json", "tests"),
    ("agents/a/AGENTS.md", "configuration")])
def test_un_changement_determinant_demande_de_rejouer(
        banc: Banc, fichier: str, famille: str) -> None:
    _commit(banc.racine, {fichier: "b"})
    with pytest.raises(prov.ProvenanceRefusee, match=f"{famille}. Essai à rejouer"):
        banc.preuves()


def test_un_changement_documentaire_est_dit_et_ne_devient_pas_un_essai(banc: Banc) -> None:
    ensuite = _commit(banc.racine, {"docs/a.md": "b", "STATUS.md": "b",
                                    "docs/validation/preuves/a.json": "{}"})
    texte, bilan = rel.rendre(banc.preuves())
    assert f"**Commit relevé :** `{ensuite}`" in texte and bilan["9S"] == "PASS"
    assert f"**Commit réellement essayé :** `{banc.commit}`. Depuis, seule la documentation" in texte
    assert "C'est le même" in rel.rendre(banc.preuves(banc.commit))[0]


@pytest.mark.parametrize(("change", "dit"), [
    ({"commit": None}, "aucun commit"), ({"propre": False}, "copie modifiée"),
    ({"inchange": False}, "copie modifiée"), ({"code_de_cette_copie": False}, "autre copie"),
    ({"empreintes": {}}, "empreintes différentes"), ({"commit": "0" * 40}, "git ls-tree")])
def test_une_preuve_sans_origine_sure_est_refusee(
        banc: Banc, change: dict[str, Any], dit: str) -> None:
    banc.tests(sceau=banc.sceau(**change))
    with pytest.raises(prov.ProvenanceRefusee, match=dit):
        banc.preuves()
    banc.tests()
    banc.parcours("lost", provenance=banc.sceau(**change))
    with pytest.raises(prov.ProvenanceRefusee, match=dit):
        banc.preuves()


def test_un_resultat_sans_sceau_ou_choisi_a_la_main_est_refuse(banc: Banc) -> None:
    banc.tests(choix="partielle")
    with pytest.raises(prov.ProvenanceRefusee, match="sélection partielle"):
        banc.preuves()
    (banc.junit / "s.xml").write_text("<testsuites/>", encoding="utf-8")
    with pytest.raises(prov.ProvenanceRefusee, match="aucun commit"):
        banc.preuves()


@pytest.mark.parametrize("change", [
    {"lock_sha256": "3" * 64}, {"installed_version": "2026.12.7"}, {"distribution": "unapproved"},
    {"openclaw": {"version": "2026.12.21", "integrity": "sha512-y"}}, {"installed_sha256": None}])
def test_un_autre_openclaw_est_refuse(banc: Banc, change: dict[str, Any]) -> None:
    banc.parcours("lost", candidat=change)
    with pytest.raises(prov.ProvenanceRefusee, match="OpenClaw"):
        banc.preuves()


def test_deux_parcours_sur_deux_installations_sont_refuses(banc: Banc) -> None:
    banc.parcours("lost", candidat={"installed_sha256": "4" * 64})
    with pytest.raises(prov.ProvenanceRefusee, match="différents d'un autre parcours"):
        banc.preuves()


def test_une_cle_repetee_est_refusee(banc: Banc) -> None:
    chemin = banc.natif / "lost.json"
    chemin.write_text(chemin.read_text(encoding="utf-8").replace(
        '"verdicts": {', '"verdicts": {"lost.cleanup_complete": "FAIL", '), encoding="utf-8")
    with pytest.raises(prov.ProvenanceRefusee, match="répétée"):
        banc.preuves()


def test_l_etat_d_une_copie_dit_ce_qui_a_change(banc: Banc, tmp_path: Path) -> None:
    propre = prov.etat()
    assert propre == {"commit": banc.commit, "propre": True}
    (banc.racine / "nouveau.txt").write_text("a", encoding="utf-8")
    assert prov.etat()["propre"] is False
    assert prov.etat(racine=tmp_path) == {"commit": None, "propre": False}


def test_pytest_ecrit_lui_meme_son_sceau(tmp_path: Path) -> None:
    """Le vrai ``conftest`` : commit, nombre prévu de variantes, sélection partielle."""
    for choix, attendu in (([], "complete"), (["-k", "scenarios"], "partielle")):
        sortie = tmp_path / "s.xml"
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "--junitxml", str(sortie), "tests/test_g11_provenance_sceau.py", *choix],
                       cwd=ROOT, check=False, capture_output=True)
        dits = {p.get("name"): p.get("value") for p in ElementTree.parse(sortie).iter("property")}
        assert dits["g11_selection"] == attendu
        sceau = json.loads(dits["g11_provenance"] or "")
        assert sceau["code_de_cette_copie"] is True and sceau["inchange"] is True
        assert sceau["commit"] == prov.etat()["commit"]
        prevus = json.loads(dits["g11_prevus"] or "")
        assert prevus.get("test_g11_provenance_sceau::test_deux_variantes") == (
            None if choix else 2)


# --- Le document publié ---------------------------------------------------------------------


def test_le_releve_publie_se_refait_depuis_les_preuves_conservees() -> None:
    preuves = json.loads(PREUVES.read_text(encoding="utf-8"))
    texte, bilan = rel.rendre(preuves)
    assert (ROOT / "docs/validation/G11_5A_RELEVE.md").read_text(encoding="utf-8") == texte
    assert bilan["73S"] == "NOT_RUN" and bilan["37S"] == "PARTIAL"
    assert {v for k, v in bilan.items() if k.endswith("P")} == {"NOT_RUN"}
    brut = PREUVES.read_text(encoding="utf-8")
    assert not re.search(r"/home/|/root/|/tmp/|jeton-synth|@[a-z]+\.[a-z]|/approuver", brut)
