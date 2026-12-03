from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/stage_npm_tar8_source.py")
)


def test_manifest_migration_preserves_other_bytes_and_fields() -> None:
    raw = b'{ "name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"} }\n'
    result = probe["migrate_manifest"](raw, ("npm", "12.2.3", "^7.5.22"))
    assert result == raw.replace(b"^7.5.22", b"8.1.1")
    assert json.loads(result)["dependencies"] == {"tar": "8.1.1"}


@pytest.mark.parametrize("data", [
    {"name": "other", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"}},
    {"name": "npm", "version": "12.2.4", "dependencies": {"tar": "^7.5.22"}},
    {"name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.23"}},
    {
        "name": "npm", "version": "12.2.3", "dependencies": {"tar": "^7.5.22"},
        "devDependencies": {"tar": "^7.5.22"},
    },
])
def test_manifest_migration_rejects_unexpected_or_ambiguous_source(data: dict) -> None:
    with pytest.raises(ValueError):
        probe["migrate_manifest"](json.dumps(data).encode(), ("npm", "12.2.3", "^7.5.22"))


def test_source_lock_refuses_unknown_blob() -> None:
    with pytest.raises(ValueError, match="source lock blob"):
        probe["verify_lock"](b'{"lockfileVersion":3}')
