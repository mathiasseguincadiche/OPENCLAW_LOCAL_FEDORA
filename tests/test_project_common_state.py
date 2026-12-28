"""Atomic state writes: isolate staging, preserve valid state on failure."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from clawfedora import project_common
from clawfedora.project_common import read_json, write_json


def test_stale_temporary_link_never_overwrites_its_target(tmp_path: Path) -> None:
    target = tmp_path / "unrelated.txt"
    target.write_text("unchanged", encoding="utf-8")
    state = tmp_path / "state.json"
    old_stage = state.with_suffix(".json.tmp")
    old_stage.symlink_to(target)
    write_json(state, {"revision": 1})
    assert read_json(state) == {"revision": 1}
    assert target.read_text(encoding="utf-8") == "unchanged"
    assert old_stage.is_symlink()
    assert state.stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob(".state-*.tmp"))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), object()])
def test_invalid_serialization_preserves_previous_state(tmp_path: Path, value: object) -> None:
    state = tmp_path / "state.json"
    write_json(state, {"revision": 1})
    before = state.read_bytes()
    with pytest.raises((ValueError, TypeError)):
        write_json(state, {"value": value})
    assert state.read_bytes() == before
    assert not list(tmp_path.glob(".state-*.tmp"))


def test_failed_promotion_preserves_previous_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state.json"
    write_json(state, {"revision": 1})

    def refuse(_self: Path, _target: Path) -> Path:
        raise OSError("promotion refusée")

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(OSError, match="promotion refusée"):
        write_json(state, {"revision": 2})
    assert read_json(state) == {"revision": 1}
    assert not list(tmp_path.glob(".state-*.tmp"))


def test_concurrent_writers_stage_separately(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state.json"
    original = Path.replace
    barrier = Barrier(2)

    def synchronized(self: Path, target: Path) -> Path:
        barrier.wait(timeout=10)
        return original(self, target)

    monkeypatch.setattr(Path, "replace", synchronized)
    payloads = [{"revision": i, "text": str(i) * 4096} for i in (1, 2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(write_json, state, payload) for payload in payloads]
        for future in futures:
            future.result(timeout=15)
    assert json.loads(state.read_bytes()) in payloads
    assert not list(tmp_path.glob(".state-*.tmp"))


def test_directory_fsync_uses_the_staged_files_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state.json"
    opened: list[Path] = []
    original = os.open

    def recording(path: os.PathLike[str], flags: int, *args: object) -> int:
        if flags & os.O_DIRECTORY:
            opened.append(Path(path))
        return original(path, flags, *args)

    monkeypatch.setattr(project_common.os, "open", recording)
    write_json(state, {"revision": 1})
    assert opened == [tmp_path]
    assert read_json(state) == {"revision": 1}


def test_directory_fsync_refuses_a_divergent_staged_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state.json"
    original = os.path.realpath

    def divergent(path: os.PathLike[str] | str) -> str:
        value = Path(path)
        if value.name.startswith(".state-"):
            return str(tmp_path / "elsewhere" / value.name)
        return original(path)

    monkeypatch.setattr(project_common.os.path, "realpath", divergent)
    with pytest.raises(ValueError, match="répertoire temporaire divergent"):
        write_json(state, {"revision": 1})
    assert not state.exists()
    assert not list(tmp_path.glob(".state-*.tmp"))
