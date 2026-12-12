"""R10: original examples are deployed on demand, not injected or treated as evidence."""
from pathlib import Path

from clawfedora.agents import SKILL_RESOURCES, effective_instructions
from clawfedora.document_review import inspect_document

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "templates/editorial/etalons/"
EXAMPLES = {
    "readme-relais.md": "readme",
    "cours-cache-http.md": "course",
    "procedure-restauration.md": "procedure",
    "architecture-file.md": "architecture",
    "audit-sources.md": "proof",
    "dossier-continuite.md": "course",
}


def test_examples_are_distinct_bounded_and_not_injected() -> None:
    for name, kind in EXAMPLES.items():
        resource = PREFIX + name
        content = (ROOT / resource).read_text(encoding="utf-8")
        review = inspect_document(content, kind)
        assert review["editorial_score"] is None
        assert review["structure"]["main_heading_count"] == 1
        assert not review["structure"]["skipped_heading_levels_at"]
        assert "Avant :" in content and "Après :" in content
        assert "fictif" in content[:350].casefold()
        assert resource in SKILL_RESOURCES["audit-documentaire"]
        assert content not in effective_instructions(ROOT, "redacteur-pedagogique")
        assert content not in effective_instructions(ROOT, "architecte-solutions")


def test_reference_selection_is_role_specific() -> None:
    for skill in (
        "fiche-cours", "depot-github", "commandes-procedures",
        "audit-documentaire", "decision-architecture",
    ):
        resources = SKILL_RESOURCES[skill]
        assert "templates/editorial/choisir-etalon.md" in resources
        guidance = (ROOT / "agents" / "_skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        for resource in resources:
            if resource.startswith(PREFIX):
                assert f"modeles/{Path(resource).name}" in guidance
