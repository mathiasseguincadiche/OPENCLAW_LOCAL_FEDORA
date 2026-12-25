"""The toolkit's admission hooks (G05-T2a), driven in Node with a fake helper process."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

FAKE_HELPER = r'''#!/usr/bin/env python3
import json, os, sys, time
runtime = os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"]
request = json.loads(sys.stdin.readline())
def log(name, value):
    with open(os.path.join(runtime, name), "a") as out:
        out.write(value + "\n")
log("requests", json.dumps({"argv": sys.argv[1:], "request": request, "env": sorted(os.environ)}))
def reply(decision, message=""):
    print(json.dumps({"decision": decision, "message": message})); sys.stdout.flush()
if request.get("op") == "end":
    log("ended", request["runId"]); reply("ended"); sys.exit(0)
if request.get("op") == "renew":
    path = os.path.join(runtime, "renew")
    ok = os.path.exists(path) and open(path).read().strip() == "ok"
    reply("renewed" if ok else "refused", "" if ok else "exclusivité perdue")
    sys.exit(0 if ok else 2)
mode = open(os.path.join(runtime, "mode")).read().strip()
if mode == "crash":
    sys.exit(3)
if mode == "hang":
    time.sleep(60)
if mode == "garbage":
    print("pas du json"); sys.stdout.flush(); sys.exit(0)
if mode == "refused":
    reply("refused", "un tour est déjà en cours"); sys.exit(2)
if mode == "native-dies":
    reply("native"); sys.exit(9)  # the helper is killed right after admission
if request.get("op") == "compact":
    if mode == "busy-once" and not os.path.exists(os.path.join(runtime, "tried")):
        log("tried", "x"); reply("refused", "un tour ClawFedora est déjà en cours"); sys.exit(2)
    reply("compaction"); sys.stdin.read(); log("eof", request["sessionKey"]); sys.exit(0)
reply(mode)
if mode == "native":
    for line in sys.stdin:
        message = json.loads(line)
        if message.get("op") == "end" and message.get("runId") == request["runId"]:
            log("released", json.dumps(message, sort_keys=True)); sys.exit(0)
    log("eof", request["runId"]); sys.exit(3)
'''


def _run(tmp_path: Path, steps: list[dict[str, object]]) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CLAWFEDORA_REQUIRE_NODE") == "1":
            pytest.fail("Node est requis pour vérifier le hook d'admission")
        pytest.skip("Node absent")
    helper = tmp_path / "runtime/venv/bin/python"
    helper.parent.mkdir(parents=True)
    helper.write_text(FAKE_HELPER)
    helper.chmod(0o700)
    result = subprocess.run(
        [node, str(ROOT / "tests/js/toolkit_admission.mjs"),
         str(ROOT / "plugins/clawfedora-toolkit/index.mjs"), str(tmp_path), json.dumps(steps)],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": os.environ.get("PATH", os.defpath), "HOME": str(tmp_path),
             "OPENCLAW_GATEWAY_TOKEN": "x" * 40},
    )
    value: dict[str, object] = json.loads(result.stdout)
    return value


def _requests(tmp_path: Path) -> list[dict[str, object]]:
    path = tmp_path / "requests"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _blocked(result: object) -> bool:
    return isinstance(result, dict) and isinstance(result.get("outcome"), dict) and (
        result["outcome"].get("outcome") == "block"
        and result["outcome"].get("reason") == "clawfedora-admission"
    )


def _context(run_id: str, prompt: str = "bonjour", **extra: object) -> dict[str, object]:
    value: dict[str, object] = {
        "agentId": "chef-operations", "sessionKey": "agent:chef-operations:main",
        "sessionId": "s-" + run_id, "runId": run_id, "modelProviderId": "ollama",
        "modelId": "m", "channel": None, "messageProvider": None, "channelId": None,
        "chatId": None, "senderId": None, "trigger": "user",
        "promptSha256": hashlib.sha256(prompt.encode()).hexdigest(),
    }
    value.update(extra)
    return value


def test_hooks_are_registered_within_the_gateway_budget(tmp_path: Path) -> None:
    result = _run(tmp_path, [])
    registered = result["registered"]
    assert isinstance(registered, dict)
    # No gateway_stop release: stopping the Gateway is not an attested end.
    assert set(registered) == {
        "before_agent_run", "agent_end", "before_tool_call", "before_message_write",
        "message_received", "before_dispatch", "before_compaction", "after_compaction"}
    assert registered["before_agent_run"] == {"timeoutMs": 14000}


def test_internal_and_native_admissions_end_only_with_agent_end(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        {"name": "internal", "runId": "r1", "mode": "internal", "prompt": "é\u00a0x"},
        {"name": "native", "runId": "r2", "mode": "native"},
        {"name": "wait", "action": "pause", "mode": "native"},
        {"name": "end-internal", "action": "end", "runId": "r1", "mode": "native"},
        {"name": "end-native", "action": "end", "runId": "r2", "mode": "native"},
        # An agent_end for a run never admitted does nothing.
        {"name": "end-unknown", "action": "end", "runId": "r7", "mode": "native"},
    ])
    assert result["internal"]["outcome"] is None
    assert result["native"]["outcome"] is None
    assert result["wait"]["released"] == [] and result["wait"]["ended"] == []
    # Internal run: a fresh helper removes its record with the full admitted context.
    assert result["end-internal"]["ended"] == ["r1"]
    # Native run: the holding helper receives the end of exactly its run.
    assert [json.loads(item) for item in result["end-native"]["released"]] == [
        {"op": "end", **_context("r2")}]
    assert result["end-unknown"]["ended"] == ["r1"]
    assert result["end-unknown"]["eof"] == []
    requests = _requests(tmp_path)
    first = requests[0]
    assert first["argv"] == ["-m", "clawfedora.native_admission"]
    assert first["request"] == {"op": "admit", **_context("r1", "é\u00a0x")}
    assert requests[2]["request"] == {"op": "end", **_context("r1", "é\u00a0x")}
    # The helper inherits the toolkit's narrow environment: never the Gateway token.
    assert "OPENCLAW_GATEWAY_TOKEN" not in first["env"]


def test_a_retry_with_the_same_context_is_rechecked_by_the_helper(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        {"name": "native", "runId": "r2", "mode": "native"},
        {"name": "retry-ok", "runId": "r2", "mode": "refused", "renew": "ok"},
        {"name": "retry-lost", "runId": "r2", "mode": "refused", "renew": "refused"},
        {"name": "end", "action": "end", "runId": "r2", "mode": "native"},
    ])
    assert result["retry-ok"]["outcome"] is None
    assert _blocked(result["retry-lost"])
    assert "exclusivité perdue" in result["retry-lost"]["outcome"]["message"]
    ops = [item["request"]["op"] for item in _requests(tmp_path)]
    assert ops == ["admit", "renew", "renew"]
    assert _requests(tmp_path)[1]["request"] == {"op": "renew", **_context("r2")}


RETRY_CHANGES = {
    "provider": {"modelProviderId": "openai"},
    "model": {"modelId": "autre"},
    "agent": {"agentId": "auditeur-qualite"},
    "session-key": {"sessionKey": "agent:chef-operations:other"},
    "session-id": {"sessionId": "autre"},
}


@pytest.mark.parametrize("name", [*sorted(RETRY_CHANGES), "prompt"])
@pytest.mark.parametrize("mode", ["internal", "native"])
def test_a_retry_is_never_admitted_on_its_run_id_alone(
    tmp_path: Path, name: str, mode: str,
) -> None:
    retry: dict[str, object] = {"name": "retry", "runId": "r2", "mode": mode, "renew": "ok"}
    if name == "prompt":
        retry["prompt"] = "bonjour modifié"
    else:
        retry["ctx"] = RETRY_CHANGES[name]
    result = _run(tmp_path, [
        {"name": "first", "runId": "r2", "mode": mode},
        retry,
        {"name": "end", "action": "end", "runId": "r2", "mode": mode},
    ])
    assert result["first"]["outcome"] is None
    assert _blocked(result["retry"])
    assert "contexte admis" in result["retry"]["outcome"]["message"]
    # Refused in the plugin, before any helper call; the admitted run still ends.
    assert [item["request"]["op"] for item in _requests(tmp_path)] == ["admit", "end"] if (
        mode == "internal") else ["admit"]
    if mode == "native":
        assert len(result["end"]["released"]) == 1


# CA-572-04: agent_end fields that differ from the admitted run (all of them are
# present in the candidate's agent_end context), or an event of another run.
END_CHANGES: dict[str, dict[str, object]] = {
    "agent": {"ctx": {"agentId": "auditeur-qualite"}},
    "agent-and-session": {"ctx": {"agentId": "auditeur-qualite",
                                  "sessionKey": "agent:auditeur-qualite:main",
                                  "sessionId": "autre"}},
    "session-key": {"ctx": {"sessionKey": "agent:chef-operations:other"}},
    "session-id": {"ctx": {"sessionId": "autre"}},
    "provider": {"ctx": {"modelProviderId": "openai"}},
    "model": {"ctx": {"modelId": "autre"}},
    "origin": {"ctx": {"channel": "webchat", "messageProvider": "webchat"}},
    "sender": {"ctx": {"senderId": "cli"}},
    "trigger": {"ctx": {"trigger": "heartbeat"}},
    "event-run": {"event": {"runId": "r9", "success": True}},
    "event-without-run": {"event": {"success": True}},
    "no-event": {"event": None},
}


@pytest.mark.parametrize("name", sorted(END_CHANGES))
@pytest.mark.parametrize("mode", ["internal", "native"])
def test_agent_end_of_another_context_attests_nothing(
    tmp_path: Path, name: str, mode: str,
) -> None:
    result = _run(tmp_path, [
        {"name": "first", "runId": "r2", "mode": mode},
        {"name": "forged", "action": "end", "runId": "r2", "mode": mode, **END_CHANGES[name]},
        {"name": "genuine", "action": "end", "runId": "r2", "mode": mode},
    ])
    assert result["first"]["outcome"] is None
    # No end reached any helper: the record stays and the lock stays held.
    assert result["forged"]["ended"] == [] and result["forged"]["released"] == []
    assert result["forged"]["eof"] == []
    assert [item["request"]["op"] for item in _requests(tmp_path)][:1] == ["admit"]
    # The admission is kept, so the genuine agent_end of the run still attests it.
    if mode == "internal":
        assert result["genuine"]["ended"] == ["r2"]
        assert _requests(tmp_path)[-1]["request"] == {"op": "end", **_context("r2")}
    else:
        assert [json.loads(item) for item in result["genuine"]["released"]] == [
            {"op": "end", **_context("r2")}]


def test_the_end_request_carries_the_agent_end_context(tmp_path: Path) -> None:
    """The helper compares what agent_end reported, not a copy of the admission."""
    http = {"channel": "webchat", "messageProvider": "webchat", "channelId": "webchat",
            "chatId": "webchat"}
    result = _run(tmp_path, [
        {"name": "first", "runId": "r4", "mode": "internal", "ctx": http},
        {"name": "end", "action": "end", "runId": "r4", "mode": "internal", "ctx": http},
    ])
    assert result["end"]["ended"] == ["r4"]
    assert _requests(tmp_path)[-1]["request"] == {"op": "end", **_context("r4", **http)}


def test_a_dead_native_helper_blocks_retries_and_agent_end_still_attests(
    tmp_path: Path,
) -> None:
    result = _run(tmp_path, [
        {"name": "native", "runId": "r3", "mode": "native-dies"},
        {"name": "wait", "action": "pause", "mode": "native"},
        {"name": "retry", "runId": "r3", "mode": "native", "renew": "ok"},
        {"name": "end", "action": "end", "runId": "r3", "mode": "native"},
    ])
    assert result["native"]["outcome"] is None
    assert _blocked(result["retry"])
    assert "incertaine" in result["retry"]["outcome"]["message"]
    # agent_end falls back to a fresh helper that removes the record of that run.
    assert result["end"]["ended"] == ["r3"]
    assert [item["request"]["op"] for item in _requests(tmp_path)] == ["admit", "end"]


@pytest.mark.parametrize("mode", ["refused", "crash", "garbage"])
def test_refusal_crash_or_bad_answer_blocks_the_turn(tmp_path: Path, mode: str) -> None:
    result = _run(tmp_path, [{"name": "turn", "runId": "r1", "mode": mode}])
    assert _blocked(result["turn"])
    if mode == "refused":
        assert "déjà en cours" in result["turn"]["outcome"]["message"]


def test_missing_runtime_or_run_id_blocks_without_starting_the_helper(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        {"name": "no-runtime", "runId": "r1", "mode": "internal", "noRuntime": True},
        {"name": "no-run", "runId": "", "mode": "internal"},
    ])
    assert _blocked(result["no-runtime"])
    assert _blocked(result["no-run"])
    assert _requests(tmp_path) == []


def test_a_silent_helper_is_killed_and_the_turn_blocked_before_the_hook_budget(
    tmp_path: Path,
) -> None:
    result = _run(tmp_path, [{"name": "turn", "runId": "r1", "mode": "hang"}])
    assert _blocked(result["turn"])
    assert 9000 <= result["turn"]["ms"] < 14000


MAIN, OTHER = "agent:chef-operations:main", "agent:chef-operations:autre"


def _step(name: str, action: str = "compaction", mode: str = "native",
          **extra: object) -> dict[str, object]:
    return {"name": name, "action": action, "mode": mode, **extra}


def _ops(tmp_path: Path) -> list[object]:
    return [item["request"].get("op") for item in _requests(tmp_path)]  # type: ignore[attr-defined]


def test_a_compaction_outside_a_turn_is_admitted_until_it_is_over(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        _step("open"), _step("idle", "pause"), _step("other", hook="after_compaction",
                                                     sessionKey=OTHER),
        _step("done", hook="after_compaction")])
    (request,) = _requests(tmp_path)
    assert request["request"] == {"op": "compact", "agentId": "chef-operations",
                                  "sessionKey": MAIN, "sessionId": "s-1"}
    assert result["idle"]["eof"] == result["other"]["eof"] == []  # type: ignore[index]
    assert result["done"]["eof"] == [MAIN]  # type: ignore[index]


def test_the_next_turn_of_the_conversation_closes_a_failed_compaction(tmp_path: Path) -> None:
    # The host says nothing when a compaction fails.
    result = _run(tmp_path, [_step("open"), _step("turn", "run", runId="r1")])
    assert result["turn"]["outcome"] is None  # type: ignore[index]
    assert result["turn"]["eof"] == [MAIN]  # type: ignore[index]
    assert _ops(tmp_path) == ["compact", "admit"]


def test_a_compaction_during_a_turn_runs_under_that_turn(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        _step("turn", "run", runId="r1"), _step("inside"),
        _step("after", hook="after_compaction"), _step("other", sessionKey=OTHER)])
    assert _ops(tmp_path) == ["admit", "compact"]
    assert result["after"]["eof"] == []  # type: ignore[index]


def test_a_compaction_waits_for_the_lock_but_not_after_another_refusal(tmp_path: Path) -> None:
    _run(tmp_path, [_step("open", mode="busy-once")])
    assert _ops(tmp_path) == ["compact", "compact"]


def test_a_refused_or_broken_compaction_admission_admits_nothing(tmp_path: Path) -> None:
    result = _run(tmp_path, [_step("crash", mode="crash"), _step("garbage", mode="garbage"),
                             _step("done", hook="after_compaction")])
    assert _ops(tmp_path) == ["compact", "compact"]  # one try each: only a busy lock is retried
    assert result["done"]["eof"] == []  # type: ignore[index]


def test_a_second_compaction_replaces_the_failed_one(tmp_path: Path) -> None:
    # The failed one would otherwise keep the lock the second needs.
    result = _run(tmp_path, [_step("first"), _step("second")])
    assert _ops(tmp_path) == ["compact", "compact"]
    assert result["second"]["eof"] == [MAIN]  # type: ignore[index]
