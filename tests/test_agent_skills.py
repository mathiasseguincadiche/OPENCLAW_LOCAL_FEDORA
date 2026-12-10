"""Versioned skills: one catalogue, a precise list per role, consistent with each role's tools."""
from __future__ import annotations

import re
import shutil
import stat
from pathlib import Path

import pytest

from clawfedora.agent_tools import OUTLINES, TOOL_ROLES
from clawfedora.agents import (
    SKILL_RESOURCES,
    SKILLS_DIR,
    deploy_workspaces,
    load_agent_specs,
    skill_frontmatter,
    validate_agent_assets,
)
from clawfedora.document_review import KINDS as REVIEW_KINDS
from clawfedora.openclaw_config import build_openclaw_patch

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "agents" / SKILLS_DIR


def _catalogue() -> dict[str, str]:
    return {path.name: (path / "SKILL.md").read_text(encoding="utf-8")
            for path in sorted(SKILLS.iterdir()) if path.is_dir()}


def test_every_skill_is_well_formed_and_used() -> None:
    specs = load_agent_specs(ROOT)
    used = {name for spec in specs for name in spec.skills}
    catalogue = _catalogue()
    assert set(catalogue) == used
    for name in catalogue:
        header = skill_frontmatter(SKILLS / name / "SKILL.md")
        assert header["name"] == name
        assert 40 <= len(header["description"]) <= 200
    # The shared truth rules reach every role.
    assert all("preuves-infraops" in spec.skills for spec in specs)


def test_skills_only_cite_tools_and_outlines_of_their_roles() -> None:
    owners: dict[str, set[str]] = {}
    for spec in load_agent_specs(ROOT):
        for name in spec.skills:
            owners.setdefault(name, set()).add(spec.agent_id)
    for name, body in _catalogue().items():
        for tool in set(re.findall(r"clawfedora_[a-z_]+", body)):
            assert tool in TOOL_ROLES, (name, tool)
            assert owners[name] & TOOL_ROLES[tool], (name, tool)
        for kind in set(re.findall(r"kind=([a-z_]+)", body)):
            outline = any(kind in OUTLINES[role] for role in owners[name])
            review = kind in REVIEW_KINDS and bool(
                owners[name] & TOOL_ROLES["clawfedora_doc_review"])
            assert outline or review, (name, kind)


def test_skills_follow_the_status_vocabulary_and_name_no_model() -> None:
    for name, body in _catalogue().items():
        for retired in ("Implémenté", "Bloqué"):
            assert retired not in body, (name, retired)
        for vendor in ("Qwen", "Gemma", "Ornith", "OpenRouter", "Claude", "ChatGPT",
                       "Gemini", "DeepSeek"):
            assert vendor not in body, (name, vendor)
    truth = _catalogue()["preuves-infraops"]
    for value in ("Prévu", "En cours", "Réalisé", "Abandonné",
                  "Vérifié", "Échec constaté", "Non vérifié"):
        assert value in truth


def test_deployment_installs_exactly_each_role_skills_and_models(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    patch = build_openclaw_patch(ROOT, tmp_path)
    entries = patch["agents"]["entries"]
    for spec in load_agent_specs(ROOT):
        folder = tmp_path / "workspaces" / spec.agent_id / "skills"
        assert {path.name for path in folder.iterdir()} == set(spec.skills)
        # A non-empty allowlist replaces OpenClaw's bundled skills in the prompt.
        assert entries[spec.agent_id]["skills"] == list(spec.skills)
        for name in spec.skills:
            skill = folder / name / "SKILL.md"
            assert stat.S_IMODE(skill.stat().st_mode) == 0o640
            models = {path.name for path in (folder / name).glob("modeles/*.md")}
            assert models == {Path(item).name for item in SKILL_RESOURCES.get(name, ())}
            for resource in SKILL_RESOURCES.get(name, ()):
                copied = folder / name / "modeles" / Path(resource).name
                assert copied.read_text(encoding="utf-8") == (ROOT / resource).read_text(
                    encoding="utf-8")


def test_redeployment_removes_a_skill_withdrawn_from_a_role(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    stale = tmp_path / "workspaces" / "expert-recherche" / "skills" / "ancien-skill"
    stale.mkdir()
    (stale / "SKILL.md").write_text("---\nname: ancien-skill\n---\n", encoding="utf-8")
    deploy_workspaces(ROOT, tmp_path)
    assert not stale.exists()


@pytest.mark.parametrize("damage", ["unknown", "unused", "uncited", "bad_header"])
def test_inconsistent_skill_catalogue_is_rejected(tmp_path: Path, damage: str) -> None:
    for folder in ("agents", "config", "plugins", "templates"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    assert validate_agent_assets(tmp_path) == ()
    skills = tmp_path / "agents" / SKILLS_DIR
    if damage == "unknown":
        agents = tmp_path / "config/core/agents.yaml"
        agents.write_text(agents.read_text(encoding="utf-8").replace(
            "    - veille-officielle\n", "    - veille-officielle\n    - inexistant\n"),
            encoding="utf-8")
    elif damage == "unused":
        extra = skills / "orphelin"
        extra.mkdir()
        (extra / "SKILL.md").write_text(
            '---\nname: orphelin\ndescription: "Skill attribué à aucun rôle."\n---\n',
            encoding="utf-8")
    elif damage == "uncited":
        skill = skills / "fiche-cours" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8").replace(
            "modeles/exercice-infraops.md", "le modèle"), encoding="utf-8")
    else:
        skill = skills / "adr-absent"
        skill.mkdir()
        (skill / "SKILL.md").write_text("# Sans en-tête\n", encoding="utf-8")
    assert validate_agent_assets(tmp_path) != ()
