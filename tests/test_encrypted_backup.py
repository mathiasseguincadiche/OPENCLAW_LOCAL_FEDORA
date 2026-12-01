from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from clawfedora import encrypted_backup as encrypted
from clawfedora.lifecycle import create_backup

RECIPIENT = "age1" + "q" * 58
IDENTITY = "AGE-SECRET-KEY-1" + "Q" * 58


def _source(tmp_path: Path) -> Path:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    (runtime / "state/notes.txt").write_text("private")
    return create_backup(runtime)


def _identity(tmp_path: Path) -> Path:
    path = tmp_path / "identity.txt"
    path.write_text("# test identity\n" + IDENTITY + "\n")
    path.chmod(0o600)
    return path


def _fake_age(monkeypatch: pytest.MonkeyPatch, *, failure: bool = False) -> None:
    monkeypatch.setattr(encrypted.shutil, "which", lambda name: "/usr/bin/age")

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        data = kwargs["stdin"].read()
        if failure:
            kwargs["stdout"].write(b"partial")
            return subprocess.CompletedProcess(command, 1)
        if "--encrypt" in command:
            assert command == ["/usr/bin/age", "--encrypt", "--recipient", RECIPIENT]
            kwargs["stdout"].write(b"FAKE:" + data)
        else:
            assert "--identity" in command
            assert data.startswith(b"FAKE:")
            kwargs["stdout"].write(data[5:])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(encrypted.subprocess, "run", run)


def test_encrypted_copy_roundtrip_with_mock_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _source(tmp_path)
    original = archive.read_bytes()
    output = tmp_path / "copy.tar.gz.age"
    _fake_age(monkeypatch)
    assert encrypted.encrypt_copy(archive, output, RECIPIENT) == output
    assert output.stat().st_mode & 0o777 == 0o600
    assert archive.read_bytes() == original
    target = tmp_path / "restored"
    assert encrypted.restore_encrypted(output, _identity(tmp_path), target) == target
    assert (target / "state/notes.txt").read_text() == "private"
    assert not list(tmp_path.glob(".clawfedora-*"))


def test_refuses_overwrite_and_invalid_recipient(tmp_path: Path) -> None:
    archive = _source(tmp_path)
    output = tmp_path / "copy.tar.gz.age"
    with pytest.raises(ValueError, match="destinataire"):
        encrypted.encrypt_copy(archive, output, "invalid")
    output.write_bytes(b"keep")
    with pytest.raises(ValueError, match="présente"):
        encrypted.encrypt_copy(archive, output, RECIPIENT)
    assert output.read_bytes() == b"keep"


def test_failed_age_does_not_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _source(tmp_path)
    output = tmp_path / "copy.tar.gz.age"
    _fake_age(monkeypatch, failure=True)
    with pytest.raises(ValueError, match="refusé"):
        encrypted.encrypt_copy(archive, output, RECIPIENT)
    assert archive.is_file()
    assert not output.exists()
    assert not list(archive.parent.glob(".clawfedora-*"))
    assert not list(tmp_path.glob(".clawfedora-*"))
    target = tmp_path / "restored"
    with pytest.raises(ValueError, match="refusé"):
        encrypted.restore_encrypted(archive, _identity(tmp_path), target)
    assert not target.exists()


def test_refuses_public_identity_and_nonempty_destination(tmp_path: Path) -> None:
    archive = _source(tmp_path)
    identity = _identity(tmp_path)
    identity.chmod(0o644)
    target = tmp_path / "restored"
    with pytest.raises(ValueError, match="non privée"):
        encrypted.restore_encrypted(archive, identity, target)
    identity.chmod(0o600)
    target.mkdir()
    (target / "keep").write_text("keep")
    with pytest.raises(ValueError, match="vide"):
        encrypted.restore_encrypted(archive, identity, target)


def test_missing_age_is_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _source(tmp_path)
    monkeypatch.setattr(encrypted.shutil, "which", lambda name: None)
    output = tmp_path / "copy.tar.gz.age"
    assert encrypted.main(["encrypt", str(archive), str(output), "--recipient", RECIPIENT]) == 2
    assert not output.exists()


@pytest.mark.skipif(
    not shutil.which("age") or not shutil.which("age-keygen"),
    reason="optional native age CLI not installed",
)
def test_real_age_roundtrip_and_wrong_identity(tmp_path: Path) -> None:
    archive = _source(tmp_path)
    identity = tmp_path / "native-key.txt"
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
    identity.chmod(0o600)
    recipient = subprocess.check_output(
        ["age-keygen", "-y", str(identity)], text=True
    ).strip()
    output = tmp_path / "copy.tar.gz.age"
    encrypted.encrypt_copy(archive, output, recipient)
    assert output.read_bytes() != archive.read_bytes()
    target = tmp_path / "restored"
    encrypted.restore_encrypted(output, identity, target)
    assert (target / "state/notes.txt").read_text() == "private"
    wrong = tmp_path / "wrong-key.txt"
    subprocess.run(["age-keygen", "-o", str(wrong)], check=True, capture_output=True)
    wrong.chmod(0o600)
    refused = tmp_path / "refused"
    with pytest.raises(ValueError, match="refusé"):
        encrypted.restore_encrypted(output, wrong, refused)
    assert not refused.exists()
