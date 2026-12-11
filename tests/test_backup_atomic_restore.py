from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path

import pytest

from clawfedora.lifecycle import create_backup, restore_backup


def _archive(path: Path, *, duplicate: bool = False) -> None:
    manifest = json.dumps({
        "schema_version": "1.0.0",
        "files": {"state/notes.txt": "0" * 64},
    }).encode()
    with tarfile.open(path, "w:gz") as tar:
        for name, data in [
            ("BACKUP_MANIFEST.json", manifest),
            ("state/notes.txt", b"unverified"),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if duplicate:
            info = tarfile.TarInfo("state/notes.txt")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))


@pytest.mark.parametrize("existing", [False, True])
def test_bad_digest_never_publishes_restore(tmp_path: Path, existing: bool) -> None:
    archive = tmp_path / "bad.tar.gz"
    _archive(archive)
    target = tmp_path / "restored"
    if existing:
        target.mkdir()
    with pytest.raises(ValueError, match="intégrité"):
        restore_backup(archive, target)
    assert target.exists() is existing
    assert not list(target.iterdir()) if existing else not target.exists()
    assert not list(tmp_path.glob(".clawfedora-restore-*"))


def test_duplicate_member_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "duplicate.tar.gz"
    _archive(archive, duplicate=True)
    target = tmp_path / "restored"
    with pytest.raises(ValueError, match="dupliqué"):
        restore_backup(archive, target)
    assert not target.exists()


def test_restore_refuses_symlink_destination(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    (runtime / "state/notes.txt").write_text("private")
    archive = create_backup(runtime)
    original = tmp_path / "original"
    original.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(original, target_is_directory=True)
    with pytest.raises(ValueError, match="destination liée"):
        restore_backup(archive, alias)
    assert not list(original.iterdir())


def test_restore_preserves_owner_execute_and_removes_public_permissions(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    script = runtime / "state/run.sh"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    target = tmp_path / "restored"
    target.mkdir()
    restore_backup(create_backup(runtime), target)
    assert (target / "state/run.sh").stat().st_mode & 0o777 == 0o700
    assert (target / "state").stat().st_mode & 0o777 == 0o700


def test_failed_backup_removes_partial(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    (runtime / "state/linked").symlink_to(tmp_path / "absent")
    output = tmp_path / "backups"
    with pytest.raises(ValueError, match="symlink"):
        create_backup(runtime, output)
    assert not list(output.iterdir())


@pytest.mark.parametrize("relative", [
    "state", "projects", "proofs", "workspaces", "runtime", "runtime/generated",
    ".openclaw-fedora-runtime",
])
@pytest.mark.parametrize("dangling", [False, True])
def test_e12_backup_refuses_linked_source_roots(
    tmp_path: Path, relative: str, dangling: bool,
) -> None:
    runtime = tmp_path / "runtime-root"
    runtime.mkdir()
    external = tmp_path / "external"
    if not dangling:
        external.mkdir()
        (external / "private.txt").write_text("outside runtime")
    source = runtime / relative
    source.parent.mkdir(parents=True, exist_ok=True)
    source.symlink_to(external, target_is_directory=True)
    output = tmp_path / "backups"
    output.mkdir()
    with pytest.raises(ValueError, match="symlink|marqueur runtime lié"):
        create_backup(runtime, output)
    assert not list(output.iterdir())
    if not dangling:
        assert (external / "private.txt").read_text() == "outside runtime"
