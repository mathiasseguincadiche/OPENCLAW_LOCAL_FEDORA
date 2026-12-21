"""G05-T2b (R02, T-05): no Gateway start without the admission hook active.

The payload shapes are those measured on the candidate (``plugins.list``,
``plugins.inspect``) for an active toolkit, a disabled one, one failing at load and
one without its conversation-hook permission.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from clawfedora import gateway_guard
from clawfedora.gateway_guard import GatewayUnavailable, hook_problems, verify

ROOT = Path(__file__).resolve().parents[1]


def _listing(**toolkit: Any) -> dict[str, Any]:
    entry = {"id": "clawfedora-toolkit", "enabled": True, "state": "enabled",
             "runtime": {"state": "active"}, **toolkit}
    return {"plugins": [{"id": "parallel", "enabled": True, "runtime": {"state": "active"}},
                        entry], "generation": 1}


def _inspection(effective: bool = True) -> dict[str, Any]:
    return {"grants": {"hooks": {
        "allowPromptInjection": {"effective": True},
        "allowConversationAccess": {"effective": effective, "configured": effective},
    }}}


def test_active_toolkit_with_permission_passes() -> None:
    assert hook_problems(_listing(), _inspection()) == []


@pytest.mark.parametrize(("listing", "inspection", "expected"), [
    (_listing(enabled=False, state="disabled", runtime={"state": "disabled"}), _inspection(),
     ["toolkit désactivé", "toolkit non chargé (état : disabled)"]),
    (_listing(runtime={"state": "unloaded", "error": "Error: g05 broken toolkit"}),
     _inspection(), ["toolkit non chargé (état : unloaded)"]),
    (_listing(), _inspection(effective=False),
     ["permission allowConversationAccess non effective (R04)"]),
    ({"plugins": [{"id": "parallel"}]}, {"error": "unknown plugin"},
     ["toolkit absent de l'inventaire du Gateway",
      "permission allowConversationAccess non effective (R04)"]),
    (_listing(runtime=None), _inspection(), ["toolkit non chargé (état : None)"]),
    (_listing(enabled="true"), _inspection(), ["toolkit désactivé"]),
    ([], None, ["toolkit absent de l'inventaire du Gateway",
                "permission allowConversationAccess non effective (R04)"]),
    (_listing(), {"grants": {"hooks": {"allowConversationAccess": {"effective": "yes"}}}},
     ["permission allowConversationAccess non effective (R04)"]),
])
def test_every_missing_hook_case_is_refused(listing: Any, inspection: Any,
                                            expected: list[str]) -> None:
    assert hook_problems(listing, inspection) == expected


def test_verify_waits_for_a_starting_gateway_then_checks() -> None:
    answers: list[Any] = [GatewayUnavailable("démarrage"), GatewayUnavailable("démarrage"),
                          _listing(), _inspection()]
    calls: list[str] = []
    naps: list[float] = []

    def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
        calls.append(method)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if method == "plugins.inspect":
            assert params == {"pluginId": "clawfedora-toolkit"}
        return dict(answer)

    assert verify(call, budget=60, pause=2, clock=lambda: 0.0, sleep=naps.append) == []
    assert calls == ["plugins.list", "plugins.list", "plugins.list", "plugins.inspect"]
    assert naps == [2, 2]


def test_a_silent_gateway_fails_closed_after_the_budget() -> None:
    now = [0.0]

    def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
        raise GatewayUnavailable("plugins.list sans réponse (code 1)")

    def sleep(seconds: float) -> None:
        now[0] += seconds

    problems = verify(call, budget=10, pause=3, clock=lambda: now[0], sleep=sleep)
    assert problems == ["Gateway muet : plugins.list sans réponse (code 1)"]
    assert now[0] >= 10


def test_main_prints_a_verdict_and_fails_the_start(monkeypatch: pytest.MonkeyPatch,
                                                  capsys: pytest.CaptureFixture[str],
                                                  tmp_path: Path) -> None:
    answers = {"plugins.list": _listing(runtime={"state": "unloaded"}),
               "plugins.inspect": _inspection()}
    monkeypatch.setattr(gateway_guard, "cli_call",
                        lambda runtime: lambda method, params: answers[method])
    assert gateway_guard.main([str(tmp_path)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out == {"result": "refused", "problems": ["toolkit non chargé (état : unloaded)"]}
    answers["plugins.list"] = _listing()
    assert gateway_guard.main([str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"result": "admission_hook_active",
                                                   "problems": []}


def test_main_refuses_without_openclaw_and_on_bad_usage(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
        tmp_path: Path) -> None:
    monkeypatch.setattr(gateway_guard.shutil, "which", lambda *a, **k: None)
    monkeypatch.setattr("clawfedora.core_config.openclaw_environment",
                        lambda runtime: {"PATH": "/nonexistent"})
    assert gateway_guard.main([str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().out)["problems"] == ["OpenClaw introuvable"]
    assert gateway_guard.main([]) == 2
    assert gateway_guard.main(["relative/runtime"]) == 2


def test_cli_call_reads_the_rpc_payload_and_maps_failures(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("clawfedora.core_config.openclaw_environment",
                        lambda runtime: {"PATH": "/opt/claw/bin"})
    monkeypatch.setattr(gateway_guard.shutil, "which", lambda *a, **k: "/opt/claw/bin/openclaw")
    seen: list[list[str]] = []
    results = [subprocess.CompletedProcess([], 0, stdout=json.dumps(_listing()), stderr=""),
               subprocess.CompletedProcess([], 1, stdout="", stderr="gateway closed"),
               subprocess.CompletedProcess([], 0, stdout="not json", stderr="")]

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        assert kwargs["cwd"] == "/" and kwargs["env"] == {"PATH": "/opt/claw/bin"}
        return results.pop(0)

    monkeypatch.setattr(gateway_guard.subprocess, "run", run)
    call = gateway_guard.cli_call(tmp_path)
    assert call("plugins.list", {}) == _listing()
    assert seen[0][:5] == ["/opt/claw/bin/openclaw", "gateway", "call", "plugins.list",
                           "--params"]
    for _ in range(2):
        with pytest.raises(GatewayUnavailable):
            call("plugins.inspect", {"pluginId": "clawfedora-toolkit"})


def test_daily_gateway_unit_runs_the_guard_after_start() -> None:
    script = (ROOT / "scripts/linux/11_daily_profile.sh").read_text(encoding="utf-8")
    assert ('ExecStartPost=$RUNTIME_ROOT/runtime/venv/bin/python -I -m '
            'clawfedora.gateway_guard "$RUNTIME_ROOT"') in script
    assert "TimeoutStartSec=240" in script
    # The guard needs more than the default start timeout: its own budget plus startup.
    assert gateway_guard.BUDGET_S < 240


def test_module_runs_as_a_script_entry_point() -> None:
    done = subprocess.run([sys.executable, "-m", "clawfedora.gateway_guard"],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 2 and "usage" in done.stderr
