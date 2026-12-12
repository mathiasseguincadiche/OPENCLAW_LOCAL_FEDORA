"""R09: declared facts and dependency order are not a semantic review."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from clawfedora.agent_tools import invoke
from clawfedora.agents import SKILL_RESOURCES, deploy_workspaces, effective_instructions
from clawfedora.document_continuity import continuity_review

ROOT = Path(__file__).resolve().parents[1]
CONTENT = "# Déploiement\n\nUne situation fictive."
RESOURCE = "templates/editorial/continuite-documentaire.md"


def _manifest() -> dict[str, Any]:
    return {
        "facts": {"port": "8080"}, "terms": {"proxy": "reverse proxy"},
        "reviewed_section": "deploy",
        "sections": [
            {"id": "deploy", "sha256": hashlib.sha256(CONTENT.encode()).hexdigest(),
             "depends_on": ["intro"], "facts": {"port": "9090"},
             "terms": {"proxy": "proxy inverse"}},
            {"id": "intro", "sha256": "a" * 64, "depends_on": [],
             "facts": {"other": "undeclared"}, "terms": {}},
        ],
    }


def test_continuity_reports_declarations_without_values() -> None:
    result = continuity_review(CONTENT, _manifest())
    assert result["assessment"] == "DECLARATIONS_ONLY_NO_DOCUMENT_VERDICT"
    assert result["signal_count"] == 4
    assert {row["rule"] for row in result["signals"]} == {
        "prerequisite_not_preceding", "fact_differs_from_registry",
        "term_differs_from_registry", "fact_not_in_registry",
    }
    assert result["sections"] == [
        {"id": "deploy", "content_state": "HASH_MATCHED"},
        {"id": "intro", "content_state": "NOT_READ"},
    ]
    assert "9090" not in str(result) and "proxy inverse" not in str(result)
    with pytest.raises(ValueError):
        continuity_review(CONTENT + "!", _manifest())
    invalid = _manifest()
    invalid["sections"].append(invalid["sections"][0])
    with pytest.raises(ValueError):
        continuity_review(CONTENT, invalid)


def test_continuity_is_optional_in_existing_review(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    role = "auditeur-qualite"
    workspace = tmp_path / "workspaces" / role
    data = {"kind": "procedure", "content": CONTENT}
    assert "continuity_review" not in invoke(tmp_path, role, workspace,
                                            "clawfedora_doc_review", data)
    result = invoke(tmp_path, role, workspace, "clawfedora_doc_review",
                    {**data, "continuity": _manifest()})
    assert result["continuity_review"] == continuity_review(CONTENT, _manifest())
    assert result["editorial_score"] is None


def test_continuity_resource_available_without_bootstrap_injection() -> None:
    content = (ROOT / RESOURCE).read_text(encoding="utf-8")
    for name in ("fiche-cours", "depot-github", "audit-documentaire", "commandes-procedures"):
        assert RESOURCE in SKILL_RESOURCES[name]
        assert "modeles/continuite-documentaire.md" in (
            ROOT / "agents" / "_skills" / name / "SKILL.md"
        ).read_text(encoding="utf-8")
    assert content not in effective_instructions(ROOT, "redacteur-pedagogique")
