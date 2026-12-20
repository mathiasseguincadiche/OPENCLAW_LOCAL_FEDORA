"""Progressive writing through the existing project worker and edition renderer."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from clawfedora import artifact_exchange
from clawfedora import document_assembly as assembly
from clawfedora import document_continuity as continuity
from clawfedora import document_limits as limits
from clawfedora import project_engine as engine
from clawfedora.artifact_exchange import validate_exchange_completeness
from clawfedora.project_common import read_json, validate_task_id


def _line(value: Any, maximum: int) -> str:
    if (not isinstance(value, str) or not value.isprintable()
            or not 1 <= len(value) <= maximum or value != " ".join(value.split())):
        raise ValueError(f"rédaction : texte sur une ligne de 1 à {maximum} caractères")
    return value


def task_json(task: dict[str, Any]) -> str:
    payload = json.dumps(task, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    chapter = task.get("chapter")
    if (
        isinstance(chapter, dict) and "continuity" in chapter
        and len(payload.encode("utf-8")) > limits.CONTINUITY_TASK_BYTES
    ):
        raise ValueError("continuité : tâche JSON trop volumineuse")
    return payload


def _continuity_declarations(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "facts", "terms", "sections", "reviewed_section",
    }:
        raise ValueError("continuité : facts, terms, sections et reviewed_section requis")
    facts = continuity._values(value["facts"])
    terms = continuity._values(value["terms"])
    rows = value["sections"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= continuity.MAX_SECTIONS:
        raise ValueError("continuité : nombre de sections invalide")
    sections: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "depends_on", "facts", "terms"}:
            raise ValueError("continuité : déclaration de section invalide")
        identifier = continuity._key(row["id"])
        if identifier in seen:
            raise ValueError("continuité : section dupliquée")
        dependencies = row["depends_on"]
        if not isinstance(dependencies, list) or len(dependencies) > continuity.MAX_SECTIONS:
            raise ValueError("continuité : dépendances invalides")
        checked = [continuity._key(item) for item in dependencies]
        if len(set(checked)) != len(checked):
            raise ValueError("continuité : dépendance dupliquée")
        for dependency in checked:
            if dependency not in seen:
                raise ValueError(
                    f"continuité : prerequisite_not_preceding {identifier}/{dependency}"
                )
        declared: dict[str, dict[str, str]] = {}
        for label, registry in (("fact", facts), ("term", terms)):
            values = continuity._values(row[label + "s"])
            for key, text in values.items():
                if key not in registry:
                    raise ValueError(
                        f"continuité : {label}_not_in_registry {identifier}/{key}"
                    )
                if text != registry[key]:
                    raise ValueError(
                        f"continuité : {label}_differs_from_registry {identifier}/{key}"
                    )
            declared[label + "s"] = values
        sections.append({"id": identifier, "depends_on": checked, **declared})
        seen.add(identifier)
    current = continuity._key(value["reviewed_section"])
    if current not in seen:
        raise ValueError("continuité : section relue absente")
    return {
        "facts": facts, "terms": terms, "sections": sections,
        "reviewed_section": current,
    }


def _continuity_task_declarations(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "facts", "terms", "current", "order", "reviewed_section",
    }:
        raise ValueError("continuité : déclaration de tâche invalide")
    order = value["order"]
    if not isinstance(order, list) or not 1 <= len(order) <= continuity.MAX_SECTIONS:
        raise ValueError("continuité : ordre des sections invalide")
    identifiers = [continuity._key(identifier) for identifier in order]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("continuité : section dupliquée")
    current = value["current"]
    if not isinstance(current, dict) or set(current) != {
        "id", "depends_on", "facts", "terms",
    }:
        raise ValueError("continuité : déclaration courante invalide")
    identifier = continuity._key(current["id"])
    if identifier != continuity._key(value["reviewed_section"]) or identifier not in identifiers:
        raise ValueError("continuité : section relue absente")
    rows = [
        current if item == identifier else {
            "id": item, "depends_on": [], "facts": {}, "terms": {},
        }
        for item in identifiers
    ]
    return _continuity_declarations({
        "facts": value["facts"],
        "terms": value["terms"],
        "sections": rows,
        "reviewed_section": identifier,
    })


def _brief_continuity(brief: dict[str, Any]) -> dict[str, Any]:
    registry = brief["continuity"]
    if not isinstance(registry, dict) or set(registry) != {"facts", "terms"}:
        raise ValueError("continuité : registres facts et terms requis")
    rows: list[dict[str, Any]] = []
    previous: str | None = None
    for item in brief["sections"]:
        rows.append({
            "id": item["id"],
            "depends_on": item.get("depends_on", [previous] if previous else []),
            "facts": item.get("facts", {}),
            "terms": item.get("terms", {}),
        })
        previous = item["id"]
    return _continuity_declarations({
        "facts": registry["facts"],
        "terms": registry["terms"],
        "sections": rows,
        "reviewed_section": rows[0]["id"],
    })


def compile_brief(brief: Any) -> dict[str, Any]:
    """The operator chooses the outline. No model supplies paths, roles or dependencies."""
    required = {"document_id", "title", "audience", "sections"}
    if not isinstance(brief, dict) or set(brief) not in (required, required | {"continuity"}):
        raise ValueError("rédaction : document_id, title, audience et sections requis")
    enabled = "continuity" in brief
    if not assembly._ID.fullmatch(_line(brief["document_id"], 48)):
        raise ValueError("identifiant du document invalide")
    title = _line(brief["title"], 120)
    audience = _line(brief["audience"], 160)
    sections = brief["sections"]
    if not isinstance(sections, list) or not 1 <= len(sections) <= limits.ASSEMBLY_SECTIONS:
        raise ValueError(f"rédaction : 1 à {limits.ASSEMBLY_SECTIONS} sections")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for number, item in enumerate(sections, 1):
        required_item = {"id", "heading", "objective"}
        optional_item = {"depends_on", "facts", "terms"} if enabled else set()
        if (
            not isinstance(item, dict)
            or not required_item <= set(item)
            or not set(item) <= required_item | optional_item
        ):
            raise ValueError("chapitre : id, heading et objective requis")
        key = _line(item["id"], 48)
        if not assembly._ID.fullmatch(key) or key in seen:
            raise ValueError("identifiant de chapitre invalide ou répété")
        seen.add(key)
        heading = _line(item["heading"], 120)
        objective = _line(item["objective"], 500)
        task_id = validate_task_id("chapitre-" + key)
        tasks.append({
            "id": task_id, "role": "redacteur-pedagogique",
            "role_reason": "Rédiger un chapitre à partir du plan et des sources du projet.",
            "title": heading, "objective": objective,
            "depends_on": [tasks[-1]["id"]] if tasks else [],
            "expected_outputs": [f"deliverables/{task_id}/section.md"],
            "acceptance_criteria": [
                f"Traiter pour {audience} la demande suivante : {objective}",
                "Distinguer faits sourcés, hypothèses et limites. Assurer la transition.",
            ],
            "chapter": {"document": title, "audience": audience, "id": key,
                        "position": number, "total": len(sections)},
        })
    if enabled:
        declared = _brief_continuity(brief)
        for task in tasks:
            identifier = task["chapter"]["id"]
            current = next(
                row for row in declared["sections"] if row["id"] == identifier
            )
            task["chapter"]["continuity"] = {
                "facts": deepcopy(declared["facts"]),
                "terms": deepcopy(declared["terms"]),
                "current": deepcopy(current),
                "order": [row["id"] for row in declared["sections"]],
                "reviewed_section": identifier,
            }
            task_json(task)
    return {"workstreams": [title], "tasks": tasks, "document_draft": brief}


def validate_chapter_binding(
    project: Path, task: dict[str, Any], *, selected_task_id: str | None = None,
) -> None:
    if selected_task_id is not None and task.get("id") != selected_task_id:
        raise ValueError("tâche : fiche divergente de la tâche sélectionnée")
    try:
        record = read_json(project / "context/project_plan.json")
    except (OSError, ValueError) as exc:
        raise ValueError("chapitre : tâche divergente du plan approuvé") from exc
    if "document_draft" not in record:
        if "chapter" not in task:
            return
        raise ValueError("chapitre : tâche divergente du plan approuvé")
    tasks = compile_brief(record["document_draft"])["tasks"]
    expected = next((row for row in tasks if row["id"] == task.get("id")), None)
    if (
        record.get("tasks") != tasks or expected is None
        or any(task.get(key) != value for key, value in expected.items())
        or set(task) - set(expected) - {"approved_revision"}
    ):
        raise ValueError("chapitre : tâche divergente du plan approuvé")


def instructions(task: dict[str, Any]) -> str:
    if "chapter" not in task:
        return ""
    text = (
        "Rédaction progressive : uniquement le chapitre courant, sans sommaire ni export. "
        "Lis le plan context/project_plan.json et la contribution précédente si présente. "
        "Commence par ## suivi du titre exact de la tâche. Sous-titres ### ou plus profonds. "
        "Respecte le public, les termes et les sources. En mode guidé, fournis "
        "uniquement la trame à compléter. Ne recopie pas "
        "les autres. Fournis le Markdown dans files ou utilise clawfedora_artifact "
        "format markdown sans exports puis sa référence @tool-file. "
        f"Maximum {limits.GENERATION_SOURCE_BYTES} octets UTF-8. "
    )
    if "continuity" in task["chapter"]:
        text += (
            "Les registres et prérequis de chapter.continuity sont contraignants : "
            "ne les modifie pas et signale toute contradiction au lieu de choisir "
            "silencieusement. Leur présence ne dispense pas de lire les sources. "
        )
    return text


def check_chapter(task: dict[str, Any], raw: bytes) -> None:
    from clawfedora.document_exports import parse_blocks
    from clawfedora.document_model import Anchors

    if len(raw) > min(limits.GENERATION_SOURCE_BYTES, limits.SECTION_BYTES):
        raise ValueError("chapitre trop long en octets UTF-8, découper le plan")
    key = task["chapter"]["id"]
    text, endings, bom = assembly.normalize(raw, key)
    first, _, body = text.partition("\n")
    if first != "## " + task["title"] or not body.strip():
        raise ValueError("chapitre : titre ## exact et contenu requis")
    blocks = parse_blocks(text, Anchors())
    levels = [kind for kind, _ in blocks if kind in {"h1", "h2"}]
    if levels != ["h2"] or not any(k in {"paragraph", "item", "table", "code", "quote"}
                                   for k, _ in blocks):
        raise ValueError("chapitre : un seul titre ## et du contenu requis")
    assembly.section_check(assembly.Section(
        key, task["expected_outputs"][0], raw, hashlib.sha256(raw).hexdigest(),
        text, hashlib.sha256(text.encode()).hexdigest(), endings, bom,
    ), pdf=False)
    if "continuity" in task["chapter"]:
        _continuity_task_declarations(task["chapter"]["continuity"])


def _validate_contributions(
    repo: Path, project: Path, tasks: list[dict[str, Any]],
) -> None:
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    if ([a["task_id"] for a in assignments] != [t["id"] for t in tasks]
            or not engine.all_tasks_pass(repo, project)
            or validate_exchange_completeness(repo, project)):
        raise ValueError("chapitres non collectés ou différents des contributions enregistrées")


def _continuity_report(
    project: Path, brief: dict[str, Any], tasks: list[dict[str, Any]],
    sections: list[assembly.Section],
) -> dict[str, Any] | None:
    if "continuity" not in brief:
        return None
    declared = _brief_continuity(brief)
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    by_id = {row["task_id"]: row for row in assignments}
    digests: dict[str, str] = {}
    for task in tasks:
        if "continuity" not in task["chapter"]:
            raise ValueError("continuité : déclaration absente d’un chapitre")
        assignment = by_id.get(task["id"])
        attempts = assignment.get("attempts") if assignment else None
        if (
            not assignment
            or assignment.get("status") != "PASS"
            or type(attempts) is not int
            or attempts < 1
        ):
            raise ValueError("continuité : chapitre sans collecte PASS")
        bundle = artifact_exchange._bundle_path(project, task["id"], None, attempts)
        record = read_json(bundle / "manifest.json")
        rows = record.get("files") if isinstance(record, dict) else None
        if not isinstance(rows, list):
            raise ValueError("continuité : reçu de collecte invalide")
        records: dict[str, str] = {}
        for row in rows:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("path"), str)
                or not isinstance(row.get("sha256"), str)
                or row["path"] in records
            ):
                raise ValueError("continuité : reçu de collecte invalide")
            records[row["path"]] = row["sha256"]
        digest = records.get(task["expected_outputs"][0])
        if not isinstance(digest, str) or continuity.DIGEST.fullmatch(digest) is None:
            raise ValueError("continuité : empreinte de collecte absente")
        digests[task["chapter"]["id"]] = digest
    reviews: list[dict[str, Any]] = []
    for task, section in zip(tasks, sections, strict=True):
        manifest = deepcopy(declared)
        manifest["reviewed_section"] = task["chapter"]["id"]
        for row in manifest["sections"]:
            if row["id"] not in digests:
                raise ValueError("continuité : section sans reçu de collecte")
            row["sha256"] = digests[row["id"]]
        report = continuity.continuity_review(section.raw.decode("utf-8"), manifest)
        if report["signal_count"]:
            rules = sorted({row["rule"] for row in report["signals"]})
            raise ValueError(f"continuité : déclarations divergentes {rules}")
        reviews.append({
            "id": task["chapter"]["id"], "content_state": "HASH_MATCHED",
            "signal_count": 0,
        })
    return {
        "assessment": "DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT",
        "sections": reviews,
        "signal_count": 0,
        "manual_review": "REQUIRED",
    }


def edition(repo: Path, project: Path, output: Path, *, apply: bool,
            approve: str | None, formats: tuple[str, ...]) -> dict[str, Any]:
    """Render collected chapters in memory. Publication requires a completed project."""
    if not formats or formats != tuple(k for k in assembly.PRINT_KINDS if k in formats):
        raise ValueError("formats attendus dans l’ordre pdf,docx,odt, sans répétition")
    if bool(approve) != apply:
        raise ValueError("--apply et --approve <édition> doivent être associés")
    status = engine.current_status(project)
    if status not in {"VALIDATING", "REVIEW", "PACKAGING", "COMPLETE"}:
        raise ValueError("chapitres incomplets, poursuivre le projet avant l’assemblage")
    if apply and status != "COMPLETE":
        raise ValueError("publication réservée à un projet COMPLETE avec approbation humaine")
    engine._assert_input_integrity(project)
    record = read_json(project / "context/project_plan.json")
    if "document_draft" not in record:
        raise ValueError("ce projet ne contient pas de plan de rédaction")
    brief = record["document_draft"]
    tasks = compile_brief(brief)["tasks"]
    if record.get("tasks") != tasks:
        raise ValueError("plan de rédaction divergent")
    _validate_contributions(repo, project, tasks)
    if apply and (engine.stale_audits(repo, project) or engine.validate_package(repo, project)):
        raise ValueError("audit ou paquet périmé")
    if not output.is_dir() or output.resolve().is_relative_to(project.resolve()):
        raise ValueError("répertoire existant hors du projet requis")
    assembly._no_symlink(output, "destination")
    name = brief["document_id"]
    plan = assembly.Plan(project, name, brief["title"], "fr", "auto", tuple(
        (t["chapter"]["id"], t["expected_outputs"][0]) for t in tasks
    ))
    sections = [assembly.read_section(plan, key, path) for key, path in plan.sections]
    for task, section in zip(tasks, sections, strict=True):
        check_chapter(task, section.raw)
    continuity_report = _continuity_report(project, brief, tasks, sections)
    result = assembly.build_edition(plan, sections, formats)
    if apply and result.edition_id != approve:
        raise ValueError("édition modifiée, nouvelle prévisualisation requise")
    files = {kind: assembly.render(result, kind) for kind in ("md", *formats)}
    report = {
        "dry_run": not apply, "edition_id": result.edition_id, "status": status,
        "sections": [s.id for s in sections],
        "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
    }
    if continuity_report is not None:
        report["continuity"] = continuity_report
    if apply:
        _validate_contributions(repo, project, tasks)
        engine._assert_input_integrity(project)
        # Bind the actual bytes read to the inventory approved by both reviewers.
        for kind in ("validation", "review"):
            sealed = engine._require(repo, project, kind)["sealed_inventory"]
            if any(sealed.get(s.path) != s.raw_sha256 for s in sections):
                raise ValueError("chapitres modifiés depuis la validation")
        if (engine.current_status(project) != "COMPLETE"
                or engine.stale_audits(repo, project)
                or engine.validate_package(repo, project)
                or read_json(project / "context/project_plan.json") != record):
            raise ValueError("projet, plan, audit ou paquet modifié pendant le rendu")
        assembly.publish(result, files, output, name)
        report["published"] = name
    return report
