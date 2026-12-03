from __future__ import annotations

import base64
import hashlib
import io
import json
import runpy
import tarfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "scripts/validation/inspect_npm_archive.py"))


def integrity(raw: bytes) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii")


def archive(version: str, tar_version: str, case: str = "") -> bytes:
    root: dict[str, Any] = {
        "name": "npm", "version": version,
        "dependencies": {"tar": "^" + tar_version},
        "bundleDependencies": ["tar"],
    }
    entries = [
        ("package/package.json", root),
        ("package/node_modules/tar/package.json", {"name": "tar", "version": tar_version}),
    ]
    if case == "duplicate":
        entries.append(entries[-1])
    elif case == "missing":
        entries.pop()
    elif case == "traversal":
        entries.append(("package/../outside", {}))
    elif case == "nested":
        entries.append((
            "package/node_modules/pacote/node_modules/tar/package.json",
            {"name": "tar", "version": "7.5.22"},
        ))
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as packed:
        for name, value in entries:
            data = json.dumps(value).encode()
            member = tarfile.TarInfo(name)
            member.size = len(data)
            packed.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


@pytest.mark.parametrize(("version", "expected"), [
    ("7.5.22", "BLOCKED_TAR_VERSION"),
    ("8.0.5", "CANDIDATE_REQUIRES_AUDIT"),
])
def test_actual_manifest_version_not_declaration(version: str, expected: str) -> None:
    raw = archive("12.2.3", version)
    report = probe["inspect"](raw, "12.2.3", integrity(raw))
    assert report["assessment"] == expected
    assert report["tar_copies"][0]["version"] == version
    assert not report["archive_extracted"]
    assert not report["package_executed"]
    assert not report["deployment_approved"]


@pytest.mark.parametrize("case", ["duplicate", "missing", "traversal"])
def test_malformed_archive_refused(case: str) -> None:
    raw = archive("12.2.3", "8.0.5", case)
    with pytest.raises(ValueError):
        probe["inspect"](raw, "12.2.3", integrity(raw))


def test_nested_vulnerable_copy_blocks_candidate() -> None:
    raw = archive("12.2.3", "8.0.5", "nested")
    report = probe["inspect"](raw, "12.2.3", integrity(raw))
    assert report["assessment"] == "BLOCKED_TAR_VERSION"
    assert len(report["tar_copies"]) == 2


def test_wrong_hash_and_wrong_package_version_refused() -> None:
    raw = archive("12.2.3", "8.0.5")
    with pytest.raises(ValueError, match="intégrité"):
        probe["inspect"](raw, "12.2.3", integrity(b"other"))
    with pytest.raises(ValueError, match="identité"):
        probe["inspect"](raw, "12.2.1", integrity(raw))
