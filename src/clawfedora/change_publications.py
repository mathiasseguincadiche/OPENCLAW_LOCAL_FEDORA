"""Tracked destinations of a change dossier (G11-4A).

One consequence can go to several places: a file of a GitHub repository, a block of a Notion
page. Each place has its own row, state, receipt and proof: a success on one never says
anything about another. Rows live in ``item["destinations"]`` of the dossier; there is no
second registry.

This module decides nothing and sends nothing. ``native_remote`` prepares, asks for the code of
a person and sends once; it tells each step here. A row becomes ``VERIFIEE`` only when the
destination was read again and holds exactly the approved content. After a doubt, reading comes
first: no path leads from ``INCERTAINE`` to a new sending without it, or without a written
decision of a person.
"""
from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import os
import re
import secrets
import time
import urllib.parse
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from clawfedora import change_dossier as cd
from clawfedora import change_missions, document_signals, notion_write, source_connectors
from clawfedora.approval_view import exact
from clawfedora.document_states import State
from clawfedora.project_common import assert_no_symlinks, now, project_path, read_json, write_json

GITHUB, NOTION = "github", "notion"
DRAFT, BLOCK, FOLLOWED, BY_HAND = "pr-brouillon", "bloc-notion", "lecture-suivie", "geste-humain"
OPERATIONS = {
    DRAFT: "PR brouillon", BLOCK: "remplacement d'un bloc Notion",
    FOLLOWED: "lecture suivie, rien n'est publié", BY_HAND: "déposé à la main",
}
PREPARED, APPROVED, ATTEMPTED, UNCERTAIN, VERIFIED, FAILED, OBSOLETE, REFUSED = (
    "PREPAREE", "APPROUVEE", "TENTEE", "INCERTAINE", "VERIFIEE", "ECHEC", "OBSOLETE", "REFUSEE")
UNVERIFIED = "NON_VERIFIEE"  # known, but nothing was published there from this dossier
STATES = {PREPARED, APPROVED, ATTEMPTED, UNCERTAIN, VERIFIED, FAILED, OBSOLETE, REFUSED, UNVERIFIED}
MEANING = {
    PREPARED: "contenu prêt, rien n'est envoyé", APPROVED: "code accepté, envoi pas commencé",
    ATTEMPTED: "envoi commencé, pas encore vérifié",
    UNCERTAIN: "résultat inconnu : à relire avant tout nouvel envoi",
    VERIFIED: "relue, identique au contenu approuvé",
    FAILED: "échec certain, la destination n'a pas changé",
    OBSOLETE: "le contenu ou son contexte a changé", REFUSED: "refusée par Mathias",
    UNVERIFIED: "connue, jamais vérifiée",
}
ALLOWED: dict[str, set[str]] = {
    UNVERIFIED: {PREPARED, VERIFIED, OBSOLETE, REFUSED, FAILED},
    PREPARED: {PREPARED, APPROVED, VERIFIED, OBSOLETE, REFUSED, UNCERTAIN},
    APPROVED: {ATTEMPTED, FAILED, OBSOLETE, UNCERTAIN, VERIFIED},
    ATTEMPTED: {ATTEMPTED, VERIFIED, FAILED, OBSOLETE, UNCERTAIN, REFUSED},
    UNCERTAIN: {ATTEMPTED, VERIFIED, FAILED, OBSOLETE, REFUSED, UNCERTAIN},
    VERIFIED: {VERIFIED, OBSOLETE, PREPARED, UNCERTAIN},
    FAILED: {PREPARED, ATTEMPTED, VERIFIED, OBSOLETE, REFUSED},  # a closed PR can be reopened
    OBSOLETE: {PREPARED, VERIFIED, OBSOLETE, REFUSED},
    REFUSED: {PREPARED},
}
PULL_OPEN, PULL_CLOSED, PULL_MERGED = "PR_OUVERTE", "PR_FERMEE_SANS_FUSION", "PR_FUSIONNEE"
PULLS = {PULL_OPEN: "PR brouillon créée, ta fusion est attendue",
         PULL_CLOSED: "PR fermée sans fusion", PULL_MERGED: "PR fusionnée"}
SAME_NOT_MERGED, TO_CONFIRM, SOURCES_MOVED = (
    "IDENTIQUE_SANS_FUSION", "FUSION_A_CONFIRMER", "SOURCES_CHANGEES")
TEXTS = Path("context/notion-textes")
ACTIONS = ("destinations", "destination", "divergence", "trancher")
CHOICES = {
    "reference": "la référence technique a raison : le document est à actualiser",
    "besoin": "le document exprime un nouveau besoin : la demande est notée, rien n'est modifié",
    "technique": "préparer un changement technique : un projet séparé, avec son propre plan",
    "garder": "garder la différence, avec sa raison",
    "reporter": "reporter à une date",
}
_DATES = ("prepared_at", "approved_at", "attempted_at", "verified_at", "observed_at")
_DIGESTS = ("base_sha256", "expected_sha256", "context_sha256", "observed_sha256",
            "approved_sha256", "basis_sha256", "group_sha256", "preparation")


class PublicationStateError(cd.ChangeError):
    """A destination step was refused: nothing is sent and nothing is shown as done."""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def tracked(row: dict[str, Any]) -> bool:
    """Rows written before G11-4A have no kind: they stay readable and are never proven here."""
    return row.get("kind") in {GITHUB, NOTION}


def github_place(repository: str, path: str) -> str:
    return f"github:{repository}:{path}"


def notion_place(page: str, block: str) -> str:
    return f"notion:{page}/{block}"


def context_sha256(item: dict[str, Any]) -> str:
    return cd._digest(item.get("observed_context") or {})


def basis_sha256(item: dict[str, Any]) -> str:
    """The sources and rules a text was approved for. The document itself, and the value it
    declares, are not in it: they change when it is published, which makes no text false."""
    context = item.get("observed_context") or {}
    rules = context.get("rules") or {}
    own = {item["target"], *(f"{rule}:document" for rule in rules)}
    joined = {"joined": context["joined"]} if context.get("joined") else {}
    return cd._digest({"rules": rules, "sources": {
        name: value for name, value in (context.get("sources") or {}).items() if name not in own},
        **joined})


# ------------------------------------------------------------------------- the row itself

def validate_row(row: dict[str, Any]) -> None:
    """Refuse a row that would say more than its own proofs."""
    if row.get("state") not in STATES or row.get("operation") not in OPERATIONS:
        raise cd.SchemaError("état ou opération de destination inconnu")
    if row["kind"] == GITHUB:
        path = cd._relative(row.get("path"), label="fichier de destination")
        place = github_place(source_connectors._safe_repo(str(row.get("repository", ""))), path)
        source_connectors._safe_sha(str(row.get("commit", "")))
    else:
        place = notion_place(source_connectors._safe_page(str(row.get("page", ""))),
                             source_connectors._safe_page(str(row.get("block", ""))))
    if row["to"] != place:
        raise cd.SchemaError("identité de destination incohérente")
    for name in _DIGESTS:
        if row.get(name) is not None and not cd.HEX64.fullmatch(str(row[name])):
            raise cd.SchemaError(f"empreinte de destination invalide : {name}")
    for name in _DATES:
        if row.get(name) is not None and not isinstance(row[name], str):
            raise cd.SchemaError(f"date de destination invalide : {name}")
    if not isinstance(row.get("history"), list) or not row["history"]:
        raise cd.SchemaError("destination sans historique")
    _supported(row)


def _supported(row: dict[str, Any]) -> None:
    """What each state requires. Checked at each step, and again each time a dossier is read."""
    state = row["state"]
    if state in {PREPARED, APPROVED, ATTEMPTED} and not (
            row.get("expected_sha256") and row.get("context_sha256")):
        raise cd.SchemaError(f"destination {state} sans contenu ou contexte prévu")
    if state in {APPROVED, ATTEMPTED} and not (
            row.get("approved_at") and row.get("approved_sha256")):
        raise cd.SchemaError(f"destination {state} sans approbation")
    if state == ATTEMPTED and not (row.get("receipt") and row.get("attempted_at")):
        raise cd.SchemaError("destination TENTEE sans reçu")
    if state == VERIFIED and not (
            row.get("expected_sha256") and row.get("observed_sha256") == row["expected_sha256"]
            and row.get("verified_at") and row.get("proof")):
        raise cd.SchemaError("destination VERIFIEE sans relecture identique au contenu approuvé")
    if state == VERIFIED and row["operation"] == DRAFT and not _merged(row):
        raise cd.SchemaError("PR déclarée publiée sans la preuve de sa fusion")
    if state in {FAILED, OBSOLETE, REFUSED, UNCERTAIN} and not str(row.get("reason", "")).strip():
        raise cd.SchemaError(f"destination {state} sans raison")


def _merged(row: dict[str, Any]) -> bool:
    """GitHub itself said that this pull request was merged. The same words on the main branch
    never say it: someone else may have put them there."""
    remote = row.get("remote") or {}
    return remote.get("step") == PULL_MERGED and bool(remote.get("merged_at"))


def step(row: dict[str, Any], state: str, why: str, **facts: Any) -> None:
    """The only way a row changes state. The whole row is checked before it is kept."""
    current = str(row.get("state", UNVERIFIED))
    if state not in ALLOWED.get(current, set()):
        raise PublicationStateError(f"{row['to']} : passage interdit de {current} à {state}")
    if current == VERIFIED and state == PREPARED \
            and facts.get("expected_sha256") == row.get("expected_sha256"):
        raise PublicationStateError(f"{row['to']} : ce contenu est déjà publié et vérifié")
    changed = {**row, **facts, "state": state, "reason": why, "at": now(),
               "history": [*row.get("history", []),
                           {"at": now(), "from": current, "to": state, "why": why}]}
    validate_row(changed)
    row.clear()
    row.update(changed)


def new_row(kind: str, operation: str, item: dict[str, Any], **identity: Any) -> dict[str, Any]:
    place = (github_place(identity["repository"], identity["path"]) if kind == GITHUB
             else notion_place(identity["page"], identity["block"]))
    return {"to": place, "kind": kind, "operation": operation, "state": UNVERIFIED,
            "context_sha256": context_sha256(item), "basis_sha256": basis_sha256(item), **identity,
            "at": now(), "reason": "destination ajoutée au dossier",
            "history": [{"at": now(), "from": None, "to": UNVERIFIED,
                         "why": "destination ajoutée au dossier"}]}


def find(item: dict[str, Any], place: str) -> dict[str, Any] | None:
    return next((row for row in item.get("destinations", []) if row["to"] == place), None)


def _observed(row: dict[str, Any], sha256: str | None, reference: str) -> dict[str, Any]:
    return {"observed_sha256": sha256, "observed_at": now(), "observed_ref": reference,
            "check": {"at": now(), "result": "LUE"}, "recheck": None}


def _verify(row: dict[str, Any], sha256: str, reference: str, why: str) -> None:
    step(row, VERIFIED, why, **_observed(row, sha256, reference), verified_at=now(),
         proof=f"relecture du {now()[:16]} · {reference} · SHA-256 {sha256}")


def _by_other_hands(row: dict[str, Any], sha256: str, reference: str, why: str) -> None:
    """The right words are there, but not through a pull request approved here. The approval
    leaves the row (its history keeps it), so that only a person can finish the line."""
    row |= {"operation": BY_HAND, "expected_sha256": sha256, "approved_at": None,
            "approved_sha256": None}
    _verify(row, sha256, reference, why)


# -------------------------------------------------------------- what a row allows or forbids

def guard(row: dict[str, Any] | None, expected: str) -> None:
    """Before a new preparation: no second sending while the first one is not settled."""
    if row is None:
        return
    if not tracked(row):
        raise PublicationStateError(f"{row['to']} : destination d'un ancien format, à vérifier à "
                                    "la main")
    state = row["state"]
    verify = _verify_command(row)
    if row.get("recheck"):
        raise PublicationStateError(f"{row['to']} : {row['recheck']}. Relis d'abord : {verify}")
    if state in {UNCERTAIN, APPROVED} or (
            state == ATTEMPTED and row.get("receipt_state") != "DONE"):
        raise PublicationStateError(
            f"{row['to']} : le résultat de l'envoi précédent n'est pas connu. Rien n'est renvoyé "
            f"avant une relecture : {verify}")
    if state == ATTEMPTED:
        raise PublicationStateError(
            f"{row['to']} : une proposition est déjà ouverte ({row.get('result') or 'PR'}). "
            f"Fusionne-la ou ferme-la sur GitHub, puis {verify}")
    if state == VERIFIED and row.get("expected_sha256") == expected:
        raise PublicationStateError(f"{row['to']} : ce contenu est déjà publié et vérifié, "
                                    "il n'est pas renvoyé")


def blocker(state: str, row: dict[str, Any], target: str) -> str | None:
    """Why this destination still forbids closing its line, or ``None``."""
    found = str(row.get("state", UNVERIFIED))
    if not tracked(row):
        return None if found == VERIFIED else "DESTINATION_" + found
    if row.get("recheck") and found != REFUSED:
        return "DESTINATION_A_RELIRE"
    if found == VERIFIED:
        return None
    settled = state not in cd.OPEN_STATES
    if found == REFUSED and settled:
        return None  # a person said no in writing, then classified the line
    if found in {FAILED, OBSOLETE, PREPARED} and state in {
            "SANS_OBJET", "DIFFERENCE_VOULUE", "ACCEPTE_NON_VERIFIE"}:
        return None  # nothing of ours is there, and a person decided that nothing has to be
    if found == OBSOLETE and state == "VERIFIE" and row["kind"] == GITHUB \
            and row["path"] == target:
        return None  # this very file, as it is now, was read again by a person
    return "DESTINATION_" + found


def _required(item: dict[str, Any], repository: str) -> dict[str, str]:
    """The files of the repository that the current proposal of this line must reach."""
    proposal = (item.get("decision") or {}).get("proposal") or {}
    return {github_place(repository, str(row["destination"])): str(row["sha256"])
            for row in proposal.get("files", []) if row.get("destination")}


def published(item: dict[str, Any], repository: str) -> list[str]:
    """What is still missing before a proposed line can be called verified."""
    wanted = _required(item, repository)
    if not wanted:
        return ["aucune version du dépôt n'est attachée à cette proposition"]
    missing = []
    for place, expected in wanted.items():
        row = find(item, place)
        if row is None or not tracked(row) or row["state"] != VERIFIED or row.get("recheck") \
                or row.get("expected_sha256") != expected:
            missing.append(f"{place} pas encore relue identique")
        elif row.get("basis_sha256") != basis_sha256(item):
            missing.append(f"{place} publiée pour une version précédente des sources")
    missing += [f"{row['to']} : {MEANING.get(str(row.get('state')), 'état inconnu')}"
                for row in item.get("destinations", [])
                if row["to"] not in wanted and row.get("state") != REFUSED
                and (not tracked(row) or row["state"] != VERIFIED or row.get("recheck"))]
    document = (item.get("observed_context") or {}).get("document")
    target = wanted.get(github_place(repository, item["target"]))
    if target is not None and document != target:
        missing.append("la copie du dépôt gardée ici date d'avant la publication : "
                       f"/depot actualiser {repository}")
    return missing


def _settle(dossier: dict[str, Any], item: dict[str, Any], by: str) -> bool:
    """A proposed line becomes ``VERIFIE`` once each of its destinations was read again."""
    if cd.effective_state(item) != "PROPOSE" or published(item, dossier["source"]["repository"]):
        return False
    wanted = _required(item, dossier["source"]["repository"])
    if not all((find(item, place) or {}).get("approved_at") for place in wanted):
        return False  # put there by hand: same bytes, but a person says that it is finished
    previous = copy.deepcopy(item["decision"])
    note = "Publié avec ton accord, puis relu identique sur chaque destination"
    item["decision"] = {"state": "VERIFIE", "at": now(), "by": by, "note": note, "proof": None,
                        "context": copy.deepcopy(item["observed_context"]),
                        "mission": previous.get("mission")}
    cd._history(dossier, "classer", item=item["id"], previous={
        "decision": previous, "invalidations": []}, state="VERIFIE", note=note, by=by)
    return True


# ------------------------------------------------------------------ the dossier of a project

def reference_of(project: Path) -> tuple[Path, dict[str, Any] | None]:
    """Where the dossier lives: the reference project of a mission, or the project itself."""
    request = change_missions.load(project)
    if request is None:
        return project, None
    return change_missions._reference(project, request), request


def _line(dossier: dict[str, Any], name: str) -> dict[str, Any]:
    item: dict[str, Any] | None = next(
        (row for row in dossier["items"] if row["id"] == name), None)
    if item is None:
        raise PublicationStateError(f"conséquence inconnue dans ce dossier : {name}")
    return item


def _open(reference: Path, identifier: str) -> dict[str, Any]:
    dossier = cd.load_dossier(reference, identifier)
    if dossier.get("closed") is not None:
        raise PublicationStateError("dossier clos : consultation seule")
    return dossier


def line_context(project: Path, identifier: str, name: str) -> tuple[Path, dict[str, Any],
                                                                     dict[str, Any]]:
    """The dossier and the line someone named, from the reference project or from a mission."""
    reference, request = reference_of(project)
    if request is not None and request["dossier"]["id"] != identifier:
        raise PublicationStateError("cette mission sert un autre dossier")
    dossier = _open(reference, identifier)
    return reference, dossier, _line(dossier, name)


def _save(reference: Path, dossier: dict[str, Any], *, required: bool = False) -> None:
    """``required``: what was read or interrupted is kept even when the dossier is full."""
    cd._write(cd.dossier_path(reference, dossier["id"]),
              cd.validate_dossier(dossier, project_id=reference.name), required=required)


def draft_links(project: Path, repository: str, commit: str,
                files: list[tuple[str, str]]) -> dict[str, Any] | None:
    """The lines a draft of this mission serves. ``None`` when the project is not a mission."""
    reference, request = reference_of(project)
    if request is None:
        return None
    with cd._lock(reference):
        dossier = _open(reference, request["dossier"]["id"])
        rows = []
        for name, sha256 in files:
            place = github_place(repository, name)
            for item in dossier["items"]:
                if cd.effective_state(item) != "PROPOSE" \
                        or item["decision"].get("mission") != project.name \
                        or _required(item, repository).get(place) != sha256:
                    continue
                guard(find(item, place), sha256)
                rows.append({"item": item["id"], "to": place, "expected_sha256": sha256,
                             "context_sha256": context_sha256(item)})
    if {row["to"] for row in rows} != {github_place(repository, name) for name, _sha in files}:
        raise PublicationStateError("un fichier de cet envoi n'appartient à aucune ligne valable "
                                    "du dossier")
    return {"reference": reference.name, "dossier": dossier["id"], "mission": project.name,
            "commit": commit, "rows": rows}


def block_links(project: Path, identifier: str, name: str, page: str, block: str,
                text: str) -> dict[str, Any]:
    """The line a Notion change serves. It dies with the context of the line, like a draft."""
    reference, dossier, item = line_context(project, identifier, name)
    with cd._lock(reference):
        if cd._analysis_blockers(reference, dossier, cd._load_state(reference)):
            raise PublicationStateError("analyse à reprendre dans le projet de référence "
                                        "(`/changement reprendre`) : rien ne se publie")
        state = cd.effective_state(item)
        if state not in {"PROPOSE", "VERIFIE"}:
            raise PublicationStateError(
                f"{name} est {state} : une page Notion suit une proposition auditée ou une ligne "
                "déjà vérifiée")
        place, expected = notion_place(page, block), digest(text)
        guard(find(item, place), expected)
        return {"reference": reference.name, "dossier": identifier, "mission": None, "rows": [{
            "item": name, "to": place, "expected_sha256": expected,
            "context_sha256": context_sha256(item)}]}


def line_basis(project: Path, identifier: str, name: str) -> str:
    """The sources and rules of this line now: a text prepared for others is no longer valid."""
    return basis_sha256(line_context(project, identifier, name)[2])


def guard_places(project: Path, places: list[str]) -> None:
    """The ordinary ways to publish stay free, except over a place whose fate is unknown."""
    reference, _request = reference_of(project)
    if not (reference / cd.CHANGES).is_dir():
        return
    for dossier in cd.list_dossiers(reference, include_closed=False):
        for item in dossier["items"]:
            for row in item.get("destinations", []):
                if row["to"] in places and tracked(row) and row["state"] in {
                        APPROVED, ATTEMPTED, UNCERTAIN}:
                    guard(row, "")


def tracked_block(project: Path, block: str) -> tuple[str, str] | None:
    """The open line that already follows this Notion block."""
    reference, _request = reference_of(project)
    if not (reference / cd.CHANGES).is_dir():
        return None
    return next(((dossier["id"], item["id"])
                 for dossier in cd.list_dossiers(reference, include_closed=False)
                 for item in dossier["items"] for row in item.get("destinations", [])
                 if tracked(row) and row.get("block") == block), None)


def _identity(plan: dict[str, Any], place: str) -> tuple[str, str, dict[str, Any]]:
    if place.startswith("github:"):
        repository = str(plan["repo"])
        return GITHUB, DRAFT, {
            "repository": repository, "path": place.removeprefix(f"github:{repository}:"),
            "commit": plan["sha"], "branch": plan["branch"]}
    return NOTION, BLOCK, {"page": plan["page"], "block": plan["block"]}


def _each(project: Path, links: dict[str, Any],
          act: Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], None]) -> None:
    """Write one step on every row of an operation, all or none."""
    reference = project_path(project.parent.parent, links["reference"]) \
        if links["reference"] != project.name else project
    with cd._lock(reference):
        dossier = _open(reference, links["dossier"])
        for link in links["rows"]:
            act(dossier, _line(dossier, link["item"]), link)
        _save(reference, dossier)


def prepare(project: Path, plan: dict[str, Any], base: dict[str, str | None]) -> None:
    """The content was shown in full: it is ready, and nothing is sent."""
    links = plan["links"]

    def act(_dossier: dict[str, Any], item: dict[str, Any], link: dict[str, Any]) -> None:
        kind, operation, identity = _identity(plan, link["to"])
        row = find(item, link["to"])
        if row is None:
            row = new_row(kind, operation, item, **identity)
            item.setdefault("destinations", []).append(row)
        guard(row, link["expected_sha256"])
        kept = {name: None for name in ("approved_at", "approved_sha256", "attempted_at",
                                        "group_sha256",
                                        "receipt", "receipt_state", "result", "remote",
                                        "verified_at", "proof", "observed_sha256", "observed_at",
                                        "observed_ref", "divergence")}
        step(row, PREPARED, "aperçu complet montré", **{
            **kept, **identity, "operation": operation, "project": project.name,
            "mission": links["mission"], "expected_sha256": link["expected_sha256"],
            "context_sha256": link["context_sha256"], "basis_sha256": basis_sha256(item),
            "preparation": links.get("preparation"), "base_sha256": base.get(link["to"]),
            "prepared_at": now()})

    _each(project, links, act)


def _is_of(row: dict[str, Any], plan: dict[str, Any], link: dict[str, Any]) -> bool:
    """This row is still waiting for this very preparation. The same words for the same place are
    not enough: a newer preview may have shown them for another context, or over another text."""
    _kind, _operation, identity = _identity(plan, link["to"])
    links = plan["links"]
    wanted = {**identity, "preparation": links.get("preparation"),
              "expected_sha256": link["expected_sha256"], "context_sha256": link["context_sha256"],
              "base_sha256": links.get("base", {}).get(link["to"])}
    return row["state"] == PREPARED and all(
        row.get(name) == value for name, value in wanted.items())


def _prepared(item: dict[str, Any], plan: dict[str, Any], link: dict[str, Any]) -> dict[str, Any]:
    row = find(item, link["to"])
    if row is None or not _is_of(row, plan, link):
        raise PublicationStateError(f"{link['to']} : un aperçu plus récent ou un autre envoi a "
                                    "remplacé cette préparation, rien n'est parti")
    return row


def enroll(reference: Path, identifier: str, plans: list[dict[str, Any]], group: str) -> None:
    """One code was accepted for exactly these destinations: written once, for all or for none.
    Each of them is still approved, sent and proven alone, when its turn comes."""
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        places = []
        for plan in plans:
            for link in plan["links"]["rows"]:
                row = _prepared(_line(dossier, link["item"]), plan, link)
                row |= {"group_sha256": group,
                        "reason": "code accepté pour un ensemble, envoi à son tour"}
                places.append(row["to"])
        cd._history(dossier, "approuver-ensemble", destinations=places, approved_sha256=group)
        _save(reference, dossier)


def group_done(reference: Path, identifier: str, group: str, results: list[str]) -> None:
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        cd._history(dossier, "ensemble-termine", by="publication", approved_sha256=group,
                    results=results)
        _save(reference, dossier)


def approve(project: Path, plan: dict[str, Any], approved_sha256: str) -> None:
    def act(_dossier: dict[str, Any], item: dict[str, Any], link: dict[str, Any]) -> None:
        row = _prepared(item, plan, link)
        step(row, APPROVED, "code accepté", approved_at=now(), approved_sha256=approved_sha256)

    _each(project, plan["links"], act)


def attempt(project: Path, plan: dict[str, Any], receipt: str) -> None:
    def act(_dossier: dict[str, Any], item: dict[str, Any], link: dict[str, Any]) -> None:
        row = find(item, link["to"])
        if row is None or row["state"] != APPROVED:
            raise PublicationStateError(f"{link['to']} : aucun envoi sans accord en cours")
        step(row, ATTEMPTED, "reçu écrit, envoi unique",
             attempted_at=now(), receipt=receipt, receipt_state="ATTEMPTED")

    _each(project, plan["links"], act)


def stop(project: Path, plan: dict[str, Any], reason: str, *, certain: bool,
         facts: dict[str, Any] | None = None, state: str | None = None) -> None:
    def act(_dossier: dict[str, Any], item: dict[str, Any], link: dict[str, Any]) -> None:
        row = find(item, link["to"])
        if row is None or row["state"] not in {PREPARED, APPROVED, ATTEMPTED}:
            return
        if state is not None and not _is_of(row, plan, link):
            return  # a refused code says nothing about what another code already sent
        step(row, state or (FAILED if certain else UNCERTAIN), reason[:600],
             receipt_state="STOPPED" if row.get("receipt") else None,
             **({"remote": facts} if facts else {}))

    _each(project, plan["links"], act)


def finish(project: Path, plan: dict[str, Any], result: str, facts: dict[str, Any]) -> list[str]:
    """The service answered. A draft waits for a person; a block was read again just after."""
    settled: list[str] = []

    def act(dossier: dict[str, Any], item: dict[str, Any], link: dict[str, Any]) -> None:
        row = find(item, link["to"])
        if row is None:
            return
        if row["kind"] == GITHUB:
            step(row, ATTEMPTED, PULLS[PULL_OPEN], receipt_state="DONE", result=result,
                 remote={**facts, "step": PULL_OPEN})
            return
        row |= {"receipt_state": "DONE", "result": result}
        reference = f"bloc relu juste après l'envoi, modifié le {facts.get('last_edited_time')}"
        if row.get("basis_sha256") != basis_sha256(item):
            _too_old(row, _observed(row, link["expected_sha256"], reference))
            return
        _verify(row, link["expected_sha256"], reference, "bloc relu à l'identique")
        if _settle(dossier, item, "publication"):
            settled.append(item["id"])

    _each(project, plan["links"], act)
    return settled


# ---------------------------------------------------------------- one operation at a time

@contextlib.contextmanager
def operation(runtime: Path, *, wait: float = 2.0) -> Iterator[bool]:
    """Held during a whole sending. Released by the system when the process dies: this is how an
    interrupted sending is told from a running one. Gives ``False`` when it is busy."""
    folder = runtime / "state/native-remote"
    if any(path.is_symlink() for path in (runtime, runtime / "state", folder)):
        raise PublicationStateError("verrou d'opération lié refusé")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(folder / "operation.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + wait
        held = False
        while not held:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.02)
        yield held
    finally:
        os.close(fd)


def _unfinished(row: dict[str, Any]) -> bool:
    return tracked(row) and (row["state"] == APPROVED or row["state"] == PREPARED
                             and bool(row.get("group_sha256")) or row["state"] == ATTEMPTED
                             and row.get("receipt_state") != "DONE")


def _receipt(reference: Path, row: dict[str, Any]) -> dict[str, Any] | None:
    """The receipt of an operation, kept in the project that sent it."""
    from clawfedora.native_remote import RECEIPTS

    holder = project_path(reference.parent.parent, str(row.get("project"))) \
        if row.get("project") != reference.name else reference
    if row.get("receipt"):
        return read_json(holder / str(row["receipt"]))
    for path in sorted((holder / RECEIPTS).glob("*.json"), reverse=True):
        value = read_json(path)
        if value.get("approved_sha256") == row.get("approved_sha256"):
            return value
    return None


def recover(reference: Path) -> list[str]:
    """After an interruption: say what is known, never send again. Runs at each look."""
    if not (reference / cd.CHANGES).is_dir() or not any(
            _unfinished(row) for dossier in cd.list_dossiers(reference, include_closed=False)
            for item in dossier["items"] for row in item.get("destinations", [])):
        return []
    found: list[str] = []
    with operation(reference.parent.parent, wait=0.0) as free:
        if not free:
            return []  # a sending is running now: it will write its own result
        with cd._lock(reference):
            for dossier in cd.list_dossiers(reference, include_closed=False):
                before = len(found)
                for item in dossier["items"]:
                    for row in item.get("destinations", []):
                        if _unfinished(row):
                            _recover_row(reference, row)
                            found.append(f"{item['id']} · {row['to']} : {MEANING[row['state']]}")
                if len(found) > before:
                    cd._history(dossier, "reprise-destinations", by="reprise",
                                destinations=found[before:])
                    try:
                        _save(reference, dossier, required=True)
                    except cd.FullError as exc:  # left as it was: the others go on
                        found[before:] = [str(exc)]
    return found


def _recover_row(reference: Path, row: dict[str, Any]) -> None:
    if row["state"] == PREPARED:  # its code covered a whole and is spent
        step(row, OBSOLETE, "ensemble interrompu avant cet envoi : rien n'est parti, aperçu et "
             "code à refaire")
        return
    try:
        receipt = _receipt(reference, row)
    except (OSError, ValueError):
        step(row, UNCERTAIN, "interruption : le reçu de l'envoi est absent ou illisible")
        return
    if receipt is None:
        step(row, FAILED, "interrompue avant tout envoi : aucun reçu, rien n'est parti")
        return
    state, result = str(receipt.get("state")), str(receipt.get("result", ""))
    facts = receipt.get("remote") if isinstance(receipt.get("remote"), dict) else {}
    if state == "STOPPED" and receipt.get("certain") is True:
        step(row, FAILED, result or "envoi refusé", receipt_state="STOPPED")
    elif state == "DONE" and row["kind"] == GITHUB and row["state"] == ATTEMPTED:
        step(row, ATTEMPTED, PULLS[PULL_OPEN], receipt_state="DONE", result=result,
             remote={**(facts or {}), "step": PULL_OPEN})
    else:
        step(row, UNCERTAIN, "interruption pendant l'envoi : le résultat distant est inconnu",
             receipt_state=state, **({"remote": facts} if facts else {}))


# ------------------------------------------------------- reading a destination again

def rows_to_check(project: Path, identifier: str, name: str, kind: str) -> tuple[
        Path, list[dict[str, Any]]]:
    reference, _dossier, item = line_context(project, identifier, name)
    rows = [row for row in item.get("destinations", []) if tracked(row) and row["kind"] == kind]
    if not rows:
        raise PublicationStateError(f"{name} : aucune destination {kind.capitalize()} suivie")
    return reference, rows


def _api(repository: str) -> str:
    return "/repos/" + "/".join(urllib.parse.quote(part, safe="") for part in repository.split("/"))


def _contents(repository: str, commit: str, paths: set[str]) -> dict[str, str | None]:
    """SHA-256 of these files at one exact commit; ``None`` for a file that is not there."""
    _tree, data = source_connectors._github_tree(repository, commit)
    found: dict[str, str | None] = dict.fromkeys(paths)
    for entry in data["tree"]:
        if isinstance(entry, dict) and entry.get("path") in paths and entry.get("type") == "blob":
            raw = source_connectors.read_blob(repository, str(entry.get("sha")))
            found[str(entry["path"])] = hashlib.sha256(raw).hexdigest()
    return found


def _pull(row: dict[str, Any]) -> dict[str, Any] | None:
    """Our pull request, recognised by its branch and repository, never by a number alone."""
    repository, branch = row["repository"], str(row.get("branch"))
    number = re.fullmatch(r"https://github\.com/[^/]+/[^/]+/pull/([0-9]+)",
                          str((row.get("remote") or {}).get("url")))
    if number:
        found = [source_connectors._github(f"{_api(repository)}/pulls/{number.group(1)}")]
    else:
        owner = urllib.parse.quote(repository.split("/")[0], safe="")
        found = source_connectors._github_list(
            f"{_api(repository)}/pulls?state=all&head={owner}:{urllib.parse.quote(branch, safe='')}")
    def here(end: dict[str, Any] | None, name: str) -> bool:
        return (end or {}).get("ref") == name and str(
            ((end or {}).get("repo") or {}).get("full_name")).casefold() == repository.casefold()

    # A fork may use the same branch name; a PR may be turned towards another base.
    ours = [pull for pull in found
            if here(pull.get("head"), branch) and here(pull.get("base"), "main")]
    if number and not ours:
        raise PublicationStateError("la PR relue n'est pas celle de cette destination")
    if len(ours) > 1:
        raise PublicationStateError(f"plusieurs PR pour la branche {branch} : à examiner sur GitHub")
    return ours[0] if ours else None


def _branch(repository: str, branch: str) -> str | None:
    try:
        found = source_connectors._github(f"{_api(repository)}/git/ref/heads/" + "/".join(
            urllib.parse.quote(part, safe="") for part in branch.split("/")))
    except source_connectors.SourceImportError as exc:
        if exc.status == 404:  # the repository itself answered just before: absent, not hidden
            return None
        raise
    return source_connectors._safe_sha(str((found.get("object") or {}).get("sha")))


def look_at_github(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """What GitHub holds now for these files of one repository. Reads only."""
    repository = rows[0]["repository"]
    head = source_connectors.main_commit(repository)
    paths = {str(row["path"]) for row in rows}
    main = _contents(repository, head, paths)
    seen: dict[str, dict[str, Any]] = {}
    sent: dict[str, dict[str, Any]] = {}
    for row in rows:
        facts: dict[str, Any] = {"head": head, "main": main[str(row["path"])]}
        branch = str(row.get("branch") or "")
        if branch and (row["state"] in {ATTEMPTED, UNCERTAIN} or row["operation"] == DRAFT
                       and row["state"] in {FAILED, OBSOLETE} and row.get("receipt")):
            if branch not in sent:
                pull, tip = _pull(row), _branch(repository, branch)
                sent[branch] = {
                    "pull": None if pull is None else {
                        "url": f"https://github.com/{repository}/pull/{int(pull['number'])}",
                        "step": PULL_MERGED if pull.get("merged_at") else
                        PULL_OPEN if pull.get("state") == "open" else PULL_CLOSED,
                        "commit": str((pull.get("head") or {}).get("sha")),
                        "merged_at": pull.get("merged_at"),
                        "merge_commit": pull.get("merge_commit_sha")
                        if pull.get("merged_at") else None},
                    "tip": tip, "files": _contents(repository, tip, paths) if tip else {}}
            facts |= {**sent[branch], "branch_sha256": sent[branch]["files"].get(row["path"])}
        seen[row["to"]] = facts
    return seen


def _judge_same(item: dict[str, Any], row: dict[str, Any], facts: dict[str, Any], sha256: str,
                reference: str, seen: dict[str, Any]) -> str:
    """The approved bytes are on the main branch. Whose publication is it, and for which
    sources? Two questions the bytes do not answer."""
    if row["state"] == REFUSED:
        row |= seen
        return "contenu identique dans le dépôt, mais tu avais refusé cette destination"
    if row["operation"] == DRAFT and not _merged(row):
        if (facts.get("pull") or {}).get("step") == PULL_OPEN:
            known = bool(row.get("receipt") and row.get("approved_at"))
            step(row, ATTEMPTED if known else UNCERTAIN,
                 "le même contenu est déjà sur la branche principale, mais cette PR n'est pas "
                 "fusionnée", divergence=SAME_NOT_MERGED,
                 **({"receipt_state": "DONE"} if known else {}), **seen)
            return ("contenu identique sur la branche principale, mais ta PR est encore ouverte : "
                    "ce n'est pas sa publication. Ferme-la ou fusionne-la, puis relis")
        _by_other_hands(row, sha256, reference,
                        "contenu identique, arrivé sans la fusion d'une PR envoyée d'ici")
        row["basis_sha256"] = basis_sha256(item) if _wanted_now(item, row) else \
            row.get("basis_sha256")
        if row["basis_sha256"] != basis_sha256(item):
            return _too_old(row, seen)
        return ("contenu identique, mais arrivé sans la fusion de ta PR : à toi de classer la "
                "ligne, rien n'est clos automatiquement")
    if row.get("basis_sha256") != basis_sha256(item):
        return _too_old(row, seen)
    if row["operation"] == DRAFT:
        remote = row["remote"]
        reference += (f" · PR {row.get('result')} fusionnée le {str(remote['merged_at'])[:16]}, "
                      f"commit {_short(remote.get('merge_commit'))}")
    _verify(row, sha256, reference, "contenu approuvé relu sur la branche principale" + (
        ", PR fusionnée" if row["operation"] == DRAFT else ""))
    return "vérifiée : le dépôt contient exactement le contenu approuvé" + (
        " et ta PR est fusionnée" if row["operation"] == DRAFT else "")


def _wanted_now(item: dict[str, Any], row: dict[str, Any]) -> bool:
    """These bytes are the current, still valid proposal of the line."""
    return cd.effective_state(item) == "PROPOSE" and _required(
        item, row["repository"]).get(row["to"]) == row.get("expected_sha256")


def _judge_github(item: dict[str, Any], row: dict[str, Any], facts: dict[str, Any]) -> str:
    """One row against what was just read. Returns the sentence shown to the person."""
    main, reference = facts["main"], f"{row['repository']} au commit {facts['head']}"
    seen = _observed(row, main, reference)
    pull = facts.get("pull")
    if pull:
        row["remote"] = {**(row.get("remote") or {}), **pull}
        row["result"] = pull["url"]
    if main is not None and main == row.get("expected_sha256"):
        return _judge_same(item, row, facts, main, reference, seen)
    if row["state"] == VERIFIED:
        step(row, OBSOLETE, "le fichier du dépôt a changé depuis sa vérification",
             divergence="EXTERNE", **seen)
        return "divergence : le fichier du dépôt n'est plus celui qui avait été vérifié"
    if row["state"] not in {ATTEMPTED, UNCERTAIN} and not (
            row["state"] == FAILED and pull and pull["step"] != PULL_CLOSED):
        row |= seen
        return "relue : le contenu prévu n'y est pas, rien n'a été envoyé d'ici"
    if pull and pull["step"] == PULL_MERGED:
        step(row, OBSOLETE, "PR fusionnée, mais le fichier relu n'est pas celui qui était approuvé",
             divergence="PARTIELLE", receipt_state="DONE", **seen)
        return "divergence : la PR est fusionnée avec un contenu différent du contenu approuvé"
    if pull and pull["step"] == PULL_CLOSED:
        step(row, FAILED, "PR fermée sans fusion : la branche principale n'a pas changé",
             receipt_state="DONE", **seen)
        return "PR fermée sans fusion : rien n'est publié, une nouvelle préparation est possible"
    if pull and not (row.get("receipt") and row.get("approved_at")):
        step(row, UNCERTAIN, "PR ouverte retrouvée sans son reçu (sauvegarde plus ancienne) : "
             "fusionne-la ou ferme-la, puis relis", **seen)
        return "une PR ouverte existe déjà sur cette branche : rien n'est renvoyé"
    if pull:
        same = facts.get("branch_sha256") == row.get("expected_sha256")
        old = row.get("basis_sha256") != basis_sha256(item)
        elsewhere = main != row.get("base_sha256")
        step(row, ATTEMPTED, PULLS[PULL_OPEN], receipt_state="DONE",
             divergence=SOURCES_MOVED if old else "AVANT_FUSION" if not same else
             "A_ECLAIRCIR" if elsewhere else None, **seen)
        if old:
            return ("PR ouverte, mais les sources ont changé depuis ton accord : ferme-la et "
                    "prépare une nouvelle version")
        if same and elsewhere:
            return ("PR ouverte et conforme à ton accord, mais le fichier a changé ailleurs dans le "
                    "dépôt : compare avant de fusionner")
        return ("PR retrouvée, ouverte et conforme : elle n'est pas refaite, ta fusion est attendue"
                if same else "PR ouverte, mais son contenu a changé depuis ton accord : relis-la "
                             "sur GitHub avant de fusionner")
    if facts.get("tip"):
        step(row, FAILED, f"branche {row['branch']} créée, mais sans PR : à ouvrir ou à supprimer "
             "à la main sur GitHub", receipt_state="STOPPED", **seen)
        return "la branche existe sans PR : rien n'est publié, une autre branche est nécessaire"
    step(row, FAILED, "ni branche ni PR sur GitHub : l'envoi n'a rien créé",
         receipt_state="STOPPED", **seen)
    return "rien n'a été créé sur GitHub : une nouvelle préparation est possible"


def _too_old(row: dict[str, Any], seen: dict[str, Any]) -> str:
    """The approved words are there, but they were approved for other sources: no proof."""
    why = "contenu publié comme approuvé, mais pour une version précédente des sources"
    if row["state"] == OBSOLETE:
        row |= {**seen, "reason": why}
    else:
        step(row, OBSOLETE, why, **seen)
    return why


def _judge_notion(item: dict[str, Any], row: dict[str, Any], text: str, edited: str) -> str:
    found, reference = digest(text), f"bloc modifié le {edited}"
    seen = _observed(row, found, reference)
    if row["operation"] == FOLLOWED:
        moved = found != row.get("base_sha256")
        row |= {**seen, "divergence": "EXTERNE" if moved else None}
        if row["state"] == VERIFIED and found != row.get("expected_sha256"):
            step(row, OBSOLETE, "le bloc Notion a changé depuis ta vérification", **seen)
        return ("divergence : le bloc a changé depuis la dernière lecture gardée" if moved else
                "inchangé depuis la dernière lecture gardée")
    if found == row.get("expected_sha256"):
        if row["state"] == REFUSED:
            row |= seen
            return "contenu identique, mais tu avais refusé cette destination"
        if row.get("basis_sha256") != basis_sha256(item):
            return _too_old(row, seen)
        _verify(row, found, reference, "contenu approuvé relu dans le bloc Notion")
        return "vérifiée : le bloc contient exactement le texte approuvé"
    if row["state"] == VERIFIED:
        step(row, OBSOLETE, "le bloc Notion a changé depuis sa vérification",
             divergence="EXTERNE", **seen)
        return "divergence : le bloc n'est plus celui qui avait été vérifié"
    if row["state"] in {ATTEMPTED, UNCERTAIN} and found == row.get("base_sha256"):
        step(row, FAILED, "l'ancien texte est toujours en place : l'envoi n'a rien écrit",
             receipt_state="STOPPED", **seen)
        return "l'ancien texte est toujours là : une nouvelle préparation est possible"
    if row["state"] in {ATTEMPTED, UNCERTAIN}:
        step(row, UNCERTAIN, "le bloc contient un troisième texte : impossible de savoir si "
             "l'envoi est arrivé avant", divergence="INCONNUE", **seen)
        return ("toujours incertaine : le bloc ne contient ni l'ancien texte ni le texte approuvé. "
                "Regarde l'historique de la page dans Notion")
    row |= {**seen, "divergence": "EXTERNE" if found != row.get("base_sha256") else None}
    return "relue : le texte prévu n'y est pas"


def _reopen(dossier: dict[str, Any], item: dict[str, Any], row: dict[str, Any]) -> None:
    """A destination that moved away sends its line back to a person. No file is changed."""
    if cd.effective_state(item) not in {"VERIFIE", "PROPOSE"} or item.get("invalidations"):
        return
    item["invalidations"] = [{"at": now(), "analysis_id": None, "differences": [{
        "field": f"destination {row['to']}", "before": row.get("expected_sha256"),
        "after": row.get("observed_sha256")}]}]
    cd._history(dossier, "perimer", item=item["id"], previous=copy.deepcopy(item["decision"]),
                differences=item["invalidations"][0]["differences"], by="relecture")


def check(project: Path, identifier: str, name: str, kind: str) -> str:
    """Read a line's destinations again, then write what was seen. Never sends."""
    reference, rows = rows_to_check(project, identifier, name, kind)
    try:
        if kind == GITHUB:
            facts: dict[str, Any] = look_at_github(rows)
        else:
            facts = {}
            for row in rows:
                block, _type, text = notion_write._block(row["page"], row["block"])
                facts[row["to"]] = (text, str(block.get("last_edited_time")))
                keep_text(reference, row["page"], row["block"], text,
                          str(block.get("last_edited_time")), "relecture")
    except (OSError, ValueError) as exc:
        _unreadable(reference, identifier, name, [row["to"] for row in rows], str(exc))
        raise
    said = []
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        item = _line(dossier, name)
        for seen in rows:
            current = find(item, seen["to"])
            if current is None or current.get("at") != seen.get("at"):
                raise PublicationStateError("le dossier a changé pendant la relecture : recommencer")
            text = (_judge_github(item, current, facts[seen["to"]]) if kind == GITHUB
                    else _judge_notion(item, current, *facts[seen["to"]]))
            if current["state"] == OBSOLETE and seen["state"] == VERIFIED:
                _reopen(dossier, item, current)
            said.append(f"{current['to']} : {text}")
        cd._history(dossier, "relire-destinations", item=name, by="relecture",
                    results=copy.deepcopy(said))
        if _settle(dossier, item, "publication"):
            said.append(f"{name} : VERIFIE, toutes ses destinations sont conformes")
        elif kind == GITHUB and all(row["state"] == VERIFIED for row in item["destinations"]
                                    if tracked(row) and row["kind"] == GITHUB):
            head = facts[rows[0]["to"]]["head"]
            said.append(f"`/depot actualiser {rows[0]['repository']} {head}` met la copie du "
                        "projet au même commit")
        _save(reference, dossier, required=True)
    return " ; ".join(said)


def confirm_merges(project: Path, repository: str) -> list[str]:
    """After a refresh: the copy shows bytes, only the pull request says that it was merged.
    Same approved reading of the same repository; a failure leaves the row unproven."""
    if not (project / cd.CHANGES).is_dir():
        return []
    said = []
    for dossier in cd.list_dossiers(project, repository=repository, include_closed=False):
        for item in dossier["items"]:
            if any(tracked(row) and row["kind"] == GITHUB and row["operation"] == DRAFT
                   and row["state"] in {ATTEMPTED, UNCERTAIN} and row["repository"] == repository
                   for row in item.get("destinations", [])):
                try:
                    said.append(check(project, dossier["id"], item["id"], GITHUB))
                except (OSError, ValueError) as exc:
                    said.append(f"{item['id']} : PR non relue ({exc}), rien n'est déclaré publié")
    return said


def _unreadable(reference: Path, identifier: str, name: str, places: list[str],
                reason: str) -> None:
    """An unreachable destination is not a conform one: a past proof has to be read again."""
    with contextlib.suppress(OSError, ValueError), cd._lock(reference):
        dossier = _open(reference, identifier)
        item = _line(dossier, name)
        for place in places:
            row = find(item, place)
            if row is not None:
                row["check"] = {"at": now(), "result": "INACCESSIBLE", "reason": reason[:300]}
                row["recheck"] = "la dernière relecture a échoué"
        cd._history(dossier, "relecture-impossible", item=name, by="relecture",
                    destinations=places, reason=reason[:300])
        _save(reference, dossier, required=True)


def follow(project: Path, identifier: str, name: str, page: str, block: str) -> str:
    """Read a Notion block for the first time: the common version of later comparisons."""
    reference, _dossier, item = line_context(project, identifier, name)
    if find(item, notion_place(page, block)) is not None:
        raise PublicationStateError("ce bloc est déjà suivi pour cette ligne : `/page verifier "
                                    f"{identifier} {name}`")
    found, _type, text = notion_write._block(page, block)
    edited = str(found.get("last_edited_time"))
    keep_text(reference, page, block, text, edited, "première lecture")
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        item = _line(dossier, name)
        if find(item, notion_place(page, block)) is not None:
            raise PublicationStateError("ce bloc est déjà suivi pour cette ligne")
        row = new_row(NOTION, FOLLOWED, item, page=page, block=block)
        row |= {**_observed(row, digest(text), f"bloc modifié le {edited}"),
                "base_sha256": digest(text)}
        item.setdefault("destinations", []).append(row)
        cd._history(dossier, "suivre-destination", item=name, destination=row["to"])
        _save(reference, dossier)
    return (f"bloc suivi pour {name}, son texte est gardé en privé. Il n'est pas déclaré conforme : "
            f"`/changement divergence {identifier} {name}`")


# ---------------------------------------------------------- the private previous text

def keep_text(project: Path, page: str, block: str, text: str, edited: str, why: str,
              **more: Any) -> Path:
    """The words a block had, on this PC only (0600). Never sent, exported nor journalled."""
    folder = project / TEXTS
    assert_no_symlinks(project / "context", label="textes Notion")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
    known = kept_texts(project, block)
    if known and why == "relecture" and known[-1]["sha256"] == digest(text):
        return folder / str(known[-1]["file"])
    path = folder / f"{re.sub(r'[^0-9]', '', now())[:20]}-{secrets.token_hex(4)}.json"
    write_json(path, {"page": page, "block": block, "text": text, "sha256": digest(text),
                      "edited": edited, "at": now(), "why": why, "private": True, **more},
               mode=0o600)
    return path


def kept_texts(project: Path, block: str | None = None) -> list[dict[str, Any]]:
    folder = project / TEXTS
    if folder.is_symlink():
        raise PublicationStateError("textes Notion : dossier lié refusé")
    rows = [{**read_json(path), "file": path.name} for path in sorted(folder.glob("*.json"))]
    return [row for row in rows if block is None or row.get("block") == block]


# -------------------------------------------------- a new reference of the repository

def _returned(item: dict[str, Any], repository: str, state: State) -> dict[str, str]:
    """Files of this line that now hold, in the repository, exactly what was proposed."""
    wanted = {row["to"]: str(row["expected_sha256"]) for row in item.get("destinations", [])
              if tracked(row) and row["kind"] == GITHUB and row.get("expected_sha256")
              and row["repository"] == repository}
    if cd.effective_state(item) == "PROPOSE":
        wanted |= _required(item, repository)
    prefix = f"github:{repository}:"
    return {place.removeprefix(prefix): sha256 for place, sha256 in wanted.items()
            if cd._content_sha(state, place.removeprefix(prefix)) == sha256}


def committed(project: Path, repository: str, target: dict[str, Any],
              remote: Any = None) -> State | None:
    """The copy of GitHub itself: a local delivery never confirms what is remote, and neither
    does a copy that came from a backup or from another computer."""
    commit = cd._reference_commit(target)
    github = remote.get("github") if isinstance(remote, dict) else None
    if commit is None or isinstance(github, dict) and str(github.get("state")) in {
            "LOCAL_SNAPSHOT_AFTER_RESTORE", "LOCAL_SNAPSHOT_AFTER_IMPORT"}:
        return None
    with contextlib.suppress(OSError, ValueError, KeyError):
        return cd._snapshot_for_ref(project, repository, {"commit": commit})
    return None


def confirm_remote(project: Path, repository: str, commit: str) -> None:
    """GitHub just answered that its main branch is still at the commit kept here."""
    if not (project / cd.CHANGES).is_dir():
        return
    with cd._lock(project):
        state = cd._load_state(project)
        row = cd._repo_state(state, repository)
        row["remote"] = {**(row.get("remote") or {}), "github": {
            "at": now(), "commit": commit, "state": "LOCAL_SNAPSHOT_KNOWN"}}
        cd._write(project / cd.STATE, state)
        copy_of_main = cd._snapshot_for_ref(project, repository, {"commit": commit})
        for dossier in cd.list_dossiers(project, repository=repository, include_closed=False):
            for item in dossier["items"]:
                observe(dossier, item, copy_of_main, commit)
                _settle(dossier, item, "publication")
            _save(project, dossier, required=True)


def own_returns(dossier: dict[str, Any], state: State | None, after: State) -> set[str]:
    """Documents that changed only because our own publication came back."""
    repository = dossier["source"]["repository"]
    return set() if state is None else {
        path for item in dossier["items"]
        for path, sha256 in _returned(item, repository, state).items()
        if cd._content_sha(after, path) == sha256}


def quiet(groups: dict[str, dict[str, Any]], returned: set[str]) -> list[str]:
    """No loop: our own text coming back gives no new clue. A demonstrated contradiction or a
    rule written by a person is always kept. Returns what was set aside, to be recorded."""
    aside = []
    for target in list(groups):
        kept = []
        for reason in groups[target]["reasons"]:
            if reason.get("source") in returned and reason["kind"] in {
                    "OBSERVED", "COMPUTED", "SUGGESTED"}:
                aside.append(f"{target} : {reason.get('reason') or reason.get('code')}")
            else:
                kept.append(reason)
        groups[target]["reasons"] = kept
        if not kept:
            del groups[target]
    return aside


def observe(dossier: dict[str, Any], item: dict[str, Any], state: State | None,
            commit: str | None) -> bool:
    """Compare a line's GitHub rows with a commit just imported. ``True`` when the document of
    the line only became what had been proposed."""
    if state is None or commit is None:
        return False
    repository = dossier["source"]["repository"]
    returned = _returned(item, repository, state)
    reference = f"copie de {repository} au commit {commit}"
    for path, sha256 in returned.items():
        place = github_place(repository, path)
        row = find(item, place)
        if row is None:
            row = new_row(GITHUB, BY_HAND, item, repository=repository, path=path, commit=commit)
            row["expected_sha256"] = sha256
            item.setdefault("destinations", []).append(row)
        same = row.get("expected_sha256") == sha256
        if not tracked(row) or row["state"] == REFUSED or (
                row["state"] == VERIFIED and same and not row.get("recheck")):
            continue
        if row["state"] in {ATTEMPTED, UNCERTAIN} and row["operation"] == DRAFT:
            # The bytes came back; whether our pull request brought them is another question.
            row |= {**_observed(row, sha256, reference), "divergence": TO_CONFIRM,
                    "recheck": row.get("recheck")}
            continue
        if not same or not (row["operation"] == DRAFT and _merged(row)):
            _by_other_hands(row, sha256, reference,
                            "contenu proposé retrouvé dans le nouveau commit, sans PR d'ici")
            if _wanted_now(item, row):
                row["basis_sha256"] = basis_sha256(item)
        if row.get("basis_sha256") != basis_sha256(item):
            _too_old(row, _observed(row, sha256, reference))
            continue
        _verify(row, sha256, reference, "contenu approuvé retrouvé dans le nouveau commit")
        cd._history(dossier, "destination-verifiee", item=item["id"], destination=row["to"],
                    commit=commit, by="analysis")
    for row in item.get("destinations", []):
        if not tracked(row) or row["kind"] != GITHUB or row["repository"] != repository \
                or row["path"] in returned:
            continue
        found = cd._content_sha(state, row["path"])
        seen = _observed(row, found, reference)
        if row["state"] == VERIFIED:
            step(row, OBSOLETE, "le fichier du dépôt a changé depuis sa vérification",
                 divergence="EXTERNE", **seen)
        elif row["state"] in {PREPARED, APPROVED} and row.get("commit") != commit:
            step(row, OBSOLETE, "nouvelle référence du dépôt : aperçu et code à refaire")
        elif row["state"] in {ATTEMPTED, UNCERTAIN} and found != row.get("base_sha256"):
            # Merged with other words, or changed by someone else: only a reading can tell.
            row["divergence"] = "A_ECLAIRCIR"
    decision = item.get("decision") or {}
    wanted = _required(item, repository)
    return decision.get("state") == "PROPOSE" and bool(wanted) and \
        {place.split(":", 2)[2] for place in wanted} <= set(returned)


def _own_fields(item: dict[str, Any], observed: dict[str, Any]) -> set[str]:
    """What moves by itself when the document is published: its bytes, and the value it declares.
    A declared value that disagrees with its authority, or that nobody could read, is no return."""
    sources = observed.get("sources") or {}
    return {"document", f"sources.{item['target']}", *(
        f"sources.{rule}:document" for rule in observed.get("rules") or {}
        if sources.get(f"{rule}:document") == sources.get(rule)
        and not str(sources.get(rule)).startswith("NOT_CHECKED"))}


def accept_return(dossier: dict[str, Any], item: dict[str, Any], observed: dict[str, Any],
                  changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The document changed because it was published: that alone reopens nothing."""
    repository = dossier["source"]["repository"]
    if observed.get("document") != _required(item, repository).get(
            github_place(repository, item["target"])):
        return changes  # a local delivery wrote something else since
    own = _own_fields(item, observed)
    left = [row for row in changes if row["field"] not in own]
    if not left:
        item["decision"]["context"] = copy.deepcopy(observed)
        cd._history(dossier, "publication-revenue", item=item["id"], by="analysis")
        _settle(dossier, item, "publication")
    return left


def outdated(item: dict[str, Any], changes: list[dict[str, Any]]) -> None:
    """The sources moved: what was published was true for the previous ones only, on GitHub as
    on Notion. The file itself changing is not that: ``observe`` compares its bytes."""
    moved = [row for row in changes if not str(row["field"]).startswith("destination ")]
    for row in item.get("destinations", []):
        old = tracked(row) and row.get("basis_sha256") != basis_sha256(item)
        if not tracked(row) or not (moved or old):
            continue
        if row["state"] == VERIFIED and (old or row["kind"] == NOTION):
            # The last reading is older than the change: a person cannot judge from it.
            step(row, OBSOLETE, "les sources ou le document ont changé depuis cette publication",
                 observed_sha256=None)
        elif row["state"] in {PREPARED, APPROVED}:
            step(row, OBSOLETE, "le contexte de la décision a changé : aperçu et code à refaire")
        elif row["state"] in {ATTEMPTED, UNCERTAIN} and row["kind"] == GITHUB and old:
            row["divergence"] = SOURCES_MOVED


def unsettle(dossier: dict[str, Any], why: str, *, since: str | None = None) -> bool:
    """After a restore or an import: this file may be older than GitHub and Notion. Said once:
    a second restore adds nothing to a row nobody read since. ``since``: rows that moved or were
    read after this moment are left as they are."""
    touched = False
    for item in dossier["items"] if dossier.get("closed") is None else []:
        for row in item.get("destinations", []):
            if not tracked(row) or row["state"] == REFUSED:
                continue
            # A date still to come proves nothing: the clock of the backup was ahead.
            if since and any(since < str(row.get(name) or "") <= now()
                             for name in ("at", "observed_at")):
                continue
            if row["state"] in {PREPARED, APPROVED, ATTEMPTED}:
                step(row, UNCERTAIN, why)
            elif row.get("recheck") == why:
                continue
            touched = True
            row["recheck"] = why
    if touched:
        cd._history(dossier, "destinations-a-relire", by="reprise", why=why)
    return touched


# ----------------------------------------------------------------- what a person reads

def _verify_command(row: dict[str, Any]) -> str:
    return "`/depot verifier DOSSIER LIGNE`" if row.get("kind") == GITHUB \
        else "`/page verifier DOSSIER LIGNE`"


def advice(identifier: str, item: dict[str, Any], row: dict[str, Any]) -> str:
    """The next thing a person can do, in one sentence."""
    name = f"{identifier} {item['id']}"
    if not tracked(row):
        return "destination d'un ancien format : à vérifier à la main"
    op = "depot" if row["kind"] == GITHUB else "page"
    verify = f"`/{op} verifier {name}`"
    prepare_again = ("nouvel aperçu et nouveau code dans la conversation de la mission "
                     "(`/depot livrables`)" if row["kind"] == GITHUB else
                     f"nouvel aperçu et nouveau code : `/page modifier <lien> pour {name}`")
    refuse = f"`/changement destination {name} N refuser raison`"
    if row.get("recheck") and row["state"] != REFUSED:
        return f"relire d'abord, rien n'est renvoyé : {verify}"
    if row["state"] == ATTEMPTED and row.get("divergence") == SOURCES_MOVED:
        return (f"les sources ont changé : ferme cette PR sur GitHub, {verify}, puis prépare une "
                "nouvelle version")
    if row["state"] == ATTEMPTED and row.get("receipt_state") == "DONE":
        return f"relis la PR sur GitHub et fusionne-la ou ferme-la, puis {verify}"
    if row["state"] == VERIFIED:
        return "rien à faire"
    if row["operation"] == FOLLOWED:
        return (f"compare (`/changement divergence {name}`), puis `/changement destination {name} N "
                "conforme raison`, ou prépare une modification")
    return {
        PREPARED: "taper le code reçu, ou refaire l'aperçu s'il a plus de 15 minutes",
        APPROVED: f"envoi en cours, ou interrompu : {verify}",
        ATTEMPTED: f"envoi en cours, ou interrompu : {verify}",
        UNCERTAIN: f"relire avant tout nouvel envoi : {verify} ; si rien ne permet de savoir, "
                   f"{refuse}",
        FAILED: f"{prepare_again} ; ou {refuse}",
        OBSOLETE: f"{prepare_again} ; ou {refuse} ; ou, si le texte reste juste, {verify} puis "
                  f"`/changement destination {name} N conforme raison`",
        REFUSED: "classer la ligne ; un nouvel aperçu reste possible",
        UNVERIFIED: verify,
    }[row["state"]]


def left_open(dossier: dict[str, Any]) -> list[str]:
    """Sendings a person still has to look at on GitHub or Notion when a dossier is given up."""
    return [f"{row['to']} : {row['state']}" + (f" ({row['result']})" if row.get("result") else "")
            for item in dossier["items"] for row in item.get("destinations", [])
            if tracked(row) and row["state"] in {APPROVED, ATTEMPTED, UNCERTAIN}]


def summary(dossier: dict[str, Any]) -> list[str]:
    """One line per kind of destination, for the status of a dossier."""
    rows = [(item, row) for item in dossier["items"] for row in item.get("destinations", [])]
    lines = []
    for label, kind in (("GitHub", GITHUB), ("Notion", NOTION), ("Autre", None)):
        chosen = [row for _item, row in rows if row.get("kind") == kind]
        if not chosen:
            continue
        states: dict[str, int] = {}
        for row in chosen:
            state = "A_RELIRE" if row.get("recheck") else str(row.get("state", UNVERIFIED))
            states[state] = states.get(state, 0) + 1
        lines.append(f"Destinations {label} : " + ", ".join(
            f"{count} {state}" for state, count in sorted(states.items())))
    if lines:
        lines.append(f"Détail des destinations : `/changement destinations {dossier['id']}`.")
    return lines


def readings(dossiers: list[dict[str, Any]], before: list[str] | None) -> dict[str, Any]:
    """Which followed destinations were read again, and which were not. Reading one says nothing
    of the others. ``before``: dossiers already closed when this copy was restored or imported,
    whose readings belong to the past; ``None`` when nobody knows, so every closed one counts."""
    read: dict[str, dict[str, str]] = {GITHUB: {}, NOTION: {}}
    places: set[str] = set()
    for dossier in dossiers:
        past = dossier.get("closed") is not None and (before is None or dossier["id"] in before)
        for item in dossier["items"]:
            for row in item.get("destinations", []):
                if row.get("state") == REFUSED:
                    continue
                places.add(str(row["to"]))
                if tracked(row) and row.get("observed_at") and not row.get("recheck") and not past:
                    kind = read[row["kind"]]
                    kind[row["to"]] = max(kind.get(row["to"], ""), str(row["observed_at"]))
    known = {place for kind in read.values() for place in kind}
    return {"read": {kind: max(rows.values()) for kind, rows in read.items() if rows},
            "unread": sorted(places - known)}


def _short(value: Any) -> str:
    return str(value)[:12] if value else "inconnue"


def _render_row(dossier: dict[str, Any], item: dict[str, Any], number: int,
                row: dict[str, Any], *, detail: bool) -> list[str]:
    state = str(row.get("state", UNVERIFIED))
    lines = [f"{number}. {exact(row['to'])} · **{state}**"
             + (" · à relire" if row.get("recheck") else "")
             + f" : {exact(str(row.get('reason') or MEANING.get(state, 'état inconnu')))}"]
    if not tracked(row):
        return [*lines, "   " + advice(dossier["id"], item, row)]
    if (row.get("remote") or {}).get("step") in PULLS:
        step_text = PULLS[row["remote"]["step"]]
        lines.append(f"   PR : {row.get('result')}" + (
            "" if step_text == row.get("reason") else f" · {step_text}"))
    if row.get("divergence"):
        lines.append(f"   Divergence observée ({row['divergence']}) : "
                     f"`/changement divergence {dossier['id']} {item['id']}`")
    if detail:
        lines += [
            f"   Opération : {OPERATIONS[row['operation']]}"
            + (f" · branche {row['branch']} · départ {_short(row['commit'])}"
               if row.get("branch") else ""),
            f"   Version attendue : {_short(row.get('expected_sha256'))} · version observée : "
            f"{_short(row.get('observed_sha256'))}"
            + (f" ({exact(str(row['observed_ref']))})" if row.get("observed_ref") else ""),
            "   Dates : " + (", ".join(
                f"{label} {str(row[key])[:16]}" for label, key in (
                    ("préparée", "prepared_at"), ("approuvée", "approved_at"),
                    ("tentée", "attempted_at"), ("relue", "observed_at"),
                    ("vérifiée", "verified_at")) if row.get(key)) or "aucune"),
        ]
        if row.get("receipt"):
            lines.append(f"   Reçu : {row.get('receipt_state')} · projet `{row.get('project')}` · "
                         f"{row['receipt']}")
        if row.get("proof"):
            lines.append(f"   Preuve : {exact(str(row['proof']))}")
        if (row.get("check") or {}).get("result") == "INACCESSIBLE":
            lines.append(f"   Dernière relecture impossible le {row['check']['at'][:16]} : "
                         f"{exact(str(row['check']['reason']))}")
        lines += [f"   {str(event['at'])[:16]} · {event['from'] or 'début'} → {event['to']} · "
                  f"{exact(str(event['why']))}" for event in row["history"][-8:]]
    return [*lines, "   À faire : " + advice(dossier["id"], item, row).replace(" N ", f" {number} ")]


def _by_hand(item: dict[str, Any]) -> list[str]:
    """What the proposal contains and no tool sends: said each time, never dropped."""
    if cd.effective_state(item) != "PROPOSE":
        return []
    return [f"   À placer à la main : {exact(str(row['path']))} (jamais envoyé d'ici)"
            for row in item["decision"].get("proposal", {}).get("files", [])
            if not row.get("destination")]


def render(reference: Path, identifier: str, name: str | None = None) -> str:
    """Offline. Each destination on its own lines, with what is left to do."""
    dossier = cd.load_dossier(reference, identifier)
    items = [_line(dossier, name)] if name else dossier["items"]
    closure = cd._project_closure(reference, dossier)
    lines = [f"Dossier `{identifier}` · état : {closure['state']}"]
    if closure["state"] == "PUBLIE_EN_PARTIE":
        lines.append("**Publication partielle** : ce qui est vérifié n'est pas refait.")
    shown = 0
    for item in items:
        rows, hand = item.get("destinations", []), _by_hand(item)
        waiting = [place for place in _required(item, dossier["source"]["repository"])
                   if find(item, place) is None] if cd.effective_state(item) == "PROPOSE" else []
        if not (rows or hand or waiting or name):
            continue
        shown += 1
        lines += ["", f"**{item['id']}** · {exact(item['target'])} · {cd.effective_state(item)}"]
        for number, row in enumerate(rows, 1):
            lines += _render_row(dossier, item, number, row, detail=name is not None)
        lines += [f"   Pas encore préparée : {exact(place)}" for place in waiting] + hand
        if cd.effective_state(item) == "PROPOSE" and (
                missing := published(item, dossier["source"]["repository"])):
            lines.append("   Avant VERIFIE : " + exact(" ; ".join(missing)))
    if name is None and any(
            cd.effective_state(item) == "PROPOSE" for item in dossier["items"]):
        lines += ["", f"`/depot ensemble {identifier}` montre ce qui peut partir avec un seul "
                      "code, dans la conversation du projet de référence."]
    if not shown:
        lines.append("Aucune destination suivie : rien n'a été préparé ni publié d'ici.")
    return "\n".join([*lines, "", "Ces états viennent de la dernière lecture demandée, pas d'une "
                      "surveillance."])


def view(dossier: dict[str, Any], item: dict[str, Any]) -> list[dict[str, Any]]:
    """For the read-only tool of the mentor: explains, holds no code and no Notion text."""
    rows = []
    for row in item.get("destinations", []):
        if not tracked(row):
            rows.append(copy.deepcopy(row))
            continue
        rows.append({
            **{key: row.get(key) for key in (
                "to", "kind", "operation", "state", "reason", "branch", "commit", "mission",
                "prepared_at", "approved_at", "attempted_at", "verified_at", "observed_at",
                "observed_ref", "result", "receipt_state", "divergence", "recheck", "check")
               if row.get(key) is not None},
            "expected": _short(row.get("expected_sha256")),
            "observed": _short(row.get("observed_sha256")),
            "pull_request": PULLS.get(str((row.get("remote") or {}).get("step"))),
            "meaning": MEANING[row["state"]],
            "next_action": advice(dossier["id"], item, row),
        })
    return rows


def render_divergence(reference: Path, identifier: str, name: str) -> str:
    """Both sides and the last common version, when it is known. Nothing is merged."""
    dossier = cd.load_dossier(reference, identifier)
    item = _line(dossier, name)
    lines = [f"Ligne {name} · {exact(item['target'])} · {cd.effective_state(item)}", "",
             "Changements de la référence technique dans ce dossier : "
             + (", ".join(exact(row["path"]) for row in dossier["changes"][:10]) or "aucun")]
    for invalidation in item.get("invalidations", []):
        lines.append("Depuis ta décision : " + exact("; ".join(
            cd._difference_text(row) for row in invalidation["differences"][:8])))
    for number, row in enumerate(item.get("destinations", []), 1):
        lines += ["", *_render_row(dossier, item, number, row, detail=False)]
        if not tracked(row) or row["kind"] != NOTION:
            if tracked(row):
                lines.append(f"   Attendue {_short(row.get('expected_sha256'))}, observée "
                             f"{_short(row.get('observed_sha256'))}, départ commun "
                             f"{_short(row.get('base_sha256'))}")
            continue
        texts = {text["sha256"]: text for text in kept_texts(reference, row["block"])}
        common, seen = (texts.get(str(row.get(key))) for key in ("base_sha256", "observed_sha256"))
        lines.append("   Dernière version commune : " + (
            f"lue le {common['at'][:16]}" if common else
            "**aucune base fiable** : le texte de départ n'est pas gardé"))
        for label, value in (("texte commun", common), ("texte observé", seen)):
            if value is not None and (label == "texte commun" or seen != common):
                lines += [f"   {label} :", *(f"   > {exact(part)}  "
                                             for part in value["text"].split("\n")[:40])]
    lines += ["", "Rien n'est fusionné et aucun code n'est modifié. À toi de trancher, avec "
              f"`/changement trancher {identifier} {name} CHOIX raison` :",
              *(f"- `{key}` : {text}" for key, text in CHOICES.items()),
              "`reporter` demande `--until AAAA-MM-JJ`."]
    return "\n".join(lines)


def settle_divergence(reference: Path, identifier: str, name: str, choice: str, note: str,
                      until: str | None) -> str:
    """One of the five decisions of the contract (§17). None of them writes a document."""
    if choice not in CHOICES:
        raise PublicationStateError("choix inconnu : " + ", ".join(CHOICES))
    if not note.strip():
        raise PublicationStateError("une raison écrite est requise")
    states = {"reference": "A_ACTUALISER", "garder": "DIFFERENCE_VOULUE", "reporter": "REPORTE"}
    if choice in states:
        item = _line(cd.load_dossier(reference, identifier), name)
        if choice != "reference" and cd.effective_state(item) == "PROPOSE":
            if choice == "reporter" and not until:
                raise PublicationStateError("`reporter` demande `--until AAAA-MM-JJ`")
            cd.decide(reference, identifier, name, "A_EXAMINER", note)
        cd.decide(reference, identifier, name, states[choice], note, until=until)
        return (f"{name} : {states[choice]}, {CHOICES[choice]}." + (
            f" Suite : `/changement mission {identifier} {name}`." if choice == "reference" else ""))
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        item = _line(dossier, name)
        item.setdefault("requests", []).append({"at": now(), "kind": choice, "note": note.strip()})
        cd._history(dossier, "noter-demande", item=name, kind=choice, note=note.strip())
        _save(reference, dossier)
    return (f"Demande notée pour {name}, sans rien modifier : la ligne reste "
            f"{cd.effective_state(item)}." + (
                " Ouvre une conversation vide et crée un projet séparé (`/creer`), avec son plan "
                "et ses approbations." if choice == "technique" else ""))


def judge(reference: Path, identifier: str, name: str, number: str, verdict: str,
          note: str) -> str:
    """A person closes one destination: refused, or a followed text found right as it is."""
    if verdict not in {"refuser", "conforme"} or not note.strip():
        raise PublicationStateError("usage : `/changement destination ID LIGNE N "
                                    "refuser|conforme raison`")
    with cd._lock(reference):
        dossier = _open(reference, identifier)
        item = _line(dossier, name)
        rows = item.get("destinations", [])
        if not number.isdigit() or not 1 <= int(number) <= len(rows):
            raise PublicationStateError("numéro de destination inconnu : "
                                        f"`/changement destinations {identifier} {name}`")
        row = rows[int(number) - 1]
        if not tracked(row):
            raise PublicationStateError("destination d'un ancien format : à garder telle quelle")
        if verdict == "conforme":
            # Only for a text just read, followed or published for older sources. The bytes are
            # named in the proof; an uncertain sending is never settled by a sentence.
            if row.get("recheck") or not row.get("observed_sha256") \
                    or row["operation"] != FOLLOWED and row["state"] != OBSOLETE:
                raise PublicationStateError(
                    "`conforme` ne vaut que pour un contenu relu depuis le dernier changement ; "
                    "une publication se vérifie par relecture (`verifier`)")
            if row["kind"] == GITHUB and not (
                    _merged(row) and row["observed_sha256"] == row.get("expected_sha256")):
                row |= {"operation": BY_HAND, "approved_at": None, "approved_sha256": None}
            step(row, VERIFIED, note.strip(), expected_sha256=row["observed_sha256"],
                 base_sha256=row["observed_sha256"], divergence=None, verified_at=now(),
                 context_sha256=context_sha256(item), basis_sha256=basis_sha256(item),
                 proof=f"jugé conforme par une personne · {row.get('observed_ref')} · SHA-256 "
                       f"{row['observed_sha256']}")
        elif row["state"] in {ATTEMPTED, APPROVED} and row.get("receipt_state") != "DONE":
            raise PublicationStateError("envoi en cours ou interrompu : `/changement reprendre`, "
                                        "puis relire la destination")
        elif row["state"] == ATTEMPTED \
                and (row.get("check") or {}).get("result") != "INACCESSIBLE":
            raise PublicationStateError("une PR est ouverte : ferme-la sur GitHub, puis relis la "
                                        "destination")
        else:
            step(row, REFUSED, note.strip(), recheck=None)
            # The draft and the Notion page are independent: only the file itself is the proposal.
            if row["kind"] == GITHUB and cd.effective_state(item) == "PROPOSE":
                previous = copy.deepcopy(item["decision"])
                item["decision"], item["invalidations"] = None, []
                cd._history(dossier, "refuser-destination", item=name, previous={
                    "decision": previous, "invalidations": []}, destination=row["to"],
                    note=note.strip())
        cd._history(dossier, "juger-destination", item=name, destination=row["to"],
                    verdict=verdict, note=note.strip())
        _settle(dossier, item, "publication")
        _save(reference, dossier)
        return (f"{row['to']} : {row['state']}. La ligne {name} est {cd.effective_state(item)}.")


def command(reference: Path, action: str, words: list[str], *,
            until: str | None = None) -> str:
    """``/changement destinations|destination|divergence|trancher``. Offline."""
    if action == "destinations" and len(words) in (1, 2):
        return render(reference, *words)
    if action == "divergence" and len(words) == 2:
        return render_divergence(reference, *words)
    if action == "destination" and len(words) >= 5:
        return judge(reference, words[0], words[1], words[2], words[3], " ".join(words[4:]))
    if action == "trancher" and len(words) >= 4:
        return settle_divergence(reference, words[0], words[1], words[2],
                                 " ".join(words[3:]), until)
    raise PublicationStateError(
        "usage : `/changement destinations ID [LIGNE]`, `divergence ID LIGNE`, `trancher ID LIGNE "
        "CHOIX raison`, `destination ID LIGNE N refuser|conforme raison`")


def pair_of(name: str) -> str | None:
    return change_missions._sibling(name)


def pair_warning(name: str, contents: dict[str, bytes]) -> str:
    """Values written in only one half of a diagram: a sign that they were not made together."""
    other = pair_of(name)
    if not name.endswith(".drawio") or other not in contents:
        return ""
    values = []
    for path in (name, other):
        text = document_signals.graphic_text(path, contents[path].decode("utf-8", "replace"))
        values.append(set(re.findall(r"[\w.]*\d[\w.]*", text)))
    alone = sorted(values[0] ^ values[1])
    return (f"{name} et son SVG n'affichent pas les mêmes valeurs ({', '.join(alone[:8])}) : ouvre "
            "les deux avant d'approuver." if alone else "")
