"""Common admission of every OpenClaw agent turn (G05-T2a, R01/R15/R16).

The toolkit plugin calls this helper from the Gateway's ``before_agent_run`` hook,
outside model text, for every turn: Atelier, Control UI, ``chat.send``,
``sessions.send``, CLI or the OpenAI-compatible HTTP route.

Two outcomes admit a turn:

* ``internal``: a ClawFedora worker that already holds ``state/worker.lock`` issued
  a private, single-use ticket bound to the agent, the exact session key, the exact
  session id (CLI turns), the prompt digest, a short validity and the lock holder.
  The ticket is consumed, the worker keeps its lock.
* ``native``: no ticket matches, so the helper takes the shared worker lock itself,
  without waiting, and rechecks what the worker checks (pinned Ollama and OpenClaw
  versions, adopted model digests, the seven-role roster and its read-only tools,
  the role's local model, no gaming mode). It holds the lock until the plugin sends
  the attested end of that run (``agent_end``).

Every admitted run leaves an in-flight record (``state/admission/inflight-*.json``)
with its full context, removed only by the attested end of that exact run. A
record that outlives its run's attestation (helper killed, CLI expired, SSE client
gone, Gateway stopped, no ``agent_end``) is an uncertain end: the worker lock, every
ticket, every native turn, maintenance and the gaming profile are refused until an
operator recovers (``python -m clawfedora.native_admission recover``) once the
owning Gateway has stopped and Ollama attests that no model is loaded (so no
generation can still run). Nothing is replayed.

A summary of the conversation outside any turn (``/compact``, or OpenClaw's own
compaction before or after a turn, G05-T5c) is admitted by ``op: compact``: same lock,
same checks, no tool (the inference gate refuses them). OpenClaw reports the end of a
compaction only when it succeeds, so this admission also closes by itself once no
generation has run for ``COMPACTION_IDLE_S``. Closing it too early is safe: the gate
refuses the next request, OpenClaw drops the summary and the history stays as it was.
A generation still running keeps its own upstream record. A killed helper leaves its
record behind; whoever takes the lock next discards it (:func:`discard_compactions`).

Anything else, including an error, a timeout or a malformed request, refuses the
turn before any model call.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import select
import shutil
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from clawfedora.core_config import AGENT_IDS, root_contract
from clawfedora.openclaw_reply import IncompleteGeneration

TICKET_TTL_S = 120
MAX_TICKETS = 64
MAX_REQUEST_BYTES = 8192
MAX_TICKET_BYTES = 4096
BOM = "\ufeff"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_SESSION_KEY = re.compile(r"^[A-Za-z0-9:._@+-]{1,300}$")
_TICKET_NAME = re.compile(r"^[0-9a-f]{32}\.json$")
_RECORD_NAME = re.compile(r"^inflight-[0-9a-f]{32}\.json$")
# Everything a retry or an end must repeat exactly: agent, session, run, model,
# prompt and the surface the Gateway attributed the run to.
CONTEXT_KEYS = (
    "agentId", "sessionKey", "sessionId", "runId", "modelProviderId", "modelId",
    "promptSha256", "surface",
)
# Hook context fields set by the Gateway, never by the client's message, that tell
# the surfaces apart (observed on the candidate, docs/validation/G05_T2A_*.md):
#   CLI ``openclaw agent``  : none of them, trigger "user";
#   OpenAI-compatible HTTP  : channel, messageProvider, channelId, chatId "webchat",
#                             no senderId, trigger "user";
#   chat.send / Control UI  : channelId and chatId carry the session key (and a
#                             senderId when the client is identified).
# Anything else is "other" and can only be a native turn.
ORIGIN_KEYS = ("channel", "messageProvider", "channelId", "chatId", "senderId", "trigger")
SURFACES = ("cli", "http")
# Longer than OpenClaw's agent_end hook budget (30 s) plus a helper start.
SETTLE_S = 40.0
WITHDRAW_S = 5.0
# G05-T5c: between two requests of one compaction only a few milliseconds pass.
COMPACTION_IDLE_S = 10.0
COMPACTION_MAX_S = 1800.0  # OpenClaw's own ceiling: ten times its 180 s without progress
UNCERTAIN_MESSAGE = (
    "fin de tour OpenClaw incertaine : génération, maintenance et mode jeux refusés "
    "jusqu'à la récupération (arrêter le Gateway, attendre qu'Ollama n'ait plus de "
    "modèle chargé, puis python -m clawfedora.native_admission recover)"
)


class UncertainEnd(IncompleteGeneration):
    """The admitted run's end was not attested: its effects are unknown."""

    def __init__(self, message: str) -> None:
        super().__init__("unproven", message)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def prompt_digests(prompt: str) -> list[str]:
    """Digests a Gateway may see for this prompt: the CLI strips one leading BOM."""
    values = [prompt, prompt[1:] if prompt.startswith(BOM) else prompt]
    try:
        return sorted({hashlib.sha256(value.encode("utf-8")).hexdigest() for value in values})
    except UnicodeEncodeError as exc:
        raise ValueError("admission: message non UTF-8") from exc


def _lock_path(runtime: Path) -> Path:
    return runtime / "state/worker.lock"


def _admission_dir(runtime: Path, *, create: bool) -> Path:
    state = runtime / "state"
    folder = state / "admission"
    if any(path.is_symlink() for path in (runtime, state, folder)):
        raise ValueError("admission: dossier lié refusé")
    if create:
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        with contextlib.suppress(FileExistsError):
            folder.mkdir(mode=0o700)
    info = os.stat(folder, follow_symlinks=False)
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("admission: dossier non privé (0700 requis)")
    return folder


def _lock_identity(runtime: Path) -> tuple[int, int]:
    path = _lock_path(runtime)
    if any(item.is_symlink() for item in (runtime, path.parent, path)):
        raise ValueError("verrou worker lié")
    info = os.stat(path, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("verrou worker non régulier")
    return info.st_dev, info.st_ino


def lock_holder(runtime: Path, *, locks_file: Path = Path("/proc/locks")) -> int | None:
    """PID that holds the exclusive flock on ``state/worker.lock``, from the kernel."""
    try:
        dev, ino = _lock_identity(runtime)
    except FileNotFoundError:
        return None
    major, minor = os.major(dev), os.minor(dev)
    holders: set[int] = set()
    for line in locks_file.read_text(encoding="ascii", errors="replace").splitlines():
        fields = line.split()
        # "1: FLOCK  ADVISORY  WRITE 1234 00:2b:5678 0 EOF"; blocked waiters carry "->".
        if len(fields) < 6 or fields[1] == "->":
            continue
        if fields[1] != "FLOCK" or fields[3] != "WRITE":
            continue
        parts = fields[5].split(":")
        if len(parts) != 3:
            continue
        try:
            if (int(parts[0], 16), int(parts[1], 16), int(parts[2])) == (major, minor, ino):
                holders.add(int(fields[4]))
        except ValueError:
            continue
    if len(holders) != 1:
        return None
    pid = holders.pop()
    return pid if pid > 0 else None


def _parent(pid: int) -> int | None:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # The command name may contain spaces or parentheses: parse after the last ')'.
    fields = text[text.rfind(")") + 2:].split()
    try:
        return int(fields[1])
    except (IndexError, ValueError):
        return None


def _ancestors(pid: int) -> Iterator[int]:
    seen: set[int] = set()
    current: int | None = pid
    while current and current not in seen and len(seen) < 64:
        seen.add(current)
        yield current
        current = _parent(current)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _proc_start(pid: int) -> int | None:
    """Start time of ``pid`` (clock ticks since boot): tells a reused pid apart."""
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return int(text[text.rfind(")") + 2:].split()[19])
    except (OSError, IndexError, ValueError):
        return None


def _write_private(path: Path, value: dict[str, Any]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as writer:
        json.dump(value, writer)


def _read_private(path: Path) -> dict[str, Any] | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as reader:
        info = os.fstat(reader.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_size > MAX_TICKET_BYTES
        ):
            return None
        try:
            value = json.loads(reader.read(MAX_TICKET_BYTES + 1))
        except (ValueError, UnicodeDecodeError):
            return None
    return value if isinstance(value, dict) and value.get("v") == 1 else None


def lease_write(path: Path, value: dict[str, Any]) -> int:
    """Publish ``value`` at ``path`` already leased: an exclusive ``flock`` held on the
    file before it becomes visible, returned as an open descriptor (G05-T2b, CA-573-08).

    The inference gate holds this lease on its upstream record as long as it may still
    send or wait for a request (active, draining). The kernel drops it with the gate's
    process, never earlier: no pid or clock to trust.
    """
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        data = json.dumps(value).encode("utf-8")
        while data:
            data = data[os.write(fd, data):]
        os.replace(temporary, path)
    except BaseException:
        os.close(fd)
        temporary.unlink(missing_ok=True)
        raise
    return fd


def try_lease(path: Path) -> int | None:
    """The lease of the file now at ``path``, if nobody holds it; else ``None``.

    ``None`` also when ``path`` changed while locking (a holder replaced it): the
    caller must treat the record as still held.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        held, now = os.fstat(fd), os.stat(path, follow_symlinks=False)
        if (held.st_dev, held.st_ino) == (now.st_dev, now.st_ino):
            return fd
    except OSError:
        pass
    os.close(fd)
    return None


def inflight(runtime: Path) -> list[tuple[Path, dict[str, Any] | None]]:
    """Admitted runs whose end is not attested yet (an unreadable record counts)."""
    try:
        folder = _admission_dir(runtime, create=False)
    except FileNotFoundError:
        return []
    return [
        (folder / name, _read_private(folder / name))
        for name in sorted(os.listdir(folder)) if _RECORD_NAME.fullmatch(name)
    ]


def unsettled(runtime: Path) -> list[tuple[Path, dict[str, Any] | None]]:
    """The records in flight, without those of a compaction whose helper is gone.

    That helper holds ``worker.lock`` as long as its record exists: once the lock is free,
    the record is only a leftover of a killed helper (G05-T5c).
    """
    records = inflight(runtime)
    if lock_holder(runtime) is not None:
        return records
    return [item for item in records if (item[1] or {}).get("kind") != "compaction"]


def discard_compactions(runtime: Path) -> None:
    """Remove the leftovers above. For the holder of ``worker.lock`` only.

    Unlike a turn, a compaction calls no tool, and OpenClaw drops a summary that was cut:
    nothing is uncertain. A generation still running in Ollama has its own upstream record,
    left in place.
    """
    for path, record in inflight(runtime):
        if record is not None and record.get("kind") == "compaction":
            path.unlink(missing_ok=True)


def assert_settled(runtime: Path) -> None:
    """Refuse any new generation, maintenance or gaming while an end is uncertain.

    Called with ``worker.lock`` held."""
    discard_compactions(runtime)
    if inflight(runtime):
        raise ValueError(UNCERTAIN_MESSAGE)


def classify_surface(origin: dict[str, Any]) -> str:
    """``cli``, ``http`` or ``other``; only the first two can ever match a ticket."""
    if origin.get("trigger") != "user" or origin.get("senderId") is not None:
        return "other"
    channels = [origin.get(key) for key in ("channel", "messageProvider", "channelId", "chatId")]
    if all(item is None for item in channels):
        return "cli"
    if all(item == "webchat" for item in channels):
        return "http"
    return "other"


def _record_path(folder: Path, ident: str) -> Path:
    return folder / f"inflight-{ident}.json"


def _record(kind: str, request: dict[str, Any], holder: object) -> dict[str, Any]:
    # The owner is the process that started this helper: the Gateway (or a --local
    # CLI). While it lives, a run without an attested end may still be running.
    owner = os.getppid()
    return {
        "v": 1, "kind": kind, **{key: request[key] for key in CONTEXT_KEYS},
        "holder_pid": holder, "owner_pid": owner, "owner_start": _proc_start(owner),
        "started_at": time.time(),
    }


def _same_context(record: dict[str, Any] | None, request: dict[str, Any]) -> bool:
    return record is not None and all(record.get(key) == request[key] for key in CONTEXT_KEYS)


def _settle(folder: Path, ticket: Path) -> bool:
    """True once the run admitted by ``ticket`` (if any) has an attested end."""
    record = _record_path(folder, ticket.name[: -len(".json")])
    # A withdrawn ticket was never admitted; a helper racing on it removes its record.
    deadline = time.monotonic() + (WITHDRAW_S if _consume(ticket) else SETTLE_S)
    while record.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    return not record.exists()


@contextmanager
def issue_ticket(
    runtime: Path, agent: str, *, surface: str, session_key: str, session_id: str | None,
    prompt: str, locks_file: Path = Path("/proc/locks"),
) -> Iterator[Path]:
    """Ticket for one internal turn, issued only by the current worker-lock holder.

    The holder is this process or one of its ancestors (a maintenance script passes
    its lock to its children). On exit an unconsumed ticket is withdrawn, so it
    cannot be replayed later; a consumed one waits for the attested end of its run.
    Without that attestation the run's in-flight record stays (uncertain end) and,
    unless an error is already propagating, :class:`UncertainEnd` is raised.
    """
    if agent not in AGENT_IDS:
        raise ValueError("admission: rôle non autorisé")
    if not _SESSION_KEY.fullmatch(session_key) or (
        session_id is not None and not _SESSION_KEY.fullmatch(session_id)
    ):
        raise ValueError("admission: session invalide")
    # A CLI ticket binds the key and id the worker passed; an HTTP ticket the
    # OpenAI user key (the Gateway draws that route's session id).
    prefix = {"cli": f"agent:{agent}:explicit:", "http": f"agent:{agent}:openai-user:"}
    if surface not in prefix or not session_key.startswith(prefix[surface]) or (
        (session_id is None) != (surface == "http")
    ):
        raise ValueError("admission: surface du ticket invalide")
    holder = lock_holder(runtime, locks_file=locks_file)
    if holder is None or holder not in set(_ancestors(os.getpid())):
        raise ValueError("admission: verrou worker non détenu par l'émetteur du tour")
    assert_settled(runtime)
    dev, ino = _lock_identity(runtime)
    ticket = {
        "v": 1,
        "agent": agent,
        "surface": surface,
        "session_key": session_key,
        "session_id": session_id,
        "prompt_sha256": prompt_digests(prompt),
        "holder_pid": holder,
        "lock": [dev, ino],
        "expires_at": time.time() + TICKET_TTL_S,
    }
    folder = _admission_dir(runtime, create=True)
    path = folder / f"{secrets.token_hex(16)}.json"
    _write_private(path, ticket)
    try:
        yield path
    except BaseException:
        _settle(folder, path)
        raise
    if not _settle(folder, path):
        raise UncertainEnd(
            "tour OpenClaw sans fin attestée (agent_end absent) : exécution incertaine, "
            "récupération requise"
        )


def _consume(path: Path) -> bool:
    """Single use: only the caller whose unlink succeeds may use the ticket."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def _matches(ticket: dict[str, Any], request: dict[str, Any]) -> bool:
    """Exact binding: surface, agent, session key, session id (when bound), prompt.

    The surface comes from Gateway-set hook fields: a ``chat.send``, ``sessions.send``
    or Control UI turn is ``other`` and never matches, even with a ticket's key. A
    CLI worker ticket binds both the key and the id the worker passed; an HTTP
    ticket binds the key only, because the Gateway draws that route's session id.
    """
    if request["surface"] not in SURFACES or ticket.get("surface") != request["surface"]:
        return False
    if ticket.get("agent") != request["agentId"]:
        return False
    if request["promptSha256"] not in (ticket.get("prompt_sha256") or []):
        return False
    if ticket.get("session_key") != request["sessionKey"]:
        return False
    bound = ticket.get("session_id")
    return bound is None or bound == request["sessionId"]


def _valid(runtime: Path, ticket: dict[str, Any], locks_file: Path) -> bool:
    try:
        expires = float(ticket["expires_at"])
        holder = int(ticket["holder_pid"])
        dev, ino = (int(item) for item in ticket["lock"])
    except (KeyError, TypeError, ValueError):
        return False
    if not time.time() < expires:
        return False
    try:
        if _lock_identity(runtime) != (dev, ino):
            return False
    except OSError:
        return False
    return _alive(holder) and lock_holder(runtime, locks_file=locks_file) == holder


def _admit_internal(
    runtime: Path, request: dict[str, Any], locks_file: Path,
) -> str | None:
    """``internal`` for a valid matching ticket, ``refused`` for an invalid one.

    The in-flight record is written before the ticket is consumed, so the issuer
    never sees a consumed ticket without the record its settlement waits for.
    """
    try:
        folder = _admission_dir(runtime, create=False)
    except FileNotFoundError:
        return None
    names = sorted(name for name in os.listdir(folder) if _TICKET_NAME.fullmatch(name))
    if len(names) > MAX_TICKETS:
        raise ValueError("admission: trop de tickets en attente")
    now = time.time()
    for name in names:
        path = folder / name
        ticket = _read_private(path)
        if ticket is None:
            continue
        try:
            expired = not now < float(ticket.get("expires_at", 0))
        except (TypeError, ValueError):
            expired = True
        if not _matches(ticket, request):
            if expired:
                _consume(path)  # garbage left by a killed issuer; never reused
            continue
        record = _record_path(folder, name[: -len(".json")])
        try:
            _write_private(record, _record("internal", request, ticket.get("holder_pid")))
        except FileExistsError:
            continue
        if not _consume(path):  # withdrawn by its issuer, or taken by another turn
            record.unlink(missing_ok=True)
            continue
        others = [item for item, _ in inflight(runtime) if item != record]
        if others or not _valid(runtime, ticket, locks_file):
            record.unlink(missing_ok=True)
            return "refused"
        return "internal"
    return None


def parse_request(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError("admission: requête trop volumineuse")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("admission: requête invalide")
    op = value.get("op", "admit")
    if op not in ("admit", "renew", "end", "compact"):
        raise ValueError("admission: opération inconnue")
    request: dict[str, Any] = {"op": op}
    for key in ("agentId", "sessionKey", "sessionId", "runId", "modelProviderId", "modelId"):
        item = value.get(key)
        request[key] = item if isinstance(item, str) and 0 < len(item) <= 300 else None
    origin: dict[str, Any] = {}
    for key in ORIGIN_KEYS:
        item = value.get(key)
        if item is not None and not (isinstance(item, str) and len(item) <= 300):
            raise ValueError("admission: origine du tour invalide")
        origin[key] = item
    request["surface"] = classify_surface(origin)
    if op == "compact":
        # The summary has no message or run of its own: only its session is known.
        if request["agentId"] not in AGENT_IDS or request["sessionKey"] is None:
            raise ValueError("admission: rôle ou session de la compaction non identifié")
        return {**request, "runId": None, "promptSha256": None}
    sha = value.get("promptSha256")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError("admission: empreinte du message absente")
    request["promptSha256"] = sha
    if request["agentId"] not in AGENT_IDS:
        raise ValueError("admission: rôle non autorisé")
    if request["sessionKey"] is None or request["runId"] is None:
        raise ValueError("admission: session ou exécution non identifiée")
    return request


def role_runtime_id(repo: Path, agent: str) -> str:
    from clawfedora.core_config import role_model

    catalog = root_contract(repo, "model_catalog.yaml")["models"]
    return str(catalog[role_model(repo, agent)]["runtime_id"])


def check_model(repo: Path, request: dict[str, Any]) -> None:
    """The turn runs on its role's pinned local model, never another provider."""
    expected = role_runtime_id(repo, request["agentId"])
    if request["modelProviderId"] != "ollama" or request["modelId"] != expected:
        raise ValueError("admission: modèle hors routage local du rôle")


def verify_roster(
    runtime: Path, repo: Path, entries: dict[str, dict[str, Any]],
) -> None:
    """Seven exact roles, read-only tool policy, private workspace, pinned model."""
    if set(entries) != set(AGENT_IDS):
        raise ValueError("configuration agents: sept rôles quotidiens exacts requis")
    from clawfedora.core_config import role_model

    model_catalog = root_contract(repo, "model_catalog.yaml")["models"]
    expected_denied = {"exec", "process", "write", "edit", "apply_patch"}
    for agent_id, entry in entries.items():
        denied = set(entry.get("tools", {}).get("deny", []))
        if not expected_denied.issubset(denied):
            raise ValueError(f"profil quotidien en lecture divergent: {agent_id}")
        if (
            Path(entry.get("workspace", "")).resolve()
            != (runtime / "workspaces" / agent_id).resolve()
        ):
            raise ValueError(f"workspace divergent: {agent_id}")
        expected_model = "ollama/" + str(
            model_catalog[role_model(repo, agent_id)]["runtime_id"]
        )
        if entry.get("model") != {"primary": expected_model, "fallbacks": []}:
            raise ValueError(f"routage quotidien divergent: {agent_id}")


def _openclaw_version(runtime: Path) -> str:
    """Version of the pinned OpenClaw package the Gateway was started from."""
    from clawfedora.core_config import openclaw_environment
    from clawfedora.version_lock import extract_openclaw_version

    env = openclaw_environment(runtime)
    binary = shutil.which("openclaw", path=env.get("PATH"))
    if not binary:
        raise ValueError("OpenClaw introuvable")
    package = Path(binary).resolve().parent / "package.json"
    data = json.loads(package.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("name") != "openclaw":
        raise ValueError("paquet OpenClaw non identifiable")
    return extract_openclaw_version(str(data.get("version", "")))


def native_checks(runtime: Path, repo: Path) -> None:
    """The worker preflight, without starting a CLI process (inside the lock)."""
    from clawfedora import ollama_api
    from clawfedora.lifecycle import model_plan
    from clawfedora.model_identity import verify_model_lock
    from clawfedora.native_stream import _private_config
    from clawfedora.openclaw_reply import agent_entries

    pins = root_contract(repo, "runtime_versions.yaml")
    version = ollama_api.request_json(ollama_api.ENDPOINT + "/api/version", timeout=3.0)
    if version.get("version") != pins["ollama"]["version"]:
        raise ValueError("Ollama divergent du contrat: migration requise avant le travail")
    if _openclaw_version(runtime) != pins["openclaw"]["version"]:
        raise ValueError("OpenClaw divergent du contrat: migration requise avant le travail")
    tags = ollama_api.request_json(ollama_api.ENDPOINT + "/api/tags", timeout=3.0)
    verify_model_lock(runtime, ollama_api.model_inventory(tags, model_plan(repo)))
    verify_roster(runtime, repo, agent_entries(_private_config(runtime)))


def check_routing(runtime: Path) -> None:
    """CA-573-06, at every turn: the Gateway's configuration, as it stands now (a
    ``config.patch`` rewrites it while the Gateway runs), routes generations only
    through the inference gate."""
    from clawfedora.gateway_guard import routing_problems
    from clawfedora.native_stream import _private_config

    problems = routing_problems(_private_config(runtime))
    if problems:
        raise ValueError("admission: routage des générations hors de la porte d'inférence ("
                         + "; ".join(problems)[:200] + ")")


def decide(
    runtime: Path, repo: Path, request: dict[str, Any], *,
    locks_file: Path = Path("/proc/locks"),
) -> str:
    """``internal`` or ``refused`` for a ticketed turn; ``native`` means: lock needed."""
    check_model(repo, request)
    found = _admit_internal(runtime, request, locks_file)
    if found == "refused":
        raise ValueError(
            "admission: ticket expiré, verrou perdu ou fin de tour précédente incertaine"
        )
    return found or "native"


def renew(
    runtime: Path, repo: Path, request: dict[str, Any], *,
    locks_file: Path = Path("/proc/locks"),
) -> None:
    """A retry attempt keeps its admission only with the same full context and lock.

    The admitted run's record must match agent, session key and id, run, provider,
    model and prompt exactly, be the only run in flight, and its lock holder (the
    worker, or the native helper) must still hold ``state/worker.lock``.
    """
    check_model(repo, request)
    records = inflight(runtime)
    for _path, record in records:
        if not _same_context(record, request):
            continue
        assert record is not None
        holder = record.get("holder_pid")
        if (
            len(records) == 1
            and isinstance(holder, int) and holder > 0 and _alive(holder)
            and lock_holder(runtime, locks_file=locks_file) == holder
        ):
            return
        raise ValueError("admission: exclusivité du tour perdue, relance refusée")
    raise ValueError("admission: relance hors du contexte admis, refusée")


def end_run(
    runtime: Path, request: dict[str, Any], *, locks_file: Path = Path("/proc/locks"),
) -> bool:
    """Remove the record of the run whose end ``agent_end`` attested (same context).

    A native record whose helper still holds the lock ends through that helper.
    """
    for path, record in inflight(runtime):
        if not _same_context(record, request):
            continue
        assert record is not None
        holder = record.get("holder_pid")
        if record.get("kind") == "native" and lock_holder(runtime, locks_file=locks_file) == holder:
            return False
        path.unlink(missing_ok=True)
        return True
    return False


OLLAMA_BUSY_MESSAGE = (
    "récupération refusée : Ollama a encore un modèle chargé, une génération du tour "
    "incertain peut se poursuivre ; attendre son déchargement (keep_alive) ou "
    "redémarrer Ollama, puis relancer la récupération"
)


def ollama_idle() -> dict[str, Any]:
    """Attest that no inference runs in Ollama: no model loaded, or Ollama stopped.

    Read only (``GET /api/ps`` on the pinned loopback endpoint). Every generation
    runs in a loaded model, so an empty list (or no listening Ollama at all) proves
    none goes on. Anything else, an error or a timeout included, attests nothing.
    """
    from clawfedora import ollama_api

    try:
        loaded = ollama_api.request_json(ollama_api.ENDPOINT + "/api/ps", timeout=3.0)
    except ConnectionRefusedError:
        return {"ollama": "stopped", "checked_at": time.time()}
    except (OSError, ValueError) as exc:
        raise ValueError(
            "récupération refusée : état d'Ollama non vérifiable ; redémarrer Ollama, "
            "puis relancer la récupération"
        ) from exc
    models = loaded.get("models")
    if not isinstance(models, list):
        raise ValueError("récupération refusée : réponse Ollama /api/ps invalide")
    if models:
        raise ValueError(OLLAMA_BUSY_MESSAGE)
    return {"ollama": "idle", "checked_at": time.time()}


def recover(runtime: Path) -> list[dict[str, Any]]:
    """Archive uncertain runs once nothing can still execute them. Nothing is replayed.

    Refused while a recorded owner (pid and start time) still runs: a run without
    an attested end may still be acting there. An upstream record of the inference
    gate is refused while the gate holds its lease (it may still send or wait for the
    request); once released (stop attested uncertain, or gate gone) it is taken here
    until removed. Refused too while Ollama may still
    generate for it (:func:`ollama_idle`). Taken under the worker lock, so no other
    ClawFedora generation can load a model meanwhile.
    """
    from clawfedora.project_worker import worker_lock

    with worker_lock(runtime, allow_gaming=True, allow_uncertain=True), \
            contextlib.ExitStack() as leases:
        discard_compactions(runtime)
        records = inflight(runtime)
        gone: list[Path] = []
        # Turn owners first (the clearer refusal while a Gateway still runs), leases next.
        order = sorted(range(len(records)),
                       key=lambda i: (records[i][1] or {}).get("kind") == "upstream")
        for index in order:
            path, record = records[index]
            # An upstream request of the inference gate (G05-T2b, CA-573-05/08): while
            # the gate may still send it or wait for it (active, draining), it holds the
            # record's lease, and Ollama's /api/ps cannot prove anything yet. Taken here
            # and kept until the record is gone, so the gate cannot act on it meanwhile.
            if record is not None and record.get("kind") == "upstream":
                fd = try_lease(path)
                if fd is None and not path.exists():
                    gone.append(path)  # settled by the gate meanwhile: nothing to do
                    continue
                if fd is None:
                    raise ValueError(
                        "récupération refusée : la porte d'inférence tient encore une "
                        "requête amont (active ou en cours d'arrêt) ; attendre son arrêt "
                        "attesté ou arrêter la porte"
                    )
                leases.callback(os.close, fd)
                records[index] = (path, _read_private(path))
                continue
            owner = record.get("owner_pid") if record else None
            if isinstance(owner, int) and owner > 0 and _alive(owner) and (
                record is not None
                and (record.get("owner_start") is None
                     or _proc_start(owner) == record.get("owner_start"))
            ):
                raise ValueError(
                    "récupération refusée : le Gateway propriétaire du tour est toujours "
                    "actif ; l'arrêter d'abord"
                )
        records = [item for item in records if item[0] not in gone]
        attestation = ollama_idle() if records else {}
        archive = _admission_dir(runtime, create=True) / "recovered.jsonl"
        fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        recovered: list[dict[str, Any]] = []
        with os.fdopen(fd, "a", encoding="utf-8") as writer:
            for path, record in records:
                entry = {"recovered_at": time.time(), "file": path.name, "record": record,
                         "inference": attestation}
                writer.write(json.dumps(entry) + "\n")
                recovered.append(entry)
            writer.flush()
            os.fsync(writer.fileno())
        for path, _record_value in records:
            path.unlink(missing_ok=True)
        return recovered


def _reply(decision: str, message: str = "") -> None:
    sys.stdout.write(json.dumps({"decision": decision, "message": message[:300]}) + "\n")
    sys.stdout.flush()


def _wait_end(record: dict[str, Any]) -> bool:
    """True when the plugin sends the attested end of this exact run; False on EOF.

    The end must repeat the run's full context (agent, session key and id, run,
    provider, model, prompt digest, surface); any other line is ignored.
    """
    buffer = b""
    while True:
        try:
            chunk = os.read(sys.stdin.fileno(), 4096)
        except InterruptedError:
            continue
        except OSError as exc:
            if exc.errno == errno.EAGAIN:
                time.sleep(0.05)
                continue
            return False
        if not chunk:
            return False
        buffer = (buffer + chunk)[-MAX_REQUEST_BYTES:]
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            try:
                message = parse_request(line)
            except (ValueError, TypeError):
                continue
            if message["op"] == "end" and _same_context(record, message):
                return True


def _followed(upstream: Path) -> bool:
    """The inference gate still sends or waits for this request (it holds the lease)."""
    fd = try_lease(upstream)
    if fd is None:
        return True  # held, or just settled
    os.close(fd)
    return False


def _wait_compaction(runtime: Path) -> None:
    """Until the plugin closes the pipe (compaction over, or Gateway gone), or no
    generation has run for a while, or the ceiling is reached."""
    limit = time.monotonic() + COMPACTION_MAX_S
    quiet = time.monotonic() + COMPACTION_IDLE_S
    while time.monotonic() < min(limit, quiet):
        if select.select([sys.stdin.fileno()], [], [], 0.1)[0]:
            return
        if any(_followed(path) for path, record in inflight(runtime)
               if (record or {}).get("kind") == "upstream"):
            quiet = time.monotonic() + COMPACTION_IDLE_S


def _runtime() -> Path:
    runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
    if not runtime.is_absolute():
        raise ValueError("admission: runtime non absolu")
    return runtime


def _operator(command: str) -> int:
    """``status`` or ``recover`` for the operator; prints no prompt or secret."""
    try:
        runtime = _runtime()
        entries: list[dict[str, Any]]
        if command == "status":
            entries = [{"file": path.name, "record": record} for path, record in unsettled(runtime)]
        else:
            entries = recover(runtime)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"result": "refused", "message": str(exc)[:300]}, ensure_ascii=False))
        return 2
    summary = []
    for entry in entries:
        record = entry["record"] if isinstance(entry["record"], dict) else {}
        summary.append({key: record.get(key) for key in ("kind", "agentId", "runId", "started_at")}
                       | {"file": entry["file"]}
                       | ({"inference": entry["inference"]} if "inference" in entry else {}))
    result = "uncertain" if command == "status" and entries else (
        "recovered" if command == "recover" else "settled")
    print(json.dumps({"result": result, "runs": summary}, ensure_ascii=False))
    return 1 if result == "uncertain" else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args in (["status"], ["recover"]):
        return _operator(args[0])
    if args:
        print("usage: python -m clawfedora.native_admission [status|recover]", file=sys.stderr)
        return 2
    from clawfedora.project_worker import worker_lock

    try:
        line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
        request = parse_request(line)
        runtime = _runtime()
        repo = repo_root()
        if request["op"] == "end":
            if not end_run(runtime, request):
                raise ValueError("admission: fin attestée sans tour correspondant")
            _reply("ended")
            return 0
        check_routing(runtime)
        if request["op"] == "renew":
            renew(runtime, repo, request)
            _reply("renewed")
            return 0
        if request["op"] == "compact":
            request |= {"modelProviderId": "ollama",
                        "modelId": role_runtime_id(repo, request["agentId"])}
            with worker_lock(runtime):
                native_checks(runtime, repo)
                record = _record_path(
                    _admission_dir(runtime, create=True), secrets.token_hex(16))
                _write_private(record, _record("compaction", request, os.getpid()))
                try:
                    _reply("compaction")
                    _wait_compaction(runtime)
                finally:
                    record.unlink(missing_ok=True)
            return 0
        if decide(runtime, repo, request) == "internal":
            _reply("internal")
            return 0
        # Native turn: the same lock as the Atelier chat, gaming mode and uncertain
        # ends refused. The lock is released only with the attested end of this run.
        with worker_lock(runtime):
            native_checks(runtime, repo)
            record = _record_path(
                _admission_dir(runtime, create=True), secrets.token_hex(16))
            content = _record("native", request, os.getpid())
            _write_private(record, content)
            _reply("native")
            if not _wait_end(content):
                return 3  # no attested end: the record stays, the end is uncertain
            record.unlink(missing_ok=True)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        message = str(exc)
        if "worker est déjà actif" in message:
            message = "un tour ClawFedora est déjà en cours : réessayer après sa fin"
        _reply("refused", message)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
