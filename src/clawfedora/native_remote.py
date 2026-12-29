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

import contextlib
import difflib
import hashlib
import json
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from clawfedora import (
    approval_view,
    change_dossier,
    change_missions,
    change_publications,
    chat_approvals,
    chat_github,
    github_pr,
    github_refresh,
    notion_write,
    private_texts,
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
- `/depot actualiser propriétaire/dépôt [SHA]` : garde une nouvelle copie d'un dépôt déjà lié,
  montre les différences et met à jour le dossier de changement. Sans SHA : le dernier commit de
  la branche principale.
- `/depot livrables propriétaire/dépôt SHA atelier/branche deliverables/dossier [fichier,fichier]` :
  PR brouillon avec les livrables d'un projet terminé, ou seulement les fichiers nommés.
- `/depot verifier DOSSIER LIGNE` : relit la PR et le dépôt, sans rien envoyer.
- `/depot travail propriétaire/dépôt SHA atelier/branche jalon chemin,chemin` :
  PR brouillon du jalon en cours.
- `/depot passages livrables …` ou `/depot passages travail …` : montre les textes Notion privés
  que cette PR rendrait publics. Sans ton accord écrit, elle est refusée.

Aucune fusion, aucune branche existante modifiée.""",
    "page": """`/page` prépare, tu relis tout, puis un code autorise. Rien d'autre n'est envoyé.

- `/page lire <lien de la page>` : ajoute la page aux sources du projet.
- `/page modifier <lien du bloc>`, puis le nouveau texte sur les lignes suivantes :
  lit le bloc et prépare la comparaison.
- `/page modifier <lien du bloc> pour DOSSIER LIGNE` : la même chose, suivie dans le dossier.
- `/page relire` : montre l'ancien et le nouveau texte, puis donne le code qui écrit.
- `/page suivre <lien du bloc> DOSSIER LIGNE` : garde le texte actuel pour les comparaisons.
- `/page verifier DOSSIER LIGNE` ou `/page verifier <lien du bloc>` : relit, sans rien écrire.
- `/page retour` : liste les anciens textes gardés ici ; `/page retour N` prépare le retour du N.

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
    stage = _stage(project, plan["stage"])
    aside = _set_aside(plan, github_pr.inventory(stage))
    made = github_pr.make_plan(repo=plan["repo"], base="main", base_sha=plan["sha"],
                               branch=plan["branch"], changes=stage, allow_workflows=False,
                               only=plan.get("only"), disclosed=plan.get("disclose"))
    known = {item["path"]: item["sha256"] for item in made["files"]}
    files = github_pr.collect_files(stage, only=plan.get("only"))
    contents = dict(files)
    base, note = change_missions.publication_base(
        project, plan["repo"], plan["sha"], plan["stage"], files)
    rows = ["Comparaison complète avec la copie du dépôt à ce commit (**−** retiré, **+** ajouté, "
            "· inchangé).  " if base is not None else
            "Contenu complet. Un fichier du même nom dans le dépôt serait remplacé dans la "
            "proposition.  ", *([note + "  "] if note else [])]
    rows += [f"⚠ **Non envoyé** : {exact(name)} · {exact(why)}.  " for name, why in aside.items()]
    links = change_publications.draft_links(project, plan["repo"], plan["sha"], [
        (item["path"], item["sha256"]) for item in made["files"]])
    if links is None:
        change_publications.guard_places(project, [
            change_publications.github_place(plan["repo"], name) for name in contents])
    else:
        links["base"] = {
            change_publications.github_place(plan["repo"], name): base.identity(name)
            if base is not None and name in base.sizes else None for name in contents}
        rows.append(f"Suivi dans le dossier `{links['dossier']}`, "
                    + ", ".join(sorted({row["item"] for row in links["rows"]}))
                    + ". Cette PR ne sera « vérifiée » qu'après ta fusion et une relecture.  ")
    rows += [f"⚠ {exact(text)}  " for name in contents
             if (text := change_publications.pair_warning(name, contents))]
    rows += _made_public(project, plan, files)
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
            "aside": aside, **({"links": links} if links else {}),
            "body": "\n\n".join([chat_github.DRAFT_BODY, *warning])}, rows


def _made_public(project: Path, plan: dict[str, Any], files: list[tuple[str, bytes]]) -> list[str]:
    """The agreement was checked: its words are shown again, just before the code."""
    if "disclose" not in plan:
        return []
    found = private_texts.passages(project, plan["repo"], plan["sha"], files)
    return ["⚠ **Textes Notion privés que cette PR rend publics, avec ton accord écrit** :  ",
            *(f"> {exact(name)} : {exact(text)}  " for name, texts in found.items()
              for text in texts)]


def _passages(project: Path, plan: dict[str, Any], command: str) -> str:
    """What a draft would reveal. Offline, prepares nothing and gives no code."""
    if plan["kind"] == "github-livrables":
        stage = _stage(project, plan["stage"])
    else:
        stage = project_work_pr._directory(project, plan["milestone"])
    files = github_pr.collect_files(stage, only=plan.get("only"))
    found = private_texts.passages(project, plan["repo"], plan["sha"], files)
    if not found:
        return ("Aucun passage reconnu. Une reformulation ne se reconnaît pas : relis quand même "
                "l'aperçu complet.")
    word = private_texts.MARK + private_texts.agreement(
        project, plan["repo"], plan["sha"], files, found)
    return "\n".join([
        "**Textes Notion privés présents dans cette PR** :", "",
        *(f"- {exact(name)} : « {exact(text)} »" for name, texts in found.items()
          for text in texts), "",
        "Le plus sûr : retire-les des fichiers. Si tu veux vraiment les rendre publics, tape la "
        "commande ainsi ; elle montrera tout, puis demandera encore un code :", "",
        f"```\n/{command} {word}\n```", "",
        "Ce mot ne vaut que pour ces passages, ces fichiers et ce commit."])


def _stage(project: Path, label: str) -> Path:
    """``deliverables/<task>``; for a mission, also the diagrams it was asked to redo."""
    if not label.startswith("diagrams/") or change_missions.load(project) is None:
        return chat_github._stage(project, label)
    if chat_github.STAGING.fullmatch("deliverables/" + label.removeprefix("diagrams/")) is None \
            or ".." in label or label.endswith("."):
        raise ValueError("dossier diagrams/tache attendu")
    folder = project / label
    assert_no_symlinks(project / "diagrams", label="schémas")
    if not folder.is_dir():
        raise ValueError("dossier de schémas absent")
    return folder


def _set_aside(plan: dict[str, Any], found: dict[str, str | None]) -> dict[str, str]:
    """What stays here, with the reason. A folder that mixes both asks for a written choice."""
    only = plan.get("only")
    refused = {name: why for name, why in found.items() if why is not None}
    if only is None:
        if refused:
            sendable = [name for name in found if name not in refused]
            raise ValueError(
                "ce dossier contient des fichiers qu'une PR ne peut pas porter : "
                + " ; ".join(f"{name} ({why})" for name, why in refused.items())
                + ". Ils se placent à la main." + (
                    " Pour proposer les autres seulement, ajoute leurs noms à la fin de la "
                    f"commande : {','.join(sendable)}" if sendable else ""))
        return {}
    for name in only:
        if (other := change_publications.pair_of(name)) in found and other not in only:
            raise ValueError(f"{name} et {other} vont ensemble : choisis les deux, ou aucun")
    return {name: why or "non choisi" for name, why in found.items() if name not in only}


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
                                plan["milestone"], plan["paths"], plan.get("disclose"))
    original = project_work_pr._linked(project, plan["repo"], plan["sha"])
    known = {item["path"]: item for item in made["files"]}
    rows = ["Comparaison complète avec la copie du dépôt gardée dans le projet "
            "(**−** retiré, **+** ajouté, · inchangé).  "]
    stage = project_work_pr._directory(project, plan["milestone"])
    rows += _made_public(project, plan, github_pr.collect_files(stage))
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
    change_publications.guard_places(project, [
        change_publications.github_place(plan["repo"], item["path"]) for item in made["files"]])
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
    more: dict[str, Any] = {}
    if view.get("dossier"):
        links = change_publications.block_links(project, view["dossier"], view["item"],
                                                saved["page_id"], saved["block_id"], view["new"])
        place = links["rows"][0]["to"]
        more = {"links": {**links, "base": {place: change_publications.digest(view["old"])}}}
        rows.append(f"Suivi dans le dossier `{view['dossier']}`, {view['item']}.  ")
    elif follower := change_publications.tracked_block(project, saved["block_id"]):
        raise ValueError(f"ce bloc est suivi par {' '.join(follower)} : ajoute "
                         f"`pour {' '.join(follower)}` après le lien dans `/page modifier`")
    rows += ["", "L'ancien texte est gardé en privé sur ce PC avant l'envoi (`/page retour`). "
             "Notion ne permet pas d'écriture conditionnelle : ne modifie pas la page pendant "
             "l'envoi.  "]
    return {"file": file, "manifest": digest, "page": saved["page_id"],
            "block": saved["block_id"], "old": view["old"], "new": view["new"], **more}, rows


def _import(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    if read_json(project / "project.json").get("status") != "INTAKE_READY":
        raise ValueError("les sources de ce projet sont figées : créez un nouveau projet")
    return {}, []


def _refresh(runtime: Path, project: Path, plan: dict[str, Any]
             ) -> tuple[dict[str, Any], list[str]]:
    if change_missions.load(project) is not None:
        raise ValueError("une mission garde sa référence : actualise le projet de référence")
    known = change_dossier._latest_reference(project, plan["repo"])["commit"]
    if known == plan.get("sha"):
        raise ValueError(f"ce commit est déjà la dernière référence gardée ({known})")
    report = change_dossier.status(project)
    seen = (report["repositories"].get(plan["repo"], {}).get("remote") or {}).get("github")
    rows = [f"- Dernière référence gardée : {known}"
            + (f", lue le {exact(str(seen.get('at'))[:16])}" if isinstance(seen, dict) else "")
            + ". Elle peut être ancienne : GitHub n'est pas surveillé.  "]
    if "sha" not in plan:
        rows.append("- Commit à lire : le dernier de la branche principale, relevé pendant cette "
                    "lecture et gardé avec son SHA complet.  ")
    for row in report["dossiers"]:
        if row["closed"] is None and row["repository"] == plan["repo"]:
            rows.append(f"- Dossier ouvert : `{row['id']}`. Il suivra ce commit ; ses décisions "
                        "encore valables sont gardées.  ")
    rows += ["- Les missions en cours gardent leur commit : leur résultat est comparé au nouveau. "
             "Une PR préparée avant demande un nouvel aperçu et un nouveau code.  ",
             "- Une PR envoyée d'ici est relue aussi : un texte identique ne prouve pas sa fusion.  ",
             f"- Limites : textes seulement, {source_connectors.MAX_FILES} fichiers au plus, même "
             "périmètre que la première lecture. Ce qui n'est pas lu est nommé.  "]
    return {}, rows


def _verify(runtime: Path, project: Path, plan: dict[str, Any]
            ) -> tuple[dict[str, Any], list[str]]:
    kind = plan["kind"].split("-")[0]
    if "dossier" not in plan:
        return {}, [f"- Texte attendu : celui du dernier envoi, SHA-256 {_sent(project, plan)}  "]
    _reference, rows = change_publications.rows_to_check(
        project, plan["dossier"], plan["item"], kind)
    return {}, [f"- À relire : {exact(row['to'])} · {row['state']}  " for row in rows]


def _follow(runtime: Path, project: Path, plan: dict[str, Any]
            ) -> tuple[dict[str, Any], list[str]]:
    change_publications.line_context(project, plan["dossier"], plan["item"])
    return {}, ["- Le texte lu reste sur ce PC, en accès privé.  "]


def _sent(project: Path, plan: dict[str, Any]) -> str:
    """What the last sending to this block was meant to write."""
    for item in _receipts(project):
        if item.get("block") == plan["block"] and item.get("expected_sha256"):
            return str(item["expected_sha256"])
    raise ValueError("aucun envoi connu vers ce bloc dans ce projet")


def _question(runtime: Path, project: Path, plan: dict[str, Any]
              ) -> tuple[dict[str, Any], list[str]]:
    if "dossier" in plan:
        change_publications.block_links(project, plan["dossier"], plan["item"], plan["page"],
                                        plan["block"], plan["text"])
    elif follower := change_publications.tracked_block(project, plan["block"]):
        raise ValueError(f"ce bloc est suivi par {' '.join(follower)} : ajoute "
                         f"`pour {' '.join(follower)}` après le lien")
    return {}, ["**Nouveau texte proposé** :  ", *_rows(notion_write._text(plan["text"]))]


# Kind -> (action, title, tokens required, tokens used when present, builder).
Builder = Callable[[Path, Path, dict[str, Any]], tuple[dict[str, Any], list[str]]]
KINDS: dict[str, tuple[str, str, tuple[str, ...], tuple[str, ...], Builder]] = {
    "github-lire": (READ, "Lire un dépôt GitHub", (), ("github-lecture",), _import),
    "github-livrables": (WRITE, "PR brouillon des livrables", ("github-ecriture",), (),
                         _deliverables),
    "github-travail": (WRITE, "PR brouillon du jalon", ("github-ecriture",), (), _work),
    "github-actualiser": (READ, "Actualiser un dépôt GitHub", (), ("github-lecture",), _refresh),
    "github-verifier": (READ, "Relire une publication GitHub", (), ("github-lecture",), _verify),
    "notion-verifier": (READ, "Relire une publication Notion", ("notion-lecture",), (), _verify),
    "notion-suivre": (READ, "Suivre un bloc Notion", ("notion-lecture",), (), _follow),
    "notion-lire": (READ, "Lire une page Notion", ("notion-lecture",), (), _import),
    "notion-comparer": (READ, "Lire un bloc Notion pour le comparer", ("notion-lecture",), (),
                        _question),
    "notion-modifier": (WRITE, "Remplacer un bloc Notion",
                        ("notion-lecture", "notion-ecriture"), (), _edit),
}
NAMES = {"repo": "Dépôt", "sha": "Commit", "branch": "Nouvelle branche", "stage": "Dossier",
         "paths": "Périmètre déclaré", "milestone": "Jalon", "only": "Fichiers choisis",
         "disclose": "Accord de rendre public",
         "dossier": "Dossier de changement", "item": "Ligne",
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
    rows += [f"- {label} : " + exact(", ".join(full[name]) if name in ("paths", "only")
                                     else str(full[name]))
             for name, label in NAMES.items() if name in full]
    if action == WRITE and plan["kind"].startswith("github"):
        rows += ["- Base : main", "- État : brouillon, à relire sur GitHub. Aucune fusion.",
                 "- Tout le monde pourra lire ce contenu si le dépôt est public.",
                 "- Les fichiers sont envoyés sans droit d'exécution : un script qui l'avait le "
                 "perd."]
        if source_connectors._local_only(project):
            rows.append("- ⚠ Ce projet contient des **notes Notion personnelles**, réservées à "
                        "ce PC. Les passages reconnus sont refusés ; une reformulation ne se "
                        "reconnaît pas : relisez.")
    last = next((r for r in _receipts(project) if r.get("target") == _target(plan)), None)
    if action == WRITE and last is not None and last.get("state") != "DONE":
        rows.append("- ⚠ Une tentative précédente sur cette cible n'a pas abouti : **contrôlez "
                    "d'abord à distance**.")
    return full, digest, [*rows, "", *content] if content else rows


def _target(plan: dict[str, Any]) -> str:
    names = ("kind", "repo", "sha", "branch", "page", "block", "dossier", "item")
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
    if "links" in full:
        change_publications.prepare(project, full, full["links"]["base"])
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
    with contextlib.suppress(OSError, ValueError):  # unreadable: the guards refuse by themselves
        change_publications.recover(change_publications.reference_of(project)[0])
    page, matched = "", _PAGE.fullmatch(args)
    if matched and not args.startswith("modifier"):
        args, page = matched.group(1), matched.group(2)
    first, _, text = args.partition("\n")
    words = first.split()
    only_passages = op == "depot" and words[0] == "passages"
    if only_passages:
        words = words[1:]
        if not words or words[0] not in ("livrables", "travail"):
            raise ValueError("usage : `/depot passages` suivi de la commande `livrables` ou "
                             "`travail` complète")
    name, rest = words[0], words[1:]
    plan: dict[str, Any] = {"kind": f"{SERVICES[op]}-{name}"}
    if name in ("livrables", "travail") and op == "depot" and rest \
            and rest[-1].startswith(private_texts.MARK):
        plan["disclose"] = rest.pop().removeprefix(private_texts.MARK)
    if text and name != "modifier":
        raise ValueError(f"une seule ligne attendue : `/{op}` montre l'usage")
    if plan["kind"] == "notion-relire" and not rest:
        view = _waiting(runtime, project)
        plan = {"kind": "notion-modifier", "page": view["page"], "block": view["block"]}
    elif plan["kind"] == "notion-modifier" and rest:
        rest, line = _for_line(rest)
        target, block = _notion_ids(rest, block=True)
        plan = {"kind": "notion-comparer", "page": target, "block": block, "text": text, **line}
    elif plan["kind"] == "notion-suivre" and len(rest) in (3, 4):
        target, block = _notion_ids(rest[:-2], block=True)
        plan |= {"page": target, "block": block, "dossier": rest[-2], "item": rest[-1]}
    elif plan["kind"] == "notion-verifier" and len(rest) == 1 and rest[0].startswith("https:"):
        plan |= dict(zip(("page", "block"), _notion_ids(rest, block=True), strict=True))
    elif name == "verifier" and len(rest) == 2:
        plan |= {"dossier": rest[0], "item": rest[1]}
    elif plan["kind"] == "notion-retour" and len(rest) <= 1:
        kept = _returnable(project)
        if not rest:
            return _kept_list(kept)
        if not rest[0].isdigit() or not 1 <= int(rest[0]) <= len(kept):
            raise ValueError("numéro inconnu : `/page retour` liste les textes gardés")
        old = kept[int(rest[0]) - 1]
        plan = {"kind": "notion-comparer", "page": old["page"], "block": old["block"],
                "text": old["text"]}
        if follower := change_publications.tracked_block(project, old["block"]):
            plan |= dict(zip(("dossier", "item"), follower, strict=True))
    elif plan["kind"] == "github-actualiser" and len(rest) in (1, 2):
        plan |= {"repo": source_connectors._safe_repo(rest[0]),
                 **({"sha": source_connectors._safe_sha(rest[1])} if len(rest) == 2 else {})}
    elif plan["kind"] == "notion-lire" and rest:
        plan["page"] = _notion_ids(rest, block=False)[0]
    elif plan["kind"] == "github-lire" and len(rest) in (2, 3):
        plan |= {"repo": source_connectors._safe_repo(rest[0]),
                 "sha": source_connectors._safe_sha(rest[1]),
                 **({"paths": source_connectors.selection(rest[2].split(","))}
                    if len(rest) == 3 else {})}
    elif plan["kind"] == "github-livrables" and len(rest) in (4, 5):
        plan |= dict(zip(("repo", "sha", "branch", "stage"), rest[:4], strict=True))
        if len(rest) == 5:
            plan["only"] = sorted({source_connectors._safe_path(path).as_posix()
                                   for path in rest[4].split(",")})
    elif plan["kind"] == "github-travail" and len(rest) == 5:
        plan |= {**dict(zip(("repo", "sha", "branch", "milestone"), rest[:4], strict=True)),
                 "paths": sorted(rest[4].split(","))}
    else:
        raise ValueError(f"commande incomplète ou inconnue : `/{op}` montre l'usage")
    if only_passages:
        return _passages(project, plan, f"{op} {name} {' '.join(rest)}")
    return _offer(runtime, project, plan, f"{op} {' '.join(words)}", page)


def _for_line(rest: list[str]) -> tuple[list[str], dict[str, str]]:
    """``… pour DOSSIER LIGNE``: the line of the dossier that this change serves."""
    if len(rest) >= 3 and rest[-3] == "pour":
        return rest[:-3], {"dossier": rest[-2], "item": rest[-1]}
    return rest, {}


def _returnable(project: Path) -> list[dict[str, Any]]:
    """Texts replaced from here, the most recent first. A refused sending replaced nothing."""
    reference, _request = change_publications.reference_of(project)
    refused = {item.get("kept") for item in _receipts(project) if item.get("certain") is True}
    return [row for row in reversed(change_publications.kept_texts(reference))
            if row["why"] == "avant envoi" and row["file"] not in refused]


def _kept_list(kept: list[dict[str, Any]]) -> str:
    if not kept:
        return "Aucun ancien texte Notion gardé dans ce projet."
    return "\n".join([
        "Anciens textes gardés sur ce PC, du plus récent au plus ancien :", *(
            f"{number}. {row['at'][:16]} · bloc {row['block']} · {exact(row['text'][:80])}"
            for number, row in enumerate(kept[:MAX_LISTED], 1)), "",
        "`/page retour N` relit le bloc et prépare le retour de ce texte. Rien n'est écrit sans "
        "l'aperçu complet et un nouveau code."])


# ------------------------------------------------------- the approved operation, once

@contextlib.contextmanager
def _unsent() -> Iterator[None]:
    """A failure in here happened before anything left this PC."""
    try:
        yield
    except (OSError, ValueError) as exc:
        exc.certain = True  # type: ignore[union-attr]
        raise


def _refreshed(runtime: Path, project: Path, plan: dict[str, Any]) -> str:
    """One approved reading: the new copy, its differences, then the local analysis."""
    repository = plan["repo"]
    commit = plan.get("sha") or source_connectors.main_commit(repository)
    known = change_dossier._latest_reference(project, repository)["commit"]
    if commit == known:
        change_publications.confirm_remote(project, repository, commit)
        return " ; ".join([
            f"aucun nouveau commit : {commit} est toujours le dernier de la branche principale",
            *change_publications.confirm_merges(project, repository)])
    done = github_refresh.refresh(runtime, project.name, repository, commit, apply=True,
                                  by_code=True)
    kinds = {"added": "ajouté(s)", "modified": "modifié(s)", "removed": "supprimé(s)"}
    counts = {kind: sum(row["change"] == kind for row in done["changes"]) for kind in kinds}
    seen = change_publications.confirm_merges(project, repository)
    analysis = done["change_analysis"]
    text = (f"nouvelle référence {commit} (avant : {known}) : "
            + (", ".join(f"{count} {kinds[kind]}" for kind, count in counts.items() if count)
               or "aucune différence")
            + f" ; {done['skipped']} fichier(s) non lu(s) ; ")
    if analysis["status"] == "ERROR":
        return (text + f"copie gardée, analyse à reprendre ({analysis.get('reason')}) : "
                "`/changement reprendre`")
    label = change_dossier.RESULTS.get(analysis["status"], analysis["status"])
    return text + label.lower() + (
        f", dossier {analysis['dossier_id']}" if analysis.get("dossier_id") else "") \
        + "".join(f" ; {row}" for row in seen) + " ; `/changement` montre la suite"


def _send(repo: Path, runtime: Path, project: Path, plan: dict[str, Any], *,
          kept: str = "") -> tuple[str, dict[str, Any]]:
    """The result in words, and what must be remembered to find it again on the service."""
    kind = plan["kind"]
    if kind == "github-actualiser":  # takes the worker lock itself
        return _refreshed(runtime, project, plan), {}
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
        return text, {}
    if kind == "github-travail":  # takes the worker lock itself
        return _draft(project_work_pr.publish(
            runtime, project.name, plan["repo"], plan["sha"], plan["branch"], plan["milestone"],
            plan["paths"], approve_repo=plan["repo"], approve_sha256=plan["approval"],
            title=plan["title"], body=plan["body"], disclosed=plan.get("disclose")))
    with contextlib.ExitStack() as held:
        with _unsent():
            held.enter_context(worker_lock(runtime))
        if kind == "github-livrables":
            with _unsent():
                stage = _stage(project, plan["stage"])
                change_missions.publication_base(  # the dossier may have moved since the preview
                    project, plan["repo"], plan["sha"], plan["stage"],
                    github_pr.collect_files(stage, only=plan.get("only")))
            return _draft(github_pr.publish_draft(
                repo=plan["repo"], base="main", base_sha=plan["sha"], branch=plan["branch"],
                changes=stage, title=plan["title"],
                body=plan["body"], approve_repo=plan["repo"],
                approve_manifest=plan["manifest"], only=plan.get("only"),
                disclosed=plan.get("disclose")))
        if kind == "notion-comparer":
            return _compare(runtime, project, plan), {}
        if kind == "notion-modifier":
            done = notion_write.apply(
                _folder(runtime) / plan["file"], plan["page"], plan["manifest"])
            return (f"bloc {plan['block']} remplacé, puis relu à l'identique",
                    {"last_edited_time": done["last_edited_time"]})
        if kind == "notion-suivre":
            return change_publications.follow(project, plan["dossier"], plan["item"],
                                              plan["page"], plan["block"]), {}
        if name := {"github-verifier": "github", "notion-verifier": "notion"}.get(kind):
            if "dossier" not in plan:
                return _reread(project, plan), {}
            return change_publications.check(project, plan["dossier"], plan["item"], name), {}
    raise ValueError("opération distante inconnue")


def _draft(done: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return str(done["url"]), {"url": done["url"], "branch": done.get("branch"),
                              "commit": done.get("commit_sha")}


def _reread(project: Path, plan: dict[str, Any]) -> str:
    """An ordinary change, outside any dossier: read the block and say which text is there."""
    expected = _sent(project, plan)
    _block, _kind, text = notion_write._block(plan["page"], plan["block"])
    if change_publications.digest(text) == expected:
        return "vérifié : le bloc contient exactement le texte approuvé, rien n'est à renvoyer"
    return ("le bloc ne contient pas le texte approuvé : regarde la page dans Notion avant de "
            "préparer une nouvelle modification")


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
        "old": old, "new": plan["text"],
        **{name: plan[name] for name in ("dossier", "item") if name in plan}})
    path.chmod(0o600)
    return "comparaison prête : /page relire la montre et donne le code qui écrit"


def perform(repo: Path, runtime: Path, project: Path, action: str, code: str) -> str:
    """In the detached process: spend the code, check everything again, then act once."""
    with change_publications.operation(runtime) as free:
        if not free:
            raise ValueError("une autre opération distante est en cours : le code n'est pas utilisé")
        return _once(repo, runtime, project, action, code)


def _spend(runtime: Path, project: Path, action: str, code: str) -> chat_approvals.Pending:
    """The code dies here in every case. What it covered is built and compared again."""
    asked: dict[str, Any] = {}

    def current(item: chat_approvals.Pending) -> str:
        asked.update(item.payload or {})
        return _build(runtime, project, _asked(item.payload))[1]

    def outdated(reason: str) -> None:
        if "links" in asked:
            with contextlib.suppress(OSError, ValueError):  # the refusal itself is what matters
                change_publications.stop(project, asked, reason, certain=True,
                                         state=change_publications.OBSOLETE)

    try:
        outcome = chat_approvals.consume(runtime, project.name, action, code, current)
    except (OSError, ValueError) as exc:
        outdated("code refusé : " + failure_message(exc))
        raise
    if not outcome.ok or outcome.pending is None or outcome.pending.payload is None:
        reason = REFUSALS.get(outcome.reason, "confirmation refusée")
        outdated("code refusé : " + reason)
        raise ValueError(reason)
    if "links" in outcome.pending.payload:
        change_publications.approve(project, outcome.pending.payload, outcome.pending.digest)
    return outcome.pending


def _once(repo: Path, runtime: Path, project: Path, action: str, code: str) -> str:
    with worker_lock(runtime):  # when busy, the code is not spent
        pending = _spend(runtime, project, action, code)
    plan = pending.payload or {}
    linked = "links" in plan
    _action, title, required, optional, _builder = KINDS[plan["kind"]]
    receipt: dict[str, Any] = {"target": pending.target, "title": title, "at": now(),
                               "approved_sha256": pending.digest}
    if plan["kind"] == "notion-modifier":
        receipt |= {"block": plan["block"],
                    "expected_sha256": change_publications.digest(plan["new"])}
    if "disclose" in plan:
        receipt["disclosed"] = plan["disclose"]
    folder = project / RECEIPTS
    if folder.is_symlink():
        raise ValueError("reçus : dossier lié refusé")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{re.sub(r'[^0-9]', '', now())[:20]}-{secrets.token_hex(4)}.json"

    def record(state: str, result: str = "", **more: Any) -> None:
        write_json(path, {**receipt, "state": state, "result": result[:600], **more})
        path.chmod(0o600)

    def follow(reason: str, certain: bool, remote: dict[str, Any] | None = None) -> None:
        if linked:  # when it cannot be written, the next look reads the receipt instead
            with contextlib.suppress(OSError, ValueError):
                change_publications.stop(project, plan, reason, certain=certain, facts=remote)

    where = "GitHub" if plan["kind"].startswith("github") else "Notion"
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(remote_tokens.holding(runtime, required, optional))
            if plan["kind"] == "notion-modifier":
                receipt["kept"] = _keep_previous(project, plan)
        except (OSError, ValueError) as exc:
            follow("rien n'a été envoyé : " + failure_message(exc), True)
            raise
        record("ATTEMPTED")
        try:
            if linked:  # a step that cannot be written forbids the sending
                with _unsent():
                    change_publications.attempt(project, plan, path.relative_to(project).as_posix())
            text, facts = _send(repo, runtime, project, plan)
            result = remote_tokens.clean(text)
        except Exception as exc:
            reason = remote_tokens.clean(failure_message(exc))
            certain = bool(getattr(exc, "certain", False))
            remote = getattr(exc, "remote", None)
            record("STOPPED", reason, certain=certain, **({"remote": remote} if remote else {}))
            follow(reason, certain, remote)
            after = ""
            if action == WRITE:
                after = (f" : rien n'a changé sur {where}, un nouvel aperçu est possible"
                         if linked and certain else
                         f" : contrôlez {where} avant de recommencer")
            raise ValueError(f"{reason}. Rien n'est relancé{after}") from None
        try:
            record("DONE", result, **({"remote": facts} if facts else {}))
        except OSError:  # done, but its receipt still says "unknown end"
            raise ValueError(f"opération faite ({result}), mais son reçu n'a pas pu être écrit : "
                             f"contrôlez {where} avant de recommencer") from None
        if linked:
            try:
                change_publications.finish(project, plan, result, facts)
            except (OSError, ValueError) as exc:
                raise ValueError(
                    f"opération faite ({result}), mais le dossier n'a pas pu l'écrire "
                    f"({failure_message(exc)}). Rien n'est à renvoyer : `/changement reprendre`"
                ) from None
    return result


def _keep_previous(project: Path, plan: dict[str, Any]) -> str:
    """Notion gives no way back from here: the words to be replaced are kept first."""
    reference, _request = change_publications.reference_of(project)
    line = {name: (plan.get("links") or {}).get(name) for name in ("dossier",)}
    return change_publications.keep_text(
        reference, plan["page"], plan["block"], plan["old"], "relu juste avant l'envoi",
        "avant envoi", operation="remplacement d'un bloc", new_sha256=change_publications.digest(
            plan["new"]), **line).name


def _asked(payload: dict[str, Any] | None) -> dict[str, Any]:
    """What the person asked, without what the preparation had added to it."""
    asked = ("kind", "repo", "sha", "branch", "stage", "milestone", "paths", "page", "block",
             "text", "only", "disclose", "dossier", "item")
    return {name: payload[name] for name in asked if name in payload} if payload else {}
