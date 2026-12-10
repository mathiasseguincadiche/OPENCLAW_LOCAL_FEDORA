"""Read-only Fedora actions for the operator (#235, lot 3, first part).

Four allowlisted reads, each with typed arguments and a fixed argv; no shell, no
``sudo``, no write on the host. The flow is plan → approve → run: ``plan`` shows the
exact command and its scope and returns a SHA-256 fingerprint; ``run`` executes that
plan once, only with the same fingerprint, and refuses any replay. Output is
size-bounded and redacted (private addresses, internal names, emails, secrets).

Agents gain nothing here: ``exec`` stays denied in ``tool_policy.yaml``. Mutating
actions (lot 3, second part) are out of scope. Not qualified on a real Fedora host.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora.project_common import now
from clawfedora.public_boundary import PRIVATE_PATTERNS, SECRET_PATTERNS

SCHEMA = 1
MAX_OUTPUT = 64_000
TIMEOUT = 10
UNIT = re.compile(r"^[a-z0-9][a-z0-9@._-]{0,80}\.(?:service|timer)$")
# User units installed by the workbench scripts; anything else needs a code change.
# Ollama runs as a system service: its journal is not a user-session read.
JOURNAL_UNITS = frozenset({
    "openclaw-gateway.service", "clawfedora-dashboard.service",
    "clawfedora-webui.service", "clawfedora-webui-bridge.service",
    "clawfedora-speech.service", "clawfedora-cloud-gateway.service",
    "clawfedora-night-watch.service", "clawfedora-night-watch.timer",
})
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b((?:api[_-]?key|token|secret|password|passwd|authorization|bearer)"
    r"[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]+",
)
HOME = re.compile(r"/home/[^/\s]+")

Runner = Callable[[list[str]], str]


def _resources(_args: dict[str, Any]) -> dict[str, Any]:
    memory: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(":")
        if key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
            memory[key] = int(value.split()[0]) * 1024
    load = Path("/proc/loadavg").read_text(encoding="utf-8").split()[:3]
    disks = {}
    for mount in ("/", "/data"):
        if os.path.ismount(mount):
            usage = shutil.disk_usage(mount)
            disks[mount] = {"total": usage.total, "free": usage.free}
    return {"memory": memory, "load": [float(item) for item in load], "disks": disks}


ACTIONS: dict[str, dict[str, Any]] = {
    "resources": {
        "label": "Mémoire, charge et place disque (lecture de /proc et statvfs)",
        "args": {},
    },
    "user-services": {
        "label": "Services systemd de la session (systemctl --user, lecture seule)",
        "args": {},
        "argv": ["systemctl", "--user", "list-units", "--type=service,timer", "--all",
                 "--no-pager", "--plain", "--no-legend"],
    },
    "network": {
        "label": "État des interfaces réseau (NetworkManager, sans adresses)",
        "args": {},
        "argv": ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"],
    },
    "journal": {
        "label": "Dernières lignes du journal d'un service de l'atelier, expurgées",
        "args": {"unit": "unité allowlistée", "lines": "1 à 200"},
        "argv": ["journalctl", "--user", "--no-pager", "--output=short-iso"],
    },
}


def _typed(action: str, raw: dict[str, Any]) -> dict[str, Any]:
    if action not in ACTIONS:
        raise ValueError("action Fedora inconnue : lecture seule allowlistée uniquement")
    expected = set(ACTIONS[action]["args"])
    if set(raw) != expected:
        raise ValueError(f"arguments attendus pour {action} : {sorted(expected) or 'aucun'}")
    if action != "journal":
        return {}
    unit, lines = raw["unit"], raw["lines"]
    if not isinstance(unit, str) or UNIT.fullmatch(unit) is None or unit not in JOURNAL_UNITS:
        raise ValueError("unité hors de la liste des services de l'atelier")
    if type(lines) is not int or not 1 <= lines <= 200:
        raise ValueError("nombre de lignes entre 1 et 200")
    return {"unit": unit, "lines": lines}


def _argv(action: str, args: dict[str, Any]) -> list[str] | None:
    base = ACTIONS[action].get("argv")
    if base is None:
        return None
    argv = list(base)
    if action == "journal":
        argv += ["-u", args["unit"], "-n", str(args["lines"])]
    return argv


def redact(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[secret masqué]", text)
    text = SECRET_ASSIGNMENT.sub(lambda m: m.group(1) + "[masqué]", text)
    for kind, pattern in PRIVATE_PATTERNS.items():
        text = pattern.sub(f"[{kind}]", text)
    return HOME.sub("/home/[utilisateur]", text)


def _state(runtime: Path) -> Path:
    state = runtime / "state"
    directory = state / "fedora-actions"
    if runtime.is_symlink() or state.is_symlink() or directory.is_symlink():
        raise ValueError("journal des actions Fedora lié interdit")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def _write_new(path: Path, value: dict[str, Any]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def plan(runtime: Path, action: str, raw_args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Describe exactly what would run. Writes only the pending plan, never touches the host."""
    args = _typed(action, raw_args or {})
    # Each plan carries its own nonce: approving one never approves a later identical read.
    value = {"schema_version": SCHEMA, "action": action, "args": args,
             "argv": _argv(action, args), "scope": ACTIONS[action]["label"],
             "mutates_host": False, "nonce": secrets.token_hex(16)}
    digest = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
    _write_new(_state(runtime) / f"{digest}.plan.json", {**value, "planned_at": now()})
    return {**value, "plan_sha256": digest,
            "approve": f"clawfedora fedora-read run --plan-sha256 {digest}"}


def _default_runner(argv: list[str]) -> str:
    if shutil.which(argv[0]) is None:
        raise ValueError(f"{argv[0]} absent de ce système")
    completed = subprocess.run(  # noqa: S603 - fixed allowlisted argv, no shell
        argv, capture_output=True, text=True, timeout=TIMEOUT, check=False,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8",
             **{k: v for k, v in os.environ.items()
                if k in {"XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"}}},
    )
    if completed.returncode != 0:
        raise ValueError(f"{argv[0]} a échoué (code {completed.returncode})")
    return completed.stdout[:MAX_OUTPUT]


def run(runtime: Path, plan_sha256: str, *, runner: Runner | None = None) -> dict[str, Any]:
    """Execute an approved plan once. Same fingerprint required; a replay is refused."""
    if re.fullmatch(r"[a-f0-9]{64}", plan_sha256) is None:
        raise ValueError("empreinte de plan invalide")
    directory = _state(runtime)
    path = directory / f"{plan_sha256}.plan.json"
    receipt = directory / f"{plan_sha256}.receipt.json"
    if path.is_symlink() or not path.is_file() or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("plan inconnu : préparer le plan d'abord")
    if receipt.exists() or receipt.is_symlink():
        raise ValueError("plan déjà exécuté : une approbation ne sert qu'une fois")
    stored = json.loads(path.read_text(encoding="utf-8"))
    value = {key: stored.get(key) for key in
             ("schema_version", "action", "args", "argv", "scope", "mutates_host", "nonce")}
    if hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest() != plan_sha256:
        raise ValueError("plan modifié depuis sa préparation")
    # Re-validate against the current allowlist: an old plan cannot widen today's scope.
    args = _typed(value["action"], value["args"])
    if value["argv"] != _argv(value["action"], args) or value["mutates_host"] is not False:
        raise ValueError("plan hors de la liste actuelle des lectures autorisées")
    # Claim the approval before running, so a crash cannot leave it reusable.
    _write_new(receipt, {"plan_sha256": plan_sha256, "state": "STARTED", "started_at": now()})
    try:
        if value["argv"] is None:
            output: Any = _resources(args)
        else:
            output = redact((runner or _default_runner)(value["argv"]))
        result = {"state": "DONE", "output": output}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        result = {"state": "FAILED", "error": redact(str(exc))[:300]}
    final = {"plan_sha256": plan_sha256, "action": value["action"], "args": args,
             "finished_at": now(), "mutates_host": False, **result}
    temporary = receipt.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    _write_new(temporary, final)
    temporary.replace(receipt)
    return final
