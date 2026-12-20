"""Synthetic R14 demos use the real comparator without claiming qualification."""
from __future__ import annotations

import hashlib
import json
import os
import runpy
import shutil
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validation/demo_editorial_comparison.py"
DEMO = runpy.run_path(str(SCRIPT))


def _copy_demo_repo(base: Path) -> Path:
    repo = base / "repo"
    (repo / "config/editorial").mkdir(parents=True)
    (repo / "docs/editorial-demo").mkdir(parents=True)
    shutil.copy(ROOT / "config/editorial/comparative-briefs.json", repo / "config/editorial")
    shutil.copy(ROOT / "docs/editorial-demo/r14-synthetic.json", repo / "docs/editorial-demo")
    return repo


def test_demo_covers_every_brief_and_section_without_qualification(tmp_path, capsys):
    output = tmp_path / "private"
    assert DEMO["main"](["--output", str(output)]) == 0
    assert "pairs=8" in capsys.readouterr().out
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["assessment"] == "SYNTHETIC_R14_DEMONSTRATIONS_NOT_QUALIFIED"
    assert report["pair_count"] == 8
    assert {(row["case"], row["section"]) for row in report["pairs"]} == {
        ("readme", 1), ("cours", 1), ("procedure", 1), ("architecture", 1),
        ("audit", 1), ("dossier-long", 1), ("dossier-long", 2), ("dossier-long", 3),
    }
    assert report["actual_agent_outputs"] is False
    assert report["synthetic_commit_identifiers"] is True
    assert report["conditions_attested"] is False
    assert report["human_review"] == "NOT_RUN"
    assert report["native_review"] == "NOT_RUN"
    assert report["editorial_score"] is None
    assert report["publication_approved"] is False
    assert len(report["files"]) == 56
    published = {
        path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in output.rglob("*")
        if path.is_file() and path.name != "report.json"
    }
    assert published == report["files"]
    assert (output / "report.json").read_bytes() == DEMO["_json"](report)

    for row in report["pairs"]:
        folder = output / f"{row['case']}-{row['section']:02d}"
        prepared = json.loads((folder / "prepared.json").read_text(encoding="utf-8"))
        evaluation = json.loads((folder / "evaluation.json").read_text(encoding="utf-8"))
        assert prepared["assessment"] == "PAIRED_COMPARISON_PREPARED_NOT_QUALIFIED"
        assert prepared["human_review"] == "NOT_RUN"
        assert prepared["native_review"] == "NOT_RUN"
        assert evaluation["assessment"] == "DECLARED_REVIEW_INCOMPLETE"
        assert evaluation["independence_verified"] is False
        assert evaluation["native_review"] == "NOT_RUN"
        assert evaluation["editorial_score"] is None
        assert evaluation["publication_approved"] is False
        assert all(
            item["verdict"] == "NOT_EVALUATED"
            for group in evaluation["manual_declarations"].values()
            for item in group.values()
        )

    for path in (output, *output.rglob("*")):
        assert not path.is_symlink()
        expected = 0o700 if path.is_dir() else 0o600
        assert stat.S_IMODE(path.stat().st_mode) == expected

    source = json.loads((ROOT / "docs/editorial-demo/r14-synthetic.json").read_text())
    serialized = json.dumps(report, ensure_ascii=False)
    for case in source["cases"].values():
        for section in case["sections"]:
            assert section["baseline"] not in serialized
            assert section["candidate"] not in serialized


def test_demo_refuses_output_inside_a_git_repository(tmp_path):
    repo = tmp_path / "repo"
    (repo / "config/editorial").mkdir(parents=True)
    (repo / "docs/editorial-demo").mkdir(parents=True)
    shutil.copy(ROOT / "config/editorial/comparative-briefs.json", repo / "config/editorial")
    shutil.copy(ROOT / "docs/editorial-demo/r14-synthetic.json", repo / "docs/editorial-demo")
    output = repo / "private-output"
    with pytest.raises(ValueError, match="hors du dépôt"):
        DEMO["generate"](repo, output)
    assert not output.exists()


def test_demo_refuses_symlinked_output_before_any_write(tmp_path):
    actual = tmp_path / "actual"
    actual.mkdir()
    link = tmp_path / "link"
    link.symlink_to(actual, target_is_directory=True)

    with pytest.raises(ValueError, match="chemin de réception lié interdit"):
        DEMO["generate"](ROOT, link / "out")

    assert list(actual.iterdir()) == []


def test_demo_validates_every_section_before_creating_output(tmp_path):
    repo = tmp_path / "repo"
    (repo / "config/editorial").mkdir(parents=True)
    (repo / "docs/editorial-demo").mkdir(parents=True)
    shutil.copy(ROOT / "config/editorial/comparative-briefs.json", repo / "config/editorial")
    source = repo / "docs/editorial-demo/r14-synthetic.json"
    shutil.copy(ROOT / "docs/editorial-demo/r14-synthetic.json", source)
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["cases"]["dossier-long"]["sections"][2]["candidate"] = ""
    source.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "private-output"

    with pytest.raises(ValueError, match="texte de démonstration R14 invalide"):
        DEMO["generate"](repo, output)

    assert not output.exists()


def test_demo_refuses_parent_substitution_before_publication(tmp_path, monkeypatch):
    parent = tmp_path / "parent"
    parent.mkdir()
    actual = tmp_path / "actual"
    actual.mkdir()
    output = parent / "out"
    original_mkdir = Path.mkdir
    swapped = False

    def replace_parent(self, *args, **kwargs):
        nonlocal swapped
        if not swapped:
            parent.rename(tmp_path / "parent-original")
            parent.symlink_to(actual, target_is_directory=True)
            swapped = True
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", replace_parent)
    with pytest.raises(ValueError, match="chemin de réception"):
        DEMO["generate"](ROOT, output)

    assert swapped
    assert list(actual.iterdir()) == []


def test_demo_refuses_parent_substitution_during_publication(tmp_path, monkeypatch):
    parent = tmp_path / "parent"
    parent.mkdir()
    actual = tmp_path / "actual"
    actual.mkdir()
    output = parent / "out"
    original_copy = DEMO["generate"].__globals__["_copy_tree"]
    swapped = False

    def replace_during_copy(source, destination):
        nonlocal swapped
        if not swapped:
            parent.rename(tmp_path / "parent-original")
            parent.symlink_to(actual, target_is_directory=True)
            swapped = True
        return original_copy(source, destination)

    monkeypatch.setitem(DEMO["generate"].__globals__, "_copy_tree", replace_during_copy)
    with pytest.raises(ValueError, match="chemin de réception"):
        DEMO["generate"](ROOT, output)

    assert swapped
    assert list(actual.iterdir()) == []
    assert list((tmp_path / "parent-original").iterdir()) == []


def test_demo_rejects_invalid_conditions_before_creating_output(tmp_path):
    repo = _copy_demo_repo(tmp_path)
    source = repo / "docs/editorial-demo/r14-synthetic.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["conditions"]["model"] = ""
    source.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "private-output"

    with pytest.raises(ValueError, match="conditions comparables à documenter"):
        DEMO["generate"](repo, output)

    assert not output.exists()


def test_demo_rejects_invalid_brief_before_creating_output(tmp_path):
    repo = _copy_demo_repo(tmp_path)
    brief_file = repo / "config/editorial/comparative-briefs.json"
    payload = json.loads(brief_file.read_text(encoding="utf-8"))
    payload["cases"]["dossier-long"]["brief"] = None
    brief_file.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "private-output"

    with pytest.raises(ValueError, match="briefs comparatifs invalides"):
        DEMO["generate"](repo, output)

    assert not output.exists()


def test_demo_does_not_publish_partial_work_on_late_error(tmp_path, monkeypatch):
    original_prepare = DEMO["generate"].__globals__["prepare"]
    calls = 0

    def fail_second_pair(repo, folder):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("erreur tardive de démonstration")
        return original_prepare(repo, folder)

    monkeypatch.setitem(DEMO["generate"].__globals__, "prepare", fail_second_pair)
    output = tmp_path / "private-output"
    with pytest.raises(ValueError, match="erreur tardive de démonstration"):
        DEMO["generate"](ROOT, output)

    assert calls == 2
    assert not output.exists()


def test_demo_supports_long_output_names(tmp_path):
    output = tmp_path / ("x" * 240)
    report = DEMO["generate"](ROOT, output)

    assert report["pair_count"] == 8
    assert (output / "report.json").is_file()


def _write_at(parent, relative, raw):
    parts = relative.split("/")
    descriptors = [parent]
    for part in parts[:-1]:
        descriptors.append(DEMO["_open_directory"](part, descriptors[-1]))
    descriptor = os.open(
        parts[-1], os.O_WRONLY | os.O_NOFOLLOW | os.O_TRUNC, dir_fd=descriptors[-1],
    )
    try:
        os.write(descriptor, raw)
    finally:
        os.close(descriptor)
        for opened in reversed(descriptors[1:]):
            os.close(opened)


def test_demo_refuses_work_modification_after_report(tmp_path, monkeypatch):
    original_copy = DEMO["generate"].__globals__["_copy_tree"]
    swapped = False

    def modify_before_copy(source, destination):
        nonlocal swapped
        if not swapped:
            (source / "readme-01/candidate.md").write_bytes(b"Candidat modifie apres rapport.")
            swapped = True
        return original_copy(source, destination)

    monkeypatch.setitem(DEMO["generate"].__globals__, "_copy_tree", modify_before_copy)
    output = tmp_path / "private-output"
    with pytest.raises(ValueError, match="R14"):
        DEMO["generate"](ROOT, output)
    assert not output.exists()


@pytest.mark.parametrize("relative", ["readme-01/candidate.md", "report.json"])
def test_demo_refuses_staged_modification_before_rename(tmp_path, monkeypatch, relative):
    original_rename = DEMO["generate"].__globals__["_rename_noreplace"]

    def modify_before_rename(source, target, source_fd, target_fd):
        stage = DEMO["_open_directory"](source, source_fd)
        try:
            _write_at(stage, relative, b"Contenu staged divergent.")
        finally:
            os.close(stage)
        return original_rename(source, target, source_fd, target_fd)

    monkeypatch.setitem(
        DEMO["generate"].__globals__, "_rename_noreplace", modify_before_rename,
    )
    output = tmp_path / "private-output"
    with pytest.raises(ValueError, match="R14"):
        DEMO["generate"](ROOT, output)
    assert not output.exists()
