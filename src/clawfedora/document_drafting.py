"""Progressive writing through the existing project worker and edition renderer."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from clawfedora import document_assembly as assembly
from clawfedora import document_limits as limits
from clawfedora import project_engine as engine
from clawfedora.artifact_exchange import validate_exchange_completeness
from clawfedora.project_common import read_json, validate_task_id


def _line(value: Any, maximum: int) -> str:
    if (not isinstance(value, str) or not value.isprintable()
            or not 1 <= len(value) <= maximum or value != " ".join(value.split())):
        raise ValueError(f"rédaction : texte sur une ligne de 1 à {maximum} caractères")
    return value


def compile_brief(brief: Any) -> dict[str, Any]:
    """The operator chooses the outline. No model supplies paths, roles or dependencies."""
    if not isinstance(brief, dict) or set(brief) != {
        "document_id", "title", "audience", "sections",
    }:
        raise ValueError("rédaction : document_id, title, audience et sections requis")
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
        if not isinstance(item, dict) or set(item) != {"id", "heading", "objective"}:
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
    return {"workstreams": [title], "tasks": tasks, "document_draft": brief}


def instructions(task: dict[str, Any]) -> str:
    if "chapter" not in task:
        return ""
    return (
        "Rédaction progressive : uniquement le chapitre courant, sans sommaire ni export. "
        "Lis le plan context/project_plan.json et la contribution précédente si présente. "
        "Commence par ## suivi du titre exact de la tâche. Sous-titres ### ou plus profonds. "
        "Respecte le public, les termes et les sources. En mode guidé, fournis "
        "uniquement la trame à compléter. Ne recopie pas "
        "les autres. Fournis le Markdown dans files ou utilise clawfedora_artifact "
        "format markdown sans exports puis sa référence @tool-file. "
        f"Maximum {limits.GENERATION_SOURCE_BYTES} octets UTF-8. "
    )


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


def _validate_contributions(
    repo: Path, project: Path, tasks: list[dict[str, Any]],
) -> None:
    assignments = read_json(project / "context/task_assignments.json")["tasks"]
    if ([a["task_id"] for a in assignments] != [t["id"] for t in tasks]
            or not engine.all_tasks_pass(repo, project)
            or validate_exchange_completeness(repo, project)):
        raise ValueError("chapitres non collectés ou différents des contributions enregistrées")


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
    result = assembly.build_edition(plan, sections, formats)
    if apply and result.edition_id != approve:
        raise ValueError("édition modifiée, nouvelle prévisualisation requise")
    files = {kind: assembly.render(result, kind) for kind in ("md", *formats)}
    report = {
        "dry_run": not apply, "edition_id": result.edition_id, "status": status,
        "sections": [s.id for s in sections],
        "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
    }
    if apply:
        _validate_contributions(repo, project, tasks)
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
