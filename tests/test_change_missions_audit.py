"""First independent audit of G11-3 (CA-605-01 to 06): one reproduction or more per finding.

Same real engines as ``test_change_missions``; model answers and downloads are simulated.
"""
from __future__ import annotations

import copy
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from test_change_independent_audit import edit_map
from test_change_missions import (
    ADR,
    OPS,
    README,
    approved,
    ask,
    audit,
    choose,
    create,
    decision,
    finish,
    guide_world,
    ident,
    prepare,
    repository,
    rewritten,
    state,
    tree,
    world,
    writer,
)
from test_change_triggers import FIRST, REPO, ROOT, SECOND, THIRD, refresh

from clawfedora import change_dossier as cd
from clawfedora import change_missions as cm
from clawfedora import (
    chat_github,
    github_pr,
    native_remote,
    project_ui,
    public_boundary,
    source_connectors,
)
from clawfedora.project_common import read_json, write_json
from clawfedora.project_worker import run_project_tasks

EXTRA = "config/reseau.yaml"
GUIDE = "docs/guide.md"
FLOW, IMAGE = "docs/flux.drawio", "docs/flux.svg"
OTHER = "example/Second"


def stage(mission: Path, line: str) -> tuple[str, list[tuple[str, bytes]]]:
    label = f"deliverables/maj-{line}"
    return label, github_pr.collect_files(chat_github._stage(mission, label))


def publishable(mission: Path, line: str, commit: str) -> bool:
    label, files = stage(mission, line)
    try:
        cm.publication_base(mission, REPO, commit, label, files)
    except cm.MissionError as exc:
        assert "obsolète" in str(exc) or "clos" in str(exc), exc
        return False
    return True


# ------------------------------------------------------- CA-605-01 joined sources stay fresh

def later(kind: str) -> dict[str, str]:
    """Commit B: the joined file moves, and nothing the dossier already followed does."""
    if kind == "independent":
        return repository("17", **{EXTRA: "port: 1\n", "hors-sujet.md": "Autre.\n"})
    more = {"modified": {EXTRA: "port: 2\n"}, "removed": {}, "unavailable": {},
            "moved": {"config/net.yaml": "port: 1\n"}}[kind]
    return repository("17", **more)


def joined_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
                 ) -> tuple[Path, Path]:
    runtime, reference, _dossier = world(
        tmp_path, monkeypatch, first=repository("16", **{EXTRA: "port: 1\n"}),
        second=repository("17", **{EXTRA: "port: 1\n"}), third=later(kind))
    if kind == "unavailable":
        plain = source_connectors._github_snapshot

        def refused(*args: Any) -> dict[str, Any]:
            value = plain(*args)
            value["excluded_files"].append({"path": EXTRA, "reason": "chemin sensible"})
            return value

        monkeypatch.setattr(source_connectors, "_github_snapshot", refused)
    return runtime, reference


KINDS = ["modified", "removed", "moved", "unavailable", "independent"]


@pytest.mark.parametrize("kind", KINDS)
def test_ca_605_01_a_joined_source_that_moves_during_the_mission(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, kind)
    mission = create(runtime, reference, OPS, more=f" avec {EXTRA}")
    prepare(runtime, mission)
    run_project_tasks(ROOT, runtime, mission, runner=writer(rewritten(mission)))
    audit(runtime, mission)
    refresh(runtime, reference, THIRD)
    kept = tree(mission)
    project_ui.complete(ROOT, runtime, mission)
    fresh = kind == "independent"
    result = cd.list_dossiers(reference)[0]["missions"][0]["results"][ident(reference, OPS)]
    assert result["state"] == ("PROPOSE" if fresh else "OBSOLETE")
    assert publishable(mission, ident(reference, OPS), THIRD) is fresh
    after = tree(mission)
    assert all(after[name] == digest for name, digest in kept.items()
               if name.startswith(("deliverables/maj-", "evidence/review")))
    if not fresh:
        assert state(reference, OPS) == "A_ACTUALISER"  # a person can ask again at once
        said = cd.command(reference, "missions")
        assert EXTRA in said and "obsolète" in said
        assert {"modified": "contenu modifié", "removed": "absent", "moved": "config/net.yaml",
                "unavailable": "chemin sensible"}[kind] in said


@pytest.mark.parametrize("kind", KINDS)
def test_ca_605_01_a_joined_source_that_moves_after_the_collection(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, kind)
    mission = create(runtime, reference, OPS, more=f" avec {EXTRA}")
    finish(runtime, mission)
    line = ident(reference, OPS)
    assert publishable(mission, line, SECOND)
    refresh(runtime, reference, THIRD)
    fresh = kind == "independent"
    assert state(reference, OPS) == ("PROPOSE" if fresh else "A_EXAMINER")
    assert publishable(mission, line, THIRD) is fresh
    assert decision(reference, OPS)["proposal"]["files"]  # kept, with its history
    if not fresh:
        dossier = cd.list_dossiers(reference)[0]["id"]
        assert EXTRA in cd.command(reference, f"detail {dossier} {line}")
        assert "**obsolète**" in cd.command(reference, f"proposition {dossier} {line}")
        # The same old answers, delivered again after a new decision, stay obsolete.
        cd.decide(reference, dossier, line, "A_ACTUALISER", "Encore")
        request = cm.load(mission)
        assert request is not None
        item = next(row for row in cd.list_dossiers(reference)[0]["items"] if row["id"] == line)
        after = cm._current(reference, cd.list_dossiers(reference)[0])
        assert cm._differences(item, request["items"][0], after)


def test_ca_605_01_between_the_preview_and_the_sending(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, "modified")
    mission = create(runtime, reference, OPS, more=f" avec {EXTRA}")
    finish(runtime, mission)
    sent: list[Any] = []
    monkeypatch.setattr(github_pr, "publish_draft", lambda **value: sent.append(value))
    plan = {"kind": "github-livrables", "repo": REPO, "sha": SECOND, "branch": "atelier/essai",
            "stage": f"deliverables/maj-{ident(reference, OPS)}"}
    more, _rows = native_remote._deliverables(runtime, mission, plan)
    refresh(runtime, reference, THIRD)
    for commit in (SECOND, THIRD):
        with pytest.raises(cm.MissionError):
            native_remote._send(ROOT, runtime, mission, {**plan, **more, "sha": commit})
    assert sent == []


def test_ca_605_01_only_the_concerned_mission_is_obsolete(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, "modified")
    both = create(runtime, reference, OPS, README, more=f" avec {EXTRA}")
    alone = create(runtime, reference, ADR)
    for mission in (both, alone):
        finish(runtime, mission)
    refresh(runtime, reference, THIRD)
    # No link between the joined file and one line is known: it counts for its whole mission.
    assert [state(reference, name) for name in (OPS, README, ADR)] == [
        "A_EXAMINER", "A_EXAMINER", "PROPOSE"]


def test_ca_605_01_a_text_that_may_have_used_a_lost_one_says_so(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, "independent")
    mission = create(runtime, reference, OPS, README)
    finish(runtime, mission)
    dossier, line = cd.list_dossiers(reference)[0]["id"], ident(reference, README)
    assert "Même mission" not in cd.command(reference, f"proposition {dossier} {line}")
    cd.decide(reference, dossier, ident(reference, OPS), "A_EXAMINER", "Refusé")
    assert "Même mission" in cd.command(reference, f"proposition {dossier} {line}")
    _base, note = cm.publication_base(mission, REPO, SECOND, *stage(mission, line))
    assert "a pu s'en servir" in note and state(reference, README) == "PROPOSE"


def test_ca_605_01_a_proposal_that_hides_its_sources_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference = joined_world(tmp_path, monkeypatch, "independent")
    finish(runtime, create(runtime, reference, OPS))
    value = decision(reference, OPS)
    assert cd._decision(value) == value
    for key in ("joined", "replacement"):
        broken = {**value, "proposal": {name: row for name, row in value["proposal"].items()
                                        if name != key}}
        with pytest.raises(cd.SchemaError):
            cd._decision(broken)


def test_ca_605_01_the_preview_says_what_a_joined_source_covers(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, reference = joined_world(tmp_path, monkeypatch, "modified")
    dossier = cd.list_dossiers(reference)[0]["id"]
    said, _code = ask(reference, f"mission {dossier} {choose(reference, OPS)} avec {EXTRA}")
    assert EXTRA in said and "toutes les lignes de cette mission" in said


# ----------------------------------------------------------- CA-605-02 both halves of a diagram

def diagram(text: str) -> str:
    return ('<mxfile><diagram name="d"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" '
            f'parent="0"/><mxCell id="2" value="{text}" vertex="1" parent="1"><mxGeometry x="1" '
            'y="1" width="80" height="40" as="geometry"/></mxCell></root></mxGraphModel></diagram>'
            '</mxfile>')


def picture(text: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><text>{text}</text></svg>')


def diagram_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drawio: str, svg: str,
                  third: dict[str, str] | None = None) -> tuple[Path, Path]:
    made = {FLOW: (drawio, diagram("16")), IMAGE: (svg, picture("16"))}
    files = {name: text.replace("16", "ma note 16") if kind == "retouche" else text
             for name, (kind, text) in made.items() if kind != "absent"}
    runtime, reference, _dossier = world(
        tmp_path, monkeypatch, tuple(files), first=repository("16", **files),
        second=repository("17", **files), third=repository("17", **{**files, **(third or {})}))
    known = {name: text for name, (kind, text) in made.items() if kind in ("produit", "retouche")}
    edit_map(reference, lambda value: value.update(delivery_paths={
        f"diagrams/flux/{Path(name).name}": name for name in known}))
    cd.command(reference, "analyser")
    write_json(reference / cm.REVIEW, {"sealed_inventory": {
        f"diagrams/flux/{Path(name).name}": sha256(text.encode()).hexdigest()
        for name, text in known.items()}})
    return runtime, reference


PAIRS = [("produit", "produit"), ("produit", "retouche"), ("retouche", "produit"),
         ("produit", "manuel"), ("absent", "produit"), ("produit", "absent"),
         ("manuel", "manuel"), ("retouche", "manuel")]


@pytest.mark.parametrize(("drawio", "svg", "chosen"), [
    (*pair, chosen) for pair in PAIRS for chosen in ("drawio", "svg", "both")
    if (pair, chosen) not in {(("absent", "produit"), "drawio"), (("produit", "absent"), "svg")}])
def test_ca_605_02_a_pair_is_made_again_only_when_both_halves_are_ours(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drawio: str, svg: str, chosen: str) -> None:
    runtime, reference = diagram_world(tmp_path, monkeypatch, drawio, svg)
    targets = [name for name, kind, key in ((FLOW, drawio, "drawio"), (IMAGE, svg, "svg"))
               if kind != "absent" and chosen in (key, "both")]
    before = tree(reference)
    dossier = cd.list_dossiers(reference)[0]["id"]
    said, code = ask(reference, f"mission {dossier} {choose(reference, *targets)}")
    mission = approved(runtime, reference, code)
    request = cm.load(mission)
    assert request is not None
    ours = (drawio, svg) == ("produit", "produit")
    assert {line["mode"] for line in request["items"]} == {cm.PAIR if ours else cm.LIST}
    outputs = {name for line in request["items"] for name in line["outputs"]}
    if ours:
        assert {Path(name).suffix for name in outputs} == {".drawio", ".svg"}
        assert len(request["tasks"]) == 1
        if chosen != "both":  # the other half is announced, though nobody chose it
            assert ("flux.svg" if chosen == "drawio" else "flux.drawio") in said
            assert "refait aussi" in said
    else:
        assert all(name.endswith(".modifications.md") for name in outputs)
        for name, kind, other in ((FLOW, drawio, IMAGE), (IMAGE, svg, FLOW)):
            if kind in ("retouche", "manuel") and other in targets and name not in targets:
                assert name in said  # the half that prevents it is named
    prepare(runtime, mission)
    answers = {name: diagram("17") if name.endswith(".drawio") else picture("17")
               if name.endswith(".svg") else "- élément 16 : écrire 17\n" for name in outputs}
    result = run_project_tasks(ROOT, runtime, mission, runner=writer(answers))
    assert all(row["status"] == "PASS" for row in result), result
    audit(runtime, mission)
    project_ui.complete(ROOT, runtime, mission)
    assert tree(reference) == before
    for target in targets:
        files = decision(reference, target)["proposal"]["files"]
        assert all((row["destination"] is not None) is ours for row in files)


@pytest.mark.parametrize("chosen", [(FLOW,), (IMAGE,), (FLOW, IMAGE)])
@pytest.mark.parametrize("moved", [FLOW, IMAGE])
def test_ca_605_02_a_half_retouched_during_the_mission_makes_the_pair_obsolete(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chosen: tuple[str, ...], moved: str) -> None:
    third = {moved: diagram("à moi") if moved == FLOW else picture("à moi")}
    runtime, reference = diagram_world(tmp_path, monkeypatch, "produit", "produit", third)
    mission = create(runtime, reference, *chosen)
    prepare(runtime, mission)
    request = cm.load(mission)
    assert request is not None
    answers = {name: diagram("17") if name.endswith(".drawio") else picture("17")
               for name in request["tasks"][0]["expected_outputs"]}
    run_project_tasks(ROOT, runtime, mission, runner=writer(answers))
    audit(runtime, mission)
    refresh(runtime, reference, THIRD)
    project_ui.complete(ROOT, runtime, mission)
    results = cd.list_dossiers(reference)[0]["missions"][0]["results"]
    assert {row["state"] for row in results.values()} == {"OBSOLETE"}


# ------------------------------------------------------- CA-605-03 where a document comes from

def link_second(runtime: Path, reference: Path, monkeypatch: pytest.MonkeyPatch,
                document: str) -> dict[str, Any]:
    """Another repository of the same project, with the same path."""
    def snapshot(path: Path, repo: str, commit: str, *_more: Any) -> dict[str, Any]:
        assert repo == OTHER
        for name, text in {"VERSION": "16" if commit == FIRST else "17", GUIDE: document}.items():
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            (path / name).write_text(text, encoding="utf-8")
        return {"provider": "github", "repository": repo, "commit": commit, "file_count": 2,
                "skipped": 0, "read_only": True, "excluded_files": [],
                "captured_at": "2027-01-01T00:00:00Z"}

    from clawfedora import github_refresh

    monkeypatch.setattr(source_connectors, "_github_snapshot", snapshot)
    source_connectors.import_snapshot(ROOT, runtime, reference.name, github=OTHER, commit=FIRST)
    preview = github_refresh.refresh(runtime, reference.name, OTHER, SECOND)
    github_refresh.refresh(runtime, reference.name, OTHER, SECOND,
                           approve=preview["approve_sha256"], apply=True)
    return cd.list_dossiers(reference, repository=OTHER)[0]


def built(reference: Path, dossier: dict[str, Any], target: str) -> dict[str, Any]:
    line = next(row["id"] for row in dossier["items"] if row["target"] == target)
    cd.decide(reference, dossier["id"], line, "A_ACTUALISER", "Version")
    request, _files = cm.build(reference, cm._order(
        cm.UPDATE, dossier["id"], [line], [], delivery=False))
    return dict(request["items"][0])


@pytest.mark.parametrize("same_as", ["proposal", "delivery"])
def test_ca_605_03_another_repository_says_nothing_about_this_document(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, same_as: str) -> None:
    runtime, reference, _made = guide_world(tmp_path, monkeypatch)
    mission = create(runtime, reference, GUIDE)
    finish(runtime, mission)
    text = "# Guide\n\nVersion 17.\n" if same_as == "proposal" else "# Guide\n\nVersion 16.\n"
    line = built(reference, link_second(runtime, reference, monkeypatch, text), GUIDE)
    assert line["origin"] == cm.MANUAL and line["editions"] == []
    assert [Path(name).suffix for name in line["outputs"]] == [".md"]


def test_ca_605_03_a_second_repository_does_not_lend_its_diagrams(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The delivery map names no repository: with two of them, it proves nothing."""
    runtime, reference, _made = guide_world(tmp_path, monkeypatch)
    dossier = cd.list_dossiers(reference)[0]
    assert built(reference, dossier, GUIDE)["origin"] == cm.PRODUCED
    link_second(runtime, reference, monkeypatch, "# Guide\n\nVersion 16.\n")
    line = next(row["id"] for row in dossier["items"] if row["target"] == GUIDE)
    request, _files = cm.build(reference, cm._order(
        cm.UPDATE, dossier["id"], [line], [], delivery=False))
    assert request["items"][0]["origin"] == cm.MANUAL
    assert any("plusieurs dépôts" in text for text in request["items"][0]["limits"])


@pytest.mark.parametrize("past", ["current", "refused", "obsolete", "abandoned"])
def test_ca_605_03_only_the_line_of_our_own_versions_proves_an_origin(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, past: str) -> None:
    """Whatever became of a proposal, its bytes were made here: found again, they are ours."""
    runtime, reference, _made = guide_world(tmp_path, monkeypatch)
    finish(runtime, create(runtime, reference, GUIDE))
    dossier = cd.list_dossiers(reference)[0]
    line = ident(reference, GUIDE)
    if past == "refused":
        cd.decide(reference, dossier["id"], line, "A_EXAMINER", "Pas utile")
    elif past == "obsolete":
        refresh(runtime, reference, THIRD)
    elif past == "abandoned":
        cd.abandon_dossier(reference, dossier["id"], "Autre projet")
    digest = decision(reference, GUIDE).get("proposal", {}).get("files")
    known = cm._proposed(cd.list_dossiers(reference), REPO, GUIDE)
    assert len(known) == 1 and (digest is None or digest[0]["sha256"] in known)
    assert cm._proposed(cd.list_dossiers(reference), OTHER, GUIDE) == set()
    assert cm._proposed([], REPO, GUIDE) == set()  # another project


def test_ca_605_03_a_text_written_by_hand_never_becomes_ours(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Found while reproducing: a proposal copies the hand-written text it starts from."""
    runtime, reference, dossier = world(tmp_path, monkeypatch)
    finish(runtime, create(runtime, reference, README), change=lambda text: text)
    line = ident(reference, README)
    cd.decide(reference, dossier["id"], line, "A_ACTUALISER", "Encore")
    request, _files = cm.build(reference, cm._order(
        cm.UPDATE, dossier["id"], [line], [], delivery=False))
    assert request["items"][0]["origin"] == cm.MANUAL


# ------------------------------------------------------- CA-605-04 same source, asked twice

def test_ca_605_04_a_second_request_generates_nothing_and_reuses_the_editions(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference, made = guide_world(tmp_path, monkeypatch)
    calls = finish(runtime, create(runtime, reference, GUIDE))
    assert len(calls) == 1
    dossier, line = cd.list_dossiers(reference)[0]["id"], ident(reference, GUIDE)
    everything = {path: path.read_bytes() for path in (runtime / "projects").rglob("*")
                  if path.is_file()}
    with pytest.raises(cm.MissionError, match="existe déjà"):
        cd.command(reference, f"mission {dossier} {line}")
    assert everything == {path: path.read_bytes() for path in (runtime / "projects").rglob("*")
                          if path.is_file()}
    assert all((reference / name).read_bytes() == raw for name, raw in made.items())


def test_ca_605_04_an_unchanged_text_gives_the_very_same_editions(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference, made = guide_world(tmp_path, monkeypatch)
    mission = create(runtime, reference, GUIDE)
    finish(runtime, mission, change=lambda text: text)
    proposal = decision(reference, GUIDE)["proposal"]
    assert proposal["unchanged"] and len(proposal["reused"]) == 2
    kept = {Path(name).suffix: sha256(raw).hexdigest() for name, raw in made.items()}
    # The mission seals its own files for its audit: same bytes, never a competing edition.
    assert {Path(row["path"]).suffix: row["sha256"] for row in proposal["files"]} == kept


def test_ca_605_04_asking_again_after_a_refusal_is_said_before_any_generation(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference, made = guide_world(tmp_path, monkeypatch)
    first = create(runtime, reference, GUIDE)
    finish(runtime, first)
    kept = tree(first)
    dossier, line = cd.list_dossiers(reference)[0]["id"], ident(reference, GUIDE)
    cd.decide(reference, dossier, line, "A_ACTUALISER", "Ajouter la date")
    said, code = ask(reference, f"mission {dossier} {line}")
    assert first.name in said and "nouvelle génération" in said
    second = approved(runtime, reference, code)
    assert len(finish(runtime, second)) == 1
    assert tree(first) == kept and decision(reference, GUIDE)["mission"] == second.name
    assert all((reference / name).read_bytes() == raw for name, raw in made.items())


def test_ca_605_04_a_new_technical_context_is_a_new_request(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    guide = {OPS: "Relancer la version 16 chaque lundi.\n"}
    runtime, reference, dossier = world(tmp_path, monkeypatch, third=repository("18", **guide))
    finish(runtime, create(runtime, reference, OPS))
    refresh(runtime, reference, THIRD)
    assert state(reference, OPS) == "A_EXAMINER"
    said, code = ask(reference, f"mission {dossier['id']} {choose(reference, OPS)}")
    assert "nouvelle génération" not in said
    assert len(finish(runtime, approved(runtime, reference, code))) == 1


def test_ca_605_04_an_edition_retouched_during_the_mission_is_not_called_reused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference, _made = guide_world(tmp_path, monkeypatch)
    mission = create(runtime, reference, GUIDE)
    word = reference / "deliverables/guide/guide.docx"
    word.write_bytes(word.read_bytes() + b"moi")
    finish(runtime, mission, change=lambda text: text)
    proposal = decision(reference, GUIDE)["proposal"]
    assert [Path(name).suffix for name in proposal["reused"]] == [".pdf"]
    assert any("retouché pendant la mission" in text for text in proposal["limits"])
    assert word.read_bytes().endswith(b"moi")


# ------------------------------------------------ CA-605-05 what "replace" means, where it counts

def preview(runtime: Path, mission: Path, line: str) -> tuple[dict[str, Any], str]:
    made, rows = native_remote._deliverables(runtime, mission, {
        "kind": "github-livrables", "repo": REPO, "sha": SECOND, "branch": "atelier/essai",
        "stage": f"deliverables/maj-{line}"})
    return made, "\n".join(rows)


def test_ca_605_05_the_draft_says_when_it_would_replace_a_personal_document(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, reference, _dossier = world(tmp_path, monkeypatch)
    mission = create(runtime, reference, OPS)
    finish(runtime, mission)
    made, said = preview(runtime, mission, ident(reference, OPS))
    assert "document personnel" in said and "relis chaque ligne retirée" in said
    assert OPS in made["body"] and "document personnel" in made["body"]  # seen before a merge too
    assert public_boundary.private_markers(made["body"]) == []
    proposal = decision(reference, OPS)["proposal"]
    assert "replaceable" not in proposal and proposal["replacement"] == "A_RELIRE"


def test_ca_605_05_a_document_made_here_has_no_such_warning(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = {OPS: "Relancer la version 16 chaque lundi.\n"}
    runtime, reference, _dossier = world(tmp_path, monkeypatch)
    edit_map(reference, lambda value: value.update(delivery_paths={"deliverables/ops/o.md": OPS}))
    cd.command(reference, "analyser")
    write_json(reference / "deliverables/package_manifest.json", {"files": [{
        "path": "deliverables/ops/o.md", "size": 1,
        "sha256": sha256(text[OPS].encode()).hexdigest()}]})
    mission = create(runtime, reference, OPS)
    finish(runtime, mission)
    made, said = preview(runtime, mission, ident(reference, OPS))
    assert "document personnel" not in said + made["body"]
    assert decision(reference, OPS)["proposal"]["replacement"] == "POSSIBLE"


def test_ca_605_05_a_list_of_changes_is_never_sent_as_a_document(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    long = {OPS: "Relancer la version 16.\n" * 700}
    runtime, reference, dossier = world(
        tmp_path, monkeypatch, first=repository("16", **long), second=repository("17", **long))
    mission = create(runtime, reference, OPS)
    finish(runtime, mission)
    line = ident(reference, OPS)
    assert decision(reference, OPS)["proposal"]["replacement"] == "REPORT_HUMAIN"
    assert "tu reportes" in cd.command(reference, f"proposition {dossier['id']} {line}")
    with pytest.raises(cm.MissionError, match="non prévue"):
        cm.publication_base(mission, REPO, SECOND, *stage(mission, line))


def test_ca_605_05_no_other_route_skips_the_dossier(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Found while following the consumers: three older ways to a draft never asked it."""
    from clawfedora import dashboard, project_work_pr

    runtime, reference, _dossier = world(tmp_path, monkeypatch)
    mission = create(runtime, reference, OPS)
    finish(runtime, mission)
    line = ident(reference, OPS)
    sent: list[Any] = []
    monkeypatch.setattr(chat_github, "publish_draft", lambda **value: sent.append(value))
    label = f"deliverables/maj-{line}"
    said = chat_github.run(runtime, mission.name, f"pr {REPO} {SECOND} atelier/essai {label}")
    assert "/depot livrables" in said
    with pytest.raises(cm.MissionError, match="/depot livrables"):
        project_work_pr.plan(runtime, mission.name, REPO, SECOND, "atelier/essai", f"maj-{line}",
                             [OPS])

    class Page:
        path = "/api/github/draft-plan"

        def _project(self, _name: str) -> Path:
            return mission

    with pytest.raises(cm.MissionError, match="/depot livrables"):
        dashboard.DashboardHandler._github_action(Page(), {  # type: ignore[arg-type]
            "project_id": mission.name, "stage": label})
    assert sent == []


# --------------------------------------------------------- CA-605-06 files nobody can read here

def test_ca_605_06_an_unreadable_office_file_gets_a_true_way_out(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _runtime, reference, dossier = world(tmp_path, monkeypatch, (OPS, "docs/bilan.docx"))
    line = ident(reference, "docs/bilan.docx")
    assert state(reference, "docs/bilan.docx") == "NON_VERIFIABLE"
    with pytest.raises(cm.MissionError) as refused:
        cd.command(reference, f"mission {dossier['id']} {line}")
    said = str(refused.value)
    assert "A_ACTUALISER" not in said and "à l'œil" in said and "ACCEPTE_NON_VERIFIE" in said
    # What is suggested is really possible, and what was suggested before was not.
    with pytest.raises(cd.ChangeError, match="transition interdite"):
        cd.decide(copy.deepcopy(reference), dossier["id"], line, "A_ACTUALISER", "Non")
    cd.decide(reference, dossier["id"], line, "ACCEPTE_NON_VERIFIE", "Comparé à l'œil")
    assert read_json(reference / cd.STATE)
