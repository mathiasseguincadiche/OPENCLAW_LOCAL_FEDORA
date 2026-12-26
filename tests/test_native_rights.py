"""R18: what the daily identity may do in OpenClaw, and the measure that supports it."""

from __future__ import annotations

import json
import re
import runpy
import sys
from pathlib import Path
from typing import Any

import pytest

from clawfedora import relay

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/validation/evidence-g05-2026-12-21/rights-report.json"


@pytest.fixture(scope="module")
def check() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "scripts/validation"))
    return runpy.run_path(str(ROOT / "scripts/validation/check_native_rights.py"))


@pytest.fixture
def evidence() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(EVIDENCE.read_text())
    return data


def test_the_relay_announces_the_very_rights_of_each_identity() -> None:
    text = (ROOT / "config/relay/Caddyfile").read_text()
    for user, scopes in relay.IDENTITIES.items():
        assert re.search(rf"import identite {user} \S+ \d+ {re.escape(','.join(scopes))}\n", text)


def test_every_command_asks_for_a_right_that_the_daily_identity_holds() -> None:
    """The host compares the names exactly: ``operator.read`` would refuse the person."""
    text = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text()
    asked = re.findall(r'^  \["\w+", ".*", "(operator\.[a-z.]+)"\],$', text, re.M)
    assert len(asked) == 32
    assert set(asked) == {"operator.sessions.read", "operator.sessions.write"}
    assert set(asked) <= set(relay.IDENTITIES["quotidien"])


def test_the_evidence_supports_its_verdicts(check: dict[str, Any], evidence: dict[str, Any]
                                            ) -> None:
    assert check["verdicts"](evidence) == evidence["verdicts"]
    assert set(evidence["verdicts"].values()) == {"PASS"} and len(evidence["verdicts"]) == 14
    text = json.dumps(evidence)
    assert "/home/" not in text and "$2a$" not in text


@pytest.mark.parametrize(("path", "value", "verdict"), [
    ("scopes/daily", ["operator.write"], "rights_as_configured"),
    ("scopes/witness", ["operator.read"], "rights_as_configured"),
    ("write/tts.enable", [None, "ok"], "whole_table_answered"),
    # Answering at all, even with an error about the parameters, is being reached.
    ("write/tts.enable", ["reached:INVALID_REQUEST", "ok"],
     "writes_outside_its_conversations_refused"),
    ("write/tools.invoke", ["reached:FORBIDDEN", "ok"],
     "sensitive_methods_were_open_and_are_refused"),
    ("write/tools.invoke", ["refused", "refused"], "sensitive_methods_were_open_and_are_refused"),
    ("admin/config.patch", "ok", "administration_refused"),
    ("announced/secrets.store.set", "ok", "announced_methods_limited_to_answers"),
    ("read/users.github.authorize.start", "ok", "accounts_and_logs_unread"),
    ("beyond/0/1", "ok", "nothing_more_through_open_methods"),
    ("beyond_asks_no_model", False, "nothing_more_through_open_methods"),
    ("talk/2/answered", False, "daily_conversations_answer"),
    ("other/daily", "ok", "administrator_conversation_left_alone"),
    ("commands/~1projets", ["ok", ["assistant", "⚠️ This command requires gateway scope"]],
     "project_commands_answer"),
    ("browser/inference", False, "browser_answers_with_these_rights"),
    ("climb/administration", ["refused", "ok"], "approved_upgrade_changes_nothing"),
    ("climb/approved", [], "approved_upgrade_changes_nothing"),
    ("cleanup/gateway/group_empty", False, "cleanup_complete"),
])
def test_each_verdict_can_fail(check: dict[str, Any], evidence: dict[str, Any], path: str,
                               value: Any, verdict: str) -> None:
    node: Any = evidence
    *parents, last = [part.replace("~1", "/") for part in path.split("/")]
    for key in parents:
        node = node[int(key) if isinstance(node, list) else key]
    place = int(last) if isinstance(node, list) else last
    assert node[place] != value
    node[place] = value
    assert check["verdicts"](evidence)[verdict] == "FAIL"


def test_the_terminal_never_opens_the_conversation_of_the_browser(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first identity to write in a conversation owns it: an administrator must not
    take ``main``, which the browser of ``quotidien`` opens."""
    started: list[list[str]] = []
    monkeypatch.setattr(relay, "agent_environment", lambda _runtime: {})
    monkeypatch.setattr(relay, "local_password", lambda _runtime: "")
    monkeypatch.setattr(relay.os, "chdir", lambda _path: None)
    monkeypatch.setattr(relay.os, "execvpe", lambda _file, args, _env: started.append(args))
    relay.open_terminal(tmp_path, "openclaw", "auditeur-qualite")
    assert started == [["openclaw", "tui", "--session", "agent:auditeur-qualite:terminal"]]
