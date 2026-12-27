"""G11-1 : le jeu de référence et le paquet neutre, sans réseau ni dépôt OpsDesk."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "validation"))

import g11_reference as ref  # noqa: E402

PROTOCOLE = (ROOT / "docs/validation/G11_1_REFERENCE.md").read_text(encoding="utf-8")
SCENARIOS = {*range(1, 9), 10, *range(26, 31), 32, 33, 41, 42, 43}


@pytest.fixture(scope="module")
def construits() -> list[dict[str, Any]]:
    return ref.tous_les_cas(None)


def _jeu(dossier: Path, cas: list[dict[str, Any]]) -> Path:
    shutil.copytree(ref.DONNEES / "projets", dossier / "projets")
    (dossier / "cas.yaml").write_text(yaml.safe_dump({"schema": 1, "cas": cas}))
    return dossier


def test_les_cas_couvrent_les_exigences() -> None:
    cas = ref.charger_cas()
    assert {n for c in cas for n in c["scenarios"]} == SCENARIOS
    assert {n for c in cas for n in c["situations"]} == set(range(1, 49))
    # La table publiée suit les données : ni cas oublié, ni numéro inventé.
    for champ, titre in (("scenarios", "Scénarios"), ("situations", "Situations")):
        bloc = PROTOCOLE.split(f"### {titre} et cas\n")[1].split("\n#")[0]
        table = {int(n): set(re.findall(r"\d{3}", ids))
                 for n, ids in re.findall(r"^\| (\d+) \|[^|]*\| ([^|]+) \|", bloc, re.M)}
        attendu: dict[int, set[str]] = {}
        for c in cas:
            for n in c[champ]:
                attendu.setdefault(n, set()).add(c["id"][-3:])
        assert {n: ids for n, ids in table.items() if n != 72} == attendu


def test_inventaire_publie_identique(construits: list[dict[str, Any]]) -> None:
    publie = json.loads((ref.DONNEES / "inventaire.json").read_text())
    synthetiques = [c for c in publie["cas"] if c["id"].startswith("G11-SYN-")]
    assert ref.inventaire(construits)["cas"] == synthetiques
    assert len(synthetiques) >= 30
    reels = [c for c in publie["cas"] if c["id"].startswith("G11-OPS-")]
    tirage = json.loads((ref.DONNEES / "opsdesk.json").read_text())
    assert [c["id"] for c in reels] == [c["id"] for c in tirage["cas"]]
    assert len(reels) >= 10 and tirage["revision"] == ref.OPSDESK
    assert sum(c["groupe"] == "B" for c in tirage["cas"]) >= 5


def test_fichiers_yaml_et_json_restent_valides(construits: list[dict[str, Any]]) -> None:
    for cas in construits:
        for chemin, brut in cas["apres"].items():
            if chemin.endswith((".yaml", ".yml", ".json")) and chemin in cas["touches"]:
                yaml.safe_load(brut)


def test_tailles_particulieres(construits: list[dict[str, Any]]) -> None:
    par = {c["projet"]: c for c in construits}
    assert sum(c.endswith(".md") for c in par["ecume"]["apres"]) > 350
    assert len(par["ecume"]["apres"]) >= 2000
    assert sum(c.endswith(".md") for c in par["cobalt"]["apres"]) == 3
    assert len(par["dune"]["apres"]["docs/annexe-commandes.md"]) >= 170_000


@pytest.mark.parametrize("cas,raison", [
    ({"id": "G11-SYN-001", "projet": "atlas"}, "incomplet"),
    ({"id": "SYN-1", "projet": "atlas", "titre": "x", "supprimer": ["a"]}, "identifiant"),
    ({"id": "G11-SYN-001", "projet": "atlas", "titre": "x"}, "aucun changement"),
])
def test_cas_incomplet_refuse(tmp_path: Path, cas: dict[str, Any], raison: str) -> None:
    with pytest.raises(ref.DonneesInvalides, match=raison):
        ref.charger_cas(_jeu(tmp_path / "jeu", [cas]))


def test_jeu_vide_et_doublon_refuses(tmp_path: Path) -> None:
    with pytest.raises(ref.DonneesInvalides, match="vide"):
        ref.charger_cas(_jeu(tmp_path / "a", []))
    cas = {"id": "G11-SYN-001", "projet": "atlas", "titre": "x", "supprimer": ["STATUS.md"]}
    with pytest.raises(ref.DonneesInvalides, match="dupliqué"):
        ref.charger_cas(_jeu(tmp_path / "b", [cas, cas]))


@pytest.mark.parametrize("changement", [
    {"remplacer": {"STATUS.md": [["texte absent", "x"]]}},
    {"deplacer": {"STATUS.md": "README.md"}},
    {"net_nul": ["inconnu.yaml"]},
    {"supprimer": ["../README.md"]},
    {"indisponibles": [{"chemin": "inconnu.md", "raison": "x"}], "supprimer": ["STATUS.md"]},
])
def test_changement_impossible_refuse(changement: dict[str, Any]) -> None:
    with pytest.raises(ref.DonneesInvalides):
        ref.construire_synthetique(
            {"id": "G11-SYN-999", "projet": "atlas", "titre": "x", **changement})


def test_paquet_neutre_et_identique(construits: list[dict[str, Any]]) -> None:
    brut, fiche = ref.paquet(construits, "guide")
    assert ref.paquet(construits, "guide") == (brut, fiche)
    with zipfile.ZipFile(io.BytesIO(brut)) as archive:
        noms = set(archive.namelist())
        for cas in construits:
            description = json.loads(archive.read(f"cas/{cas['id']}/cas.json"))
            assert description["documents_a_classer"] == cas["documents"]
            # Ni numéro d'exigence, ni référence d'arrivée, ni réponse.
            assert not {"scenarios", "situations", "apres", "reference"} & set(description)
            dossier = description["etat_de_depart"]
            for chemin in set(cas["documents"]) - set(cas["absents"]):
                present = description["images"].get(chemin, f"{dossier}/{chemin}")
                assert present in noms or chemin not in cas["avant"]
            assert not any(f"{dossier}/{c}" in noms for c in cas["absents"])
        modele = json.loads(archive.read("reponse-modele.json"))
    assert [c["id"] for c in modele["cas"]] == [c["id"] for c in construits]
    assert all((c["documents"], c["autres"]) == ([], "NON_EXAMINES") for c in modele["cas"])


def test_paquet_transmis_reste_fige() -> None:
    """Toucher au guide ou aux cas après l'envoi rendrait les réponses incomparables."""
    fiche = json.loads((ref.DONNEES / "paquet.json").read_text())
    guide = (ROOT / "docs/validation/G11_1_ANNOTATION.md").read_bytes()
    assert fiche["guide_sha256"] == ref.empreinte(guide)
    publie = json.loads((ref.DONNEES / "inventaire.json").read_text())["cas"]
    assert fiche["cas"] == [c["id"] for c in publie]
    assert fiche["documents_a_classer"] == sum(c["documents"] for c in publie)
    figee = (ref.DONNEES / "annotation-claude.sha256").read_text().strip()
    assert re.fullmatch(r"[0-9a-f]{64}", figee)


def test_document_indisponible_reste_a_classer(construits: list[dict[str, Any]]) -> None:
    cas = next(c for c in construits if c["absents"])
    assert set(cas["absents"]) <= set(cas["documents"])
    assert not set(cas["absents"]) & (set(cas["avant"]) | set(cas["apres"]))


def _git(depot: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(depot), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True).stdout


def test_lecture_historique_sans_documents_du_commit(tmp_path: Path) -> None:
    """Dépôt inventé : seule la partie technique du commit est appliquée."""
    _git(tmp_path, "init", "-q")
    (tmp_path / "app.py").write_text("a = 1\n")
    (tmp_path / "README.md").write_text("valeur 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "un")
    avant = _git(tmp_path, "rev-parse", "HEAD").strip()
    (tmp_path / "app.py").write_text("a = 2\n")
    (tmp_path / "README.md").write_text("valeur 2\n")
    _git(tmp_path, "commit", "-qam", "deux")
    apres = _git(tmp_path, "rev-parse", "HEAD").strip()
    cas = ref.construire_opsdesk(tmp_path, {
        "id": "G11-OPS-999", "avant": avant, "apres": apres, "technique": [["M", "app.py"]]})
    assert cas["apres"] == {"README.md": b"valeur 1\n", "app.py": b"a = 2\n"}
    assert cas["documents"] == ["README.md"] and cas["touches"] == ["app.py"]
    assert "README" not in ref._diff(cas)


def test_clone_absent_refuse(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ref.main(["inventaire", "--opsdesk", str(tmp_path / "rien")]) == 2
    assert json.loads(capsys.readouterr().out)["etat"] == "REFUSE"
