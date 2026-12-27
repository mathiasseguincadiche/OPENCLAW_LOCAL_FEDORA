"""Bounded, deterministic helpers for agent proposals; never execute proposed code."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import yaml

from clawfedora import browser_rehearsal, github_worker_audit, notion_worker_audit
from clawfedora.ci_reports import summarize
from clawfedora.core_config import AGENT_IDS
from clawfedora.diagram_cards import compose_cards
from clawfedora.diagram_edges import position_labels
from clawfedora.diagram_layouts import style_and_arrange
from clawfedora.diagram_pictograms import add_pictograms
from clawfedora.diagram_publication import annotate, publication_check, readability
from clawfedora.diagram_review import inspect_page
from clawfedora.diagram_routing import avoid_nodes, route_inline_nested
from clawfedora.diagram_visual import configure_visual, target_readability
from clawfedora.document_impact import brief as brief_impact
from clawfedora.document_impact import inspect as inspect_impact
from clawfedora.document_review import inspect_document
from clawfedora.drawio import decorate_page, export_page_svg, inspect_diagram, multi_view_diagram
from clawfedora.file_artifacts import formats, produce
from clawfedora.project_common import assert_no_symlinks, read_json
from clawfedora.specialist_tools import FORMATS, available, lint, receipt

TOOL_ROLES = {
    "clawfedora_artifact": set(AGENT_IDS),
    "clawfedora_notion_inventory": set(AGENT_IDS),
    notion_worker_audit.TOOL: set(notion_worker_audit.ROLES),
    github_worker_audit.TOOL: set(github_worker_audit.ROLES),
    "clawfedora_notion_studio_check": {
        "architecte-solutions", "redacteur-pedagogique", "auditeur-qualite",
    },
    "clawfedora_search": set(AGENT_IDS),
    "clawfedora_outline": set(AGENT_IDS),
    "clawfedora_diagram": {"architecte-solutions"},
    "clawfedora_drawio_catalog": {"architecte-solutions"},
    "clawfedora_lab_request": {"ingenieur-devops"},
    browser_rehearsal.PROPOSAL_TOOL: set(browser_rehearsal.PROPOSAL_ROLES),
    "clawfedora_sandbox_validate": {"ingenieur-devops"},
    "clawfedora_sandbox_iterate": {"ingenieur-devops"},
    "clawfedora_doc_links": {"redacteur-pedagogique", "auditeur-qualite"},
    "clawfedora_impact": {"chef-operations", "architecte-solutions", "ingenieur-devops",
                         "redacteur-pedagogique", "auditeur-qualite"},
    "clawfedora_doc_review": {"redacteur-pedagogique", "auditeur-qualite"},
    "clawfedora_check": {"ingenieur-devops", "ingenieur-securite", "auditeur-qualite"},
    "clawfedora_lint": set(FORMATS),
    "clawfedora_tool_status": set(AGENT_IDS),
    # G05-T3: offered only in a session a person bound to a project (session_projects).
    "clawfedora_project": set(AGENT_IDS),
    "clawfedora_ci_report": set(AGENT_IDS),
}
OUTLINES = {
    "chef-operations": {
        "brief": [
            "Besoin OPS",
            "Acquis et difficulté",
            "Décision attendue du spécialiste",
            "Livrable et preuve",
            "Décision de l’opérateur et prochaine pratique",
        ],
        "handover": [
            "Service reçu et fonction métier",
            "Sources, version, artefact immuable et empreintes",
            "Topologie, dépendances, ports, identités et stockage",
            "Démarrage, surveillance, sauvegarde et restauration",
            "Conditions d'échec, diagnostic et retour arrière",
            "Réception sur cible, preuves et validation humaine",
        ],
        # V26 project memory and lot report: framing, never a substitute for STATUS.md.
        "project_sheet": [
            "En deux phrases : service, utilisateurs, démonstration finale",
            "Buts : service, apprentissage, vitrine",
            "Fourni ou assisté / à réaliser personnellement",
            "Décisions prises, raison et date",
            "Contraintes, supports et sources de vérité",
            "Conventions et renvoi vers STATUS.md",
            "Hypothèses, questions ouvertes et liens vérifiés",
        ],
        "lot_report": [
            "Source, révision et périmètre autorisé",
            "Fait et vérifié : méthode et résultat observé",
            "Fait, non vérifié : raison",
            "Pas fait, préservé sans changement",
            "Supports concernés et synchronisation",
            "Décisions à prendre et prochaine étape observable",
        ],
    },
    "expert-recherche": {
        "sources": [
            "Question et version installée",
            "Source, version, section lue et date",
            "Fichier, ligne et révision",
            "Conséquence et incertitude",
        ]
    },
    "architecte-solutions": {
        "adr": [
            "Problème et contexte",
            "Choix et pourquoi",
            "Comment ça fonctionne et place dans l'architecture",
            "Alternatives écartées, compromis et limites",
            "Quand choisir autrement et risques",
            "Vérifier que ça marche et preuve attendue",
            "En cas de panne : premier diagnostic",
        ],
        "service_contract": [
            "Fonction applicative et responsabilités d'exploitation",
            "Architecture actuelle et cible : ne pas les confondre",
            "Flux, ports, frontières, secrets et états",
            "Observabilité, dépendances et persistance",
            "Alternatives, limites, pannes et récupération",
            "Critères de réception à faire vérifier par le DevOps",
        ],
        "diagram_sheet": [
            "Question, famille et diffusion publique ou privée",
            "Lecteurs, support, largeur réelle et profondeur",
            "Éléments et flux, chacun avec sa source et son statut",
            "Composition retenue et composition écartée",
            "Valeurs à confirmer et limites",
            "Recette en cinq volets et preuve de rendu",
        ],
    },
    "ingenieur-devops": {
        "runbook": [
            "But, cible et autorisation",
            "Avant de commencer : prérequis, vérifications, état initial, sauvegarde",
            "Étapes : machine, utilisateur, commande, résultat attendu, arrêt si échec",
            "Point de non-retour annoncé avant l'étape",
            "Vérifier : résultat technique puis résultat utile",
            "En cas de problème : symptôme, cause probable, action sûre",
            "Revenir en arrière et preuve datée",
        ],
        "incident": ["Symptômes", "Impact", "Diagnostic", "Correction", "Validation", "Prévention"],
        "operations_acceptance": [
            "Cible isolée et accord de l'opérateur",
            "État initial, version et configuration",
            "Scénario de panne, répétition ou restauration",
            "Observation attendue, journaux et métriques",
            "Seuil d'arrêt, rollback et reprise",
            "Preuves datées, limites et réception humaine",
        ],
    },
    "ingenieur-securite": {
        "threats": [
            "Actif et version",
            "Constat et preuve expurgée",
            "Correction minimale",
            "Test après correction",
            "Risque résiduel",
        ]
    },
    "auditeur-qualite": {
        "audit": [
            "Critère",
            "Référence contrôlée, cible et révision",
            "Portée",
            "Verdict",
            "Contrôle manquant",
        ],
        "reader_review": [
            "Source, SHA et périmètre réellement consulté",
            "Découverte : trouver le but et commencer",
            "Apprentissage : suivre les prérequis et contrôles",
            "Recherche : retrouver une information ciblée",
            "Analyse experte : choix, limites et preuves",
            "Défauts prouvés, risques et améliorations proportionnées",
            "Verdict par critère, limites et droit de s'arrêter",
        ],
        "evaluation": [
            "Périmètre examiné et non examiné, révision",
            "Quatre situations de consultation",
            "Grille : Atteint, Partiel, Non atteint, Non évaluable, avec preuve",
            "Points forts à préserver",
            "Améliorations par priorité : Nécessaire, Forte valeur, Facultative",
            "Verdict : Prêt, Prêt après corrections nécessaires, À reprendre",
        ],
    },
    "redacteur-pedagogique": {
        "guide": [
            "Le problème",
            "Le mécanisme",
            "Un petit exemple expliqué",
            "Où commencer et action à essayer",
            "Signe de réussite et premier écart",
            "Diagnostic et retour arrière",
            "Rendu du document et des illustrations si exportés",
        ],
        "github_readme": [
            "Titre, accroche et accès rapides", "Mon rôle et état réel, avant le grand visuel",
            "Ce que montre ce projet : état, réalisation, où l'examiner",
            "Architecture publique, résumé et pourquoi ces choix",
            "Démarrer vérifiable et documentation par besoin",
            "Contribuer, licence, provenance et preuves",
        ],
        "course_card": [
            "Objectif, durée, progression et prérequis",
            "En bref : cinq lignes au plus",
            "1. Le problème", "2. Comment ça marche et sous le capot",
            "3. Un exemple complet sur un autre cas",
            "4. Préparer : vérifications et installation conditionnelle",
            "5. À toi de jouer : état voulu, livrable, trois indices",
            "6. Vérifier", "7. Erreurs fréquentes",
            "8. Ce que tu dois savoir expliquer", "9. Et ailleurs ? et suivi des preuves",
        ],
        "notion_wiki": [
            "Accueil, objectif et état réel", "Comprendre et préparer les outils",
            "Pratiquer, suivre, ressources", "Navigation native et conservation",
            "Preuves et réception visuelle",
        ],
        "explanation": [
            "Idée principale",
            "Lien avec les acquis et vocabulaire utile",
            "Pourquoi ce choix",
            "Limites",
            "Exemple et prochaine action utile",
        ],
    },
}


def _workspace(runtime: Path, role: str, workspace: Path) -> Path:
    if role not in AGENT_IDS:
        raise ValueError("rôle inconnu")
    expected = runtime / "workspaces" / role
    for parent in (runtime, runtime / "workspaces", expected, workspace):
        if parent.is_symlink():
            raise ValueError("workspace lié interdit")
    if workspace.resolve() != expected.resolve():
        raise ValueError("workspace hors rôle")
    marker = expected / ".openclaw-fedora-managed"
    if marker.is_symlink() or read_json(marker).get("agent_id") != role:
        raise ValueError("workspace non géré")
    return expected


def _search(workspace: Path, data: dict[str, Any]) -> dict[str, Any]:
    scope = str(data.get("scope", "."))
    if Path(scope).is_absolute() or ".." in Path(scope).parts:
        raise ValueError("scope relatif au snapshot requis")
    root = workspace / scope
    if not root.is_dir() or not root.resolve().is_relative_to(workspace.resolve()):
        raise ValueError("scope hors workspace")
    assert_no_symlinks(root, label="recherche")
    words = str(data.get("query", "")).lower().split()
    if not words or len(words) > 12:
        raise ValueError("requête courte requise")
    hits: list[dict[str, Any]] = []
    scanned = 0
    budget = 2_000_000
    revision = None
    for ancestor in (root, *root.parents):
        if ancestor == workspace:
            break
        stamp = ancestor / "context/source-revision.json"
        if stamp.is_file() and not stamp.is_symlink():
            revision = read_json(stamp)
            break
    extensions = {".md", ".txt", ".json", ".yaml", ".yml", ".tf", ".hcl", ".sh",
                  ".bash", ".py", ".ini", ".toml", ".conf", ".j2", ".service", ".sql"}
    paths = root.iterdir() if root == workspace else root.rglob("*")
    for path in sorted(paths):
        if scanned >= 200 or budget <= 0:
            break
        if not path.is_file() or (path.suffix.lower() not in extensions
                                  and path.name not in {"Dockerfile", "Containerfile"}):
            continue
        scanned += 1
        if path.stat().st_size > min(128_000, budget):
            continue
        budget -= path.stat().st_size
        raw = path.read_bytes()
        content = raw.decode("utf-8", errors="replace")
        for number, line in enumerate(content.splitlines(), 1):
            if any(word in line.lower() for word in words):
                hits.append(
                    {
                        "path": path.relative_to(workspace).as_posix(),
                        "line": number,
                        "snapshot_revision": revision,
                        "file_sha256": hashlib.sha256(raw).hexdigest(),
                        "text": line[:800],
                    }
                )
                if len(hits) == 4:
                    return {"hits": hits, "scanned": scanned, "bounded": True}
    return {"hits": hits, "scanned": scanned, "bounded": True}


def diagram(data: dict[str, Any]) -> dict[str, Any]:
    """Render native editable Draw.io cells and an inert preview from the same graph."""
    if "catalog_selections" in data:
        raise ValueError("sélection catalogue réservée à l’outil géré")
    nodes, edges = data.get("nodes"), data.get("edges", [])
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 8:
        raise ValueError("1 à 8 nœuds requis")
    if not isinstance(edges, list) or len(edges) > 12:
        raise ValueError("12 liens maximum")
    labels = nodes
    if any(not isinstance(label, str) or not label.strip() or len(label) > 60 for label in labels):
        raise ValueError("libellés courts requis")
    for edge in edges:
        if (not isinstance(edge, list) or len(edge) != 2
                or any(type(i) is not int or not 0 <= i < len(labels) for i in edge)):
            raise ValueError("liens [index source, index destination] requis")
    views = data.get("views", [])
    if not isinstance(views, list) or len(views) > 7 or any(
        not isinstance(view, dict) for view in views
    ):
        raise ValueError("jusqu'à 7 vues additionnelles Draw.io requises")
    document = ET.fromstring(multi_view_diagram(labels, edges, views))
    pages = document.findall("diagram")
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 60 or not title.isprintable():
            raise ValueError("titre de vue invalide")
        pages[0].set("name", title)
    layouts = []
    publication = []
    for page, view in zip(pages, [data, *views], strict=True):
        configure_visual(page, view)
        icons = view.get("technical_pictograms", False)
        if type(icons) is not bool or (icons and view.get("layout") == "cards"):
            raise ValueError("Draw.io: technical_pictograms booléen réservé aux vues techniques")
        nested = view.get("layout") == "nested"
        orientation = view.get("nested_orientation")
        if "nested_orientation" in view and (
            not nested or orientation != "vertical" or view.get("visual_profile") != "refined"
        ):
            raise ValueError("Draw.io: nested_orientation=vertical exige nested et refined")
        if "boundary_style" in view and (
            not nested or view.get("boundary_style") != "banded"
            or view.get("visual_profile") != "refined"
        ):
            raise ValueError("Draw.io: boundary_style=banded exige nested et refined")
        label_mode = view.get("edge_label_mode", "numbered")
        if label_mode not in ("numbered", "inline"):
            raise ValueError("Draw.io: edge_label_mode numbered ou inline")
        if not nested and "boundary_paths" in view:
            raise ValueError("Draw.io: boundary_paths exige layout=nested")
        if nested and "boundaries" in view:
            raise ValueError("Draw.io: choisir boundary_paths sans boundaries")
        if view.get("layout") == "cards":
            if label_mode != "numbered":
                raise ValueError("Draw.io: cards ne porte pas de libellés de flux")
            compose_cards(page, view)
            layouts.append("cards")
        else:
            if "cards" in view or "card_columns" in view:
                raise ValueError("Draw.io: cards et card_columns exigent layout=cards")
            decorate_page(page, view)
            layouts.append(style_and_arrange(page, view))
            default_routing = "smart" if orientation == "vertical" else (
                "avoid" if nested else "legacy"
            )
            routing = view.get("routing", default_routing)
            if routing not in ("legacy", "avoid", "smart"):
                raise ValueError("Draw.io: routing legacy, avoid ou smart")
            if routing == "smart" and nested and label_mode == "inline":
                route_inline_nested(page)
            else:
                if routing in ("avoid", "smart"):
                    avoid_nodes(page, smart=routing == "smart")
                if label_mode == "inline":
                    position_labels(page)
            if icons:
                add_pictograms(page)
            annotate(page, view)
        report = publication_check(page, view)
        if report["audience"] != "NOT_DECLARED":
            page.set("clawfedoraAudience", report["audience"])
        publication.append(report)
    if any(item["audience"] == "public" for item in publication) and any(
        item["audience"] == "private" or item["private_markers"] for item in publication
    ):
        raise ValueError("Draw.io: séparer les vues publiques et privées en fichiers distincts")
    drawio = ET.tostring(document, encoding="unicode")
    inspect_diagram(drawio)
    exports = [(page.attrib["name"], export_page_svg(page))
               for page in ET.fromstring(drawio).findall("diagram")]
    for page, report, (_name, svg) in zip(pages, publication, exports, strict=True):
        report["readability"] = readability(svg)
        if target := target_readability(page, svg):
            report["target_readability"] = target
        if page.get("clawfedoraTheme"):
            report["svg_theme"] = page.get("clawfedoraTheme")
        if page.get("clawfedoraAltDescription"):
            report["custom_text_alternative"] = True
    return {
        "drawio": drawio, "views_generated": len(exports), "svg_views": exports,
        "compositions": layouts,
        "publication": publication,
        "geometry_review": [inspect_page(page) for page in pages],
        "svg_view": "svg: vue principale uniquement; svg_views couvre toutes les vues",
        "svg": exports[0][1], "renderer": "drawio-xml", "svg_renderer": "clawfedora-svg/1",
        "scope": "export des formes du générateur; rendu dans Draw.io et support final à vérifier",
    }


def check(data: dict[str, Any]) -> dict[str, Any]:
    content, kind = data.get("content"), data.get("format")
    if not isinstance(content, str) or not 0 < len(content.encode()) <= 12000:
        raise ValueError("contenu limité à 12000 octets requis")
    findings: list[str] = []
    try:
        if kind == "json":
            json.loads(content)
        elif kind == "yaml":
            yaml.safe_load(content)
        elif kind == "python":
            ast.parse(content)
        elif kind != "text":
            raise ValueError("format json/yaml/python/text requis")
    except (json.JSONDecodeError, yaml.YAMLError, SyntaxError) as exc:
        findings.append(f"Syntaxe invalide: {str(exc)[:350]}")
    for pattern, warning in {
        "curl |": "vérifier le script téléchargé avant exécution",
        "chmod 777": "droits excessifs",
        "setenforce 0": "désactivation SELinux proposée",
        "0.0.0.0": "écoute réseau globale à justifier",
        "--privileged": "conteneur privilégié à justifier",
        "rm -rf": "suppression récursive à encadrer",
    }.items():
        if pattern in content:
            findings.append(warning)
    return {
        "scope": "statique seulement",
        "runtime_tested": False,
        "format": kind,
        "findings": findings,
        "note": "Aucun code exécuté; absence de finding != sécurité prouvée.",
    }


def _require_active_sandbox_scope(runtime: Path, scope: str) -> None:
    """Only the current worker task may authorize executable laboratory tools."""
    from clawfedora.project_control import progress

    state = progress(runtime)
    expected = "/".join([
        "projects", str(state.get("project_id", "")),
        str(state.get("task_id", "")), str(state.get("session_id", "")),
    ])
    if (
        state.get("active") is not True or state.get("phase") != "running"
        or state.get("role") != "ingenieur-devops"
        or not all(state.get(key) for key in ("project_id", "task_id", "session_id"))
        or scope != expected
    ):
        raise ValueError("Laboratoire réservé au snapshot de la tâche DevOps active")


def invoke(
    runtime: Path, role: str, workspace: Path, tool: str, data: dict[str, Any]
) -> dict[str, Any]:
    root = _workspace(runtime, role, workspace)
    if tool not in TOOL_ROLES or role not in TOOL_ROLES[tool]:
        raise ValueError("outil interdit pour ce rôle")
    if tool == "clawfedora_project":
        raise ValueError("lecture de projet : session OpenClaw rattachée requise")
    if len(json.dumps(data).encode()) > 24000:
        raise ValueError("paramètres trop volumineux")
    if tool == "clawfedora_notion_inventory":
        from clawfedora.notion_premium_tools import inventory

        return inventory(root, data.get("scope"))
    if tool == notion_worker_audit.TOOL:
        return notion_worker_audit.run(runtime, root, role, data)
    if tool == github_worker_audit.TOOL:
        return github_worker_audit.run(runtime, root, role, data)
    if tool == "clawfedora_notion_studio_check":
        from clawfedora.notion_premium_tools import studio_check

        return studio_check(data.get("content"))
    if tool == "clawfedora_artifact":
        scope = data.get("scope")
        if scope is None:
            return produce(root, role, data)
        from clawfedora.managed_document_media import active_pack

        if not isinstance(scope, str):
            raise ValueError("scope média invalide")
        pack = active_pack(runtime, root, role, scope)
        return produce(root, role, data, media_pack=pack, media_scope=scope)
    if tool == "clawfedora_search":
        return _search(root, data)
    if tool == "clawfedora_drawio_catalog":
        from clawfedora.drawio_agent_catalog import run

        return run(runtime, data)
    if tool == "clawfedora_diagram":
        selections = data.get("catalog_selections")
        result = diagram({k: v for k, v in data.items() if k != "catalog_selections"})
        if "catalog_selections" in data:
            from clawfedora.drawio_selection_plan import assess

            result["catalog_selection"] = assess(runtime, result["drawio"], selections)
        svg = result.pop("svg")
        drawio = result.pop("drawio")
        exports = result.pop("svg_views")
        result["receipt"] = receipt(root, tool, result, svg=svg, drawio=drawio)
        references = [{"title": exports[0][0], "reference": result["svg_reference"]}]
        for index, (title, content) in enumerate(exports[1:], 2):
            meta = {"drawio_sha256": result["drawio_sha256"], "page": index, "title": title}
            receipt(root, tool, meta, svg=content)
            references.append({"title": title, "reference": meta["svg_reference"]})
        result["views"] = references
        result["instruction"] = (
            "Sortie .drawio: drawio_reference; aperçu .svg: svg_reference, comme contenus JSON "
            "des chemins attendus. Utiliser views pour les SVG suivants."
        )
        return result
    if tool == "clawfedora_check":
        return check(data)
    if tool == "clawfedora_ci_report":
        if (data.get("format") == "trivy-image"
                and role not in {"ingenieur-securite", "auditeur-qualite"}):
            raise ValueError("rapport Trivy réservé à la sécurité et à l’audit")
        return summarize(data)
    if tool == "clawfedora_sandbox_validate":
        from clawfedora.devops_sandbox import validate_proposal

        scope, validator, files = data.get("scope"), data.get("validator"), data.get("files")
        if (
            not isinstance(scope, str) or not isinstance(validator, str)
            or not isinstance(files, dict)
            or any(not isinstance(k, str) or not isinstance(v, str) for k, v in files.items())
        ):
            raise ValueError("scope, validator et fichiers texte requis")
        _require_active_sandbox_scope(runtime, scope)
        return validate_proposal(runtime, root, scope, validator, files)
    if tool == "clawfedora_sandbox_iterate":
        from clawfedora.devops_iteration import iterate

        scope = data.get("scope")
        operation = data.get("operation")
        revision = data.get("expected_revision")
        validator = data.get("validator")
        validators = data.get("validators")
        files = data.get("files")
        if (not isinstance(scope, str) or not isinstance(operation, str)
                or not isinstance(revision, str) or
                (validator is not None and not isinstance(validator, str)) or
                (validators is not None and not isinstance(validators, list)) or
                (files is not None and
                 (not isinstance(files, dict) or
                  any(not isinstance(k, str) or not isinstance(v, str)
                      for k, v in files.items())))):
            raise ValueError("scope, opération, révision et fichiers texte requis")
        _require_active_sandbox_scope(runtime, scope)
        if validators is None:
            return iterate(runtime, root, scope, operation, revision, validator, files)
        return iterate(
            runtime, root, scope, operation, revision, validator, files, validators=validators,
        )
    if tool == browser_rehearsal.PROPOSAL_TOOL:
        if "operation" in data:
            from clawfedora import browser_worker

            return browser_worker.run(runtime, root, role, data)
        scenario = data.get("scenario")
        if set(data) != {"scenario"} or not isinstance(scenario, str):
            raise ValueError("seul le nom du scénario de recette est accepté")
        return browser_rehearsal.propose(scenario)
    if tool == "clawfedora_lab_request":
        from clawfedora.project_proofs import lab_request

        request = lab_request(data)
        request["receipt"] = receipt(root, tool, request)
        return request
    if tool == "clawfedora_doc_links":
        from clawfedora.document_links import check_links

        return check_links(root, data)
    if tool == "clawfedora_doc_review":
        content, kind = data.get("content"), data.get("kind")
        if not isinstance(content, str) or not isinstance(kind, str):
            raise ValueError("contenu et type documentaire texte requis")
        result = inspect_document(content, kind, data.get("support", "markdown"))
        if "continuity" in data:
            from clawfedora.document_continuity import continuity_review

            result["continuity_review"] = continuity_review(content, data["continuity"])
        if "baseline" in data:
            from clawfedora.document_revision_audit import revision_review

            result["revision_review"] = revision_review(data["baseline"], content)
        return result
    if tool == "clawfedora_impact":
        scope = data.get("scope")
        changed, base = data.get("changed_paths"), data.get("base_scope")
        if not isinstance(changed, list) and (base is None or changed is not None):
            raise ValueError("snapshot relatif et chemins modifiés requis")
        folders = []
        for name in (scope,) if base is None else (scope, base):
            if (not isinstance(name, str) or not name or Path(name).is_absolute()
                    or ".." in Path(name).parts):
                raise ValueError("snapshot relatif et chemins modifiés requis")
            target = root / name
            if not target.is_dir() or not target.resolve().is_relative_to(root.resolve()):
                raise ValueError("snapshot hors workspace")
            assert_no_symlinks(target, label="snapshot documentaire")
            folders.append(target)
        return brief_impact(inspect_impact(
            folders[0], changed, before=folders[1] if base is not None else None))
    if tool == "clawfedora_tool_status":
        return {
            "available": available(),
            "role_tools": sorted(name for name, roles in TOOL_ROLES.items() if role in roles),
            "lint_formats": sorted(FORMATS.get(role, set())),
            "file_formats": formats(role),
            "document_exports": ["pdf", "docx", "odt", "txt", "pptx", "xlsx"],
            "structured_exports": {
                "presentation": "pptx", "workbook": "xlsx", "github-document": "md",
            },
            "structured_print_exports": {"document": ["docx", "pdf", "odt"]},
            "structured_notion_exports": {"notion-wiki": "notion"}
            if role in {"architecte-solutions", "redacteur-pedagogique"} else {},
        }
    if tool == "clawfedora_lint":
        result = lint(role, data)
        result["receipt"] = receipt(root, tool, result)
        return result
    kind = str(data.get("kind", ""))
    if kind not in OUTLINES[role]:
        raise ValueError("type de document interdit pour ce rôle")
    title = str(data.get("title", "Document"))[:120].replace("\n", " ")
    return {
        "kind": kind,
        "outline": "# "
        + title
        + "\n\n"
        + "\n\n".join(
            f"## {section}\n\nÀ compléter avec les sources et preuves observées."
            for section in OUTLINES[role][kind]
        ),
        "scope": "trame, aucune preuve inventée",
        "instruction": "Adapter les rubriques au besoin; exemple expliqué avant une amorce. "
        "Ce plan n’est pas obligatoire pour une réponse courte.",
    }


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(24001)
        if len(raw) > 24000:
            raise ValueError("requête trop volumineuse")
        data = json.loads(raw)
        runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
        value = invoke(runtime, sys.argv[1], Path(sys.argv[2]), sys.argv[3], data)
        print(json.dumps(value, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        print(json.dumps({"error": str(exc)[:350]}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
