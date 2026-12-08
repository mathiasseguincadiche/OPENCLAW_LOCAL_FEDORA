"""The deployment gate must not mistake an npm 12.2.x bump for a tar fix.

Synthetic package-lock snapshots only. No registry access, vulnerability waivers or
production installs are performed by these tests.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
gate = runpy.run_path(str(ROOT / "scripts/validation/check_runtime_quarantine.py"))
unresolved = gate["unresolved_npm_bundle"]


def packages(tar_version: str = "7.5.22") -> dict[str, Any]:
    return {
        "node_modules/openclaw": {"dependencies": {"npm": "12.2.1"}},
        "node_modules/npm": {"version": "12.2.1"},
        "node_modules/npm/node_modules/tar": {
            "version": tar_version, "inBundle": True,
        },
    }


@pytest.mark.parametrize("version", [
    "7.5.22", "7.5.23", "7.5.24", "8.0.0", "8.0.3", "8.0.4",
    "8.0.5-alpha.1", "unknown",
])
def test_known_or_unreviewed_bundle_versions_remain_blocked(version: str) -> None:
    assert unresolved(packages(version))


def test_a_candidate_fixed_bundle_is_only_a_necessary_condition() -> None:
    # A tar version alone is not an approval: the exact release policy is required.
    assert unresolved(packages("8.0.5")) is False
    assert unresolved(packages("8.1.0")) is False
    # The versioned candidate lock carries a fixed bundle; release approval in
    # policy.json remains a separate, human decision.
    policy = runpy.run_path(str(ROOT / "scripts/validation/check_npm_tar8_policy.py"))
    assert unresolved(policy["checked"](ROOT)["packages"]) is False
    assert unresolved(packages("7.5.22"))


def test_missing_or_unbundled_tar_fails_closed() -> None:
    entries = packages()
    del entries["node_modules/npm/node_modules/tar"]
    assert unresolved(entries)

    entries = packages("8.1.0")
    entries["node_modules/npm/node_modules/tar"]["inBundle"] = False
    assert unresolved(entries)


def test_removing_npm_requires_a_real_upstream_dependency_change() -> None:
    entries = packages()
    del entries["node_modules/npm"]
    del entries["node_modules/npm/node_modules/tar"]
    assert unresolved(entries)  # OpenClaw still depends directly on npm.
    entries["node_modules/openclaw"]["dependencies"].pop("npm")
    assert unresolved(entries) is False
    entries["node_modules/npm/node_modules/tar"] = {"version": "7.5.22"}
    assert unresolved(entries)


def test_missing_or_malformed_openclaw_state_never_unblocks() -> None:
    assert unresolved({})
    entries = packages()
    del entries["node_modules/npm"]
    del entries["node_modules/npm/node_modules/tar"]
    del entries["node_modules/openclaw"]
    assert unresolved(entries)
