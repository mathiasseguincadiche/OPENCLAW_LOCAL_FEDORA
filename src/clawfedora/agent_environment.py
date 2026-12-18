"""Environment boundary for the managed OpenClaw processes (G02-1).

Only named OS/session variables and the *local* Gateway credential are inherited.
The Python operator retains its own environment for approved GitHub/Notion calls.
This module is stdlib-only so systemd and maintenance scripts use the identical
boundary even before the managed virtualenv is ready.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Desktop and rootless Podman tools need these session variables. No wildcard
# prefixes, proxy credentials, interpreter hooks, provider keys or CI secrets.
SESSION_ENV = (
    "HOME", "USER", "LOGNAME", "PATH", "LANG", "LANGUAGE", "LC_ALL",
    "LC_ADDRESS", "LC_COLLATE", "LC_CTYPE", "LC_IDENTIFICATION", "LC_MEASUREMENT",
    "LC_MESSAGES", "LC_MONETARY", "LC_NAME", "LC_NUMERIC", "LC_PAPER",
    "LC_TELEPHONE", "LC_TIME", "TERM", "NO_COLOR", "TZ", "XDG_RUNTIME_DIR",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
    "XDG_DATA_DIRS", "XDG_CONFIG_DIRS", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE",
    "DBUS_SESSION_BUS_ADDRESS", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY",
    "OPENCLAW_LOCAL_FEDORA_MOUNT",
)
# The Gateway may have an explicit env reference for its loopback auth token.
# Neither this token nor the Ollama marker is forwarded by the toolkit to tools.
GATEWAY_ENV = ("OPENCLAW_GATEWAY_TOKEN", "OPENCLAW_GATEWAY_PASSWORD")
# Native systemd metadata is not a provider credential; preserve the service identity
# (including the readiness socket) without copying unrelated service variables.
SERVICE_ENV = (
    "OPENCLAW_SERVICE_KIND", "OPENCLAW_SERVICE_MARKER", "OPENCLAW_SERVICE_VERSION",
    "OPENCLAW_SYSTEMD_UNIT", "NOTIFY_SOCKET", "INVOCATION_ID", "JOURNAL_STREAM",
)
# The pinned CLI loads a workspace .env from its cwd. A fixed neutral cwd avoids
# re-importing the operator's project/checkout .env; explicit workspace paths stay intact.
AGENT_CWD = "/"


def managed_path(inherited: str | None = None) -> str:
    current = os.environ.get("PATH", os.defpath) if inherited is None else inherited
    return os.pathsep.join(
        [str(Path.home() / ".openclaw/bin"), str(Path.home() / ".local/bin"),
         current or os.defpath]
    )


def agent_environment(runtime: Path) -> dict[str, str]:
    """Construct an allowlist; never mutate the operator's process environment."""
    runtime = runtime.absolute()  # resolve relative input before moving cwd
    # The pinned OpenClaw additionally loads its own state .env. Do not silently
    # reintroduce arbitrary credentials from that file (including a dangling link).
    for path in (Path(AGENT_CWD) / ".env", runtime / "state/openclaw/.env"):
        try:
            path.lstat()  # includes a dangling link; permission errors fail closed
        except FileNotFoundError:
            continue
        raise ValueError(
            f"Environnement OpenClaw : fichier .env non autorisé : {path}. "
            "Consulter docs/INTEGRATION_GITHUB_NOTION.md (séparation opérateur/agents)."
        )
    env = {name: os.environ[name] for name in (*SESSION_ENV, *GATEWAY_ENV, *SERVICE_ENV)
           if name in os.environ}
    env.update(
        PATH=managed_path(env.get("PATH")),
        OPENCLAW_STATE_DIR=str(runtime / "state/openclaw"),
        OPENCLAW_LOCAL_FEDORA_ROOT=str(runtime),
        OLLAMA_API_KEY="ollama-local",
        OPENCLAW_NO_AUTO_UPDATE="1",
        DO_NOT_TRACK="1",
        OPENCLAW_LOAD_SHELL_ENV="0",
    )
    return env


def main() -> int:
    # Used as `python3 -I -S agent_environment.py RUNTIME COMMAND ...` by systemd
    # and the shell scripts. No shell is invoked; exec preserves the service PID.
    if len(sys.argv) < 3 or not Path(sys.argv[1]).is_absolute():
        print("ERREUR: runtime absolu et commande OpenClaw requis", file=sys.stderr)
        return 2
    command = sys.argv[2:]
    try:
        env = agent_environment(Path(sys.argv[1]))
        os.chdir(AGENT_CWD)
        os.execvpe(command[0], command, env)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 78
    except OSError as exc:
        print(f"ERREUR: lancement OpenClaw impossible (errno={exc.errno})", file=sys.stderr)
        return 78
    return 78  # exec does not return on success


if __name__ == "__main__":
    raise SystemExit(main())
