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
probe = runpy.run_path(str(ROOT / "scripts/validation/inspect_openclaw_archive.py"))


def package_archive(
    path: Path,
    extra: list[tuple[str, bytes]],
    name: str = "openclaw",
) -> str:
    root: dict[str, Any] = {
        "name": name, "version": "2026.12.1", "dependencies": {"npm": "12.2.1"},
    }
    entries = [("package/package.json", json.dumps(root).encode()), *extra]
    with tarfile.open(path, "w:gz") as packed:
        for entry, content in entries:
            member = tarfile.TarInfo(entry)
            member.size = len(content)
            packed.addfile(member, io.BytesIO(content))
    return "sha512-" + base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()


def test_reference_inventory(tmp_path: Path) -> None:
    path = tmp_path / "package.tgz"
    integrity = package_archive(path, [
        ("package/dist/main.js", b'const p = "npm/package.json"; const cli = "npx-cli.js";'),
        ("package/native.node", b"npm"),
        ("package/node_modules/tar/package.json", b'{"name":"tar","version":"7.5.22"}'),
    ])
    report = probe["inspect"](path, "openclaw", "2026.12.1", integrity)
    files = {item["path"]: item["matches"] for item in report["reference_files"]}
    assert files["package/dist/main.js"]["npm_package_path"] == 1
    assert files["package/dist/main.js"]["npm_cli_path"] == 1
    assert report["unscanned_members"] == ["package/native.node"]
    assert report["declared_dependencies"]["dependencies"] == {"npm": "12.2.1"}
    assert report["bundled_npm_tar_manifests"][0]["version"] == "7.5.22"
    assert report["assessment"] == "INVENTORY_ONLY_REQUIRES_REVIEW"
    assert not report["archive_extracted"]
    assert not report["package_executed"]
    assert not report["deployment_approved"]
    assert not (tmp_path / "package").exists()


@pytest.mark.parametrize("entry", ["package/../outside", "package/package.json", "/outside"])
def test_invalid_entry_refused(tmp_path: Path, entry: str) -> None:
    path = tmp_path / "package.tgz"
    integrity = package_archive(path, [(entry, b"{}")])
    with pytest.raises(ValueError):
        probe["inspect"](path, "openclaw", "2026.12.1", integrity)


def test_wrong_hash_and_identity_refused(tmp_path: Path) -> None:
    path = tmp_path / "package.tgz"
    integrity = package_archive(path, [])
    wrong = "sha512-" + base64.b64encode(b"\x00" * 64).decode()
    with pytest.raises(ValueError, match="integrity"):
        probe["inspect"](path, "openclaw", "2026.12.1", wrong)
    with pytest.raises(ValueError, match="identity"):
        probe["inspect"](path, "@openclaw/parallel-plugin", "2026.12.1", integrity)


def test_linked_manifest_refused(tmp_path: Path) -> None:
    path = tmp_path / "package.tgz"
    with tarfile.open(path, "w:gz") as packed:
        member = tarfile.TarInfo("package/package.json")
        member.type = tarfile.SYMTYPE
        member.linkname = "/etc/passwd"
        packed.addfile(member)
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()
    with pytest.raises(ValueError, match="nonregular"):
        probe["inspect"](path, "openclaw", "2026.12.1", integrity)


def test_decompression_budget() -> None:
    reader_type = probe["BoundedReader"]
    reader_type.read.__globals__["MAX_EXPANDED"] = 4
    try:
        reader = reader_type(io.BytesIO(b"12345"))
        with pytest.raises(ValueError, match="expanded budget"):
            reader.read(5)
    finally:
        reader_type.read.__globals__["MAX_EXPANDED"] = 1024 * 1024 * 1024
