"""Common admission (G05-T2a): tickets bound to the lock holder, native lock, refusals."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from clawfedora import native_admission as admission
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
ROLE = "chef-operations"
MODEL = "qwen3.5:9b-q4_K_M"
KEY = f"agent:{ROLE}:explicit:abc-123"


def _request(prompt: str = "bonjour", **extra: Any) -> dict[str, Any]:
    value = {
        "agentId": ROLE, "sessionKey": KEY, "sessionId": "abc-123", "runId": "run-1",
        "modelProviderId": "ollama", "modelId": MODEL,
        "promptSha256": hashlib.sha256(prompt.encode()).hexdigest(),
    }
    value.update(extra)
    return value


def _runtime(tmp_path: Path) -> Path:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True, mode=0o700)
    return runtime


def test_lock_holder_reads_the_kernel_flock_of_the_worker_lock(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    assert admission.lock_holder(runtime) is None
    with worker_lock(runtime):
        assert admission.lock_holder(runtime) == os.getpid()
    assert admission.lock_holder(runtime) is None


def test_lock_holder_parses_only_the_matching_exclusive_flock(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    (runtime / "state/worker.lock").write_text("")
    info = os.stat(runtime / "state/worker.lock")
    dev = f"{os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}:{info.st_ino}"
    locks = tmp_path / "locks"
    locks.write_text(
        f"1: POSIX  ADVISORY  WRITE 11 {dev} 0 EOF\n"
        f"2: FLOCK  ADVISORY  READ 12 {dev} 0 EOF\n"
        f"3: FLOCK  ADVISORY  WRITE 13 00:01:1 0 EOF\n"
        f"4: FLOCK  ADVISORY  WRITE 14 {dev} 0 EOF\n"
        f"4: -> FLOCK  ADVISORY  WRITE 15 {dev} 0 EOF\n"
    )
    assert admission.lock_holder(runtime, locks_file=locks) == 14


def test_a_ticket_is_issued_only_by_the_lock_holder(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with (
        pytest.raises(ValueError, match="non détenu"),
        admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id=None, prompt="x"),
    ):
        pass
    # Held by another process (a child): no ticket either.
    child = subprocess.Popen(
        [sys.executable, "-c",
         "import sys; from pathlib import Path; from clawfedora.project_worker import worker_lock\n"
         "with worker_lock(Path(sys.argv[1])):\n print('held', flush=True); sys.stdin.read()",
         str(runtime)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )
    try:
        assert child.stdout is not None and child.stdout.readline().strip() == "held"
        with (
            pytest.raises(ValueError, match="non détenu"),
            admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id=None, prompt="x"),
        ):
            pass
    finally:
        assert child.stdin is not None
        child.stdin.close()
        child.wait(timeout=10)


def test_a_child_of_the_lock_holder_may_issue_the_ticket(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        completed = subprocess.run(
            [sys.executable, "-c",
             "import sys; from pathlib import Path; from clawfedora import native_admission as a\n"
             "with a.issue_ticket(Path(sys.argv[1]), 'chef-operations', session_key='k',"
             " session_id=None, prompt='x') as p: print(p.exists())",
             str(runtime)],
            capture_output=True, text=True, timeout=30, check=False,
        )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "True"


def test_ticket_is_private_single_use_and_bound_to_the_turn(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        with admission.issue_ticket(
            runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="\ufeffbonjour",
        ) as path:
            assert oct(path.stat().st_mode & 0o777) == "0o600"
            assert oct((runtime / "state/admission").stat().st_mode & 0o777) == "0o700"
            # Divergent agent, session or prompt: not this ticket, so a native turn.
            assert admission.decide(runtime, ROOT, _request(prompt="autre")) == "native"
            assert admission.decide(
                runtime, ROOT, _request(sessionKey="agent:x", sessionId="autre"),
            ) == "native"
            assert path.exists()
            # The CLI strips one leading BOM: both digests are bound.
            assert admission.decide(runtime, ROOT, _request(prompt="bonjour")) == "internal"
            assert not path.exists()
            # Single use: the same turn again is no longer internal.
            assert admission.decide(runtime, ROOT, _request(prompt="bonjour")) == "native"
        with admission.issue_ticket(
            runtime, ROLE, session_key=KEY, session_id=None, prompt="bonjour",
        ) as path:
            pass
        assert not path.exists()  # never consumed: removed by its issuer


def test_expired_ticket_or_lost_lock_refuses_the_turn(tmp_path: Path, monkeypatch) -> None:
    runtime = _runtime(tmp_path)
    with (
        worker_lock(runtime),
        admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id=None,
                               prompt="bonjour") as path,
    ):
        ticket = json.loads(path.read_text())
        ticket["expires_at"] = time.time() - 1
        path.write_text(json.dumps(ticket))
        with pytest.raises(ValueError, match="ticket expiré"):
            admission.decide(runtime, ROOT, _request())
        assert not path.exists()
    with (
        worker_lock(runtime),
        admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id=None,
                               prompt="bonjour"),
    ):
        # The holder recorded in the ticket no longer holds the lock.
        monkeypatch.setattr(admission, "lock_holder", lambda *_a, **_k: None)
        with pytest.raises(ValueError, match="verrou perdu"):
            admission.decide(runtime, ROOT, _request())


def test_turn_must_run_on_the_role_pinned_local_model(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    for divergent in ({"modelProviderId": "openai"}, {"modelId": "gemma4:12b-it-q4_K_M"},
                      {"modelProviderId": None}):
        with pytest.raises(ValueError, match="modèle hors routage"):
            admission.decide(runtime, ROOT, _request(**divergent))


def test_request_parsing_fails_closed() -> None:
    good = json.dumps(_request()).encode()
    assert admission.parse_request(good)["agentId"] == ROLE
    for bad in (
        b"[]", b"{", json.dumps(_request(agentId="main")).encode(),
        json.dumps(_request(promptSha256="x")).encode(),
        json.dumps(_request(runId="")).encode(), json.dumps(_request(sessionKey=None)).encode(),
        b" " * (admission.MAX_REQUEST_BYTES + 1),
    ):
        with pytest.raises(ValueError):
            admission.parse_request(bad)


def test_roster_check_is_shared_with_the_worker(tmp_path: Path) -> None:
    from clawfedora.core_config import AGENT_IDS, role_model, root_contract

    runtime = _runtime(tmp_path)
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    entries = {
        agent: {
            "tools": {"deny": ["exec", "process", "write", "edit", "apply_patch"]},
            "workspace": str(runtime / "workspaces" / agent),
            "model": {"primary": "ollama/" + catalog[role_model(ROOT, agent)]["runtime_id"],
                      "fallbacks": []},
        }
        for agent in AGENT_IDS
    }
    admission.verify_roster(runtime, ROOT, entries)
    entries[ROLE]["model"]["fallbacks"] = ["ollama/autre"]
    with pytest.raises(ValueError, match="routage quotidien divergent"):
        admission.verify_roster(runtime, ROOT, entries)


HELPER = (
    "import sys; from clawfedora import native_admission as a\n"
    "a.native_checks = lambda runtime, repo: None\n"
    "raise SystemExit(a.main())\n"
)


def _helper(runtime: Path, request: dict[str, Any]) -> subprocess.Popen[str]:
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}
    child = subprocess.Popen(
        [sys.executable, "-c", HELPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, env=env,
    )
    assert child.stdin is not None
    child.stdin.write(json.dumps(request) + "\n")
    child.stdin.flush()
    return child


def _answer(child: subprocess.Popen[str]) -> dict[str, Any]:
    assert child.stdout is not None
    value: dict[str, Any] = json.loads(child.stdout.readline())
    return value


def test_native_turn_holds_the_worker_lock_until_release(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    try:
        assert _answer(child) == {"decision": "native", "message": ""}
        assert admission.lock_holder(runtime) == child.pid
        # Concurrent worker work (vision, maintenance, project task) is refused (T-06).
        with pytest.raises(ValueError, match="déjà actif"), worker_lock(runtime, allow_gaming=True):
            pass
        # A second native turn is refused before any model call.
        second = _helper(runtime, _request(runId="run-2"))
        answer = _answer(second)
        assert answer["decision"] == "refused"
        assert "déjà en cours" in answer["message"]
        assert second.wait(timeout=10) == 2
    finally:
        assert child.stdin is not None
        child.stdin.close()
    assert child.wait(timeout=10) == 0
    with worker_lock(runtime):
        pass  # released at the attested end


def test_worker_turn_is_admitted_by_ticket_without_taking_the_lock(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        with admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-123",
                                    prompt="bonjour"):
            child = _helper(runtime, _request())
            assert _answer(child) == {"decision": "internal", "message": ""}
            assert child.wait(timeout=10) == 0
            assert admission.lock_holder(runtime) == os.getpid()
        # Without its ticket the same turn competes for the lock and is refused.
        child = _helper(runtime, _request())
        assert _answer(child)["decision"] == "refused"
        assert child.wait(timeout=10) == 2


def test_gaming_mode_refuses_native_turns(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    (runtime / "state/gaming-mode").write_text("")
    child = _helper(runtime, _request())
    answer = _answer(child)
    assert answer["decision"] == "refused" and "mode jeux" in answer["message"]
    assert child.wait(timeout=10) == 2


def test_failed_native_checks_refuse_and_release(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}
    completed = subprocess.run(
        [sys.executable, "-c",
         "from clawfedora import native_admission as a\n"
         "def fail(runtime, repo): raise ValueError('Ollama divergent du contrat')\n"
         "a.native_checks = fail\nraise SystemExit(a.main())\n"],
        input=json.dumps(_request()) + "\n", capture_output=True, text=True, env=env,
        timeout=30, check=False,
    )
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["decision"] == "refused"
    with worker_lock(runtime):
        pass


def test_toolkit_loads_at_startup_so_its_admission_hook_exists() -> None:
    from clawfedora.agents import validate_agent_assets

    assert validate_agent_assets(ROOT) == ()
    manifest = json.loads((ROOT / "plugins/clawfedora-toolkit/openclaw.plugin.json").read_text())
    package = json.loads((ROOT / "plugins/clawfedora-toolkit/package.json").read_text())
    assert manifest["activation"] == {"onStartup": True}
    assert manifest["version"] == package["version"]
    source = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text()
    for hook in ('"before_agent_run"', '"agent_end"', '"gateway_stop"'):
        assert f"api.on({hook}" in source
