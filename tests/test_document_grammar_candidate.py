"""F03f: strict candidate translation and isolated command without an installed checker."""
from __future__ import annotations

import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_grammar_review import prepare, review


@pytest.fixture
def candidate(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    folder = Path(__file__).resolve().parents[1] / "scripts/validation"
    monkeypatch.syspath_prepend(str(folder))
    return runpy.run_path(str(folder / "grammalecte_candidate_probe.py"))


def test_candidate_unicode_offsets_and_review(candidate: dict[str, Any]) -> None:
    source = "Un test simple."
    # Use a literal review plan and test the supplementary Unicode conversion separately.
    plan = prepare(source, [])
    raw = json.dumps({
        "version": "2.3.0", "segments": [{"id": "p1", "matches": [{
            "start": 3, "end": 7, "rule": "RULE", "replacements": ["essai", "\n"],
        }]}],
    }).encode()
    result, omitted = candidate["normalize"](raw, plan)
    assert omitted == 1
    checked = review(source, plan, result)
    assert checked["suggestions"][0]["start_offset"] == 3
    assert checked["suggestions"][0]["replacements"] == ["essai"]
    plan["segments"][0]["text"] = "😀abc"
    raw = json.dumps({
        "version": "2.3.0", "segments": [{"id": "p1", "matches": [{
            "start": 1, "end": 3, "rule": "RULE", "replacements": ["x"],
        }]}],
    }).encode()
    result, _ = candidate["normalize"](raw, plan)
    assert result["segments"][0]["matches"][0]["offset"] == 2
    assert result["segments"][0]["matches"][0]["length"] == 2


@pytest.mark.parametrize("version, identifier, end", [
    ("2.2", "p1", 2), ("2.3.0", "p9", 2), ("2.3.0", "p1", 999),
    ("2.3.0", "p1", True),
])
def test_candidate_invalid_output_refused(
    candidate: dict[str, Any], version: str, identifier: str, end: int,
) -> None:
    plan = prepare("Un test simple.", [])
    raw = json.dumps({
        "version": version, "segments": [{"id": identifier, "matches": [{
            "start": 0, "end": end, "rule": "RULE", "replacements": ["x"],
        }]}],
    }).encode()
    with pytest.raises(ValueError):
        candidate["normalize"](raw, plan)


def test_candidate_command_no_mount_or_network(candidate: dict[str, Any]) -> None:
    args = candidate["command"]("sha256:" + "a" * 64, "fixture")
    for flag in ("--network=none", "--pull=never", "--read-only", "--cap-drop=ALL",
                 "--user=65534:65534", "--security-opt=no-new-privileges"):
        assert flag in args
    assert "-v" not in args and "--mount" not in args
    with pytest.raises(ValueError):
        candidate["command"]("latest", "fixture")
