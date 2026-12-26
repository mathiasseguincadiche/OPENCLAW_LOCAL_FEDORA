"""One command moves every OpenClaw version and digest, and never approves anything."""
from __future__ import annotations

import json
import runpy
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validation/update_openclaw.py"
CURRENT = runpy.run_path(str(SCRIPT))["closure"]["PINS"]["openclaw"]
NEW = "2099.12.31"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node absent")


def _root(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    return tmp_path


def _resolved() -> dict[str, Any]:
    lock = json.loads((ROOT / "config/npm-runtime/package-lock.json").read_text())
    text = json.dumps(lock).replace(CURRENT, NEW)
    return json.loads(text)


def _updater(**replaced: Any) -> dict[str, Any]:
    module = runpy.run_path(str(SCRIPT))
    module["update"].__globals__.update(replaced)
    return module


def test_the_versioned_candidate_is_exactly_what_the_updater_writes() -> None:
    module = runpy.run_path(str(SCRIPT))
    base = json.loads((ROOT / "config/npm-runtime/package-lock.json").read_text())
    path = ROOT / "config/npm-tar8-candidate/package-lock.json"
    current = json.loads(path.read_text())
    built = module["candidate_lock"](base, current, current["packages"][""]["dependencies"])
    assert module["dump"](built) == path.read_text()


def test_update_moves_every_version_and_withdraws_the_approval(tmp_path: Path) -> None:
    root = _root(tmp_path)
    record = root / "config/npm-tar8-candidate/policy.json"
    data = json.loads(record.read_text())
    data["deployment_approved"] = True
    record.write_text(json.dumps(data))
    reviewed = json.loads((root / "config/npm-tar8-candidate/parallel-manifest.json").read_text())
    module = _updater(
        resolve=lambda manifest, lock: _resolved(), plugin_manifest=lambda entry: reviewed)
    report = module["update"](root, NEW)
    assert report["to"] == NEW and report["deployment_approved"] is False
    assert json.loads(record.read_text())["deployment_approved"] is False
    for name in ("runtime_versions.yaml", "core/openclaw_policy.yaml", "npm-runtime/package.json",
                 "install_artifact_integrity.json", "npm-tar8-candidate/package.json",
                 "npm-tar8-candidate/policy.json"):
        text = (root / "config" / name).read_text()
        assert NEW in text and CURRENT not in text, name
    # The result satisfies the unchanged policy gate, which recomputes the digests, once
    # the scripts read the new version from the same repository.
    assert module["closure"]["openclaw_version"](root) == NEW
    policy = runpy.run_path(str(ROOT / "scripts/validation/check_npm_tar8_policy.py"))
    pins = policy["checked"].__globals__["closure"]["PINS"]
    pins.update(dict.fromkeys(pins, NEW))
    policy["checked"](root)
    # The security overrides survive an update.
    before = json.loads((ROOT / "config/npm-runtime/package.json").read_text())["overrides"]
    after = json.loads((root / "config/npm-runtime/package.json").read_text())["overrides"]
    assert after == before


@pytest.mark.parametrize("failure", ["resolution", "plugin"])
def test_a_failed_update_leaves_the_repository_untouched(tmp_path: Path, failure: str) -> None:
    root = _root(tmp_path)
    before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}

    def refuse(*_args: Any) -> Any:
        raise ValueError("refus")

    wrong = json.loads((ROOT / "config/npm-runtime/package-lock.json").read_text())
    module = _updater(
        resolve=lambda manifest, lock: wrong if failure == "resolution" else _resolved(),
        plugin_manifest=refuse)
    with pytest.raises(ValueError):
        module["update"](root, NEW)
    assert before == {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_only_the_registry_and_exact_versions_are_accepted() -> None:
    module = runpy.run_path(str(SCRIPT))
    with pytest.raises(ValueError, match="registre"):
        module["fetch"]("https://exemple.invalid/openclaw.tgz")
    with pytest.raises(ValueError, match="occurrences"):
        module["replace_version"]("version: 2026.12.70", "2026.12.7", NEW, 1)
    for version in ("latest", "2026.12", "2026.12.21-beta.1", "2026.12.21 "):
        result = subprocess.run(["python3", "-I", str(SCRIPT), version],
                                capture_output=True, text=True)
        assert result.returncode == 2 and "exacte" in result.stderr


def test_no_script_repeats_the_version_or_the_candidate_digests() -> None:
    record = json.loads((ROOT / "config/npm-tar8-candidate/policy.json").read_text())["candidate"]
    for folder in ("scripts", ".github"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".sh", ".yml", ".mjs"}:
                text = path.read_text(encoding="utf-8")
                assert record["lock_sha256"] not in text, path
                assert record["manifest_sha256"] not in text, path
                assert CURRENT not in text, path
