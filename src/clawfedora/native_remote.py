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
    project_path,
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
TOGETHER, MAX_TOGETHER = "ensemble", 5  # destinations covered by one code, at most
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
- `/depot ensemble DOSSIER` : liste ce qui peut partir ensemble. `/depot ensemble DOSSIER
  LIGNE,LIGNE:page` : montre tout, PR et blocs Notion, puis donne un seul code pour cinq
  destinations au plus. `:depot` ou `:page` ne garde qu'un côté de la ligne.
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


def _view(project: str, block: str) -> str:
    return f"{project}.{block}.view.json"


def _waiting(runtime: Path, project: Path, block: str | None = None) -> dict[str, Any]:
    """The last Notion comparison of this exact project, or its last one for this block."""
    path = _folder(runtime) / f"{project.name}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("aucune modification Notion préparée : `/page modifier`")
    view = read_json(path)
    if block is not None and view.get("block") != block:
        path = path.with_name(_view(project.name, block))
        if path.is_symlink() or not path.is_file():
            raise ValueError("aucune modification préparée pour ce bloc : `/page modifier`")
        view = read_json(path)
    if view.get("created_at") != read_json(project / "project.json").get("created_at"):
        raise ValueError("aucune modification Notion préparée pour ce projet")
    return view


def _edit(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    view = _waiting(runtime, project, plan["block"])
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
            or saved["new_text"] != view["new"] or saved["page_id"] != view["page"]
            or saved["block_id"] != view["block"]):
        raise ValueError("aperçu Notion altéré : préparez-en un nouveau")
    rows = ["**Texte actuel** :  ", *_rows(view["old"]), "", "**Texte qui le remplacera** :  ",
            *_rows(view["new"])]
    more: dict[str, Any] = {}
    if view.get("dossier"):
        links = change_publications.block_links(project, view["dossier"], view["item"],
                                                saved["page_id"], saved["block_id"], view["new"])
        if view.get("basis") != change_publications.line_basis(
                project, view["dossier"], view["item"]):
            raise ValueError("les sources de cette ligne ont changé depuis la préparation de ce "
                             "texte : relis-le et refais `/page modifier`")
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


# ----------------------------------------------------- several destinations, one code

def _drafts(runtime: Path, reference: Path, dossier: dict[str, Any], item: dict[str, Any]
            ) -> tuple[list[dict[str, Any]], list[str]]:
    """The draft this line still needs, and what stays out of the common code, with its reason."""
    state, name = change_dossier.effective_state(item), item["id"]
    if state != "PROPOSE":
        return [], [f"{name}, dépôt : ligne {state}, aucune proposition à envoyer"]
    decision, repository = item["decision"], dossier["source"]["repository"]
    mission = project_path(runtime, str(decision["mission"]))
    stages: dict[str, dict[str, str]] = {}
    for row in decision["proposal"]["files"]:
        if place := row.get("destination"):
            stages.setdefault(row["path"].removesuffix("/" + place), {})[place] = row["sha256"]
    if not stages:
        return [], [f"{name}, dépôt : liste de changements, à reporter à la main"]
    if decision["proposal"]["replacement"] != change_missions.SIMPLE:
        return [], [f"{name}, dépôt : document personnel ou retouché, à approuver seul avec "
                    "`/depot livrables` dans la conversation de sa mission"]
    sha = change_dossier._latest_reference(reference, repository)["commit"]
    ready, left = [], []
    for stage, files in stages.items():
        rows = [change_publications.find(item, change_publications.github_place(repository, path))
                for path in files]
        try:
            for row, expected in zip(rows, files.values(), strict=True):
                change_publications.guard(row, expected)
        except change_publications.PublicationStateError as exc:
            left.append(f"{name}, dépôt : {exc}")
            continue
        # A new branch for each new attempt, the same one while a preview is read page by page.
        tried = [sum(event["to"] == change_publications.ATTEMPTED for event in row["history"])
                 for row in rows if row]
        tried = [count for count in tried if count]
        seed = hashlib.sha256(json.dumps(
            [reference.name, dossier["id"], name, stage, sha, files, tried]).encode()).hexdigest()
        slug = re.sub(r"[^a-z0-9]+", "-", f"{dossier['id']}-{name}".casefold()).strip("-")[-40:]
        found = github_pr.inventory(_stage(mission, stage))
        mixed = set(found) != set(files) or any(found.values())
        ready.append({"project": mission.name, "kind": "github-livrables", "repo": repository,
                      "sha": sha, "branch": f"atelier/ens-{slug}-{seed[:10]}", "stage": stage,
                      **({"only": sorted(files)} if mixed else {})})
    return ready, left


def _blocks(runtime: Path, reference: Path, dossier: dict[str, Any], item: dict[str, Any]
            ) -> tuple[list[dict[str, Any]], list[str]]:
    """The Notion comparisons already read for this line and still usable."""
    folder, name = _folder(runtime), item["id"]
    views: dict[str, tuple[Path, dict[str, Any]]] = {}
    for path in sorted(folder.glob("*.view.json")):
        with contextlib.suppress(OSError, ValueError, KeyError):
            view = read_json(path)
            if (view.get("dossier"), view.get("item")) != (dossier["id"], name):
                continue
            holder = project_path(runtime, str(view["project"]))
            if change_publications.reference_of(holder)[0] == reference and (
                    view["block"] not in views or views[view["block"]][1]["at"] < view["at"]):
                views[view["block"]] = holder, _waiting(runtime, holder, view["block"])
    ready, left = [], []
    again = f"relis le bloc avec `/page modifier <lien> pour {dossier['id']} {name}`"
    for block, (holder, view) in views.items():
        row = change_publications.find(
            item, change_publications.notion_place(view["page"], block))
        label = f"{name}, page, bloc {block[:8]}"
        try:
            change_publications.block_links(holder, dossier["id"], name, view["page"], block,
                                            view["new"])
        except change_publications.PublicationStateError as exc:
            left.append(f"{label} : {exc}")
            continue
        if os.path.lexists(folder / (view["file"] + ".attempted.json")) or (
                row is not None and row["at"] >= view["at"] and row["state"] in {
                    change_publications.FAILED, change_publications.OBSOLETE,
                    change_publications.REFUSED, change_publications.VERIFIED}):
            left.append(f"{label} : ce texte a déjà servi, a été refusé ou n'est plus valable ; "
                        f"{again}")
        elif _expired(folder / view["file"]):
            left.append(f"{label} : comparaison trop ancienne ; {again}")
        elif view.get("basis") != change_publications.basis_sha256(item):
            left.append(f"{label} : les sources ont changé depuis la préparation de ce texte ; "
                        f"{again}")
        elif not _ours(reference, holder, view):
            left.append(f"{label} : rien ne prouve que le texte actuel vient d'ici, ou il a été "
                        f"retouché. À approuver seul : {again}, puis `/page relire`")
        else:
            ready.append({"project": holder.name, "kind": "notion-modifier",
                          "page": view["page"], "block": block})
    if not views and any(row.get("kind") == change_publications.NOTION
                         and row["state"] != change_publications.VERIFIED
                         for row in item.get("destinations", [])):
        left.append(f"{name}, page : aucun texte prêt ; {again}")
    return ready, left


def _expired(path: Path) -> bool:
    try:
        notion_write._require_fresh_plan(notion_write._load(path).get("created_at"))
    except (OSError, ValueError):
        return True
    return False


def _ours(reference: Path, holder: Path, view: dict[str, Any]) -> bool:
    """The block still holds exactly what was last written from here. Without that proof it may
    be a person's text: like a document of unknown origin, it is approved alone."""
    sent = [row for project in {reference, holder} for row in _receipts(project)
            if row.get("block") == view["block"] and row.get("state") == "DONE"
            and row.get("expected_sha256")]
    return bool(sent) and max(sent, key=lambda row: str(row["at"]))["expected_sha256"] \
        == change_publications.digest(view["old"])


def _together(runtime: Path, project: Path, rest: list[str]) -> dict[str, Any] | str:
    """The list of what is ready, or the exact plan of the lines a person named."""
    if len(rest) not in (1, 2):
        raise ValueError("usage : `/depot ensemble DOSSIER`, puis `/depot ensemble DOSSIER "
                         "LIGNE,LIGNE:page`")
    reference, _request = change_publications.reference_of(project)
    if reference != project:
        raise ValueError("un ensemble se prépare dans la conversation du projet de référence "
                         f"`{reference.name}`")
    dossier = change_publications._open(reference, rest[0])
    sides = {"depot": _drafts, "page": _blocks}
    if len(rest) == 1:
        lines = [f"**Prêt à partir ensemble** · dossier `{dossier['id']}`", ""]
        for item in dossier["items"]:
            tried = [name for name, side in sides.items()
                     if change_dossier.effective_state(item) == "PROPOSE" or side is _blocks]
            for name in tried:
                ready, kept = sides[name](runtime, reference, dossier, item)
                lines += [f"- prêt : `{item['id']}:{name}` · {exact(item['target'])}" + (
                    f" · bloc {op['block'][:8]}" if "block" in op else "") for op in ready]
                lines += [f"- à part : {exact(text)}" for text in kept]
        if len(lines) == 2:
            lines.append("Rien n'est prêt.")
        return "\n".join([*lines, "", f"Choisis : `/depot ensemble {dossier['id']} "
                          "LIGNE,LIGNE:page`. Tout sera montré avant le code."])
    names = rest[1].split(",")
    if len(set(names)) != len(names) or any(
            name.partition(":")[0] in names for name in names if ":" in name):
        raise ValueError("une ligne est nommée deux fois")
    operations: list[dict[str, Any]] = []
    left: list[str] = []
    for word in names:
        name, colon, side = word.partition(":")
        if colon and side not in sides:
            raise ValueError("après la ligne : `:depot` ou `:page`")
        item = change_publications._line(dossier, name)
        for build in ([sides[side]] if colon else list(sides.values())):
            found, aside = build(runtime, reference, dossier, item)
            operations += found
            left += aside
    if not operations:
        raise ValueError("rien ne peut partir ensemble : " + " ; ".join(
            left or ["aucun texte prêt pour ces lignes"]))
    # Drafts first: they wait for a merge. A Notion page changes at once.
    operations.sort(key=lambda op: op["kind"] != "github-livrables")
    return {"kind": TOGETHER, "dossier": dossier["id"], "operations": operations, "left": left}


def _group(runtime: Path, project: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Every operation as it would be shown alone, one after the other, and nothing else."""
    rows, approved, places = [], [], []
    count = len(plan["operations"])
    for number, asked in enumerate(plan["operations"], 1):
        holder = project_path(runtime, str(asked["project"]))
        if asked["kind"] not in ("github-livrables", "notion-modifier") or "disclose" in asked:
            raise ValueError("cette opération s'approuve seule")
        full, digest, shown = _build(runtime, holder, _asked(asked))
        links = full.get("links")
        if links is None or links["dossier"] != plan["dossier"] \
                or change_publications.reference_of(holder)[0] != project:
            raise ValueError("une opération n'appartient pas à ce dossier")
        places += [row["to"] for row in links["rows"]]
        approved.append({"project": holder.name, "digest": digest, "plan": {
            name: full[name] for name in ("kind", "repo", "sha", "branch", "page", "block", "links")
            if name in full}})
        rows += ["", f"**━━ Envoi {number} sur {count} ━━**  ", *shown]
    if len(set(places)) != len(places):
        raise ValueError("une même destination apparaît deux fois")
    if len(places) > MAX_TOGETHER:
        raise ValueError(f"{len(places)} destinations, {MAX_TOGETHER} au plus par code : choisis "
                         "moins de lignes")
    head = [f"- Destination {number} : {exact(place)}  " for number, place in enumerate(places, 1)]
    head += [f"- ⚠ **Non compris dans cet accord** : {exact(text)}  " for text in plan["left"]]
    head += ["- Un seul code pour cette liste exacte. Les envois partent dans cet ordre, chacun "
             "une fois. Un échec n'annule pas ce qui est fait et ne relance rien.  "]
    if {op["kind"] for op in plan["operations"]} == {"github-livrables", "notion-modifier"}:
        head.append("- La page Notion change tout de suite ; la PR attend ta fusion.  ")
    return {"approved": approved}, [*head, *rows]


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
    # Its tokens are those of its operations, each opened for its own sending only.
    TOGETHER: (WRITE, "Publications approuvées ensemble", (), (), _group),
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
        raise ValueError("contenu trop long pour être relu en une fois : choisis moins de lignes"
                         if plan["kind"] == TOGETHER else
                         "contenu trop long pour être relu ici : réduisez-le, ou utilisez la "
                         "commande de publication du terminal")
    text, last = approval_view.page(rows, digest, page, command, sign="/")
    if not last:
        if plan["kind"] == "notion-comparer":  # its text is not typed again for each page
            raise ValueError("ce texte contient trop de caractères spéciaux pour être montré en "
                             "entier : simplifiez-le")
        return text
    action, title, required, optional, _builder = KINDS[plan["kind"]]
    for one in full.get("approved", []):
        required = tuple(dict.fromkeys((*required, *KINDS[one["plan"]["kind"]][2])))
    missing = [kind for kind in (*required, *optional)
               if (state := remote_tokens.state(runtime, kind)) != "présent"
               and not (kind in optional and state == "absent")]
    if missing:
        return (f"{text}\n\n**Aucun code** : jeton absent ou refusé ({', '.join(missing)}). "
                "Enregistrez-le dans un terminal : `scripts/linux/27_remote_tokens.sh set "
                f"{missing[0]}`.")
    prepared = [(project_path(runtime, one["project"]), one["plan"])
                for one in full.get("approved", [])]
    if "links" in full:
        prepared.append((project, full))
    for _holder, one in prepared:  # this very preview, never another one with the same words
        one["links"]["preparation"] = secrets.token_hex(32)
    # A code that cannot be given replaces no earlier preparation.
    pending = chat_approvals.issue(runtime, project.name, action, _target(plan), digest,
                                   title, payload=full)
    for holder, one in prepared:
        change_publications.prepare(holder, one, one["links"]["base"])
    alone = "ce seul ensemble" if plan["kind"] == TOGETHER else "cette seule opération"
    effect = ("Rien n'est encore envoyé." if action == WRITE else
              "Rien n'est encore lu. Cette lecture ne modifie rien à distance.")
    return (f"{text}\n\n{effect} Pour autoriser {alone}, tapez exactement "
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
    if name == TOGETHER and op == "depot":
        made = _together(runtime, project, rest)
        if isinstance(made, str):
            return made
        plan = made
    elif plan["kind"] == "notion-relire" and not rest:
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
    view: dict[str, Any] = {
        "project": project.name, "at": now(),
        "created_at": read_json(project / "project.json").get("created_at"), "file": file,
        "manifest": made["manifest_sha256"], "page": plan["page"], "block": plan["block"],
        "old": old, "new": plan["text"],
        **{name: plan[name] for name in ("dossier", "item") if name in plan}}
    if "dossier" in plan:
        view["basis"] = change_publications.line_basis(project, plan["dossier"], plan["item"])
    for place in (path, folder / _view(project.name, plan["block"])):
        if place.is_symlink():
            raise ValueError("aperçu lié refusé")
        write_json(place, view)
        place.chmod(0o600)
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
        if "approved" in asked:
            _each_still(runtime, asked)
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


def _each_still(runtime: Path, group: dict[str, Any]) -> None:
    """One operation that moved refuses the whole code; only this one loses its preparation."""
    for asked, one in zip(group["operations"], group["approved"], strict=True):
        _same(runtime, asked, one)


def _same(runtime: Path, asked: dict[str, Any], one: dict[str, Any]) -> dict[str, Any]:
    """The operation built again: exactly what was read and approved, or nothing."""
    holder = project_path(runtime, one["project"])
    try:
        full, digest, _rows_shown = _build(runtime, holder, _asked(asked))
        if digest != one["digest"]:
            raise ValueError(REFUSALS["changed"])
    except (OSError, ValueError) as exc:
        reason = failure_message(exc)
        with contextlib.suppress(OSError, ValueError):
            change_publications.stop(holder, one["plan"], "accord périmé : " + reason,
                                     certain=True, state=change_publications.OBSOLETE)
        raise ValueError(f"{_label(one)} : {reason}") from exc
    return full


def _label(one: dict[str, Any]) -> str:
    rows = one["plan"]["links"]["rows"]
    names = ", ".join(sorted({row["item"] for row in rows}))
    if "block" in one["plan"]:
        return f"{names} · bloc Notion {one['plan']['block'][:8]}"
    paths = [row["to"].split(":", 2)[2] for row in rows]
    return f"{names} · {paths[0]}" + (f" et {len(paths) - 1} autre(s)" if len(paths) > 1 else "")


def _all(repo: Path, runtime: Path, project: Path, group: dict[str, Any], digest: str) -> str:
    """One sending after the other. Each is checked again, approved, sent once and recorded
    alone: what fails neither undoes nor repeats anything."""
    change_publications.enroll(  # what cannot be written is not sent
        project, group["dossier"], [one["plan"] for one in group["approved"]], digest)
    said: list[str] = []
    failed: list[str] = []
    for asked, one in zip(group["operations"], group["approved"], strict=True):
        holder = project_path(runtime, one["project"])
        try:
            with worker_lock(runtime):
                full = _same(runtime, asked, one)
                change_publications.approve(holder, one["plan"], one["digest"])
            text = _execute(repo, runtime, holder, full, _target(full), one["digest"], digest)
        except Exception as exc:  # the next destinations are independent, and were approved too
            text = "non abouti : " + failure_message(exc)
            with contextlib.suppress(OSError, ValueError):  # only if it was not approved yet
                change_publications.stop(holder, one["plan"], text, certain=True,
                                         state=change_publications.OBSOLETE)
            failed.append(_label(one)[:60])
        said.append(f"{len(said) + 1}. {_label(one)[:80]} : {text[:150]}")
    with contextlib.suppress(OSError, ValueError):  # each row and receipt already says it
        change_publications.group_done(project, group["dossier"], digest, said)
    # The conversation may cut a long result: what failed comes first.
    head = f"{len(said) - len(failed)} envoi(s) sur {len(said)} fait(s)." + (
        f" Ensemble incomplet, rien n'est relancé. Non abouti : {' ; '.join(failed)}."
        if failed else "")
    text = "\n".join([head, f"État exact : `/changement destinations {group['dossier']}`", *said])
    if len(failed) == len(said):
        raise ValueError(text)
    return text


def _once(repo: Path, runtime: Path, project: Path, action: str, code: str) -> str:
    with worker_lock(runtime):  # when busy, the code is not spent
        pending = _spend(runtime, project, action, code)
    plan = pending.payload or {}
    if plan["kind"] == TOGETHER:
        return _all(repo, runtime, project, plan, pending.digest)
    return _execute(repo, runtime, project, plan, pending.target, pending.digest)


def _execute(repo: Path, runtime: Path, project: Path, plan: dict[str, Any], target: str,
             digest: str, group: str | None = None) -> str:
    """One approved operation, sent once, with its own token and its own receipt."""
    linked = "links" in plan
    action, title, required, optional, _builder = KINDS[plan["kind"]]
    receipt: dict[str, Any] = {"target": target, "title": title, "at": now(),
                               "approved_sha256": digest, **({"group": group} if group else {})}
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
             "text", "only", "disclose", "dossier", "item", "operations", "left")
    return {name: payload[name] for name in asked if name in payload} if payload else {}
