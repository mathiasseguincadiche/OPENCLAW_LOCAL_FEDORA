"""Synthetic R14 demos use the real comparator without claiming qualification."""
from __future__ import annotations

import json
import runpy
import shutil
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validation/demo_editorial_comparison.py"
DEMO = runpy.run_path(str(SCRIPT))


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
