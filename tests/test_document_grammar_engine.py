"""F03b: locked bytes, fixed isolation command and bounded JSON translation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from clawfedora import document_grammar_engine as engine
from clawfedora.document_grammar_review import _json, _sha, prepare, review


def test_locked_distribution_and_unsafe_member(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("LanguageTool-6.6/languagetool-commandline.jar", b"fixture")
    with pytest.raises(ValueError, match="empreinte"):
        engine.stage_archive(source, tmp_path / "refused.zip")
    monkeypatch.setattr(engine, "DIGEST", hashlib.sha256(source.read_bytes()).hexdigest())
    target = tmp_path / "checked.zip"
    assert engine.stage_archive(source, target) == source.stat().st_size
    assert target.read_bytes() == source.read_bytes()
    with ZipFile(source, "a") as archive:
        archive.writestr("LanguageTool-6.6/../outside", b"fixture")
    monkeypatch.setattr(engine, "DIGEST", hashlib.sha256(source.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="interdite"):
        engine.stage_archive(source, tmp_path / "unsafe.zip")


def test_normalized_matches_replay_and_omissions() -> None:
    content = "Les services répond correctement."
    plan = prepare(content, [])
    raw = json.dumps({"matches": [{
        "offset": 13, "length": 6, "rule": {"id": "AGREEMENT"},
        "replacements": [{"value": "répondent"}, {"value": "\n"}] + [
            {"value": str(i)} for i in range(6)
        ],
        "message": "opaque fixture",
    }]}).encode()
    matches, omitted = engine.normalize(raw)
    assert omitted == 3 and len(matches[0]["replacements"]) == 5
    assert "opaque fixture" not in str(matches)
    result = {
        "schema": 1, "plan_sha256": _sha(_json(plan)), "engine": "LanguageTool-6.6-fr",
        "segments": [{"id": "p1", "sha256": plan["segments"][0]["sha256"], "matches": matches}],
    }
    receipt = review(content, plan, result)
    assert receipt["suggestion_count"] == 1
    assert receipt["automatic_rewrite"] is False
    with pytest.raises(ValueError):
        engine.normalize(b'{"matches":[{"rule":{},"replacements":[false]}]}')
    with pytest.raises(ValueError):
        engine.normalize(b'{"matches":[],"matches":[]}')


def test_container_command_has_no_remote_or_automatic_rewrite(tmp_path: Path) -> None:
    args = engine.command("podman", "sha256:" + "a" * 64, "fixture", tmp_path, tmp_path)
    for flag in (
        "--remote=false", "--network=none", "--pull=never", "--http-proxy=false",
        "--read-only", "--cap-drop=ALL", "--userns=keep-id", "--log-driver=none",
        "--security-opt=no-new-privileges",
    ):
        assert flag in args
    assert "--json -l fr -c UTF-8" in args[-1]
    assert "--apply" not in args[-1]
    with pytest.raises(ValueError):
        engine.command("podman", "latest", "fixture", tmp_path, tmp_path)


def test_execution_requires_exact_operator_plan_before_podman(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(engine.os, "geteuid", lambda: 1000)
    tmp_path.chmod(0o700)
    content = "Les services répond correctement."
    for name, raw in (
        ("source.md", content.encode()),
        ("settings.json", b'{"protected_terms":[]}'),
        ("plan.json", _json(prepare(content, []))),
    ):
        target = tmp_path / name
        target.write_bytes(raw)
        target.chmod(0o600)
    monkeypatch.setattr(engine.shutil, "which", lambda _: pytest.fail("Podman not authorized"))
    with pytest.raises(ValueError, match="non approuvé"):
        engine.execute(tmp_path, tmp_path / "archive.zip", "sha256:" + "a" * 64,
                       approved_plan="b" * 64)


@pytest.mark.parametrize("synthetic_probe", [False, True])
def test_unqualified_distribution_refuses_arbitrary_prose_before_podman(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_probe: bool,
) -> None:
    monkeypatch.setattr(engine.os, "geteuid", lambda: 1000)
    tmp_path.chmod(0o700)
    content = "Un document de travail reste confidentiel."
    plan = _json(prepare(content, []))
    for name, raw in (
        ("source.md", content.encode()),
        ("settings.json", b'{"protected_terms":[]}'),
        ("plan.json", plan),
    ):
        target = tmp_path / name
        target.write_bytes(raw)
        target.chmod(0o600)
    monkeypatch.setattr(engine.shutil, "which", lambda _: pytest.fail("Podman not authorized"))
    with pytest.raises(ValueError, match=engine.DEPLOYMENT_STATUS):
        engine.execute(tmp_path, tmp_path / "archive.zip", "sha256:" + "a" * 64,
                       approved_plan=_sha(plan), synthetic_probe=synthetic_probe)
    assert not (tmp_path / "result.json").exists()


def test_operator_cli_refuses_before_execute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    import sys

    monkeypatch.setattr(engine, "execute", lambda *a, **k: pytest.fail("execution forbidden"))
    monkeypatch.setattr(sys, "argv", [
        "grammar", "--folder", str(tmp_path), "--archive", str(tmp_path / "archive.zip"),
        "--image", "sha256:" + "a" * 64, "--approve-plan", engine.SYNTHETIC_PLAN_SHA256,
    ])
    assert engine.main() == 2
    assert engine.DEPLOYMENT_STATUS in capsys.readouterr().out


def test_archived_observation_matches_locked_distribution() -> None:
    config = engine.REPO_ROOT / "config/editorial"
    lock = json.loads((config / "languagetool-lock.json").read_text(encoding="utf-8"))
    observed = json.loads(
        (config / "languagetool-observations-49165190150.json").read_text(encoding="utf-8")
    )
    assert lock["sha256"] == observed["archive_sha256"] == engine.DIGEST
    assert lock["deployment_status"] == observed["decision"] == engine.DEPLOYMENT_STATUS
    assert lock["synthetic_plan_sha256"] == engine.SYNTHETIC_PLAN_SHA256
    assert len(observed["advisory_matches"]) == observed["summary"]["coordinates_with_advisories"]
    assert len(observed["jars_without_coordinates"]) == (
        observed["summary"]["jars_without_coordinates"]
    )
    identifiers = {item for row in observed["advisory_matches"] for item in row["advisory_ids"]}
    assert len(identifiers) == observed["advisory_id_count"] == 47
