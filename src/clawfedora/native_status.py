"""``/etat``: the workshop as it is now, read without a model (G05-T4b, U12).

Read only: it starts nothing, repairs nothing, and says when something was not read
instead of guessing. The full diagnosis stays ``./menu.sh --action health``.
"""

from __future__ import annotations

import re
import socket
from pathlib import Path
from typing import Any

from clawfedora import inference_gate, ollama_api, web_access
from clawfedora.approval_view import exact
from clawfedora.core_config import root_contract
from clawfedora.native_admission import (
    _read_private,
    check_routing,
    lock_holder,
    native_checks,
    unsettled,
)
from clawfedora.project_common import project_path
from clawfedora.usage_view import activity

MAX_JOBS = 5
_ARCHIVE = re.compile(r"openclaw-local-fedora-(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)\d+Z\.tar\.gz")
UNSETTLED = (
    "une génération n'a pas de fin attestée : toute nouvelle question est refusée. Si cela "
    "dure plus de deux minutes, suivez « Fin incertaine » dans la fiche Dépanner")


def _listening(address: tuple[str, int]) -> bool:
    try:
        with socket.create_connection(address, timeout=0.5):
            return True
    except OSError:
        return False


def _models(repo: Path) -> list[str]:
    try:
        version = ollama_api.request_json(ollama_api.ENDPOINT + "/api/version", timeout=3.0)
        loaded = ollama_api.request_json(ollama_api.ENDPOINT + "/api/ps", timeout=3.0)["models"]
        if not isinstance(loaded, list):
            raise ValueError("liste des modèles illisible")
    except (OSError, ValueError, KeyError):
        return ["**Ollama** : ne répond pas. Aucune question ne peut aboutir."]
    pin = root_contract(repo, "runtime_versions.yaml")["ollama"]["version"]
    seen = exact(str(version.get("version"))[:40])
    rows = [f"**Ollama** : répond, version {seen}"
            + ("" if version.get("version") == pin else f" (attendue : {pin})") + "."]
    shown = []
    for item in loaded[:4]:
        size, vram = (item.get(k) if isinstance(item, dict) else None
                      for k in ("size", "size_vram"))
        part = (f"{min(vram / size, 1):.0%} en mémoire vidéo" if type(size) is int and size > 0
                and type(vram) is int and vram >= 0 else "part en mémoire vidéo inconnue")
        shown.append(f"{exact(str(item.get('name') if isinstance(item, dict) else '?')[:80])}, "
                     f"{part}")
    rows.append("**Modèle chargé** : " + ("; ".join(shown) if shown else "aucun, il le sera à la "
                "prochaine question. Rien à mesurer sur la carte graphique") + ".")
    return rows


def _work(runtime: Path) -> str:
    waiting = {path.name for path, _ in unsettled(runtime)}
    if lock_holder(runtime) is None:
        # Read twice: a turn that ends between the two readings is not uncertain.
        if waiting & {path.name for path, _ in unsettled(runtime)}:
            return "**Travail en cours** : " + UNSETTLED + "."
        return "**Travail en cours** : aucun."
    now = activity(runtime)
    since = f" depuis {now['elapsed_label']}" if now["elapsed_label"] else ""
    what = now["label"] if now["active"] else "Une opération se termine"
    return f"**Travail en cours** : {what}{since}. Une seule génération à la fois."


def _jobs(runtime: Path) -> list[str]:
    """The last native jobs, of projects that still exist under the same identity."""
    from clawfedora.native_missions import job_line

    folder = runtime / "state/native-missions"
    if folder.is_symlink() or not folder.is_dir():
        return []
    dated = []
    for path in folder.glob("*.json"):
        record = _read_private(path)
        if record is not None:
            dated.append((str(record.get("at", "")), path.stem))
    rows = []
    for _, name in sorted(dated, reverse=True):
        try:
            line = job_line(runtime, project_path(runtime, name))
        except (OSError, ValueError, KeyError):
            continue
        if line:
            rows.append(f"- `{name}` · {line}")
        if len(rows) == MAX_JOBS:
            break
    return rows


def _backup(runtime: Path) -> str:
    folder = runtime / "backups"
    found = [] if folder.is_symlink() or not folder.is_dir() else sorted(
        match.groups() for path in folder.iterdir()
        if (match := _ARCHIVE.fullmatch(path.name)) and path.is_file() and not path.is_symlink())
    if not found:
        return "**Sauvegarde** : aucune dans le dossier habituel."
    year, month, day, hour, minute = found[-1]
    return (f"**Sauvegarde** : la dernière date du {year}-{month}-{day} à {hour}:{minute} UTC. "
            "Sa restauration n'est pas vérifiée ici.")


def _admission(runtime: Path, repo: Path) -> str:
    """The checks a question goes through, run now; the lock itself is told apart."""
    try:
        check_routing(runtime)
        native_checks(runtime, repo)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = "contrôle impossible" if isinstance(exc, OSError) else str(exc)[:300]
        return f"**Une question serait refusée** : {exact(reason)}."
    return "**Rôles, modèles et versions** : conformes au dépôt."


def text(runtime: Path, repo: Path) -> str:
    gaming = (runtime / "state/gaming-mode").exists()
    gate = _listening(inference_gate.LISTEN)
    rows: list[Any] = [
        "**Gateway OpenClaw** : répond, c'est lui qui affiche ce message.",
        "**Porte d'inférence** : " + ("à l'écoute." if gate else
                                      "ne répond pas. Aucune question ne peut aboutir."),
        *_models(repo),
        _admission(runtime, repo),
        "**Carte graphique** : " + ("mode jeu, les questions sont refusées "
                                    "(`./menu.sh --action daily --apply`)." if gaming else
                                    "réservée à l'atelier (profil quotidien)."),
        _work(runtime),
        f"**Mode privé** : {web_access.indicator(runtime)['label']}.",
        _backup(runtime),
    ]
    out = "\n".join(f"- {row}" for row in rows)
    if jobs := _jobs(runtime):
        out += "\n\nDerniers traitements :\n" + "\n".join(jobs)
    return (out + "\n\nLu à l'instant, sans modèle : rien n'est lancé ni réparé. Diagnostic "
            "complet dans un terminal : `./menu.sh --action health`.")
