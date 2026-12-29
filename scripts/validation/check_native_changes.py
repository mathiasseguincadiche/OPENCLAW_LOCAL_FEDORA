#!/usr/bin/env python3
"""G11-5A on the pinned candidate: a change followed from its delivery to its closure.

Everything is typed in a conversation of the real Gateway: production configuration, real
toolkit, worker, codes and detached process. Scripted Ollama, synthetic GitHub and Notion on
loopback (``fake_remotes.FakeForge``), invented tokens, one throwaway runtime per ``--step``.
Verdicts carry the numbers of the G11 matrix. No real model, account or project is touched;
``--opsdesk`` only reads a local clone.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import shutil
import sys
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_missions as missions  # noqa: E402
import check_native_projects as projects  # noqa: E402
import check_native_remote as remote  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import fake_remotes  # noqa: E402
import g11_provenance  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import change_dossier as cd  # noqa: E402
from clawfedora import change_missions as cm  # noqa: E402
from clawfedora import remote_tokens  # noqa: E402
from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.project_common import read_json, write_json  # noqa: E402

GITHUB, PAGE, BLOCK = fake_remotes.REPO, fake_remotes.PAGE, fake_remotes.BLOCK
LINK = f"https://www.notion.so/Page-synth-{PAGE}#{BLOCK}"
VERSION, GUIDE, OPS, LOST = "VERSION.txt", "docs/guide.md", "docs/exploitation.md", "docs/externe.md"
FIRST = "a" * 40
FILES = {VERSION: "16\n", GUIDE: "# Guide\n\nVersion 16.\n",
         OPS: "Relancer la version 16 chaque lundi.\n", "hors-sujet.md": "Rien à voir.\n"}
SENTENCE = "Le mot de passe du coffre est rangé dans le tiroir du haut."
ALPHA, BETA = "alpha-synth", "beta-synth"
# 40: two public commits, always the same ones, so that anybody can play this again.
OPS_CASE = {"before": "84e8cdb635552c946805a75f9517ef5fcc0b19fa",
            "after": "dcf5a5e39eea56183dd37784e9c4160d1cfb6ed4",
            "technical": "compose.yaml", "document": "docs/diagrams/README.md"}


class Model:
    """The scripted answers of the roles, for the project being conducted."""

    def __init__(self) -> None:
        self.project = Path()
        self.files: dict[str, str] = {}
        self.plan_of_reference: list[dict[str, Any]] = []
        self.asked: list[str] = []

    def __call__(self, messages: list[dict[str, Any]]) -> str | None:
        prompt = "\n".join(str(m.get("content")) for m in messages if m.get("role") == "user")
        kind = next((k for k, mark in (
            ("analysis", "Proposer analysis;"), ("plan", "Proposer plan;"),
            ("audit", "Session indépendante d'audit"),
            ("task", "Traite uniquement cette tâche du plan")) if mark in prompt), None)
        if kind is None:
            return None
        self.asked.append(kind)
        return json.dumps(getattr(self, kind)(prompt), ensure_ascii=False)

    def analysis(self, prompt: str) -> dict[str, Any]:
        found = re.search(r"Snapshot: (\S+)\. ", prompt)
        assert found
        index = read_json(Path(found.group(1)) / "context/ingestion/index.json")
        return {**{name: [] for name in (
            "objectives", "constraints", "deliverables", "ambiguities", "missing_information",
            "risks", "decisions_required")}, "summary": "La version change",
            "source_coverage": [{"document_id": row["document_id"], "status": "READ",
                                 "method": row["method"]} for row in index["documents"]]}

    def plan(self, prompt: str) -> dict[str, Any]:
        start = prompt.find('{"workstreams"')
        if cm.load(self.project) is None or start < 0:
            return {"workstreams": ["OPS"], "tasks": self.plan_of_reference}
        return dict(json.JSONDecoder().raw_decode(prompt[start:])[0])

    def _tasks(self) -> list[dict[str, Any]]:
        return list(read_json(self.project / "context/project_plan.json")["tasks"])

    def task(self, prompt: str) -> dict[str, Any]:
        task = max(self._tasks(), key=lambda row: prompt.rfind(row["expected_outputs"][0]))
        return {"files": {name: self.files[name] for name in task["expected_outputs"]},
                "summary": "fait"}

    def audit(self, _prompt: str) -> dict[str, Any]:
        return {"verdict": "PASS", "findings": [], "criteria": {
            task["id"]: [{"passed": True, "evidence": "relu",
                          "reference": task["expected_outputs"][0]}
                         for _ in task["acceptance_criteria"]] for task in self._tasks()}}


MODEL = Model()


class Change(remote.Remote):
    """The gestures of one person, all typed in a conversation."""

    fake: fake_remotes.FakeForge
    case: dict[str, Any]
    typed: list[str]

    def command(self, key: str, text: str, scopes: list[str] | None = None) -> dict[str, Any]:
        self.typed.append(text)
        started = time.monotonic()
        answer = super().command(key, text, scopes)
        print(f"{started:.0f} {text[:100]!r} -> {answer['answer'][:400]}", file=sys.stderr,
              flush=True)
        return answer

    def path(self, project: str) -> Path:
        return self.runtime / "projects" / project

    def dossiers(self, project: str = ALPHA) -> list[dict[str, Any]]:
        return cd.list_dossiers(self.path(project))

    def item(self, target: str = GUIDE, project: str = ALPHA) -> dict[str, Any]:
        return next(row for row in self.dossiers(project)[0]["items"] if row["target"] == target)

    def line(self, target: str = GUIDE, project: str = ALPHA) -> str:
        return f"{self.dossiers(project)[0]['id']} {self.item(target, project)['id']}"

    def state(self, target: str = GUIDE, project: str = ALPHA) -> str:
        return cd.effective_state(self.item(target, project))

    def row(self, kind: str, target: str = GUIDE) -> dict[str, Any]:
        return next((row for row in self.item(target).get("destinations", [])
                     if row.get("kind") == kind), {})

    def rows(self, target: str = GUIDE) -> dict[str, Any]:
        return {kind: self.row(kind, target).get("state") for kind in ("github", "notion")}

    def code(self, answer: str) -> str:
        found = re.search(r"/approuver (?:\w+) [A-Z0-9]{4}", answer)
        return found.group(0) if found else "/approuver mission ZZZZ"

    def job(self, key: str, command: str) -> str:
        self.command(key, command)
        return self.ended(key)

    def conduct(self, key: str, project: str,
                meanwhile: Callable[[], None] | None = None) -> dict[str, Any]:
        """From the analysis to the delivery, as a person does it. ``meanwhile``: what happens
        elsewhere once the writing is done and before the audit."""
        MODEL.project = self.path(project)
        out = {}
        for ask in ("/analyser", "/planifier"):
            out[ask] = self.job(key, ask)
            out[ask + " accord"] = self.text(key, self.code(self.text(key, "/valider")))[:300]
        if not MODEL.files:
            MODEL.files = rewritten(MODEL.project)
        for ask in ("/lancer", "/auditer", "/relire"):
            out[ask] = self.job(key, ask)
            if meanwhile and ask == "/lancer":
                meanwhile()
        asked, calls = len(MODEL.asked), len(self.fake.calls)
        out["/livrer"] = self.job(key, self.code(self.text(key, "/livrer")))
        out["delivery_asked"] = len(MODEL.asked) - asked
        out["delivery_calls"] = len(self.fake.calls) - calls
        out["status"] = str(read_json(MODEL.project / "project.json")["status"])
        MODEL.files = {}
        return out

    def open_mission(self, key: str, target: str = GUIDE, project: str = ALPHA) -> tuple[str, str]:
        """The line chosen, the mission created, and its own conversation."""
        identifier, item = self.line(target, project).split()
        if self.state(target, project) != "A_ACTUALISER":
            self.text(key, f"/changement decider {identifier} {item} A_ACTUALISER Version")
        shown = self.text(key, f"/changement mission {identifier} {item}")
        said = self.text(key, self.code(shown))
        name = re.search(r"`(maj-[^`]+)`", said)
        assert name, (shown[-600:], said)
        other = self.key(remote.CHEF)
        self.text(other, f"/projet {name.group(1)}")
        return other, name.group(1)

    def mission(self, key: str, target: str = GUIDE) -> tuple[str, str]:
        other, name = self.open_mission(key, target)
        done = self.conduct(other, name)
        assert self.state(target) == "PROPOSE", done
        return other, name

    def ours(self, key: str) -> None:
        """A first Notion text, approved alone: the block then comes from here."""
        self.approved(key, f"/page modifier {LINK} pour {self.line()}\nVersion 17, premier texte.")
        self.approved(key, "/page relire")

    def together(self, more: str = "") -> str:
        return f"/depot ensemble {self.line()}{more}"


def rewritten(mission: Path, old: str = "16", new: str = "17") -> dict[str, str]:
    """What a careful writer returns: the current text with the new version only."""
    request = cm.load(mission)
    assert request is not None
    return {name: (f"- {line['target']} : remplacer {old} par {new}\n"
                   if name.endswith(".modifications.md") else
                   (mission / "intake" / line["source"]).read_text(encoding="utf-8")
                   .replace(old, new))
            for line in request["items"] for name in line["outputs"]}


def _map(project: Path, documents: list[str], technical: str = VERSION,
         delivery: dict[str, str] | None = None) -> None:
    write_json(project / cd.MAP, {"schema": 1, "delivery_paths": delivery or {}, "checks": [
        {"id": f"r{number}", "kind": "review", "when": [technical], "review": [name],
         "strict": False} for number, name in enumerate(documents)]})


def delivered(s: Change, alpha: str) -> dict[str, Any]:
    """A reference project that really delivers its guide and a technical change."""
    s.approved(alpha, f"/depot lire {GITHUB} {FIRST}")
    _map(s.path(ALPHA), [GUIDE, OPS], delivery={
        "deliverables/base/guide.md": GUIDE, f"deliverables/base/{VERSION}": VERSION})
    MODEL.files = {"deliverables/base/guide.md": FILES[GUIDE],
                   f"deliverables/base/{VERSION}": "17\n"}
    MODEL.plan_of_reference = [{
        "id": "base", "role": "ingenieur-devops", "role_reason": "Rédiger.",
        "task_tier": "simple", "title": "Base", "objective": "Passer en version 17",
        "depends_on": [], "expected_outputs": sorted(MODEL.files),
        "acceptance_criteria": ["Fichiers présents"]}]
    return s.conduct(alpha, ALPHA)


def ready(s: Change, alpha: str) -> tuple[str, str]:
    """The usual start: delivery, same commit on GitHub, one audited proposal for the guide."""
    delivered(s, alpha)
    s.fake.commit({VERSION: "17\n"})
    s.approved(alpha, f"/depot actualiser {GITHUB}")
    return s.mission(alpha)


# ------------------------------------------------------------------------- the steps

def chain(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    out: dict[str, Any] = {"delivery": delivered(s, alpha), "opened": len(s.dossiers())}
    out["targets"] = sorted(row["target"] for row in s.dossiers()[0]["items"])
    out["short"] = s.command(alpha, "/changement liste")
    out["detail"] = s.command(alpha, f"/changement detail {s.line()}")
    out["detail_text"] = s.text(alpha, f"/changement detail {s.line()}")
    s.fake.commit({VERSION: "17\n"})
    out["same_commit"] = s.approved(alpha, f"/depot actualiser {GITHUB}")["end"]
    out["after_same_commit"] = len(s.dossiers())
    s.mission(alpha)
    s.ours(alpha)
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17, texte final.")
    out["listed"] = s.text(alpha, f"/depot ensemble {s.dossiers()[0]['id']}")
    out["group"] = s.approved(alpha, s.together())
    out["rows"], out["pulls"], out["blocks"] = s.rows(), len(s.fake.pulls), dict(s.fake.blocks)
    out["replayed"] = s.command(alpha, out["group"]["phrase"])
    out["early_closure"] = s.text(alpha, f"/changement clore {s.dossiers()[0]['id']} Fini")
    out["closed_too_early"] = bool(s.dossiers()[0].get("closed"))
    s.fake.merge(1)
    out["merged"] = s.approved(alpha, f"/depot actualiser {GITHUB}")["end"]
    out["after_merge"], out["line"], out["rows_end"] = len(s.dossiers()), s.state(), s.rows()
    s.text(alpha, f"/changement decider {s.line(OPS)} SANS_OBJET Conservé volontairement")
    out["closure"] = s.text(alpha, f"/changement clore {s.dossiers()[0]['id']} Tout est relu")
    out["closed"] = (s.dossiers()[0].get("closed") or {}).get("state")
    out["home"] = s.text(alpha, "/changement")
    return out


def stale(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    _key, mission = ready(s, alpha)
    out: dict[str, Any] = {}
    # 24: the words change after the code.
    phrase = s.phrase(s.text(alpha, s.together(":depot")))
    path = next(s.path(mission).glob("deliverables/maj-*/docs/guide.md"))
    kept = path.read_bytes()
    path.chmod(0o600)
    path.write_text("Autre texte\n", encoding="utf-8")
    done = len(s.fake.writes())
    s.command(alpha, phrase)
    out["changed_text"], out["changed_text_writes"] = s.ended(alpha), len(s.fake.writes()) - done
    path.write_bytes(kept)
    # 71, first case: the block changes between the reading and the code.
    s.ours(alpha)
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17, texte final.")
    phrase = s.phrase(s.text(alpha, "/page relire"))
    s.fake.blocks[BLOCK], s.fake.edited = "Ma note", s.fake.edited + 1
    done = len(s.fake.writes())
    s.command(alpha, phrase)
    out["block_changed"], out["block_writes"] = s.ended(alpha), len(s.fake.writes()) - done
    out["block"] = s.fake.blocks[BLOCK]
    # 58: the source moves while the code is on screen. 14: both sides moved.
    phrase = s.phrase(s.text(alpha, s.together(":depot")))
    out["group_code_shown"] = "ZZZZ" not in phrase
    s.fake.commit({VERSION: "18\n", GUIDE: "# Guide\n\nRéécrit sur GitHub.\n"})
    s.approved(alpha, f"/depot actualiser {GITHUB}")
    done = len(s.fake.writes())
    s.command(alpha, phrase)
    out["moved_source"] = s.ended(alpha)
    out["line_after"] = s.state()
    out["page"] = s.approved(alpha, f"/page verifier {s.line()}")["end"]
    out["divergence"] = s.command(alpha, f"/changement divergence {s.line()}")
    out["moved_writes"], out["pulls"] = len(s.fake.writes()) - done, len(s.fake.pulls)
    out["block_end"] = s.fake.blocks[BLOCK]
    return out


def both(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    """A whole evolution during which GitHub and Notion are changed at the same time."""
    ready(s, alpha)
    out: dict[str, Any] = {}
    s.ours(alpha)
    s.fake.commit({VERSION: "18\n", GUIDE: "# Guide\n\nVersion 17, ma phrase à garder.\n"})
    s.fake.blocks[BLOCK], s.fake.edited = "Ma note, version 17", s.fake.edited + 1
    s.approved(alpha, f"/depot actualiser {GITHUB}")
    s.approved(alpha, f"/page verifier {s.line()}")
    done = len(s.fake.writes())
    out["divergence"] = s.text(alpha, f"/changement divergence {s.line()}")
    out["choice"] = s.text(alpha, f"/changement trancher {s.line()} reference Passer en 18")
    out["writes_before_a_choice"] = len(s.fake.writes()) - done
    other, name = s.open_mission(alpha)
    MODEL.files = rewritten(s.path(name), "17", "18")
    s.conduct(other, name)
    out["proposed"] = s.state()
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nMa note, version 18")
    out["personal"] = [s.text(alpha, s.together(more)) for more in (":page", ":depot")]
    out["draft"] = s.approved(other, (
        f"/depot livrables {GITHUB} {s.fake.refs['main']} atelier/essai-deux "
        f"deliverables/maj-{s.item()['id']}"))
    out["note"] = s.approved(alpha, "/page relire")
    s.fake.merge(len(s.fake.pulls))
    s.approved(alpha, f"/depot actualiser {GITHUB}")
    out["line"], out["rows"], out["pulls"] = s.state(), s.rows(), len(s.fake.pulls)
    out["guide"], out["block"] = s.fake.commits[s.fake.refs["main"]][GUIDE], s.fake.blocks[BLOCK]
    s.text(alpha, f"/changement decider {s.line(OPS)} SANS_OBJET Conservé volontairement")
    out["closure"] = s.text(alpha, f"/changement clore {s.dossiers()[0]['id']} Tout est relu")
    out["closed"] = (s.dossiers()[0].get("closed") or {}).get("state")
    return out


def partial(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    ready(s, alpha)
    out: dict[str, Any] = {}
    s.ours(alpha)
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17, texte final.")
    phrase = s.phrase(s.text(alpha, s.together()))

    def written(method: str, path: str) -> None:
        """Someone writes in Notion while the first destination is being sent."""
        if method == "POST" and path.endswith("/pulls"):
            s.fake.blocks[BLOCK], s.fake.edited = "Ma note", s.fake.edited + 1

    s.fake.on_request = written
    s.command(alpha, phrase)
    out["group"], s.fake.on_request = s.ended(alpha), None
    out["rows"], out["note_kept"] = s.rows(), s.fake.blocks[BLOCK]
    out["pulls"] = len(s.fake.pulls)
    out["again"] = s.text(alpha, s.together())
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17 et ma note.")
    out["alone"] = s.approved(alpha, "/page relire")
    out["rows_end"], out["pulls_end"] = s.rows(), len(s.fake.pulls)
    return out


def lost(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    ready(s, alpha)
    out: dict[str, Any] = {}
    s.ours(alpha)
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17, texte final.")
    before = len(s.fake.writes())
    s.fake.lose = {f"POST /repos/{GITHUB}/pulls", f"PATCH /v1/blocks/{BLOCK}"}
    out["group"] = s.approved(alpha, s.together())
    s.fake.lose = set()
    out["rows"], out["writes"] = s.rows(), len(s.fake.writes()) - before
    out["again"] = s.text(alpha, s.together())
    s.approved(alpha, f"/depot verifier {s.line()}")
    s.approved(alpha, f"/page verifier {s.line()}")
    out["rows_end"], out["pulls"] = s.rows(), len(s.fake.pulls)
    out["writes_end"] = len(s.fake.writes()) - before
    # 71, second case: a word typed after the last reading is overwritten, and nobody says more.
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17, dernière retouche.")
    phrase = s.phrase(s.text(alpha, "/page relire"))

    def late(method: str, _path: str) -> None:
        if method == "PATCH":
            s.fake.blocks[BLOCK] = "Mot tapé trop tard"

    s.fake.on_request = late
    s.command(alpha, phrase)
    out["late"], s.fake.on_request = s.ended(alpha), None
    out["late_block"] = s.fake.blocks[BLOCK]
    out["kept"] = s.text(alpha, "/page retour")
    return out


def isolation(s: Change, alpha: str, beta: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # 31: two projects follow the same repository.
    for key, project in ((alpha, ALPHA), (beta, BETA)):
        s.approved(key, f"/depot lire {GITHUB} {FIRST}")
        _map(s.path(project), [GUIDE, OPS, LOST])
    s.fake.commit({VERSION: "17\n"})
    s.approved(alpha, f"/depot actualiser {GITHUB}")
    out["beta_before_its_own_refresh"] = len(s.dossiers(BETA))
    s.approved(beta, f"/depot actualiser {GITHUB}")
    untouched = projects._tree(s.path(BETA))
    s.text(alpha, f"/changement decider {s.line(OPS)} A_ACTUALISER Version")
    out["foreign"] = s.command(beta, f"/changement detail {s.line()}")
    out["states"] = [s.state(OPS), s.state(OPS, BETA)]
    out["ids"] = [s.dossiers()[0]["id"], s.dossiers(BETA)[0]["id"]]
    # 47: a private Notion passage reaches a public proposal.
    s.fake.blocks[BLOCK] = SENTENCE
    s.approved(alpha, f"/page lire {PAGE}")
    other, name = s.open_mission(alpha)
    MODEL.project = s.path(name)
    MODEL.files = {n: t + SENTENCE + "\n" for n, t in rewritten(s.path(name)).items()}
    out["private_mission"] = s.conduct(other, name)
    s.approved(alpha, f"/page modifier {LINK} pour {s.line()}\nVersion 17.")
    branch = f"deliverables/maj-{s.item()['id']}"
    done = len(s.fake.writes())
    commit = s.fake.refs["main"]
    out["private"] = s.text(other, f"/depot livrables {GITHUB} {commit} atelier/prive {branch}")
    out["private_writes"], out["private_block"] = len(s.fake.writes()) - done, s.fake.blocks[BLOCK]
    # 56: a source that could not be read comes back.
    out["unreadable"] = s.state(LOST)
    s.text(alpha, f"/changement decider {s.line(LOST)} ACCEPTE_NON_VERIFIE Absent, accepté")
    out["accepted"] = s.state(LOST)
    # 66: the source of a line moves while its mission is running.
    running, name = s.open_mission(alpha, OPS)

    def moved() -> None:
        s.fake.commit({VERSION: "18\n", LOST: "Source enfin lisible.\n"})
        s.approved(alpha, f"/depot actualiser {GITHUB}")
        out["returned"] = s.state(LOST)

    out["overtaken"] = s.conduct(running, name, moved)
    out["overtaken_line"] = s.state(OPS)
    out["overtaken_draft"] = s.text(running, (
        f"/depot livrables {GITHUB} {s.fake.refs['main']} atelier/tard "
        f"deliverables/maj-{s.item(OPS)['id']}"))
    out["pulls"] = len(s.fake.pulls)
    out["beta_untouched"] = untouched == projects._tree(s.path(BETA))
    return out


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def opsdesk(s: Change, alpha: str, _beta: str) -> dict[str, Any]:
    """40: a copy of two real commits, from the import to the closure. The document and its
    line are looked at five times: before the preparation, prepared, while the pull request is
    open, after its merge, and once the dossier is closed."""
    case, name = s.case, s.case["document"]
    original, branch = case["commits"][case["after"]][name], "atelier/essai-opsdesk"
    out: dict[str, Any] = {"case": {k: v for k, v in case.items() if k != "commits"},
                           "original_sha256": _sha(original), "moments": {}}

    def look(moment: str) -> None:
        row = s.row("github", name)
        known = cd._load_state(s.path(ALPHA))["repositories"][GITHUB]["last_analysis"]["target"]
        out["moments"][moment] = {
            "line": s.state(name), "destination": row.get("state"),
            "remote": (row.get("remote") or {}).get("step"),
            "main_sha256": _sha(s.fake.commits[s.fake.refs["main"]][name]),
            "main_commit": s.fake.refs["main"],
            # The copy the project really works with: the last commit it has read.
            "copy_commit": known["commit"], "copy_sha256": cd._content_sha(
                cd._snapshot_for_ref(s.path(ALPHA), GITHUB, known), name),
            "writes": len(s.fake.writes()),
            "pulls": [pull["state"] for pull in s.fake.pulls]}

    paths = ",".join(case["paths"])
    out["read"] = s.approved(alpha, f"/depot lire {GITHUB} {case['before']} {paths}")["end"]
    _map(s.path(ALPHA), [name], technical=case["technical"])
    s.fake.refs["main"] = case["after"]
    out["refresh"] = s.approved(alpha, f"/depot actualiser {GITHUB}")["end"]
    out["lines"] = len(s.dossiers()[0]["items"])
    look("before")
    other, mission = s.open_mission(alpha, name)
    request = cm.load(s.path(mission))
    assert request is not None
    MODEL.files = {file: (s.path(mission) / "intake" / line["source"]).read_text(encoding="utf-8")
                   + "\nNote d'essai synthétique.\n"
                   if not file.endswith(".modifications.md") else "- Ajouter une note\n"
                   for line in request["items"] for file in line["outputs"]}
    out["mission"] = s.conduct(other, mission)
    look("prepared")
    item = s.item(name)
    out["draft"] = s.approved(other, (f"/depot livrables {GITHUB} {s.fake.refs['main']} {branch} "
                                      f"deliverables/maj-{item['id']}"))
    proposed = s.fake.commits[s.fake.refs[branch]]
    main = s.fake.commits[s.fake.refs["main"]]
    out["proposed_sha256"] = _sha(proposed[name])
    out["proposed_is_the_approved_text"] = proposed[name] == original \
        + "\nNote d'essai synthétique.\n"
    out["proposed_files"] = sorted(k for k in {*proposed, *main} if proposed.get(k) != main.get(k))
    look("open")
    out["checked_open"] = s.approved(alpha, f"/depot verifier {s.line(name)}")["end"]
    look("open_read_again")
    identifier = s.dossiers()[0]["id"]
    out["early"] = s.text(alpha, f"/changement clore {identifier} Trop tôt")
    out["closed_too_early"] = bool(s.dossiers()[0].get("closed"))
    out["merge_commit"] = s.fake.merge(1)
    look("merged_not_read")
    out["merged"] = s.approved(alpha, f"/depot actualiser {GITHUB}")["end"]
    look("merged")
    row = s.row("github", name)
    out["merge_proof"] = {
        "remote": row.get("remote"), "proof": row.get("proof"),
        "expected_sha256": row.get("expected_sha256"), "verified_at": row.get("verified_at"),
        "observed_sha256": row.get("observed_sha256")}
    out["dossiers"] = len(s.dossiers())
    for one in s.dossiers()[0]["items"]:
        found = cd.effective_state(one)
        target = {"A_EXAMINER": "SANS_OBJET", "NON_VERIFIABLE": "ACCEPTE_NON_VERIFIE"}.get(found)
        if target:
            s.text(alpha, f"/changement decider {identifier} {one['id']} {target} "
                          "Relu pendant l'essai")
    accepted = sorted(one["id"] for one in s.dossiers()[0]["items"]
                      if cd.effective_state(one) == "ACCEPTE_NON_VERIFIE")
    out["closure"] = s.text(alpha, f"/changement clore {identifier}"
                            f"{' avec-reserves' if accepted else ''} Essai de bout en bout")
    look("closed")
    dossier = s.dossiers()[0]
    out["closed"] = {
        **{k: (dossier.get("closed") or {}).get(k) for k in ("state", "at", "note", "reserves")},
        "accepted": accepted, "commit": dossier["source"]["target"].get("commit"),
        "not_read": len(dossier["coverage"].get("not_read", [])),
        "states": sorted({cd.effective_state(one) for one in dossier["items"]}),
        "undecided": [one["id"] for one in dossier["items"]
                      if not (one.get("decision") or {}).get("note")],
        "last_history": dossier["history"][-1].get("action")}
    out["home"] = s.text(alpha, "/changement")
    out["writes"] = [f"{call['method']} {call['path']}" for call in s.fake.writes()]
    return out


STEPS: dict[str, Callable[[Change, str, str], dict[str, Any]]] = {
    "chain": chain, "both": both, "stale": stale, "partial": partial, "lost": lost,
    "isolation": isolation, "opsdesk": opsdesk}


# ------------------------------------------------------------------------- the verdicts

def verdicts(name: str, o: dict[str, Any]) -> dict[str, str]:
    ok = projects.probe_verdict

    def failed(text: str) -> bool:
        return "en échec" in text

    out: dict[str, str] = {}
    if name == "chain":
        d = o["delivery"]
        out = {
            "61_delivery_opens_a_dossier_without_model_nor_network": ok(
                d["status"] == "COMPLETE" and o["opened"] == 1 and d["delivery_asked"] == 0
                and d["delivery_calls"] == 0 and {GUIDE, OPS} <= set(o["targets"])),
            "64_same_commit_completes_the_same_dossier": ok(o["after_same_commit"] == 1),
            "74_a_line_explains_itself_without_a_model": ok(
                o["short"]["model_requests"] == o["detail"]["model_requests"] == 0
                and VERSION in o["detail_text"] and GUIDE in o["detail_text"]),
            "group_shows_all_then_sends_once": ok(
                o["group"]["calls_before_code"] == 0 and "2 envoi" in o["group"]["end"]
                and o["pulls"] == 1 and o["blocks"][BLOCK] == "Version 17, texte final."
                and o["rows"] == {"github": "TENTEE", "notion": "VERIFIEE"}),
            "group_opens_each_token_for_its_own_service": ok(
                set(o["group"]["tokens"]) == {
                    "github-ecriture", "notion-lecture", "notion-ecriture"}),
            "group_code_used_once": ok("Refus" in o["replayed"]["answer"]),
            "partly_published_is_not_closed": ok(o["closed_too_early"] is False),
            "25_our_own_merge_opens_nothing": ok(
                o["after_merge"] == 1 and o["line"] == "VERIFIE"
                and o["rows_end"] == {"github": "VERIFIEE", "notion": "VERIFIEE"}),
            "closed_with_its_proofs": ok(
                o["closed"] == "CLOS" and "dernier bloc suivi relu" in o["home"]),
        }
    if name == "stale":
        out = {
            "24_changed_text_not_sent": ok(
                failed(o["changed_text"]) and o["changed_text_writes"] == 0),
            "71_block_changed_before_is_kept": ok(
                failed(o["block_changed"]) and o["block_writes"] == 0 and o["block"] == "Ma note"),
            "58_source_moved_refuses_the_code": ok(
                o["group_code_shown"] and failed(o["moved_source"]) and o["pulls"] == 0),
            "14_both_sides_shown_and_nothing_merged": ok(
                o["moved_writes"] == 0 and o["line_after"] == "A_EXAMINER"
                and o["block_end"] == "Ma note" and "Rien n'est fusionné"
                in o["divergence"]["answer"] and o["divergence"]["model_requests"] == 0),
        }
    if name == "both":
        out = {
            "14_nothing_sent_before_a_choice": ok(
                o["writes_before_a_choice"] == 0 and "Rien n'est fusionné" in o["divergence"]),
            "personal_texts_never_grouped": ok(
                all("approuver seul" in said for said in o["personal"])
                and o["draft"]["calls_before_code"] == 0),
            "simultaneous_evolution_ends_with_both_texts_kept": ok(
                o["proposed"] == "PROPOSE" and o["pulls"] == 1
                and o["guide"] == "# Guide\n\nVersion 18, ma phrase à garder.\n"
                and o["block"] == "Ma note, version 18"
                and o["rows"] == {"github": "VERIFIEE", "notion": "VERIFIEE"}),
            "simultaneous_evolution_closed": ok(o["line"] == "VERIFIE" and o["closed"] == "CLOS"),
        }
    if name == "partial":
        out = {
            "21_first_kept_second_failed": ok(
                "1 envoi" in o["group"] and o["pulls"] == 1 and o["note_kept"] == "Ma note"
                and o["rows"] == {"github": "TENTEE", "notion": "ECHEC"}),
            "21_nothing_left_to_group": ok("/approuver" not in o["again"]),
            "21_only_the_missing_one_is_sent_again": ok(
                o["pulls_end"] == 1 and o["alone"]["writes"] == [f"PATCH /v1/blocks/{BLOCK}"]
                and o["rows_end"] == {"github": "TENTEE", "notion": "VERIFIEE"}),
        }
    if name == "lost":
        out = {
            "48_lost_answers_are_uncertain": ok(
                o["rows"] == {"github": "INCERTAINE", "notion": "INCERTAINE"}
                and "/approuver" not in o["again"]),
            "48_read_again_never_sent_again": ok(
                o["rows_end"] == {"github": "TENTEE", "notion": "VERIFIEE"} and o["pulls"] == 1
                and o["writes"] == o["writes_end"]),
            "71_late_word_overwritten_and_old_text_kept": ok(
                o["late_block"] == "Version 17, dernière retouche."
                and "Version 17, texte final." in o["kept"]),
        }
    if name == "isolation":
        out = {
            "31_two_projects_two_dossiers": ok(
                o["beta_before_its_own_refresh"] == 0
                and o["states"] == ["A_ACTUALISER", "A_EXAMINER"]
                and o["beta_untouched"] is True and o["foreign"]["model_requests"] == 0),
            "47_private_passage_refused_before_any_code": ok(
                "privé" in o["private"] and "/approuver" not in o["private"]
                and SENTENCE not in o["private"] and o["private_writes"] == 0),
            "56_returned_source_is_examined_again": ok(
                [o["unreadable"], o["accepted"], o["returned"]] == [
                    "NON_VERIFIABLE", "ACCEPTE_NON_VERIFIE", "A_EXAMINER"]),
            "66_overtaken_mission_is_kept_and_never_sent": ok(
                o["overtaken"]["status"] == "COMPLETE" and o["overtaken_line"] == "A_EXAMINER"
                and "/approuver" not in o["overtaken_draft"] and o["pulls"] == 0),
        }
    if name == "opsdesk":
        m, proof = o["moments"], o["merge_proof"]
        out = {
            "40_change_found_and_files_left_out_counted": ok(
                o["lines"] >= 1 and m["before"]["line"] == "A_EXAMINER"
                and re.search(r"[1-9]\d* fichier\(s\) hors périmètre", o["read"]) is not None),
            "40_proposal_audited_then_drafted_with_a_code": ok(
                m["prepared"]["line"] == "PROPOSE" and o["draft"]["calls_before_code"] == 0
                and "/pull/1" in o["draft"]["end"]),
            "40_original_kept_until_the_merge": ok(
                all(m[at]["main_sha256"] == o["original_sha256"]
                    and m[at]["main_commit"] == o["case"]["after"]
                    and m[at]["copy_sha256"] == o["original_sha256"]
                    for at in ("before", "prepared", "open", "open_read_again"))
                and m["before"]["writes"] == m["prepared"]["writes"] == 0
                and m["prepared"]["pulls"] == []),
            "40_open_proposal_holds_the_approved_text_only": ok(
                o["proposed_is_the_approved_text"] is True
                and o["proposed_files"] == [o["case"]["document"]]
                and o["proposed_sha256"] != o["original_sha256"]),
            "40_open_proposal_is_not_published": ok(
                all(m[at]["line"] == "PROPOSE" and m[at]["destination"] == "TENTEE"
                    and m[at]["pulls"] == ["open"] for at in ("open", "open_read_again"))
                and m["open_read_again"]["remote"] == "PR_OUVERTE"
                and o["closed_too_early"] is False and "refus" in o["early"].lower()),
            "40_verified_after_the_merge_only": ok(
                m["merged_not_read"]["line"] == "PROPOSE" and o["dossiers"] == 1
                and m["merged_not_read"]["copy_sha256"] == o["original_sha256"]
                and m["merged"]["line"] == "VERIFIE" and m["merged"]["destination"] == "VERIFIEE"
                and m["merged"]["main_sha256"] == o["proposed_sha256"]
                and m["merged"]["copy_sha256"] == o["proposed_sha256"]
                and m["merged"]["copy_commit"] == o["merge_commit"]),
            "40_merge_confirmed_by_the_pull_request": ok(
                (proof["remote"] or {}).get("step") == "PR_FUSIONNEE"
                and bool((proof["remote"] or {}).get("merged_at")) and bool(proof["proof"])
                and bool(proof["verified_at"])
                and proof["observed_sha256"] == proof["expected_sha256"] is not None),
            "40_closed_with_its_proofs_and_its_reserves": ok(
                o["closed"]["state"] == (
                    "CLOS_AVEC_RESERVES" if o["closed"]["accepted"] else "CLOS")
                and sorted(o["closed"]["reserves"] or []) == o["closed"]["accepted"]
                and o["closed"]["note"] == "Essai de bout en bout"
                and o["closed"]["undecided"] == [] and "VERIFIE" in o["closed"]["states"]
                and set(o["closed"]["states"]) <= {
                    "VERIFIE", "SANS_OBJET", "ACCEPTE_NON_VERIFIE"}
                and f"Documents non lus : {o['closed']['not_read']}" in o["closure"]
                and o["merge_commit"][:12] in o["closure"]),
            "40_closed_from_commit_to_end": ok(
                m["closed"]["line"] == "VERIFIE" and m["closed"]["destination"] == "VERIFIEE"
                and m["closed"]["main_sha256"] == o["proposed_sha256"]),
            "writes_only_what_was_approved": ok(
                m["open"]["writes"] == m["closed"]["writes"] == len(o["writes"])
                and m["open"]["writes"] > 0),
            "real_repository_untouched": ok(o["clone_before"] == o["clone_after"]),
        }
    out |= {
        "token_in_its_own_files_only": ok(o["models_saw_token"] is False and o["files_with_token"]
                                          == sorted(f"{remote_tokens.FOLDER}/{kind}"
                                                    for kind in fake_remotes.TOKENS)),
        "no_code_kept_in_a_project": ok(o["codes_in_projects"] == []),
    }
    return {f"{name}.{key}": value for key, value in out.items()}


# ------------------------------------------------------------------------- the run

def _clone_state(clone: Path) -> dict[str, str]:
    """Everything a write to the real repository would change: commits, branches, files."""
    return {key: g11_provenance.git(*args, racine=clone) for key, args in {
        "head": ("rev-parse", "HEAD"), "refs": ("for-each-ref",),
        "files": ("status", "--porcelain", "--untracked-files=all")}.items()}


def ops_case(clone: Path) -> dict[str, Any]:
    """The two commits of ``OPS_CASE``, read only: a technical change of the real history, and a
    document that names the changed file without being touched by it."""
    def git(*args: str) -> str:
        return g11_provenance.git(*args, racine=clone)

    before, after = OPS_CASE["before"], OPS_CASE["after"]
    technical, document = OPS_CASE["technical"], OPS_CASE["document"]
    touched = git("diff", "--name-only", before, after).split()
    if git("rev-parse", f"{after}^").strip() != before or technical not in touched \
            or document in touched or technical not in git("show", f"{after}:{document}"):
        raise SystemExit("OpsDesk : ces deux commits ne sont pas ceux de l'essai")
    listed = git("ls-tree", "-r", "--name-only", after).split("\n")
    docs = [name for name in listed if name.startswith("docs/") and name.endswith(".md")]
    paths = sorted({technical, "README.md", document, *docs[:60]})
    commits: dict[str, dict[str, str]] = {}
    for sha in (before, after):
        files = commits.setdefault(sha, {})
        for name in git("ls-tree", "-r", "--name-only", sha).splitlines():
            with contextlib.suppress(UnicodeDecodeError):  # the fake service holds text only
                files[name] = git("show", f"{sha}:{name}")
    trees = {sha: git("rev-parse", f"{sha}^{{tree}}").strip() for sha in (before, after)}
    return {**OPS_CASE, "trees": trees, "paths": paths, "commits": commits}


def step(s: Change, name: str) -> dict[str, Any]:
    alpha, beta = s.key(remote.CHEF), s.key(remote.OTHER_ROLE)
    s.command(alpha, f"/projet {ALPHA}")
    s.command(beta, f"/projet {BETA}")
    for kind, value in fake_remotes.TOKENS.items():
        remote_tokens.store(s.runtime, kind, value)
    out = STEPS[name](s, alpha, beta)
    codes = {word.split()[-1] for word in s.typed if word.startswith("/approuver ")}
    texts = [(p, p.read_bytes()) for p in s.runtime.rglob("*")
             if p.is_file() and not p.is_symlink()]
    return {**out, "files_with_token": sorted(
                p.relative_to(s.runtime).as_posix() for p, raw in texts
                if any(value.encode() in raw for value in fake_remotes.TOKENS.values())),
            "models_saw_token": any(value in json.dumps(projects.BODIES)
                                    for value in fake_remotes.TOKENS.values()),
            "codes_in_projects": sorted(
                p.relative_to(s.runtime).as_posix() for p, raw in texts
                if p.is_relative_to(s.runtime / "projects")
                and any(f'"{code}"'.encode() in raw or f"/approuver publication {code}".encode()
                        in raw for code in codes))}


def run(cli: str, identity: dict[str, Any], name: str, clone: Path | None) -> dict[str, Any]:
    probe.FakeOllama.version = str(
        probe.root_contract(remote.REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(remote.REPO)]
    probe.FakeOllama.script = MODEL
    case, clone_before = (ops_case(clone), _clone_state(clone)) if clone else ({}, None)
    sealed = g11_provenance.etat()
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake = fake_remotes.FakeForge(GITHUB, case.get("commits", {FIRST: FILES}),
                                  case.get("before", FIRST))
    cleanup: dict[str, Any] = {}

    def prepare(config: dict[str, Any], runtime: Path) -> None:
        projects._projects(config, runtime)
        folder = runtime / "redirect"
        folder.mkdir()
        (folder / "sitecustomize.py").write_text(remote.REDIRECT.replace("URL", repr(fake.url)))
        interpreter = runtime / "runtime/venv/bin/python"
        interpreter.write_text(interpreter.read_text().replace(
            "#!/bin/bash\n", f"#!/bin/bash\nexport PYTHONPATH='{folder}'\n"))

    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    started = time.monotonic()
    try:
        with surfaces._gateway(cli, tool_dirs, prepare, cleanup, witness=True) as (
                gateway, runtime):
            desk = Change(gateway, runtime, fake)
            desk.case, desk.typed = case, []
            observed = step(desk, name)
    finally:
        server.shutdown()
        fake.close()
    if clone:
        observed |= {"clone_before": clone_before, "clone_after": _clone_state(clone)}
    result = verdicts(name, observed)
    result[f"{name}.cleanup_complete"] = projects.probe_verdict(
        (cleanup.get("gateway") or {}).get("group_empty") is True
        and not cleanup.get("gateway_port_listeners_after_stop") and not missions._workers())
    projects._trim(observed)
    return {"candidate": identity, "provenance": g11_provenance.sceau(sealed),
            **({"reproduce": {
                **{k: v for k, v in observed["case"].items() if k != "paths"},
                "original_sha256": observed["original_sha256"],
                "proposed_sha256": observed["proposed_sha256"],
                "moments": observed["moments"], "closed": observed["closed"]}} if clone else {}),
            "step": name, "observed": observed, "cleanup": cleanup,
            "verdicts": result, "seconds": round(time.monotonic() - started),
            "scope": "synthetic projects or a local copy of OpsDesk, scripted Ollama, synthetic "
                     "GitHub and Notion on loopback, invented tokens, throwaway runtime"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--step", choices=sorted(STEPS), required=True)
    parser.add_argument("--opsdesk", type=Path, help="local clone, read only")
    args = parser.parse_args()
    if (args.step == "opsdesk") != (args.opsdesk is not None):
        parser.error("--opsdesk goes with --step opsdesk")
    cli, identity = probe.preflight(shutil.which("openclaw"))
    identity |= g11_provenance.installe(cli)
    report = run(cli, identity, args.step, args.opsdesk)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_CHANGES=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
