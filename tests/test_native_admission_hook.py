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
with open(os.path.join(runtime, "requests"), "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "request": request,
                          "env": sorted(os.environ)}) + "\n")
mode = open(os.path.join(runtime, "mode")).read().strip()
if mode == "crash":
    sys.exit(3)
if mode == "hang":
    time.sleep(60)
if mode == "garbage":
    print("pas du json"); sys.stdout.flush(); sys.exit(0)
if mode == "refused":
    print(json.dumps({"decision": "refused", "message": "un tour est déjà en cours"}))
    sys.exit(2)
print(json.dumps({"decision": mode, "message": ""})); sys.stdout.flush()
if mode == "native":
    sys.stdin.read()
    with open(os.path.join(runtime, "released"), "a") as log:
        log.write(request["runId"] + "\n")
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


def test_hooks_are_registered_within_the_gateway_budget(tmp_path: Path) -> None:
    result = _run(tmp_path, [])
    registered = result["registered"]
    assert isinstance(registered, dict)
    assert set(registered) == {"before_agent_run", "agent_end", "gateway_stop"}
    assert registered["before_agent_run"] == {"timeoutMs": 14000}


def test_internal_and_native_admissions_then_release_on_agent_end(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        {"name": "internal", "runId": "r1", "mode": "internal", "prompt": "é\u00a0x"},
        {"name": "native", "runId": "r2", "mode": "native"},
        # A retry attempt of the admitted run does not ask again (same runId).
        {"name": "retry", "runId": "r2", "mode": "refused"},
        {"name": "end", "action": "end", "runId": "r2", "mode": "native"},
    ])
    assert result["internal"]["outcome"] is None
    assert result["native"]["outcome"] is None
    assert result["retry"]["outcome"] is None
    assert result["native"]["released"] == []
    assert result["end"]["released"] == ["r2"]
    requests = _requests(tmp_path)
    assert len(requests) == 2
    first = requests[0]
    assert first["argv"] == ["-m", "clawfedora.native_admission"]
    assert first["request"] == {
        "agentId": "chef-operations", "sessionKey": "agent:chef-operations:main",
        "sessionId": "s-r1", "runId": "r1", "modelProviderId": "ollama", "modelId": "m",
        "promptSha256": hashlib.sha256("é\u00a0x".encode()).hexdigest(),
    }
    # The helper inherits the toolkit's narrow environment: never the Gateway token.
    assert "OPENCLAW_GATEWAY_TOKEN" not in first["env"]


def test_gateway_stop_releases_every_native_admission(tmp_path: Path) -> None:
    result = _run(tmp_path, [
        {"name": "native", "runId": "r9", "mode": "native"},
        {"name": "stop", "action": "stop", "mode": "native"},
    ])
    assert result["stop"]["released"] == ["r9"]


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
