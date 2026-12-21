"""Opt-in, fail-closed server-side streaming for the native Fedora Gateway.

The v1 canary covers Mentor chat; v2 is confined to a private native thread.
The Gateway HTTP bearer is operator-privileged and never exposed to model tools.
"""

from __future__ import annotations

import json
import os
import stat
import weakref
from collections.abc import Callable, Generator
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from clawfedora.core_config import AGENT_IDS
from clawfedora.native_admission import issue_ticket
from clawfedora.project_worker import AgentRunner, openclaw_runner
from clawfedora.stream_transport import GATEWAY_PORT, gateway_local_deltas

MARKER = Path("state/atelier/native-sse.enabled")
APPROVAL = "local-mentor-sse-v1"
EXTENDED_APPROVAL = "local-seven-role-project-sse-v2"


def _approval(runtime: Path) -> str | None:
    """Explicit private opt-in; refuse symlinked ancestors and unknown content."""
    file = runtime / MARKER
    if any(path.is_symlink() for path in (runtime, runtime / "state", file.parent)):
        raise ValueError("activation SSE dans un dossier lié")
    try:
        fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as reader:
        info = os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 128:
            raise ValueError("activation SSE non privée ou invalide")
        value = reader.read(129).strip()
    if value not in (APPROVAL, EXTENDED_APPROVAL):
        raise ValueError("activation SSE non reconnue")
    marker = runtime / ".openclaw-fedora-runtime"
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("SSE exige un runtime géré")
    return value


def opted_in(runtime: Path) -> bool:
    return _approval(runtime) is not None


def extended_opted_in(runtime: Path) -> bool:
    return _approval(runtime) == EXTENDED_APPROVAL


def _private_config(runtime: Path) -> dict[str, Any]:
    path = runtime / "state/openclaw/openclaw.json"
    # Refuse symlinks, directory targets and a group/world-readable operator
    # credential. Access is confined to the service account's runtime.
    if any(folder.is_symlink() for folder in (runtime, runtime / "state", path.parent)):
        raise ValueError("configuration Gateway liée")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as reader:
        info = os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise ValueError("configuration Gateway non privée (0600 requis)")
        if info.st_size > 1_048_576:
            raise ValueError("configuration Gateway trop volumineuse")
        raw = reader.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("configuration Gateway trop volumineuse")
        config: Any = json.loads(raw)
    if not isinstance(config, dict):
        raise ValueError("configuration Gateway invalide")
    return config


def operator_token(runtime: Path) -> str:
    """Read the *existing* Gateway credential; never generate or log a new one."""
    if not opted_in(runtime):
        raise ValueError("streaming non activé")
    config = _private_config(runtime)
    gateway = config.get("gateway")
    if not isinstance(gateway, dict):
        raise ValueError("configuration Gateway absente")
    http = gateway.get("http")
    endpoints = http.get("endpoints") if isinstance(http, dict) else None
    chat = endpoints.get("chatCompletions") if isinstance(endpoints, dict) else None
    if (
        gateway.get("mode") != "local"
        or gateway.get("bind") != "loopback"
        or gateway.get("port", GATEWAY_PORT) != GATEWAY_PORT
        or not isinstance(chat, dict)
        or chat.get("enabled") is not True
    ):
        raise ValueError("Gateway SSE non activé uniquement en boucle locale")
    auth = gateway.get("auth")
    if not isinstance(auth, dict) or auth.get("mode") != "token":
        raise ValueError("Gateway SSE exige une authentification par jeton")
    value = auth.get("token")
    if isinstance(value, dict):
        # Accept only the explicit environment reference supported by
        # OpenClaw. No arbitrary filename, command or shell interpolation.
        if (
            value.get("source") != "env"
            or value.get("id") != "OPENCLAW_GATEWAY_TOKEN"
        ):
            raise ValueError("référence du jeton Gateway non autorisée")
        value = os.environ.get("OPENCLAW_GATEWAY_TOKEN")
    if (
        not isinstance(value, str)
        or not 32 <= len(value) <= 4096
        or any(ch.isspace() for ch in value)
        or value.startswith(chr(36) + "{")
    ):
        raise ValueError("jeton Gateway privé indisponible")
    return value


def native_source(
    runtime: Path, repo_root: Path, *, preflight: AgentRunner | None = None,
    extended: bool = False,
) -> Callable[[str, str, str], Generator[str, None, None]]:
    """Check CLI-equivalent preflight before issuing any Gateway HTTP request.

    This factory returns a normal function, not a generator: failures before
    HTTP headers yield a 409 without streaming an untrusted partial answer.
    The chat gateway keeps the shared worker lock through generator closure.
    """
    checker = preflight or openclaw_runner(runtime, repo_root, preflight_only=True)

    def source(role: str, prompt: str, session: str) -> Generator[str, None, None]:
        if extended:
            if role not in AGENT_IDS or not extended_opted_in(runtime):
                raise ValueError("SSE étendu non autorisé pour ce rôle")
        elif role != "chef-operations":
            raise ValueError("SSE réservé au Mentor local")
        # The admission preflight is exactly the CLI runner's version, Ollama
        # digest, seven-role roster, read-only tools and no-fallback gate.
        checker(role, prompt, session)
        token = operator_token(runtime)
        if extended and not extended_opted_in(runtime):
            raise ValueError("Activation SSE étendue retirée")
        # The Gateway hook admits this HTTP turn only with a ticket bound to the
        # caller's worker lock, the OpenAI user session and the prompt digest
        # (G05-T2a). Issued now so a missing lock fails before any request.
        stack = ExitStack()
        stack.enter_context(issue_ticket(
            runtime, role, surface="http",
            session_key=f"agent:{role}:openai-user:clawfedora-{session}",
            session_id=None, prompt=prompt,
        ))

        def admitted() -> Generator[str, None, None]:
            # On exit the ticket settles: a client that disconnects, or a stream
            # that ends, waits for the attested end of the Gateway run; without it
            # the run's record stays and blocks every new turn until recovery.
            with stack:
                yield from gateway_local_deltas(role, prompt, session, operator_token=token)

        stream = admitted()
        # An unstarted generator never runs its finally: drop the ticket with it.
        weakref.finalize(stream, stack.close)
        return stream

    return source
