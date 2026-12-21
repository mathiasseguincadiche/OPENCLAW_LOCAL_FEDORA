from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from clawfedora.core_config import AGENT_IDS, core_contract, daily_limits

ROLE_FILES = ("AGENTS.md", "IDENTITY.md", "SOUL.md")
SHARED_FILES = ("CONTRACT.md", "TOOLS.md", "HEARTBEAT.md", "PEDAGOGY.md")
# OpenClaw injects AGENTS.md, not arbitrary Markdown files: the shared pedagogy and
# tool guide and contract must be part of it to reach the model without an extra read call.
INJECTED_SHARED = ("PEDAGOGY.md", "TOOLS.md", "CONTRACT.md")
MAX_INSTRUCTION_CHARS = 12000
# These files are injected separately by OpenClaw as well as the assembled AGENTS.
BOOTSTRAP_FILES = ("AGENTS.md", "IDENTITY.md", "SOUL.md", "TOOLS.md", "HEARTBEAT.md")
# The complete guide is already in AGENTS; TOOLS is independently injected by OpenClaw.
TOOLS_POINTER = "# Outils du rôle\n\nGuide complet dans AGENTS.md, section Outils et livrables.\n"
# Versioned skills, copied into each role workspace: OpenClaw lists them in the prompt and
# the role reads SKILL.md with `read` (workspace-only file access). The per-role list is also
# the OpenClaw allowlist, which keeps unrelated bundled skills out of the prompt.
SKILLS_DIR = "_skills"
SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
MAX_SKILL_DESCRIPTION_CHARS = 200
# Repository templates shipped with a skill as `modeles/<file>`: one source of truth, so the
# template a role reads is the template the scaffolds and the documentation use.
SKILL_RESOURCES: dict[str, tuple[str, ...]] = {
    "document-office": ("templates/editorial/excellence-multisupport.md",),
    "preuves-infraops": ("templates/github/preuve.md", "templates/github/status.md"),
    "plan-projet": ("templates/projet/fiche-projet.md", "templates/projet/bilan-lot.md"),
    "decision-architecture": (
        "templates/editorial/choisir-etalon.md",
        "templates/editorial/etalons/architecture-file.md",
        "templates/github/architecture-adr.md",
    ),
    "schemas-drawio": (
        "templates/graphique/galerie-technologique.md",
        "templates/projet/fiche-schema.md",
        "templates/graphique/presentation.md",
        "templates/graphique/architecture-globale.md",
        "templates/graphique/architecture-detaillee.md",
        "templates/graphique/pipeline-cicd.md",
        "templates/graphique/segmentation-reseau.md",
        "templates/graphique/securite.md",
        "templates/graphique/observabilite.md",
        "templates/graphique/sauvegarde-restauration.md",
        "templates/graphique/pedagogie-http.md",
        "templates/graphique/diagnostic.md",
    ),
    "espace-notion": (
        "templates/editorial/excellence-multisupport.md",
        "templates/notion/accueil-wiki.md",
    ),
    "expliquer-et-guider": (
        "templates/pedagogie/profondeur-pedagogique.md",
        "templates/pedagogie/linux-processus-services.md",
        "templates/pedagogie/http-trajet-requete.md",
    ),
    "fiche-cours": (
        "templates/editorial/excellence-multisupport.md",
        "templates/editorial/analyse-redactionnelle.md",
        "templates/editorial/choisir-etalon.md",
        "templates/editorial/etalons/cours-cache-http.md",
        "templates/editorial/etalons/dossier-continuite.md",
        "templates/editorial/continuite-documentaire.md",
        "templates/pedagogie/profondeur-pedagogique.md",
        "templates/notion/exercice-infraops.md",
        "templates/editorial/charte-redaction.md",
        "templates/editorial/francais-technique.md",
        "templates/editorial/vulgarisation-technique.md",
        "templates/pedagogie/linux-processus-services.md",
        "templates/pedagogie/http-trajet-requete.md",
        "templates/pedagogie/ansible-idempotence.md",
        "templates/pedagogie/terraform-etat.md",
    ),
    "depot-github": (
        "templates/editorial/excellence-multisupport.md",
        "templates/editorial/analyse-redactionnelle.md",
        "templates/editorial/choisir-etalon.md",
        "templates/editorial/etalons/readme-relais.md",
        "templates/editorial/etalons/dossier-continuite.md",
        "templates/editorial/continuite-documentaire.md",
        "templates/github/readme-projet.md", "templates/github/status.md",
        "templates/editorial/charte-redaction.md",
        "templates/editorial/francais-technique.md",
        "templates/editorial/vulgarisation-technique.md",
    ),
    "commandes-procedures": (
        "templates/editorial/analyse-redactionnelle.md",
        "templates/editorial/choisir-etalon.md",
        "templates/editorial/etalons/procedure-restauration.md",
        "templates/editorial/continuite-documentaire.md",
        "templates/github/runbook.md", "templates/editorial/charte-redaction.md",
        "templates/editorial/francais-technique.md",
        "templates/editorial/vulgarisation-technique.md",
    ),
    "audit-documentaire": (
        "templates/editorial/qualification-comparative.md",
        "templates/editorial/excellence-multisupport.md",
        "templates/editorial/audit-redactionnel-avance.md",
        "templates/editorial/analyse-redactionnelle.md",
        "templates/editorial/choisir-etalon.md",
        "templates/editorial/etalons/readme-relais.md",
        "templates/editorial/etalons/cours-cache-http.md",
        "templates/editorial/etalons/procedure-restauration.md",
        "templates/editorial/etalons/architecture-file.md",
        "templates/editorial/etalons/audit-sources.md",
        "templates/editorial/etalons/dossier-continuite.md",
        "templates/editorial/continuite-documentaire.md",
        "templates/pedagogie/profondeur-pedagogique.md",
        "templates/projet/rapport-evaluation.md",
        "templates/projet/rapport-graphique.md",
        "templates/editorial/charte-redaction.md",
        "templates/editorial/francais-technique.md",
        "templates/editorial/vulgarisation-technique.md",
    ),
}


def bootstrap_chars(text: str) -> int:
    """OpenClaw uses JavaScript string length (UTF-16 units), including separators."""
    return len(text.encode("utf-16-le")) // 2


def effective_instructions(repo_root: Path, agent_id: str) -> str:
    """Exact AGENTS.md deployed to a workspace and injected in every prompt."""
    if agent_id not in AGENT_IDS:
        raise ValueError(f"agents: rôle inconnu: {agent_id}")
    shared = repo_root / "agents" / "_shared"
    parts = [
        (shared / "PEDAGOGY.md").read_text(encoding="utf-8"),
        (repo_root / "agents" / agent_id / "AGENTS.md").read_text(encoding="utf-8"),
        (shared / "TOOLS.md").read_text(encoding="utf-8"),
        (shared / "CONTRACT.md").read_text(encoding="utf-8"),
    ]
    return "\n\n".join(part.strip() for part in parts) + "\n"


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    name: str
    model: str
    mission: str
    skills: tuple[str, ...] = ()


def _agent_map(repo_root: Path) -> dict[str, Any]:
    payload = core_contract(repo_root, "agents.yaml")
    agents = payload.get("agents")
    if not isinstance(agents, dict):
        raise ValueError("agents.yaml: agents doit être un mapping")
    return agents


def load_agent_specs(repo_root: Path) -> tuple[AgentSpec, ...]:
    agents = _agent_map(repo_root)
    result: list[AgentSpec] = []
    for agent_id in AGENT_IDS:
        entry = agents.get(agent_id)
        if not isinstance(entry, dict):
            raise ValueError(f"agents.yaml: agent absent ou invalide: {agent_id}")
        raw_skills = entry.get("skills", [])
        if not isinstance(raw_skills, list) or not all(isinstance(s, str) for s in raw_skills):
            raise ValueError(f"agents.yaml: skills invalides pour {agent_id}")
        result.append(
            AgentSpec(
                agent_id=agent_id,
                name=str(entry.get("name", "")),
                model=str(entry.get("model", "")),
                mission=str(entry.get("mission", "")),
                skills=tuple(raw_skills),
            )
        )
    return tuple(result)


def skill_frontmatter(path: Path) -> dict[str, str]:
    """Name and description of a SKILL.md, read from its YAML frontmatter."""
    import yaml

    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        raise ValueError(f"skill sans en-tête YAML: {path}")
    header = yaml.safe_load(text[4:].split("\n---\n", 1)[0])
    if not isinstance(header, dict):
        raise ValueError(f"en-tête de skill invalide: {path}")
    return {str(key): str(value) for key, value in header.items()}


def validate_skills(repo_root: Path, specs: tuple[AgentSpec, ...]) -> list[str]:
    """Every declared skill exists once, is well formed and is used by at least one role."""
    failures: list[str] = []
    root = repo_root / "agents" / SKILLS_DIR
    available = {path.name for path in root.iterdir() if path.is_dir()} if root.is_dir() else set()
    used: set[str] = set()
    for spec in specs:
        if len(set(spec.skills)) != len(spec.skills):
            failures.append(f"agents: skill en double pour {spec.agent_id}")
        for name in spec.skills:
            used.add(name)
            if not SKILL_NAME.match(name) or name not in available:
                failures.append(f"agents: skill inconnu pour {spec.agent_id}: {name}")
    for name in sorted(available):
        skill = root / name / "SKILL.md"
        if not skill.is_file() or skill.is_symlink():
            failures.append(f"agents: SKILL.md absent ou lien refusé: {name}")
            continue
        try:
            header = skill_frontmatter(skill)
        except (OSError, ValueError) as exc:
            failures.append(f"agents: {exc}")
            continue
        description = header.get("description", "").strip()
        body = skill.read_text(encoding="utf-8")
        for resource in SKILL_RESOURCES.get(name, ()):
            source = repo_root / resource
            if (not resource.startswith("templates/") or not resource.endswith(".md")
                    or not source.is_file() or source.is_symlink()):
                failures.append(f"agents: modèle de skill invalide: {name}: {resource}")
            elif f"modeles/{Path(resource).name}" not in body:
                failures.append(f"agents: modèle non cité par le skill: {name}: {resource}")
        if header.get("name") != name:
            failures.append(f"agents: nom de skill divergent du dossier: {name}")
        if not description or len(description) > MAX_SKILL_DESCRIPTION_CHARS:
            failures.append(f"agents: description de skill vide ou trop longue: {name}")
        if name not in used:
            failures.append(f"agents: skill attribué à aucun rôle: {name}")
    return failures


def validate_agent_assets(repo_root: Path) -> tuple[str, ...]:
    failures: list[str] = []
    shared = repo_root / "agents" / "_shared"
    for filename in SHARED_FILES:
        if not (shared / filename).is_file():
            failures.append(f"agents: fichier partagé absent: {filename}")

    try:
        specs = load_agent_specs(repo_root)
    except (FileNotFoundError, ValueError) as exc:
        return (str(exc),)

    if tuple(spec.agent_id for spec in specs) != AGENT_IDS:
        failures.append("agents: les rôles attendus ne sont pas exactement présents")
    failures.extend(validate_skills(repo_root, specs))

    for spec in specs:
        if not spec.name or not spec.model or not spec.mission:
            failures.append(f"agents: contrat incomplet pour {spec.agent_id}")
        role_root = repo_root / "agents" / spec.agent_id
        for filename in ROLE_FILES:
            if not (role_root / filename).is_file():
                failures.append(f"agents: {spec.agent_id}/{filename} absent")
        prompt = role_root / "AGENTS.md"
        if prompt.is_file() and all((shared / name).is_file() for name in INJECTED_SHARED):
            # OpenClaw silently truncates an injected file above bootstrapMaxChars.
            try:
                limits = daily_limits(repo_root)
                limit = int(limits["bootstrap_max_chars"])
                total_limit = int(limits["bootstrap_total_max_chars"])
            except (FileNotFoundError, ValueError) as exc:
                failures.append(f"agents: limites quotidiennes invalides: {exc}")
                break
            if not 0 < limit <= MAX_INSTRUCTION_CHARS or total_limit <= 0:
                failures.append("agents: limites bootstrap invalides (maximum 12000 caractères)")
                break
            assembled = effective_instructions(repo_root, spec.agent_id)
            if bootstrap_chars(assembled) > limit:
                failures.append(
                    f"agents: consignes injectées au-delà de bootstrap_max_chars: {spec.agent_id}"
                )
            injected = [assembled]
            for filename in BOOTSTRAP_FILES[1:]:
                source = (role_root if filename in ROLE_FILES else shared) / filename
                if source.is_file():
                    content = (
                        TOOLS_POINTER if filename == "TOOLS.md"
                        else source.read_text(encoding="utf-8")
                    )
                    injected.append(content)
                    if bootstrap_chars(content) > limit:
                        failures.append(
                            f"agents: {spec.agent_id}/{filename} au-delà de bootstrap_max_chars"
                        )
            if sum(bootstrap_chars(content) for content in injected) > total_limit:
                failures.append(
                    f"agents: fichiers injectés au-delà de bootstrap_total_max_chars: {spec.agent_id}"
                )
    toolkit = repo_root / "plugins/clawfedora-toolkit"
    for filename in ("package.json", "openclaw.plugin.json", "index.mjs"):
        if not (toolkit / filename).is_file():
            failures.append(f"agents: asset toolkit absent: {filename}")
    try:
        from clawfedora.agent_tools import TOOL_ROLES

        manifest = json.loads((toolkit / "openclaw.plugin.json").read_text())
        package = json.loads((toolkit / "package.json").read_text())
        if (
            manifest.get("id") != "clawfedora-toolkit"
            or set(manifest.get("contracts", {}).get("tools", [])) != set(TOOL_ROLES)
            or package.get("openclaw", {}).get("extensions") != ["./index.mjs"]
            # The admission hook (G05-T2a) exists only if the toolkit loads at startup.
            or manifest.get("activation", {}).get("onStartup") is not True
        ):
            failures.append("agents: manifeste ou entrée du toolkit divergent")
    except (OSError, ValueError, TypeError, AttributeError):
        failures.append("agents: manifeste toolkit illisible")
    return tuple(failures)


def _copy_policy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    destination.chmod(0o640)


def _deploy_skills(repo_root: Path, workspace: Path, skills: tuple[str, ...]) -> None:
    """Replace the managed skills folder with exactly the skills of this role."""
    target = workspace / "skills"
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise PermissionError(f"dossier de skills non géré refusé: {target}")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(mode=0o750)
    for name in skills:
        destination = target / name / "SKILL.md"
        _copy_policy_file(repo_root / "agents" / SKILLS_DIR / name / "SKILL.md", destination)
        destination.parent.chmod(0o750)
        for resource in SKILL_RESOURCES.get(name, ()):
            model = target / name / "modeles" / Path(resource).name
            _copy_policy_file(repo_root / resource, model)
            model.parent.chmod(0o750)


def deploy_workspaces(repo_root: Path, runtime_root: Path) -> tuple[Path, ...]:
    failures = validate_agent_assets(repo_root)
    if failures:
        raise ValueError("; ".join(failures))

    policy = core_contract(repo_root, "openclaw_policy.yaml")
    workspace_policy = policy.get("workspace", {})
    marker_name = str(workspace_policy.get("managed_marker", ".openclaw-fedora-managed"))
    shared_root = repo_root / "agents" / "_shared"
    workspaces_root = runtime_root / "workspaces"
    workspaces_root.mkdir(parents=True, exist_ok=True)
    deployed: list[Path] = []

    for spec in load_agent_specs(repo_root):
        workspace = workspaces_root / spec.agent_id
        marker = workspace / marker_name
        if workspace.exists() and any(workspace.iterdir()) and not marker.is_file():
            raise PermissionError(f"workspace non géré refusé: {workspace}")
        workspace.mkdir(parents=True, exist_ok=True)
        workspace.chmod(0o750)

        for filename in ROLE_FILES:
            _copy_policy_file(repo_root / "agents" / spec.agent_id / filename, workspace / filename)
        # AGENTS is injected by OpenClaw. A separate Markdown file alone is not a guarantee.
        (workspace / "AGENTS.md").write_text(
            effective_instructions(repo_root, spec.agent_id), encoding="utf-8"
        )
        for filename in SHARED_FILES:
            if filename == "TOOLS.md":
                target = workspace / filename
                target.write_text(TOOLS_POINTER, encoding="utf-8")
                target.chmod(0o640)
            else:
                _copy_policy_file(shared_root / filename, workspace / filename)

        _deploy_skills(repo_root, workspace, spec.skills)
        (workspace / "projects").mkdir(exist_ok=True)
        marker_payload = {
            "schema_version": "1.0.0",
            "agent_id": spec.agent_id,
            "managed_by": "OPENCLAW_LOCAL_FEDORA",
        }
        marker.write_text(
            json.dumps(marker_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        marker.chmod(0o600)
        deployed.append(workspace)

    return tuple(deployed)
