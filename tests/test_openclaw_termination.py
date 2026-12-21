"""End-of-generation contract (G01-1), on envelopes recorded from the pinned OpenClaw.

``tests/fixtures/openclaw-envelopes`` holds minimal envelopes written by
``scripts/validation/check_termination_contract.py --record`` against the approved
candidate in Gateway mode; CI reruns that script and fails when the live envelopes
differ. Mutated copies below only test refusals the binary must never get past.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from test_daily_worker import planned as planned

from clawfedora import model_identity, ollama_api, project_worker
from clawfedora.core_config import root_contract
from clawfedora.native_admission import lock_holder
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.openclaw_reply import (
    COMPLETE,
    TRUNCATED,
    IncompleteGeneration,
    assert_agent_success,
    parse_agent_output,
    termination,
)
from clawfedora.structured_response import task_schema

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/openclaw-envelopes"
TASK_PROMPT = 'Contrôle\n{"expected_outputs": ["a.md"]}'
EXPECTED = {"files": {"a.md": "ok"}, "summary": "fini"}
CONTRACT = task_schema(["a.md"])
EXPECTED_TEXT = '{"files": {"a.md": "ok"}, "summary": "fini"}'
# What the fake CLI read from --message-file, as the pinned binary does (G01-3).
RECEIVED: list[dict[str, Any]] = []


def read_message_file(command: list[str], env: dict[str, str] | None) -> str:
    """Behave like the pinned CLI: the prompt comes from the file, never from argv.

    Fails if any line of the prompt also reached the command or the environment.
    """
    assert "--message" not in command
    path = Path(command[command.index("--message-file") + 1])
    info, parent = path.stat(), path.parent.stat()
    text = path.read_bytes().decode("utf-8")
    # What the worker adds to the inherited environment (pytest itself puts the test id,
    # with its parameters, in PYTEST_CURRENT_TEST).
    added = [value for key, value in (env or {}).items() if os.environ.get(key) != value]
    for line in text.splitlines():
        if line.strip():
            assert all(line not in part for part in command)
            assert all(line not in value for value in added)
    RECEIVED.append({
        "text": text, "path": path, "file_mode": info.st_mode & 0o777,
        "dir_mode": parent.st_mode & 0o777, "owner": info.st_uid,
    })
    return text


def fixture(name: str) -> dict[str, Any]:
    value: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text())
    return value


def classify(name: str) -> str:
    recorded = fixture(name)
    try:
        envelope = parse_agent_output(recorded["returncode"], json.dumps(recorded["envelope"]))
        assert_agent_success(envelope, "ollama")
        return termination(envelope)
    except IncompleteGeneration as exc:
        return exc.reason


# -- the recorded envelopes of the pinned binary -------------------------------------
def test_recorded_envelopes_come_from_the_pinned_runtime() -> None:
    pin = root_contract(ROOT, "runtime_versions.yaml")["openclaw"]["version"]
    names = sorted(path.stem for path in FIXTURES.glob("*.json"))
    assert len(names) == 15
    for name in names:
        recorded = fixture(name)
        assert recorded["openclaw"] == pin
        # Minimal and redacted: no session, run id, prompt, path or duration.
        raw = json.dumps(recorded)
        for secret in ("sessionId", "runId", "finalPromptText", "/tmp/", "/home/", "durationMs"):
            assert secret not in raw


@pytest.mark.parametrize("name", sorted(p.stem for p in FIXTURES.glob("*.json")))
def test_each_recorded_end_is_classified_as_the_runtime_reported_it(name: str) -> None:
    assert classify(name) == fixture(name)["expected"]


def test_tool_and_thinking_turns_end_like_plain_turns() -> None:
    """Legitimate tool calls (one, parallel, sequential) and reasoning stay accepted."""
    for name in ("text", "json", "tool", "tools_parallel", "tools_sequence", "thinking"):
        assert classify(name) == COMPLETE
    for name in ("length_valid", "length_invalid", "tool_then_length"):
        assert classify(name) == TRUNCATED


def test_a_truncated_turn_is_reported_ok_by_openclaw_itself() -> None:
    """Why the check is needed: the pinned CLI exits 0 with status ok on truncation."""
    recorded = fixture("length_valid")
    assert recorded["returncode"] == 0 and recorded["envelope"]["status"] == "ok"
    assert_agent_success(recorded["envelope"], "ollama")  # the former, sole check passes
    assert termination(recorded["envelope"]) == TRUNCATED


def _mutated(name: str, change: Any) -> dict[str, Any]:
    envelope = copy.deepcopy(fixture(name)["envelope"])
    change(envelope)
    return envelope


def _meta(envelope: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = envelope["result"]["meta"]
    return meta


@pytest.mark.parametrize("label,change,reason", [
    ("stop field contradicts completion",
     lambda e: _meta(e)["completion"].update(finishReason="length"), "contradictory"),
    ("stopReason missing", lambda e: _meta(e).pop("stopReason"), "unproven"),
    ("completion missing", lambda e: _meta(e).pop("completion"), "unproven"),
    ("unknown reason",
     lambda e: (_meta(e).update(stopReason="weird"),
                _meta(e)["completion"].update(stopReason="weird", finishReason="weird")),
     "unproven"),
    ("aborted", lambda e: _meta(e).update(aborted=True), "unproven"),
    ("aborted absent", lambda e: _meta(e).pop("aborted"), "unproven"),
    ("replay invalid", lambda e: _meta(e).update(replayInvalid=True), "unproven"),
    ("paused turn", lambda e: _meta(e).update(livenessState="paused"), "unproven"),
    ("abandoned turn", lambda e: _meta(e).update(livenessState="abandoned"), "unproven"),
    ("nothing visible", lambda e: _meta(e)["terminalReply"].update(disposition="empty"),
     "unproven"),
    ("no final text", lambda e: _meta(e).update(finalAssistantVisibleText=""), "unproven"),
    ("error payload", lambda e: e["result"]["payloads"][0].update(isError=True), "error"),
    ("meta error", lambda e: _meta(e).update(error={"kind": "incomplete_turn"}), "error"),
    ("extra payload with stop",
     lambda e: e["result"]["payloads"].append({"text": "⚠️ Reply truncated"}), "contradictory"),
    ("status error", lambda e: e.update(status="error"), "error"),
    ("status timeout", lambda e: e.update(status="timeout"), "timeout"),
    ("summary missing", lambda e: e.pop("summary"), "error"),
    ("no result", lambda e: e.pop("result"), "unproven"),
])
def test_uncertain_or_contradictory_ends_are_never_complete(
    label: str, change: Any, reason: str,
) -> None:
    envelope = _mutated("json", change)
    with pytest.raises(IncompleteGeneration) as caught:
        termination(envelope)
    assert caught.value.reason == reason, label


def test_failed_process_and_unreadable_output_are_failures() -> None:
    for name in ("drop", "tool_then_drop", "empty", "slow"):
        recorded = fixture(name)
        with pytest.raises(IncompleteGeneration):
            parse_agent_output(recorded["returncode"], json.dumps(recorded["envelope"]))
    # A non-zero exit is a failure even if the text looks like a complete envelope.
    with pytest.raises(IncompleteGeneration):
        parse_agent_output(1, json.dumps(fixture("json")["envelope"]))
    with pytest.raises(IncompleteGeneration, match="non JSON"):
        parse_agent_output(0, "Bonjour")
    with pytest.raises(IncompleteGeneration):
        parse_agent_output(1, "")


# -- the worker runner, with the recorded envelope as the CLI output -----------------
def _runner(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, **options: Any,
) -> tuple[Any, list[str], Path]:
    runtime = tmp_path / "runtime"
    config = build_openclaw_patch(ROOT, runtime)
    pins = root_contract(ROOT, "runtime_versions.yaml")
    recorded = fixture(name)
    repairs: list[str] = []

    def request_json(url: str) -> dict[str, Any]:
        return {"version": pins["ollama"]["version"]} if url.endswith("/version") else {}

    RECEIVED.clear()

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if command[1] == "--version":
            return subprocess.CompletedProcess(
                command, 0, f"OpenClaw {pins['openclaw']['version']} (pin)", "")
        if command[1] == "config":
            return subprocess.CompletedProcess(command, 0, json.dumps(config["agents"]), "")
        assert command[1] == "agent"
        read_message_file(command, kwargs.get("env"))
        return subprocess.CompletedProcess(
            command, recorded["returncode"], json.dumps(recorded["envelope"]), "")

    def model_call(request: Any, *_args: Any, **_kwargs: Any) -> Any:
        # Any HTTP call besides the patched Ollama checks would be a second inference.
        repairs.append(getattr(request, "full_url", str(request)))
        raise AssertionError("appel HTTP inattendu : aucune réparation par modèle")

    monkeypatch.setattr(ollama_api, "request_json", request_json)
    monkeypatch.setattr(ollama_api, "model_inventory", lambda _tags, _plan: [])
    monkeypatch.setattr(model_identity, "verify_model_lock", lambda _runtime, _ids: None)
    monkeypatch.setattr(project_worker.subprocess, "run", run)
    monkeypatch.setattr(urllib.request, "urlopen", model_call)
    base = project_worker.openclaw_runner(runtime, ROOT, **options)

    def locked(*args: Any, **kwargs: Any) -> Any:
        # As in production, a turn runs under the caller's worker lock: the runner
        # issues its single-use admission ticket only to the lock holder (G05-T2a).
        # A caller that already holds it (run_project_tasks...) is not wrapped again.
        if lock_holder(runtime) == os.getpid():
            return base(*args, **kwargs)
        with project_worker.worker_lock(runtime, allow_gaming=True):
            return base(*args, **kwargs)

    locked.unlocked = base  # type: ignore[attr-defined]
    return locked, repairs, runtime


@pytest.mark.parametrize("name", ["json", "tool", "tools_parallel", "tools_sequence"])
def test_worker_accepts_complete_turns_with_or_without_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str,
) -> None:
    runner, repairs, runtime = _runner(monkeypatch, tmp_path, name)
    assert runner("expert-recherche", TASK_PROMPT, "s-" + name, schema=CONTRACT) == EXPECTED
    assert repairs == []
    assert [item["text"] for item in RECEIVED] == [TASK_PROMPT]
    record = json.loads((runtime / f"state/model-runs/s-{name}.json").read_text())
    assert record["stop_reason"] == "stop" and record["provider"] == "ollama"


@pytest.mark.parametrize("name", ["length_valid", "length_invalid", "tool_then_length"])
def test_worker_refuses_truncation_without_any_repair(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str,
) -> None:
    runner, repairs, runtime = _runner(monkeypatch, tmp_path, name)
    with pytest.raises(IncompleteGeneration, match="limite de sortie") as caught:
        runner("expert-recherche", TASK_PROMPT, "s-trunc", schema=CONTRACT)
    assert caught.value.reason == TRUNCATED
    assert repairs == []  # a partial answer is never completed by a second model call
    # The model that answered is still recorded, with its real end.
    record = json.loads((runtime / "state/model-runs/s-trunc.json").read_text())
    assert record["stop_reason"] == "length"


@pytest.mark.parametrize("name", ["empty", "tool_call_length", "thinking_length", "drop", "slow"])
def test_worker_propagates_openclaw_failures(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str,
) -> None:
    runner, repairs, _ = _runner(monkeypatch, tmp_path, name)
    with pytest.raises(IncompleteGeneration):
        runner("expert-recherche", TASK_PROMPT, "s-fail", schema=CONTRACT)
    assert repairs == []


def test_invalid_json_after_a_proven_end_is_refused_without_any_model_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, repairs, runtime = _runner(monkeypatch, tmp_path, "text")  # stop, but not JSON
    with pytest.raises(ValueError, match="Expecting"):
        runner("expert-recherche", TASK_PROMPT, "s-text", schema=CONTRACT)
    assert repairs == [] and not (runtime / "state/response-repairs").exists()


def test_plain_text_is_strict_and_only_the_discussion_keeps_a_partial_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    strict, _, _ = _runner(monkeypatch, tmp_path, "length_invalid", plain_text=True)
    with pytest.raises(IncompleteGeneration):
        strict("chef-operations", "Proposer un plan", "s-plan")
    partial, _, _ = _runner(
        monkeypatch, tmp_path, "length_invalid", plain_text=True, allow_truncated=True,
    )
    reply = partial("chef-operations", "Bonjour", "s-chat")
    assert reply["finish_reason"] == "length" and reply["text"].startswith('{"files"')
    normal, _, _ = _runner(monkeypatch, tmp_path, "text", plain_text=True)
    assert normal("chef-operations", "Bonjour", "s-ok")["finish_reason"] == "stop"
    with pytest.raises(ValueError, match="discussion libre"):
        project_worker.openclaw_runner(tmp_path, ROOT, allow_truncated=True)


# -- what a partial answer does to the project state ---------------------------------
def _truncating(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    raise IncompleteGeneration(TRUNCATED, "génération interrompue à la limite de sortie")


def test_a_truncated_task_fails_and_waits_for_an_approved_resumption(
    planned: tuple[Path, Path],
) -> None:
    from clawfedora.project_common import read_json
    from clawfedora.project_engine import ready_tasks

    runtime, project = planned
    calls: list[str] = []

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls.append(role)
        return _truncating()

    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "FAIL" and results[0]["failure_code"] == "no_progress"
    assert "limite de sortie" in results[0]["summary"]
    assert read_json(project / "project.json")["status"] != "COMPLETE"
    # No automatic replay of the same prompt: the task is stopped, not READY.
    assert ready_tasks(ROOT, project) == []
    assert project_worker.run_project_tasks(ROOT, runtime, project, runner=runner) == []
    assert len(calls) == 1


def _assignment(project: Path) -> dict[str, Any]:
    from clawfedora.project_common import read_json

    return next(
        item for item in read_json(project / "context/task_assignments.json")["tasks"]
        if item.get("attempts")
    )


def test_an_interruption_after_a_tool_waits_for_a_checked_resumption(
    planned: tuple[Path, Path],
) -> None:
    from clawfedora.project_engine import ready_tasks, record_task_result
    from clawfedora.project_revision import revise

    runtime, project = planned
    calls: list[str] = []

    def runner(
        role: str, prompt: str, session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls.append(role)
        if len(calls) == 1:
            # The managed tool acted (receipt written), then the turn was cut.
            evidence = runtime / "workspaces" / role / ".clawfedora-tool-evidence"
            evidence.mkdir(exist_ok=True)
            (evidence / f"{session}.json").write_text("{}")
            raise IncompleteGeneration("error", "OpenClaw a échoué (code=1)")
        task = json.loads(prompt.rsplit("\n", 1)[1])
        return {"files": {p: "Contenu vérifié." for p in task["expected_outputs"]},
                "summary": "collecté"}

    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "FAIL"
    assert results[0]["failure_code"] == "uncertain_execution"
    assert "1 nouveau(x) reçu(s) d'outil" in results[0]["summary"]
    assert "approuver une révision" in results[0]["summary"]
    task = _assignment(project)
    assert task["failure_code"] == "uncertain_execution" and task["attempts"] == 1
    # Neither a new worker pass, an operator "resume" nor a direct result replays it.
    assert ready_tasks(ROOT, project) == []
    assert project_worker.run_project_tasks(ROOT, runtime, project, runner=runner) == []
    assert project_worker.run_project_tasks(
        ROOT, runtime, project, runner=runner, resume=True) == []
    with pytest.raises(ValueError, match="exécution incertaine"):
        record_task_result(ROOT, project, task_id=task["task_id"], agent=task["role"],
                           status="FAIL", outputs=[], summary="forcé")
    assert len(calls) == 1
    # The existing operator decision (approved revision) is the only way back.
    revise(project, task["task_id"], "Effets vérifiés : aucun fichier modifié",
           human_approved=True)
    assert [row["task_id"] for row in ready_tasks(ROOT, project)] == [task["task_id"]]
    project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert len(calls) >= 2 and "failure_code" not in _assignment(project)


@pytest.mark.parametrize("reason", ["timeout", "error", "contradictory", "unproven"])
def test_every_unproven_end_is_an_uncertain_execution(
    planned: tuple[Path, Path], reason: str,
) -> None:
    from clawfedora.project_control import progress
    from clawfedora.project_engine import task_readiness
    from clawfedora.project_resume import _TASK_STATES

    runtime, project = planned

    def runner(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise IncompleteGeneration(reason, "fin non démontrée")

    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["failure_code"] == "uncertain_execution"
    assert "0 nouveau(x) reçu(s)" in results[0]["summary"]  # absence proves nothing
    task = _assignment(project)
    assert task_readiness(task, {}, 2) == "STOPPED_UNCERTAIN"
    assert "STOPPED_UNCERTAIN" in _TASK_STATES
    assert progress(runtime)["phase"] == "blocked_local"  # not "failed": no retry


@pytest.mark.parametrize("failure,code", [
    (IncompleteGeneration(TRUNCATED, "limite de sortie"), "no_progress"),
    (IncompleteGeneration("timeout", "délai dépassé"), "uncertain_execution"),
])
def test_the_queue_never_replays_a_stopped_task(
    planned: tuple[Path, Path], failure: Exception, code: str,
) -> None:
    from clawfedora import project_queue

    runtime, project = planned
    calls: list[str] = []

    def agent(role: str, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        calls.append(role)
        raise failure

    def worker(repo_root: Path, rt: Path, path: Path) -> list[dict[str, Any]]:
        return project_worker.run_project_tasks(repo_root, rt, path, runner=agent, resume=True)

    project_queue.enqueue(runtime, "daily-project")
    first = project_queue.run_next(ROOT, runtime, apply=True, runner=worker)
    assert first["tasks"][0]["status"] == "FAIL"
    for _ in range(3):
        project_queue.run_next(ROOT, runtime, apply=True, runner=worker)
    assert len(calls) == 1 and _assignment(project)["failure_code"] == code


@pytest.mark.parametrize("failure", [
    ValueError("réponse JSON invalide après une fin normale"),
    OSError("binaire openclaw absent"),
    RuntimeError("preuve provider=ollama absente"),
])
def test_ordinary_failures_keep_the_bounded_attempt_policy(
    planned: tuple[Path, Path], failure: Exception,
) -> None:
    from clawfedora.project_engine import ready_tasks

    runtime, project = planned
    calls: list[str] = []

    def runner(role: str, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        calls.append(role)
        raise failure

    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "FAIL" and "failure_code" not in results[0]
    assert ready_tasks(ROOT, project)  # a proven, side-effect-free failure is retried
    project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert len(calls) == 2 and ready_tasks(ROOT, project) == []  # attempts exhausted


def _agent_call(
    monkeypatch: pytest.MonkeyPatch, agent: Any,
) -> None:
    original = project_worker.subprocess.run

    def run(command: list[str], **kwargs: Any) -> Any:
        return agent(command, **kwargs) if command[1] == "agent" else original(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", run)


def test_a_stopped_cli_is_an_uncertain_timeout_not_a_retryable_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")

    def expire(command: list[str], **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    _agent_call(monkeypatch, expire)
    with pytest.raises(IncompleteGeneration, match="exécution incertaine") as caught:
        runner("expert-recherche", TASK_PROMPT, "s-cli", schema=CONTRACT)
    assert caught.value.reason == "timeout"


def test_an_unproven_end_is_classified_before_the_identity_checks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, _, runtime = _runner(monkeypatch, tmp_path, "json")
    envelope = copy.deepcopy(fixture("json")["envelope"])
    envelope["status"] = "timeout"
    _meta(envelope).pop("agentMeta")  # would be an ordinary identity error if read first

    def timed_out(command: list[str], **_kwargs: Any) -> Any:
        return subprocess.CompletedProcess(command, 0, json.dumps(envelope), "")

    _agent_call(monkeypatch, timed_out)
    with pytest.raises(IncompleteGeneration) as caught:
        runner("expert-recherche", TASK_PROMPT, "s-late", schema=CONTRACT)
    assert caught.value.reason == "timeout"
    assert (runtime / "state/model-runs/s-late.json").is_file()


# -- tracing an unproven end never replaces it ----------------------------------------
def _answering(monkeypatch: pytest.MonkeyPatch, envelope: dict[str, Any]) -> None:
    def answer(command: list[str], **_kwargs: Any) -> Any:
        return subprocess.CompletedProcess(command, 0, json.dumps(envelope), "")

    _agent_call(monkeypatch, answer)


def _failing_model_runs(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    original = project_worker.write_json

    def write(path: Path, value: Any) -> None:
        if "model-runs" in path.parts:
            raise error
        original(path, value)

    monkeypatch.setattr(project_worker, "write_json", write)


@pytest.mark.parametrize("label,change", [
    ("meta null", lambda e: e["result"].update(meta=None)),
    ("meta list", lambda e: e["result"].update(meta=["stop"])),
    ("meta text", lambda e: e["result"].update(meta="stop")),
    ("result null", lambda e: e.update(result=None)),
    ("agentMeta list", lambda e: _meta(e).update(agentMeta=["ollama"], stopReason=None)),
    ("usage text", lambda e: (_meta(e)["agentMeta"].update(usage="50"),
                              e.update(status="timeout"))),
])
def test_malformed_metadata_keeps_the_unproven_end_and_its_trace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, label: str, change: Any,
) -> None:
    runner, _, runtime = _runner(monkeypatch, tmp_path, "json")
    _answering(monkeypatch, _mutated("json", change))
    with pytest.raises(IncompleteGeneration) as caught:
        runner("expert-recherche", TASK_PROMPT, "s-bad", schema=CONTRACT)
    assert caught.value.reason != TRUNCATED
    record = json.loads((runtime / "state/model-runs/s-bad.json").read_text())
    assert record["session_id"] == "s-bad" and record["role"] == "expert-recherche"
    assert all(record[key] is None or isinstance(record[key], str)
               for key in ("provider", "model", "stop_reason"))


def test_invalid_agent_metadata_on_a_complete_turn_still_fails_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, _, runtime = _runner(monkeypatch, tmp_path, "json")
    _answering(monkeypatch, _mutated("json", lambda e: _meta(e).update(agentMeta="ollama")))
    with pytest.raises(RuntimeError, match="provider") as caught:
        runner("expert-recherche", TASK_PROMPT, "s-id", schema=CONTRACT)
    assert not isinstance(caught.value, IncompleteGeneration)
    record = json.loads((runtime / "state/model-runs/s-id.json").read_text())
    assert record["provider"] is None and record["stop_reason"] == "stop"


@pytest.mark.parametrize("error", [OSError("disque plein"), ValueError("journal lié"),
                                   TypeError("valeur non sérialisable")])
@pytest.mark.parametrize("name,reason", [
    ("length_valid", TRUNCATED), ("empty", "error"), ("slow", "timeout"),
])
def test_a_logging_failure_never_turns_an_unproven_end_into_an_ordinary_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, reason: str,
    error: Exception,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    # Returned with code 0 so that the end is read from the envelope by termination().
    _answering(monkeypatch, fixture(name)["envelope"])
    _failing_model_runs(monkeypatch, error)
    with pytest.raises(IncompleteGeneration, match="journal model-runs non écrit") as caught:
        runner("expert-recherche", TASK_PROMPT, "s-log", schema=CONTRACT)
    assert caught.value.reason == reason


def test_a_logging_failure_on_a_proven_end_refuses_the_turn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    runner, repairs, _ = _runner(monkeypatch, tmp_path, "json")
    _failing_model_runs(monkeypatch, OSError("disque plein"))
    with pytest.raises(OSError, match="disque plein"):  # traceability stays fail-closed
        runner("expert-recherche", TASK_PROMPT, "s-trace", schema=CONTRACT)
    assert repairs == []


@pytest.mark.parametrize("name,code", [
    ("slow", "uncertain_execution"), ("length_valid", "no_progress"),
])
def test_the_blocking_state_is_recorded_even_when_the_log_cannot_be(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, planned: tuple[Path, Path],
    name: str, code: str,
) -> None:
    from clawfedora.project_engine import ready_tasks

    runtime, project = planned
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    _answering(monkeypatch, fixture(name)["envelope"])
    _failing_model_runs(monkeypatch, OSError("disque plein"))
    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["failure_code"] == code
    assert "journal model-runs non écrit" in results[0]["summary"]
    assert ready_tasks(ROOT, project) == []


def test_a_truncated_audit_never_yields_a_verdict(planned: tuple[Path, Path]) -> None:
    runtime, project = planned

    def producer(
        _role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        return {"files": {p: "Contenu vérifié." for p in task["expected_outputs"]},
                "summary": "collecté"}

    project_worker.run_project_tasks(ROOT, runtime, project, runner=producer)
    with pytest.raises(IncompleteGeneration):
        project_worker.review_project(ROOT, runtime, project, "validation", runner=_truncating)
    assert not (project / "evidence/validation_report.json").exists()



# -- identity and reading checks that run before the end is read ---------------------
@pytest.mark.parametrize("label,change,match", [
    ("no result", lambda e: e.pop("result"), "résultat agent absent"),
    ("no meta", lambda e: e["result"].pop("meta"), "métadonnées agent absentes"),
    ("agent error", lambda e: _meta(e).update(error={"kind": "incomplete_turn"}), "erreur agent"),
    ("failed liveness", lambda e: _meta(e).update(livenessState="failed"), "liveness"),
    ("status", lambda e: e.update(status="error"), "status agent invalide"),
    ("other provider", lambda e: _meta(e)["agentMeta"].update(provider="openai"), "provider"),
    ("embedded transport", lambda e: _meta(e).update(transport="embedded"), "embedded"),
    ("silent fallback", lambda e: _meta(e).update(fallbackFrom="gateway"), "fallback"),
])
def test_identity_checks_refuse_a_turn_not_served_by_the_local_gateway(
    label: str, change: Any, match: str,
) -> None:
    with pytest.raises((ValueError, RuntimeError), match=match):
        assert_agent_success(_mutated("json", change), "ollama")


def test_expected_model_must_be_the_one_that_answered() -> None:
    envelope = fixture("json")["envelope"]
    model = _meta(envelope)["agentMeta"]["model"]
    assert_agent_success(envelope, "ollama", model)
    with pytest.raises(RuntimeError, match="model="):
        assert_agent_success(envelope, "ollama", "autre-modele")


def test_visible_text_prefers_the_final_text_then_payloads() -> None:
    from clawfedora.openclaw_reply import visible_text

    truncated = fixture("length_valid")["envelope"]
    # The final text excludes OpenClaw's truncation notice: termination() must decide.
    assert visible_text(truncated) == fixture("json")["envelope"]["result"]["payloads"][0]["text"]
    without_final = _mutated("json", lambda e: _meta(e).pop("finalAssistantVisibleText"))
    assert visible_text(without_final) == EXPECTED_TEXT
    assert visible_text({"final": " Réponse "}) == "Réponse"
    assert visible_text({"payloads": [{"text": "a"}, {"text": " "}, {"text": "b"}]}) == "a\nb"
    assert visible_text({}) == ""


def test_roster_reading_accepts_both_layouts_and_only_the_seven_roles() -> None:
    from clawfedora.core_config import AGENT_IDS
    from clawfedora.openclaw_reply import agent_entries

    listed = {"agents": {"list": [{"id": role} for role in AGENT_IDS]}}
    assert set(agent_entries(listed)) == set(AGENT_IDS)
    canonical = {"agents": {"entries": {role: {} for role in AGENT_IDS}}}
    assert agent_entries(canonical)["chef-operations"]["id"] == "chef-operations"
    for broken in (
        {"agents": []}, {"agents": {"list": {}}},
        {"agents": {"list": [{"id": "chef-operations"}]}},
    ):
        with pytest.raises(ValueError):
            agent_entries(broken)


def test_without_the_worker_lock_no_ticket_is_issued_and_nothing_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    locked, _, runtime = _runner(monkeypatch, tmp_path, "json")
    launches: list[list[str]] = []
    fake = project_worker.subprocess.run

    def watched(command: list[str], **kwargs: Any) -> Any:
        launches.append(command)
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", watched)
    plain = locked.unlocked  # the runner itself, called without the caller's lock
    with pytest.raises(ValueError, match="verrou worker non détenu"):
        plain("expert-recherche", TASK_PROMPT, "s-nolock", schema=CONTRACT)
    assert all(command[1] != "agent" for command in launches)
    assert not list((runtime / "state").glob("admission/*.json"))


def test_the_agent_launch_carries_a_ticket_bound_to_its_turn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import hashlib

    runner, _, runtime = _runner(monkeypatch, tmp_path, "json")
    seen: list[dict[str, Any]] = []
    fake = project_worker.subprocess.run

    def watched(command: list[str], **kwargs: Any) -> Any:
        if command[1] == "agent":
            seen.extend(json.loads(path.read_text())
                        for path in (runtime / "state/admission").glob("*.json"))
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", watched)
    assert runner("expert-recherche", TASK_PROMPT, "s-ticket", schema=CONTRACT) == EXPECTED
    [ticket] = seen
    assert ticket["agent"] == "expert-recherche"
    assert ticket["session_key"] == "agent:expert-recherche:explicit:s-ticket"
    assert ticket["session_id"] == "s-ticket"
    assert hashlib.sha256(TASK_PROMPT.encode()).hexdigest() in ticket["prompt_sha256"]
    assert ticket["holder_pid"] == os.getpid()
    assert not list((runtime / "state/admission").glob("*.json"))  # removed afterwards


# -- CA-572-01: exclusivity until the attested end of the admitted run ----------------
def _admit_like_the_gateway(runtime: Path, command: list[str], prompt: str) -> dict[str, Any]:
    """What the toolkit hook does when the CLI's turn reaches the Gateway."""
    import hashlib

    from clawfedora import native_admission
    from clawfedora.core_config import role_model

    role = command[command.index("--agent") + 1]
    session = command[command.index("--session-id") + 1]
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    # The CLI surface's hook context, as the candidate reports it (G05-T2a).
    wire = {
        "agentId": role, "sessionKey": f"agent:{role}:explicit:{session}",
        "sessionId": session, "runId": "run-" + session, "modelProviderId": "ollama",
        "modelId": str(catalog[role_model(ROOT, role)]["runtime_id"]),
        "promptSha256": hashlib.sha256(prompt.encode()).hexdigest(), "trigger": "user",
    }
    request = native_admission.parse_request(json.dumps(wire).encode())
    assert native_admission.decide(runtime, ROOT, request) == "internal"
    return request


@pytest.mark.parametrize("ending", ["attested", "late", "missing", "cli-timeout"])
def test_the_runner_releases_only_after_the_attested_end_of_its_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ending: str,
) -> None:
    import threading

    from clawfedora import native_admission

    monkeypatch.setattr(native_admission, "SETTLE_S", 1.5)
    runner, _, runtime = _runner(monkeypatch, tmp_path, "json")
    fake = project_worker.subprocess.run

    def gateway(command: list[str], **kwargs: Any) -> Any:
        if command[1] != "agent":
            return fake(command, **kwargs)
        path = Path(command[command.index("--message-file") + 1])
        request = _admit_like_the_gateway(runtime, command, path.read_text(encoding="utf-8"))
        if ending == "attested":
            assert native_admission.end_run(runtime, request)
        elif ending == "late":  # agent_end after the CLI has already returned
            threading.Timer(0.5, native_admission.end_run, args=(runtime, request)).start()
        elif ending == "cli-timeout":
            raise subprocess.TimeoutExpired(command, 630)
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", gateway)
    if ending in ("attested", "late"):
        assert runner("expert-recherche", TASK_PROMPT, "s-" + ending, schema=CONTRACT) == EXPECTED
        assert native_admission.inflight(runtime) == []
        return
    # No attested end: the turn is uncertain (never a result) and nothing else runs.
    with pytest.raises(IncompleteGeneration) as caught:
        runner("expert-recherche", TASK_PROMPT, "s-" + ending, schema=CONTRACT)
    assert caught.value.reason != "length"  # uncertain execution, not a truncation
    if ending == "missing":
        assert isinstance(caught.value, native_admission.UncertainEnd)
    assert len(native_admission.inflight(runtime)) == 1
    with pytest.raises(ValueError, match="incertaine"):
        runner("expert-recherche", TASK_PROMPT, "s-next", schema=CONTRACT)
    with pytest.raises(ValueError, match="incertaine"), project_worker.worker_lock(runtime):
        pass
