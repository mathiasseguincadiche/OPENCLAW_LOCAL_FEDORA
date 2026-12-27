"""Local integrations of a native conversation: sources, answers to keep, files (G05-T5a).

Every command is typed by a person and handled by the Gateway without any model. Nothing
here reaches the network, GitHub, Notion or the desktop: the Gateway holds no such
credential. ``/depot`` and ``/page`` (``native_remote``, G05-T5d) only prepare here;
a detached process acts, after the code a person types.

* ``/sources``, ``/chercher``: the bound project's own index, each passage re-verified
  against its file by ``knowledge.search``;
* ``/garder``, ``/propositions``, ``/voir``, ``/accepter``, ``/refuser``: the last answer
  of the role, as the toolkit reads it from the host's transcript, kept in the bound
  project by the existing engine and accepted with a single-use code;
* ``/livrables``: the bound project's deliverables, with their digests;
* ``/joindre``: the files attached to that message, received by the bound project
  (``native_attachments``, G05-T5b);
* ``/fichiers``: the files the role produced in this conversation. The receipts come from
  the host's own tool results, never from what a model wrote;
* ``/capacites``: what is configured here. A setting is not a qualification.

Run by the toolkit as ``python -m clawfedora.native_integrations``: one JSON request on
stdin, one JSON answer on stdout.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import sys
from pathlib import Path
from typing import Any

from clawfedora import (
    approval_view,
    change_dossier,
    chat_approvals,
    chat_artifacts,
    chat_projects,
    chat_proposals,
    desktop_portal,
    devops_sandbox,
    file_artifacts,
    knowledge,
    native_attachments,
    native_remote,
    session_projects,
    web_access,
)
from clawfedora.approval_view import exact
from clawfedora.devops_lab import LabRefusal
from clawfedora.native_admission import repo_root
from clawfedora.native_missions import UNBOUND, _busy, native_text
from clawfedora.project_common import assert_no_symlinks, read_json

MAX_REQUEST_BYTES = 200_000  # an answer to keep is at most 100 000 bytes, plus JSON escapes
MAX_ARGS = 1_000
MAX_LISTED = 40
MAX_FILES = 40
MAX_PREVIEW_BYTES = 200_000
PREVIEW_CHARS = 5_000  # the host's history keeps 8000 characters of a message
NEED_PROJECT = ("sources", "chercher", "garder", "propositions", "voir", "accepter", "refuser",
                "livrables", "joindre", "changement")
COMMANDS = (*NEED_PROJECT, "fichiers", "capacites", *native_remote.COMMANDS)
# No physical reception of these functions has been recorded for this project yet.
PHYSICAL = "NOT_RUN"
CHANGING = "modifié pendant la lecture, recommencez"
COPIES = Path("state/chat-files")
CITATION = {
    "HASH_MATCHED_NOT_FETCH_VERIFIED": "passage conforme à son empreinte, page non revérifiée",
    "INVALID": "invalide",
}


# ------------------------------------------------------------ sources of a project

def _citations(hit: dict[str, Any]) -> list[str]:
    """What is known of the sources of a research note; nothing is declared verified."""
    rows = []
    for source in hit["sources"][:6] if isinstance(hit["sources"], list) else []:
        if not isinstance(source, dict):
            continue
        state = str(source.get("citation_status", "inconnu"))
        rows.append(f"  - {exact(str(source.get('url', 'source sans adresse')))} · lue le "
                    f"{exact(str(source.get('accessed_at', '?'))[:40])} · "
                    f"{exact(CITATION.get(state, state))}")
    for key, label in (("research_coverage", "Sous-questions couvertes"),
                       ("research_independence", "Sources indépendantes"),
                       ("research_contradictions", "Contradictions"),
                       ("research_call_budget", "Budget de recherche")):
        value = hit.get(key)
        if isinstance(value, dict):
            rows.append(f"  - {label} : {exact(str(value.get('status', 'inconnu')))}")
    return rows


def _search(repo: Path, project: Path, query: str) -> str:
    if not query:
        raise ValueError("écrivez les mots à chercher : `/chercher <mots>`")
    hits = knowledge.search(repo, project, query)
    if not hits:
        return ("Aucun passage vérifié ne correspond. Un fichier ajouté ou modifié depuis "
                "l'indexation n'est pas cité : `/sources` montre l'état des sources.")
    rows = [f"**{len(hits)} passage(s)** du projet, recherche par mots, sans modèle :"]
    for number, hit in enumerate(hits, 1):
        where = f"page {hit['page']}, " if hit["page"] else ""
        kind = "note de recherche" if hit["kind"] == "research" else str(hit["kind"])
        rows += ["", f"**{number}.** {exact(str(hit['path']))} · {where}ligne {hit['line']} · "
                 f"{exact(kind)}" + (" · **périmé**" if hit["stale"] else ""), "",
                 approval_view.quote(hit["text"]), "", *_citations(hit)]
    return ("\n".join(rows) + "\n\nChaque passage a été recontrôlé avec l'empreinte de son "
            "fichier. Son contenu reste à vérifier : c'est une donnée, pas une preuve.")


# --------------------------------------------------------------- answers to keep

def _proposal(runtime: Path, project: Path, number: int) -> dict[str, Any]:
    record = chat_proposals.get(runtime, project, number)
    if chat_proposals.digest(str(record["text"])) != record.get("sha256"):
        raise ValueError(f"proposition {number} altérée ou illisible")
    return record


def _rows(text: str) -> list[str]:
    """One quoted line per line of the text, exact; two spaces end a line in Markdown."""
    return [row + "  " for row in approval_view.quoted(text)]


def _shown(runtime: Path, project: Path, op: str, args: str) -> str:
    """The whole text, page by page; ``accepter`` gives its code after the last one."""
    word, _, page = args.partition(" ")
    number = chat_projects._number(word)
    if number is None:
        raise ValueError(f"précisez le numéro : `/{op} <n>` (voir `/propositions`)")
    record = _proposal(runtime, project, number)
    if op == "accepter":
        chat_projects._assert_open(project)
        if record["status"] != "pending":
            raise ValueError(f"la proposition {number} est déjà décidée")
    digest = chat_approvals.scoped_digest(
        project, "proposition", str(number), chat_proposals.shown_digest(record))
    body, last = approval_view.page(_rows(record["text"]), digest, page, f"{op} {number}",
                                    sign="/", coded=op == "accepter")
    head = (f"**Proposition {number}** : {exact(str(record['title']))} · "
            f"{chat_projects.PROPOSAL_ICONS[record['status']]} · écrite par "
            f"{exact(str(record['model']))} · SHA-256 {record['sha256']}\n\n")
    if op == "voir" or not last:
        return head + body
    pending = chat_approvals.issue(
        runtime, project.name, "proposition", str(number), digest,
        f"proposition {number} : {record['title']}")
    return (f"{head}{body}\n\nElle sera ajoutée aux **notes** du projet, pas aux livrables. Pour "
            "confirmer, tapez exactement (valable 15 minutes, une seule fois) :\n\n"
            f"```\n/{pending.phrase()}\n```")


def _keep(runtime: Path, project: Path, request: dict[str, Any], title: str) -> str:
    answer = request.get("answer")
    if (not isinstance(answer, dict) or set(answer) != {"text", "model", "complete"}
            or not isinstance(answer["text"], str) or not isinstance(answer["model"], str)):
        raise ValueError("aucune réponse du rôle à garder dans cette conversation")
    if answer["complete"] is not True:
        raise ValueError("la dernière réponse du rôle est incomplète ou interrompue, ou une "
                         "question posée depuis n'a pas de réponse : rien n'est gardé")
    digest = chat_proposals.digest(answer["text"].strip())
    for record in chat_proposals.load_all(runtime, project):
        if record.get("sha256") == digest and record["status"] != "refused":
            raise ValueError(f"cette réponse est déjà la proposition {record['number']}")
    return chat_projects._proposal_command(
        runtime, "garder", title, project.name,
        chat_projects.Answer(answer["text"], "local", answer["model"]))


# ------------------------------------------------------------------------- files

def _deliverables(project: Path) -> list[Path]:
    assert_no_symlinks(project, label="projet")
    found = []
    for name in ("deliverables", "diagrams"):
        root = project / name
        for path in sorted(root.rglob("*")) if root.is_dir() else []:
            mode = os.lstat(path).st_mode
            if stat.S_ISREG(mode):
                found.append(path)
            elif not stat.S_ISDIR(mode):
                raise ValueError("fichier spécial dans les livrables : lecture refusée")
    return found


def _snapshot(path: Path) -> tuple[int, str, bytes]:
    """Size, digest and first bytes of one version of a file: a single opening and a single
    reading give the three, and a change during that reading is refused (CA-583-03)."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("fichier spécial dans les livrables : lecture refusée")
        size, digest, start = 0, hashlib.sha256(), b""
        while chunk := os.read(fd, 1 << 20):
            size += len(chunk)
            digest.update(chunk)
            if len(start) <= MAX_PREVIEW_BYTES:
                start += chunk
        after = os.fstat(fd)
    finally:
        os.close(fd)
    if size != before.st_size or any(
            getattr(before, name) != getattr(after, name)
            for name in ("st_size", "st_mtime_ns")):
        raise ValueError(CHANGING)
    return size, digest.hexdigest(), start


def _described(project: Path, path: Path) -> str:
    name = exact(path.relative_to(project).as_posix())
    try:
        size, digest, _start = _snapshot(path)
    except (OSError, ValueError):  # a task may be writing it: the others are still listed
        return f"{name} · **non lu** : {CHANGING}"
    return f"{name} · {size} octets · SHA-256 {digest}"


def _audits(project: Path) -> str:
    rows = []
    for kind, label in (("validation", "audit de validation"), ("review", "relecture")):
        path = project / f"evidence/{kind}_report.json"
        verdict = read_json(path).get("verdict") if path.is_file() else None
        rows.append(f"{label} : {exact(str(verdict)) if verdict else 'non fait(e)'}")
    return " · ".join(rows)


def _delivered(project: Path, args: str) -> str:
    files = _deliverables(project)
    if not args:
        if not files:
            return "Ce projet n'a encore aucun livrable."
        rows = [f"{number}. {_described(project, path)}"
                for number, path in enumerate(files[:MAX_LISTED], 1)]
        if len(files) > MAX_LISTED:
            rows.append(f"\nListe tronquée : {MAX_LISTED} fichiers affichés sur {len(files)}.")
        return ("\n".join(rows) + f"\n\n{_audits(project)}.\n\nDossier : `{project}`. "
                "`/livrables <n>` montre un aperçu du texte. Rien n'est publié.")
    number = chat_projects._number(args)
    if number is None or number > len(files):
        raise ValueError("numéro de livrable inconnu : `/livrables` les liste")
    path = files[number - 1]
    size, digest, start = _snapshot(path)
    head = (f"**{exact(path.relative_to(project).as_posix())}** · {size} octets · "
            f"SHA-256 {digest}\n\n")
    where = f"Fichier complet : `{path}`."
    if size > MAX_PREVIEW_BYTES:
        return f"{head}Trop volumineux pour un aperçu. {where}"
    try:
        text = start.decode("utf-8")
    except UnicodeDecodeError:
        return f"{head}Ce format n'a pas d'aperçu dans la conversation. {where}"
    if "\0" in text:
        return f"{head}Ce format n'a pas d'aperçu dans la conversation. {where}"
    shown, rows = 0, []
    for row in _rows(text):
        if shown + len(row) > PREVIEW_CHARS:
            rows.append("\n**Aperçu coupé ici.**")
            break
        shown += len(row)
        rows.append(row)
    return head + "\n".join(rows) + f"\n\n{where}"


def _produced(runtime: Path, request: dict[str, Any]) -> list[dict[str, Any]]:
    """The files of this conversation, each checked against its receipt."""
    role, _key, _ident = session_projects._session(request)
    receipts = request.get("receipts")
    if not isinstance(receipts, list) or len(receipts) > MAX_FILES:
        raise ValueError("fichiers de la conversation illisibles")
    found: list[dict[str, Any]] = []
    workspace = runtime / "workspaces" / role
    for ident in dict.fromkeys(receipts):
        if not isinstance(ident, str) or not re.fullmatch(r"[0-9a-f]{32}", ident):
            raise ValueError("reçu de fichier invalide")
        try:
            record = read_json(workspace / ".clawfedora-tool-evidence" / f"{ident}.json")
            formats = list(record["artifacts"])
        except (OSError, ValueError, KeyError, TypeError):
            found.append({"receipt": ident, "problem": "reçu absent ou illisible"})
            continue
        for extension in formats:
            try:
                path, proof = file_artifacts.read_artifact(workspace, role, ident, extension)
                kept = proof["artifacts"][extension]
                size, digest, _start = _snapshot(path)
                if digest != kept["sha256"]:
                    raise ValueError(CHANGING)
                found.append(chat_artifacts.validate_reference({
                    "receipt": ident, "format": extension, "name": kept["download_name"],
                    "sha256": kept["sha256"], "size": size}))
            except (OSError, ValueError, KeyError, TypeError):
                found.append({"receipt": ident, "problem": "fichier modifié ou absent"})
    return found


def _copy(runtime: Path, role: str, reference: dict[str, Any]) -> Path:
    """A named copy of the verified bytes, in a private folder; never over another file."""
    raw, name = chat_artifacts.native_bytes(runtime, role, reference)
    folder = runtime
    for part in (*COPIES.parts, reference["receipt"]):
        folder = folder / part
        if folder.is_symlink():
            raise ValueError("dossier de copies lié refusé")
        with contextlib.suppress(FileExistsError):
            folder.mkdir(mode=0o700)
    target = folder / name
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if target.is_symlink() or not target.is_file() or target.read_bytes() != raw:
            raise ValueError(f"une autre version existe déjà : {target}") from None
        return target
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
    return target


def _files(runtime: Path, request: dict[str, Any], args: str) -> str:
    found = _produced(runtime, request)
    if not found:
        return "Le rôle n'a produit aucun fichier dans cette conversation."
    if not args:
        rows = []
        for number, item in enumerate(found[:MAX_LISTED], 1):
            rows.append(f"{number}. **non vérifié** : {item['problem']}" if "problem" in item else
                        f"{number}. {exact(item['name'])} · {item['size']} octets · SHA-256 "
                        f"{item['sha256']}")
        return ("\n".join(rows) + "\n\n`/fichiers <n>` en dépose une copie vérifiée dans un "
                "dossier de l'atelier. Le contenu n'est ni exécuté, ni relu, ni publié.")
    wanted = chat_projects._number(args)
    if wanted is None or wanted > len(found):
        raise ValueError("numéro de fichier inconnu : `/fichiers` les liste")
    item = found[wanted - 1]
    if "problem" in item:
        raise ValueError(f"{item['problem']} : rien n'est copié")
    target = _copy(runtime, str(request["agent"]), item)
    return f"Copie vérifiée : `{target}`\n\nSHA-256 {item['sha256']}"


# ------------------------------------------------------------------ capabilities

def _lab(runtime: Path) -> str:
    try:
        image = devops_sandbox._approved_image(runtime)
    except (LabRefusal, OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, LabRefusal) else "accord illisible"
        return f"fermé, {exact(reason[:1].lower() + reason[1:])}"
    if shutil.which("podman") is None:
        return "fermé, Podman est absent"
    return f"image approuvée {exact(image.rpartition('@')[2][:19])}, hors réseau"


def _desktop() -> str:
    seen = desktop_portal.probe(desktop_portal.session_type())
    if seen["status"] != "PROBED":
        return {"NOT_WAYLAND": "indisponible, la session n'est pas Wayland",
                "PORTAL_UNAVAILABLE": "indisponible, le portail du bureau ne répond pas",
                }.get(str(seen["status"]), "état inconnu, rien n'est supposé")
    offers = [label for key, label in (("window_advertised", "observer une fenêtre"),
                                       ("pointer_advertised", "déplacer le pointeur"))
              if seen[key]]
    return ("le portail annonce : " + ", ".join(offers) if offers
            else "le portail n'annonce ni fenêtre ni pointeur")


def _capabilities(runtime: Path, role: str) -> str:
    kinds = ", ".join(sorted(file_artifacts.formats(role)))
    return "\n".join([
        f"- **Recherche Web** : {web_access.indicator(runtime)['label']}.",
        "- **Recherche dans le projet** : `/chercher`, sur ce PC, sans modèle.",
        f"- **Fichiers que ce rôle peut produire** : {exact(kinds)}. `/fichiers` les liste.",
        f"- **Laboratoire DevOps** : {_lab(runtime)}. Il sert aux tâches d'un plan approuvé "
        "(`/lancer`), jamais à une commande libre.",
        "- **GitHub et Notion** : aucun rôle n'y accède, OpenClaw est sans jeton. `/depot` "
        "et `/page` préparent une opération ; un traitement séparé l'exécute après ton code.",
        f"- **Bureau Fedora** : {_desktop()}. Aucun rôle ne peut agir : la commande se tape "
        "dans un terminal et GNOME demande votre accord (fiche « Bureau Wayland »).",
        "",
        f"Ce sont des réglages lus à l'instant. Essai sur le poste réel : `{PHYSICAL}`.",
    ])


# ---------------------------------------------------------------------- commands

def command(runtime: Path, repo: Path, request: dict[str, Any]) -> str:
    op, args = str(request["op"]), request.get("args", "")
    if not isinstance(args, str) or len(args) > (
            native_remote.MAX_ARGS if op in native_remote.COMMANDS else MAX_ARGS):
        raise ValueError("argument de commande trop long")
    args = args.strip()
    if args and op in ("sources", "propositions", "capacites", "joindre"):
        raise ValueError(f"`/{op}` ne prend pas d'argument")
    if op == "capacites":
        return _capabilities(runtime, str(request["agent"]))
    if op == "fichiers":
        return _files(runtime, request, args)
    found = session_projects.bound_project(runtime, request)
    if found is None:
        raise ValueError(UNBOUND)
    project = found[0]
    if op == "changement":
        return change_dossier.command(project, args, repo_root=repo)
    if op == "joindre":
        return native_attachments.attach(runtime, repo, request)
    if op in native_remote.COMMANDS:
        return native_remote.command(runtime, project, op, args)
    if op == "chercher":
        return _search(repo, project, args)
    if op == "livrables":
        return _delivered(project, args)
    if op in ("voir", "accepter"):
        return _shown(runtime, project, op, args)  # a document: nothing rewrites it
    if op == "garder":
        return native_text(_keep(runtime, project, request, args))
    return native_text(chat_projects.run_command(repo, runtime, op, args, project.name))


def handle(runtime: Path, repo: Path, request: dict[str, Any]) -> dict[str, Any]:
    if request.get("op") not in COMMANDS:
        raise ValueError("opération inconnue")
    session_projects._session(request)
    return {"text": command(runtime, repo, request)}


def _stopped(*_: Any) -> None:
    raise SystemExit(3)


def main() -> int:
    # The toolkit's time limit: unwind, so that a started addition is undone.
    signal.signal(signal.SIGTERM, _stopped)
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        if len(raw) > MAX_REQUEST_BYTES:
            raise ValueError("requête trop volumineuse")
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("requête invalide")
        runtime = Path(os.environ["OPENCLAW_LOCAL_FEDORA_ROOT"])
        print(json.dumps(handle(runtime, repo_root(), request), ensure_ascii=False))
        return 0
    except FileNotFoundError:
        print(json.dumps({"error": "projet ou fichier introuvable"}))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        message = "commande impossible" if isinstance(exc, OSError) else native_text(_busy(str(exc)))
        print(json.dumps({"error": message[:500]}, ensure_ascii=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
