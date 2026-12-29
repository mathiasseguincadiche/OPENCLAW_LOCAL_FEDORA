"""Le relevé G11-5A cite de vrais essais et ne transforme jamais une absence en réussite."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "g11_releve", ROOT / "scripts/validation/g11_releve.py")
assert SPEC and SPEC.loader
rel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rel)


def test_les_74_scenarios_ont_une_ligne_et_des_essais_qui_existent() -> None:
    assert list(rel.scenarios()) == sorted(rel.ESSAIS) and set(rel.ESSAIS) == set(range(1, 75))
    assert {n for n, noms in rel.ESSAIS.items() if not noms} == {40, 73}
    for nom in {n for noms in rel.ESSAIS.values() for n in noms}:
        module, _, essai = nom.partition("::")
        texte = (ROOT / f"tests/{module}.py").read_text(encoding="utf-8")
        assert re.search(rf"^def {essai}\(", texte, re.MULTILINE), nom


def _junit(tmp_path: Path, sauf: str = "", rate: str = "") -> Path:
    cas = "".join(
        f'<testcase classname="tests.{module}" name="{essai}[a]">'
        + ("<failure/>" if essai == rate else "") + "</testcase>"
        for module, _, essai in (n.partition("::") for noms in rel.ESSAIS.values() for n in noms)
        if essai != sauf)
    chemin = tmp_path / "s.xml"
    chemin.write_text(f"<testsuites><testsuite>{cas}</testsuite></testsuites>", encoding="utf-8")
    return chemin


def test_absent_n_est_pas_reussi_et_un_echec_se_voit(tmp_path: Path) -> None:
    natif = tmp_path / "natif"
    natif.mkdir()
    (natif / "a.json").write_text(json.dumps({"verdicts": {
        "chain.25_x": "PASS", "chain.cleanup_complete": "PASS", "x.21_a": "PASS",
        "y.21_b": "FAIL"}}), encoding="utf-8")
    essai = rel.ESSAIS[9][0].partition("::")[2]
    _lignes, bilan = rel.releve(_junit(tmp_path, sauf=essai), natif)
    assert bilan["9S"] == rel.NOT_RUN and bilan["9P"] == rel.NOT_RUN
    assert (bilan["25C"], bilan["21C"], bilan["14C"]) == (rel.PASS, rel.FAIL, rel.NOT_RUN)
    assert bilan["73S"] == rel.NOT_RUN and bilan["37S"] == "PARTIAL"
    _lignes, bilan = rel.releve(_junit(tmp_path, rate=essai), natif)
    assert bilan["9S"] == rel.FAIL
