from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from clawfedora.project_cli import add_project_parser
from clawfedora.project_common import read_json, write_json
from clawfedora.project_intake import create_project
from clawfedora.project_roadmap import change, control, initialize, label, load
from clawfedora.project_ui import details

ROOT = Path(__file__).resolve().parents[1]


def project(tmp_path: Path) -> Path:
    request = tmp_path / "request.md"
    request.write_text("Projet InfraOps de longue durée.", encoding="utf-8")
    return create_project(
        ROOT, tmp_path / "runtime", "long-project", "Projet long", intake_items=[request]
    )


def definitions() -> dict[str, object]:
    return {
        "milestones": [
            {"id": "exercice-01", "title": "Contrat applicatif", "depends_on": []},
            {"id": "exercice-02", "title": "Terraform", "depends_on": ["exercice-01"]},
            {"id": "exercice-03", "title": "Ansible", "depends_on": ["exercice-02"]},
        ]
    }


def test_roadmap_persists_without_changing_agent_plan_or_project_status(tmp_path: Path) -> None:
    directory = project(tmp_path)
    original = read_json(directory / "project.json")
    expected = definitions()
    preview = initialize(directory, expected)
    assert preview["applied"] is False
    assert not (directory / "context/continuous_roadmap.json").exists()

    created = initialize(directory, expected, apply=True)
    assert created["milestone_count"] == 3
    assert load(directory)["milestones"][1]["progress"] == "PLANNED"
    with pytest.raises(FileExistsError, match="déjà présente"):
        initialize(directory, expected, apply=True)

    preview_change = change(directory, "exercice-01", "IN_PROGRESS", "Je prépare le labo.")
    assert preview_change["applied"] is False
    assert load(directory)["milestones"][0]["progress"] == "PLANNED"
    change(directory, "exercice-01", "IN_PROGRESS", "Laboratoire préparé.", apply=True)
    change(directory, "exercice-01", "IMPLEMENTED", "Travail réalisé, non vérifié.", apply=True)
    assert load(directory)["milestones"][0]["control"] == "NOT_VERIFIED"
    assert len(load(directory)["history"]) == 2
    assert read_json(directory / "project.json") == original
    assert not (directory / "context/project_plan.json").exists()


@pytest.mark.parametrize(
    "invalid",
    [
        {"milestones": [{"id": "step-01", "title": "A", "depends_on": ["missing"]}]},
        {"milestones": [{"id": "step-01", "title": "A", "depends_on": ["step-01"]}]},
        {
            "milestones": [
                {"id": "step-01", "title": "A", "depends_on": ["step-02"]},
                {"id": "step-02", "title": "B", "depends_on": ["step-01"]},
            ]
        },
        {
            "milestones": [
                {"id": "step-01", "title": "A", "depends_on": []},
                {"id": "step-01", "title": "B", "depends_on": []},
            ]
        },
    ],
)
def test_roadmap_rejects_invalid_dependencies_without_writing(
    tmp_path: Path, invalid: dict[str, object]
) -> None:
    directory = project(tmp_path)
    with pytest.raises(ValueError):
        initialize(directory, invalid, apply=True)
    assert not (directory / "context/continuous_roadmap.json").exists()


def test_implementation_requires_predecessors_and_never_certifies(tmp_path: Path) -> None:
    directory = project(tmp_path)
    initialize(directory, definitions(), apply=True)
    with pytest.raises(ValueError, match="dépendances non réalisées"):
        change(directory, "exercice-02", "IMPLEMENTED", "Saisi par l'opérateur.", apply=True)
    with pytest.raises(ValueError, match="inchangé"):
        change(directory, "exercice-01", "PLANNED", "Même état.", apply=True)
    with pytest.raises(ValueError, match="état inconnu"):
        change(directory, "exercice-01", "VERIFIED", "Fausse preuve.", apply=True)
    assert load(directory)["history"] == []


def test_roadmap_refuses_symlink_and_corrupted_state(tmp_path: Path) -> None:
    directory = project(tmp_path)
    target = tmp_path / "external.json"
    target.write_text("{}", encoding="utf-8")
    path = directory / "context/continuous_roadmap.json"
    path.symlink_to(target)
    with pytest.raises(ValueError, match="symbolique"):
        initialize(directory, definitions(), apply=True)
    path.unlink()
    initialize(directory, definitions(), apply=True)
    payload = read_json(path)
    payload["milestones"][0]["control"] = "VERIFIED"
    write_json(path, payload)
    with pytest.raises(ValueError, match="contrôle invalide"):
        load(directory)


def test_project_cli_exposes_explicit_preview_and_apply() -> None:
    parser = argparse.ArgumentParser()
    groups = parser.add_subparsers(dest="command")
    add_project_parser(groups)
    args = parser.parse_args(
        [
            "project", "roadmap-set", "--project-id", "long-project",
            "--milestone-id", "exercice-01", "--state", "IN_PROGRESS",
            "--note", "Démarrage sans preuve",
        ]
    )
    assert args.project_command == "roadmap-set"
    assert args.apply is False


def test_project_ui_exposes_only_persisted_operator_roadmap(tmp_path: Path) -> None:
    directory = project(tmp_path)
    assert details(directory)["continuous_roadmap"] is None
    initialize(directory, definitions(), apply=True)
    reported = details(directory)["continuous_roadmap"]
    assert reported["milestones"][0]["id"] == "exercice-01"
    assert reported["milestones"][0]["control"] == "NOT_VERIFIED"


def _v1(directory: Path) -> Path:
    initialize(directory, definitions(), apply=True)
    path = directory / "context/continuous_roadmap.json"
    payload = read_json(path)
    payload["schema_version"] = 1
    states = ("IMPLEMENTED", "BLOCKED", "PLANNED")
    for item, state in zip(payload["milestones"], states, strict=True):
        for key in ("progress", "control", "blocked", "evidence"):
            item.pop(key)
        item.update(state=state, verification="NOT_VERIFIED")
    write_json(path, payload)
    return path


def test_version_one_is_upgraded_in_memory_and_written_only_on_change(tmp_path: Path) -> None:
    directory = project(tmp_path)
    path = _v1(directory)
    before = path.read_bytes()
    roadmap = load(directory)
    assert roadmap["schema_version"] == 2
    assert [label(item) for item in roadmap["milestones"]] == [
        "Réalisé · Non vérifié", "En cours (bloqué) · Non vérifié", "Prévu · Non vérifié",
    ]
    assert path.read_bytes() == before  # reading never rewrites the operator file
    change(directory, "exercice-02", "IN_PROGRESS", "Blocage levé.", apply=True)
    stored = read_json(path)
    assert stored["schema_version"] == 2 and stored["milestones"][1]["blocked"] is False
    assert "state" not in stored["milestones"][1]


def test_v1_file_with_unknown_state_is_refused(tmp_path: Path) -> None:
    directory = project(tmp_path)
    path = _v1(directory)
    payload = read_json(path)
    payload["milestones"][0]["state"] = "DONE"
    write_json(path, payload)
    with pytest.raises(ValueError, match="contrôle invalide"):
        load(directory)


def _evidence(directory: Path, milestone: str) -> str:
    identifier = "e" * 32
    folder = directory / "context/milestone-evidence" / milestone / identifier
    folder.mkdir(parents=True)
    (folder / "record.json").write_text("{}", encoding="utf-8")
    return identifier


def test_control_axis_needs_realised_milestone_and_evidence(tmp_path: Path) -> None:
    directory = project(tmp_path)
    initialize(directory, definitions(), apply=True)
    with pytest.raises(ValueError, match="seul un jalon réalisé"):
        control(directory, "exercice-01", "VERIFIED", "2026-12-09, lab, make test.")
    with pytest.raises(ValueError, match="en cours ou réalisé"):
        control(directory, "exercice-01", "FAILED", "2026-12-09, lab, make test.")
    change(directory, "exercice-01", "IN_PROGRESS", "Démarré.", apply=True)
    change(directory, "exercice-01", "IMPLEMENTED", "Fait.", apply=True)
    with pytest.raises(ValueError, match="exige l'identifiant"):
        control(directory, "exercice-01", "VERIFIED", "2026-12-09, lab, make test.")
    with pytest.raises(ValueError, match="absente du registre"):
        control(directory, "exercice-01", "VERIFIED", "Contrôle.", evidence="f" * 32)
    evidence = _evidence(directory, "exercice-01")
    control(directory, "exercice-01", "FAILED", "2026-12-09 : test rouge.", apply=True)
    done = control(
        directory, "exercice-01", "VERIFIED", "2026-12-10 : test vert sur le lab.",
        evidence=evidence, apply=True,
    )
    assert done["label"] == "Réalisé · Vérifié" and done["source"] == "OPERATOR_DECLARED"
    milestone = load(directory)["milestones"][0]
    assert milestone["evidence"] == evidence
    assert [entry["axis"] for entry in load(directory)["history"]] == [
        "progress", "progress", "control", "control",
    ]
    reopened = change(directory, "exercice-01", "IN_PROGRESS", "Reprise.", apply=True)
    assert reopened["control"] == "NOT_VERIFIED"
    assert load(directory)["milestones"][0]["evidence"] is None


def test_blocked_is_only_an_impediment_of_a_milestone_in_progress(tmp_path: Path) -> None:
    directory = project(tmp_path)
    initialize(directory, definitions(), apply=True)
    with pytest.raises(ValueError, match="seul un jalon en cours"):
        change(directory, "exercice-01", "PLANNED", "Bloqué ?", blocked=True)
    with pytest.raises(ValueError, match="état inconnu"):
        change(directory, "exercice-01", "BLOCKED", "Ancien vocabulaire.")
    change(directory, "exercice-01", "IN_PROGRESS", "Démarré.", blocked=True, apply=True)
    assert label(load(directory)["milestones"][0]) == "En cours (bloqué) · Non vérifié"
    change(directory, "exercice-01", "ABANDONED", "Arrêt décidé le 2026-12-10.", apply=True)
    assert label(load(directory)["milestones"][0]) == "Abandonné · Non vérifié"
