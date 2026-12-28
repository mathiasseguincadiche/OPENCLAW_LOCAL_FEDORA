"""GitHub and Notion from a native conversation (G05-T5d, U09).

``/depot`` and ``/page`` are typed by a person and answered without any model. The
command only prepares, offline: it shows the exact target and the whole content, then a
single-use code. Nothing reaches the network before that code is typed.

The approved operation runs in the detached process of ``native_missions``, never in the
Gateway. That process spends the code, builds the content again, refuses any difference,
and only then opens the token of this operation (``remote_tokens``). It runs once: nothing
retries it. Each attempt leaves a receipt in the project, written before the first request.

The engines are those of the Atelier, with their own refusals: draft pull request on a new
branch, one plain Notion block, no merge, no deletion.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import secrets
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora import (
    approval_view,
    change_missions,
    chat_approvals,
    chat_github,
    github_pr,
    notion_write,
    project_work_pr,
    remote_tokens,
    source_connectors,
)
from clawfedora.approval_view import exact
from clawfedora.chat_flow import REFUSALS
from clawfedora.project_common import (
    assert_no_symlinks,
    failure_message,
    now,
    read_json,
    write_json,
)
from clawfedora.project_worker import worker_lock

# Not ``/github`` and ``/notion``: OpenClaw's own skills of these names answer first.
SERVICES = {"depot": "github", "page": "notion"}
COMMANDS = tuple(SERVICES)
MAX_ARGS = 6_000
MAX_SHOWN = 90_000  # characters a person can be asked to read before one approval
RECEIPTS = "context/remote-operations"
MAX_LISTED = 10
READ, WRITE = "lecture", "publication"
JOBS = {READ: "remote-read", WRITE: "remote-write"}
_PAGE = re.compile(r"(?s)(.*?)\s+([0-9]{1,3} [0-9A-Fa-f]{6})")
_LINK = re.compile(r"https://(?:[a-z0-9-]+\.)*notion\.(?:so|site|com)/([^?#\s]*)"
                   r"(?:\?([^#\s]*))?(?:#([0-9a-f]{32}))?")
HELP = {
    "depot": """`/depot` prépare, tu relis tout, puis un code autorise. Rien d'autre n'est envoyé.

- `/depot lire propriétaire/dépôt SHA` : ajoute au projet les textes du dépôt, à ce commit exact.
- `/depot lire propriétaire/dépôt SHA chemin,dossier/` : seulement cette partie du dépôt, utile
  au-delà de 240 fichiers. Ce qui manque est nommé.
- `/depot livrables propriétaire/dépôt SHA atelier/branche deliverables/dossier` :
  PR brouillon avec les livrables d'un projet terminé.
- `/depot travail propriétaire/dépôt SHA atelier/branche jalon chemin,chemin` :
  PR brouillon du jalon en cours.

Aucune fusion, aucune branche existante modifiée.""",
    "page": """`/page` prépare, tu relis tout, puis un code autorise. Rien d'autre n'est envoyé.

- `/page lire <lien de la page>` : ajoute la page aux sources du projet.
- `/page modifier <lien du bloc>`, puis le nouveau texte sur les lignes suivantes :
  lit le bloc et prépare la comparaison.
- `/page relire` : montre l'ancien et le nouveau texte, puis donne le code qui écrit.

Un seul bloc de texte simple à la fois. Aucune création ni suppression.""",
}


# ------------------------------------------------------------------- Notion target

def _hex(value: str) -> str:
    return notion_write._id(value)


def _notion_ids(words: list[str], *, block: bool) -> tuple[str, str]:
    """Page (and block) named by a Notion link, or typed as identifiers."""
    if len(words) == 1 and (link := _LINK.fullmatch(words[0])):
        path, query, anchor = link.groups()
        page = re.search(r"([0-9a-f]{32})$", path.replace("-", ""))
        # ``?p=`` shows another page over the one of the path: the target would be unclear.
        if page is None or re.search(r"(?:^|&)p=", query or "") or bool(anchor) != block:
            raise ValueError("lien Notion ambigu : ouvrez la page seule, puis « Copier le lien "
                             + ("du bloc »" if block else "»"))
        return page.group(1), anchor or ""
    if len(words) != (2 if block else 1):
        raise ValueError("lien ou identifiant Notion attendu (`/page`)")
    return _hex(words[0]), _hex(words[1]) if block else ""


# --------------------------------------------------------- what is shown and approved

def _rows(text: str) -> list[str]:
    return [row + "  " for row in approval_view.quoted(text)]


def _file(name: str, content: bytes, sha: str) -> list[str]:
    if hashlib.sha256(content).hexdigest() != sha:
        raise ValueError("un fichier a changé pendant la lecture : recommencez")
    return [f"**Fichier {exact(name)}** · {len(content)} octets · SHA-256 {sha}  "]


def _deliverables(runtime: Path, project: Path, plan: dict[str, Any]
                  ) -> tuple[dict[str, Any], list[str]]:
    if read_json(project / "project.json").get("status") != "COMPLETE":
        raise ValueError("projet non terminé : l'audit et la livraison viennent d'abord")
    stage = chat_github._stage(project, plan["stage"])
    made = github_pr.make_plan(repo=plan["repo"], base="main", base_sha=plan["sha"],
                               branch=plan["branch"], changes=stage, allow_workflows=False)
    known = {item["path"]: item["sha256"] for item in made["files"]}
    files = github_pr.collect_files(stage)
    base, note = change_missions.publication_base(
        project, plan["repo"], plan["sha"], plan["stage"], files)
    rows = ["Comparaison complète avec la copie du dépôt à ce commit (**−** retiré, **+** ajouté, "
            "· inchangé).  " if base is not None else
            "Contenu complet. Un fichier du même nom dans le dépôt serait remplacé dans la "
            "proposition.  ", *([note + "  "] if note else [])]
    personal = change_missions.personal_documents(project, [name for name, _content in files])
    rows += [f"⚠ {exact(name)} : {change_missions.REPLACEMENTS[change_missions.READ_AGAIN]}.  "
             for name in personal]
    warning = ["À relire ligne par ligne avant toute fusion, car chacun est un document personnel "
               "ou retouché : " + ", ".join(personal) + "."] if personal else []
    for name, content in files:
        rows += _file(name, content, known.pop(name, ""))
        raw = base.read(name, source_connectors.MAX_FILE_BYTES) \
            if base is not None and name in base.sizes else None
        if raw is not None:
            rows += _compared(raw.decode("utf-8", "replace"), content.decode()) or [
                "Identique à la copie du dépôt.  "]
            continue
        if base is not None:  # the copy skips binary, large, sensitive or undeclared files
            rows.append("Absent de la copie du projet ; s'il existe dans le dépôt, il sera "
                        "remplacé :  ")
        rows += _rows(content.decode())
    if known:
        raise ValueError("un fichier a changé pendant la lecture : recommencez")
    return {"manifest": made["manifest_sha256"], "title": chat_github.DRAFT_TITLE,
            "body": "\n\n".join([chat_github.DRAFT_BODY, *warning])}, rows


def _compared(old: str, new: str) -> list[str]:
    """Every changed line and its context; the marks are ours, the words are exact."""
    marks = {"+": "**+**", "-": "**−**", " ": "·"}
    rows = []
    for row in list(difflib.unified_diff(old.split("\n"), new.split("\n"), lineterm=""))[2:]:
        if row.startswith("@@"):
            rows.append(f"*Lignes {exact(row.strip('@ '))}*  ")
        else:
            rows.append(f"> {marks[row[0]]} {exact(row[1:])}  ")
    return rows


def _work(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    made = project_work_pr.plan(runtime, project.name, plan["repo"], plan["sha"], plan["branch"],
                                plan["milestone"], plan["paths"])
    original = project_work_pr._linked(project, plan["repo"], plan["sha"])
    known = {item["path"]: item for item in made["files"]}
    rows = ["Comparaison complète avec la copie du dépôt gardée dans le projet "
            "(**−** retiré, **+** ajouté, · inchangé).  "]
    stage = project_work_pr._directory(project, plan["milestone"])
    for name, content in github_pr.collect_files(stage):
        item = known.pop(name)
        old = (original / name).read_bytes() if item["change"] == "modified" else b""
        if item["change"] == "modified" and hashlib.sha256(old).hexdigest() != item["base_sha256"]:
            raise ValueError("un fichier a changé pendant la lecture : recommencez")
        rows += _file(name, content, item["new_sha256"])
        if item["change"] == "added":
            # The copy skips binary, large, sensitive and unknown files: absent is not new.
            rows += ["Absent de la copie du projet ; s'il existe dans le dépôt, il sera "
                     "remplacé :  ", *_rows(content.decode())]
        else:
            rows += _compared(old.decode(), content.decode())
    if known:
        raise ValueError("un fichier a changé pendant la lecture : recommencez")
    return {"approval": made["approval_sha256"],
            "title": chat_github.WORK_TITLE + plan["milestone"],
            "body": chat_github.work_body(plan["milestone"])}, rows


def _folder(runtime: Path) -> Path:
    state, folder = runtime / "state", runtime / "state/native-remote"
    if any(path.is_symlink() for path in (runtime, state, folder)):
        raise ValueError("aperçus : dossier lié refusé")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = os.stat(folder, follow_symlinks=False)
    if info.st_uid != os.getuid() or info.st_mode & 0o077 or not stat.S_ISDIR(info.st_mode):
        raise ValueError("aperçus : dossier non privé (0700 requis)")
    return folder


def _waiting(runtime: Path, project: Path) -> dict[str, Any]:
    """The last Notion comparison of this exact project."""
    path = _folder(runtime) / f"{project.name}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("aucune modification Notion préparée : `/page modifier`")
    view = read_json(path)
    if view.get("created_at") != read_json(project / "project.json").get("created_at"):
        raise ValueError("aucune modification Notion préparée pour ce projet")
    return view


def _edit(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    view = _waiting(runtime, project)
    file = str(view["file"])
    if re.fullmatch(r"[0-9a-f]{32}\.plan\.json", file) is None:
        raise ValueError("aperçu Notion illisible")
    path = _folder(runtime) / file
    if os.path.lexists(path.with_name(file + ".attempted.json")):
        raise ValueError("cette modification a déjà été tentée : contrôlez la page Notion, puis "
                         "préparez-en une nouvelle")
    saved = notion_write._load(path)
    notion_write._require_fresh_plan(saved.get("created_at"))
    digest = saved.pop("manifest_sha256", None)
    # What is shown is what the engine will send, not a second copy of it.
    if (digest != notion_write._digest(saved) or digest != view["manifest"]
            or saved["new_text"] != view["new"] or saved["page_id"] != view["page"]):
        raise ValueError("aperçu Notion altéré : préparez-en un nouveau")
    rows = ["**Texte actuel** :  ", *_rows(view["old"]), "", "**Texte qui le remplacera** :  ",
            *_rows(view["new"])]
    return {"file": file, "manifest": digest, "page": saved["page_id"],
            "block": saved["block_id"], "old": view["old"], "new": view["new"]}, rows


def _import(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    if read_json(project / "project.json").get("status") != "INTAKE_READY":
        raise ValueError("les sources de ce projet sont figées : créez un nouveau projet")
    return {}, []


def _question(runtime: Path, project: Path, plan: dict[str, Any]
              ) -> tuple[dict[str, Any], list[str]]:
    return {}, ["**Nouveau texte proposé** :  ", *_rows(notion_write._text(plan["text"]))]


# Kind -> (action, title, tokens required, tokens used when present, builder).
Builder = Callable[[Path, Path, dict[str, Any]], tuple[dict[str, Any], list[str]]]
KINDS: dict[str, tuple[str, str, tuple[str, ...], tuple[str, ...], Builder]] = {
    "github-lire": (READ, "Lire un dépôt GitHub", (), ("github-lecture",), _import),
    "github-livrables": (WRITE, "PR brouillon des livrables", ("github-ecriture",), (),
                         _deliverables),
    "github-travail": (WRITE, "PR brouillon du jalon", ("github-ecriture",), (), _work),
    "notion-lire": (READ, "Lire une page Notion", ("notion-lecture",), (), _import),
    "notion-comparer": (READ, "Lire un bloc Notion pour le comparer", ("notion-lecture",), (),
                        _question),
    "notion-modifier": (WRITE, "Remplacer un bloc Notion",
                        ("notion-lecture", "notion-ecriture"), (), _edit),
}
NAMES = {"repo": "Dépôt", "sha": "Commit", "branch": "Nouvelle branche", "stage": "Dossier",
         "paths": "Périmètre déclaré", "milestone": "Jalon",
         "page": "Page", "block": "Bloc", "title": "Titre de la PR",
         "body": "Description de la PR"}


def _build(runtime: Path, project: Path, plan: dict[str, Any]
           ) -> tuple[dict[str, Any], str, list[str]]:
    """The plan completed with what it covers, its digest, and all that must be read."""
    assert_no_symlinks(project, label="projet")
    action, title, _required, _optional, builder = KINDS[plan["kind"]]
    more, content = builder(runtime, project, plan)
    full = {**plan, **more}
    digest = chat_approvals.scoped_digest(
        project, action, _target(plan), json.dumps(full, sort_keys=True))
    rows = [f"**{title}**  "]
    rows += [f"- {label} : " + exact(", ".join(full[name]) if name == "paths" else str(full[name]))
             for name, label in NAMES.items() if name in full]
    if action == WRITE and plan["kind"].startswith("github"):
        rows += ["- Base : main", "- État : brouillon, à relire sur GitHub. Aucune fusion.",
                 "- Tout le monde pourra lire ce contenu si le dépôt est public.",
                 "- Les fichiers sont envoyés sans droit d'exécution : un script qui l'avait le "
                 "perd."]
        if source_connectors._local_only(project):
            rows.append("- ⚠ Ce projet contient des **notes Notion personnelles**, réservées à "
                        "ce PC : vérifiez que rien n'en est repris.")
    last = next((r for r in _receipts(project) if r.get("target") == _target(plan)), None)
    if action == WRITE and last is not None and last.get("state") != "DONE":
        rows.append("- ⚠ Une tentative précédente sur cette cible n'a pas abouti : **contrôlez "
                    "d'abord à distance**.")
    return full, digest, [*rows, "", *content] if content else rows


def _target(plan: dict[str, Any]) -> str:
    names = ("kind", "repo", "sha", "branch", "page", "block")
    return " ".join(str(plan[name]) for name in names if name in plan)


def _offer(runtime: Path, project: Path, plan: dict[str, Any], command: str, page: str) -> str:
    full, digest, rows = _build(runtime, project, plan)
    if sum(len(row) for row in rows) > MAX_SHOWN:
        raise ValueError("contenu trop long pour être relu ici : réduisez-le, ou utilisez la "
                         "commande de publication du terminal")
    text, last = approval_view.page(rows, digest, page, command, sign="/")
    if not last:
        if plan["kind"] == "notion-comparer":  # its text is not typed again for each page
            raise ValueError("ce texte contient trop de caractères spéciaux pour être montré en "
                             "entier : simplifiez-le")
        return text
    action, title, required, optional, _builder = KINDS[plan["kind"]]
    missing = [kind for kind in (*required, *optional)
               if (state := remote_tokens.state(runtime, kind)) != "présent"
               and not (kind in optional and state == "absent")]
    if missing:
        return (f"{text}\n\n**Aucun code** : jeton absent ou refusé ({', '.join(missing)}). "
                "Enregistrez-le dans un terminal : `scripts/linux/27_remote_tokens.sh set "
                f"{missing[0]}`.")
    pending = chat_approvals.issue(runtime, project.name, action, _target(plan), digest,
                                   title, payload=full)
    effect = ("Rien n'est encore envoyé." if action == WRITE else
              "Rien n'est encore lu. Cette lecture ne modifie rien à distance.")
    return (f"{text}\n\n{effect} Pour autoriser cette seule opération, tapez exactement "
            f"(valable 15 minutes, une seule fois) :\n\n```\n/{pending.phrase()}\n```")


# ----------------------------------------------------------------- receipts, status

def _receipts(project: Path) -> list[dict[str, Any]]:
    folder = project / RECEIPTS
    if folder.is_symlink():
        raise ValueError("reçus : dossier lié refusé")
    return [read_json(path) for path in sorted(folder.glob("*.json"), reverse=True)]


def _wrote(receipt: dict[str, Any]) -> bool:
    """Whether this attempt may have changed something remote. Unknown counts as yes."""
    known = KINDS.get(str(receipt.get("target")).split(" ")[0])
    return known is None or known[0] == WRITE


def _status(runtime: Path, project: Path, op: str) -> str:
    service = SERVICES[op]
    rows = [HELP[op], "", "Jetons, lus seulement après ton code : " + ", ".join(
        f"{kind} {remote_tokens.state(runtime, kind)}" for kind in remote_tokens.KINDS
        if kind.startswith(service)) + "."]
    found = [item for item in _receipts(project) if str(item.get("target")).startswith(service)]
    states = {"DONE": "réussie", "STOPPED": "arrêtée", "ATTEMPTED": "commencée, fin inconnue"}
    check = " : à contrôler à distance"
    if found:
        rows += ["", "Opérations de ce projet :", *(
            f"- {exact(str(item.get('at'))[:16])} · {exact(str(item.get('title')))} · "
            f"{states.get(str(item.get('state')), 'illisible')}"
            f"{check if item.get('state') != 'DONE' and _wrote(item) else ''} · "
            f"{exact(str(item.get('result', '')))}" for item in found[:MAX_LISTED])]
        if len(found) > MAX_LISTED:
            rows.append(f"- … et {len(found) - MAX_LISTED} plus anciennes, dans `{RECEIPTS}`.")
    return "\n".join(rows)


# ------------------------------------------------------------------------ commands

def command(runtime: Path, project: Path, op: str, args: str) -> str:
    """What a person typed. Offline: no token is opened and nothing is requested here."""
    if not args:
        return _status(runtime, project, op)
    page, matched = "", _PAGE.fullmatch(args)
    if matched and not args.startswith("modifier"):
        args, page = matched.group(1), matched.group(2)
    first, _, text = args.partition("\n")
    words = first.split()
    name, rest = words[0], words[1:]
    plan: dict[str, Any] = {"kind": f"{SERVICES[op]}-{name}"}
    if text and name != "modifier":
        raise ValueError(f"une seule ligne attendue : `/{op}` montre l'usage")
    if plan["kind"] == "notion-relire" and not rest:
        view = _waiting(runtime, project)
        plan = {"kind": "notion-modifier", "page": view["page"], "block": view["block"]}
    elif plan["kind"] == "notion-modifier" and rest:
        target, block = _notion_ids(rest, block=True)
        plan = {"kind": "notion-comparer", "page": target, "block": block, "text": text}
    elif plan["kind"] == "notion-lire" and rest:
        plan["page"] = _notion_ids(rest, block=False)[0]
    elif plan["kind"] == "github-lire" and len(rest) in (2, 3):
        plan |= {"repo": source_connectors._safe_repo(rest[0]),
                 "sha": source_connectors._safe_sha(rest[1]),
                 **({"paths": source_connectors.selection(rest[2].split(","))}
                    if len(rest) == 3 else {})}
    elif plan["kind"] == "github-livrables" and len(rest) == 4:
        plan |= dict(zip(("repo", "sha", "branch", "stage"), rest, strict=True))
    elif plan["kind"] == "github-travail" and len(rest) == 5:
        plan |= {**dict(zip(("repo", "sha", "branch", "milestone"), rest[:4], strict=True)),
                 "paths": sorted(rest[4].split(","))}
    else:
        raise ValueError(f"commande incomplète ou inconnue : `/{op}` montre l'usage")
    return _offer(runtime, project, plan, f"{op} {' '.join(words)}", page)


# ------------------------------------------------------- the approved operation, once

def _send(repo: Path, runtime: Path, project: Path, plan: dict[str, Any]) -> str:
    kind = plan["kind"]
    if kind in ("github-lire", "notion-lire"):
        done = source_connectors.import_snapshot(
            repo, runtime, project.name, github=plan.get("repo"), commit=plan.get("sha"),
            notion_page=plan.get("page"), paths=plan.get("paths"))["source"]
        text = (f"{done.get('file_count', done.get('page_count'))} fichier(s) ajouté(s) aux "
                "sources du projet")
        if part := done.get("selection"):
            missing = [*part["absent"], *(row["path"] for row in part["not_imported"])]
            text += (f" ; périmètre déclaré, {part['out_of_scope']} fichier(s) hors périmètre"
                     + (f" ; demandés mais absents ou non lus : {', '.join(missing[:10])}"
                        + (f" et {len(missing) - 10} autre(s)" if len(missing) > 10 else "")
                        if missing else ""))
        return text
    if kind == "github-travail":  # takes the worker lock itself
        return str(project_work_pr.publish(
            runtime, project.name, plan["repo"], plan["sha"], plan["branch"], plan["milestone"],
            plan["paths"], approve_repo=plan["repo"], approve_sha256=plan["approval"],
            title=plan["title"], body=plan["body"])["url"])
    with worker_lock(runtime):
        if kind == "github-livrables":
            stage = chat_github._stage(project, plan["stage"])
            change_missions.publication_base(  # the dossier may have moved since the preview
                project, plan["repo"], plan["sha"], plan["stage"],
                github_pr.collect_files(stage))
            return str(github_pr.publish_draft(
                repo=plan["repo"], base="main", base_sha=plan["sha"], branch=plan["branch"],
                changes=stage, title=plan["title"],
                body=plan["body"], approve_repo=plan["repo"],
                approve_manifest=plan["manifest"])["url"])
        if kind == "notion-comparer":
            return _compare(runtime, project, plan)
        if kind == "notion-modifier":
            notion_write.apply(_folder(runtime) / plan["file"], plan["page"], plan["manifest"])
            return f"bloc {plan['block']} remplacé, puis relu à l'identique"
    raise ValueError("opération distante inconnue")


def _compare(runtime: Path, project: Path, plan: dict[str, Any]) -> str:
    folder = _folder(runtime)
    block, kind, old = notion_write._block(plan["page"], plan["block"])
    file = secrets.token_hex(16) + ".plan.json"
    made = notion_write.preview(plan["page"], plan["block"], plan["text"], folder / file)
    if notion_write._load(folder / file)["old_sha256"] != notion_write._fingerprint(block, kind):
        raise ValueError("le bloc change en ce moment : recommencez")
    path = folder / f"{project.name}.json"
    if path.is_symlink():
        raise ValueError("aperçu lié refusé")
    write_json(path, {
        "created_at": read_json(project / "project.json").get("created_at"), "file": file,
        "manifest": made["manifest_sha256"], "page": plan["page"], "block": plan["block"],
        "old": old, "new": plan["text"]})
    path.chmod(0o600)
    return "comparaison prête : /page relire la montre et donne le code qui écrit"


def perform(repo: Path, runtime: Path, project: Path, action: str, code: str) -> str:
    """In the detached process: spend the code, check everything again, then act once."""
    with worker_lock(runtime):  # when busy, the code is not spent
        outcome = chat_approvals.consume(
            runtime, project.name, action, code,
            lambda item: _build(runtime, project, _asked(item.payload))[1])
    if not outcome.ok or outcome.pending is None or outcome.pending.payload is None:
        raise ValueError(REFUSALS.get(outcome.reason, "confirmation refusée"))
    plan = outcome.pending.payload
    _action, title, required, optional, _builder = KINDS[plan["kind"]]
    receipt = {"target": outcome.pending.target, "title": title, "at": now(),
               "approved_sha256": outcome.pending.digest}
    folder = project / RECEIPTS
    if folder.is_symlink():
        raise ValueError("reçus : dossier lié refusé")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{re.sub(r'[^0-9]', '', now())[:20]}-{secrets.token_hex(4)}.json"

    def record(state: str, result: str = "") -> None:
        write_json(path, {**receipt, "state": state, "result": result[:600]})
        path.chmod(0o600)

    where = "GitHub" if plan["kind"].startswith("github") else "Notion"
    with remote_tokens.holding(runtime, required, optional):
        record("ATTEMPTED")
        try:
            result = remote_tokens.clean(_send(repo, runtime, project, plan))
        except Exception as exc:
            reason = remote_tokens.clean(failure_message(exc))
            record("STOPPED", reason)
            raise ValueError(f"{reason}. Rien n'est relancé" + (
                f" : contrôlez {where} avant de recommencer" if action == WRITE else "")) from None
        try:
            record("DONE", result)
        except OSError:  # done, but its receipt still says "unknown end"
            raise ValueError(f"opération faite ({result}), mais son reçu n'a pas pu être écrit : "
                             f"contrôlez {where} avant de recommencer") from None
    return result


def _asked(payload: dict[str, Any] | None) -> dict[str, Any]:
    """What the person asked, without what the preparation had added to it."""
    asked = ("kind", "repo", "sha", "branch", "stage", "milestone", "paths", "page", "block",
             "text")
    return {name: payload[name] for name in asked if name in payload} if payload else {}
