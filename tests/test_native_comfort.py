"""G05: the comfort check of the OpenClaw page keeps its meaning. The page itself is measured
on the candidate, outside CI."""

from __future__ import annotations

import copy
import json
import runpy
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = json.loads((ROOT / "docs/validation/evidence-g05-2026-12-21/comfort-report.json")
                      .read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def verdicts() -> Callable[[dict[str, Any]], dict[str, str]]:
    kept = list(sys.path)
    try:
        module = runpy.run_path(str(ROOT / "scripts/validation/check_native_comfort.py"))
    finally:
        sys.path[:] = kept
    found: Callable[[dict[str, Any]], dict[str, str]] = module["verdicts"]
    return found


def test_the_evidence_supports_its_verdicts(
        verdicts: Callable[[dict[str, Any]], dict[str, str]]) -> None:
    assert verdicts(EVIDENCE) == EVIDENCE["verdicts"]
    assert set(EVIDENCE["verdicts"].values()) == {"PASS"} and len(EVIDENCE["verdicts"]) == 17
    text = json.dumps(EVIDENCE)
    assert "/home/" not in text and "password" not in text.lower()


def _set(*path: Any) -> Callable[[dict[str, Any]], None]:
    *way, last, value = path

    def change(report: dict[str, Any]) -> None:
        for step in way:
            report = report[step]
        report[last] = value
    return change


NEW_RULE = [{"id": "color-contrast", "impact": "serious", "count": 1, "where": ["p"]}]


@pytest.mark.parametrize(("verdict", "change"), [
    ("page_in_french", _set("rules", "look dark", "lang", "en")),
    ("both_themes_follow_the_desktop", _set("rules", "look dark", "theme", "light")),
    ("rules_ran_on_a_rich_page", _set("rules", "look light", "rich", False)),
    ("rules_ran_on_a_rich_page", _set("rules", "rules dark skills", "passed", 0)),
    ("only_known_rule_defects", _set("rules", "rules light chat", "violations", NEW_RULE)),
    ("only_known_rule_defects", lambda r: r["rules"].pop("rules dark chat")),
    ("no_sideways_scrolling", _set("sizes", "size 320 projects", "overflow", 40)),
    ("message_field_usable_at_every_size", _set("sizes", "size zoom200 chat", "composer", False)),
    ("message_field_usable_at_every_size", _set("sizes", "size 320 chat", "rich", False)),
    ("nothing_cut_by_the_right_edge", _set("sizes", "size 320 chat", "cut", ["td Rôle"])),
    ("only_known_covered_controls", _set("sizes", "size 390 sessions", "covered", ["Projets"])),
    ("only_known_covered_controls", lambda r: r["sizes"].pop("size 390 sessions")),
    ("conversation_without_a_mouse", _set("keyboard", "command", "sent", False)),
    ("conversation_without_a_mouse",
     _set("keyboard", "command with a word", "sent", False)),
    ("end_of_answer_announced", _set("keyboard", "announced before", ["Terminé"])),
    ("every_control_named_and_focus_visible", _set("keyboard", "tabs", 3, "steady", False)),
    ("conversation_without_a_mouse", _set("keyboard", "new conversation", "body")),
    ("answer_stopped_from_the_keyboard", _set("keyboard", "stopped", "still", False)),
    ("conversation_named_after_its_question", _set("keyboard", "names", "New session")),
    ("end_of_answer_announced", _set("keyboard", "announced", ["Connecté"])),
    ("whole_page_reached_with_tab", lambda r: r["keyboard"]["tabs"].__delitem__(slice(25, None))),
    ("every_control_named_and_focus_visible", _set("keyboard", "tabs", 3, "visible", False)),
    ("every_control_named_and_focus_visible", _set("keyboard", "tabs", 3, "name", "")),
    ("skip_links_first", _set("keyboard", "tabs", 0, "name", "Sessions")),
    ("outage_said_on_the_page", _set("outage", "outage", "Connecté")),
    ("cleanup_complete", _set("cleanup", "gateway", "group_empty", False)),
])
def test_a_worse_page_fails_its_verdict(
        verdicts: Callable[[dict[str, Any]], dict[str, str]], verdict: str,
        change: Callable[[dict[str, Any]], None]) -> None:
    report = copy.deepcopy(EVIDENCE)
    change(report)
    assert verdicts(report)[verdict] == "FAIL"
