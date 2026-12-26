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
        "promptSha256": hashlib.sha256(prompt.encode()).hexdigest(), "surface": "cli",
    }
    value.update(extra)
    return value


# Gateway-set hook fields per surface, as observed on the candidate (agent_end
# repeats them): CLI, OpenAI-compatible HTTP, chat.send with and without sender.
ORIGINS: dict[str, dict[str, Any]] = {
    "cli": {"trigger": "user"},
    "http": {"channel": "webchat", "messageProvider": "webchat", "channelId": "webchat",
             "chatId": "webchat", "trigger": "user"},
    "chat.send": {"channel": "webchat", "messageProvider": "webchat", "channelId": KEY,
                  "chatId": KEY, "senderId": "cli", "trigger": "user"},
    "chat.send-anonymous": {"channel": "webchat", "messageProvider": "webchat",
                            "channelId": KEY, "chatId": KEY, "trigger": "user"},
}
ORIGINS["other"] = ORIGINS["chat.send"]


def _wire(request: dict[str, Any], origin: str | None = None) -> dict[str, Any]:
    """What the plugin sends: the run's fields and the Gateway's origin fields."""
    wire = {key: value for key, value in request.items() if key != "surface"}
    wire.update(ORIGINS[origin or request.get("surface", "cli")])
    return wire


def _ticket(runtime: Path, **kwargs: Any) -> Any:
    """The worker's CLI ticket for ``KEY`` (surface ``cli``)."""
    kwargs.setdefault("surface", "cli")
    kwargs.setdefault("session_key", KEY)
    return admission.issue_ticket(runtime, ROLE, **kwargs)


def _model(agent: str) -> str:
    from clawfedora.core_config import role_model, root_contract

    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    return str(catalog[role_model(ROOT, agent)]["runtime_id"])


ROUTED_CONFIG = {
    "models": {"mode": "replace",
               "providers": {"ollama": {"baseUrl": "http://127.0.0.1:11435", "api": "ollama"}}},
    "plugins": {"allow": ["clawfedora-toolkit"],
                "entries": {"skill-workshop": {"enabled": False}}},
}


def _write_config(runtime: Path, config: dict[str, Any]) -> None:
    folder = runtime / "state/openclaw"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / "openclaw.json"
    path.write_text(json.dumps(config))
    path.chmod(0o600)


def _runtime(tmp_path: Path) -> Path:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True, mode=0o700)
    # The Gateway configuration the helper checks at every turn (CA-573-06).
    _write_config(runtime, ROUTED_CONFIG)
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
        _ticket(runtime, session_id="abc-123", prompt="x"),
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
            _ticket(runtime, session_id="abc-123", prompt="x"),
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
             "with a.issue_ticket(Path(sys.argv[1]), 'chef-operations', surface='cli',"
             " session_key='agent:chef-operations:explicit:k',"
             " session_id='k', prompt='x') as p: print(p.exists())",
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
        with _ticket(runtime, session_id="abc-123", prompt="\ufeffbonjour",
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
        with _ticket(runtime, session_id="abc-123", prompt="bonjour",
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
    # CA-572-05: everything bound is exact, but the Gateway attributes the run to
    # chat.send / sessions.send / Control UI, not to the CLI.
    "chat-send-exact-key-id-prompt": {"surface": "other"},
    "http-surface-exact-key-id-prompt": {"surface": "http"},
}


@pytest.mark.parametrize("name", sorted(ADVERSARIAL))
def test_a_native_request_cannot_consume_the_worker_ticket(tmp_path: Path, name: str) -> None:
    runtime = _runtime(tmp_path)
    changes = ADVERSARIAL[name]
    request = _request(**changes)
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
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
        runtime, ROLE, surface="http", session_key=http_key, session_id=None, prompt="bonjour",
    ) as path:
        # The CLI key of the same session string is not this ticket.
        assert admission.decide(runtime, ROOT, _request()) == "native"
        assert path.exists()
        request = _request(sessionKey=http_key, sessionId="drawn-by-gateway", surface="http")
        assert admission.decide(runtime, ROOT, request) == "internal"
        _end(runtime, request)


def test_the_surface_comes_from_gateway_set_hook_fields() -> None:
    def parsed(**origin: Any) -> str:
        wire = {key: value for key, value in _request().items() if key != "surface"}
        return str(admission.parse_request(json.dumps({**wire, **origin}).encode())["surface"])

    assert parsed(**ORIGINS["cli"]) == "cli"
    assert parsed(**ORIGINS["http"]) == "http"
    assert parsed(**ORIGINS["chat.send"]) == "other"
    assert parsed(**ORIGINS["chat.send-anonymous"]) == "other"
    # Anything not exactly one of the two observed shapes is "other" (native only).
    assert parsed() == "other"  # no trigger
    assert parsed(trigger="heartbeat") == "other"
    assert parsed(**{**ORIGINS["http"], "chatId": KEY}) == "other"
    assert parsed(**{**ORIGINS["http"], "senderId": "cli"}) == "other"
    assert parsed(**{**ORIGINS["cli"], "channel": "webchat"}) == "other"
    with pytest.raises(ValueError, match="origine"):
        parsed(trigger=["user"])


@pytest.mark.parametrize("origin", ["chat.send", "chat.send-anonymous"])
def test_chat_send_with_the_exact_http_ticket_key_cannot_consume_it(
    tmp_path: Path, origin: str,
) -> None:
    """The hole CA-572-05 names: chat.send may create the HTTP route's session key."""
    runtime = _runtime(tmp_path)
    http_key = "agent:chef-operations:openai-user:clawfedora-abc-123"
    with worker_lock(runtime), admission.issue_ticket(
        runtime, ROLE, surface="http", session_key=http_key, session_id=None, prompt="bonjour",
    ) as path:
        wire = _wire(_request(sessionKey=http_key, sessionId="s-1"), origin)
        wire.update(channelId=http_key, chatId=http_key)
        request = admission.parse_request(json.dumps(wire).encode())
        assert request["surface"] == "other"
        assert admission.decide(runtime, ROOT, request) == "native"
        assert path.exists() and _records(runtime) == []
        # The worker's own HTTP turn still consumes it.
        own = admission.parse_request(
            json.dumps(_wire(_request(sessionKey=http_key, sessionId="s-2"), "http")).encode())
        assert admission.decide(runtime, ROOT, own) == "internal"
        _end(runtime, own)


def test_a_ticket_is_issued_for_one_surface_and_its_key_shape(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    http_key = "agent:chef-operations:openai-user:clawfedora-abc-123"
    with worker_lock(runtime):
        for surface, key, ident in (
            ("other", KEY, "abc-123"), ("cli", KEY, None), ("cli", http_key, "abc-123"),
            ("http", http_key, "abc-123"), ("http", KEY, None),
            ("cli", "agent:auditeur-qualite:explicit:abc-123", "abc-123"),
        ):
            with (
                pytest.raises(ValueError, match="surface du ticket"),
                admission.issue_ticket(runtime, ROLE, surface=surface, session_key=key,
                                       session_id=ident, prompt="x"),
            ):
                pass
    assert not list((runtime / "state").glob("admission/*.json"))


def test_expired_ticket_or_lost_lock_refuses_the_turn(tmp_path: Path, monkeypatch) -> None:
    runtime = _runtime(tmp_path)
    with (
        worker_lock(runtime),
        _ticket(runtime, session_id="abc-123",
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
        _ticket(runtime, session_id="abc-123",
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
            _ticket(runtime, session_id="abc-123",
                                   prompt="bonjour"),
        ):
            assert admission.decide(runtime, ROOT, _request()) == "internal"
            # No agent_end: the CLI returned (or was killed) without attestation.
        assert isinstance(admission.UncertainEnd("x"), IncompleteGeneration)
        assert len(_records(runtime)) == 1
        # Even the current lock holder cannot start another turn.
        with (
            pytest.raises(ValueError, match="incertaine"),
            _ticket(runtime, session_id="abc-124",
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
            _ticket(runtime, session_id="abc-123",
                                   prompt="bonjour"),
        ):
            assert admission.decide(runtime, ROOT, _request()) == "internal"
            raise IncompleteGeneration("timeout", "CLI arrêté (630 s)")
        assert not isinstance(caught.value, admission.UncertainEnd)
    assert len(_records(runtime)) == 1


def test_a_late_attested_end_settles_the_run(tmp_path: Path) -> None:
    import threading

    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        # agent_end arrives after the CLI returned: the issuer waits for it.
        threading.Timer(0.5, _end, args=(runtime,)).start()
    assert _records(runtime) == []


def test_another_run_in_flight_refuses_even_a_valid_ticket(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
    ) as path:
        stale = runtime / "state/admission" / ("inflight-" + "0" * 32 + ".json")
        stale.write_text("{}")
        stale.chmod(0o600)
        with pytest.raises(ValueError, match="incertaine"):
            admission.decide(runtime, ROOT, _request())
        assert not path.exists()
        assert [item.name for item, _ in admission.inflight(runtime)] == [stale.name]
        stale.unlink()


# CA-572-04: an agent_end that differs from the admitted run in any field it
# carries (or the stored prompt digest, or the surface) attests nothing.
END_CHANGES: dict[str, dict[str, Any]] = {
    "run": {"runId": "run-9"},
    "agent": {"agentId": "auditeur-qualite"},
    "session-key": {"sessionKey": "agent:chef-operations:explicit:other"},
    "session-id": {"sessionId": "other"},
    "provider": {"modelProviderId": "openai"},
    "model": {"modelId": "autre"},
    "prompt": {"promptSha256": hashlib.sha256(b"autre").hexdigest()},
    "surface": {"surface": "other"},
    "agent-and-session": {"agentId": "auditeur-qualite",
                          "sessionKey": "agent:auditeur-qualite:explicit:abc-123"},
}


def test_end_requires_the_same_full_context(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        for change in END_CHANGES.values():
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
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        admission.renew(runtime, ROOT, _request())  # the same retry is accepted
        with pytest.raises(ValueError, match="relance|modèle hors routage"):
            admission.renew(runtime, ROOT, _request(**RETRY_CHANGES[name]))
        _end(runtime)


def test_a_retry_needs_the_admission_lock_still_held(tmp_path: Path, monkeypatch) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _ticket(runtime, session_id="abc-123", prompt="bonjour",
    ):
        assert admission.decide(runtime, ROOT, _request()) == "internal"
        with monkeypatch.context() as patch:
            patch.setattr(admission, "lock_holder", lambda *_a, **_k: None)
            with pytest.raises(ValueError, match="exclusivité"):
                admission.renew(runtime, ROOT, _request())
        _end(runtime)


def test_recovery_waits_for_the_gateway_then_archives_without_replay(
    tmp_path: Path, quick: None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clawfedora import ollama_api

    loaded: list[dict[str, Any]] = [{"name": MODEL, "size_vram": 1}]

    def ps(url: str, *, timeout: float) -> dict[str, Any]:
        assert url == ollama_api.ENDPOINT + "/api/ps" and timeout <= 5
        return {"models": list(loaded)}

    monkeypatch.setattr(ollama_api, "request_json", ps)
    runtime = _runtime(tmp_path)
    with (
        worker_lock(runtime),
        pytest.raises(admission.UncertainEnd),
        _ticket(runtime, session_id="abc-123",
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
    # CA-572-06: Ollama still has a model loaded, so a generation of the run may
    # still go on: refused, the record stays.
    with pytest.raises(ValueError, match="modèle chargé"):
        admission.recover(runtime)
    assert path.exists()
    loaded.clear()  # unloaded (keep_alive elapsed) or Ollama restarted
    recovered = admission.recover(runtime)
    assert [entry["record"]["runId"] for entry in recovered] == ["run-1"]
    assert recovered[0]["inference"]["ollama"] == "idle"
    assert admission.inflight(runtime) == []
    archive = (runtime / "state/admission/recovered.jsonl").read_text().splitlines()
    assert json.loads(archive[0])["record"]["promptSha256"] == _request()["promptSha256"]
    assert json.loads(archive[0])["inference"]["ollama"] == "idle"
    assert oct((runtime / "state/admission/recovered.jsonl").stat().st_mode & 0o777) == "0o600"
    with worker_lock(runtime):
        pass


def test_ollama_idle_attests_only_an_empty_or_stopped_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clawfedora import ollama_api

    def answer(value: object) -> None:
        def fake(url: str, *, timeout: float) -> dict[str, Any]:
            assert url == ollama_api.ENDPOINT + "/api/ps"
            if isinstance(value, BaseException):
                raise value
            assert isinstance(value, dict)
            return value
        monkeypatch.setattr(ollama_api, "request_json", fake)

    answer({"models": []})
    assert admission.ollama_idle()["ollama"] == "idle"
    answer(ConnectionRefusedError())
    assert admission.ollama_idle()["ollama"] == "stopped"
    for value, message in (
        ({"models": [{"name": MODEL}]}, "modèle chargé"),
        ({"models": None}, "invalide"), ({}, "invalide"),
        (TimeoutError(), "non vérifiable"), (ValueError("HTTP 500"), "non vérifiable"),
        (OSError("reset"), "non vérifiable"),
    ):
        answer(value)
        with pytest.raises(ValueError, match=message):
            admission.ollama_idle()


def test_operator_status_and_recover_commands(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}
    # The CLI as installed, with Ollama's /api/ps answered by a stub.
    stub = tmp_path / "stub"
    stub.mkdir()
    (stub / "sitecustomize.py").write_text(
        "import json, os\n"
        "from clawfedora import ollama_api\n"
        "def fake(url, *, timeout, payload=None):\n"
        "    return {'models': json.loads(os.environ['STUB_PS'])}\n"
        "ollama_api.request_json = fake\n"
    )
    env["PYTHONPATH"] = os.pathsep.join([str(stub), env.get("PYTHONPATH", "")])

    def run(command: str, loaded: str = "[]") -> tuple[int, dict[str, Any]]:
        done = subprocess.run(
            [sys.executable, "-m", "clawfedora.native_admission", command],
            capture_output=True, text=True, env={**env, "STUB_PS": loaded}, timeout=30,
            check=False,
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
    code, refused = run("recover", json.dumps([{"name": MODEL}]))
    assert code == 2 and refused["result"] == "refused" and "Ollama" in refused["message"]
    assert stale.exists()
    code, recovered = run("recover")
    assert code == 0 and recovered["result"] == "recovered"
    assert recovered["runs"][0]["inference"]["ollama"] == "idle"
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


def _helper(runtime: Path, request: dict[str, Any], *,
            idle: float | None = None, ceiling: float | None = None) -> subprocess.Popen[str]:
    program = HELPER
    for name, value in (("COMPACTION_IDLE_S", idle), ("COMPACTION_MAX_S", ceiling)):
        if value is not None:
            program = program.replace("raise", f"a.{name} = {value}\nraise")
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)}
    child = subprocess.Popen(
        [sys.executable, "-c", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, env=env,
    )
    assert child.stdin is not None
    child.stdin.write(json.dumps(_wire(request)) + "\n")
    child.stdin.flush()
    return child


def _answer(child: subprocess.Popen[str]) -> dict[str, Any]:
    assert child.stdout is not None
    value: dict[str, Any] = json.loads(child.stdout.readline())
    return value


def _send_end(child: subprocess.Popen[str], run_id: str = "run-1", **changes: Any) -> None:
    """The plugin's attested end: the run's full context, from agent_end."""
    assert child.stdin is not None
    child.stdin.write(json.dumps({**_wire(_request(runId=run_id, **changes)), "op": "end"}) + "\n")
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


@pytest.mark.parametrize("name", sorted(END_CHANGES))
def test_native_helper_ignores_an_end_of_another_context(tmp_path: Path, name: str) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, _request())
    try:
        assert _answer(child)["decision"] == "native"
        assert child.stdin is not None
        changes = END_CHANGES[name]
        child.stdin.write(json.dumps({**_wire(_request(**changes)), "op": "end"}) + "\n")
        child.stdin.write('{"op": "end", "runId": "run-1"}\n')  # runId alone
        child.stdin.flush()
        time.sleep(0.4)
        # Not this run's end: the lock and the record stay.
        assert child.poll() is None and admission.lock_holder(runtime) == child.pid
        assert len(_records(runtime)) == 1
    finally:
        _send_end(child)
    assert child.wait(timeout=10) == 0
    assert _records(runtime) == [] and admission.lock_holder(runtime) is None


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
        with _ticket(runtime, session_id="abc-123",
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


# ----------------------------------------- CA-573-05/06 (G05-T2b), at every turn


def test_ca_573_06_a_turn_is_refused_once_the_configuration_bypasses_the_gate(
    tmp_path: Path,
) -> None:
    """A config.patch rewrites the Gateway configuration while it runs: the next turn
    is refused before any model call, native or ticketed."""
    runtime = _runtime(tmp_path)
    config = json.loads(json.dumps(ROUTED_CONFIG))
    config["models"]["providers"]["ollama"]["baseUrl"] = "http://127.0.0.1:11434"
    _write_config(runtime, config)
    child = _helper(runtime, _request())
    answer = _answer(child)
    assert answer["decision"] == "refused" and "porte d'inférence" in answer["message"]
    assert child.wait(timeout=10) == 2
    assert _records(runtime) == [] and admission.lock_holder(runtime) is None
    with pytest.raises(ValueError, match="porte d'inférence"):
        admission.check_routing(runtime)


def test_ca_573_05_an_upstream_record_of_the_gate_blocks_every_new_turn(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    folder = admission._admission_dir(runtime, create=True)
    admission._write_private(folder / f"inflight-{'a' * 32}.json", {
        "v": 1, "kind": "upstream", "owner_pid": os.getpid(),
        "owner_start": admission._proc_start(os.getpid()), "modelId": "m",
        "state": "draining"})
    child = _helper(runtime, _request())
    answer = _answer(child)
    assert answer["decision"] == "refused" and "incertaine" in answer["message"]
    assert child.wait(timeout=10) == 2
    with pytest.raises(ValueError, match="incertaine"), worker_lock(runtime):
        pass


# --------------------------------------------------- compaction outside a turn (G05-T5c)

COMPACT = {"op": "compact", "agentId": ROLE, "sessionKey": f"agent:{ROLE}:main",
           "sessionId": "s-1"}


def test_a_compaction_takes_the_same_lock_and_ends_when_the_plugin_says_so(
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT)
    assert _answer(child)["decision"] == "compaction"
    assert admission.lock_holder(runtime) == child.pid
    (record,) = _records(runtime)
    assert record is not None and record["kind"] == "compaction"
    assert (record["modelProviderId"], record["agentId"]) == ("ollama", ROLE)
    assert record["modelId"] == admission.role_runtime_id(ROOT, ROLE)
    assert admission.unsettled(runtime) == admission.inflight(runtime)  # running: shown
    # Neither a turn nor a worker runs meanwhile.
    turn = _helper(runtime, _request())
    assert "déjà en cours" in _answer(turn)["message"]
    assert turn.wait(timeout=10) == 2
    with pytest.raises(ValueError, match="déjà actif"), worker_lock(runtime, allow_gaming=True):
        pass
    assert child.stdin is not None
    child.stdin.close()
    # At once, well before the idle delay.
    assert child.wait(timeout=admission.COMPACTION_IDLE_S / 2) == 0
    # Unlike a turn, nothing is uncertain: a summary has no other effect.
    assert _records(runtime) == []
    with worker_lock(runtime):
        pass


def test_a_compaction_without_generation_closes_by_itself(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT, idle=0.4)
    assert _answer(child)["decision"] == "compaction"
    assert child.wait(timeout=10) == 0
    assert _records(runtime) == [] and admission.lock_holder(runtime) is None


@pytest.mark.parametrize(("ceiling", "held"), [(None, True), (0.8, False)])
def test_a_running_generation_keeps_the_compaction_open_up_to_its_ceiling(
    tmp_path: Path, ceiling: float | None, held: bool,
) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT, idle=0.4, ceiling=ceiling)
    assert _answer(child)["decision"] == "compaction"
    upstream = admission._record_path(admission._admission_dir(runtime, create=True), "e" * 32)
    lease = admission.lease_write(upstream, {"v": 1, "kind": "upstream", "state": "active"})
    time.sleep(1.5)
    assert (child.poll() is None) is held
    upstream.unlink()
    os.close(lease)
    assert child.wait(timeout=10) == 0
    assert _records(runtime) == []


@pytest.mark.parametrize("state", ["active", "uncertain"])
def test_a_request_the_gate_no_longer_follows_does_not_keep_a_compaction_open(
    tmp_path: Path, state: str,
) -> None:
    # Gate gone, or stop not attested: nobody holds the lease. Kept open up to the ceiling,
    # the compaction would refuse the operator's recovery all that time.
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT, idle=0.4)
    assert _answer(child)["decision"] == "compaction"
    upstream = admission._record_path(admission._admission_dir(runtime, create=True), "e" * 32)
    admission._write_private(upstream, {"v": 1, "kind": "upstream", "state": state})
    assert child.wait(timeout=5) == 0
    assert _records(runtime) == [{"v": 1, "kind": "upstream", "state": state}]


@pytest.mark.parametrize("beside", [None, "native", "upstream"])
def test_a_killed_compaction_blocks_nothing_but_hides_nothing_else(
    tmp_path: Path, beside: str | None,
) -> None:
    # A service stop kills the Gateway and its helper together: no cleanup runs.
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT)
    assert _answer(child)["decision"] == "compaction"
    if beside:
        admission._write_private(
            admission._record_path(admission._admission_dir(runtime, create=True), "e" * 32),
            {"v": 1, "kind": beside})
    child.kill()
    child.wait(timeout=10)
    assert "compaction" in [(record or {}).get("kind") for record in _records(runtime)]
    # The operator's status names only what needs a decision.
    assert [(record or {}).get("kind") for _path, record in admission.unsettled(runtime)] == (
        [beside] if beside else [])
    if beside:
        with pytest.raises(ValueError, match="incertaine"), worker_lock(runtime):
            pass
        assert [(record or {}).get("kind") for record in _records(runtime)] == [beside]
        return
    with worker_lock(runtime):
        assert _records(runtime) == []


def test_recovery_does_not_wait_for_the_gateway_because_of_a_killed_compaction(
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    child = _helper(runtime, COMPACT)  # owned by this process, which stays alive
    assert _answer(child)["decision"] == "compaction"
    child.kill()
    child.wait(timeout=10)
    assert admission.recover(runtime) == [] and _records(runtime) == []


def test_a_compaction_is_refused_like_a_turn(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    for bad in ({"agentId": "main"}, {"sessionKey": None}):
        child = _helper(runtime, {**COMPACT, **bad})
        assert _answer(child)["decision"] == "refused" and child.wait(timeout=10) == 2
    with worker_lock(runtime):
        child = _helper(runtime, COMPACT)
        assert "déjà en cours" in _answer(child)["message"] and child.wait(timeout=10) == 2
    (runtime / "state/gaming-mode").touch()
    child = _helper(runtime, COMPACT)
    assert "mode jeux" in _answer(child)["message"] and child.wait(timeout=10) == 2
    (runtime / "state/gaming-mode").unlink()
    # An uncertain turn end blocks a summary too.
    stale = admission._record_path(admission._admission_dir(runtime, create=True), "d" * 32)
    admission._write_private(stale, {"v": 1, "kind": "native"})
    child = _helper(runtime, COMPACT)
    assert "incertaine" in _answer(child)["message"] and child.wait(timeout=10) == 2


def test_a_compaction_runs_the_turn_checks(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    child = subprocess.Popen(
        [sys.executable, "-c", HELPER.replace("None\n", "(_ for _ in ()).throw("
                                              "ValueError('divergent'))\n")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        env={**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)})
    assert child.stdin is not None
    child.stdin.write(json.dumps(COMPACT) + "\n")
    child.stdin.flush()
    assert _answer(child) == {"decision": "refused", "message": "divergent"}
    assert child.wait(timeout=10) == 2 and _records(runtime) == []
