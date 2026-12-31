"""Policy provenance and refusal tests; no real release or registry access."""
from __future__ import annotations

import json
import runpy
import shutil
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
policy = runpy.run_path(str(ROOT / "scripts/validation/check_npm_tar8_policy.py"))
packer = runpy.run_path(str(ROOT / "scripts/validation/pack_npm_tar8_delivery.py"))


def test_exact_versioned_candidate() -> None:
    lock = policy["checked"]()
    payload = policy["request"](lock)
    assert payload["npm"] == ["12.2.3"]
    assert payload["tar"] == ["8.2.3"]
    # G-SEC-1: init-package-json and promzard leave the npm bundle; parse5 8.1.1 nests
    # entities 9.0.0, a version already locked elsewhere.
    assert "promzard" not in payload and "init-package-json" not in payload
    assert payload["parse5"] == ["8.1.1"]
    # G-SEC-2: linkedom shares htmlparser2 12.0.0, so only domutils 4.1.2 remains and
    # the nested htmlparser2 10 chain (domutils 3.2.2, GHSA-42h4/67qx) leaves the lock.
    assert payload["htmlparser2"] == ["12.0.0"]
    assert payload["domutils"] == ["4.1.2"]
    assert not any("linkedom/node_modules/" in path for path in lock["packages"])
    # 29 Dec 2026: npm bundles only fixed versions. OpenClaw keeps the minimatch it pins:
    # its systemd EnvironmentFile patterns match nothing with minimatch 11.
    npm = "node_modules/npm/node_modules/"
    assert {name: [entry["version"] for path, entry in lock["packages"].items()
                   if path.startswith(npm) and path.split("node_modules/")[-1] == name]
            for name in ("glob", "minimatch", "postcss-selector-parser")} == {
        "glob": ["15.0.17"], "minimatch": ["11.0.28"], "postcss-selector-parser": ["7.2.1"]}
    assert payload["ws"] == ["8.23.4"]
    assert payload["glob"] == ["15.0.17"] and payload["minimatch"] == ["10.2.6", "11.0.28"]
    openclaw = lock["packages"]["node_modules/openclaw"]["dependencies"]
    assert lock["packages"]["node_modules/minimatch"]["version"] == openclaw["minimatch"]
    assert len(payload) == 530
    assert sum(map(len, payload.values())) == 555
    assert len(lock["packages"]) == 577


@pytest.mark.parametrize("filename", ["package.json", "package-lock.json"])
def test_tampered_candidate_bytes_refused(tmp_path: Path, filename: str) -> None:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    path = tmp_path / "config/npm-tar8-candidate" / filename
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        policy["checked"](tmp_path)


@pytest.mark.parametrize("field", ["deployment_approved", "source", "audit", "release"])
def test_policy_does_not_authorize_unreviewed_state(tmp_path: Path, field: str) -> None:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    path = tmp_path / "config/npm-tar8-candidate/policy.json"
    data = json.loads(path.read_text())
    data[field] = "unreviewed"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="unapproved candidate policy"):
        policy["checked"](tmp_path)


def test_a_candidate_marked_as_published_is_refused(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    path = tmp_path / "config/npm-tar8-candidate/policy.json"
    data = json.loads(path.read_text())
    data["release"]["published"] = True
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="unapproved candidate policy"):
        policy["checked"](tmp_path)


def test_archive_refuses_extra_entries(tmp_path: Path) -> None:
    path = tmp_path / "candidate.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../foreign", "bad")
    with pytest.raises(ValueError, match="unexpected ZIP contents"):
        packer["verify_zip"](path)


def test_archive_refuses_tampered_inputs(tmp_path: Path) -> None:
    path = tmp_path / "candidate.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(packer["ALL"]):
            archive.writestr(name, b"tampered")
    with pytest.raises(ValueError, match="digest mismatch"):
        packer["verify_zip"](path)
