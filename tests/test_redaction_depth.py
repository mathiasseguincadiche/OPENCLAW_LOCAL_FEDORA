"""R08 is available on demand, with review questions rather than automatic judgments."""
from pathlib import Path

from clawfedora.agents import SKILL_RESOURCES, effective_instructions
from clawfedora.document_review import inspect_document

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = "templates/pedagogie/profondeur-pedagogique.md"


def test_depth_resource_and_review() -> None:
    content = (ROOT / RESOURCE).read_text(encoding="utf-8")
    for name in ("expliquer-et-guider", "fiche-cours", "audit-documentaire"):
        assert RESOURCE in SKILL_RESOURCES[name]
        assert "modeles/profondeur-pedagogique.md" in (
            ROOT / "agents" / "_skills" / name / "SKILL.md"
        ).read_text(encoding="utf-8")
    assert content not in effective_instructions(ROOT, "redacteur-pedagogique")
    result = inspect_document(content, "course")
    assert result["editorial_score"] is None
    review = result["learning_depth_review"]
    assert review["assessment"] == "MANUAL_QUESTIONS_ONLY"
    assert len(review["questions"]) == 5
    assert all(q["verdict"] == "NOT_EVALUATED" for q in review["questions"])
