"""G05-T1 probe: behavioural tests of its harness, without OpenClaw or network.

The fake Ollama, the lock measurement, the turn correlation, the anonymisation, the
environment rebuild with sentinels and the process-group cleanup are exercised for
real; only the Gateway itself is absent. The committed evidence is checked last.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import runpy
import shutil
import socket
import subprocess
import threading
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from clawfedora.agent_environment import agent_environment
from clawfedora.core_config import root_contract
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
PIN = root_contract(ROOT, "runtime_versions.yaml")["openclaw"]["version"]
SCRIPT = ROOT / "scripts/validation/probe_native_surfaces.py"
probe = runpy.run_path(str(SCRIPT))
EVIDENCE = ROOT / "docs/validation/evidence-npm-2026-12-31/probe-report.json"
REPORT = ROOT / "docs/validation/G05_T1_NATIVE_SURFACES.md"
UPDATE = ROOT / "docs/audits/2026-12-31/README.md"
OUTCOMES = {"INFERENCE", "STOPPED_AFTER_BEFORE_AGENT_RUN", "RUN_FAILED_BEFORE_MODEL",
            "REFUSED_BEFORE_RUN", "HARNESS_FAILURE", "NO_EVIDENCE"}


# ------------------------------------------------------------------ fake Ollama

@pytest.fixture
def fake_ollama(tmp_path: Path) -> Any:
    fake = probe["FakeOllama"]
    fake.chats = []
    fake.chunk_delay = 0.05
    fake.lock_probe = lambda: probe["_lock_is_free"](tmp_path)
    server = probe["ThreadingHTTPServer"](("127.0.0.1", 0), fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield fake, server.server_address[1], tmp_path
    server.shutdown()
    server.server_close()
    fake.lock_probe = None


def _chat(port: int, messages: list[dict[str, Any]]) -> bytes:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/chat", method="POST",
        data=json.dumps({"model": "m", "messages": messages}).encode())
    with probe["LOOPBACK"].open(request, timeout=30) as response:
        return bytes(response.read())


def test_fake_ollama_measures_the_lock_when_each_request_arrives(fake_ollama: Any) -> None:
    fake, port, runtime = fake_ollama
    _chat(port, [{"role": "user", "content": "Bonjour G05-N-0000000a"}])
    with worker_lock(runtime):
        _chat(port, [{"role": "user", "content": "Bonjour G05-N-0000000b"}])
    assert [(c["nonce"], c["worker_lock_free"]) for c in fake.chats] == [
        ("G05-N-0000000a", True), ("G05-N-0000000b", False)]


def test_fake_ollama_takes_the_current_turn_nonce_and_reports_attachments(
        fake_ollama: Any) -> None:
    fake, port, _ = fake_ollama
    body = _chat(port, [
        {"role": "user", "content": "ancien G05-N-00000001"},
        {"role": "assistant", "content": "G05 réponse G05-N-00000001"},
        {"role": "user", "content": "nouveau G05-N-00000002 G05-A-0000abcd", "images": ["x"]},
        {"role": "user", "content": "contexte d'exécution ajouté après le prompt"},
    ])
    record = fake.chats[-1]
    assert record["nonce"] == "G05-N-00000002"
    assert record["attachment_markers"] == ["G05-A-0000abcd"] and record["images"] == 1
    assert b"G05-N-00000002" in body and b"r\\u00e9ponse" in body
    assert record["stream"] is False


def test_fake_ollama_sees_a_client_that_stops_reading_a_stream(fake_ollama: Any) -> None:
    fake, port, _ = fake_ollama
    with socket.create_connection(("127.0.0.1", port)) as client:
        body = json.dumps({"model": "m", "messages": [
            {"role": "user", "content": "Long G05-N-0000000c G05-MARK-STREAM"}]}).encode()
        client.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Length: "
                       + str(len(body)).encode() + b"\r\n\r\n" + body)
        client.recv(512)
    deadline = 50
    while deadline and not fake.chats[-1]["interrupted"]:
        threading.Event().wait(0.1)
        deadline -= 1
    record = fake.chats[-1]
    assert record["stream"] and record["interrupted"]
    assert 0 < record["chunks_sent"] < 41


# ------------------------------------------------------------------ correlation

def _hook(name: str, nonce: str | None, run: str | None, success: Any = None) -> dict[str, Any]:
    return {"hook": name, "nonce": nonce, "runId": run, "success": success}


def test_turn_evidence_comes_from_measurements_not_from_the_scenario() -> None:
    nonce = "G05-N-000000aa"
    chats = [{"nonce": nonce, "worker_lock_free": False},
             {"nonce": "G05-N-000000bb", "worker_lock_free": True}]
    hooks = [_hook("before_agent_run", nonce, "r1"), _hook("agent_end", None, "r1", True),
             _hook("agent_end", None, "r2", True)]
    row = probe["evaluate_turn"](nonce, chats, hooks, {"ok": True}, [])
    assert row["outcome"] == "INFERENCE"
    assert row["inference_under_worker_lock"] is True
    assert row["ollama_requests"] == 1 and row["agent_end"] == 1 and row["run_correlated"]


def test_before_agent_run_is_correlated_by_run_id_when_it_lacks_the_nonce() -> None:
    nonce = "G05-N-000000dd"
    hooks = [_hook("before_agent_run", None, "r1"), _hook("llm_input", nonce, "r1"),
             _hook("agent_end", None, "r1", True), _hook("before_agent_run", None, "r9")]
    row = probe["evaluate_turn"](nonce, [{"nonce": nonce, "worker_lock_free": True}],
                                 hooks, {"ok": True}, [])
    assert row["before_agent_run"] == 1 and row["run_correlated"]
    assert row["before_agent_run_correlation"] == "runId"
    assert row["before_agent_run_uncorrelated_in_window"] == 1
    alone = probe["evaluate_turn"](nonce, [{"nonce": nonce, "worker_lock_free": True}],
                                   [_hook("agent_end", nonce, None, True)], {"ok": True}, [])
    assert alone["before_agent_run_correlation"] == "absent"


def test_the_newest_issued_nonce_wins_whatever_its_position() -> None:
    issued = ["G05-N-00000001", "G05-N-00000002"]
    # Runtime context quoting the previous turn after the prompt must not steal it.
    assert probe["current_nonce"](["G05-N-00000002", "G05-N-00000001"], issued) \
        == "G05-N-00000002"
    messages = [{"role": "user", "content": "Bonjour G05-N-00000002"},
                {"role": "user", "content": "Contexte : tour précédent G05-N-00000001"}]
    assert probe["turn_nonce"](messages, issued) == "G05-N-00000002"
    assert probe["hook_nonce"]({"nonces": ["G05-N-00000002", "G05-N-00000001"]},
                               issued) == "G05-N-00000002"


def test_a_previous_turn_is_not_contaminated_by_the_next_one() -> None:
    issued = ["G05-N-0000000a", "G05-N-0000000b"]
    first, second = issued
    hooks = [
        {"hook": "before_agent_run", "nonces": [first], "runId": "r1"},
        {"hook": "agent_end", "nonces": [first], "runId": "r1", "success": False},
        # The next turn quotes the first one in its history.
        {"hook": "before_agent_run", "nonces": [first, second], "runId": "r2"},
        {"hook": "agent_end", "nonces": [first, second], "runId": "r2", "success": True},
    ]
    chats = [{"nonce": second, "worker_lock_free": True}]
    row = probe["evaluate_turn"](first, chats, hooks, {"ok": True}, [], None, issued)
    assert row["agent_end_success"] == [False] and row["ollama_requests"] == 0
    nxt = probe["evaluate_turn"](second, chats, hooks, {"ok": True}, [], None, issued)
    assert nxt["agent_end_success"] == [True] and nxt["outcome"] == "INFERENCE"
    # A run of the first turn quoting a later nonce makes the correlation ambiguous.
    mixed = hooks[:1] + [{"hook": "agent_end", "nonces": [second], "runId": "r1",
                          "success": False}]
    assert probe["evaluate_turn"](first, [], mixed, {"ok": True}, [], "BLOCK",
                                  issued)["outcome"] == "HARNESS_FAILURE"


def test_a_stop_needs_a_correlated_end_that_reports_a_failure() -> None:
    evaluate = probe["evaluate_turn"]
    nonce = "G05-N-000000ee"
    start = _hook("before_agent_run", nonce, "r")
    no_end = evaluate(nonce, [], [start], {"ok": True}, [], "BLOCK")
    assert no_end["outcome"] == "HARNESS_FAILURE"
    assert "arrêt non attesté" in no_end["harness"][0]
    succeeded = evaluate(nonce, [], [start, _hook("agent_end", nonce, "r", True)],
                         {"ok": True}, [], "BLOCK")
    assert succeeded["outcome"] == "HARNESS_FAILURE"
    unknown = evaluate(nonce, [], [start, _hook("agent_end", nonce, "r", None)],
                       {"ok": True}, [], "BLOCK")
    assert unknown["outcome"] == "HARNESS_FAILURE"
    attested = evaluate(nonce, [], [start, _hook("agent_end", nonce, "r", False)],
                        {"ok": True}, [], "BLOCK")
    assert attested["outcome"] == "STOPPED_AFTER_BEFORE_AGENT_RUN"
    no_end_plain = evaluate(nonce, [], [start], {"ok": False, "error": "x"}, [])
    assert no_end_plain["outcome"] == "HARNESS_FAILURE"


def test_an_interruption_is_attested_by_the_turn_own_evidence() -> None:
    attested = probe["interruption_attested"]
    row = {"outcome": "INFERENCE", "stream_interrupted": True, "agent_end_success": [False]}
    assert attested(row)
    assert not attested({**row, "agent_end_success": [False, True]})  # another turn mixed in
    assert not attested({**row, "agent_end_success": []})
    assert not attested({**row, "stream_interrupted": False})


class _ListingProbe:
    def __init__(self, answers: list[dict[str, Any]]):
        self.answers = answers

    def call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        assert method == "projects.list"
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_projects_list_keeps_rpc_statuses_to_tell_empty_from_failed() -> None:
    poll = probe["_poll_projects"]
    workspace = {"source": "workspace", "displayName": "w"}
    empty = poll(_ListingProbe([{"ok": True, "payload": {"projects": [workspace]}}]), {},
                 budget=0, pause=0)
    assert empty["verdict"] == "empty_list" and empty["answered"] == 1
    assert empty["last"]["workspaces"] == 1 and empty["names"] == []
    failed = poll(_ListingProbe([{"ok": False, "error": "UNAVAILABLE", "payload": None}]), {},
                  budget=0, pause=0)
    assert failed["verdict"] == "query_failed" and failed["failed"][0]["error"] == "UNAVAILABLE"
    found = poll(_ListingProbe([
        {"ok": False, "error": "UNAVAILABLE", "payload": None},
        {"ok": True, "payload": {"projects": [workspace, {"source": "registered",
                                                          "displayName": "depot"}]}}]),
        {}, budget=5, pause=0)
    assert found["verdict"] == "listed" and found["names"] == ["registered:depot"]
    assert found["attempts"] == 2 and len(found["failed"]) == 1


def test_http_start_up_answers_are_retried_and_kept() -> None:
    answers = iter([{"status": 503, "error": "starting"}, {"status": 200}])
    result = probe["_until_ready"](lambda: next(answers), budget=30, pause=0)
    assert result["status"] == 200 and result["statuses"] == [503, 200]


def test_turn_classification_separates_capability_from_harness() -> None:
    evaluate = probe["evaluate_turn"]
    nonce = "G05-N-000000cc"
    stopped = evaluate(nonce, [], [_hook("before_agent_run", nonce, "r"),
                                   _hook("agent_end", nonce, "r", False)], {"ok": True}, [],
                       "BLOCK")
    assert stopped["outcome"] == "STOPPED_AFTER_BEFORE_AGENT_RUN"
    assert stopped["agent_end_success"] == [False]
    # Without a gate marker, a run that never reached the model is not a gate effect.
    failed = evaluate(nonce, [], [_hook("before_agent_run", nonce, "r"),
                                  _hook("agent_end", nonce, "r", False)],
                      {"ok": False, "error": "No API provider registered"}, [])
    assert failed["outcome"] == "RUN_FAILED_BEFORE_MODEL"
    refused = evaluate(nonce, [], [], {"ok": False, "error": "FORBIDDEN"}, [])
    assert refused["outcome"] == "REFUSED_BEFORE_RUN"
    silent = evaluate(nonce, [], [], {"ok": True}, [])
    assert silent["outcome"] == "HARNESS_FAILURE"  # accepted call, no trace: not a block
    unmet = evaluate(nonce, [{"nonce": nonce, "worker_lock_free": True}], [], {"ok": True},
                     ["verrou : état mesuré différent de l'état demandé"])
    assert unmet["outcome"] == "HARNESS_FAILURE"


def test_probe_turn_holds_and_measures_the_real_lock(fake_ollama: Any) -> None:
    fake, port, runtime = fake_ollama
    turn_probe = probe["Probe"]("openclaw", runtime, {}, 0, "", None)

    def action(nonce: str) -> dict[str, Any]:
        _chat(port, [{"role": "user", "content": f"Bonjour {nonce}"}])
        with turn_probe.hooks.open("a") as log:
            log.write(json.dumps(_hook("before_agent_run", nonce, "run")) + "\n")
            log.write(json.dumps(_hook("agent_end", nonce, "run", True)) + "\n")
        return {"ok": True}

    held = turn_probe.turn("synthétique", action, hold_lock=True, wait=5)
    free = turn_probe.turn("synthétique", action, hold_lock=False, wait=5)
    assert held["lock_free_measured_before"] is False and held["harness"] == []
    assert held["lock_free_at_requests"] == [False] and held["inference_under_worker_lock"]
    assert free["lock_free_at_requests"] == [True] and not free["inference_under_worker_lock"]
    assert probe["_lock_is_free"](runtime)


# ------------------------------------------------------------------ isolation

def test_child_environment_is_rebuilt_without_any_inherited_value(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = dict(os.environ)
    planted = probe["plant_sentinels"]({})  # synthetic values, planted through monkeypatch
    for key, value in planted.items():
        monkeypatch.setenv(key, value)
    assert all(os.environ[key] == value for key, value in planted.items())
    env = probe["isolated_environment"](tmp_path, ["/opt/outil/bin"])
    monkeypatch.undo()
    # pytest's environment is restored exactly, overwritten values included.
    assert dict(os.environ) == before
    text = json.dumps(env)
    assert probe["find_leaks"]({"env": text}, list(planted.values())) == []
    assert not any("proxy" in key.lower() for key in env)
    assert "OPENCLAW_GATEWAY_TOKEN" not in env and "NODE_OPTIONS" not in env
    for key in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
                "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMPDIR", "OPENCLAW_STATE_DIR"):
        assert Path(env[key]).is_relative_to(tmp_path), key
    assert env["PATH"].split(os.pathsep)[0] == "/opt/outil/bin"


def test_no_sentinel_survives_in_the_test_process() -> None:
    assert not any(value.startswith("g05-sentinelle-") for value in os.environ.values())


def test_child_environment_keeps_the_production_openclaw_values(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = dict(os.environ)
    for key in list(os.environ):
        monkeypatch.delenv(key)
    production = agent_environment(tmp_path)
    env = probe["isolated_environment"](tmp_path, [])
    monkeypatch.undo()
    assert dict(os.environ) == before
    for key in ("OPENCLAW_STATE_DIR", "OPENCLAW_LOCAL_FEDORA_ROOT", "OLLAMA_API_KEY",
                "OPENCLAW_NO_AUTO_UPDATE", "DO_NOT_TRACK", "OPENCLAW_LOAD_SHELL_ENV"):
        assert env[key] == production[key], key


def test_preflight_refuses_root_extra_interfaces_and_unapproved_closures(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def staged(lock: Path) -> str:
        root = tmp_path / lock.parent.name
        (root / "node_modules/openclaw").mkdir(parents=True)
        shutil.copyfile(lock, root / "package-lock.json")
        cli = root / "node_modules/openclaw/openclaw.mjs"
        cli.write_text("")
        plugin = root / "node_modules/@openclaw/parallel-plugin"
        plugin.mkdir(parents=True)
        (plugin / "package.json").write_text("{}")
        return str(cli)

    monkeypatch.delenv("OPENCLAW_SCHEMA_PARALLEL_PATH", raising=False)
    approved = staged(ROOT / "config/npm-tar8-candidate/package-lock.json")
    legacy = staged(ROOT / "config/npm-runtime/package-lock.json")
    identity = probe["candidate_identity"](approved)
    assert identity["distribution"] == "npm-tar8-candidate"
    assert identity["openclaw"]["version"] == PIN
    assert probe["candidate_identity"](legacy)["distribution"] == "legacy-quarantined"
    preflight = probe["preflight"]
    # Whatever PID 1 is here; the measure itself is tested in test_native_surfaces_check.py.
    monkeypatch.setitem(preflight.__globals__, "bench_problems", functools.partial(
        probe["bench_problems"], orphan_visible=lambda: False))
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(SystemExit, match="non root"):
        preflight(approved)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    with pytest.raises(SystemExit, match="unshare --net"):
        preflight(approved)
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo")])
    with pytest.raises(SystemExit, match="legacy-quarantined"):
        preflight(legacy)
    assert preflight(approved)[1]["distribution"] == "npm-tar8-candidate"
    # SURF-614-02: a hardlinked copy of the candidate would fail its checks by itself.
    plugin = Path(approved).parents[1] / "@openclaw/parallel-plugin"
    os.link(plugin / "package.json", tmp_path / "copie.json")
    with pytest.raises(SystemExit, match="banc d'essai faussé"):
        preflight(approved)


def test_process_group_cleanup_kills_children_even_when_sigterm_is_ignored() -> None:
    stop = probe["stop_process_group"]
    polite = subprocess.Popen(["sh", "-c", "sleep 60 & sleep 60"], start_new_session=True)
    result = stop(polite, timeout=5)
    assert result["group_empty"] and not result["forced_kill"]
    stubborn = subprocess.Popen(["sh", "-c", "trap '' TERM; sleep 60 & echo ready; wait"],
                                start_new_session=True, stdout=subprocess.PIPE)
    assert stubborn.stdout is not None and stubborn.stdout.readline() == b"ready\n"
    result = stop(stubborn, timeout=1)
    assert result["group_empty"] and result["forced_kill"]
    stubborn.stdout.close()


def test_a_zombie_left_in_the_group_does_not_count_as_running(
        monkeypatch: pytest.MonkeyPatch) -> None:
    members = probe["_group_members"]
    alive = probe["_group_alive"]
    child = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!; wait"],
                             start_new_session=True, stdout=subprocess.PIPE)
    assert child.stdout is not None
    grandchild = int(child.stdout.readline())
    assert alive(child.pid)
    assert {pid for pid, _ in members(child.pid)} >= {child.pid, grandchild}
    result = probe["stop_process_group"](child, timeout=5)
    assert result["group_empty"] and not alive(child.pid)
    child.stdout.close()
    # A container init that never reaps leaves killed children as zombies: they run
    # nothing and hold no socket, so the group counts as empty; a live member does not.
    scope = alive.__globals__
    monkeypatch.setitem(scope, "_group_members", lambda pgid: [(pgid + 1, "Z")])
    assert not alive(4242)
    monkeypatch.setitem(scope, "_group_members", lambda pgid: [(pgid + 1, "Z"), (pgid, "S")])
    assert alive(4242)


def test_gateway_context_cleans_up_when_the_experiment_fails(tmp_path: Path) -> None:
    script = tmp_path / "fake-gateway"
    port = probe["_free_port"]()
    script.write_text("#!/bin/sh\nexec python3 -c 'import socket,time;"
                      f"s=socket.socket();s.bind((\"127.0.0.1\",{port}));s.listen();"
                      "time.sleep(120)'\n")
    script.chmod(0o755)
    cleanup: dict[str, Any] = {}
    with pytest.raises(TimeoutError), probe["gateway"](
            str(script), tmp_path, {"PATH": "/usr/bin:/bin"}, port, "t", cleanup):
        raise TimeoutError("budget dépassé")
    assert cleanup["gateway"]["group_empty"]
    assert cleanup["gateway_port_listeners_after_stop"] == []


# ------------------------------------------------------------------ report

def test_anonymisation_is_deterministic_and_complete() -> None:
    literals = {"/tmp/clawfedora-g05t1-abc": "<profil>", "a" * 64: "<jeton>", ":4242": ":<port>"}
    report = {
        "rows": [{"path": "/tmp/clawfedora-g05t1-abc/state", "at": 17, "nonce": "G05-N-0000000f",
                  "url": "http://127.0.0.1:4242/#bootstrapToken=secret&token=" + "a" * 64,
                  "run": "6f1f3c9e-1a2b-4c3d-8e9f-0123456789ab"},
                 {"nonce": "G05-N-0000000f", "device": "b" * 64,
                  "again": "6f1f3c9e-1a2b-4c3d-8e9f-0123456789ab"}],
    }
    once = probe["anonymize"](report, literals)
    text = json.dumps(once)
    for secret in ("/tmp/clawfedora", "a" * 64, "b" * 64, "4242", "secret", "G05-N-0000000f",
                   "6f1f3c9e"):
        assert secret not in text, secret
    assert "at" not in once["rows"][0]
    assert once["rows"][0]["nonce"] == once["rows"][1]["nonce"] == "<nonce-1>"
    assert once["rows"][0]["run"] == once["rows"][1]["again"] == "<uuid-1>"
    assert probe["anonymize"](once, literals) == once
    assert probe["anonymize"](report, literals) == once


def test_render_refuses_a_report_that_still_holds_a_secret() -> None:
    literals = {"jeton-tres-secret-g05": "<jeton>"}
    text = probe["render"]({"candidate": {"lock_sha256": "c" * 64}, "x": "jeton-tres-secret-g05"},
                           literals)
    assert "<jeton>" in text and "c" * 64 in text  # public candidate identity is kept
    with pytest.raises(SystemExit, match="anonymisation"):
        probe["render"]({"candidate": "jeton-tres-secret-g05"}, literals)


def test_harness_failures_are_collected_from_rows_cleanup_and_leaks() -> None:
    clean = {"cleanup": {"gateway": {"group_empty": True}, "gateway_port_listeners_after_stop": [],
                         "fake_ollama_listeners_after_stop": []},
             "rows": [{"path": "p", "outcome": "INFERENCE", "harness": []}]}
    assert probe["harness_failures"](clean) == []
    broken = {**clean, "rows": [{"path": "p", "outcome": "HARNESS_FAILURE", "harness": ["x"]}],
              "sentinel_leaks": ["gateway.log"], "aborted": "TimeoutError"}
    found = probe["harness_failures"](broken)
    assert len(found) == 3 and any("sentinelle" in item for item in found)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")
def test_javascript_assets_parse() -> None:
    for path in sorted((SCRIPT.parent / "native_probe").glob("*.mjs")):
        subprocess.run(["node", "--check", str(path)], check=True)


# ------------------------------------------------------------------ committed evidence

def _rows(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if "outcome" in value and "harness" in value:
            found.append(value)
        for item in value.values():
            found += _rows(item)
    elif isinstance(value, list):
        for item in value:
            found += _rows(item)
    return found


def test_committed_evidence_is_anonymous_complete_and_consistent() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    for forbidden in ("/tmp/", "/home/", "/var/", "g05-sentinelle", "bootstrapToken=_"):
        assert forbidden not in raw, forbidden
    evidence = json.loads(raw)
    assert evidence["schema"] == 2 and evidence["lot"] == "G05-T1"
    assert evidence["candidate"]["distribution"] == "npm-tar8-candidate"
    policy = json.loads((ROOT / "config/npm-tar8-candidate/policy.json").read_text())
    assert evidence["candidate"]["lock_sha256"] == policy["candidate"]["lock_sha256"]
    assert evidence["inference"] == "FAKE_OLLAMA_SYNTHETIC"
    assert evidence["physical_qualification"] == "NOT_RUN"
    assert evidence["harness_failures"] == [] and evidence["sentinel_leaks"] == []
    assert evidence["isolation"]["interfaces"] == ["lo"]
    assert not evidence["isolation"]["euid_is_root"]
    assert not evidence["isolation"]["gateway_env_has_proxy"]
    assert evidence["cleanup"]["gateway"]["group_empty"]
    rows = _rows(evidence)
    assert rows and {row["outcome"] for row in rows} <= OUTCOMES - {"HARNESS_FAILURE"}
    held = [row for row in evidence["admission_paths"] if row["lock_requested"]]
    assert held and all(row["lock_free_measured_before"] is False for row in held)
    # R01: the claim rests on the lock state measured at the fake Ollama.
    assert any(row["inference_under_worker_lock"] for row in held)
    for row in rows:
        if row.get("inference_under_worker_lock"):
            assert False in row["lock_free_at_requests"]
    gated = [row for row in evidence["before_agent_run_gate"] if row.get("gate_marker")]
    assert gated and all(row["ollama_requests"] == 0 for row in gated)
    # A stop is claimed only with a correlated end reporting a failure, never success.
    assert all(row["agent_end_success"] == [False] for row in gated)
    for row in rows:
        if row["outcome"] == "STOPPED_AFTER_BEFORE_AGENT_RUN":
            assert row["agent_end_success"] and True not in row["agent_end_success"]
    browser = evidence["control_ui_browser"]
    stop, attachment = browser["stop"], browser["attachment"]
    assert stop["interruption_attested"] and stop["agent_end_success"] == [False]
    assert attachment["outcome"] == "INFERENCE" and attachment["text_marker_received"]
    assert attachment["agent_end_success"] == [True] and not attachment["stream_interrupted"]
    # AN-09: the empty list comes from answered queries, not from failed ones.
    listings = evidence["projects"]["listed_besides_workspaces_within_30s"]
    for listing in listings.values():
        assert listing["verdict"] == "empty_list" and listing["answered"] > 0
        assert listing["failed"] == []
    text = REPORT.read_text(encoding="utf-8")
    digest = hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()
    assert digest in UPDATE.read_text(encoding="utf-8"), "rapport : empreinte de la preuve à jour"
    assert "`NOT_RUN`" in text and "CANDIDATE_SUPPORTED" in text and "BLOCKED" in text
