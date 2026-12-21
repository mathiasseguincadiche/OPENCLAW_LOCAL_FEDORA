"""Start guard of the Gateway: no Gateway without the admission hook (G05-T2b, R02, T-05).

Measured on the candidate: with the toolkit disabled, absent from ``plugins.allow``,
failing at load, or without its conversation-hook permission, the Gateway starts
anyway and a native ``chat.send`` reaches the model with no admission at all. No
upstream switch makes a plugin mandatory. This guard runs right after the Gateway
starts (systemd ``ExecStartPost``) and fails the start unless the Gateway itself
reports the toolkit loaded (``plugins.list``: runtime state ``active``) with the
conversation-hook permission in effect (``plugins.inspect``). A failed check stops
the service: fail closed. Two read-only RPCs; no prompt, token or secret printed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

TOOLKIT = "clawfedora-toolkit"
BUDGET_S = 150.0
PAUSE_S = 2.0
Call = Callable[[str, dict[str, Any]], dict[str, Any]]


class GatewayUnavailable(RuntimeError):
    """The Gateway did not answer (yet)."""


def hook_problems(listing: Any, inspection: Any) -> list[str]:
    """Reasons the admission hook cannot be active; empty when it is."""
    problems: list[str] = []
    plugins = listing.get("plugins") if isinstance(listing, dict) else None
    entry = next((p for p in plugins if isinstance(p, dict) and p.get("id") == TOOLKIT),
                 None) if isinstance(plugins, list) else None
    if entry is None:
        problems.append("toolkit absent de l'inventaire du Gateway")
    else:
        if entry.get("enabled") is not True:
            problems.append("toolkit désactivé")
        runtime = entry.get("runtime")
        state = runtime.get("state") if isinstance(runtime, dict) else None
        if state != "active":
            problems.append(f"toolkit non chargé (état : {str(state)[:40]})")
    grants = inspection.get("grants") if isinstance(inspection, dict) else None
    hooks = grants.get("hooks") if isinstance(grants, dict) else None
    access = hooks.get("allowConversationAccess") if isinstance(hooks, dict) else None
    if not (isinstance(access, dict) and access.get("effective") is True):
        problems.append("permission allowConversationAccess non effective (R04)")
    return problems


def verify(call: Call, *, budget: float = BUDGET_S, pause: float = PAUSE_S,
           clock: Callable[[], float] = time.monotonic,
           sleep: Callable[[float], None] = time.sleep) -> list[str]:
    """Wait for the Gateway to answer, then return the hook problems (empty: active)."""
    deadline = clock() + budget
    while True:
        try:
            listing = call("plugins.list", {})
            inspection = call("plugins.inspect", {"pluginId": TOOLKIT})
            return hook_problems(listing, inspection)
        except GatewayUnavailable as exc:
            if clock() >= deadline:
                return [f"Gateway muet : {str(exc)[:160]}"]
            sleep(pause)


def cli_call(runtime: Path) -> Call:
    """``openclaw gateway call`` in the managed environment (credentials from config)."""
    from clawfedora.agent_environment import AGENT_CWD
    from clawfedora.core_config import openclaw_environment

    env = openclaw_environment(runtime)
    binary = shutil.which("openclaw", path=env.get("PATH"))
    if not binary:
        raise ValueError("OpenClaw introuvable")

    def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            done = subprocess.run(
                [binary, "gateway", "call", method, "--params", json.dumps(params), "--json",
                 "--timeout", "10000"],
                env=env, cwd=AGENT_CWD, capture_output=True, text=True, timeout=40,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GatewayUnavailable("délai dépassé") from exc
        try:
            payload = json.loads(done.stdout) if done.stdout.strip() else None
        except json.JSONDecodeError:
            payload = None
        if done.returncode != 0 or not isinstance(payload, dict):
            raise GatewayUnavailable(f"{method} sans réponse (code {done.returncode})")
        return payload

    return call


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_absolute():
        print("usage: python -m clawfedora.gateway_guard RUNTIME_ROOT", file=sys.stderr)
        return 2
    try:
        problems = verify(cli_call(Path(args[0])))
    except (OSError, ValueError) as exc:
        problems = [str(exc)[:200]]
    result = "refused" if problems else "admission_hook_active"
    print(json.dumps({"result": result, "problems": problems}, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
