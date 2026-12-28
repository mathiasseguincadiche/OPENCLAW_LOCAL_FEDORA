"""Create a project and conduct its mission from a native conversation (G05-T4a).

Every command is typed by a person and handled by the Gateway without any model; the
toolkit checks the operator scope and gives the session's own identity. The project is
the one bound to that conversation (``session_projects``), never an argument. The gates
are the existing ones: ``project_ui``, ``project_worker``, ``project_engine`` and the
single-use codes of ``chat_approvals``. No model tool reaches this module.

Long work runs in one detached process, never two: it inherits an exclusive lock and
holds it until it ends, however it ends. A record still ``running`` whose lock is free is
therefore an interrupted job; so is one whose run is not the run named in the lock, held
by another project's job (CA-581-04). It is reported, and nothing is ever replayed by itself.

Run by the toolkit as ``python -m clawfedora.native_missions``: one JSON request on stdin,
one JSON answer on stdout. ``... native_missions work`` is the detached process.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora import (
    approval_view,
    change_missions,
    chat_approvals,
    chat_files,
    chat_flow,
    chat_projects,
    chat_run,
    native_remote,
    project_ui,
    session_projects,
)
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.native_admission import _read_private, _write_private, repo_root
from clawfedora.project_common import failure_message, now, project_identity, validate_project_id
from clawfedora.project_engine import current_status
from clawfedora.project_worker import run_project_tasks, worker_lock

MAX_REQUEST_BYTES = 40_000
MAX_ARGS = 14_000
ACTIONS = ("creation", "analyse", "plan", "revision", "livraison", "proposition",
           "lecture", "publication", "mission")
# Command -> (job, states of the project that allow it).
JOBS = {
    "importer": ("import", {"INTAKE_READY"}),
    "analyser": ("analysis", {"INTAKE_READY", "ANALYZED", "CLARIFICATION_REQUIRED"}),
    "planifier": ("plan", {"ANALYZED"}),
    "lancer": ("run", {"ASSIGNED", "IN_PROGRESS"}),
    "auditer": ("validation", {"VALIDATING"}),
    "relire": ("review", {"REVIEW"}),
}
DIRECT = ("questions", "repondre", "valider", "pause", "modifier", "livrer", "pratique")
COMMANDS = ("creer", "approuver", *JOBS, *DIRECT)
# Answered by ``native_integrations`` (G05-T5a), named by the shared engine.
KEPT = ("sources", "joindre", "garder", "propositions", "voir", "accepter", "refuser")
LABELS = {
    "import": "import des fichiers", "analysis": "rédaction de l'analyse",
    "plan": "rédaction du plan", "run": "exécution du plan", "validation": "audit de validation",
    "review": "relecture indépendante", "delivery": "livraison finale",
    "remote-read": "lecture distante", "remote-write": "publication",
}
NEXT = {
    "INTAKE_READY": "`/analyser` demande une analyse. Avant, `/joindre` ajoute des fichiers.",
    "CLARIFICATION_REQUIRED": "`/questions` liste les précisions attendues, `/repondre` y répond.",
    "ANALYZED": "`/planifier` demande un plan.",
    "ASSIGNED": "`/lancer` démarre le plan approuvé.",
    "IN_PROGRESS": "`/lancer` continue le travail, `/pause` l'arrête à la fin de la tâche en cours.",
    "VALIDATING": "`/auditer` demande l'audit de validation.",
    "REVIEW": "`/relire` demande la relecture indépendante.",
    "PACKAGING": "`/livrer` prépare la livraison finale.",
    "COMPLETE": "Le projet est livré et terminé.",
}
UNBOUND = "aucun projet n'est rattaché à cette conversation (`/projets`, `/projet <id>`, `/creer`)"
USED = ("cette conversation contient déjà des échanges ou un projet : ouvrez une nouvelle "
        "conversation pour créer un projet")
OTHER = ("cette conversation prépare déjà un projet sous un autre titre : gardez ce titre, ou "
         "ouvrez une nouvelle conversation")
# Atelier commands named by the shared engine -> their native equivalent.
NATIVE = {name: name for name in (*COMMANDS, *KEPT)} | {
    "projets": "projets", "projet": "projet", "etat": "projet", "continuer": "reprise",
    "reprendre": "lancer"}
# Only the engine writes a bare backtick: ``exact`` escapes those of a document and ``_cell``
# removes them. So the words of a document, a title or a plan are never rewritten (CA-583-01).
_BANG = re.compile(r"(?<!\\)`!(" + "|".join(sorted(NATIVE, key=len, reverse=True)) + r")\b")

_PAGE = re.compile(r"[0-9]{1,3} [0-9A-Fa-f]{6}")  # the next page of a long content


def native_text(text: str) -> str:
    """The shared engine's words, with the commands that exist in this conversation."""
    if text.startswith((chat_projects.PROJECT_MARKER, chat_projects.NO_PROJECT)):
        text = text.partition("\n\n")[2]
    text = text.replace("```\napprouver ", "```\n/approuver ")
    return _BANG.sub(lambda match: "`/" + NATIVE[match.group(1)], text)


# ------------------------------------------------------------------------ jobs

def _folder(runtime: Path) -> Path:
    state, folder = runtime / "state", runtime / "state/native-missions"
    if any(path.is_symlink() for path in (runtime, state, folder)):
        raise ValueError("missions : dossier lié refusé")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.suppress(FileExistsError):
        folder.mkdir(mode=0o700)
    info = os.stat(folder, follow_symlinks=False)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("missions : dossier non privé (0700 requis)")
    return folder


def _lock_file(folder: Path) -> int:
    return os.open(folder / "job.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)


def _try_lock(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _record(folder: Path, project_id: str, **fields: Any) -> None:
    path = folder / f"{validate_project_id(project_id)}.json"
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    _write_private(temporary, {"v": 1, "project_id": project_id, "at": now(), **fields})
    os.replace(temporary, path)


def _holder(fd: int) -> str:
    """The run that last took the lock: the one that holds it, when it is held."""
    return os.pread(fd, 64, 0).decode("ascii", "replace")


def job_line(runtime: Path, project: Path) -> str:
    """What the last native job of this exact project became, for ``/projet``."""
    project_id, created = project_identity(project)
    if not (runtime / "state/native-missions").exists():
        return ""
    folder = _folder(runtime)
    path = folder / f"{validate_project_id(project_id)}.json"
    if not os.path.lexists(path):
        return ""
    record, stopped = _read_private(path), False
    if record is not None and record.get("status") == "running":
        fd = _lock_file(folder)
        try:
            stopped = _try_lock(fd) or _holder(fd) != record.get("run")
        finally:
            os.close(fd)
        if stopped:  # the job may have written its end since the first reading
            record = _read_private(path)
    if record is None or record.get("project_id") != project_id:
        return "Dernier traitement : état illisible."
    if record.get("created_at") != created:
        return ""  # another project had this name: nothing here is about this one
    label = LABELS.get(str(record.get("job")), "traitement")
    detail = chat_projects._cell(record.get("detail", ""), 400)
    if record.get("status") == "running":
        return (f"Traitement : **{label} interrompu(e)** (arrêt ou redémarrage). Rien n'a été "
                "relancé : retapez la commande." if stopped else
                f"Traitement : **{label} en cours**.")
    if record.get("status") == "failed":
        return f"Traitement : **{label} en échec** — {detail}"
    return f"Dernier traitement : {label}, terminé. {detail}".rstrip()


def _start(runtime: Path, project: Path, created: str, job: str, **extra: str) -> str:
    # Busy, gaming mode and uncertain end are said now, before any process is started.
    with worker_lock(runtime):
        pass
    folder = _folder(runtime)
    fd = _lock_file(folder)
    try:
        if not _try_lock(fd):
            raise ValueError("un traitement est déjà en cours : `/projet` pour suivre")
        run = secrets.token_hex(16)
        os.ftruncate(fd, 0)
        os.pwrite(fd, run.encode(), 0)
        owner = {"created_at": created, "run": run, "job": job}
        _record(folder, project.name, **owner, status="running")
        order = {"project_id": project.name, **owner, "fd": fd, **extra}
        try:
            # The child shares this lock: closing our copy below leaves it held.
            process = subprocess.Popen(
                [sys.executable, "-m", "clawfedora.native_missions", "work"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=AGENT_CWD, pass_fds=(fd,), start_new_session=True)
            assert process.stdin is not None
            process.stdin.write(json.dumps(order).encode())
            process.stdin.close()
        except OSError as exc:
            _record(folder, project.name, **owner, status="failed", detail="démarrage impossible")
            raise ValueError("démarrage du traitement impossible") from exc
    finally:
        os.close(fd)
    return (f"C'est lancé : {LABELS[job]}. `/projet` donne l'avancement. Pendant ce temps, les "
            "questions à un rôle sont refusées : une seule génération à la fois.")


def _results(rows: list[dict[str, Any]]) -> str:
    return ", ".join(f"{row.get('task_id')} : {row.get('status')}" for row in rows[-8:])


def _delivery(repo: Path, runtime: Path, project: Path, code: str) -> str:
    text = chat_run.apply_approval(repo, runtime, project, "livraison", code)
    if text.startswith("⛔"):
        raise ValueError(native_text(text[1:].strip()))
    return ""


def _perform(repo: Path, runtime: Path, project: Path, order: dict[str, Any]) -> str:
    job = str(order["job"])
    if job in ("analysis", "plan"):
        project_ui.propose(repo, runtime, project, job)
        return ""  # /projet already says that a draft awaits
    if job == "run":
        return _results(run_project_tasks(repo, runtime, project, resume=True))
    if job == "import":
        return ", ".join(chat_files.import_inbox(repo, runtime, project))
    if job == "delivery":
        return _delivery(repo, runtime, project, str(order["code"]))
    if job in ("validation", "review"):
        return chat_run._audit(repo, runtime, project, job)
    if job in native_remote.JOBS.values():
        action = next(name for name, value in native_remote.JOBS.items() if value == job)
        return native_remote.perform(repo, runtime, project, action, str(order["code"]))
    raise ValueError("traitement inconnu")


def work(runtime: Path, repo: Path, order: dict[str, Any],
         perform: Callable[[Path, Path, Path, dict[str, Any]], str] = _perform) -> None:
    """The detached process: one job, under the lock it inherited."""
    folder = _folder(runtime)
    held, lock = os.fstat(int(order["fd"])), os.stat(folder / "job.lock", follow_symlinks=False)
    if (held.st_dev, held.st_ino) != (lock.st_dev, lock.st_ino) or not _try_lock(order["fd"]):
        raise ValueError("verrou de traitement non hérité")
    if _holder(int(order["fd"])) != order["run"]:
        raise ValueError("verrou d'un autre traitement")
    os.set_inheritable(int(order["fd"]), False)  # ends with this process, not its children
    project_id = str(order["project_id"])
    owner = {key: str(order[key]) for key in ("created_at", "run", "job")}
    try:
        project, manifest = session_projects._open(runtime, project_id)
        if session_projects._identity(manifest) != (project_id, order["created_at"]):
            raise ValueError("le projet a été remplacé")
        detail = perform(repo, runtime, project, order)
    except Exception as exc:  # a job must never stay "running" while its process can speak
        _record(folder, project_id, **owner, status="failed", detail=failure_message(exc)[:900])
    else:
        _record(folder, project_id, **owner, status="done", detail=detail[:900])


# -------------------------------------------------------------------- creation

def _scope(request: dict[str, Any]) -> str:
    """The creation codes of one conversation: unknown in another one, and in the Atelier."""
    _agent, key, ident = session_projects._session(request)
    return "session-" + hashlib.sha256(f"{key}\n{ident}".encode()).hexdigest()[:32]


def _title(value: Any) -> str:
    return " ".join(str(value).split())


def _assert_new(runtime: Path, request: dict[str, Any], *also: str) -> None:
    """The project's request must be the only thing this conversation ever held."""
    _agent, key, _ident = session_projects._session(request)
    titles = request.get("draft")
    if (not isinstance(titles, list) or key.split(":")[2] == "explicit"
            or session_projects._record(runtime, key) is not None):
        raise ValueError(USED)
    # Every request typed here stays in the conversation: it can only prepare one project.
    if len({_title(item) for item in [*titles, *also]}) > 1:
        raise ValueError(OTHER)


def _create(runtime: Path, request: dict[str, Any], args: str) -> str:
    title, _, brief = args.partition("\n")
    title, brief = _title(title), brief.strip()
    _assert_new(runtime, request, *([title] if title else []))
    if not title or len(title) > chat_flow.MAX_TITLE or not brief:
        raise ValueError(
            "écrivez le titre sur la première ligne et la demande en dessous, dans le même "
            "message : `/creer <titre>`, puis contexte, but et contraintes")
    if len(brief.encode()) > chat_flow.MAX_BRIEF_BYTES:
        raise ValueError(f"la demande dépasse {chat_flow.MAX_BRIEF_BYTES // 1000} Ko : résumez-la")
    payload = {"title": title, "brief": brief}
    preview = approval_view.quote(brief)
    pending = chat_approvals.issue(
        runtime, _scope(request), "creation", "new",
        chat_flow._payload_digest(payload) or "", f"créer « {title} »", payload=payload)
    return (f"**Créer le projet « {approval_view.exact(title)} »** avec cette demande "
            f"({len(brief)} caractères) :\n\n" + preview
            + "\n\nRien n'est encore créé. Pour confirmer, tapez exactement (valable 15 minutes, "
            f"une seule fois) :\n\n```\n/{pending.phrase()}\n```")


def _approve_creation(runtime: Path, repo: Path, request: dict[str, Any], code: str) -> str:
    _assert_new(runtime, request)
    # The lock comes first: when busy, the code is not spent and can be typed again.
    with worker_lock(runtime, allow_gaming=True):
        outcome = chat_approvals.consume(
            runtime, _scope(request), "creation", code,
            lambda item: chat_flow._payload_digest(item.payload))
        if not outcome.ok or outcome.pending is None or outcome.pending.payload is None:
            raise ValueError(chat_flow.REFUSALS.get(outcome.reason, "confirmation refusée"))
        payload = outcome.pending.payload
        project = project_ui.create_from_browser(
            repo, runtime, {"title": payload["title"], "brief": payload["brief"]}, lock=False)
    try:
        session_projects.bind(
            runtime, {**request, "origin": {"fork": None, "blank": True}}, project.name)
    except (OSError, ValueError):
        return (f"✅ Projet créé (`{project.name}`), mais cette conversation n'a pas pu lui être "
                f"rattachée. Ouvrez-en une nouvelle et tapez `/projet {project.name}`.")
    return (f"✅ Projet **{chat_projects._cell(payload['title'], 120)}** créé (`{project.name}`) et "
            f"rattaché à cette conversation. {NEXT['INTAKE_READY']}")


# -------------------------------------------------------------------- commands

def _approve(runtime: Path, repo: Path, request: dict[str, Any], args: str) -> str:
    parsed = chat_approvals.parse_phrase("approuver " + args)
    if parsed is None or parsed[0] not in ACTIONS:
        raise ValueError("recopiez la phrase affichée : `/approuver <action> <CODE>`")
    action, code = parsed
    if action == "creation":
        return _approve_creation(runtime, repo, request, code)
    project, created = _bound(runtime, request)
    known = any(item.code == code and item.action == action
                for item in chat_approvals.pending_for(runtime, project.name))
    if action == "livraison" and known:
        # Packaging can outlast a command. The code is spent by the job, under the worker lock.
        return _start(runtime, project, created, "delivery", code=code)
    if action in native_remote.JOBS:
        if not known:  # counted as a wrong code, and nothing is started
            outcome = chat_approvals.consume(runtime, project.name, action, code, lambda _: None)
            raise ValueError(chat_flow.REFUSALS.get(outcome.reason, "confirmation refusée"))
        return _start(runtime, project, created, native_remote.JOBS[action], code=code)
    if action == "mission":
        return change_missions.approve(repo, runtime, project, code)
    if action == "proposition":
        return chat_projects.apply_approval(runtime, action, code, project.name)
    if action in ("revision", "livraison"):
        return chat_run.apply_approval(repo, runtime, project, action, code)
    return chat_flow.apply_approval(repo, runtime, action, code, project.name)


def _bound(runtime: Path, request: dict[str, Any]) -> tuple[Path, str]:
    found = session_projects.bound_project(runtime, request)
    if found is None:
        raise ValueError(UNBOUND)
    return found[0], session_projects._identity(found[1])[1]


def _busy(text: str) -> str:
    return native_text(chat_projects.BUSY) if "worker est déjà actif" in text else text


def command(runtime: Path, repo: Path, request: dict[str, Any]) -> str:
    op, args = str(request["op"]), request.get("args", "")
    if not isinstance(args, str) or len(args) > MAX_ARGS:
        raise ValueError("argument de commande trop long")
    args = args.strip()
    if op == "creer":
        return _create(runtime, request, args)
    if op == "approuver":
        return native_text(_approve(runtime, repo, request, args))
    project, created = _bound(runtime, request)
    paged = op in ("valider", "livrer") and _PAGE.fullmatch(args)
    if args and not paged and op not in ("repondre", "modifier", "pratique"):
        raise ValueError(f"`/{op}` ne prend pas d'argument")
    status = current_status(project)
    if op in JOBS:
        job, allowed = JOBS[op]
        if status not in allowed:
            raise ValueError(f"projet « {chat_projects.STATES.get(status, status)} » : "
                             + NEXT.get(status, "commande impossible dans cet état"))
        if op == "importer":
            inbox = runtime / "state/chat-import/inbox" / project.name
            if inbox.is_symlink() or not inbox.is_dir() or not any(inbox.iterdir()):
                return (f"Déposez d'abord vos fichiers dans `{inbox}` ({chat_files.MAX_ATTACHMENTS} "
                        "au plus), puis retapez `/importer`. Ils seront copiés dans le projet.")
        return _start(runtime, project, created, job)
    if op in ("questions", "repondre", "valider"):
        flow = chat_flow.Flow(repo, runtime, project.name, None, _no_runner, native=True)
        return native_text(chat_flow.run_command(flow, op, args))
    return native_text(chat_run.run_command(repo, runtime, project, op, args))


def _no_runner(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    raise ValueError("aucune génération dans une commande")


def handle(runtime: Path, repo: Path, request: dict[str, Any]) -> dict[str, Any]:
    if request.get("op") not in COMMANDS:
        raise ValueError("opération inconnue")
    session_projects._session(request)
    return {"text": command(runtime, repo, request)}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        if len(raw) > MAX_REQUEST_BYTES:
            raise ValueError("requête trop volumineuse")
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("requête invalide")
        runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
        if argv == ["work"]:
            work(runtime, repo_root(), request)
        else:
            print(json.dumps(handle(runtime, repo_root(), request), ensure_ascii=False))
        return 0
    except FileNotFoundError:
        print(json.dumps({"error": "projet introuvable"}))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        message = "commande impossible" if isinstance(exc, OSError) else _busy(str(exc))
        print(json.dumps({"error": message[:500]}, ensure_ascii=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
