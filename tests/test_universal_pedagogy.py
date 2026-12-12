"""Reference resources and review signals, not measured learning outcomes."""

from pathlib import Path

from clawfedora.agents import SKILL_RESOURCES, deploy_workspaces
from clawfedora.document_review import inspect_document

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = {
    "linux-processus-services.md",
    "http-trajet-requete.md",
    "ansible-idempotence.md",
    "terraform-etat.md",
}


def test_reference_courses_are_deployed_without_bootstrap_injection(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    for role, skill, expected in (
        ("chef-operations", "expliquer-et-guider", {
            "linux-processus-services.md", "http-trajet-requete.md",
        }),
        ("redacteur-pedagogique", "fiche-cours", REFERENCES),
    ):
        workspace = tmp_path / "workspaces" / role
        folder = workspace / "skills" / skill / "modeles"
        paths = {Path(p).name: ROOT / p for p in SKILL_RESOURCES[skill]}
        prompt = (workspace / "AGENTS.md").read_text(encoding="utf-8")
        for name in expected:
            source = paths[name].read_text(encoding="utf-8")
            assert (folder / name).read_text(encoding="utf-8") == source
            assert source not in prompt
            review = inspect_document(source, "course")
            assert review["editorial_score"] is None
            assert review["structure"]["main_heading_count"] == 1
            assert not review["structure"]["skipped_heading_levels_at"]
            assert review["structure"]["unclosed_code_fence_at"] is None


def test_references_are_discoverable_and_declared_fictitious() -> None:
    index = (ROOT / "docs/PEDAGOGIE_UNIVERSELLE.md").read_text(encoding="utf-8")
    for name in REFERENCES:
        assert f"../templates/pedagogie/{name}" in index
        text = (ROOT / "templates/pedagogie" / name).read_text(encoding="utf-8")
        assert "ficti" in text
    assert "Statut initial : à réaliser" in index


def test_learning_guide_tracks_current_three_models() -> None:
    guide = (ROOT / "docs/fiches/05-apprendre.md").read_text(encoding="utf-8")
    assert "Trois modèles locaux" in guide
    assert all(name in guide for name in ("Qwen 3.5 9B", "Ornith 1.5 9B", "Gemma 4 12B"))
    assert "Deux moteurs locaux" not in guide
