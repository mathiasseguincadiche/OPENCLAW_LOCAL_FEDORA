from __future__ import annotations

import base64
import hashlib
import io
import runpy
import tarfile
from pathlib import Path

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/prepare_npm_tar8_prototype.py")
)


def fixture(path: Path, extra: str | None = None, link: bool = False) -> str:
    with tarfile.open(path, "w:gz") as archive:
        content = b'{"name":"tar","version":"8.1.12"}'
        entry = tarfile.TarInfo("package/package.json")
        entry.size = len(content)
        archive.addfile(entry, io.BytesIO(content))
        if extra:
            entry = tarfile.TarInfo(extra)
            if link:
                entry.type = tarfile.SYMTYPE
                entry.linkname = "/etc/passwd"
            archive.addfile(entry, io.BytesIO(b""))
    return "sha512-" + base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()


def test_verified_archive_can_be_prepared(tmp_path: Path) -> None:
    archive = tmp_path / "package.tgz"
    integrity = fixture(archive)
    target = tmp_path / "tree"
    probe["unpack"](archive, target, integrity, "tar", "8.1.12")
    assert (target / "package.json").is_file()


@pytest.mark.parametrize("entry", ["package/../outside", "/outside", "package/package.json"])
def test_unsafe_archive_is_refused(tmp_path: Path, entry: str) -> None:
    archive = tmp_path / "package.tgz"
    integrity = fixture(archive, entry)
    with pytest.raises(ValueError, match="unsafe"):
        probe["unpack"](archive, tmp_path / "tree", integrity, "tar", "8.1.12")
    assert not (tmp_path / "outside").exists()


def test_link_and_wrong_integrity_are_refused(tmp_path: Path) -> None:
    archive = tmp_path / "package.tgz"
    integrity = fixture(archive, "package/link", link=True)
    with pytest.raises(ValueError, match="unsafe"):
        probe["unpack"](archive, tmp_path / "tree", integrity, "tar", "8.1.12")
    wrong = "sha512-" + base64.b64encode(bytes(64)).decode()
    with pytest.raises(ValueError, match="integrity"):
        probe["unpack"](archive, tmp_path / "other", wrong, "tar", "8.1.12")
    assert not (tmp_path / "other").exists()


def test_independent_extraction_fixture_contract(tmp_path: Path) -> None:
    target = tmp_path / "independent.tgz"
    probe["extraction_fixture"](target)
    with tarfile.open(target, "r:gz") as archive:
        assert archive.getnames() == [
            "package/package.json",
            "package/cli.js",
            "package/.gitignore",
            "package/forbidden-link",
        ]
        entry = archive.getmember("package/cli.js")
        assert entry.mode == 0o600
        assert entry.uid == 12345
        assert archive.getmember("package/forbidden-link").issym()
        assert archive.getmember("package/forbidden-link").linkname == "cli.js"
    with pytest.raises(FileExistsError):
        probe["extraction_fixture"](target)
