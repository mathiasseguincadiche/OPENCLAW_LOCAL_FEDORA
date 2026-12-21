"""Start guard of the Gateway (G05-T2b, R02, T-05): complementary defence, local only.

Measured on the candidate: with the toolkit disabled, absent, failing at load, without
its hook or without the hook's permission, the Gateway starts anyway; no upstream
switch makes a plugin mandatory. The control is the inference gate
(``clawfedora.inference_gate``): without an admitted turn no generation reaches Ollama,
whatever the Gateway does. This guard only makes such a start visible and stops it
early (systemd ``ExecStartPost``: a failure stops the service).

CA-573-02: it reads nothing over the network and calls no Gateway RPC. The former
``plugins.list``/``plugins.inspect`` calls make the Gateway fetch the ClawHub catalogue
feed on a cold cache (measured), so they are gone. Two local checks instead:

- the Gateway's own configuration file: toolkit entry enabled, on a load path whose
  module registers ``before_agent_run``, with ``hooks.allowConversationAccess`` true
  (the permission the candidate enforces, R04);
- the toolkit's attestation ``state/toolkit/hook-<pid>.json``, written right after it
  registers the hook, by a live process of the started service (``$MAINPID`` or one of
  its descendants), not by a CLI that loaded the plugin elsewhere.

Not detected here (the gate covers them): a toolkit that attests without a working hook,
and an admission helper missing at run time. Prints one JSON line; no secret.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

TOOLKIT = "clawfedora-toolkit"
HOOK_NEEDLE = 'api.on("before_agent_run"'
BUDGET_S = 150.0
PAUSE_S = 1.0
MAX_ATTESTATION_BYTES = 4096


def config_problems(config: Any, *, readable: Callable[[Path], str | None]) -> list[str]:
    """Reasons the configuration cannot load the admission hook; empty when it can."""
    plugins = config.get("plugins") if isinstance(config, dict) else None
    if not isinstance(plugins, dict):
        return ["configuration OpenClaw sans section plugins"]
    problems: list[str] = []
    if plugins.get("enabled") is False:
        problems.append("plugins désactivés globalement")
    entries = plugins.get("entries")
    entry = entries.get(TOOLKIT) if isinstance(entries, dict) else None
    if not isinstance(entry, dict):
        problems.append("toolkit absent de la configuration")
        return problems
    if entry.get("enabled") is not True:
        problems.append("toolkit désactivé")
    hooks = entry.get("hooks")
    if not (isinstance(hooks, dict) and hooks.get("allowConversationAccess") is True):
        problems.append("permission allowConversationAccess absente (R04)")
    deny = plugins.get("deny")
    if isinstance(deny, list) and TOOLKIT in deny:
        problems.append("toolkit refusé par plugins.deny")
    load = plugins.get("load")
    paths = load.get("paths") if isinstance(load, dict) else None
    folders = [Path(p) for p in paths if isinstance(p, str) and Path(p).name == TOOLKIT] \
        if isinstance(paths, list) else []
    if not folders:
        problems.append("toolkit hors des chemins de chargement")
    elif not any(HOOK_NEEDLE in (readable(folder / "index.mjs") or "") for folder in folders):
        problems.append("module du toolkit sans enregistrement du hook d'admission")
    return problems


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _parent(pid: int) -> int | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
        return int(stat.rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return None


def in_service(pid: int, main_pid: int, *, parent: Callable[[int], int | None] = _parent) -> bool:
    """``pid`` is ``main_pid`` or one of its live descendants."""
    seen: set[int] = set()
    current: int | None = pid
    while current and current > 1 and current not in seen:
        if current == main_pid:
            return True
        seen.add(current)
        current = parent(current)
    return False


def attested(runtime: Path, main_pid: int, *,
             parent: Callable[[int], int | None] = _parent) -> bool:
    """A private, well-formed attestation from a live process of the service."""
    folder = runtime / "state/toolkit"
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return False
    for name in names:
        if not (name.startswith("hook-") and name.endswith(".json")):
            continue
        path = folder / name
        try:
            info = path.lstat()
            if (not path.is_file() or path.is_symlink() or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_size > MAX_ATTESTATION_BYTES):
                continue
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pid = record.get("pid") if isinstance(record, dict) else None
        if not (isinstance(pid, int) and name == f"hook-{pid}.json"
                and record.get("hook") == "before_agent_run"):
            continue
        if not Path(f"/proc/{pid}").exists():
            with contextlib.suppress(OSError):
                path.unlink()  # a previous Gateway's, never trusted again
            continue
        if in_service(pid, main_pid, parent=parent):
            return True
    return False


def verify(runtime: Path, main_pid: int, *, budget: float = BUDGET_S, pause: float = PAUSE_S,
           clock: Callable[[], float] = time.monotonic,
           sleep: Callable[[float], None] = time.sleep,
           parent: Callable[[int], int | None] = _parent) -> list[str]:
    """Problems found (empty: the configuration loads the hook and the Gateway attested)."""
    try:
        config = json.loads((runtime / "state/openclaw/openclaw.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["configuration OpenClaw illisible"]
    problems = config_problems(config, readable=_read_text)
    if problems:
        return problems
    deadline = clock() + budget
    while not attested(runtime, main_pid, parent=parent):
        if clock() >= deadline:
            return ["hook d'admission non attesté par le Gateway démarré"]
        sleep(pause)
    return []


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    main_pid = args[1] if len(args) == 2 else os.environ.get("MAINPID", "")
    if len(args) not in (1, 2) or not Path(args[0]).is_absolute() or not main_pid.isdigit():
        print("usage: python -m clawfedora.gateway_guard RUNTIME_ROOT [MAINPID]",
              file=sys.stderr)
        return 2
    problems = verify(Path(args[0]), int(main_pid))
    result = "refused" if problems else "admission_hook_active"
    print(json.dumps({"result": result, "problems": problems}, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
