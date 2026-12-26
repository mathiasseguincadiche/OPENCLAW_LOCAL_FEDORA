"""G05-T6a (D-G05-R03, option C): Gateway side of the local relay, off by default.

The relay (Caddy, alone in its network namespace, ``config/relay``) checks a password and
tells the Gateway which identity opened the page. This module holds the configuration
patches that make the Gateway trust it (``on``) and that come back to the token (``off``),
and turns the two typed passwords into Caddy account files. ``scripts/linux/28_relay.sh``
is its only caller; nothing here installs, starts or stops anything.

The Gateway stays bound to loopback: the namespace's firewall rule redirects the relay's
only destination there. Local callers (worker, CLI, TUI) use a random password that stays,
like the token before it, in the private OpenClaw configuration of this account. They keep
administrator rights: the separation concerns the browser, not the Unix account.

Two patches to turn on, because ``openclaw config patch`` drops ``gateway.auth.password``
from any patch that also sets ``gateway.auth.mode`` to ``trusted-proxy``, although upstream
documents this very setting for local callers (measured on 2026.12.7). Between the two, the
state is ``partial``: only the way back, or the second patch, is offered.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora.agent_environment import AGENT_CWD, agent_environment
from clawfedora.native_stream import _private_config, opted_in

RELAY = "10.77.0.2"
DAILY_ORIGIN = f"http://{RELAY}:18790"
ADMIN_ORIGIN = "http://10.77.0.3:18791"
# R18: ``quotidien`` conducts its own conversations and nothing else. ``operator.read`` would
# let it connect a GitHub account, ``operator.write`` call tools, share a session in public,
# import skills or change accounts.
IDENTITIES = {
    "quotidien": ["operator.sessions.read", "operator.sessions.write", "operator.approvals",
                  "operator.questions"],
    "admin": ["operator.admin"],
}
REQUEST = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MIN_PASSWORD, MAX_PASSWORD = 12, 72  # bcrypt ignores what follows the 72nd byte


def state(config: dict[str, Any]) -> str:
    """``off`` (token), ``on`` (exactly our settings), ``partial`` (ours, the local password
    still missing) or ``unknown`` (somebody else's: never touched)."""
    gateway = config.get("gateway")
    if not isinstance(gateway, dict):
        return "unknown"
    auth = gateway.get("auth", {})
    control = gateway.get("controlUi", {})
    if not isinstance(auth, dict) or not isinstance(control, dict):
        return "unknown"
    if auth.get("mode") == "trusted-proxy":
        password = auth.get("password")
        rest = {key: value for key, value in auth.items() if key != "password"}
        found = {"auth": rest, "trustedProxies": gateway.get("trustedProxies"),
                 "controlUi": {"allowedOrigins": control.get("allowedOrigins")}}
        if found != _enabled():
            return "unknown"
        if password is None:
            return "partial"
        return "on" if isinstance(password, str) and len(password) >= 32 else "unknown"
    token = auth.get("token")
    if (auth.get("mode", "token") != "token" or set(auth) - {"mode", "token"}
            or not (token is None or isinstance(token, str))
            or gateway.get("trustedProxies") or control.get("allowedOrigins")):
        return "unknown"
    return "off"


def _enabled() -> dict[str, Any]:
    return {
        "auth": {
            "mode": "trusted-proxy",
            "identityScopes": IDENTITIES,
            "trustedProxy": {
                "userHeader": "x-clawfedora-user",
                "allowUsers": list(IDENTITIES),
                "requiredHeaders": ["x-forwarded-proto"],
                "allowLoopback": False,
                # The browser is paired without a manual step, with the daily rights only.
                "deviceAutoApprove": {"enabled": True, "scopes": IDENTITIES["quotidien"]},
            },
        },
        "trustedProxies": [RELAY],
        "controlUi": {"allowedOrigins": [DAILY_ORIGIN, ADMIN_ORIGIN]},
    }


def patch_on(runtime: Path) -> dict[str, Any]:
    if state(_private_config(runtime)) != "off":
        raise ValueError("authentification du Gateway différente de celle attendue; "
                         "rien n'a été changé")
    if opted_in(runtime):
        raise ValueError("le streaming de l'Atelier exige le jeton du Gateway; "
                         "le désactiver d'abord")
    patch = _enabled()
    # The Gateway refuses to start with both a token and a trusted proxy.
    patch["auth"]["token"] = None
    return {"gateway": patch}


def patch_password(runtime: Path) -> dict[str, Any]:
    """The random password of the worker, the CLI and the TUI, once the mode is set."""
    if state(_private_config(runtime)) != "partial":
        raise ValueError("le Gateway n'attend pas de mot de passe local; rien n'a été changé")
    return {"gateway": {"auth": {"password": secrets.token_hex(32)}}}


def patch_off(runtime: Path) -> dict[str, Any]:
    """Back to a token, always a new one: the former was not kept anywhere."""
    if state(_private_config(runtime)) not in ("on", "partial"):
        raise ValueError("le Gateway n'utilise pas les réglages du relais; rien n'a été changé")
    return {"gateway": {
        "auth": {"mode": "token", "token": secrets.token_hex(32), "password": None,
                 "identityScopes": None, "trustedProxy": None},
        "trustedProxies": None,
        "controlUi": {"allowedOrigins": None},
    }}


def local_password(runtime: Path) -> str:
    """The password the TUI needs with the relay, which it does not read by itself; empty
    otherwise, and then nothing changes for it. Same account, same right as the token."""
    try:
        config = _private_config(runtime)
    except FileNotFoundError:
        return ""
    return str(config["gateway"]["auth"]["password"]) if state(config) == "on" else ""


def open_terminal(runtime: Path, openclaw: str, agent: str) -> None:
    """Become the TUI. The password goes from the private configuration to the environment
    of that one process: never printed, never an argument, never in the calling shell."""
    env = agent_environment(runtime)
    password = local_password(runtime)
    if password:
        env["OPENCLAW_GATEWAY_PASSWORD"] = password
    os.chdir(AGENT_CWD)
    # Not ``main``, which the browser opens: the first to write in a conversation owns it, and
    # ``quotidien`` could no longer write in one opened by this administrator.
    os.execvpe(openclaw, [openclaw, "tui", "--session", f"agent:{agent}:terminal"], env)


def pairing_request(answer: str) -> str:
    """The request number that OpenClaw gave to our own CLI call, or ``paired``.

    With a relay, the CLI of this account shows a device identity, which upstream wants
    approved once (measured: without it, neither the CLI nor the worker gets through). The
    number is read in the answer to that very call: never "the latest request", which could
    be somebody else's.
    """
    data = json.loads(answer)
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        raise ValueError("réponse du Gateway inattendue")
    if error.get("code") == "NOT_PAIRED":
        details = error.get("details")
        found = details.get("requestId") if isinstance(details, dict) else None
        if not isinstance(found, str) or not REQUEST.fullmatch(found):
            raise ValueError("demande d'accès sans numéro valide")
        return found
    # The probe method does not exist: an authorized caller is told so.
    if "unknown method" in str(error.get("message")):
        return "paired"
    raise ValueError("le Gateway n'a pas répondu à la demande d'accès")


def check_passwords(daily: str, admin: str) -> None:
    for value in (daily, admin):
        if not MIN_PASSWORD <= len(value) <= MAX_PASSWORD:
            raise ValueError(f"mot de passe de {MIN_PASSWORD} à {MAX_PASSWORD} caractères requis")
        if not all(" " <= char <= "~" for char in value) or value != value.strip():
            raise ValueError("mot de passe : lettres sans accent, chiffres et signes simples, "
                             "sans espace au début ni à la fin")
    if daily == admin:
        raise ValueError("les deux mots de passe doivent être différents")


def write_accounts(folder: Path, caddy: str,
                   ask: Callable[[str], str] = getpass.getpass) -> None:
    """Ask for both passwords, then write only their bcrypt hashes, in private files."""
    values = {}
    for name, label in (("quotidien", "de tous les jours"), ("admin", "administrateur")):
        values[name] = ask(f"Mot de passe {label} : ")
        if ask("Le même, encore une fois : ") != values[name]:
            raise ValueError("les deux saisies sont différentes")
    check_passwords(values["quotidien"], values["admin"])
    for name, value in values.items():
        # Through stdin: an argument would be visible in the process list.
        done = subprocess.run([caddy, "hash-password", "--algorithm", "bcrypt"],
                              input=value + "\n", capture_output=True, text=True,
                              timeout=60, check=False)
        hashed = done.stdout.strip()
        if done.returncode or not hashed.startswith("$2") or len(hashed) != 60:
            raise ValueError("Caddy n'a pas pu préparer le mot de passe")
        fd = os.open(folder / f"{name}.auth", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as writer:
            writer.write(f"{name} {hashed}\n")


PATCHES = {"patch-on": patch_on, "patch-password": patch_password, "patch-off": patch_off}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clawfedora.relay")
    parser.add_argument("action", choices=(
        "state", *PATCHES, "accounts", "pairing", "terminal"))
    parser.add_argument("target", type=Path, nargs="?", default=Path("/"),
                        help="runtime géré ; accounts : dossier privé")
    parser.add_argument("--caddy", default="/usr/bin/caddy")
    parser.add_argument("--openclaw", default="openclaw")
    parser.add_argument("--agent", default="chef-operations")
    args = parser.parse_args(argv)
    try:
        if args.action == "state":
            print(state(_private_config(args.target)))
        elif args.action == "pairing":
            print(pairing_request(sys.stdin.read(65536)))
        elif args.action == "terminal":
            open_terminal(args.target, args.openclaw, args.agent)
        elif args.action == "accounts":
            write_accounts(args.target, args.caddy)
        else:
            if sys.stdout.isatty():
                raise ValueError("ce réglage contient un secret : il ne s'affiche pas")
            json.dump(PATCHES[args.action](args.target), sys.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
