"""R02 resources remain on demand and never run an external checker."""
from pathlib import Path

from clawfedora.agents import SKILL_RESOURCES, effective_instructions

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = "templates/editorial/francais-technique.md"


def test_linguistic_reference_is_available_without_prompt_growth() -> None:
    text = (ROOT / RESOURCE).read_text(encoding="utf-8")
    for name in ("depot-github", "commandes-procedures", "fiche-cours", "audit-documentaire"):
        assert RESOURCE in SKILL_RESOURCES[name]
        skill = ROOT / "agents" / "_skills" / name / "SKILL.md"
        assert "modeles/francais-technique.md" in skill.read_text(encoding="utf-8")
    assert text not in effective_instructions(ROOT, "redacteur-pedagogique")
    assert "Aucune correction automatique" in text
    assert "corpus non exécuté" in (
        ROOT / "docs/validation/RELECTURE_LINGUISTIQUE_R02.md"
    ).read_text(encoding="utf-8")
