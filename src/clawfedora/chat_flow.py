"""Creating and framing a project from the chat: the same steps and gates as the atelier.

``!creer`` makes the project from the user's previous message, ``!analyser`` and ``!planifier``
ask the chief role for a draft in the background, ``!valider`` shows the draft and the phrase that
approves it, ``!questions`` and ``!repondre`` handle the clarifications. Every state change goes
through ``project_ui`` (so through the engine's gates); what the chat adds is only who may trigger
it: commands come from the user's last message, and an approval needs the single-use phrase of
``chat_approvals``. A model draft never approves itself.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from clawfedora import approval_view, chat_approvals, chat_projects, project_ui, project_worker
from clawfedora.chat_projects import BUSY, _cell, bridge_reply, open_project
from clawfedora.chat_proposals import confined
from clawfedora.native_admission import _proc_start
from clawfedora.project_common import (
    failure_message,
    project_identity,
    read_json,
    validate_project_id,
    write_json,
)
from clawfedora.project_control import worker_active
from clawfedora.project_worker import worker_lock

FLOW_COMMANDS = ("creer", "analyser", "planifier", "valider", "questions", "repondre")
JOBS = "state/chat-jobs"
MAX_TITLE = 200
MAX_BRIEF_BYTES = 12000
MAX_ANSWER = 1500
KINDS = {"analysis": "analyse", "plan": "plan"}
NEXT_STEP = {
    "INTAKE_READY": "`!analyser` demande une analyse au rôle chef d'opérations.",
    "CLARIFICATION_REQUIRED": "`!questions` liste les précisions attendues, `!repondre` y répond.",
    "ANALYZED": "`!planifier` demande un plan au rôle chef d'opérations.",
    "PLANNED": "Plan approuvé : le travail se lance dans l'atelier (le chat le pilotera plus tard).",
    "ASSIGNED": "Plan approuvé : le travail se lance dans l'atelier (le chat le pilotera plus tard).",
}


@dataclass(frozen=True)
class Flow:
    repo_root: Path
    runtime: Path
    current: str | None
    brief: str | None
    runner: Callable[..., dict[str, Any]]
    native: bool = False  # the caller shows an error itself


# -- background drafts ------------------------------------------------------------------
_threads: dict[str, threading.Thread] = {}
_guard = threading.Lock()


def _job_path(runtime: Path, project_id: str) -> Path:
    directory = runtime / JOBS
    for part in (runtime / "state", directory):
        if part.is_symlink():
            raise ValueError("dossier de tâches lié interdit")
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{validate_project_id(project_id)}.json"


def job_owner(project: Path) -> dict[str, Any]:
    """Whose job this is (CA-581-03) and which process runs it."""
    return {"created_at": project_identity(project)[1],
            "pid": os.getpid(), "pid_start": _proc_start(os.getpid())}


def job_is_ours(record: dict[str, Any], project: Path) -> bool:
    """False for the job of another project that had the same name."""
    try:
        return bool(record.get("created_at") == project_identity(project)[1])
    except (OSError, ValueError):
        return False


def job_alive(record: dict[str, Any], thread: threading.Thread | None) -> bool:
    """The Atelier's jobs are threads: seen from another process, only its owner is known."""
    pid, start = record.get("pid"), record.get("pid_start")
    if isinstance(pid, int) and pid != os.getpid():
        return start is not None and _proc_start(pid) == start
    return thread is not None and thread.is_alive()


def _record(runtime: Path, project: Path, **fields: Any) -> None:
    write_json(_job_path(runtime, project.name), {**fields, **job_owner(project)})


def job_line(runtime: Path, project: Path) -> str | None:
    """One line about the last background draft of the project, for ``!etat``."""
    try:
        path = _job_path(runtime, project.name)
        value = read_json(path) if path.is_file() else None
    except (OSError, ValueError):
        return None
    # The same file holds the jobs of ``chat_run``, which tells its own.
    if not value or value.get("kind") not in KINDS or not job_is_ours(value, project):
        return None
    what = KINDS[str(value["kind"])]
    status = str(value.get("status"))
    with _guard:
        alive = job_alive(value, _threads.get(project.name))
    if status == "running":
        if not alive:
            return f"Le brouillon de {what} a été interrompu (service redémarré) : relancez-le."
        return f"Un brouillon de {what} est en cours de rédaction : `!etat` pour suivre."
    if status == "done":
        return f"Brouillon de {what} prêt : `!valider` pour le relire et l'approuver."
    if status == "paused":
        return f"Le brouillon de {what} est en pause : {_cell(value.get('message', ''), 300)}"
    return f"Le brouillon de {what} a échoué : {_cell(value.get('message', ''), 300)}"


def wait_idle(timeout: float = 10.0) -> None:
    """Wait for background drafts (used by tests and by a clean shutdown)."""
    deadline = time.monotonic() + timeout
    with _guard:
        threads = list(_threads.values())
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))


def _draft_job(flow: Flow, project: Path, kind: str) -> None:
    runtime = flow.runtime
    started = time.time()
    try:
        runner = project_worker.project_runner(
            flow.repo_root, runtime, project, base=flow.runner
        )
        project_ui.propose(flow.repo_root, runtime, project, kind, runner=runner)
        _record(runtime, project, kind=kind, status="done", started=started, ended=time.time())
    except Exception as exc:  # a background draft must end in a visible state
        _record(runtime, project, kind=kind, status="failed",
                message=failure_message(exc)[:300], started=started, ended=time.time())


def _start_draft(flow: Flow, project: Path, kind: str) -> str:
    if worker_active(flow.runtime):
        return BUSY
    if (flow.runtime / "state/gaming-mode").exists():
        return "Le mode jeux est actif : reprenez le profil quotidien avant une génération."
    with _guard:
        if any(t.is_alive() for t in _threads.values()):
            return "Un brouillon est déjà en cours de rédaction : `!etat` pour suivre."
        _record(flow.runtime, project, kind=kind, status="running", started=time.time())
        thread = threading.Thread(target=_draft_job, args=(flow, project, kind), daemon=True)
        _threads[project.name] = thread
        thread.start()
    what = "l'analyse" if kind == "analysis" else "le plan"
    return (
        f"Rédaction de {what} lancée en arrière-plan : cela prend quelques minutes. `!etat` "
        "donne l'avancement ; quand c'est prêt, `!valider` montre le brouillon et la phrase "
        "qui l'approuve. Pendant ce temps, les questions au modèle répondent « occupé »."
    )


# -- drafts ------------------------------------------------------------------------------
def pending_draft(runtime: Path, project: Path) -> dict[str, Any] | None:
    try:
        path = confined(runtime, project) / "context/ui_draft.json"
        value = read_json(path) if path.is_file() and not path.is_symlink() else None
    except (OSError, ValueError):
        return None
    if (
        value is None
        or value.get("kind") not in KINDS
        or not isinstance(value.get("proposal"), dict)
        or value.get("approved") is not False
    ):
        return None
    return value


def digest(kind: str, proposal: dict[str, Any]) -> str:
    text = json.dumps({"kind": kind, "proposal": proposal}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _draft_digest(project: Path, value: dict[str, Any] | None, kind: str) -> str | None:
    if value is None or value["kind"] != kind:
        return None
    return chat_approvals.scoped_digest(
        project, KINDS[kind], kind, digest(kind, value["proposal"]))


# -- commands ----------------------------------------------------------------------------
def _project(flow: Flow) -> Path | None:
    return open_project(flow.runtime, flow.current) if flow.current else None


def _no_project() -> str:
    return bridge_reply(None, "Aucun projet sélectionné. Faites `!projets`, puis `!projet <id>`.")


def _payload_digest(payload: dict[str, Any] | None) -> str | None:
    if not payload or not isinstance(payload.get("title"), str):
        return None
    text = json.dumps(
        {"title": payload["title"], "brief": payload.get("brief")}, sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(text.encode()).hexdigest()


def _create(flow: Flow, title: str) -> str:
    title = " ".join(title.split())
    if not title or len(title) > MAX_TITLE:
        return bridge_reply(
            flow.current,
            "Donnez un titre : `!creer <titre>`. La demande est votre **message précédent** "
            "(écrivez-la d'abord, avec le contexte, le but et les contraintes).",
        )
    brief = (flow.brief or "").strip()
    if not brief:
        return bridge_reply(
            flow.current,
            "Aucune demande trouvée avant la commande. Écrivez d'abord la demande du projet "
            "dans un message, puis `!creer <titre>`.",
        )
    if len(brief.encode()) > MAX_BRIEF_BYTES:
        return bridge_reply(
            flow.current,
            f"La demande dépasse {MAX_BRIEF_BYTES // 1000} Ko : résumez-la, ou importez les "
            "documents dans l'atelier.",
        )
    payload = {"title": title, "brief": brief}
    try:
        preview = approval_view.quote(brief)
    except ValueError as exc:
        return bridge_reply(flow.current, f"Impossible : {exc}.")
    pending = chat_approvals.issue(
        flow.runtime, chat_approvals.GLOBAL, "creation", "new", _payload_digest(payload) or "",
        f"créer « {title} »", payload=payload,
    )
    return bridge_reply(
        flow.current,
        f"**Créer le projet « {approval_view.exact(title)} »** à partir de votre message précédent "
        f"({len(brief.encode()) // 1000 + 1} Ko) :\n\n{preview}"
        "\n\nPour confirmer, tapez exactement, comme message à part (valable 15 minutes, une "
        f"seule fois) :\n\n```\n{pending.phrase()}\n```",
    )


def _validate(flow: Flow, args: str) -> str:
    project = _project(flow)
    if project is None or flow.current is None:
        return _no_project()
    value = pending_draft(flow.runtime, project)
    if value is None:
        return bridge_reply(
            flow.current, "Aucun brouillon à valider. `!analyser` ou `!planifier` en demande un."
        )
    kind = str(value["kind"])
    title = "Analyse proposée" if kind == "analysis" else "Plan proposé"
    sha = _draft_digest(project, value, kind) or ""
    body, last = approval_view.page(
        approval_view.lines(value["proposal"]), sha, args, "valider")
    body = f"**{title}** (rédigé par le modèle, à relire : il peut se tromper).\n\n{body}"
    if not last:
        return bridge_reply(flow.current, body)
    pending = chat_approvals.issue(
        flow.runtime, flow.current, KINDS[kind], kind, sha,
        f"brouillon de {KINDS[kind]}",
    )
    return bridge_reply(
        flow.current,
        f"{body}\n\n"
        "Pour **approuver exactement ce brouillon**, tapez comme message à part (valable "
        f"15 minutes, une seule fois) :\n\n```\n{pending.phrase()}\n```\n\n"
        "Pour le refaire, relancez `!analyser` ou `!planifier`.",
    )


def _clarifications(runtime: Path, project: Path) -> list[dict[str, Any]]:
    try:
        path = confined(runtime, project) / "context/clarifications.json"
        items = read_json(path).get("items", []) if path.is_file() else []
    except (OSError, ValueError):
        return []
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _questions(flow: Flow) -> str:
    project = _project(flow)
    if project is None:
        return _no_project()
    items = _clarifications(flow.runtime, project)
    if not items:
        return bridge_reply(flow.current, "Aucune question de précision pour ce projet.")
    rows = ["| N° | Question | Bloquante | État |", "|---|---|---|---|"]
    for index, item in enumerate(items, 1):
        resolved = item.get("status") == "RESOLVED"
        state = "✅ " + _cell(item.get("answer", ""), 60) if resolved else "⏳"
        rows.append(
            f"| {index} | {approval_view.exact(str(item.get('question', '')))} | "
            f"{'oui' if item.get('blocking') else 'non'} | {state} |"
        )
    return bridge_reply(
        flow.current, "\n".join(rows) + "\n\nRépondez avec `!repondre <n°> <votre réponse>`."
    )


def _answer(flow: Flow, args: str) -> str:
    project = _project(flow)
    if project is None or flow.current is None:
        return _no_project()
    word, _, text = args.strip().partition(" ")
    items = _clarifications(flow.runtime, project)
    chosen = None
    if word.isdecimal() and 1 <= int(word) <= len(items):
        chosen = items[int(word) - 1]
    else:
        chosen = next((i for i in items if i.get("id") == word), None)
    text = text.strip()
    if chosen is None or not text or len(text) > MAX_ANSWER:
        return bridge_reply(
            flow.current,
            f"Usage : `!repondre <n°> <réponse>` ({MAX_ANSWER} caractères au plus). "
            "`!questions` donne les numéros.",
        )
    try:
        project_ui.clarify(flow.repo_root, flow.runtime, project, str(chosen["id"]), text)
    except ValueError as exc:
        return bridge_reply(flow.current, BUSY if "worker" in str(exc) else f"Impossible : {exc}.")
    after = project_ui_status(project)
    hint = NEXT_STEP.get(after, "")
    return bridge_reply(flow.current, f"Réponse enregistrée pour la précision {word}. {hint}")


def project_ui_status(project: Path) -> str:
    from clawfedora.project_engine import current_status

    return current_status(project)


def next_step(runtime: Path, project: Path) -> str:
    status = project_ui_status(project)
    draft = pending_draft(runtime, project)
    if draft is not None and (
        (draft["kind"] == "analysis" and status in {"INTAKE_READY", "CLARIFICATION_REQUIRED"})
        or (draft["kind"] == "plan" and status == "ANALYZED")
        or (draft["kind"] == "analysis" and status == "ANALYZED")
    ):
        return "Un brouillon attend votre relecture : `!valider`."
    return NEXT_STEP.get(status, "")


def run_command(flow: Flow, name: str, args: str) -> str:
    if name == "creer":
        return _create(flow, args)
    project = _project(flow)
    if project is None:
        return _no_project()
    if name == "valider":
        try:
            return _validate(flow, args)
        except ValueError as exc:
            if flow.native:
                raise
            return bridge_reply(flow.current, f"Impossible : {exc}.")
    if name == "questions":
        return _questions(flow)
    if name == "repondre":
        return _answer(flow, args)
    kind = "analysis" if name == "analyser" else "plan"
    status = project_ui_status(project)
    allowed = (
        {"INTAKE_READY", "ANALYZED", "CLARIFICATION_REQUIRED"} if kind == "analysis" else {"ANALYZED"}
    )
    if status not in allowed:
        return bridge_reply(
            flow.current,
            f"Impossible maintenant : le projet est « {chat_projects.STATES.get(status, status)} ». "
            + NEXT_STEP.get(status, ""),
        )
    return bridge_reply(flow.current, _start_draft(flow, project, kind))


# -- approvals ---------------------------------------------------------------------------
REFUSALS = {
    "unknown": "Code inconnu, expiré ou déjà utilisé. Refaites la commande pour en obtenir un.",
    "changed": "Le contenu a changé depuis la génération du code : rien n'est approuvé. "
    "Refaites la commande.",
    "blocked": "Trop d'essais invalides : les codes en attente sont annulés. Attendez quelques "
    "minutes puis refaites la commande.",
}


def apply_approval(
    repo_root: Path, runtime: Path, action: str, code: str, current: str | None
) -> str:
    """The user typed an approval phrase (creation, analysis or plan) as the last message."""
    project = open_project(runtime, current) if current else None
    if action != "creation" and (project is None or current is None):
        return bridge_reply(
            None,
            "Aucun projet sélectionné : cette confirmation ne correspond à rien. "
            "Faites `!projet <id>`, puis `!valider`.",
        )
    kind = next((k for k, a in KINDS.items() if a == action), "")
    scope = chat_approvals.GLOBAL if action == "creation" else str(current)
    try:
        # The lock comes first: when busy, the code is not spent and can be typed again.
        with worker_lock(runtime, allow_gaming=True):
            if action == "creation":
                outcome = chat_approvals.consume(
                    runtime, scope, action, code, lambda p: _payload_digest(p.payload)
                )
            else:
                assert project is not None
                # Read once: what is verified is exactly what is approved.
                draft = pending_draft(runtime, project)
                sha = _draft_digest(project, draft, kind)
                outcome = chat_approvals.consume(
                    runtime, scope, action, code, lambda p: sha
                )
            if outcome.ok and outcome.pending is not None:
                if action == "creation":
                    return _do_create(repo_root, runtime, outcome.pending)
                assert project is not None and draft is not None
                return _do_approve(repo_root, runtime, project, kind, draft["proposal"])
    except (OSError, ValueError, KeyError) as exc:
        return bridge_reply(current, BUSY if "worker" in str(exc) else f"Impossible : {exc}.")
    return bridge_reply(current, "⛔ " + REFUSALS.get(outcome.reason, "Confirmation refusée."))


def _do_create(repo_root: Path, runtime: Path, pending: chat_approvals.Pending) -> str:
    payload = pending.payload or {}
    project = project_ui.create_from_browser(
        repo_root, runtime, {"title": payload["title"], "brief": payload["brief"]}, lock=False
    )
    return bridge_reply(
        project.name,
        f"✅ Projet **{_cell(payload['title'], 120)}** créé (`{project.name}`) et sélectionné. "
        "Les sources sont la demande que vous avez écrite ; aucun accord cloud n'est donné "
        "(le projet reste local). " + NEXT_STEP["INTAKE_READY"],
    )


def _do_approve(
    repo_root: Path, runtime: Path, project: Path, kind: str, proposal: dict[str, Any]
) -> str:
    project_ui.approve(repo_root, runtime, project, kind, proposal, lock=False)
    what = "Analyse" if kind == "analysis" else "Plan"
    return bridge_reply(
        project.name,
        f"✅ {what} approuvé(e). {next_step(runtime, project)} Rien n'est encore exécuté.",
    )
