"""Inference gate (G05-T2b, CA-573-01/04/05): no generation reaches Ollama outside the
admitted turn, from another process than the turn's owner, or while an earlier upstream
request is still running or uncertain."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from clawfedora import inference_gate as gate
from clawfedora import native_admission as admission
from clawfedora.openclaw_config import INFERENCE_GATE_URL, build_openclaw_patch
from clawfedora.project_worker import maintenance_lock, worker_lock

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3.5:9b-q4_K_M"
ME = os.getpid()
DEAD = 2**22 + 12345
PEER = ("127.0.0.1", 40000)


def _yes(_pid: int, _peer: gate.Peer, _server: gate.Peer) -> bool:
    return True


def _no(_pid: int, _peer: gate.Peer, _server: gate.Peer) -> bool:
    return False


def _runtime(tmp_path: Path) -> Path:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True, mode=0o700)
    return runtime


def _record(runtime: Path, *, holder: int = ME, owner: int = ME, start: object = "auto",
            model: str = MODEL, provider: str = "ollama", name: str = "0" * 32,
            kind: str = "native") -> Path:
    folder = admission._admission_dir(runtime, create=True)
    path = folder / f"inflight-{name}.json"
    admission._write_private(path, {
        "v": 1, "kind": kind, "holder_pid": holder, "owner_pid": owner,
        "owner_start": admission._proc_start(owner) if start == "auto" else start,
        "modelProviderId": provider, "modelId": model})
    return path


def _kinds(runtime: Path) -> list[tuple[str, str | None]]:
    return [(str(record.get("kind")), record.get("state")) if record else ("?", None)
            for _path, record in admission.inflight(runtime)]


def _chat(model: object = MODEL) -> bytes:
    return json.dumps({"model": model, "messages": [{"role": "user", "content": "x"}]}).encode()


def _decide(runtime: Path, body: bytes, owns: gate.Owns = _yes, route: str = "/api/chat") -> Any:
    return gate.decide(runtime, "POST", route, body, PEER, owns=owns)


# -------------------------------------------------------------- configuration


def test_the_gateway_provider_points_at_the_gate_not_at_ollama(tmp_path: Path) -> None:
    config = build_openclaw_patch(ROOT, tmp_path)
    providers = config["models"]["providers"]
    assert providers["ollama"]["baseUrl"] == INFERENCE_GATE_URL == gate.GATE_URL
    assert gate.GATE_URL == "http://127.0.0.1:11435"
    assert all(":11434" not in json.dumps(spec) for spec in providers.values())


# ------------------------------------------------------------------ decisions


def test_no_record_means_no_generation(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    for route in sorted(gate.GENERATION):
        reason = _decide(runtime, _chat(), route=route)
        assert reason is not None and "aucun tour admis" in reason


def test_metadata_passes_and_everything_else_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    for method, route in sorted(gate.METADATA):
        assert gate.decide(runtime, method, route + "?x=1", b"") is None
    for method, route in [("POST", "/api/pull"), ("DELETE", "/api/delete"),
                          ("POST", "/api/create"), ("POST", "/api/copy"),
                          ("POST", "/api/push"), ("GET", "/api/chat"),
                          ("POST", "/api/blobs/sha256:00"), ("PUT", "/api/chat")]:
        assert gate.decide(runtime, method, route, b"{}") == "route non autorisée"


def test_the_admitted_turn_from_its_owner_holding_the_lock_is_forwarded(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        assert _decide(runtime, _chat()) is None
        assert _decide(runtime, _chat(), route="/v1/chat/completions") is None
        assert "modèle différent" in str(_decide(runtime, _chat("autre:1b")))
        assert "modèle absent" in str(_decide(runtime, _chat(None)))
        assert "illisible" in str(_decide(runtime, b"{"))


def test_a_compaction_generates_on_its_model_and_never_with_tools(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    tools = json.dumps({"model": MODEL, "messages": [], "tools": [{"type": "function"}]}).encode()
    with worker_lock(runtime):
        record = _record(runtime, kind=gate.COMPACTION_KIND)
        assert gate.current_turn(runtime) != gate.NO_TURN
        assert _decide(runtime, _chat()) is None
        assert "aucun outil" in str(_decide(runtime, tools))
        assert "aucun outil" in str(_decide(runtime, tools, route="/v1/chat/completions"))
        assert "modèle différent" in str(_decide(runtime, _chat("autre:1b")))
        assert "connexion étrangère" in str(_decide(runtime, _chat(), owns=_no))
        record.unlink()
        _record(runtime)
        assert _decide(runtime, tools) is None  # a turn keeps its tools


def _title(source: str = "Question", **more: Any) -> bytes:
    return json.dumps({"model": MODEL, "messages": [
        {"role": "system", "content": "Generate a concise session title"},
        {"role": "user", "content": json.dumps({"conversationLabelSource": source})}],
        **more}).encode()


def test_the_title_of_a_conversation_never_takes_the_place_of_its_question(
        tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        assert _decide(runtime, _title()) == gate.TITLE
        assert _decide(runtime, _title(), route="/v1/chat/completions") == gate.TITLE
        # A question stays a question, even about this very text, in a turn with its tools.
        quoted = [{"role": "user", "content": 'Que veut dire {"conversationLabelSource": "x"} ?'}]
        history = [{"role": "user", "content": "Avant"}, *json.loads(_title())["messages"]]
        for body in (_title(tools=[{"type": "function"}]), _chat(),
                     json.dumps({"model": MODEL, "messages": quoted}).encode(),
                     json.dumps({"model": MODEL, "messages": history}).encode()):
            assert _decide(runtime, body) is None


def test_ca_573_04_a_connection_of_another_process_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        assert _decide(runtime, _chat(), owns=_no) == "connexion étrangère au tour admis"
        # Without a known peer, nothing is forwarded either.
        assert gate.admitted(runtime, MODEL, None, owns=_yes) == \
            "connexion étrangère au tour admis"


@pytest.mark.parametrize(("owner", "start"), [
    (DEAD, 1),            # the Gateway that ran the hook is gone (crash, restart)
    (ME, 1),              # same pid, another process start: a reused pid
    (ME, None),           # no start time recorded: not provable
    ("1234", 1),          # malformed
])
def test_ca_573_04_an_orphan_record_admits_nothing(tmp_path: Path, owner: Any,
                                                   start: Any) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        # The holder is alive and holds the lock: only the owner check refuses.
        _record(runtime, owner=owner, start=start)
        assert _decide(runtime, _chat()) == (
            "registre orphelin : processus propriétaire du tour disparu ou remplacé")


def test_ca_573_05_a_running_upstream_request_refuses_the_next_one(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        _record(runtime, kind="upstream", name="1" * 32)
        assert _decide(runtime, _chat()) == gate.BUSY
        # Even the owner's connection, and even after the turn record is gone.
        (runtime / "state/admission" / f"inflight-{'0' * 32}.json").unlink()
        assert _decide(runtime, _chat()) == gate.BUSY


def test_a_record_whose_holder_lost_the_lock_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    _record(runtime)
    assert "verrou worker non tenu" in str(_decide(runtime, _chat()))


def test_a_dead_holder_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    _record(runtime, holder=DEAD)
    assert "détenteur du tour disparu" in str(gate.admitted(runtime, MODEL, PEER, owns=_yes))


def test_two_turns_or_an_unreadable_record_are_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        _record(runtime, name="1" * 32)
        assert gate.admitted(runtime, MODEL, PEER, owns=_yes) == "registre d'admission ambigu"
    runtime = _runtime(tmp_path / "b")
    path = _record(runtime)
    path.chmod(0o644)  # not private: read as unreadable, never trusted
    assert gate.admitted(runtime, MODEL, PEER, owns=_yes) == "registre d'admission ambigu"


def test_a_non_ollama_record_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime, provider="openai")
        assert "modèle différent" in str(gate.admitted(runtime, MODEL, PEER, owns=_yes))


# --------------------------------------------------- kernel socket ownership


def _listener() -> socket.socket:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    return server


CHILD_CLIENT = """
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
print(s.getsockname()[1], flush=True)
time.sleep(30)
"""


def test_socket_ownership_is_read_from_the_kernel() -> None:
    with _listener() as server:
        address = ("127.0.0.1", server.getsockname()[1])
        with socket.create_connection(address) as mine:
            client = ("127.0.0.1", mine.getsockname()[1])
            assert gate.socket_inode(client, address) is not None
            assert gate.owns_socket(ME, client, address)
            assert gate.socket_pids(client, address) == {ME}
        child = subprocess.Popen([sys.executable, "-c", CHILD_CLIENT, str(address[1])],
                                 stdout=subprocess.PIPE, text=True)
        try:
            assert child.stdout is not None
            port = int(child.stdout.readline())
            theirs = ("127.0.0.1", port)
            assert gate.owns_socket(child.pid, theirs, address)
            assert not gate.owns_socket(ME, theirs, address)
            assert gate.socket_pids(theirs, address) == {child.pid}
        finally:
            child.kill()
            child.wait()
        assert not gate.owns_socket(ME, ("127.0.0.1", 1), address)


def test_proc_addresses_match_the_kernel_format() -> None:
    assert gate._proc_address("127.0.0.1", 11435, v6=False) == "0100007F:2CAB"
    assert gate._proc_address("127.0.0.1", 80, v6=True) == \
        "0000000000000000FFFF00000100007F:0050"


# ------------------------------------------------------------------ server


class _Upstream(BaseHTTPRequestHandler):
    """Scripted Ollama: streams, delays its headers, tracks what runs and what is loaded."""

    protocol_version = "HTTP/1.1"
    seen: list[tuple[str, str]] = []
    bodies: list[dict[str, Any]] = []
    pieces = 3
    delay = 0.0
    header_delay = 0.0
    sticky = False  # the model never unloads (an unattestable stop)
    unload_lag = 0.0
    state = threading.Lock()
    active = 0
    max_active = 0
    loaded: set[str] = set()
    unloads: list[str] = []
    closed = threading.Event()
    closed_before_headers = threading.Event()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    @classmethod
    def reset(cls) -> None:
        cls.bodies = []
        cls.seen, cls.pieces, cls.delay, cls.header_delay = [], 3, 0.0, 0.0
        cls.sticky, cls.unload_lag, cls.active, cls.max_active = False, 0.0, 0, 0
        cls.loaded, cls.unloads = set(), []
        cls.closed, cls.closed_before_headers = threading.Event(), threading.Event()

    def _json(self, value: Any) -> None:
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _client_closed(self) -> bool:
        try:
            return self.connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b""
        except BlockingIOError:
            return False
        except OSError:
            return True

    def do_GET(self) -> None:
        cls = type(self)
        cls.seen.append((self.command, self.path))
        if self.path == "/api/ps":
            with cls.state:
                names = sorted(cls.loaded)
            self._json({"models": [{"name": name, "model": name} for name in names]})
        else:
            self._json({"models": []})

    def do_POST(self) -> None:
        cls = type(self)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        cls.seen.append((self.command, self.path))
        cls.bodies.append(body)
        model = str(body.get("model"))
        if self.path == "/api/generate" and body.get("keep_alive") == 0 and "prompt" not in body:
            cls.unloads.append(model)
            self._json({"model": model, "done": True, "done_reason": "unload"})
            threading.Thread(target=cls._unload, args=(model,), daemon=True).start()
            return
        with cls.state:
            cls.active += 1
            cls.max_active = max(cls.max_active, cls.active)
            cls.loaded.add(model)
        try:
            deadline = time.monotonic() + cls.header_delay
            while time.monotonic() < deadline:
                if self._client_closed():
                    cls.closed_before_headers.set()
                    return  # like Ollama: a request whose connection closed is cancelled
                time.sleep(0.02)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for index in range(cls.pieces):
                data = json.dumps({"piece": index}).encode() + b"\n"
                self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                self.wfile.flush()
                time.sleep(cls.delay)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            cls.closed.set()
        finally:
            with cls.state:
                cls.active -= 1

    @classmethod
    def _unload(cls, model: str) -> None:
        """Ollama unloads a model only once no request still runs on it."""
        time.sleep(cls.unload_lag)
        while True:
            with cls.state:
                if cls.sticky:
                    return
                if cls.active == 0:
                    cls.loaded.discard(model)
                    return
            time.sleep(0.02)


_UPSTREAM_PORT = [0]


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@contextlib.contextmanager
def _servers(runtime: Path) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    _Upstream.reset()
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    upstream.daemon_threads = True
    _UPSTREAM_PORT[0] = upstream.server_port
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    logged: list[dict[str, Any]] = []
    original = gate._log
    gate._log = lambda **fields: logged.append(fields)  # type: ignore[assignment]
    port = _port()
    front = gate.serve(runtime, ("127.0.0.1", port), ("127.0.0.1", upstream.server_port))
    threading.Thread(target=front.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{port}", logged
    finally:
        gate._log = original  # type: ignore[assignment]
        for server in (front, upstream):
            server.shutdown()
            server.server_close()


def _post(url: str, body: bytes, timeout: float = 20) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def _raw(url: str, body: bytes) -> socket.socket:
    host, port = url.removeprefix("http://").split(":")
    raw = socket.create_connection((host, int(port)), timeout=20)
    raw.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
    return raw


def _all(raw: socket.socket) -> bytes:
    """The whole answer: headers and body may arrive in separate segments."""
    answer = b""
    while data := raw.recv(65536):
        answer += data
    return answer


def _end(logged: list[dict[str, Any]]) -> dict[str, Any]:
    """The gate's upstream_end line: logged just after the record is removed."""
    assert _wait(lambda: any(e.get("decision") == "upstream_end" for e in logged))
    return next(e for e in reversed(logged) if e.get("decision") == "upstream_end")


def _wait(condition: Any, budget: float = 15.0) -> bool:
    deadline = time.monotonic() + budget
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


FOREIGN = """
import json, sys, urllib.request, urllib.error
request = urllib.request.Request(sys.argv[1], data=sys.argv[2].encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(request, timeout=20) as response:
        print(json.dumps({"status": response.status}))
except urllib.error.HTTPError as error:
    print(json.dumps({"status": error.code, "error": json.loads(error.read())["error"]}))
"""


def _foreign(url: str, body: bytes) -> dict[str, Any]:
    """The same request, from another local process (an agent tool, any program)."""
    done = subprocess.run([sys.executable, "-c", FOREIGN, url + "/api/chat", body.decode()],
                          capture_output=True, text=True, timeout=60, check=True)
    value: dict[str, Any] = json.loads(done.stdout)
    return value


def test_refusal_is_explicit_json_and_nothing_reaches_upstream(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with _servers(runtime) as (url, logged):
        status, body = _post(url + "/api/chat", _chat())
        assert status == 400  # read verbatim by OpenClaw, unlike 403 (sign-in) or 5xx
        message = json.loads(body)["error"]
        assert message.startswith(gate.REFUSAL) and "aucun tour admis" in message
        assert _Upstream.seen == []
        with urllib.request.urlopen(url + "/api/tags", timeout=10) as response:  # noqa: S310
            assert response.status == 200
        assert _Upstream.seen == [("GET", "/api/tags")]
        status, body = _post(url + "/api/pull", b"{}")
        assert status == 403 and "route non autorisée" in json.loads(body)["error"]
        assert [entry["decision"] for entry in logged] == ["refused", "refused"]
        assert "content" not in json.dumps(logged)  # never a prompt in the log


def test_oversized_or_chunked_bodies_are_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with _servers(runtime) as (url, _logged):
        host, port = url.removeprefix("http://").split(":")
        with socket.create_connection((host, int(port)), timeout=10) as raw:
            raw.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n"
                        b"0\r\n\r\n")
            assert raw.recv(4096).startswith(b"HTTP/1.1 413")
        with socket.create_connection((host, int(port)), timeout=10) as raw:
            raw.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Length: "
                        + str(gate.MAX_BODY + 1).encode() + b"\r\n\r\n")
            assert raw.recv(4096).startswith(b"HTTP/1.1 413")
        assert _Upstream.seen == []


def test_an_admitted_turn_is_streamed_and_its_upstream_record_removed(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        _record(runtime)
        status, body = _post(url + "/api/chat", _chat())
        assert status == 200
        assert [json.loads(line)["piece"] for line in body.splitlines()] == [0, 1, 2]
        assert _Upstream.seen == [("POST", "/api/chat")]
        assert _wait(lambda: _kinds(runtime) == [("native", None)])
        assert _end(logged)["outcome"] == "completed" and _Upstream.unloads == []
        decisions = [entry["decision"] for entry in logged]
        assert decisions == ["forwarded", "upstream_end"]


def test_a_summary_leaves_without_the_tools_and_a_turn_keeps_them(tmp_path: Path) -> None:
    """Since 2026.12.21 OpenClaw sends the tools with its summary request."""
    runtime = _runtime(tmp_path)
    message = {"role": "user", "content": "Résume « ça »."}
    asked = {"model": MODEL, "messages": [message], "tools": [{"type": "function"}],
             "tool_choice": "none", "options": {"num_ctx": 32768}}
    body = json.dumps(asked).encode()
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        record = _record(runtime, kind=gate.COMPACTION_KIND)
        assert _post(url + "/api/chat", body)[0] == 200
        assert _Upstream.bodies == [
            {key: asked[key] for key in ("model", "messages", "options")}]
        # The model, the owner and the turn are still checked.
        other = json.dumps({**asked, "model": "autre:1b"}).encode()
        assert _wait(lambda: len(_kinds(runtime)) == 1)
        assert _post(url + "/api/chat", other)[0] == 400
        record.unlink()
        _record(runtime)
        assert _post(url + "/api/chat", body)[0] == 200
        assert _Upstream.bodies[1:] == [asked]
        assert [entry["decision"] for entry in logged if entry["decision"] != "upstream_end"] == [
            "forwarded", "refused", "forwarded"]


def test_a_summary_asked_during_a_turn_leaves_without_the_tools(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    ask = {"role": "user", "content": gate.SUMMARY_REQUEST + " It replaces the conversation."}
    tools = {"tools": [{"type": "function"}]}

    def body(*messages: dict[str, Any]) -> bytes:
        return json.dumps({"model": MODEL, "messages": list(messages), **tools}).encode()

    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        _record(runtime)
        assert _post(url + "/api/chat", body(ask))[0] == 200
        assert _Upstream.bodies == [{"model": MODEL, "messages": [ask]}]
    parts = {"role": "user", "content": [{"type": "text", "text": ask["content"]}]}
    assert gate.asks_for_a_summary(body(parts))
    # A turn keeps its tools: the sentence quoted, older, or written by the model.
    answer = {"role": "assistant", "content": ask["content"]}
    question = {"role": "user", "content": f"Que veut dire « {gate.SUMMARY_REQUEST} » ?"}
    for messages in ((ask, question), (ask, answer), (question,), ()):
        assert not gate.asks_for_a_summary(body(*messages))
    for raw in (b"", b"{", b"[]", b'{"messages": [1]}', b'{"messages": [{"role": "user"}]}'):
        assert not gate.asks_for_a_summary(raw)


def test_a_body_without_tools_is_not_rewritten() -> None:
    for body in (b"", b"{", b"[]", _chat(), b'{"model":  "a"}'):
        assert gate.without_tools(body) is body


def test_ca_573_04_a_concurrent_foreign_request_never_reaches_ollama(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        _record(runtime)
        _Upstream.pieces, _Upstream.delay = 40, 0.05
        owner = threading.Thread(target=_post, args=(url + "/api/chat", _chat()))
        owner.start()
        assert _wait(lambda: _Upstream.active == 1)
        # Same model, same moment, from another process: refused by the kernel check.
        answer = _foreign(url, _chat())
        assert answer["status"] == 400 and "connexion étrangère" in answer["error"]
        owner.join(30)
        # And after the owner's request, still refused.
        answer = _foreign(url, _chat())
        assert answer["status"] == 400 and "connexion étrangère" in answer["error"]
    assert _Upstream.max_active == 1
    assert [route for method, route in _Upstream.seen if method == "POST"] == ["/api/chat"]


def test_ca_573_05_the_owner_cannot_run_two_generations_at_once(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        _record(runtime)
        _Upstream.pieces, _Upstream.delay = 40, 0.05
        first = threading.Thread(target=_post, args=(url + "/api/chat", _chat()))
        first.start()
        assert _wait(lambda: _Upstream.active == 1)
        status, body = _post(url + "/api/chat", _chat())
        assert status == 400 and gate.BUSY in json.loads(body)["error"]
        first.join(30)
        # Once Ollama's response ended, the next generation of the turn passes.
        assert _wait(lambda: _kinds(runtime) == [("native", None)])
        assert _post(url + "/api/chat", _chat())[0] == 200
    assert _Upstream.max_active == 1


def test_ca_573_05_a_running_upstream_request_blocks_lock_maintenance_and_tickets(
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    turn: Path | None = None
    with _servers(runtime) as (url, _logged):
        with worker_lock(runtime):
            turn = _record(runtime)
            _Upstream.pieces, _Upstream.delay = 60, 0.05
            first = threading.Thread(target=_post, args=(url + "/api/chat", _chat()))
            first.start()
            assert _wait(lambda: _Upstream.active == 1)
            # The turn's end is attested while Ollama still answers: its record goes...
            turn.unlink()
        # ...but the worker lock, maintenance and the gaming profile (they read the
        # same in-flight folder) stay refused until the upstream request ended.
        assert _kinds(runtime) == [("upstream", "active")]
        for guard in (lambda: worker_lock(runtime),
                      lambda: worker_lock(runtime, allow_gaming=True),
                      lambda: maintenance_lock(runtime, inherited_fd=999)):
            with pytest.raises(ValueError, match="incertaine"), guard():
                pass
        first.join(30)
        assert _wait(lambda: _kinds(runtime) == [])
        with worker_lock(runtime):
            pass


def test_ca_573_05_a_client_gone_before_the_headers_stops_and_attests(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        _record(runtime)
        _Upstream.header_delay, _Upstream.unload_lag = 30.0, 1.0
        raw = _raw(url, _chat())
        assert _wait(lambda: _Upstream.active == 1)
        raw.close()  # before Ollama sent any byte or header
        # Ollama saw its connection close at once, long before its 30 s.
        assert _Upstream.closed_before_headers.wait(5)
        # While the stop is not attested, nothing else may start.
        assert _wait(lambda: ("upstream", "draining") in _kinds(runtime), 5)
        assert _decide(runtime, _chat()) == gate.BUSY
        assert _wait(lambda: _kinds(runtime) == [("native", None)])
        end = _end(logged)
        assert end["outcome"] == "model_unloaded"
        assert end["client_gone"] is True and end["answered"] is False
        assert _Upstream.unloads == [MODEL]


def test_ca_573_05_a_client_gone_mid_stream_stops_and_attests(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        _record(runtime)
        _Upstream.pieces, _Upstream.delay = 400, 0.05
        raw = _raw(url, _chat())
        assert raw.recv(4096).startswith(b"HTTP/1.1 200")
        raw.close()
        assert _Upstream.closed.wait(15)
        assert _wait(lambda: _kinds(runtime) == [("native", None)])
        end = _end(logged)
        assert end["outcome"] == "model_unloaded" and end["answered"] is True


def test_ca_573_05_an_unattested_stop_stays_uncertain_until_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _runtime(tmp_path)
    monkeypatch.setattr(gate, "DRAIN_S", 1.0)
    with _servers(runtime) as (url, logged):
        with worker_lock(runtime):
            turn = _record(runtime)
            _Upstream.header_delay, _Upstream.sticky = 30.0, True
            raw = _raw(url, _chat())
            assert _wait(lambda: _Upstream.active == 1)
            raw.close()
            assert _wait(lambda: ("upstream", "uncertain") in _kinds(runtime))
            assert _end(logged)["outcome"] == "uncertain"
            turn.unlink()
        assert _decide(runtime, _chat()) == gate.BUSY
        with pytest.raises(ValueError, match="incertaine"), worker_lock(runtime):
            pass
        # The T2a recovery is the only way out: refused while Ollama has the model
        # loaded, then it archives the record once Ollama attests that nothing runs.
        with pytest.raises(ValueError, match="modèle chargé"), \
                _ollama_at(url, runtime):
            admission.recover(runtime)
        _Upstream.sticky = False
        with _Upstream.state:
            _Upstream.loaded.clear()
        with _ollama_at(url, runtime):
            (entry,) = admission.recover(runtime)
        assert entry["record"]["kind"] == "upstream" and _kinds(runtime) == []


@contextlib.contextmanager
def _ollama_at(url: str, runtime: Path) -> Iterator[None]:
    """Point the T2a recovery's Ollama attestation at the scripted upstream."""
    from clawfedora import ollama_api

    del url, runtime
    real = ollama_api.request_json

    def scripted(target: str, **kwargs: Any) -> dict[str, Any]:
        assert target.startswith(ollama_api.ENDPOINT)  # the pinned endpoint, nothing else
        with urllib.request.urlopen(  # noqa: S310
                f"http://127.0.0.1:{_UPSTREAM_PORT[0]}" + target[len(ollama_api.ENDPOINT):],
                timeout=5) as response:
            value: dict[str, Any] = json.loads(response.read())
            return value

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ollama_api, "request_json", scripted)
        yield
    assert ollama_api.request_json is real


def test_unreachable_ollama_is_a_502_and_leaves_nothing_uncertain(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime)
        port = _port()
        front = gate.serve(runtime, ("127.0.0.1", port), ("127.0.0.1", _port()))
        threading.Thread(target=front.serve_forever, daemon=True).start()
        try:
            status, body = _post(f"http://127.0.0.1:{port}/api/chat", _chat())
        finally:
            front.shutdown()
            front.server_close()
        assert status == 502 and "Ollama injoignable" in json.loads(body)["error"]
        assert _kinds(runtime) == [("native", None)]  # stopped Ollama: nothing runs


def test_records_of_a_previous_gate_are_settled_by_attestation_only(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    _record(runtime, kind="upstream", owner=DEAD, start=1, name="1" * 32)
    # A live gate's record: it holds the lease (whatever its pid says), left alone.
    folder = admission._admission_dir(runtime, create=False)
    live = admission.lease_write(folder / f"inflight-{'2' * 32}.json",
                                 {"v": 1, "kind": "upstream", "modelId": MODEL})
    _record(runtime, owner=DEAD, start=1, name="3" * 32)  # a turn: T2a recovery only
    assert gate.reconcile(runtime, attest=lambda _u, _m: None) == ["uncertain"]
    states = sorted(_kinds(runtime), key=str)
    assert states == sorted([("native", None), ("upstream", None),
                             ("upstream", "uncertain")], key=str)
    assert gate.reconcile(runtime, attest=lambda _u, _m: "model_unloaded") == ["model_unloaded"]
    assert sorted(_kinds(runtime), key=str) == sorted([("native", None), ("upstream", None)],
                                                      key=str)
    os.close(live)


def test_attestation_requires_the_model_gone_or_ollama_stopped() -> None:
    def fake(answers: list[Any]) -> Any:
        def request(_upstream: Any, method: str, route: str, _payload: Any,
                    timeout: float) -> Any:
            if route == "/api/generate":
                return {}
            answer = answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return answer
        return request

    loaded = {"models": [{"name": MODEL, "model": MODEL}]}
    other = {"models": [{"name": "autre:1b", "model": "autre:1b"}]}
    ticks = iter(range(100))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gate, "_request", fake([loaded, OSError("x"), other]))
        assert gate.attest_stopped(("127.0.0.1", 1), MODEL, budget=50,
                                   clock=lambda: float(next(ticks)),
                                   sleep=lambda _s: None) == "model_unloaded"
        patch.setattr(gate, "_request", fake([ConnectionRefusedError()]))
        assert gate.attest_stopped(("127.0.0.1", 1), MODEL, budget=5) == "ollama_stopped"
        patch.setattr(gate, "_request", fake([loaded] * 10))
        ticks = iter(range(100))
        assert gate.attest_stopped(("127.0.0.1", 1), MODEL, budget=3,
                                   clock=lambda: float(next(ticks)),
                                   sleep=lambda _s: None) is None


def test_the_gate_listens_and_forwards_on_loopback_only(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="boucle locale"):
        gate.serve(tmp_path, ("0.0.0.0", 0))  # noqa: S104
    with pytest.raises(ValueError, match="boucle locale"):
        gate.serve(tmp_path, ("127.0.0.1", 0), ("192.0.2.1", 11434))


def test_main_requires_an_absolute_runtime(capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main([]) == 2 and gate.main(["relative"]) == 2
    assert "usage" in capsys.readouterr().err


def test_the_daily_unit_starts_the_gate_before_the_gateway() -> None:
    daily = (ROOT / "scripts/linux/11_daily_profile.sh").read_text(encoding="utf-8")
    unit = daily.split("clawfedora-inference-gate.service\" <<EOF", 1)[1].split("\nEOF", 1)[0]
    assert "-m clawfedora.inference_gate \"$RUNTIME_ROOT\"" in unit
    assert "PartOf=openclaw-gateway.service" in unit and "UMask=0077" in unit
    dropin = daily.split("openclaw-daily.conf\" <<EOF", 1)[1].split("\nEOF", 1)[0]
    assert "Requires=clawfedora-inference-gate.service" in dropin
    assert "After=clawfedora-inference-gate.service" in dropin


def test_the_shell_locks_read_the_same_in_flight_records() -> None:
    """Maintenance scripts and the gaming profile refuse while any in-flight record
    exists, so an upstream record (same name pattern) blocks them too."""
    runtime_sh = (ROOT / "scripts/linux/lib/runtime.sh").read_text(encoding="utf-8")
    assert 'state/admission/inflight-*.json' in runtime_sh
    assert gate.open_upstream.__doc__ and admission._RECORD_NAME.fullmatch(
        "inflight-" + "a" * 32 + ".json")


# ------------------------------------------ CA-573-07: atomic admission, CA-573-08: leases

HOLDER = """
import fcntl, os, sys
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
print(os.getpid(), flush=True)
sys.stdin.readline()
fcntl.flock(fd, fcntl.LOCK_UN)
print("released", flush=True)
sys.stdin.readline()
"""

TAKER = """
import sys
from pathlib import Path
from clawfedora.project_worker import maintenance_lock, worker_lock
runtime = Path(sys.argv[1])
lock = (maintenance_lock(runtime, inherited_fd=987) if sys.argv[2] == "maintenance"
        else worker_lock(runtime))
try:
    with lock:
        print("held", flush=True)
        sys.stdin.readline()
except ValueError as exc:
    print("refused " + str(exc)[:120], flush=True)
"""

LEASER = """
import sys
from pathlib import Path
from clawfedora import native_admission
native_admission.lease_write(Path(sys.argv[1]), {"v": 1, "kind": "upstream",
                                                 "modelId": sys.argv[2], "state": "active"})
print("leased", flush=True)
sys.stdin.readline()
"""


def _python(code: str, *args: str) -> subprocess.Popen[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.Popen([sys.executable, "-c", code, *args], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, env=env)


def _line(process: subprocess.Popen[str]) -> str:
    assert process.stdout is not None
    return process.stdout.readline().strip()


def _say(process: subprocess.Popen[str]) -> None:
    assert process.stdin is not None
    process.stdin.write("\n")
    process.stdin.flush()


def _close(*processes: subprocess.Popen[str]) -> None:
    for process in processes:
        with contextlib.suppress(OSError, ValueError):
            assert process.stdin is not None
            process.stdin.close()
        process.wait(20)


def _turn_held_by_another_process(runtime: Path) -> tuple[subprocess.Popen[str], Path]:
    holder = _python(HOLDER, str(runtime / "state/worker.lock"))
    pid = int(_line(holder))
    return holder, _record(runtime, holder=pid)


def _generations(seen: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [item for item in seen if item[1] in gate.GENERATION]


@pytest.mark.parametrize("taker", ["maintenance", "worker"])
def test_ca_573_07_a_lock_taken_before_the_record_is_visible_stops_the_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, taker: str,
) -> None:
    """The turn ends and a maintenance (or worker) takes worker.lock right after the
    first check, before the upstream record is visible: it sees no record and holds the
    lock. The second check sees it, and nothing reaches Ollama."""
    runtime = _runtime(tmp_path)
    holder, turn = _turn_held_by_another_process(runtime)
    original, seen = admission.lease_write, {}

    def transition(path: Path, value: dict[str, Any]) -> int:
        if not seen:
            turn.unlink()  # attested end of the turn (agent_end)...
            _say(holder)  # ...then its helper releases worker.lock
            assert _line(holder) == "released"
            seen["taker"] = _python(TAKER, str(runtime), taker)
            seen["answer"] = _line(seen["taker"])  # it took the lock: no record visible
        return original(path, value)

    monkeypatch.setattr(admission, "lease_write", transition)
    try:
        with _servers(runtime) as (url, logged):
            status, body = _post(url + "/api/chat", _chat())
            assert seen["answer"] == "held"
            assert status == 400 and "aucun tour admis" in json.loads(body)["error"]
            assert _generations(_Upstream.seen) == []  # no late generation
            assert _kinds(runtime) == []  # the record was withdrawn
            assert [e["decision"] for e in logged] == ["refused"]
    finally:
        _close(holder, *([seen["taker"]] if "taker" in seen else []))


def test_ca_573_07_the_lock_cannot_change_hands_under_an_admitted_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The holder releases worker.lock during the transition while its record stays
    (a crashed helper): the second check sees the lock no longer held by the turn."""
    runtime = _runtime(tmp_path)
    holder, _turn = _turn_held_by_another_process(runtime)
    original, calls = admission.lease_write, []

    def transition(path: Path, value: dict[str, Any]) -> int:
        if not calls:
            calls.append(path)
            _say(holder)
            assert _line(holder) == "released"
        return original(path, value)

    monkeypatch.setattr(admission, "lease_write", transition)
    try:
        with _servers(runtime) as (url, _logged):
            status, body = _post(url + "/api/chat", _chat())
            assert status == 400
            assert "verrou worker non tenu par le tour admis" in json.loads(body)["error"]
            assert _generations(_Upstream.seen) == []
            assert _kinds(runtime) == [("native", None)]
    finally:
        _close(holder)


def test_ca_573_07_a_lock_taker_after_the_record_is_visible_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Same transition, the record already visible: the maintenance is refused, the
    second check refuses the generation (turn ended), and the maintenance then runs."""
    runtime = _runtime(tmp_path)
    holder, turn = _turn_held_by_another_process(runtime)
    original, seen = admission.lease_write, {}

    def transition(path: Path, value: dict[str, Any]) -> int:
        lease = original(path, value)
        if "answer" not in seen:
            turn.unlink()
            _say(holder)
            assert _line(holder) == "released"
            taker = _python(TAKER, str(runtime), "maintenance")
            seen["answer"] = _line(taker)
            _close(taker)
        return lease

    monkeypatch.setattr(admission, "lease_write", transition)
    try:
        with _servers(runtime) as (url, _logged):
            status, body = _post(url + "/api/chat", _chat())
            assert seen["answer"].startswith("refused") and "incertaine" in seen["answer"]
            assert status == 400 and "aucun tour admis" in json.loads(body)["error"]
            assert _generations(_Upstream.seen) == []
            assert _kinds(runtime) == []
        with maintenance_lock(runtime, inherited_fd=987):
            pass  # nothing left: maintenance runs
    finally:
        _close(holder)


def _idle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ollama's /api/ps answers empty: alone, it must not be enough (CA-573-08)."""
    monkeypatch.setattr(admission, "ollama_idle",
                        lambda: {"ps": [], "checked_at": time.time()})


def test_ca_573_08_no_recovery_of_an_active_upstream_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The gate still waits for Ollama's answer (the request may still be queued there)
    and the turn record is gone: an empty /api/ps proves nothing, recovery is refused."""
    runtime = _runtime(tmp_path)
    _idle(monkeypatch)
    with _servers(runtime) as (url, logged):
        lock = contextlib.ExitStack()
        lock.enter_context(worker_lock(runtime))
        turn = _record(runtime)
        _Upstream.header_delay = 30.0
        raw = _raw(url, _chat())
        assert _wait(lambda: _Upstream.active == 1)
        turn.unlink()
        lock.close()
        with pytest.raises(ValueError, match="tient encore une requête amont"):
            admission.recover(runtime)
        assert _kinds(runtime) == [("upstream", "active")]
        raw.close()
        assert _end(logged)["outcome"] == "model_unloaded"
        assert _kinds(runtime) == []


def test_ca_573_08_no_recovery_while_draining_then_recovery_once_uncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _runtime(tmp_path)
    monkeypatch.setattr(gate, "DRAIN_S", 2.0)
    with _servers(runtime) as (url, logged):
        lock = contextlib.ExitStack()
        lock.enter_context(worker_lock(runtime))
        turn = _record(runtime)
        _Upstream.header_delay, _Upstream.sticky = 30.0, True
        raw = _raw(url, _chat())
        assert _wait(lambda: _Upstream.active == 1)
        raw.close()
        assert _wait(lambda: ("upstream", "draining") in _kinds(runtime), 5)
        turn.unlink()
        lock.close()
        _idle(monkeypatch)  # even if /api/ps answered empty while the gate drains
        with pytest.raises(ValueError, match="tient encore une requête amont"):
            admission.recover(runtime)
        assert _end(logged)["outcome"] == "uncertain"  # the gate gave up: lease released
        assert _kinds(runtime) == [("upstream", "uncertain")]
        recovered = admission.recover(runtime)
        assert [entry["record"]["state"] for entry in recovered] == ["uncertain"]
        assert _kinds(runtime) == []


def test_ca_573_08_a_lease_lives_and_dies_with_its_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _runtime(tmp_path)
    _idle(monkeypatch)
    path = admission._admission_dir(runtime, create=True) / f"inflight-{'a' * 32}.json"
    leaser = _python(LEASER, str(path), MODEL)
    try:
        assert _line(leaser) == "leased"
        assert admission.try_lease(path) is None
        with pytest.raises(ValueError, match="tient encore une requête amont"):
            admission.recover(runtime)
    finally:
        _close(leaser)  # the gate's process is gone: the kernel released the lease
    assert [entry["file"] for entry in admission.recover(runtime)] == [path.name]
    assert _kinds(runtime) == []


def test_ca_573_08_a_replaced_record_is_not_leased_by_a_stale_descriptor(
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    path = admission._admission_dir(runtime, create=True) / f"inflight-{'b' * 32}.json"
    first = admission.lease_write(path, {"v": 1, "kind": "upstream", "state": "active"})
    second = admission.lease_write(path, {"v": 1, "kind": "upstream", "state": "draining"})
    os.close(first)  # the old inode is free, the current one is held
    assert admission.try_lease(path) is None
    os.close(second)
    free = admission.try_lease(path)
    assert free is not None
    os.close(free)


# ------------------------------------------------- CA-573-09: one and the same turn


def _turn(runtime: Path, run: str, name: str) -> Path:
    """A turn of this process on MODEL: only its run and its record's name differ."""
    path = _record(runtime, name=name)
    value = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    admission._write_private(path, {**value, "runId": run})
    return path


def test_ca_573_09_a_turn_replaced_between_the_two_checks_stops_the_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Turn A ends and turn B is admitted between the checks: same Gateway, same model,
    same lock holder. Each check alone would pass; the late request of A must not."""
    runtime = _runtime(tmp_path)
    original, turns = admission.lease_write, {}

    def transition(path: Path, value: dict[str, Any]) -> int:
        if "b" not in turns:
            turns["a"].unlink()
            turns["b"] = _turn(runtime, "run-b", "b" * 32)
        return original(path, value)

    monkeypatch.setattr(admission, "lease_write", transition)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        turns["a"] = _turn(runtime, "run-a", "a" * 32)
        status, body = _post(url + "/api/chat", _chat())
        assert status == 400 and "autre tour" in json.loads(body)["error"]
        assert _generations(_Upstream.seen) == []
        assert _kinds(runtime) == [("native", None)]  # B untouched, no upstream record
        # B's own request, on its own connection, is served.
        assert _post(url + "/api/chat", _chat())[0] == 200
        assert _end(logged)["outcome"] == "completed"
        assert len(_generations(_Upstream.seen)) == 1


def test_ca_573_09_same_record_name_another_run_is_another_turn(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        path = _turn(runtime, "run-a", "a" * 32)
        pinned = gate.current_turn(runtime)
        assert gate.decide(runtime, "POST", "/api/chat", _chat(), PEER, owns=_yes,
                           turn=pinned) is None
        path.unlink()
        _turn(runtime, "run-b", "a" * 32)
        assert "autre tour" in str(gate.decide(
            runtime, "POST", "/api/chat", _chat(), PEER, owns=_yes, turn=pinned))


@pytest.mark.parametrize("before", ["turn-a", "no-turn"])
def test_ca_573_09_a_request_received_before_the_turn_never_uses_it(
    tmp_path: Path, before: str,
) -> None:
    """The connection of A is accepted, its body arrives only once B is admitted: both
    checks then see B. The turn pinned at the accept refuses the request."""
    runtime = _runtime(tmp_path)
    body = _chat()
    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        a = _turn(runtime, "run-a", "a" * 32) if before == "turn-a" else None
        pinned = threading.Event()
        original = gate.GateServer.finish_request

        def accepted(self: Any, *args: Any) -> None:
            pinned.set()  # runs in the request's thread, after the accept
            original(self, *args)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(gate.GateServer, "finish_request", accepted)
            host, port = url.removeprefix("http://").split(":")
            raw = socket.create_connection((host, int(port)), timeout=20)
            with raw:
                assert pinned.wait(15)
                if a is not None:
                    a.unlink()
                _turn(runtime, "run-b", "b" * 32)
                raw.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Length: "
                            + str(len(body)).encode() + b"\r\n\r\n" + body)
                answer = _all(raw)
        assert answer.startswith(b"HTTP/1.1 400") and b"autre tour" in answer
        assert _generations(_Upstream.seen) == []
        assert _kinds(runtime) == [("native", None)]


# ----------------------------------------- CA-573-10: nothing left before the relay


def _surrogate() -> bytes:
    return (b'{"model": "' + MODEL.encode()
            + b'", "messages": [{"role": "user", "content": "x \\ud800 y"}]}')


def _no_lease_left(runtime: Path) -> bool:
    """No descriptor of this process still points into the admission folder."""
    folder = str(runtime / "state/admission")
    names = []
    for fd in os.listdir("/proc/self/fd"):
        with contextlib.suppress(OSError):
            names.append(os.readlink(f"/proc/self/fd/{fd}"))
    return not any(name.startswith(folder) for name in names)


def test_ca_573_10_a_lone_surrogate_is_served_and_leaves_nothing(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        path = _record(runtime)
        value = json.loads(path.read_text(encoding="utf-8"))
        path.unlink()
        admission._write_private(path, {**value, "promptSha256": "0" * 64})  # compared
        assert _post(url + "/api/chat", _surrogate())[0] == 200
        assert _end(logged)["outcome"] == "completed"
        assert _kinds(runtime) == [("native", None)]
        assert _wait(lambda: _no_lease_left(runtime))
        assert _post(url + "/api/chat", _chat())[0] == 200  # the turn goes on


def test_ca_573_10_prompt_bound_never_raises(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    path = _record(runtime)
    value = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    # The hook hashes in Node, which writes a lone surrogate as U+FFFD.
    digest = hashlib.sha256("x \ufffd y".encode()).hexdigest()
    admission._write_private(path, {**value, "promptSha256": digest})
    assert gate.prompt_bound(runtime, _surrogate()) is True
    for body in (b'{"messages": 5}', b'{"messages": {"a": 1}}', b'{"messages": [5]}', b"[]"):
        assert gate.prompt_bound(runtime, body) is False
    for body in (b"{", b"\xff", b"[" * 200_000):
        assert gate.prompt_bound(runtime, body) is None


@pytest.mark.parametrize("step", ["second-check", "bound", "log", "connection"])
@pytest.mark.parametrize("error", [
    UnicodeEncodeError("utf-8", "SECRET\ud800", 6, 7, "surrogates not allowed"),
    RuntimeError("SECRET"), OSError("SECRET")])
def test_ca_573_10_a_failure_before_the_relay_withdraws_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str],
    step: str, error: Exception,
) -> None:
    """Whatever fails between the record's publication and the relay: explicit refusal,
    nothing sent, no record, no lease, and the turn's next request is served."""
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        _record(runtime)
        with pytest.MonkeyPatch.context() as patch:
            if step == "second-check":
                decide = gate.decide

                def second(*args: Any, **kwargs: Any) -> str | None:
                    if kwargs.get("own") is not None:
                        raise error
                    return decide(*args, **kwargs)

                patch.setattr(gate, "decide", second)
            elif step == "log":
                log = gate._log

                def broken(**fields: Any) -> None:
                    if fields.get("decision") == "forwarded":
                        raise error
                    log(**fields)

                patch.setattr(gate, "_log", broken)
            else:
                def failing(*_args: Any, **_kwargs: Any) -> Any:
                    raise error

                patch.setattr(gate, *{
                    "bound": ("prompt_bound", failing),
                    "connection": ("_connection", failing)}[step])
            status, body = _post(url + "/api/chat", _chat())
            assert status == 400 and "erreur interne" in json.loads(body)["error"]
        assert b"SECRET" not in body
        assert _generations(_Upstream.seen) == [] and _Upstream.unloads == []
        assert _kinds(runtime) == [("native", None)]
        assert _no_lease_left(runtime)
        assert _post(url + "/api/chat", _chat())[0] == 200
        assert "SECRET" not in json.dumps(logged) + "".join(capfd.readouterr())


def test_ca_573_10_a_non_ascii_target_is_refused_before_any_record(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        _record(runtime)
        host, port = url.removeprefix("http://").split(":")
        with socket.create_connection((host, int(port)), timeout=20) as raw:
            raw.sendall(b"POST /api/chat?x=\xe9 HTTP/1.1\r\nHost: x\r\nContent-Length: "
                        + str(len(_chat())).encode() + b"\r\n\r\n" + _chat())
            assert b"route non autoris" in _all(raw)
        assert _Upstream.seen == [] and _kinds(runtime) == [("native", None)]
