"""R01 charter is discoverable in existing skills without bootstrap injection."""
from pathlib import Path

from clawfedora.agents import SKILL_RESOURCES, effective_instructions
from clawfedora.document_review import inspect_document

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = "templates/editorial/charte-redaction.md"


def test_charter_is_referenced_by_existing_skills() -> None:
    text = (ROOT / RESOURCE).read_text(encoding="utf-8")
    for name in ("depot-github", "commandes-procedures", "fiche-cours", "audit-documentaire"):
        assert RESOURCE in SKILL_RESOURCES[name]
        skill = ROOT / "agents" / "_skills" / name / "SKILL.md"
        assert "modeles/charte-redaction.md" in skill.read_text(encoding="utf-8")
    assert text not in effective_instructions(ROOT, "redacteur-pedagogique")
    review = inspect_document(text, "course")
    assert review["editorial_score"] is None
    assert review["structure"]["main_heading_count"] == 1
    assert not review["structure"]["skipped_heading_levels_at"]
    assert "fictifs" in text


def test_document_architecture_questions_are_adapted_not_verdicts() -> None:
    content = "# Exemple fictif\n\n## Contexte\n\nUne situation."
    procedure = inspect_document(content, "procedure")
    course = inspect_document(content, "course")
    assert procedure["architecture_review"] != course["architecture_review"]
    for result in (procedure, course, inspect_document(content, "journal")):
        review = result["architecture_review"]
        assert review["assessment"] == "MANUAL_QUESTIONS_ONLY"
        assert all(q["verdict"] == "NOT_EVALUATED" for q in review["questions"])
        assert result["editorial_score"] is None


def test_explanation_review_is_not_an_accuracy_verdict() -> None:
    result = inspect_document("# Exemple\n\nUn mécanisme fictif.", "course")
    review = result["explanation_review"]
    assert review["assessment"] == "MANUAL_QUESTIONS_ONLY"
    assert len(review["questions"]) == 5
    assert all(q["verdict"] == "NOT_EVALUATED" for q in review["questions"])
    assert result["editorial_score"] is None


def test_vulgarisation_resource_is_available_without_bootstrap_injection() -> None:
    resource = "templates/editorial/vulgarisation-technique.md"
    content = (ROOT / resource).read_text(encoding="utf-8")
    for name in ("depot-github", "commandes-procedures", "fiche-cours", "audit-documentaire"):
        assert resource in SKILL_RESOURCES[name]
        skill = ROOT / "agents" / "_skills" / name / "SKILL.md"
        assert "modeles/vulgarisation-technique.md" in skill.read_text(encoding="utf-8")
    assert content not in effective_instructions(ROOT, "redacteur-pedagogique")
    assert inspect_document(content, "course")["editorial_score"] is None
