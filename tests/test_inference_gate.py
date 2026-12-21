"""Inference gate (G05-T2b, CA-573-01): no generation reaches Ollama outside an admitted turn."""

from __future__ import annotations

import contextlib
import json
import os
import socket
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
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3.5:9b-q4_K_M"


def _runtime(tmp_path: Path) -> Path:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True, mode=0o700)
    return runtime


def _record(runtime: Path, *, holder: int, model: str = MODEL, provider: str = "ollama",
            name: str = "0" * 32) -> Path:
    folder = admission._admission_dir(runtime, create=True)
    path = folder / f"inflight-{name}.json"
    admission._write_private(path, {"v": 1, "kind": "native", "holder_pid": holder,
                                    "modelProviderId": provider, "modelId": model})
    return path


def _chat(model: object = MODEL) -> bytes:
    return json.dumps({"model": model, "messages": [{"role": "user", "content": "x"}]}).encode()


def test_the_gateway_provider_points_at_the_gate_not_at_ollama(tmp_path: Path) -> None:
    config = build_openclaw_patch(ROOT, tmp_path)
    providers = config["models"]["providers"]
    assert providers["ollama"]["baseUrl"] == INFERENCE_GATE_URL == "http://127.0.0.1:11435"
    assert all(":11434" not in json.dumps(spec) for spec in providers.values())


def test_no_record_means_no_generation(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    for route in sorted(gate.GENERATION):
        reason = gate.decide(runtime, "POST", route, _chat())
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


def test_the_admitted_turn_holding_the_lock_is_forwarded(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    with worker_lock(runtime):

        _record(runtime, holder=os.getpid())
        assert gate.decide(runtime, "POST", "/api/chat", _chat()) is None
        assert gate.decide(runtime, "POST", "/v1/chat/completions", _chat()) is None
        # Another model than the admitted turn's is refused.
        assert "modèle différent" in str(gate.decide(runtime, "POST", "/api/chat",
                                                     _chat("autre:1b")))
        assert "modèle absent" in str(gate.decide(runtime, "POST", "/api/chat", _chat(None)))
        assert "illisible" in str(gate.decide(runtime, "POST", "/api/chat", b"{"))


def test_a_record_whose_holder_lost_the_lock_is_refused(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    _record(runtime, holder=os.getpid())
    # Uncertain end: the record is left, nobody holds the worker lock.
    assert "verrou worker non tenu" in str(gate.decide(runtime, "POST", "/api/chat", _chat()))


def test_a_dead_holder_is_refused(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    _record(runtime, holder=2**22 + 12345)
    assert "détenteur du tour disparu" in str(gate.admitted(runtime, MODEL))


def test_two_records_or_an_unreadable_one_are_refused(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime, holder=os.getpid())
        _record(runtime, holder=os.getpid(), name="1" * 32)
        assert gate.admitted(runtime, MODEL) == "registre d'admission ambigu"
    runtime = _runtime(tmp_path / "b")
    path = _record(runtime, holder=os.getpid())
    path.chmod(0o644)  # not private: read as unreadable, never trusted
    assert gate.admitted(runtime, MODEL) == "registre d'admission ambigu"


def test_a_non_ollama_record_is_refused(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime, holder=os.getpid(), provider="openai")
        assert "modèle différent" in str(gate.admitted(runtime, MODEL))


def test_the_gate_listens_and_forwards_on_loopback_only(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="boucle locale"):
        gate.serve(tmp_path, ("0.0.0.0", 0))  # noqa: S104
    with pytest.raises(ValueError, match="boucle locale"):
        gate.serve(tmp_path, ("127.0.0.1", 0), ("192.0.2.1", 11434))


def test_main_requires_an_absolute_runtime(capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main([]) == 2 and gate.main(["relative"]) == 2
    assert "usage" in capsys.readouterr().err


class _Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    seen: list[tuple[str, str]] = []
    pieces = 3
    delay = 0.0
    closed = threading.Event()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _reply(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        type(self).seen.append((self.command, self.path))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for index in range(type(self).pieces):
                self.wfile.write(json.dumps({"piece": index}).encode() + b"\n")
                self.wfile.flush()
                time.sleep(type(self).delay)
        except (BrokenPipeError, ConnectionResetError):
            type(self).closed.set()

    do_GET = do_POST = _reply


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@contextlib.contextmanager
def _servers(runtime: Path) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    _Upstream.seen, _Upstream.pieces, _Upstream.delay = [], 3, 0.0
    _Upstream.closed = threading.Event()
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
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


def _post(url: str, body: bytes) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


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


def test_an_admitted_turn_is_streamed_through(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, logged):
        _record(runtime, holder=os.getpid())
        status, body = _post(url + "/api/chat", _chat())
        assert status == 200
        assert [json.loads(line)["piece"] for line in body.splitlines()] == [0, 1, 2]
        assert _Upstream.seen == [("POST", "/api/chat")]
        assert logged[-1] == {"decision": "forwarded", "method": "POST", "route": "/api/chat"}


def test_a_client_disconnect_closes_the_upstream_generation(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    with worker_lock(runtime), _servers(runtime) as (url, _logged):
        _record(runtime, holder=os.getpid())
        _Upstream.pieces, _Upstream.delay = 200, 0.05
        host, port = url.removeprefix("http://").split(":")
        body = _chat()
        with socket.create_connection((host, int(port)), timeout=10) as raw:
            raw.sendall(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Length: "
                        + str(len(body)).encode() + b"\r\n\r\n" + body)
            assert raw.recv(4096).startswith(b"HTTP/1.1 200")
        assert _Upstream.closed.wait(15)


def test_unreachable_ollama_is_a_502_not_a_hang(tmp_path: Path) -> None:

    runtime = _runtime(tmp_path)
    with worker_lock(runtime):
        _record(runtime, holder=os.getpid())
        port = _port()
        front = gate.serve(runtime, ("127.0.0.1", port), ("127.0.0.1", _port()))
        threading.Thread(target=front.serve_forever, daemon=True).start()
        try:
            status, body = _post(f"http://127.0.0.1:{port}/api/chat", _chat())
        finally:
            front.shutdown()
            front.server_close()
    assert status == 502 and "Ollama injoignable" in json.loads(body)["error"]


def test_the_daily_unit_starts_the_gate_before_the_gateway() -> None:
    daily = (ROOT / "scripts/linux/11_daily_profile.sh").read_text(encoding="utf-8")
    unit = daily.split("clawfedora-inference-gate.service\" <<EOF", 1)[1].split("\nEOF", 1)[0]
    assert "-m clawfedora.inference_gate \"$RUNTIME_ROOT\"" in unit
    assert "PartOf=openclaw-gateway.service" in unit and "UMask=0077" in unit
    dropin = daily.split("openclaw-daily.conf\" <<EOF", 1)[1].split("\nEOF", 1)[0]
    assert "Requires=clawfedora-inference-gate.service" in dropin
    assert "After=clawfedora-inference-gate.service" in dropin
