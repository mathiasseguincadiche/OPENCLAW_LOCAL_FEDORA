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


def _model(agent: str) -> str:
    from clawfedora.core_config import role_model, root_contract

    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    return str(catalog[role_model(ROOT, agent)]["runtime_id"])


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


def _end(runtime: Path, request: dict[str, Any] | None = None) -> None:
    """What the plugin's agent_end does for an internal run: attest its end."""
    assert admission.end_run(runtime, request or _request())


def _records(runtime: Path) -> list[dict[str, Any] | None]:
    return [record for _path, record in admission.inflight(runtime)]


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(admission, "SETTLE_S", 0.3)
    monkeypatch.setattr(admission, "WITHDRAW_S", 0.1)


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
            assert path.exists()
            # The CLI strips one leading BOM: both digests are bound.
            assert admission.decide(runtime, ROOT, _request(prompt="bonjour")) == "internal"
            assert not path.exists()
            # The admitted run is in flight, with its full context, until its end.
            (record,) = _records(runtime)
            assert record is not None and record["kind"] == "internal"
            assert {key: record[key] for key in admission.CONTEXT_KEYS} == _request()
            assert record["holder_pid"] == os.getpid()
            # Single use: the same turn again is no longer internal.
            assert admission.decide(runtime, ROOT, _request(prompt="bonjour")) == "native"
            _end(runtime)
        assert _records(runtime) == []
        with admission.issue_ticket(
            runtime, ROLE, session_key=KEY, session_id=None, prompt="bonjour",
        ) as path:
            pass
        assert not path.exists()  # never consumed: withdrawn by its issuer


# CA-572-02: no permissive match. Each request below reuses all but one bound field
# of the worker's CLI ticket (agent, exact session key, exact session id, prompt).
ADVERSARIAL = {
    # Same session id (the old "or" rule), other key: chat.send/sessions.send shape.
    "same-id-other-key": {"sessionKey": "agent:chef-operations:main"},
    # Same key, Gateway-drawn session id: chat.send with the worker's key.
    "same-key-other-id": {"sessionId": "5b1f0c1e-random"},
    # Same key and id, no id at all.
    "same-key-no-id": {"sessionId": None},
    # The HTTP route's key for the same session string.
    "http-key-same-session": {
        "sessionKey": "agent:chef-operations:openai-user:clawfedora-abc-123",
    },
    "other-agent": {"agentId": "auditeur-qualite",
                    "sessionKey": "agent:auditeur-qualite:explicit:abc-123"},
    "other-prompt": {"promptSha256": hashlib.sha256(b"bonjour!").hexdigest()},
}


@pytest.mark.parametrize("name", sorted(ADVERSARIAL))
def test_a_native_request_cannot_consume_the_worker_ticket(tmp_path: Path, name: str) -> None:
    runtime = _runtime(tmp_path)
    changes = ADVERSARIAL[name]
    request = _request(**changes)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ) as path:
        if request["agentId"] != ROLE:
            # Another role runs on its own pinned model: the model check passes.
            request["modelId"] = _model(request["agentId"])
        assert admission.decide(runtime, ROOT, request) == "native"
        # The ticket is still there, unconsumed, and no run was recorded.
        assert path.exists()
        assert _records(runtime) == []
        # The worker's own turn is still admitted afterwards.
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        _end(runtime)


def test_an_http_ticket_binds_its_key_and_ignores_the_gateway_session_id(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    http_key = "agent:chef-operations:openai-user:clawfedora-abc-123"
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=http_key, session_id=None, prompt="bonjour",
    ) as path:
        # The CLI key of the same session string is not this ticket.
        assert admission.decide(runtime, ROOT, _request()) == "native"
        assert path.exists()
        request = _request(sessionKey=http_key, sessionId="drawn-by-gateway")
        assert admission.decide(runtime, ROOT, request) == "internal"
        _end(runtime, request)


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
        assert _records(runtime) == []  # refused: nothing in flight
    with (
        worker_lock(runtime),
        admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id=None,
                               prompt="bonjour"),
    ):
        # The holder recorded in the ticket no longer holds the lock.
        monkeypatch.setattr(admission, "lock_holder", lambda *_a, **_k: None)
        with pytest.raises(ValueError, match="verrou perdu"):
            admission.decide(runtime, ROOT, _request())
        assert _records(runtime) == []


def test_unattested_end_raises_and_blocks_every_new_generation(
    tmp_path: Path, quick: None,
) -> None:
    from clawfedora.openclaw_reply import IncompleteGeneration
    from clawfedora.project_worker import maintenance_lock

    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        with (
            pytest.raises(admission.UncertainEnd, match="sans fin attestée"),
            admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-123",
                                   prompt="bonjour"),
        ):
            assert admission.decide(runtime, ROOT, _request()) == "internal"
            # No agent_end: the CLI returned (or was killed) without attestation.
        assert isinstance(admission.UncertainEnd("x"), IncompleteGeneration)
        assert len(_records(runtime)) == 1
        # Even the current lock holder cannot start another turn.
        with (
            pytest.raises(ValueError, match="incertaine"),
            admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-124",
                                   prompt="suite"),
        ):
            pass
    for guard in (
        lambda: worker_lock(runtime),
        lambda: worker_lock(runtime, allow_gaming=True),
        lambda: maintenance_lock(runtime, inherited_fd=999),
    ):
        with pytest.raises(ValueError, match="incertaine"), guard():
            pass
    # A native turn (helper) is refused as well.
    child = _helper(runtime, _request(runId="run-2"))
    answer = _answer(child)
    assert answer["decision"] == "refused" and "incertaine" in answer["message"]
    assert child.wait(timeout=10) == 2


def test_an_error_already_raised_keeps_its_cause_and_leaves_the_record(
    tmp_path: Path, quick: None,
) -> None:
    from clawfedora.openclaw_reply import IncompleteGeneration

    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        with (
            pytest.raises(IncompleteGeneration, match="630 s") as caught,
            admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-123",
                                   prompt="bonjour"),
        ):
            assert admission.decide(runtime, ROOT, _request()) == "internal"
            raise IncompleteGeneration("timeout", "CLI arrêté (630 s)")
        assert not isinstance(caught.value, admission.UncertainEnd)
    assert len(_records(runtime)) == 1


def test_a_late_attested_end_settles_the_run(tmp_path: Path) -> None:
    import threading

    runtime = _runtime(tmp_path)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        # agent_end arrives after the CLI returned: the issuer waits for it.
        threading.Timer(0.5, _end, args=(runtime,)).start()
    assert _records(runtime) == []


def test_another_run_in_flight_refuses_even_a_valid_ticket(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ) as path:
        stale = runtime / "state/admission" / ("inflight-" + "0" * 32 + ".json")
        stale.write_text("{}")
        stale.chmod(0o600)
        with pytest.raises(ValueError, match="incertaine"):
            admission.decide(runtime, ROOT, _request())
        assert not path.exists()
        assert [item.name for item, _ in admission.inflight(runtime)] == [stale.name]
        stale.unlink()


def test_end_requires_the_same_full_context(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        for change in ({"runId": "run-9"}, {"sessionId": "x"}, {"modelId": "autre"}):
            assert not admission.end_run(runtime, _request(**change))
        assert len(_records(runtime)) == 1
        _end(runtime)


RETRY_CHANGES = {
    "provider": {"modelProviderId": "openai"},
    "model": {"modelId": "gemma4:12b-it-q4_K_M"},
    "agent": {"agentId": "auditeur-qualite"},
    "session-key": {"sessionKey": "agent:chef-operations:explicit:other"},
    "session-id": {"sessionId": "other"},
    "prompt": {"promptSha256": hashlib.sha256(b"autre").hexdigest()},
}


@pytest.mark.parametrize("name", sorted(RETRY_CHANGES))
def test_a_retry_with_a_changed_context_is_refused(tmp_path: Path, name: str) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        admission.renew(runtime, ROOT, _request())  # the same retry is accepted
        with pytest.raises(ValueError, match="relance|modèle hors routage"):
            admission.renew(runtime, ROOT, _request(**RETRY_CHANGES[name]))
        _end(runtime)


def test_a_retry_needs_the_admission_lock_still_held(tmp_path: Path, monkeypatch) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, session_key=KEY, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        with monkeypatch.context() as patch:
            patch.setattr(admission, "lock_holder", lambda *_a, **_k: None)
            with pytest.raises(ValueError, match="exclusivité"):
                admission.renew(runtime, ROOT, _request())
        _end(runtime)


def test_recovery_waits_for_the_gateway_then_archives_without_replay(
    tmp_path: Path, quick: None,
) -> None:
    runtime = _runtime(tmp_path)
    with (
        worker_lock(runtime),
        pytest.raises(admission.UncertainEnd),
        admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-123",
                               prompt="bonjour"),
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
    (path, record), = admission.inflight(runtime)
    assert record is not None and record["owner_pid"] == os.getppid()
    # The owning Gateway (here: this test's parent) still runs: refused.
    with pytest.raises(ValueError, match="toujours actif"):
        admission.recover(runtime)
    assert path.exists()
    # Once the owner has stopped, recovery archives the record; no turn is replayed.
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait(timeout=10)
    record["owner_pid"] = gone.pid
    path.write_text(json.dumps(record))
    recovered = admission.recover(runtime)
    assert [entry["record"]["runId"] for entry in recovered] == ["run-1"]
    assert admission.inflight(runtime) == []
    archive = (runtime / "state/admission/recovered.jsonl").read_text().splitlines()
    assert json.loads(archive[0])["record"]["promptSha256"] == _request()["promptSha256"]
    assert oct((runtime / "state/admission/recovered.jsonl").stat().st_mode & 0o777) == "0o600"
    with worker_lock(runtime):
        pass


def test_operator_status_and_recover_commands(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}

    def run(command: str) -> tuple[int, dict[str, Any]]:
        done = subprocess.run(
            [sys.executable, "-m", "clawfedora.native_admission", command],
            capture_output=True, text=True, env=env, timeout=30, check=False,
        )
        return done.returncode, json.loads(done.stdout)

    assert run("status") == (0, {"result": "settled", "runs": []})
    folder = runtime / "state/admission"
    folder.mkdir(mode=0o700)
    stale = folder / ("inflight-" + "1" * 32 + ".json")
    stale.write_text(json.dumps({"v": 1, "kind": "native", "agentId": ROLE, "runId": "r",
                                 "owner_pid": 0, "started_at": 1.0}))
    stale.chmod(0o600)
    code, status = run("status")
    assert code == 1 and status["result"] == "uncertain"
    assert status["runs"] == [{"kind": "native", "agentId": ROLE, "runId": "r",
                               "started_at": 1.0, "file": stale.name}]
    assert run("recover")[1]["result"] == "recovered"
    assert run("status")[0] == 0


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
        json.dumps(_request(op="replay")).encode(),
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


def _send_end(child: subprocess.Popen[str], run_id: str = "run-1") -> None:
    assert child.stdin is not None
    child.stdin.write(json.dumps({"op": "end", "runId": run_id}) + "\n")
    child.stdin.close()


def test_native_turn_holds_the_worker_lock_until_its_attested_end(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    try:
        assert _answer(child) == {"decision": "native", "message": ""}
        assert admission.lock_holder(runtime) == child.pid
        (record,) = _records(runtime)
        assert record is not None and record["kind"] == "native"
        assert record["holder_pid"] == child.pid
        # Concurrent worker work (vision, maintenance, project task) is refused (T-06).
        with pytest.raises(ValueError, match="déjà actif"), worker_lock(runtime, allow_gaming=True):
            pass
        # A second native turn is refused before any model call.
        second = _helper(runtime, _request(runId="run-2"))
        answer = _answer(second)
        assert answer["decision"] == "refused"
        assert "déjà en cours" in answer["message"]
        assert second.wait(timeout=10) == 2
        # Another run's end does not release this one.
        assert child.stdin is not None
        child.stdin.write(json.dumps({"op": "end", "runId": "run-2"}) + "\n")
        child.stdin.flush()
        time.sleep(0.3)
        assert child.poll() is None and admission.lock_holder(runtime) == child.pid
    finally:
        _send_end(child)
    assert child.wait(timeout=10) == 0
    assert _records(runtime) == []
    with worker_lock(runtime):
        pass  # released at the attested end


def test_native_turn_without_attested_end_stays_uncertain(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    assert _answer(child)["decision"] == "native"
    # Gateway gone or plugin silent: stdin closes without the end of the run.
    assert child.stdin is not None
    child.stdin.close()
    assert child.wait(timeout=10) == 3
    assert admission.lock_holder(runtime) is None
    assert len(_records(runtime)) == 1
    with pytest.raises(ValueError, match="incertaine"), worker_lock(runtime, allow_gaming=True):
        pass


def test_killed_native_helper_blocks_until_agent_end_attests(tmp_path: Path) -> None:
    import signal

    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    assert _answer(child)["decision"] == "native"
    os.kill(child.pid, signal.SIGKILL)
    child.wait(timeout=10)
    # The lock is gone with the helper, but the in-flight record keeps it exclusive.
    assert admission.lock_holder(runtime) is None
    for run_id in ("run-2", "run-1"):
        other = _helper(runtime, _request(runId=run_id))
        assert _answer(other)["decision"] == "refused"
        other.wait(timeout=10)
    # A retry of the run is refused too: its exclusivity is lost.
    retry = _helper(runtime, {**_request(), "op": "renew"})
    answer = _answer(retry)
    assert answer["decision"] == "refused" and "exclusivité" in answer["message"]
    retry.wait(timeout=10)
    # agent_end of that exact run (fresh helper, op end) attests the end.
    bad = _helper(runtime, {**_request(modelId="autre"), "op": "end"})
    assert _answer(bad)["decision"] == "refused"
    bad.wait(timeout=10)
    end = _helper(runtime, {**_request(), "op": "end"})
    assert _answer(end) == {"decision": "ended", "message": ""}
    assert end.wait(timeout=10) == 0
    with worker_lock(runtime):
        pass


def test_a_live_native_helper_cannot_be_ended_from_outside(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    try:
        assert _answer(child)["decision"] == "native"
        assert not admission.end_run(runtime, _request())
        renewed = _helper(runtime, {**_request(), "op": "renew"})
        assert _answer(renewed) == {"decision": "renewed", "message": ""}
        renewed.wait(timeout=10)
    finally:
        _send_end(child)
    assert child.wait(timeout=10) == 0


def test_worker_turn_is_admitted_by_ticket_without_taking_the_lock(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        with admission.issue_ticket(runtime, ROLE, session_key=KEY, session_id="abc-123",
                                    prompt="bonjour"):
            child = _helper(runtime, _request())
            assert _answer(child) == {"decision": "internal", "message": ""}
            assert child.wait(timeout=10) == 0
            assert admission.lock_holder(runtime) == os.getpid()
            ender = _helper(runtime, {**_request(), "op": "end"})
            assert _answer(ender)["decision"] == "ended"
            ender.wait(timeout=10)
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
    for hook in ('"before_agent_run"', '"agent_end"'):
        assert f"api.on({hook}" in source
    # A Gateway stop is not an attested end: it never releases an admission.
    assert 'api.on("gateway_stop"' not in source
