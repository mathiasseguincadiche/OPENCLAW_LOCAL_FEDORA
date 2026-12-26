"""Inference gate between the OpenClaw Gateway and Ollama (G05-T2b, CA-573-01/04/05/09/10).

The Gateway's only model provider points here (``127.0.0.1:11435``), not at Ollama.
A generation request is forwarded only when all of this holds:

- exactly one admitted turn is in flight in ``state/admission`` (record written by the
  T2a helper before it answers the hook, removed at the attested end of the turn);
- its lock holder (the native helper, or the worker for a ticketed turn) is alive and
  still holds ``state/worker.lock``, as read in ``/proc/locks``;
- CA-573-04: the connection belongs to the turn's owner, the process that ran the hook
  (the Gateway, or a ``--local`` CLI), identified by the kernel: the client socket is in
  that process's descriptor table, and its pid and start time are the recorded ones. A
  record left by a previous Gateway (dead owner, or a reused pid) admits nothing;
- the requested model is the turn's model;
- CA-573-05: no earlier upstream generation is active or uncertain;
- CA-573-09: that turn is the one already in flight when the gate accepted the
  connection. It is pinned then, and both checks require that same turn: a request of
  turn A received or decided late never uses the admission of turn B.

Each forwarded generation leaves its own record (``kind: upstream``) in the same
in-flight folder while it runs, so the T2a checks (worker lock, tickets, native turns,
maintenance, gaming profile, recovery) treat a running or uncertain upstream request
like an uncertain turn end. The record is removed when Ollama's response ended. When
the client leaves first, before the response headers or during the stream, or when
the upstream exchange fails, the gate closes the upstream connection, asks Ollama to
unload the model and removes the record only once ``/api/ps`` shows the model unloaded
(Ollama unloads a model only when no request still runs on it) or Ollama stopped.
Otherwise the record stays ``uncertain``: everything waits for the T2a recovery.

Without the toolkit, with the toolkit disabled, failing to load, without its hook or
without the hook's permission, no turn record is ever written: every generation is
refused here, whatever the Gateway does. ``gateway_guard`` stays an early, readable
check and refuses a configuration that routes generations elsewhere (CA-573-06).

Metadata reads (``/api/version``, ``/api/tags``, ``/api/ps``, ``/api/show``) pass, so
the Gateway can start and list its models. Everything else is refused. Prompts and
answers are streamed through untouched and never logged; only the tools offered with a
summary are removed.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
import re
import secrets
import select
import socket
import struct
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, NamedTuple

from clawfedora import native_admission

LISTEN = ("127.0.0.1", 11435)
GATE_URL = f"http://{LISTEN[0]}:{LISTEN[1]}"
UPSTREAM = ("127.0.0.1", 11434)
METADATA = {("GET", "/api/version"), ("GET", "/api/tags"), ("GET", "/api/ps"),
            ("POST", "/api/show"), ("GET", "/"), ("HEAD", "/")}
GENERATION = {"/api/chat", "/api/generate", "/api/embed", "/api/embeddings",
              "/v1/chat/completions", "/v1/completions", "/v1/embeddings"}
COMPACTION_KIND = "compaction"  # G05-T5c: a summary outside any turn, never with tools
TURN_KINDS = ("native", "internal", COMPACTION_KIND)
UPSTREAM_KIND = "upstream"
MAX_BODY = 64 * 1024 * 1024  # vision turns carry base64 images
UPSTREAM_TIMEOUT_S = 660.0  # beyond the provider's 600 s
DRAIN_S = 90.0  # budget to attest that an interrupted generation stopped
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
              "trailers", "transfer-encoding", "upgrade", "content-length", "host"}
REFUSAL = "ClawFedora : génération refusée par la porte d'inférence"
OTHER_TURN = "requête d'un autre tour que le tour admis en cours"
INTERNAL = "erreur interne de la porte"
BUSY = "requête amont précédente encore active ou incertaine"
# OpenClaw's own words, which it adds to the end of the question when a turn is running.
SUMMARY_REQUEST = ("Write the context checkpoint for this session now. "
                   "It replaces the conversation above")
TITLE = "titre automatique de conversation : la place est gardée pour la question"

Peer = tuple[str, int]
Owns = Callable[[int, Peer, Peer], bool]


# ------------------------------------------------------------ connection ownership

def _proc_address(host: str, port: int, *, v6: bool) -> str:
    """An address as ``/proc/net/tcp[6]`` prints it (32-bit words in host order)."""
    raw = socket.inet_pton(socket.AF_INET, host)
    if v6:
        raw = b"\0" * 10 + b"\xff\xff" + raw
    words = struct.unpack(f"={len(raw) // 4}I", raw)
    return "".join(f"{word:08X}" for word in words) + f":{port:04X}"


def socket_inode(client: Peer, server: Peer, *, proc: Path = Path("/proc")) -> int | None:
    """Inode of the client-side TCP socket ``client -> server`` (IPv4 or v4-mapped)."""
    for table, v6 in (("net/tcp", False), ("net/tcp6", True)):
        local = _proc_address(*client, v6=v6)
        remote = _proc_address(*server, v6=v6)
        try:
            lines = (proc / table).read_text(encoding="ascii", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines[1:]:
            fields = line.split()
            if len(fields) > 9 and fields[1] == local and fields[2] == remote:
                with contextlib.suppress(ValueError):
                    inode = int(fields[9])
                    if inode > 0:
                        return inode
    return None


def _holds(pid: int, target: str, proc: Path) -> bool:
    try:
        descriptors = os.listdir(proc / str(pid) / "fd")
    except OSError:
        return False
    for name in descriptors:
        with contextlib.suppress(OSError):
            if os.readlink(proc / str(pid) / "fd" / name) == target:
                return True
    return False


def owns_socket(pid: int, client: Peer, server: Peer, *, proc: Path = Path("/proc")) -> bool:
    """The kernel's answer: ``pid`` holds the client end of ``client -> server``."""
    inode = socket_inode(client, server, proc=proc)
    return inode is not None and _holds(pid, f"socket:[{inode}]", proc)


def socket_pids(client: Peer, server: Peer, *, proc: Path = Path("/proc")) -> set[int]:
    """Every process holding the client end (validation: who reached Ollama)."""
    inode = socket_inode(client, server, proc=proc)
    if inode is None:
        return set()
    target = f"socket:[{inode}]"
    return {int(entry) for entry in os.listdir(proc) if entry.isdigit()
            and _holds(int(entry), target, proc)}


# ------------------------------------------------------------------- decisions

class Turn(NamedTuple):
    """One admission: its record's random name and the digest of its whole content
    (run, session, prompt digest, holder, owner, start time...)."""

    record: str
    digest: str


NO_TURN = Turn("", "")  # no single readable turn in flight: matches none


def _turn(path: Path, record: dict[str, Any]) -> Turn:
    return Turn(path.name, hashlib.sha256(
        json.dumps(record, sort_keys=True).encode()).hexdigest())


def current_turn(runtime: Path) -> Turn:
    """The turn in flight now (CA-573-09), read when a connection is accepted."""
    try:
        turns = [_turn(path, record) for path, record in native_admission.inflight(runtime)
                 if record is not None and record.get("kind") in TURN_KINDS]
    except (OSError, ValueError):
        return NO_TURN
    return turns[0] if len(turns) == 1 else NO_TURN


def admitted(runtime: Path, model: object, peer: Peer | None = None, *,
             server: Peer = LISTEN, locks_file: Path = Path("/proc/locks"),
             owns: Owns = owns_socket, own: Path | None = None,
             turn: Turn | None = None, tools: bool = False) -> str | None:
    """``None`` when a generation for ``model`` from ``peer`` belongs to the admitted
    turn in flight, otherwise the reason of the refusal (never a prompt or a secret).

    ``own``: the upstream record this very request already published (second check,
    CA-573-07); it does not count as a previous request.
    ``turn``: the turn pinned when the connection was accepted (CA-573-09); the server
    always gives it, to both checks."""
    if not isinstance(model, str) or not model:
        return "modèle absent de la requête"
    try:
        records = [item for item in native_admission.inflight(runtime) if item[0] != own]
    except (OSError, ValueError):
        return "registre d'admission illisible"
    if any(record is None for _path, record in records):
        return "registre d'admission ambigu"
    turns = [(path, record) for path, record in records
             if record is not None and record.get("kind") in TURN_KINDS]
    busy = any(record is not None and record.get("kind") == UPSTREAM_KIND
               for _path, record in records)
    if not turns:
        return BUSY if busy else (
            "aucun tour admis en cours (un autre traitement occupe l'atelier : réessayer "
            "après sa fin ; sinon, hook d'admission absent ou inactif)")
    if len(turns) != 1 or len(turns) + busy != len(records):
        return "registre d'admission ambigu"
    path, record = turns[0]
    if turn is not None and _turn(path, record) != turn:
        return OTHER_TURN
    holder = record.get("holder_pid")
    if not (isinstance(holder, int) and holder > 0 and native_admission._alive(holder)):
        return "fin de tour incertaine : détenteur du tour disparu"
    try:
        current = native_admission.lock_holder(runtime, locks_file=locks_file)
    except (OSError, ValueError):
        return "verrou worker illisible"
    if current != holder:
        return "fin de tour incertaine : verrou worker non tenu par le tour admis"
    owner, start = record.get("owner_pid"), record.get("owner_start")
    if not (isinstance(owner, int) and owner > 0 and isinstance(start, int)
            and native_admission._proc_start(owner) == start):
        return "registre orphelin : processus propriétaire du tour disparu ou remplacé"
    if peer is None or not owns(owner, peer, server):
        return "connexion étrangère au tour admis"
    if record.get("modelProviderId") != "ollama" or record.get("modelId") != model:
        return "modèle différent de celui du tour admis"
    if record.get("kind") == COMPACTION_KIND and tools:
        return "une compaction n'utilise aucun outil"
    if busy:
        return BUSY
    return None


def _model(body: bytes) -> tuple[object, bool, str | None]:
    """The model of a request, whether it offers tools, and why it is unreadable."""
    try:
        payload = json.loads(body or b"{}")
    except (ValueError, RecursionError):
        return None, False, "corps de requête illisible"
    if not isinstance(payload, dict):
        return None, False, None
    return payload.get("model"), bool(payload.get("tools")), None


def compacting(runtime: Path, turn: Turn) -> bool:
    """Whether the pinned turn is a compaction: a summary outside any agent turn."""
    try:
        return any(record is not None and record.get("kind") == COMPACTION_KIND
                   and _turn(path, record) == turn
                   for path, record in native_admission.inflight(runtime))
    except (OSError, ValueError):
        return False


def without_tools(body: bytes) -> bytes:
    """The same request with no tool to call.

    Since the update of 26 December 2026, OpenClaw writes its summaries from the original
    request, tools included, and asks for none to be used (``toolChoice: none``), which
    Ollama ignores. Removing them here makes it certain. An unreadable body is left as it
    is: refused later."""
    try:
        payload = json.loads(body or b"{}")
    except (ValueError, RecursionError):
        return body
    if not isinstance(payload, dict) or not payload.keys() & {"tools", "tool_choice"}:
        return body
    return json.dumps({key: value for key, value in payload.items()
                       if key not in {"tools", "tool_choice"}}).encode()


def asks_for_a_summary(body: bytes) -> bool:
    """Whether OpenClaw asks for a summary in the middle of an admitted turn.

    Its request then comes under that turn, not under a compaction. A person typing the
    same sentence only loses the tools of that request: it never opens anything."""
    try:
        payload = json.loads(body or b"{}")
    except (ValueError, RecursionError):
        return False
    messages = payload.get("messages") if isinstance(payload, dict) else None
    last = messages[-1] if isinstance(messages, list) and messages else None
    if not isinstance(last, dict) or last.get("role") != "user":
        return False
    content = last.get("content")
    if isinstance(content, list):
        content = "\n".join(part["text"] for part in content if isinstance(part, dict)
                            and isinstance(part.get("text"), str))
    return isinstance(content, str) and SUMMARY_REQUEST in content


def _user_texts(payload: object) -> list[str]:
    """The user texts of an Ollama or OpenAI-compatible generation request."""
    if not isinstance(payload, dict):
        return []
    texts = [payload["prompt"]] if isinstance(payload.get("prompt"), str) else []
    messages = payload.get("messages")
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            texts.extend(str(part.get("text")) for part in content
                         if isinstance(part, dict) and isinstance(part.get("text"), str))
    return texts


def names_a_conversation(body: bytes) -> bool:
    """Whether OpenClaw only asks for the title of a conversation.

    It asks at the same time as the first question of a conversation opened in the page.
    One generation runs at a time, so whichever came first made the other fail: the title
    could take the place of the question. No setting turns it off. A question never has
    this shape: it is not a lone JSON envelope, without a tool."""
    try:
        payload = json.loads(body or b"{}")
        if not isinstance(payload, dict) or payload.get("tools"):
            return False
        texts = _user_texts(payload)
        envelope = json.loads(texts[0]) if len(texts) == 1 else None
    except (ValueError, RecursionError):
        return False
    return isinstance(envelope, dict) and envelope.keys() == {"conversationLabelSource"}


def _digest(text: str) -> str:
    """The digest the hook records: Node writes a lone surrogate as U+FFFD."""
    return hashlib.sha256(
        re.sub("[\ud800-\udfff]", "\ufffd", text).encode("utf-8")).hexdigest()


def prompt_bound(runtime: Path, body: bytes) -> bool | None:
    """Whether the request carries the admitted turn's own message (its digest, as the
    hook recorded it): measured for every forwarded generation, never logged in clear.
    ``None`` when there is no single turn record to compare with."""
    try:
        turns = [record for _path, record in native_admission.inflight(runtime)
                 if record is not None and record.get("kind") in TURN_KINDS]
        payload = json.loads(body or b"{}")
    except (OSError, ValueError, RecursionError):
        return None
    if len(turns) != 1 or not isinstance(turns[0].get("promptSha256"), str):
        return None
    return turns[0]["promptSha256"] in {_digest(text) for text in _user_texts(payload)}


def decide(runtime: Path, method: str, path: str, body: bytes, peer: Peer | None = None, *,
           server: Peer = LISTEN, locks_file: Path = Path("/proc/locks"),
           owns: Owns = owns_socket, own: Path | None = None,
           turn: Turn | None = None) -> str | None:
    """``None`` to forward, else the refusal reason."""
    route = path.split("?", 1)[0]
    if (method, route) in METADATA:
        return None
    # A non-ASCII target cannot be relayed: refused before any record (CA-573-10).
    if method != "POST" or route not in GENERATION or not path.isascii():
        return "route non autorisée"
    model, tools, problem = _model(body)
    if problem:
        return problem
    if names_a_conversation(body):
        return TITLE
    return admitted(runtime, model, peer, server=server, locks_file=locks_file, owns=owns,
                    own=own, turn=turn, tools=tools)


# ------------------------------------------------------- upstream request records

def _write_record(path: Path, value: dict[str, Any], *, replace: bool) -> None:
    if not replace:
        native_admission._write_private(path, value)
        return
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    native_admission._write_private(temporary, value)
    os.replace(temporary, path)


Upstream = tuple[Path, dict[str, Any], int]  # record, its value, the gate's lease


def open_upstream(runtime: Path, model: str, route: str) -> Upstream:
    """The record of one forwarded generation, published leased (CA-573-08) before
    the decision is checked again and before any byte goes to Ollama (CA-573-07)."""
    folder = native_admission._admission_dir(runtime, create=False)
    path = folder / f"inflight-{secrets.token_hex(16)}.json"
    me = os.getpid()
    value = {"v": 1, "kind": UPSTREAM_KIND, "owner_pid": me,
             "owner_start": native_admission._proc_start(me), "modelId": model,
             "route": route, "state": "active", "started_at": time.time()}
    return path, value, native_admission.lease_write(path, value)


def withdraw_upstream(record: Upstream) -> None:
    """A record whose request was refused at the second check, or failed before the
    relay (CA-573-10): nothing was sent."""
    path, _value, lease = record
    try:
        path.unlink(missing_ok=True)
    finally:
        os.close(lease)


def _request(upstream: Peer, method: str, route: str, payload: dict[str, Any] | None,
             timeout: float) -> Any:
    connection = http.client.HTTPConnection(*upstream, timeout=timeout)
    try:
        body = json.dumps(payload).encode() if payload is not None else None
        connection.request(method, route, body=body,
                           headers={"Content-Type": "application/json"} if body else {})
        response = connection.getresponse()
        raw = response.read(1_048_576)
        if response.status != 200:
            raise OSError(f"Ollama {route}: HTTP {response.status}")
        return json.loads(raw or b"{}")
    finally:
        connection.close()


def attest_stopped(upstream: Peer, model: str, *, budget: float | None = None,
                   pause: float = 0.5, clock: Callable[[], float] = time.monotonic,
                   sleep: Callable[[float], None] = time.sleep) -> str | None:
    """How an interrupted generation for ``model`` is known to have stopped, or ``None``.

    Asks Ollama to unload the model (``keep_alive: 0``, no prompt), then reads
    ``/api/ps``: Ollama unloads a model only once no request still runs on it, so the
    model's absence proves the generation ended. Ollama not listening proves it too.
    """
    budget = DRAIN_S if budget is None else budget
    deadline = clock() + budget
    with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
        _request(upstream, "POST", "/api/generate", {"model": model, "keep_alive": 0},
                 timeout=min(30.0, budget))
    while True:
        try:
            loaded = _request(upstream, "GET", "/api/ps", None, timeout=5.0)
            models = loaded.get("models") if isinstance(loaded, dict) else None
            if isinstance(models, list) and not any(
                    isinstance(item, dict) and model in (item.get("name"), item.get("model"))
                    for item in models):
                return "model_unloaded"
        except ConnectionRefusedError:
            return "ollama_stopped"
        except (OSError, ValueError, http.client.HTTPException):
            pass
        if clock() >= deadline:
            return None
        sleep(pause)


def settle_upstream(path: Path, value: dict[str, Any], lease: int, *, completed: bool,
                    upstream: Peer,
                    attest: Callable[[Peer, str], str | None] = attest_stopped) -> str:
    """Remove the record when the generation is known to be over; else mark it.

    Called once the connection to Ollama is closed: nothing more can be sent. The
    lease is kept while draining (the T2a recovery cannot take the record), and
    released only when the record is gone or marked ``uncertain``: then the gate
    will never act on it again, and only the recovery may settle it.
    """
    try:
        if completed:
            path.unlink(missing_ok=True)
            return "completed"
        draining = native_admission.lease_write(path, {**value, "state": "draining"})
        os.close(lease)
        lease = draining
        proof = attest(upstream, str(value.get("modelId")))
        if proof:
            path.unlink(missing_ok=True)
            return proof
        _write_record(path, {**value, "state": "uncertain"}, replace=True)
        return "uncertain"
    finally:
        os.close(lease)


def reconcile(runtime: Path, upstream: Peer = UPSTREAM, *,
              attest: Callable[[Peer, str], str | None] = attest_stopped) -> list[str]:
    """At start: settle the upstream records of a previous gate process (crashed or
    stopped mid-request) the same way, by attestation only. Turn records are left to
    the T2a recovery."""
    try:
        records = native_admission.inflight(runtime)
    except (OSError, ValueError):
        return []
    outcomes = []
    for path, record in records:
        if record is None or record.get("kind") != UPSTREAM_KIND:
            continue
        lease = native_admission.try_lease(path)
        if lease is None:
            continue  # a live gate still holds it
        outcomes.append(settle_upstream(path, record, lease, completed=False,
                                        upstream=upstream, attest=attest))
    return outcomes


def _log(**fields: Any) -> None:
    sys.stderr.write(json.dumps({"gate": "clawfedora", **fields}, ensure_ascii=False) + "\n")
    sys.stderr.flush()


# ---------------------------------------------------------------------- server

def _connection(upstream: Peer) -> http.client.HTTPConnection:
    return http.client.HTTPConnection(*upstream, timeout=UPSTREAM_TIMEOUT_S)


class GateServer(ThreadingHTTPServer):
    daemon_threads = True
    runtime: Path
    upstream: Peer
    admission: threading.Lock
    turns: dict[Any, Turn]  # client address -> turn in flight at the accept

    def process_request(self, request: Any, client_address: Any) -> None:
        """CA-573-09: pin the turn in the accept loop, before the request is read. The
        gate serves one request per connection, so the pin is the request's own."""
        self.turns[client_address] = current_turn(self.runtime)
        super().process_request(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "clawfedora-gate"
    server: GateServer
    started = False  # an answer has begun

    def setup(self) -> None:
        super().setup()
        self.turn = self.server.turns.pop(self.client_address, NO_TURN)

    def send_response(self, code: int, message: str | None = None) -> None:
        self.started = True
        super().send_response(code, message)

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
        self.close_connection = True  # one request per connection (CA-573-09)
        try:
            self._serve()
        except (BrokenPipeError, ConnectionResetError):
            return  # client gone
        except Exception as exc:  # noqa: BLE001 - refused; never the message (it may quote)
            with contextlib.suppress(OSError, ValueError, RuntimeError):
                _log(decision="error", method=self.command, error=type(exc).__name__)
            if not self.started:
                with contextlib.suppress(OSError):
                    self._refuse(400, INTERNAL)

    def _decide(self, body: bytes, own: Path | None = None) -> str | None:
        listen = self.server.server_address
        return decide(self.server.runtime, self.command, self.path, body,
                      (str(self.client_address[0]), int(self.client_address[1])),
                      server=(str(listen[0]), int(listen[1])), own=own, turn=self.turn)

    def _open(self, body: bytes, route: str) -> tuple[str | None, Upstream | None]:
        """The decision and, for a generation, its published record."""
        # One decision at a time: two requests cannot both see "no upstream running".
        with self.server.admission:
            reason = self._decide(body)
            if reason is not None or route not in GENERATION:
                return reason, None
            try:
                record = open_upstream(self.server.runtime, str(_model(body)[0]), route)
            except (OSError, ValueError):
                return "registre d'admission non inscriptible", None
            # CA-573-07: decided again once the record is visible. A turn that ended
            # meanwhile, a worker or a maintenance that took worker.lock meanwhile, is
            # seen now: every lock taker checks the records after its flock, so either
            # it saw this record and stopped, or it holds the lock and this check
            # fails. CA-573-09: another turn admitted meanwhile is not the pinned one.
            # Nothing has been sent to Ollama yet.
            try:
                reason = self._decide(body, own=record[0])
            except BaseException:
                withdraw_upstream(record)
                raise
            if reason is not None:
                withdraw_upstream(record)
                return reason, None
            return None, record

    def _serve(self) -> None:
        length = self.headers.get("Content-Length")
        if self.headers.get("Transfer-Encoding") or (length is not None and (
                not length.isdigit() or int(length) > MAX_BODY)):
            self._refuse(413, "corps de requête refusé")
            return
        body = self.rfile.read(int(length)) if length else b""
        route = self.path.split("?", 1)[0]
        if route in GENERATION and (compacting(self.server.runtime, self.turn)
                                    or asks_for_a_summary(body)):
            body = without_tools(body)
        reason, record = self._open(body, route)
        if reason is not None:
            _log(decision="refused", method=self.command, route=route, reason=reason)
            # 400 on a generation route: OpenClaw then shows the reason verbatim ("LLM
            # request rejected: ..."); measured on the candidate, a 403 reads as a sign-in
            # problem and a 409 or 5xx as a transient failure (fallback, retry).
            self._refuse(400 if route in GENERATION else 403, reason)
            return
        # CA-573-10: until the relay owns the record, any failure withdraws it.
        try:
            connection = _connection(self.server.upstream)
            done, gone = threading.Event(), threading.Event()
            if record is not None:
                _log(decision="forwarded", method=self.command, route=route,
                     record=record[0].name, bound=prompt_bound(self.server.runtime, body))
        except BaseException:
            if record is not None:
                withdraw_upstream(record)
            raise
        self._forward(body, record, connection, done, gone)

    def _watch(self, upstream: http.client.HTTPConnection, done: threading.Event,
               gone: threading.Event) -> None:
        """Notice a client that leaves, even before Ollama answered, and close upstream
        at once: Ollama cancels a request whose connection closes."""
        poller = select.poll()
        flags = select.POLLIN | select.POLLHUP | select.POLLERR | getattr(select, "POLLRDHUP", 0)
        poller.register(self.connection, flags)
        while not done.is_set():
            if not poller.poll(100):
                continue
            try:
                data = self.connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT)
            except BlockingIOError:
                continue
            except OSError:
                data = b""
            if data:
                time.sleep(0.1)  # bytes from the client (ignored): keep watching
                continue
            gone.set()
            if upstream.sock is not None:
                with contextlib.suppress(OSError):
                    upstream.sock.shutdown(socket.SHUT_RDWR)
            return

    def _forward(self, body: bytes, record: Upstream | None,
                 connection: http.client.HTTPConnection, done: threading.Event,
                 gone: threading.Event) -> None:
        completed, answered = False, False
        try:
            connection.connect()
            if record is not None:
                threading.Thread(target=self._watch, args=(connection, done, gone),
                                 daemon=True).start()
            headers = {key: value for key, value in self.headers.items()
                       if key.lower() not in HOP_BY_HOP}
            connection.request(self.command, self.path, body=body or None, headers=headers)
            response = connection.getresponse()
            if gone.is_set():
                raise ConnectionResetError("client parti avant la réponse")
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() not in HOP_BY_HOP:
                    self.send_header(key, value)
            chunked = self.command != "HEAD"
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            answered = True
            self.close_connection = True
            while chunked:
                data = response.read1(65536)
                if not data:
                    completed = not gone.is_set()  # Ollama's response ended
                    self.wfile.write(b"0\r\n\r\n")
                    break
                self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                self.wfile.flush()
            completed = completed or not chunked
        except (BrokenPipeError, ConnectionResetError):
            pass  # client gone: upstream is closed below, then the end is attested
        except (OSError, http.client.HTTPException):
            if not answered and not gone.is_set():
                with contextlib.suppress(OSError):
                    self._refuse(502, "Ollama injoignable ou réponse interrompue")
        finally:
            done.set()
            connection.close()
            if record is not None:
                outcome = settle_upstream(*record, completed=completed,
                                          upstream=self.server.upstream)
                _log(decision="upstream_end", record=record[0].name, outcome=outcome,
                     client_gone=gone.is_set(), answered=answered)

    do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = _handle


def serve(runtime: Path, listen: Peer = LISTEN, upstream: Peer = UPSTREAM) -> GateServer:
    if listen[0] != "127.0.0.1" or upstream[0] != "127.0.0.1":
        raise ValueError("porte d'inférence : boucle locale uniquement")
    for outcome in reconcile(runtime, upstream):
        _log(decision="upstream_end", outcome=outcome, reconciled=True)
    server = GateServer(listen, Handler)
    server.runtime, server.upstream, server.admission = runtime, upstream, threading.Lock()
    server.turns = {}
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
