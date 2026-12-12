"""Revision signals preserve historical blockers without claiming independent review."""
from pathlib import Path

import pytest

from clawfedora.agent_tools import invoke
from clawfedora.agents import SKILL_RESOURCES, deploy_workspaces
from clawfedora.document_review import BLOCKERS
from clawfedora.document_revision_audit import revision_review

ROOT = Path(__file__).resolve().parents[1]
BEFORE = (
    "# Guide\n\nVérifier \x60command_old\x60 et [source](https://example.invalid/a).\n\n"
    "> Limite.\n"
)
AFTER = "# Guide\n\nVérifier \x60command_new\x60 et [source](https://example.invalid/b).\n"


def test_reduced_occurrences_and_changed_lines_without_prose() -> None:
    result = revision_review(BEFORE, AFTER)
    assert result["baseline_sha256"] != result["candidate_sha256"]
    assert result["hunk_count"] >= 1
    assert {row["rule"] for row in result["preservation_signals"]} == {
        "inline_code_occurrences_reduced", "link_destination_occurrences_reduced",
        "quotation_occurrences_reduced",
    }
    assert "command_old" not in str(result) and "example.invalid" not in str(result)
    assert [row["id"] for row in result["blocking_criteria"]] == list(BLOCKERS)
    assert all(row["verdict"] == "NOT_EVALUATED" for row in result["blocking_criteria"])
    assert result["editorial_score"] is None
    assert result["independence"] == "NOT_VERIFIED"
    unchanged = revision_review(BEFORE, BEFORE)
    assert unchanged["hunk_count"] == 0 and unchanged["missing_occurrence_count"] == 0
    assert unchanged["editorial_score"] is None


def test_limits_and_duplicate_counts() -> None:
    repeated = "Un \x60token\x60 et un \x60token\x60."
    result = revision_review(repeated, "Un \x60token\x60.")
    assert result["missing_occurrence_count"] == 1
    with pytest.raises(ValueError):
        revision_review("\n" * 2001, "Guide")
    with pytest.raises(ValueError):
        revision_review("x" * 12001, "Guide")


def test_revision_review_optional_in_existing_tool(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    role = "auditeur-qualite"
    workspace = tmp_path / "workspaces" / role
    data = {"kind": "procedure", "content": AFTER}
    assert "revision_review" not in invoke(tmp_path, role, workspace,
                                          "clawfedora_doc_review", data)
    result = invoke(tmp_path, role, workspace, "clawfedora_doc_review",
                    {**data, "baseline": BEFORE})
    assert result["revision_review"] == revision_review(BEFORE, AFTER)
    assert "templates/editorial/audit-redactionnel-avance.md" in SKILL_RESOURCES[
        "audit-documentaire"
    ]


def test_markdown_line_mapping_does_not_split_unicode_separator() -> None:
    result = revision_review("Un texte\u2028avec \x60code\x60.\n\nFin.", "Un texte.\n\nFin.")
    assert result["baseline_lines"] == 3
    assert result["preservation_signals"][0]["baseline_first_line"] == 1
