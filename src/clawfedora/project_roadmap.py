"""Operator roadmap for long-running projects, separate from the short agent plan.

Each milestone has two axes, as in docs/SOCLE_EDITORIAL.md: Avancement (Prévu, En cours,
Réalisé, Abandonné) and Contrôle (Non vérifié, Vérifié, Échec constaté). A réalisé
milestone may stay non vérifié: that is the usual case. « Vérifié » needs a recorded
milestone evidence. A blocked milestone is « En cours » with an impediment, not a third
axis. Version 1 files (PLANNED, IN_PROGRESS, BLOCKED, IMPLEMENTED) are upgraded in
memory on read and written as version 2 only by an applied change.

A declared state is not an audited proof. This module executes no project code.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

from clawfedora.project_common import (
    assert_no_symlinks,
    now,
    read_json,
    validate_project_id,
    validate_task_id,
    write_json,
)

MAX_MILESTONES = 100
MAX_HISTORY = 2000
PROGRESS = {
    "PLANNED": "Prévu", "IN_PROGRESS": "En cours",
    "IMPLEMENTED": "Réalisé", "ABANDONED": "Abandonné",
}
CONTROL = {"NOT_VERIFIED": "Non vérifié", "VERIFIED": "Vérifié", "FAILED": "Échec constaté"}
STATES = frozenset(PROGRESS)
SCHEMA_VERSION = 2
EVIDENCE_FOLDER = "context/milestone-evidence"
EVIDENCE_ID = re.compile(r"[0-9a-f]{32}")
ROADMAP_FILE = "context/continuous_roadmap.json"


def _path(project: Path) -> tuple[Path, str]:
    assert_no_symlinks(project, label="roadmap projet")
    manifest = read_json(project / "project.json")
    identifier = validate_project_id(str(manifest["project_id"]))
    return project / ROADMAP_FILE, identifier


def _text(value: Any, *, label: str, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label}: texte requis")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > limit or any(ord(char) < 32 for char in cleaned):
        raise ValueError(f"{label}: 1 à {limit} caractères sans caractères de contrôle")
    return cleaned


def _definitions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, dict) or set(raw) != {"milestones"}:
        raise ValueError("roadmap: objet avec la seule clé milestones requis")
    values = raw["milestones"]
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_MILESTONES:
        raise ValueError("roadmap: 1 à 100 jalons requis")
    parsed: list[dict[str, Any]] = []
    known: set[str] = set()
    for value in values:
        if not isinstance(value, dict) or set(value) != {"id", "title", "depends_on"}:
            raise ValueError("roadmap: id, title et depends_on requis pour chaque jalon")
        identifier = validate_task_id(value["id"]) if isinstance(value["id"], str) else ""
        if not identifier or identifier in known:
            raise ValueError("roadmap: identifiant absent ou dupliqué")
        title = _text(value["title"], label="titre du jalon", limit=160)
        deps = value["depends_on"]
        if (
            not isinstance(deps, list)
            or len(deps) > 20
            or any(not isinstance(dep, str) for dep in deps)
        ):
            raise ValueError("roadmap: depends_on doit être une liste bornée d'identifiants")
        normalized = [validate_task_id(dep) for dep in deps]
        if len(set(normalized)) != len(normalized) or identifier in normalized:
            raise ValueError("roadmap: dépendance dupliquée ou sur soi-même")
        known.add(identifier)
        parsed.append({"id": identifier, "title": title, "depends_on": normalized})

    ids = {item["id"] for item in parsed}
    if any(dep not in ids for item in parsed for dep in item["depends_on"]):
        raise ValueError("roadmap: dépendance inconnue")
    graph = {item["id"]: item["depends_on"] for item in parsed}
    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            raise ValueError("roadmap: cycle de dépendances")
        if node in visited:
            return
        visiting.add(node)
        for dependency in graph[node]:
            visit(dependency)
        visiting.remove(node)
        visited.add(node)

    for identifier in graph:
        visit(identifier)
    return parsed


def initialize(project: Path, definition: dict[str, Any], *, apply: bool = False) -> dict[str, Any]:
    """Create once; preview by default, never overwrite an existing roadmap."""
    path, project_id = _path(project)
    if path.exists():
        raise FileExistsError("roadmap déjà présente: aucune réinitialisation implicite")
    entries = _definitions(definition)
    timestamp = now()
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "project_id": project_id,
        "created_at": timestamp,
        "updated_at": timestamp,
        "milestones": [
            {
                **entry,
                "progress": "PLANNED",
                "control": "NOT_VERIFIED",
                "blocked": False,
                "evidence": None,
                "updated_at": timestamp,
                "note": "",
            }
            for entry in entries
        ],
        "history": [],
    }
    if apply:
        write_json(path, payload)
    return {
        "applied": apply,
        "project_id": project_id,
        "milestone_count": len(entries),
        "milestones": payload["milestones"],
    }


def label(milestone: dict[str, Any]) -> str:
    """« En cours (bloqué) · Non vérifié »: the words of the two axes, never a code."""
    progress = PROGRESS[milestone["progress"]] + (" (bloqué)" if milestone["blocked"] else "")
    return f"{progress} · {CONTROL[milestone['control']]}"


def _upgrade(roadmap: dict[str, Any]) -> dict[str, Any]:
    """Version 1 to 2 in memory: BLOCKED becomes « En cours » with an impediment."""
    entries = roadmap.get("milestones")
    if not isinstance(entries, list):
        raise ValueError("roadmap: structure invalide")
    upgraded = []
    for item in entries:
        if not isinstance(item, dict) or set(item) != {
            "id", "title", "depends_on", "state", "verification", "updated_at", "note",
        } or item["state"] not in {"PLANNED", "IN_PROGRESS", "BLOCKED", "IMPLEMENTED"}:
            raise ValueError("roadmap: état ou contrôle invalide")
        if item["verification"] != "NOT_VERIFIED":
            raise ValueError("roadmap: état ou contrôle invalide")
        state = item["state"]
        upgraded.append({
            "id": item["id"], "title": item["title"], "depends_on": item["depends_on"],
            "progress": "IN_PROGRESS" if state == "BLOCKED" else state,
            "control": "NOT_VERIFIED", "blocked": state == "BLOCKED", "evidence": None,
            "updated_at": item["updated_at"], "note": item["note"],
        })
    return {**roadmap, "schema_version": SCHEMA_VERSION, "milestones": upgraded}


def load(project: Path) -> dict[str, Any]:
    path, project_id = _path(project)
    roadmap = read_json(path)
    if roadmap.get("project_id") != project_id or roadmap.get("schema_version") not in {
        1, SCHEMA_VERSION,
    }:
        raise ValueError("roadmap: version ou projet divergent")
    if roadmap["schema_version"] == 1:
        roadmap = _upgrade(roadmap)
    entries = roadmap.get("milestones")
    history = roadmap.get("history")
    if not isinstance(entries, list) or not isinstance(history, list) or len(history) > MAX_HISTORY:
        raise ValueError("roadmap: structure invalide")
    _definitions(
        {
            "milestones": [
                {
                    "id": item.get("id"),
                    "title": item.get("title"),
                    "depends_on": item.get("depends_on"),
                }
                for item in entries
                if isinstance(item, dict)
            ]
        }
    )
    if len(entries) != len([item for item in entries if isinstance(item, dict)]):
        raise ValueError("roadmap: jalon invalide")
    for item in entries:
        evidence = item.get("evidence")
        if (
            item.get("progress") not in PROGRESS
            or item.get("control") not in CONTROL
            or type(item.get("blocked")) is not bool
            or (item["blocked"] and item["progress"] != "IN_PROGRESS")
            or (item["control"] == "VERIFIED") != isinstance(evidence, str)
            or (evidence is not None and not (
                isinstance(evidence, str) and EVIDENCE_ID.fullmatch(evidence)
            ))
            or not isinstance(item.get("updated_at"), str)
            or not isinstance(item.get("note"), str)
        ):
            raise ValueError("roadmap: état ou contrôle invalide")
    if any(not isinstance(item, dict) for item in history):
        raise ValueError("roadmap: historique invalide")
    return roadmap


def _record(
    project: Path, roadmap: dict[str, Any], found: dict[str, Any], entry: dict[str, Any],
) -> None:
    timestamp = now()
    found["updated_at"] = roadmap["updated_at"] = timestamp
    roadmap["history"].append({**entry, "at": timestamp})
    path, _ = _path(project)
    write_json(path, roadmap)


def _find(roadmap: dict[str, Any], milestone_id: str) -> dict[str, Any]:
    identifier = validate_task_id(milestone_id)
    found = next((item for item in roadmap["milestones"] if item["id"] == identifier), None)
    if found is None:
        raise ValueError("roadmap: jalon inconnu")
    if len(roadmap["history"]) >= MAX_HISTORY:
        raise ValueError("roadmap: historique plein, archiver manuellement avant poursuite")
    return cast(dict[str, Any], found)


def change(
    project: Path,
    milestone_id: str,
    progress: str,
    note: str,
    *,
    blocked: bool = False,
    apply: bool = False,
) -> dict[str, Any]:
    """Record an operator-declared Avancement; a new Avancement resets the Contrôle."""
    if progress not in PROGRESS:
        raise ValueError("roadmap: état inconnu (Prévu, En cours, Réalisé, Abandonné)")
    if blocked and progress != "IN_PROGRESS":
        raise ValueError("roadmap: seul un jalon en cours peut être bloqué")
    note = _text(note, label="note de changement", limit=500)
    roadmap = load(project)
    found = _find(roadmap, milestone_id)
    previous = (found["progress"], found["blocked"])
    if (progress, blocked) == previous:
        raise ValueError("roadmap: état inchangé")
    if progress == "IMPLEMENTED":
        states = {item["id"]: item["progress"] for item in roadmap["milestones"]}
        missing = [dep for dep in found["depends_on"] if states[dep] != "IMPLEMENTED"]
        if missing:
            raise ValueError("roadmap: dépendances non réalisées: " + ", ".join(missing))
    keeps_control = progress == previous[0]
    result = {
        "applied": apply,
        "project_id": roadmap["project_id"],
        "milestone_id": found["id"],
        "previous": previous[0],
        "next": progress,
        "blocked": blocked,
        "control": found["control"] if keeps_control else "NOT_VERIFIED",
        "note": note,
    }
    if apply:
        found.update(progress=progress, blocked=blocked, note=note)
        if not keeps_control:
            found.update(control="NOT_VERIFIED", evidence=None)
        result["label"] = label(found)
        _record(project, roadmap, found, {
            "milestone_id": found["id"], "axis": "progress", "previous": previous[0],
            "next": progress, "blocked": blocked, "note": note,
        })
    return result


def control(
    project: Path,
    milestone_id: str,
    value: str,
    note: str,
    *,
    evidence: str | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Record a Contrôle. « Vérifié » needs a réalisé milestone and a recorded evidence."""
    if value not in CONTROL:
        raise ValueError("roadmap: contrôle inconnu (Non vérifié, Vérifié, Échec constaté)")
    note = _text(note, label="note de contrôle (date, cible, méthode)", limit=500)
    roadmap = load(project)
    found = _find(roadmap, milestone_id)
    if value == found["control"]:
        raise ValueError("roadmap: contrôle inchangé")
    if value == "VERIFIED":
        if found["progress"] != "IMPLEMENTED":
            raise ValueError("roadmap: seul un jalon réalisé peut être vérifié")
        if evidence is None or EVIDENCE_ID.fullmatch(evidence) is None:
            raise ValueError("roadmap: « Vérifié » exige l'identifiant d'une preuve de jalon")
        assert_no_symlinks(project / EVIDENCE_FOLDER, label="preuve de jalon")
        if not (project / EVIDENCE_FOLDER / found["id"] / evidence / "record.json").is_file():
            raise ValueError("roadmap: preuve de jalon absente du registre")
    elif evidence is not None:
        raise ValueError("roadmap: preuve rattachée uniquement à « Vérifié »")
    if value == "FAILED" and found["progress"] not in {"IN_PROGRESS", "IMPLEMENTED"}:
        raise ValueError("roadmap: un échec se constate sur un jalon en cours ou réalisé")
    result = {
        "applied": apply, "project_id": roadmap["project_id"], "milestone_id": found["id"],
        "previous": found["control"], "next": value, "evidence": evidence, "note": note,
        "source": "OPERATOR_DECLARED",
    }
    if apply:
        previous = found["control"]
        found.update(control=value, evidence=evidence, note=note)
        result["label"] = label(found)
        _record(project, roadmap, found, {
            "milestone_id": found["id"], "axis": "control", "previous": previous,
            "next": value, "evidence": evidence, "note": note,
        })
    return result
