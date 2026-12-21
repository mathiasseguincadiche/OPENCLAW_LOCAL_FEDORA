"""Common admission of every OpenClaw agent turn (G05-T2a, R01/R15/R16).

The toolkit plugin calls this helper from the Gateway's ``before_agent_run`` hook,
outside model text, for every turn: Atelier, Control UI, ``chat.send``,
``sessions.send``, CLI or the OpenAI-compatible HTTP route.

Two outcomes admit a turn:

* ``internal``: a ClawFedora worker that already holds ``state/worker.lock`` issued
  a private, single-use ticket bound to the agent, the session, the prompt digest,
  a short validity and the lock holder. The ticket is consumed, the worker keeps
  its lock.
* ``native``: no ticket matches, so the helper takes the shared worker lock itself,
  without waiting, and rechecks what the worker checks (pinned Ollama and OpenClaw
  versions, adopted model digests, the seven-role roster and its read-only tools,
  the role's local model, no gaming mode). It holds the lock until the plugin closes
  its standard input at the attested end of the turn (``agent_end``), or until the
  Gateway process ends.

Anything else, including an error, a timeout or a malformed request, refuses the
turn before any model call.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from clawfedora.core_config import AGENT_IDS, root_contract

TICKET_TTL_S = 120
MAX_TICKETS = 64
MAX_REQUEST_BYTES = 8192
MAX_TICKET_BYTES = 4096
BOM = "\ufeff"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_SESSION_KEY = re.compile(r"^[A-Za-z0-9:._@+-]{1,300}$")
_TICKET_NAME = re.compile(r"^[0-9a-f]{32}\.json$")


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


@contextmanager
def issue_ticket(
    runtime: Path, agent: str, *, session_key: str, session_id: str | None, prompt: str,
    locks_file: Path = Path("/proc/locks"),
) -> Iterator[Path]:
    """Ticket for one internal turn, issued only by the current worker-lock holder.

    The holder is this process or one of its ancestors (a maintenance script passes
    its lock to its children). The ticket is removed on exit if the turn never
    consumed it, so it cannot be replayed later.
    """
    if agent not in AGENT_IDS:
        raise ValueError("admission: rôle non autorisé")
    if not _SESSION_KEY.fullmatch(session_key) or (
        session_id is not None and not _SESSION_KEY.fullmatch(session_id)
    ):
        raise ValueError("admission: session invalide")
    holder = lock_holder(runtime, locks_file=locks_file)
    if holder is None or holder not in set(_ancestors(os.getpid())):
        raise ValueError("admission: verrou worker non détenu par l'émetteur du tour")
    dev, ino = _lock_identity(runtime)
    ticket = {
        "v": 1,
        "agent": agent,
        "session_key": session_key,
        "session_id": session_id,
        "prompt_sha256": prompt_digests(prompt),
        "holder_pid": holder,
        "lock": [dev, ino],
        "expires_at": time.time() + TICKET_TTL_S,
    }
    folder = _admission_dir(runtime, create=True)
    path = folder / f"{secrets.token_hex(16)}.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as writer:
            json.dump(ticket, writer)
        yield path
    finally:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


def _read_ticket(path: Path) -> dict[str, Any] | None:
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


def _consume(path: Path) -> bool:
    """Single use: only the caller whose unlink succeeds may use the ticket."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def _matches(ticket: dict[str, Any], request: dict[str, Any]) -> bool:
    if ticket.get("agent") != request["agentId"]:
        return False
    if request["promptSha256"] not in (ticket.get("prompt_sha256") or []):
        return False
    return (
        ticket.get("session_key") == request["sessionKey"]
        or (ticket.get("session_id") is not None
            and ticket.get("session_id") == request["sessionId"])
    )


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


def _find_ticket(
    runtime: Path, request: dict[str, Any], locks_file: Path,
) -> str | None:
    """``internal`` for a valid matching ticket, ``refused`` for an invalid one."""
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
        ticket = _read_ticket(path)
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
        if not _consume(path):
            continue
        return "internal" if _valid(runtime, ticket, locks_file) else "refused"
    return None


def parse_request(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError("admission: requête trop volumineuse")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("admission: requête invalide")
    request: dict[str, Any] = {}
    for key in ("agentId", "sessionKey", "sessionId", "runId", "modelProviderId", "modelId"):
        item = value.get(key)
        request[key] = item if isinstance(item, str) and 0 < len(item) <= 300 else None
    sha = value.get("promptSha256")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError("admission: empreinte du message absente")
    request["promptSha256"] = sha
    if request["agentId"] not in AGENT_IDS:
        raise ValueError("admission: rôle non autorisé")
    if request["sessionKey"] is None or request["runId"] is None:
        raise ValueError("admission: session ou exécution non identifiée")
    return request


def check_model(repo: Path, request: dict[str, Any]) -> None:
    """The turn runs on its role's pinned local model, never another provider."""
    from clawfedora.core_config import role_model

    catalog = root_contract(repo, "model_catalog.yaml")["models"]
    expected = str(catalog[role_model(repo, request["agentId"])]["runtime_id"])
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


def decide(
    runtime: Path, repo: Path, request: dict[str, Any], *,
    locks_file: Path = Path("/proc/locks"),
) -> str:
    """``internal`` or ``refused`` for a ticketed turn; ``native`` means: lock needed."""
    check_model(repo, request)
    found = _find_ticket(runtime, request, locks_file)
    if found == "refused":
        raise ValueError("admission: ticket expiré, divergent ou verrou perdu")
    return found or "native"


def _reply(decision: str, message: str = "") -> None:
    sys.stdout.write(json.dumps({"decision": decision, "message": message[:300]}) + "\n")
    sys.stdout.flush()


def _wait_release() -> None:
    # The plugin closes stdin at agent_end; the Gateway's exit closes it too.
    while True:
        try:
            chunk = os.read(sys.stdin.fileno(), 64)
        except InterruptedError:
            continue
        except OSError as exc:
            if exc.errno == errno.EAGAIN:
                time.sleep(0.05)
                continue
            return
        if not chunk:
            return


def main() -> int:
    from clawfedora.project_worker import worker_lock

    try:
        line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
        request = parse_request(line)
        runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
        if not runtime.is_absolute():
            raise ValueError("admission: runtime non absolu")
        repo = repo_root()
        if decide(runtime, repo, request) == "internal":
            _reply("internal")
            return 0
        # Native turn: the same lock as the Atelier chat, gaming mode refused.
        with worker_lock(runtime):
            native_checks(runtime, repo)
            _reply("native")
            _wait_release()
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        message = str(exc)
        if "worker est déjà actif" in message:
            message = "un tour ClawFedora est déjà en cours : réessayer après sa fin"
        _reply("refused", message)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
