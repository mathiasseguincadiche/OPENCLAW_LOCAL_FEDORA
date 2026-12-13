"""F03a: never send protected Markdown or rewrite a source with imported suggestions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_grammar_review import _json, _sha, main, prepare, review


def _result(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": 1, "plan_sha256": _sha(_json(plan)), "engine": "fixture",
        "segments": [{"id": segment["id"], "sha256": segment["sha256"], "matches": []}
                     for segment in plan["segments"]],
    }


def test_protected_markdown_and_technical_values_do_not_leave_source() -> None:
    text = (
        "# Guide\n\nLes services répond correctement.\n\n"
        "La procédure explique le mécanisme.\nElle précise les conditions.\n\n"
        "> Citation exacte.\n\n- Liste privée.\n\n"
        "| A |\n| --- |\n| Valeur |\n\n"
        "~~~bash\nsudo dnf install exemple\n~~~\n\n"
        "Lire \x60un fichier\x60 avant de continuer.\n\n"
        "[Lien](https://example.invalid)\n\n"
        "Le dossier /etc est présent.\n\n"
        "Le délai vaut 2 secondes.\n\n"
        "PostgreSQL fonctionne.\n\n"
        "Le produit Relais reste disponible.\n\n"
        "Les **services** répondent.\n"
    )
    plan = prepare(text, ["Relais"])
    assert [row["text"] for row in plan["segments"]] == [
        "Les services répond correctement.",
        "La procédure explique le mécanisme.\nElle précise les conditions.",
    ]
    assert plan["segments"][0]["start_line"] == 3
    assert plan["segments"][1]["end_line"] == 6
    assert plan["engine_executed"] is False
    assert plan["manual_privacy_review_required"] is True
    assert "sudo" not in str(plan) and "/etc" not in str(plan)


def test_utf16_offsets_and_empty_replacement_are_localized() -> None:
    text = "Le service 😃 répondent."
    plan = prepare(text, [])
    result = _result(plan)
    offset = len("Le service 😃 ".encode("utf-16-le")) // 2
    result["segments"][0]["matches"] = [{
        "offset": offset, "length": 9, "rule": "AGREEMENT",
        "replacements": ["répond", ""],
    }]
    report = review(text, plan, result)
    signal = report["suggestions"][0]
    assert text[signal["start_offset"]:signal["end_offset"]] == "répondent"
    assert signal["verdict"] == "NOT_EVALUATED"
    assert report["automatic_rewrite"] is False and report["editorial_score"] is None
    result["segments"][0]["matches"][0]["offset"] = len("Le service ".encode("utf-16-le")) // 2 + 1
    with pytest.raises(ValueError, match="UTF-16"):
        review(text, plan, result)


def test_replay_rejects_modified_source_incomplete_results_and_duplicates() -> None:
    text = "Le service répond.\n\nLes services répondent."
    plan = prepare(text, [])
    result = _result(plan)
    with pytest.raises(ValueError):
        review(text + "!", plan, result)
    with pytest.raises(ValueError):
        review(text, plan, {**result, "segments": result["segments"][:1]})
    with pytest.raises(ValueError):
        review(text, plan, {**result, "segments": [result["segments"][0]] * 2})
    result["segments"][0]["sha256"] = "a" * 64
    with pytest.raises(ValueError):
        review(text, plan, result)


def test_private_operator_exchange_does_not_overwrite(tmp_path: Path,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    tmp_path.chmod(0o700)
    for name, value in (
        ("source.md", "Les services répond correctement."),
        ("settings.json", json.dumps({"protected_terms": []})),
    ):
        target = tmp_path / name
        target.write_text(value)
        target.chmod(0o600)
    monkeypatch.setattr("sys.argv", ["grammar", "prepare", "--folder", str(tmp_path)])
    assert main() == 0
    plan_path = tmp_path / "plan.json"
    assert plan_path.stat().st_mode & 0o777 == 0o600
    plan = json.loads(plan_path.read_bytes())
    assert main() == 2
    result = tmp_path / "result.json"
    result.write_bytes(_json(_result(plan)))
    result.chmod(0o600)
    monkeypatch.setattr("sys.argv", ["grammar", "review", "--folder", str(tmp_path)])
    assert main() == 0
    assert json.loads((tmp_path / "review.json").read_bytes())["suggestion_count"] == 0
    assert (tmp_path / "source.md").read_text() == "Les services répond correctement."
    assert main() == 2


def test_segment_and_source_budgets_are_visible() -> None:
    plan = prepare("Le service répond.\n\n" * 50, [])
    assert len(plan["segments"]) == 48
    assert [row["reason"] for row in plan["skipped_paragraphs"]] == ["SEGMENT_BUDGET"] * 2
    with pytest.raises(ValueError):
        prepare("a" * 12001, [])
