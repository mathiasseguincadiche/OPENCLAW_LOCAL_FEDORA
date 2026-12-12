"""Offline catalogue intake is byte-bound and never activates a library."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from clawfedora.drawio_catalog_cache import _read, prepare, store

PATH = "libs/example.xml"
CONTENT = b"<mxlibrary>[]</mxlibrary>"
COMMIT = "a" * 40


def _fixture(source: Path) -> tuple[bytes, dict[str, Any]]:
    library = source / PATH
    library.parent.mkdir(parents=True)
    library.write_bytes(CONTENT)
    blob = hashlib.sha1(f"blob {len(CONTENT)}\0".encode() + CONTENT,
                        usedforsecurity=False).hexdigest()
    inventory = json.dumps({
        "assessment": "UPSTREAM_TREE_INVENTORY_ONLY",
        "sources": [{"repository": "jgraph/drawio-libs", "commit": COMMIT}],
        "complementary_libraries": [
            {"path": PATH, "bytes": len(CONTENT), "git_blob_sha1": blob},
        ],
    }).encode()
    return inventory, {
        "schema": 1, "inventory_sha256": hashlib.sha256(inventory).hexdigest(),
        "commit": COMMIT, "libraries": [{
            "path": PATH, "sha256": hashlib.sha256(CONTENT).hexdigest(),
            "license": "MIT", "rights_reference": "Référence fictive",
            "notice": "Notice fictive", "scope": "local_consultation",
        }],
    }


def test_offline_intake_keeps_bytes_and_never_activates(tmp_path: Path) -> None:
    source = tmp_path / "source"
    inventory, selection = _fixture(source)
    receipt, contents = prepare(inventory, json.dumps(selection).encode(), source)
    assert receipt["activation"] == "NOT_AUTHORIZED"
    assert receipt["native_rendering"] == "NOT_TESTED"
    assert receipt["total_bytes"] == len(CONTENT)
    cache = tmp_path / "cache"
    target = store(cache, receipt, contents)
    assert (target / PATH).read_bytes() == CONTENT
    assert (target / PATH).stat().st_mode & 0o777 == 0o400
    assert json.loads((target / "receipt.json").read_text()) == receipt
    with pytest.raises(FileExistsError):
        store(cache, receipt, contents)


@pytest.mark.parametrize("field,value", [
    ("path", "libs/../example.xml"), ("path", "libs/unknown.xml"),
    ("license", "pending"), ("notice", ""), ("scope", "public"),
    ("sha256", "b" * 64),
])
def test_bad_selection_is_refused(tmp_path: Path, field: str, value: str) -> None:
    inventory, selection = _fixture(tmp_path)
    selection["libraries"][0][field] = value
    with pytest.raises(ValueError):
        prepare(inventory, json.dumps(selection).encode(), tmp_path)


def test_tampering_and_symlink_are_refused(tmp_path: Path) -> None:
    source = tmp_path / "source"
    inventory, selection = _fixture(source)
    encoded = json.dumps(selection).encode()
    library = source / PATH
    library.write_bytes(b"x" * len(CONTENT))
    with pytest.raises(ValueError, match="empreinte"):
        prepare(inventory, encoded, source)
    library.unlink()
    outside = tmp_path / "outside.xml"
    outside.write_bytes(CONTENT)
    library.symlink_to(outside)
    with pytest.raises(ValueError, match="lié"):
        prepare(inventory, encoded, source)


def test_selection_cannot_replay_against_other_inventory(tmp_path: Path) -> None:
    inventory, selection = _fixture(tmp_path)
    with pytest.raises(ValueError, match="non liée"):
        prepare(inventory + b"\n", json.dumps(selection).encode(), tmp_path)


@pytest.mark.parametrize("replacement", ["fifo", "regular", "symlink"])
def test_read_refuses_replacement_between_stat_and_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str,
) -> None:
    target = tmp_path / "source.xml"
    target.write_bytes(CONTENT)
    outside = tmp_path / "outside.xml"
    outside.write_bytes(CONTENT)
    original_open = os.open

    def replace_before_open(path: Path, flags: int) -> int:
        assert flags & os.O_NOFOLLOW and flags & os.O_NONBLOCK
        target.rename(tmp_path / "original.xml")
        if replacement == "fifo":
            os.mkfifo(target)
        elif replacement == "regular":
            target.write_bytes(CONTENT)
        else:
            target.symlink_to(outside)
        return original_open(path, flags)

    monkeypatch.setattr(os, "open", replace_before_open)
    with pytest.raises((ValueError, OSError)):
        _read(target, len(CONTENT))


def test_read_rejects_mutation_during_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "source.xml"
    target.write_bytes(CONTENT)
    original_fstat = os.fstat
    calls = 0

    def mutate_after_read(fd: int) -> os.stat_result:
        nonlocal calls
        calls += 1
        if calls == 2:
            target.write_bytes(CONTENT + b"changed")
        return original_fstat(fd)

    monkeypatch.setattr(os, "fstat", mutate_after_read)
    with pytest.raises(ValueError, match="modifié"):
        _read(target, 1000)
