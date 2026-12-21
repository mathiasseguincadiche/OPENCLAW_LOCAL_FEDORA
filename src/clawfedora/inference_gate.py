"""Inference gate between the OpenClaw Gateway and Ollama (G05-T2b, CA-573-01).

The Gateway's only model provider points here (``127.0.0.1:11435``), not at Ollama.
A generation request is forwarded only while a turn admitted by the T2a hook is in
flight, for that turn's model:

- exactly one in-flight record in ``state/admission`` (written by the admission helper
  before it answers the hook, removed at the attested end of the turn);
- its lock holder (the native helper, or the worker for a ticketed turn) is alive and
  still holds ``state/worker.lock``, as read in ``/proc/locks``;
- the requested model is the record's model.

Without the toolkit, with the toolkit disabled, failing to load, without its hook or
without the hook's permission, no record is ever written: every generation is refused
here, whatever the Gateway does. The same holds while the Gateway starts or restarts,
and for a turn whose end is uncertain (record left, holder gone). This is the
structural guarantee; ``gateway_guard`` stays as an early, readable check.

Metadata reads (``/api/version``, ``/api/tags``, ``/api/ps``, ``/api/show``) pass, so
the Gateway can start and list its models. Everything else is refused. Prompts and
answers are streamed through untouched and never logged; a client that disconnects
closes the upstream connection, which stops the generation in Ollama.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clawfedora import native_admission

LISTEN = ("127.0.0.1", 11435)
UPSTREAM = ("127.0.0.1", 11434)
METADATA = {("GET", "/api/version"), ("GET", "/api/tags"), ("GET", "/api/ps"),
            ("POST", "/api/show"), ("GET", "/"), ("HEAD", "/")}
GENERATION = {"/api/chat", "/api/generate", "/api/embed", "/api/embeddings",
              "/v1/chat/completions", "/v1/completions", "/v1/embeddings"}
MAX_BODY = 64 * 1024 * 1024  # vision turns carry base64 images
UPSTREAM_TIMEOUT_S = 660.0  # beyond the provider's 600 s
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
              "trailers", "transfer-encoding", "upgrade", "content-length", "host"}
REFUSAL = "ClawFedora : génération refusée par la porte d'inférence"


def admitted(runtime: Path, model: object, *,
             locks_file: Path = Path("/proc/locks")) -> str | None:
    """``None`` when a generation for ``model`` belongs to the admitted turn in flight,
    otherwise the reason of the refusal (never a prompt or a secret)."""
    if not isinstance(model, str) or not model:
        return "modèle absent de la requête"
    try:
        records = native_admission.inflight(runtime)
    except (OSError, ValueError):
        return "registre d'admission illisible"
    if not records:
        return "aucun tour admis en cours (hook d'admission absent ou inactif)"
    if len(records) != 1 or records[0][1] is None:
        return "registre d'admission ambigu"
    record = records[0][1]
    holder = record.get("holder_pid")
    if not (isinstance(holder, int) and holder > 0 and native_admission._alive(holder)):
        return "fin de tour incertaine : détenteur du tour disparu"
    try:
        current = native_admission.lock_holder(runtime, locks_file=locks_file)
    except (OSError, ValueError):
        return "verrou worker illisible"
    if current != holder:
        return "fin de tour incertaine : verrou worker non tenu par le tour admis"
    if record.get("modelProviderId") != "ollama" or record.get("modelId") != model:
        return "modèle différent de celui du tour admis"
    return None


def decide(runtime: Path, method: str, path: str, body: bytes, *,
           locks_file: Path = Path("/proc/locks")) -> str | None:
    """``None`` to forward, else the refusal reason."""
    route = path.split("?", 1)[0]
    if (method, route) in METADATA:
        return None
    if method != "POST" or route not in GENERATION:
        return "route non autorisée"
    try:
        payload = json.loads(body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return "corps de requête illisible"
    model = payload.get("model") if isinstance(payload, dict) else None
    return admitted(runtime, model, locks_file=locks_file)


def _log(**fields: Any) -> None:
    sys.stderr.write(json.dumps({"gate": "clawfedora", **fields}, ensure_ascii=False) + "\n")
    sys.stderr.flush()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "clawfedora-gate"
    runtime: Path = Path("/nonexistent")
    upstream: tuple[str, int] = UPSTREAM

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # one structured line per decision instead, without the request line

    def _refuse(self, status: int, reason: str) -> None:
        data = json.dumps({"error": f"{REFUSAL} : {reason}"}, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def _handle(self) -> None:
        length = self.headers.get("Content-Length")
        if self.headers.get("Transfer-Encoding") or (length is not None and (
                not length.isdigit() or int(length) > MAX_BODY)):
            self._refuse(413, "corps de requête refusé")
            return
        body = self.rfile.read(int(length)) if length else b""
        reason = decide(self.runtime, self.command, self.path, body)
        route = self.path.split("?", 1)[0]
        if reason is not None:
            _log(decision="refused", method=self.command, route=route, reason=reason)
            # 400 on a generation route: OpenClaw then shows the reason verbatim ("LLM
            # request rejected: ..."); measured on the candidate, a 403 reads as a sign-in
            # problem and a 409 or 5xx as a transient failure (fallback, retry).
            self._refuse(400 if route in GENERATION else 403, reason)
            return
        if route in GENERATION:
            _log(decision="forwarded", method=self.command, route=route)
        self._forward(body)

    def _forward(self, body: bytes) -> None:
        connection = http.client.HTTPConnection(*self.upstream, timeout=UPSTREAM_TIMEOUT_S)
        try:
            headers = {key: value for key, value in self.headers.items()
                       if key.lower() not in HOP_BY_HOP}
            connection.request(self.command, self.path, body=body or None, headers=headers)
            response = connection.getresponse()
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() not in HOP_BY_HOP:
                    self.send_header(key, value)
            chunked = self.command != "HEAD"
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            while chunked:
                data = response.read1(65536)
                if not data:
                    self.wfile.write(b"0\r\n\r\n")
                    break
                self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # client gone: closing upstream below stops the generation
        except OSError:
            if not self.wfile.closed:
                with contextlib.suppress(OSError):
                    self._refuse(502, "Ollama injoignable")
        finally:
            connection.close()

    do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = _handle


def serve(runtime: Path, listen: tuple[str, int] = LISTEN,
          upstream: tuple[str, int] = UPSTREAM) -> ThreadingHTTPServer:
    if listen[0] != "127.0.0.1" or upstream[0] != "127.0.0.1":
        raise ValueError("porte d'inférence : boucle locale uniquement")
    handler = type("GateHandler", (Handler,), {"runtime": runtime, "upstream": upstream})
    server = ThreadingHTTPServer(listen, handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_absolute():
        print("usage: python -m clawfedora.inference_gate RUNTIME_ROOT", file=sys.stderr)
        return 2
    runtime = Path(args[0])
    os.umask(0o077)
    server = serve(runtime)
    _log(decision="listening", listen=f"{LISTEN[0]}:{LISTEN[1]}", started_at=time.time())
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
