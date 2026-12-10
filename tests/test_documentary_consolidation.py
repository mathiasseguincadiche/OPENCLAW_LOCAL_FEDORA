"""Regression tests for the active local-only security documentation."""

from pathlib import Path

from clawfedora.core_config import root_contract

ROOT = Path(__file__).resolve().parents[1]


def test_security_documentation_matches_local_only_policy() -> None:
    policy = root_contract(ROOT, "core/model_routing.yaml")["policy"]
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert policy["local_only"] is True
    assert policy["cloud_models_supported"] is False
    assert "Inférence exclusivement locale" in security
    assert "désactivé tant que tu ne l'actives pas" not in security
    assert "Quand le cloud est actif" not in security
    assert "local-retire-cloud" not in security
    assert "cloud_policy.yaml" in security


def test_ornith_guide_does_not_describe_retired_agent_mapping() -> None:
    guide = (ROOT / "docs/BOUCLE_ORNITH_EDIT_TEST.md").read_text(encoding="utf-8")
    assert "six agents Qwen" not in guide
    assert "Qwen pour le mentor" in guide
    assert "Gemma pour les cinq spécialistes" in guide
