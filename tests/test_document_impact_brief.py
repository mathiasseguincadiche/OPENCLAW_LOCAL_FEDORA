"""CA-611-11 : le dernier recours ne coûte jamais une conséquence établie au résumé d'un agent.

Chaque rapport est comparé à son témoin : la même analyse, sans rapprochement par sujet.
Projets inventés, sans rapport avec un jeu de référence.
"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path
from typing import Any

import pytest

from clawfedora import document_impact
from clawfedora.document_impact import brief, inspect

ROOT = Path(__file__).resolve().parents[1]
CONTRAT = ".github/clawfedora-doc-contract.json"
PALIERS = ((60, 4), (30, 3), (15, 2), (6, 1), (2, 1))
LISTES = ("direct_references", "potential_review", "historical_references")
BUDGET = 24_000
SUJET = "SAME_NOTIONS"
COUPON = "def apply(coupon):\n    return coupon\n"
REMISE = "\nRéduction, coupon et promotion.\n"
Arbre = dict[str, str | bytes]
Rapport = dict[str, Any]


def poids(valeur: Any) -> int:
    return len(json.dumps(valeur, ensure_ascii=False).encode())


def poser(racine: Path, arbre: Arbre) -> Path:
    for chemin, contenu in arbre.items():
        cible = racine / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(contenu.encode() if isinstance(contenu, str) else contenu)
    return racine


def historique(rapport: Rapport, lignes: int, motifs: int) -> dict[str, Any]:
    """Le résumé d'avant G11-6, recopié ici : la référence du comportement à conserver."""
    vus = [{**{k: r[k] for k in ("path", "queue", "impact", "document_state", "reason")},
            "evidence": [{k: e[k] for k in ("impact", "code", "change", "reason", "lines")}
                         for e in r["evidence"][:motifs]],
            "evidence_total": len(r["evidence"])} for r in rapport["impacts"][:lignes]]
    resultat = {**{k: rapport[k] for k in ("schema", "assessment", "mode", "documents_scanned",
                                           "limitations")},
                "impacts": vus,
                "changes": [{**c, **{k: c[k][:lignes] for k in LISTES}}
                            for c in rapport["changes"][:lignes]],
                "moves": rapport["moves"][:lignes],
                "documents_not_read": rapport["documents_not_read"][:lignes],
                "changes_not_requested": rapport["changes_not_requested"][:lignes],
                "coverage": {k: v for k, v in rapport["coverage"].items() if k not in (
                    "documents", "historical_documents", "folders_not_entered")},
                "totals": {k: len(rapport[k]) for k in (
                    "impacts", "changes", "moves", "documents_not_read",
                    "changes_not_requested")}}
    resultat["shortened"] = any(
        resultat["totals"][k] > lignes for k in resultat["totals"]) or any(
        len(r["evidence"]) > motifs for r in rapport["impacts"]) or any(
        len(c[k]) > lignes for c in rapport["changes"] for k in LISTES)
    return resultat


def ancien(rapport: Rapport, budget: int) -> dict[str, Any] | None:
    return next((r for palier in PALIERS
                 if poids(r := historique(rapport, *palier)) <= budget), None)


def garde_tout(court: dict[str, Any], temoin: dict[str, Any], rapport: Rapport,
               budget: int) -> None:
    """Tout ce que montrait le témoin est encore là, les totaux sont vrais, le budget tenu."""
    assert poids(court) <= budget
    vus = {r["path"]: r for r in court["impacts"]}
    entiers = {r["path"]: r for r in rapport["impacts"]}
    for attendu in temoin["impacts"]:
        ligne = vus[attendu["path"]]
        assert all(e in ligne["evidence"] for e in attendu["evidence"])
        assert ligne["queue"] in (attendu["queue"], "NOW")
        if ligne["evidence"][0]["code"] != SUJET:
            assert (ligne["impact"], ligne["reason"]) == (attendu["impact"], attendu["reason"])
    for ligne in court["impacts"]:
        entier = entiers[ligne["path"]]
        assert ligne["evidence_total"] == len(entier["evidence"])
        assert ligne["queue"] == entier["queue"]
        assert ligne["reason"] == ligne["evidence"][0]["reason"]
    assert [r["path"] for r in court["impacts"]] == [
        r["path"] for r in rapport["impacts"] if r["path"] in vus]
    assert len(court["changes"]) == len(temoin["changes"])
    for change, avant in zip(court["changes"], temoin["changes"], strict=True):
        assert change["changed"] == avant["changed"] and avant["note"] in change["note"]
        for liste in LISTES:
            assert all(x in change[liste] for x in avant[liste])
        # Une page rapprochée n'est citée ici que si le résumé montre pourquoi.
        for page in change["potential_review"]:
            if page not in avant["potential_review"]:
                assert any(e["code"] == SUJET and e["change"] == change["changed"]
                           for e in vus[page["path"]]["evidence"])
    for cle in ("moves", "documents_not_read", "changes_not_requested"):
        assert court[cle] == temoin[cle]
    assert court["totals"]["impacts"] == len(rapport["impacts"])
    complet = historique(rapport, 10**6, 10**6)
    if not court["shortened"]:
        assert court == complet
    assert set(temoin["limitations"]) <= set(court["limitations"])


def deux(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, avant: Arbre, apres: Arbre,
         **options: Any) -> tuple[Rapport, Rapport]:
    un, trois = poser(tmp_path / "avant", avant), poser(tmp_path / "apres", {**avant, **apres})
    rapport = inspect(trois, before=un, **options)
    with monkeypatch.context() as coupe:
        coupe.setattr(document_impact._Analysis, "same_notions", lambda *a: None)
        temoin = inspect(trois, before=un, **options)
    assert SUJET not in json.dumps(temoin)
    return rapport, temoin


def tous_budgets(rapport: Rapport, temoin: Rapport) -> list[int]:
    """Autour de chaque palier, à l'octet près, et entre les paliers."""
    tailles = [poids(historique(temoin, *palier)) for palier in PALIERS]
    pleine = poids(historique(rapport, *PALIERS[0]))
    bords = {t + d for t in {*tailles, pleine} for d in (-1, 0, 1, 2, 3, 4, 5, 60, 150, 400)}
    return sorted(b for b in bords | {BUDGET} if b >= min(tailles))


def verifie(rapport: Rapport, temoin: Rapport, budgets: list[int] | None = None) -> None:
    copie = copy.deepcopy(rapport)
    for budget in budgets or tous_budgets(rapport, temoin):
        attendu = ancien(temoin, budget)
        assert attendu is not None
        # Sans rapprochement, rien ne change : même contenu, même ordre des clés.
        assert json.dumps(brief(temoin, budget)) == json.dumps(attendu)
        garde_tout(brief(rapport, budget), attendu, rapport, budget)
    assert rapport == copie


def regles(source: str, pages: list[str]) -> str:
    """Au plus vingt pages par règle."""
    return json.dumps({"schema": 1, "checks": [
        {"id": f"r{i // 20}", "kind": "review", "when": [source], "review": pages[i:i + 20],
         "strict": True} for i in range(0, len(pages), 20)]})


def obligations(nombre: int, nom: str = "x" * 80) -> tuple[Arbre, Arbre, list[str]]:
    pages = [f"docs/{nom}z{i:03}.md" for i in range(nombre)]
    avant: Arbre = {"app/first.py": "x=1\n", CONTRAT: regles("app/first.py", pages),
                    **{p: "# Guide\n\nProcédure propre au composant.\n" for p in pages}}
    avant[pages[0]] = f"# Guide\n\nProcédure propre au composant.\n{REMISE}"
    return avant, {"app/first.py": "x=2\n", "app/zone.py": COUPON}, pages


def test_t01_quarante_obligations_restent_visibles(tmp_path: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, pages = obligations(40)
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    court = brief(rapport)
    assert SUJET in json.dumps(rapport)
    assert {r["path"] for r in court["impacts"]} == set(pages)
    assert court["shortened"] and poids(court) <= BUDGET
    verifie(rapport, temoin)


FORTS: dict[str, tuple[Arbre, Arbre, dict[str, Any], str]] = {
    # poids : (avant, après, options, code établi attendu sur docs/a.md)
    "CONTRADICTION": ({"app/vieux.py": "y = 1\n",
                       "docs/a.md": f"# A\n\n[code](../app/vieux.py)\n{REMISE}"},
                      {"docs/autre.md": "# Autre\n"}, {}, "BROKEN_REFERENCE"),
    "DECLARED": ({"app/first.py": "x=1\n", CONTRAT: regles("app/first.py", ["docs/a.md"]),
                  "docs/a.md": f"# A\n{REMISE}"}, {"app/first.py": "x=2\n"}, {}, "REVIEW_RULE"),
    "STRONG": ({"Makefile": "build:\n\tx\n\ntest:\n\tx\n",
                "docs/a.md": f"# A\n\n`make build`\n{REMISE}"},
               {"Makefile": "test:\n\tx\n"}, {}, "RETIRED_COMMAND"),
    "MEDIUM": ({"app/first.py": "x=1\n", "docs/a.md": f"# A\n\nVoir `app/first.py`.\n{REMISE}"},
               {"app/first.py": "x=2\n"}, {}, "CITES_CHANGED_FILE"),
}


@pytest.mark.parametrize("force", FORTS)
def test_t02_a_t05_une_page_qui_cumule_garde_son_indice(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, force: str) -> None:
    avant, apres, options, code = FORTS[force]
    avant = {"docs/b.md": "# B\n\nRideau.\n", "docs/c.md": "# C\n\nSalle.\n", **avant}
    apres = {**apres, "app/zone.py": COUPON}
    if force == "CONTRADICTION":
        poser(tmp_path / "avant", avant)
        poser(tmp_path / "apres", {**avant, **apres})
        (tmp_path / "apres/app/vieux.py").unlink()
        avant_dossier, apres_dossier = tmp_path / "avant", tmp_path / "apres"
        rapport = inspect(apres_dossier, before=avant_dossier)
        with monkeypatch.context() as coupe:
            coupe.setattr(document_impact._Analysis, "same_notions", lambda *a: None)
            temoin = inspect(apres_dossier, before=avant_dossier)
    else:
        rapport, temoin = deux(tmp_path, monkeypatch, avant, apres, **options)
    (page,) = [r for r in rapport["impacts"] if r["path"] == "docs/a.md"]
    assert {e["code"] for e in page["evidence"]} >= {code, SUJET}
    assert page["weight"] == force and page["queue"] == "NOW"
    for budget in tous_budgets(rapport, temoin):
        (vue,) = [r for r in brief(rapport, budget)["impacts"] if r["path"] == "docs/a.md"]
        assert vue["evidence"][0]["code"] == code and vue["reason"] == page["reason"]
    verifie(rapport, temoin)


def faibles(nombre: int) -> tuple[Arbre, Arbre]:
    """Une valeur citée presque partout ne donne que des indices faibles."""
    avant: Arbre = {"conf/port.yaml": "port: 8123\n",
                    **{f"docs/f{i:03}.md": f"# Page {i}\n\nLe port est 8123.\n"
                       for i in range(nombre)}}
    avant[f"docs/f{nombre - 1:03}.md"] = f"# Page\n\nLe port est 8123.\n{REMISE}"
    return avant, {"conf/port.yaml": "port: 9123\n", "app/zone.py": COUPON}


@pytest.mark.parametrize("nombre", [20, 59, 60, 61, 100])
def test_t06_un_indice_faible_n_est_pas_evince(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nombre: int) -> None:
    rapport, temoin = deux(tmp_path, monkeypatch, *faibles(nombre))
    (page,) = [r for r in rapport["impacts"] if any(e["code"] == SUJET for e in r["evidence"])]
    assert {e["weight"] for e in page["evidence"]} == {"WEAK", "MEDIUM"}
    assert {r["weight"] for r in temoin["impacts"]} == {"WEAK"}
    verifie(rapport, temoin)


SUJETS = {"coupon": "réduction", "refund": "remboursement", "retry": "nouvel essai",
          "invoice": "facture", "backup": "sauvegarde", "training": "formation",
          "currency": "devise"}


def melange(graine: int) -> tuple[Arbre, Arbre, dict[str, Any]]:
    """Toutes les sortes d'indices, noms longs, accents, et de 3 à 150 pages."""
    hasard = random.Random(graine)
    nombre = hasard.choice((3, 9, 10, 25, 60, 99, 150))
    nom = hasard.choice(("p", "é" * 40, "x" * 80, "日本語" * 8, "😀" * 10))
    pages = [f"docs/{nom}{i:03}.md" for i in range(nombre)]
    avant: Arbre = {
        p: f"# Page {i}\n\n{hasard.choice(['', 'Voir `app/cite.py`.', 'Port 8123.'])}\n\n"
           f"{hasard.choice(['Rideau.', *SUJETS.values()])} {hasard.choice(['', 'Salle.'])}\n\n"
           f"{hasard.choice(['', '`make build`', '`make build` puis `make fill`'])}\n"
        for i, p in enumerate(pages)}
    regle = hasard.sample(pages, hasard.randint(0, min(nombre, 45)))
    avant |= {"app/first.py": "x=1\n", "app/cite.py": "y=1\n", "conf/port.yaml": "port: 8123\n",
              "Makefile": "build:\n\tx\n\nfill:\n\tx\n"}
    if regle:
        avant[CONTRAT] = regles("app/first.py", regle)
    apres: Arbre = {"app/first.py": "x=2\n", "app/cite.py": "y=2\n",
                    "conf/port.yaml": "port: 9123\n", "Makefile": "fill:\n\tx\n"}
    apres |= {f"app/{nom}/{s}.py": f"def {s}(value):\n    return value\n"
              for s in hasard.sample(sorted(SUJETS), hasard.randint(1, 6))}
    if graine % 3 == 0:
        apres |= {f"app/lot/{i}.py": b"\xff\xfe" for i in range(12)}
    ensemble = hasard.sample(pages, min(8, nombre))
    return avant, apres, {"history": {"state": "COMPLETE", "commits": [
        ["app/first.py", *ensemble]] * 3 + [[f"m/{i}.a", f"m/{i}.b"] for i in range(4)]}}


@pytest.mark.parametrize("graine", range(40))
def test_t07_t10_t18_avec_et_sans_dernier_recours(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, graine: int) -> None:
    avant, apres, options = melange(graine)
    verifie(*deux(tmp_path, monkeypatch, avant, apres, **options))


def test_le_melange_couvre_les_cas_utiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans quoi les essais au hasard ne prouveraient rien."""
    vus: set[str] = set()
    for graine in range(40):
        avant, apres, options = melange(graine)
        rapport, _ = deux(tmp_path / str(graine), monkeypatch, avant, apres, **options)
        for ligne in rapport["impacts"]:
            sortes = {e["weight"] for e in ligne["evidence"] if e["code"] != SUJET}
            if len(sortes) != len({e["weight"] for e in ligne["evidence"]}) or any(
                    e["code"] == SUJET for e in ligne["evidence"]):
                vus |= {f"{s}+sujet" for s in sortes} or {"sujet seul"}
    assert vus >= {"sujet seul", "WEAK+sujet", "MEDIUM+sujet", "STRONG+sujet", "DECLARED+sujet"}


@pytest.mark.parametrize("nombre", [36, 38, 40, 41, 42, 45])
def test_t08_autour_du_budget_de_production(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nombre: int) -> None:
    avant, apres, pages = obligations(nombre)
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    attendu = ancien(temoin, BUDGET)
    assert attendu is not None
    assert len(brief(rapport)["impacts"]) == len(attendu["impacts"])
    garde_tout(brief(rapport), attendu, rapport, BUDGET)


def test_t09_chaque_octet_entre_deux_paliers(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, _ = obligations(33, "é" * 20)
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    petit, grand = (poids(historique(temoin, *PALIERS[n])) for n in (1, 0))
    verifie(rapport, temoin, [*range(petit, grand + 900, 37), *range(grand - 3, grand + 8)])


@pytest.mark.parametrize("nombre", [9, 10, 99, 100])
def test_un_total_plus_long_d_un_chiffre_ne_coute_rien(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nombre: int) -> None:
    """9 pages deviennent 10 : un octet de plus dans les totaux, au budget exact."""
    avant, apres, pages = obligations(nombre, "p")
    avant[pages[0]] = "# Guide\n\nProcédure.\n"
    avant["docs/seule.md"] = f"# Seule\n{REMISE}"
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    assert len(rapport["impacts"]) == nombre + 1
    verifie(rapport, temoin)
    if nombre == 99:  # déjà raccourci sans rapprochement : l'octet de plus se prend ailleurs
        juste = poids(historique(temoin, *PALIERS[1]))
        court = brief(rapport, juste)
        assert "other_files" not in court["coverage"] and court["totals"]["impacts"] == 100
        assert "other_files" in brief(rapport, juste + 1)["coverage"]


def test_t11_trop_de_consequences_reduites_comme_avant(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, _ = obligations(180)
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    court, attendu = brief(rapport), ancien(temoin, BUDGET)
    assert attendu is not None and attendu["shortened"] and court["shortened"]
    assert [r["path"] for r in court["impacts"]] == [r["path"] for r in attendu["impacts"]]
    assert court["totals"]["impacts"] == 180
    verifie(rapport, temoin)
    with pytest.raises(ValueError, match="trop long"):
        brief(rapport, 10)


def test_t12_seulement_des_rapprochements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    avant: Arbre = {f"docs/p{i}.md": f"# Page {i}\n\nAbout {s} here.\n"
                    for i, s in enumerate(SUJETS)}
    apres: Arbre = {f"app/m{i}.py": f"def {s}(value):\n    return value\n"
                    for i, s in enumerate(SUJETS)}
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    assert not temoin["impacts"] and len(rapport["impacts"]) == 3
    court = brief(rapport)
    assert len(court["impacts"]) == 3 and court["shortened"] is False
    # Quand la place manque, les premiers restent : pas tout ou rien.
    vide = poids(historique(temoin, *PALIERS[0]))
    nombres = [len(brief(rapport, b)["impacts"]) for b in range(vide, poids(court) + 1, 50)]
    assert nombres == sorted(nombres) and {0, 1, 2} <= set(nombres)
    verifie(rapport, temoin)


def test_t14_de_nombreuses_references_facultatives(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, _ = obligations(30)
    sources = [f"app/{'s' * 60}{i:02}.py" for i in range(18)]
    regle = json.loads(str(avant[CONTRAT]))
    for ligne in regle["checks"]:
        ligne["when"] = ["app/first.py", "app/s*"]
    avant[CONTRAT] = json.dumps(regle)
    apres |= {s: "valeur = 1\n" for s in sources}
    apres |= {f"app/{s}.py": f"def {s}(value):\n    return value\n" for s in SUJETS}
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    assert sum(len(c["potential_review"]) for c in rapport["changes"]) > 500
    verifie(rapport, temoin)


def test_t15_les_limites_et_les_notes_sont_facultatives(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, pages = obligations(38)
    apres |= {f"app/lot{i:02}.py": COUPON if i % 2 else b"\xff\xfe" for i in range(20)}
    monkeypatch.setattr(document_impact, "MAX_COMPARISONS", 0)
    rapport, temoin = deux(tmp_path, monkeypatch, avant, apres)
    notes = [c["note"] for c in rapport["changes"]]
    assert sum("recherche par sujet incomplète" in n for n in notes) >= 10
    assert sum("contenu non comparé" in n for n in notes) == 10
    assert not any(c["note"] for c in temoin["changes"])
    verifie(rapport, temoin)
    # Tant qu'il y a la place, la limite est dite ; sinon le résumé se dit raccourci.
    for budget in tous_budgets(rapport, temoin):
        court = brief(rapport, budget)
        assert court["shortened"] or rapport["limitations"] == court["limitations"]


def test_t16_meme_resultat_et_rapport_intact(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    avant, apres, options = melange(4)
    rapport, _ = deux(tmp_path, monkeypatch, avant, apres, **options)
    copie = json.dumps(rapport)
    resumes = {json.dumps(brief(rapport, b)) for b in (BUDGET,) * 3}
    assert len(resumes) == 1 and json.dumps(rapport) == copie


def test_t17_depuis_l_outil_des_agents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clawfedora.agent_tools import invoke
    from clawfedora.agents import deploy_workspaces

    deploy_workspaces(ROOT, tmp_path)
    role = "ingenieur-devops"
    atelier = tmp_path / "workspaces" / role
    avant, apres, pages = obligations(40)
    poser(atelier / "avant", avant)
    poser(atelier / "apres", {**avant, **apres})
    court = invoke(tmp_path, role, atelier, "clawfedora_impact",
                   {"scope": "apres", "base_scope": "avant"})
    assert {r["path"] for r in court["impacts"]} == set(pages)
    assert all(r["queue"] == "NOW" and r["impact"] == "DECLARED" for r in court["impacts"])
    assert poids(court) <= BUDGET and court["shortened"]
    assert court == brief(inspect(atelier / "apres", before=atelier / "avant"))
