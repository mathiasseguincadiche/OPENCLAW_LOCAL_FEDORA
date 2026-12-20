"""G03-2: sectioned edition — provenance, one edition, resume, publication, verification.

Each test names the finding it covers (V2 report: F03, F04, F15, F16, A02). The
tests marked "base" fail on main 8052e0a (before G03-2).
"""
from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from clawfedora import document_assembly as A
from clawfedora import document_bundle as B
from clawfedora import document_limits as L

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "tests" / "fixtures" / "g03-2-infraops"
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def _plan(base: Path, sections: dict[str, str], *, title: str = "Dossier d'essai",
          order: list[str] | None = None, toc: str = "auto", **extra: object) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    entries = []
    for identifier in order or list(sections):
        relative = f"{identifier}.md" if "/" not in identifier else identifier
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(sections[identifier], encoding="utf-8")
        entries.append({"id": identifier.replace("/", "-").removesuffix(".md"),
                        "path": relative})
    plan = {"schema_version": "1.0.0", "document_id": "essai", "title": title,
            "toc": toc, "sections": entries, **extra}
    (base / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return base / "plan.json"


def _run(plan: Path, out: Path, name: str = "edition", **kw: object) -> dict:
    out.mkdir(exist_ok=True)
    options = {"apply": False, "approve": None, "formats": A.PRINT_KINDS, "state_dir": None}
    options.update(kw)
    return A.run_plan(plan, out, name, **options)  # type: ignore[arg-type]


def _publish(plan: Path, out: Path, name: str = "edition", **kw: object) -> dict:
    preview = _run(plan, out, name, **kw)
    return _run(plan, out, name, apply=True, approve=preview["edition_id"], **kw)


def _actions(report: dict) -> dict[str, str]:
    return {s["id"]: s["action"] for s in report["sections"]}


def _demo(tmp_path: Path) -> Path:
    shutil.copytree(DEMO, tmp_path / "src")
    return tmp_path / "src" / "plan.json"


SIMPLE = {
    "un": "## Un\n\nTexte un.\n",
    "deux": "## Deux\n\nTexte deux.\n",
    "trois": "## Trois\n\nTexte trois.\n",
    "quatre": "## Quatre\n\nTexte quatre.\n",
}


# --- F15: one read, the manifest describes what was assembled (base) --------------


def test_legacy_bundle_reads_each_section_once(tmp_path, monkeypatch):
    part = tmp_path / "s.md"
    part.write_text("# Avant\n\nTexte.\n", encoding="utf-8")
    calls = []
    real = A._read_regular

    def once(path, limit, what):
        data = real(path, limit, what)
        calls.append(path)
        part.write_text("# Après\n\nTexte.\n", encoding="utf-8")  # changed after the read
        return data

    monkeypatch.setattr(A, "_read_regular", once)
    markdown, sources = B.assemble([part])
    assert "# Avant" in markdown and len(calls) == 1
    assert sources[0]["sha256"] == hashlib.sha256(b"# Avant\n\nTexte.\n").hexdigest()


def test_legacy_bundle_never_rereads_with_pathlib(tmp_path, monkeypatch):
    part = tmp_path / "s.md"
    part.write_text("# Titre\n\nTexte.\n", encoding="utf-8")

    def forbidden(*_a, **_k):
        raise AssertionError("seconde lecture de la section")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    markdown, _ = B.assemble([part])
    assert markdown == "# Titre\n\nTexte.\n"


def test_legacy_bundle_output_is_unchanged_for_crlf_and_spaces(tmp_path):
    part = tmp_path / "s.md"
    part.write_bytes("# Titre\r\n\r\nLigne  \r\nfin é\r\n\r\n".encode())
    markdown, sources = B.assemble([part])
    assert markdown == "# Titre\n\nLigne  \nfin é\n"
    assert sources[0]["sha256"] == hashlib.sha256(part.read_bytes()).hexdigest()


def test_legacy_over_60000_points_to_the_sectioned_path(tmp_path):
    parts = []
    for i in range(6):
        path = tmp_path / f"p{i}.md"
        path.write_text(f"# Partie {i}\n\n" + "abcd " * 2200, encoding="utf-8")
        parts.append(path)
    assert len(B.assemble(parts[:5])[0].encode()) == 55_084
    with pytest.raises(ValueError, match="60 000 octets.*--plan"):
        B.assemble(parts)


# --- F16: interrupted flat publication (base) -------------------------------------


def test_legacy_ctrl_c_during_publication_leaves_nothing(tmp_path, monkeypatch):
    part = tmp_path / "s.md"
    part.write_text("# Titre\n\nTexte.\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "etranger.txt").write_text("à garder", encoding="utf-8")
    real = os.link
    count = {"n": 0}

    def link(src, dst, **kw):
        count["n"] += 1
        if count["n"] == 2:
            raise KeyboardInterrupt
        return real(src, dst, **kw)

    monkeypatch.setattr(os, "link", link)
    with pytest.raises(KeyboardInterrupt):
        B.build_bundle([part], out, "test", apply=True)
    assert sorted(p.name for p in out.iterdir()) == ["etranger.txt"]


def test_legacy_cleanup_never_removes_a_file_it_did_not_link(tmp_path, monkeypatch):
    part = tmp_path / "s.md"
    part.write_text("# Titre\n\nTexte.\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    real = os.link
    count = {"n": 0}

    def link(src, dst, **kw):
        count["n"] += 1
        result = real(src, dst, **kw)
        if count["n"] == 1:  # someone replaces our file, then we are interrupted
            Path(dst).unlink()
            Path(dst).write_text("autre", encoding="utf-8")
        if count["n"] == 2:
            raise KeyboardInterrupt
        return result

    monkeypatch.setattr(os, "link", link)
    with pytest.raises(KeyboardInterrupt):
        B.build_bundle([part], out, "test", apply=True)
    assert [p.read_text(encoding="utf-8") for p in out.iterdir()] == ["autre"]


# --- Plan ---------------------------------------------------------------------------


@pytest.mark.parametrize(("change", "message"), [
    ({"schema_version": "9.0.0"}, "version"),
    ({"document_id": "Mauvais Id"}, "document_id"),
    ({"extra": 1}, "aucun autre champ"),
    ({"toc": "parfois"}, "toc"),
    ({"language": "de"}, "langue"),
    ({"sections": []}, "1 à 16"),
    ({"sections": [{"id": "a", "path": "/etc/passwd.md"}]}, "relatif"),
    ({"sections": [{"id": "a", "path": "../a.md"}]}, "relatif"),
    ({"sections": [{"id": "a", "path": "a.txt"}]}, ".md"),
    ({"sections": [{"id": "a", "path": "a.md"}, {"id": "a", "path": "b.md"}]}, "répété"),
    ({"sections": [{"id": "a", "path": "a.md"}, {"id": "b", "path": "a.md"}]}, "deux fois"),
    ({"sections": [{"id": "A", "path": "a.md"}]}, "invalide"),
])
def test_plan_refusals(tmp_path, change, message):
    plan = {"schema_version": "1.0.0", "document_id": "essai",
            "sections": [{"id": "a", "path": "a.md"}], **change}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        A.read_plan(tmp_path / "plan.json")


def test_plan_refuses_duplicate_keys_and_17_sections(tmp_path):
    (tmp_path / "plan.json").write_text(
        '{"schema_version": "1.0.0", "document_id": "a", "document_id": "b", '
        '"sections": [{"id": "a", "path": "a.md"}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="dupliqu|répét"):
        A.read_plan(tmp_path / "plan.json")
    entries = [{"id": f"s{i}", "path": f"s{i}.md"} for i in range(17)]
    (tmp_path / "plan.json").write_text(json.dumps(
        {"schema_version": "1.0.0", "document_id": "a", "sections": entries}),
        encoding="utf-8")
    with pytest.raises(ValueError, match="1 à 16"):
        A.read_plan(tmp_path / "plan.json")


def test_same_file_name_in_two_folders_keeps_distinct_ids(tmp_path):
    plan = _demo(tmp_path)
    loaded = A.read_plan(plan)
    paths = dict(loaded.sections)
    assert Path(paths["contexte"]).name == Path(paths["reseau"]).name == "notes.md"


@pytest.mark.parametrize(("content", "message"), [
    (None, "absent|introuvable|non régulière"),
    ("", "vide"),
    ("   \n\n", "vide"),
    (b"\xff\xfe", "UTF-8"),
    ("a\x00b", "NUL|binaire"),
])
def test_section_refusals_are_located(tmp_path, content, message):
    plan = _plan(tmp_path / "src", {"un": "## Un\n"})
    target = tmp_path / "src" / "un.md"
    if content is None:
        target.unlink()
    elif isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="refusée") as caught:
        _run(plan, tmp_path / "out")
    assert caught.value.report[0]["id"] == "un"  # type: ignore[attr-defined]
    assert pytest.importorskip("re").search(message, caught.value.report[0]["reason"])


def test_section_symlink_and_fifo_are_refused(tmp_path):
    plan = _plan(tmp_path / "src", {"un": "## Un\n"})
    target = tmp_path / "src" / "un.md"
    target.unlink()
    (tmp_path / "ailleurs.md").write_text("## Ailleurs\n", encoding="utf-8")
    target.symlink_to(tmp_path / "ailleurs.md")
    with pytest.raises(ValueError, match="symbolique"):
        _run(plan, tmp_path / "out")
    target.unlink()
    os.mkfifo(target)
    with pytest.raises(ValueError, match="régulier"):
        _run(plan, tmp_path / "out")


def test_section_over_12000_bytes_is_refused(tmp_path):
    plan = _plan(tmp_path / "src", {"un": "## Un\n\n" + "é" * 6000})
    with pytest.raises(ValueError, match="12 000|12000"):
        _run(plan, tmp_path / "out")


# --- Normalization: original, normalized, assembled ---------------------------------


def test_normalization_keeps_raw_and_normalized_hashes(tmp_path):
    raw = "\ufeff## Été\r\n\r\nLigne avec espaces   \r\n日本\r\n\r\n\r\n".encode()
    text, endings, bom = A.normalize(raw, "un")
    assert text == "## Été\n\nLigne avec espaces   \n日本\n"
    assert endings == "crlf" and bom is True
    assert A.normalize(b"a\rb\n", "x")[1] == "mixed"
    assert A.normalize(b"a\rb\r", "x")[1] == "cr"
    plan = _plan(tmp_path / "src", {"un": "## Un\n"})
    (tmp_path / "src" / "un.md").write_bytes(raw)
    report = _publish(plan, tmp_path / "out", formats=("docx", "odt"))
    record = json.loads((tmp_path / "out" / "edition" / "edition.manifest.json").read_text())
    entry = record["sections"][0]
    assert entry["raw_sha256"] == hashlib.sha256(raw).hexdigest()
    assert entry["normalized_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert entry["byte_order_mark"] is True and entry["line_endings"] == "crlf"
    assert (tmp_path / "out" / "edition" / "sources" / "un.md").read_bytes() == raw
    assembled = (tmp_path / "out" / "edition" / "edition.md").read_text(encoding="utf-8")
    first, last = entry["assembled_lines"]
    assert assembled.splitlines()[first - 1:last] == text.splitlines()
    assert "Ligne avec espaces   " in assembled
    assert report["published"] == "edition/"


def test_manifest_has_no_absolute_path_and_disclaims_quality(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    _publish(plan, tmp_path / "out", formats=("docx",))
    text = (tmp_path / "out" / "edition" / "edition.manifest.json").read_text()
    assert str(tmp_path) not in text and os.sep + "tmp" not in text
    record = json.loads(text)
    assert record["schema_version"] == "2.0.0"
    assert record["kind"] == "sectioned-markdown-edition"
    assert record["scope"] == "not-proof-of-technical-correctness"
    assert record["visual_qualification"] is False
    assert [s["id"] for s in record["sections"]] == list(SIMPLE)
    assert [s["order"] for s in record["sections"]] == [1, 2, 3, 4]
    assert record["engine"]["render_profile"] == A.RENDER_PROFILE
    assert record["human_approval"]["edition_id"] == record["edition_id"]


# --- One edition: boundaries ----------------------------------------------------------


@pytest.mark.parametrize(("text", "reason"), [
    ("## Un\n\n```python\nprint(1)\n", "code"),
    ("## Un\n\n~~~\nx\n", "code"),
])
def test_unclosed_block_is_refused_with_section_and_fix(tmp_path, text, reason):
    plan = _plan(tmp_path / "src", {"un": text, "deux": "## Deux\n\nTexte.\n"})
    with pytest.raises(ValueError, match=f"section « un ».*{reason}") as caught:
        _run(plan, tmp_path / "out")
    assert "fermer" in str(caught.value) or "ajouter" in str(caught.value)


def test_section_end_does_not_change_the_next_section(tmp_path):
    # Sections are joined by a blank line: a closed list or table stays closed and the
    # next section keeps its meaning. An indented start would continue the previous
    # list item: refused, with both sections named.
    sections = {"un": "## Un\n\n- a\n- b\n", "deux": "Suite sans titre.\n"}
    edition = A.build_edition(*_built(tmp_path, sections))
    assert "Suite sans titre." in edition.markdown
    table = {"un": "## Un\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", "deux": "| 3 | 4 |\n"}
    edition = A.build_edition(*_built(tmp_path / "t", table))
    assert sum(kind == "table" for kind, _ in edition.parts) == 1  # "| 3 | 4 |" stays text
    lazy = {"un": "## Un\n\n- a\n- b\n", "deux": "  suite indentée\n"}
    with pytest.raises(ValueError, match="section « un ».*liste.*section « deux »"):
        A.build_edition(*_built(tmp_path / "l", lazy))


def _built(tmp_path: Path, sections: dict[str, str], **kw: object):
    plan_path = _plan(tmp_path / "src", sections, **kw)
    plan = A.read_plan(plan_path)
    loaded = [A.read_section(plan, i, p) for i, p in plan.sections]
    return plan, loaded, ("docx",)


# --- One edition: links and identifiers -------------------------------------------------


def test_links_forward_back_and_duplicates_across_sections(tmp_path):
    sections = {
        "un": "## Introduction\n\nVoir [la suite](#deux.verification) et "
              "[le début](#dossier-dessai).\n\n### Vérification\n\nUn.\n",
        "deux": "## Suite\n\n### Vérification\n\n[retour](#un.verification).\n",
    }
    edition = A.build_edition(*_built(tmp_path, sections))
    from clawfedora.document_model import heading_anchors, headings, link_targets

    anchors = [value for kind, value in edition.parts if kind == "anchor"]
    assert anchors[0] == "dossier-dessai"
    assert "un.vérification" in anchors and "deux.vérification" in anchors
    targets = [target for _label, target in link_targets(list(edition.parts))]
    assert targets == ["deux.vérification", "dossier-dessai", "un.vérification"]
    assert headings(heading_anchors(list(edition.parts)))


def test_ambiguous_and_unknown_targets_are_refused(tmp_path):
    base = {"un": "## Un\n\n### Vérification\n", "deux": "## Deux\n\n### Vérification\n"}
    ambiguous = {**base, "trois": "## Trois\n\n[ici](#verification)\n"}
    with pytest.raises(ValueError, match="plusieurs sections.*#un.vérification"):
        A.build_edition(*_built(tmp_path / "a", ambiguous))
    unknown = {**base, "trois": "## Trois\n\n[ici](#verificaton)\n"}
    with pytest.raises(ValueError, match="section « trois ».*aucun titre"):
        A.build_edition(*_built(tmp_path / "b", unknown))


def test_reordering_never_redirects_a_link(tmp_path):
    sections = {
        "un": "## Un\n\n### Objectif\n\nUn.\n",
        "deux": "## Deux\n\n### Objectif\n\nDeux.\n",
        "trois": "## Trois\n\n[objectif deux](#deux.objectif)\n",
    }
    first = A.build_edition(*_built(tmp_path / "a", sections))
    second = A.build_edition(*_built(tmp_path / "b", sections, order=["trois", "deux", "un"]))
    from clawfedora.document_model import link_targets

    assert link_targets(list(first.parts)) == link_targets(list(second.parts)) == [
        ("objectif deux", "deux.objectif")]
    assert first.digest != second.digest


def test_title_heading_collision_is_qualified(tmp_path):
    sections = {"un": "## Dossier d'essai\n\nTexte.\n\n[haut](#dossier-dessai)\n"}
    edition = A.build_edition(*_built(tmp_path, sections))
    from clawfedora.document_model import link_targets

    assert link_targets(list(edition.parts)) == [("haut", "dossier-dessai")]
    assert ("anchor", "un.dossier-dessai") in edition.parts


# --- Resume ----------------------------------------------------------------------------


def test_interrupted_after_third_section_then_resumed(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"

    def stop(identifier):
        if identifier == "trois":
            raise KeyboardInterrupt

    monkeypatch.setattr(A, "_checkpoint", stop)
    with pytest.raises(KeyboardInterrupt):
        _run(plan, out)
    monkeypatch.setattr(A, "_checkpoint", lambda _i: None)
    resumed = _run(plan, out, formats=("docx",))
    assert _actions(resumed) == {"un": "réutilisée", "deux": "réutilisée",
                                 "trois": "réutilisée", "quatre": "validée"}
    again = _run(plan, out, formats=("docx",))
    assert set(_actions(again).values()) == {"réutilisée"}
    assert again["rendering"] == {"md": "réutilisé", "docx": "réutilisé"}
    assert again["edition_id"] == resumed["edition_id"]
    assert list(out.iterdir()) == []  # the dry run never writes in the destination


def test_modified_section_two_matches_a_clean_rebuild(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    before = _run(plan, out)
    (tmp_path / "src" / "deux.md").write_text("## Deux\n\nTexte modifié.\n", encoding="utf-8")
    after = _run(plan, out)
    assert _actions(after) == {"un": "réutilisée", "deux": "recalculée",
                               "trois": "réutilisée", "quatre": "réutilisée"}
    assert after["rendering"] == dict.fromkeys(("md", *A.PRINT_KINDS), "rendu")
    assert after["edition_id"] != before["edition_id"]
    clean = _run(plan, out, state_dir=tmp_path / "neuf" / "etat")
    assert clean["edition_id"] == after["edition_id"]
    for kind in ("md", *A.PRINT_KINDS):
        assert (Path(after["preview_dir"]) / f"edition.{kind}").read_bytes() == (
            Path(clean["preview_dir"]) / f"edition.{kind}").read_bytes()
    assert not Path(before["preview_dir"]).exists()  # never two editions in the cache


def test_section_moved_removed_and_reordered(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    first = _run(plan, out, formats=("docx",))
    data = json.loads(plan.read_text())
    (tmp_path / "src" / "deux.md").rename(tmp_path / "src" / "deux-bis.md")
    data["sections"] = [
        {"id": "trois", "path": "trois.md"}, {"id": "deux", "path": "deux-bis.md"},
        {"id": "un", "path": "un.md"},
    ]
    plan.write_text(json.dumps(data), encoding="utf-8")
    second = _run(plan, out, formats=("docx",))
    actions = {s["id"]: s for s in second["sections"]}
    assert actions["quatre"]["action"] == "retirée du plan"
    assert actions["deux"]["action"] == "réutilisée"
    assert actions["deux"]["moved_from"] == "deux.md"
    assert [s["id"] for s in second["sections"] if s["action"] != "retirée du plan"] == [
        "trois", "deux", "un"]
    assert second["edition_id"] != first["edition_id"]


@pytest.mark.parametrize("damage", ["truncate", "version", "foreign", "engine"])
def test_damaged_or_incompatible_state_forces_a_full_recheck(tmp_path, damage, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    _run(plan, out, formats=("docx",))
    state = tmp_path / "src" / ".clawfedora-state" / "essai" / "state.json"
    data = json.loads(state.read_text())
    if damage == "truncate":
        state.write_bytes(state.read_bytes()[:40])
    elif damage == "version":
        data["schema_version"] = "0.1.0"
        state.write_text(json.dumps(data))
    elif damage == "foreign":
        data["document_id"] = "autre"
        state.write_text(json.dumps(data))
    else:
        real = A.engine
        monkeypatch.setattr(A, "engine", lambda: {**real(), "reportlab": "0.0"})
    report = _run(plan, out, formats=("docx",))
    assert set(_actions(report).values()) == {"validée"}
    assert report["state_notes"]
    assert report["rendering"]["docx"] == "rendu"


def test_state_is_private_and_separate_from_deliverables(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    report = _publish(plan, out, formats=("docx",))
    state = tmp_path / "src" / ".clawfedora-state"
    for path in [state, *state.rglob("*")]:
        assert path.stat().st_mode & 0o077 == 0, path
    assert not any(".clawfedora-state" in f for f in report["files"])
    shared = tmp_path / "partage"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(ValueError, match="accessible à d'autres"):
        _run(plan, out, name="autre", state_dir=shared / "x")


def test_cached_render_altered_is_rendered_again(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    first = _run(plan, out, formats=("docx",))
    cached = Path(first["preview_dir"]) / "edition.docx"
    cached.write_bytes(b"altere")
    second = _run(plan, out, formats=("docx",))
    assert second["rendering"]["docx"] == "rendu"
    assert cached.read_bytes() != b"altere"


# --- Approval bound to the edition ----------------------------------------------------


def test_apply_requires_the_previewed_edition(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))
    with pytest.raises(ValueError, match="--approve"):
        _run(plan, out, apply=True, formats=("docx",))
    (tmp_path / "src" / "un.md").write_text("## Un\n\nChangé.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="a changé depuis la prévisualisation"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert list(out.iterdir()) == []
    with pytest.raises(ValueError, match="a changé"):  # another format set, another edition
        _run(plan, out, apply=True, approve=_run(plan, out)["edition_id"], formats=("docx",))


# --- Publication -------------------------------------------------------------------


def test_published_edition_is_one_directory_and_preserves_neighbours(tmp_path):
    plan = _demo(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "dossier.md").write_text("ancien livrable plat", encoding="utf-8")
    (out / "autre").mkdir()
    report = _publish(plan, out, "dossier")
    assert sorted(p.name for p in out.iterdir()) == ["autre", "dossier", "dossier.md"]
    assert (out / "dossier.md").read_text(encoding="utf-8") == "ancien livrable plat"
    edition = out / "dossier"
    produced = sorted(p.relative_to(out).as_posix() for p in edition.rglob("*") if p.is_file())
    assert produced == report["files"]
    for path in [edition, *edition.rglob("*")]:
        assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError, match="existe déjà"):
        _run(plan, out, "dossier")


def test_render_failure_publishes_nothing_and_keeps_rendered_formats(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    real = A.render

    def failing(edition, kind):
        if kind == "odt":
            raise L.RenderRefused(L.SIZE, "rendu ODT refusé (essai)")
        return real(edition, kind)

    monkeypatch.setattr(A, "render", failing)
    with pytest.raises(ValueError, match="ODT refusé"):
        _run(plan, out)
    monkeypatch.setattr(A, "render", real)
    resumed = _run(plan, out)
    assert resumed["rendering"] == {"md": "réutilisé", "pdf": "réutilisé",
                                    "docx": "réutilisé", "odt": "rendu"}
    assert list(out.iterdir()) == []


def test_pdf_only_limit_leaves_docx_and_odt_possible(tmp_path):
    sections = {"un": "## Un\n\nGlyphes absents de la police PDF : 日本語.\n"}
    plan = _plan(tmp_path / "src", sections)
    with pytest.raises(ValueError, match="DOCX ou l'ODT"):
        _run(plan, tmp_path / "out")
    report = _publish(plan, tmp_path / "out", formats=("docx", "odt"))
    names = sorted(Path(f).name for f in report["files"])
    assert "edition.pdf" not in names and {"edition.docx", "edition.odt"} <= set(names)


def test_late_collision_publishes_nothing_and_cleans_its_preparation(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))

    def other(_stage):
        (out / "edition").mkdir()
        (out / "edition" / "etranger.txt").write_text("autre publication")

    monkeypatch.setattr(A, "_before_publish", other)
    with pytest.raises(ValueError, match="apparue pendant la préparation"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert sorted(p.name for p in out.iterdir()) == ["edition"]
    assert [p.name for p in (out / "edition").iterdir()] == ["etranger.txt"]


def test_late_collision_with_an_empty_directory_is_refused_too(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))
    monkeypatch.setattr(A, "_before_publish", lambda _s: (out / "edition").mkdir())
    with pytest.raises(ValueError, match="apparue"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert list((out / "edition").iterdir()) == []


@pytest.mark.parametrize("failure", ["write", "fsync"])
def test_write_or_sync_failure_publishes_nothing(tmp_path, monkeypatch, failure):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))
    if failure == "write":
        real = A._write_new
        count = {"n": 0}

        def write(path, data):
            count["n"] += 1
            if count["n"] == 3:
                raise OSError(errno.ENOSPC, "disque plein (essai)")
            real(path, data)

        monkeypatch.setattr(A, "_write_new", write)
    else:
        def fsync_dir(_path):
            raise OSError(errno.EIO, "synchronisation impossible (essai)")

        monkeypatch.setattr(A, "_fsync_dir", fsync_dir)
    with pytest.raises(OSError, match="essai"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert list(out.iterdir()) == []


def test_ctrl_c_before_rename_publishes_nothing(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))

    def interrupt(_stage):
        raise KeyboardInterrupt

    monkeypatch.setattr(A, "_before_publish", interrupt)
    with pytest.raises(KeyboardInterrupt):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert list(out.iterdir()) == []
    monkeypatch.setattr(A, "_before_publish", lambda _s: None)
    replay = _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert replay["published"] == "edition/"


def test_staged_modification_after_manifest_is_refused(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))

    def modify(_stage):
        (_stage / "edition.md").write_bytes(b"## Modification tardive\n")

    monkeypatch.setattr(A, "_before_publish", modify)
    with pytest.raises(OSError, match="edition.md relu différent"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert not (out / "edition").exists()

    monkeypatch.setattr(A, "_before_publish", lambda _stage: None)
    report = _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    edition = out / "edition"
    record = json.loads((edition / "edition.manifest.json").read_text(encoding="utf-8"))
    assert report["manifest"]["files"] == record["files"]
    for relative, digest in record["files"].items():
        assert hashlib.sha256((edition / relative).read_bytes()).hexdigest() == digest


def test_filesystem_without_noreplace_is_refused_clearly(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))

    def unsupported(_a, _b):
        raise OSError(errno.EINVAL, "non pris en charge")

    monkeypatch.setattr(A, "_rename_noreplace", unsupported)
    with pytest.raises(ValueError, match="système de fichiers"):
        _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert list(out.iterdir()) == []


_SLOW = """
import sys, time
from pathlib import Path
from clawfedora import document_assembly as A, document_bundle as B
marker = Path(sys.argv[1])
def wait(stage):
    marker.write_text(stage.name)
    time.sleep(60)
A._before_publish = wait
sys.exit(B.main(sys.argv[2:]))
"""


def _slow_publish(tmp_path: Path, plan: Path, out: Path, edition_id: str):
    marker = tmp_path / "marker"
    marker.unlink(missing_ok=True)
    process = subprocess.Popen(
        [sys.executable, "-c", _SLOW, str(marker), "--plan", str(plan), "--output-dir",
         str(out), "--name", "edition", "--formats", "docx", "--apply", "--approve",
         edition_id], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 60
    while not marker.exists():
        assert process.poll() is None, process.communicate()
        assert time.monotonic() < deadline
        time.sleep(0.05)
    return process, marker.read_text()


def test_sigterm_in_a_subprocess_publishes_nothing(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))
    process, _stage = _slow_publish(tmp_path, plan, out, preview["edition_id"])
    process.send_signal(signal.SIGTERM)
    _stdout, stderr = process.communicate(timeout=60)
    assert process.returncode == 143
    assert "SIGTERM" in stderr.decode()
    assert list(out.iterdir()) == []


def test_sigkill_leaves_a_private_preparation_that_clean_removes(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    preview = _run(plan, out, formats=("docx",))
    process, stage = _slow_publish(tmp_path, plan, out, preview["edition_id"])
    process.kill()
    process.communicate(timeout=60)
    assert [p.name for p in out.iterdir()] == [stage]  # never presented as delivered
    assert (out / stage).stat().st_mode & 0o077 == 0
    report = _run(plan, out, formats=("docx",))
    assert report["stale_preparations"] == [stage]
    verdict = A.verify_delivery(out / stage)
    assert verdict["ok"] is True  # complete but unpublished: --clean decides
    foreign = out / ".clawfedora-edition-edition-999999-abcdefgh"
    foreign.mkdir()
    (foreign / "notes-personnelles.txt").write_text("à garder", encoding="utf-8")
    cleaned = A.clean(out, "edition")
    assert cleaned == {"removed": [stage], "kept_foreign_content": [foreign.name]}
    assert sorted(p.name for p in out.iterdir()) == [foreign.name]
    assert (foreign / "notes-personnelles.txt").read_text(encoding="utf-8") == "à garder"
    replay = _run(plan, out, apply=True, approve=preview["edition_id"], formats=("docx",))
    assert replay["published"] == "edition/"


def test_clean_ignores_running_preparations_and_foreign_names(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    alive = out / f".clawfedora-edition-edition-{os.getpid()}-abcdefgh"
    alive.mkdir()
    (out / ".clawfedora-edition-sans-pid").mkdir()
    (out / "edition.md").write_text("étranger", encoding="utf-8")
    assert A.clean(out, None) == {"removed": [], "kept_foreign_content": []}
    assert len(list(out.iterdir())) == 3


@pytest.mark.parametrize("shared", [False, True])
def test_two_concurrent_publications_of_one_name(tmp_path, shared):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    edition_id = _run(plan, out, formats=("docx",))["edition_id"]
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "clawfedora.document_bundle", "--plan", str(plan),
             "--output-dir", str(out), "--name", "edition", "--formats", "docx",
             "--apply", "--approve", edition_id, "--state-dir",
             str(tmp_path / ("shared" if shared else f"s{n}") / "e")],
            env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for n in range(2)
    ]
    results = [(p.wait(timeout=120), p.stderr.read().decode()) for p in processes]
    codes = sorted(code for code, _ in results)
    assert codes == [0, 2], results
    refused = next(err for code, err in results if code == 2)
    assert "existe déjà" in refused or "apparue" in refused
    assert sorted(p.name for p in out.iterdir()) == ["edition"]
    assert A.verify_delivery(out / "edition")["ok"]


# --- Verification ------------------------------------------------------------------


def test_verify_reports_missing_modified_extra_and_version(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    _publish(plan, out, formats=("docx",))
    edition = out / "edition"
    assert A.verify_delivery(edition, rebuild=True)["ok"]
    (edition / "edition.docx").unlink()
    (edition / "sources" / "un.md").write_text("changé", encoding="utf-8")
    (edition / "en-trop.txt").write_text("x", encoding="utf-8")
    problems = A.verify_delivery(edition)["problems"]
    assert "fichier manquant : edition.docx" in problems
    assert "contenu modifié : sources/un.md" in problems
    assert "fichier inattendu : en-trop.txt" in problems
    manifest = edition / "edition.manifest.json"
    record = json.loads(manifest.read_text())
    manifest.write_text(json.dumps({**record, "schema_version": "3.0.0"}))
    assert "incompatible" in A.verify_delivery(edition)["problems"][0]


def test_verify_detects_a_non_reproducible_export(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    _publish(plan, out, formats=("docx",))
    edition = out / "edition"
    manifest = edition / "edition.manifest.json"
    record = json.loads(manifest.read_text())
    forged = b"PK forged"
    (edition / "edition.docx").write_bytes(forged)
    record["files"]["edition.docx"] = hashlib.sha256(forged).hexdigest()
    manifest.write_text(json.dumps(record))
    assert A.verify_delivery(edition)["ok"]  # hashes alone match
    verdict = A.verify_delivery(edition, rebuild=True)
    assert verdict["problems"] == ["export non reproductible : edition.docx"]


def test_verify_other_engine_never_regenerates(tmp_path, monkeypatch):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    _publish(plan, out, formats=("docx",))
    before = {p: p.read_bytes() for p in (out / "edition").rglob("*") if p.is_file()}
    real = A.engine
    monkeypatch.setattr(A, "engine", lambda: {**real(), "python-docx": "99"})
    verdict = A.verify_delivery(out / "edition", rebuild=True)
    assert verdict["ok"] and "moteur différent" in verdict["notes"][0]
    assert before == {p: p.read_bytes() for p in (out / "edition").rglob("*") if p.is_file()}


def test_verify_accepts_legacy_flat_manifests(tmp_path):
    part = tmp_path / "s.md"
    part.write_text("# Titre\n\nTexte.\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    B.build_bundle([part], out, "plat", apply=True)
    verdict = A.verify_delivery(out / "plat.manifest.json")
    assert verdict["ok"] and verdict["schema_version"] == "1.0.0"
    (out / "plat.odt").write_bytes(b"x")
    assert A.verify_delivery(out / "plat.manifest.json")["problems"] == [
        "contenu modifié : plat.odt"]


# --- CLI -------------------------------------------------------------------------------


def test_cli_dry_run_then_apply_then_verify(tmp_path, capsys):
    plan = _demo(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    base = ["--plan", str(plan), "--output-dir", str(out), "--name", "dossier"]
    assert B.main(base) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["dry_run"] and preview["next"].endswith(preview["edition_id"])
    assert B.main([*base, "--apply", "--approve", preview["edition_id"]]) == 0
    capsys.readouterr()
    assert B.main(["--verify", str(out / "dossier"), "--rebuild"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"]
    with pytest.raises(SystemExit) as caught:
        B.main([*base, "--formats", "pdf,pdf"])
    assert caught.value.code == 2
    with pytest.raises(SystemExit):
        B.main(["--part", str(plan.parent / "04-exploitation.md"), "--output-dir", str(out),
                "--name", "x", "--approve", "abc"])
    assert "--approve" in capsys.readouterr().err


def test_cli_refused_sections_are_listed(tmp_path, capsys):
    plan = _plan(tmp_path / "src", {"un": "## Un\n\n```\nouvert\n", "deux": "## Deux\n"})
    (tmp_path / "out").mkdir()
    with pytest.raises(SystemExit) as caught:
        B.main(["--plan", str(plan), "--output-dir", str(tmp_path / "out"), "--name", "e"])
    assert caught.value.code == 2
    captured = capsys.readouterr()
    listed = json.loads(captured.out)["sections"]
    assert [s["action"] for s in listed] == ["refusée", "validée"]
    assert "section « un »" in captured.err


# --- Capacity (measured; see docs/ASSEMBLAGE_DOCUMENTS.md) ---------------------------


def test_capacity_beyond_the_flat_mode(tmp_path):
    sections = {f"partie-{i}": f"## Partie {i}\n\n" + "abcd " * 2200 for i in range(16)}
    plan, loaded, _ = _built(tmp_path, sections)
    edition = A.build_edition(plan, loaded[:6], ("docx",))
    assert len(edition.markdown.encode()) > 60_000
    full = A.build_edition(plan, loaded, ("docx",))
    assert len(full.markdown.encode()) <= L.ASSEMBLY_SOURCE_BYTES


def test_assembly_limits_are_separate_from_agent_limits():
    assert L.SECTION_BYTES == 12_000 and L.SECTION_MAX_PARTS == 16
    assert L.DOCUMENT_SOURCE_BYTES == 60_000 and L.DOCUMENT_BLOCKS == 500
    assert L.RENDER_PDF_PAGES == 80
    assert L.ASSEMBLY_SOURCE_BYTES == 192_000 and L.ASSEMBLY_PDF_PAGES == 200


def test_assembly_block_limit_is_enforced(tmp_path):
    sections = {"un": "## Un\n\n" + "- e\n" * 2_500}
    with pytest.raises(ValueError, match="2 400|2400|blocs"):
        A.build_edition(*_built(tmp_path, sections))


# --- Demo: the three formats carry every chapter --------------------------------------


def test_demo_edition_in_three_formats(tmp_path):
    plan = _demo(tmp_path)
    out = tmp_path / "out"
    _publish(plan, out, "dossier")
    edition = out / "dossier"
    markers = ["Fin du chapitre contexte.", "Fin du chapitre réseau.",
               "Fin du chapitre stockage.", "Fin du chapitre exploitation."]
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO((edition / "dossier.pdf").read_bytes()))
    pages = [page.extract_text() for page in reader.pages]
    seen = [next(n for n, text in enumerate(pages) if m in text) for m in markers]
    assert seen == sorted(seen) and len(pages) >= 3
    for number, text in enumerate(pages, start=1):  # continuous page numbers
        lines = [line.strip() for line in text.splitlines()]
        assert str(number) in lines or (
            f"Dossier InfraOps — plateforme Atlas {number}" in lines), (number, lines[:3])
    outline = reader.outline
    assert outline[0].title == "Dossier InfraOps — plateforme Atlas"
    chapters = [o.title for o in outline[1] if not isinstance(o, list)]
    assert chapters == ["Contexte", "Réseau", "Stockage", "Exploitation"]
    assert "Sommaire" in pages[0]
    for kind, member in (("docx", "word/document.xml"), ("odt", "content.xml")):
        with zipfile.ZipFile(edition / f"dossier.{kind}") as archive:
            root = ElementTree.fromstring(archive.read(member))
        paragraph = {"docx": "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p",
                     "odt": "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p"}[kind]
        texts = ["".join(_text(p, kind)) for p in root.iter(paragraph)]
        positions = [texts.index(m) for m in markers]
        assert positions == sorted(positions), kind
    # Every link (contents included) reaches its own heading, read from the bytes.
    from clawfedora import print_links
    from clawfedora.document_exports import prepare

    loaded = A.read_plan(plan)
    built = A.build_edition(loaded, [A.read_section(loaded, i, p) for i, p in loaded.sections],
                            A.PRINT_KINDS)
    prepared, _theme = prepare(list(built.parts), toc="always")
    for kind in A.PRINT_KINDS:
        print_links.verify((edition / f"dossier.{kind}").read_bytes(), kind, prepared)


def _text(element, kind):
    """Paragraph text, with ODT compressed spaces (text:s) expanded."""
    space = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}s"
    if element.text:
        yield element.text
    for child in element:
        if kind == "odt" and child.tag == space:
            yield " " * int(child.get(
                "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}c", "1"))
        else:
            yield from _text(child, kind)
        if child.tail:
            yield child.tail


# Counter-audit #553: preserve unrelated data and check the whole manifest.
def test_preview_never_removes_source_or_foreign_state(tmp_path):
    project = tmp_path / "project"
    plan = _plan(project, {"render-archive/edition.md": "# Chapitre\n"})
    project.chmod(0o700)
    foreign = project / "state.json"
    foreign.write_bytes(b'{"other":true}')
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="chevauchement"):
        _run(plan, tmp_path / "out", state_dir=project)
    assert all(p.read_bytes() == data for p, data in before.items())


@pytest.mark.parametrize("filename", ["state.json", "render-archive/edition.md"])
def test_unowned_state_directory_is_untouched(tmp_path, filename):
    plan = _plan(tmp_path / "src", SIMPLE)
    work = tmp_path / "work"
    work.mkdir(mode=0o700)
    foreign = work / filename
    foreign.parent.mkdir(exist_ok=True)
    foreign.write_bytes(b"other project")
    with pytest.raises(ValueError):
        _run(plan, tmp_path / "out", state_dir=work)
    assert foreign.read_bytes() == b"other project"


def test_recalculation_preserves_foreign_files(tmp_path):
    plan = _plan(tmp_path / "src", SIMPLE)
    out = tmp_path / "out"
    cache = Path(_run(plan, out)["preview_dir"])
    foreign = cache / "edition.txt"
    foreign.write_bytes(b"mine")
    neighbour = cache.parent / "render-archive"
    neighbour.mkdir()
    (neighbour / "edition.md").write_bytes(b"mine")
    (plan.parent / "un.md").write_text("## Modifié")
    _run(plan, out)
    assert foreign.read_bytes() == (neighbour / "edition.md").read_bytes() == b"mine"
    with pytest.raises(ValueError, match="chevauchement"):
        _run(plan, out, state_dir=out / "state")


def test_clean_preserves_lookalike_with_valid_filename(tmp_path):
    stage = tmp_path / ".clawfedora-edition-edition-999999-abcdefgh"
    stage.mkdir(mode=0o700)
    foreign = stage / "edition.md"
    foreign.write_bytes(b"mine")
    assert A.clean(tmp_path, "edition")["removed"] == []
    assert foreign.read_bytes() == b"mine"


@pytest.fixture
def delivery(tmp_path):
    _publish(_plan(tmp_path / "src", SIMPLE), tmp_path / "out")
    return tmp_path / "out" / "edition" / "edition.manifest.json"


@pytest.mark.parametrize(("key", "value"), [
    ("raw_sha256", "0" * 64), ("normalized_sha256", "0" * 64), ("raw_bytes", 0),
    ("line_endings", "crlf"), ("byte_order_mark", True), ("assembled_lines", [1, 2]),
    ("order", True), ("source", "../un.md"), ("id", "deux"),
])
def test_inconsistent_source_metadata_is_refused(delivery, key, value):
    data = json.loads(delivery.read_bytes())
    data["sections"][0][key] = value
    delivery.write_text(json.dumps(data))
    for rebuild in (False, True):
        assert not A.verify_delivery(delivery.parent, rebuild=rebuild)["ok"]


@pytest.mark.parametrize("relative", ["edition.pdf", "sources/un.md"])
def test_missing_file_and_missing_declaration_are_refused(delivery, relative):
    data = json.loads(delivery.read_bytes())
    (delivery.parent / relative).unlink()
    del data["files"][relative]
    delivery.write_text(json.dumps(data))
    for rebuild in (False, True):
        assert not A.verify_delivery(delivery.parent, rebuild=rebuild)["ok"]


@pytest.mark.parametrize(("key", "value"), [
    ("files", {}), ("formats", ["md", "pdf", "pdf"]), ("formats", ["md", "unknown"]),
    ("sections", []), ("sections", [None]), ("engine", []), ("edition_id", "wrong"),
    ("edition_sha256", "0" * 64), ("human_approval", {}), ("title", 42),
])
def test_invalid_manifest_is_a_business_error(delivery, key, value):
    data = json.loads(delivery.read_bytes())
    data[key] = value
    delivery.write_text(json.dumps(data))
    assert not A.verify_delivery(delivery, rebuild=True)["ok"]
    del data[key]
    delivery.write_text(json.dumps(data))
    assert not A.verify_delivery(delivery, rebuild=True)["ok"]


def test_rebuild_refuses_linked_source_directory(delivery):
    sources = delivery.parent / "sources"
    moved = sources.rename(delivery.parent.parent / "other")
    sources.symlink_to(moved, target_is_directory=True)
    assert not A.verify_delivery(delivery, rebuild=True)["ok"]
