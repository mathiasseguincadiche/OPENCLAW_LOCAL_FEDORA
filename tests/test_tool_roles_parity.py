"""The native toolkit offers each tool to exactly the roles the Python contract allows."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from clawfedora.agent_tools import TOOL_ROLES
from clawfedora.core_config import AGENT_IDS

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests/js/toolkit_roles.mjs"
PLUGIN = ROOT / "plugins/clawfedora-toolkit/index.mjs"


def _offered_by_the_plugin() -> dict[str, list[str]]:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CLAWFEDORA_REQUIRE_NODE") == "1":
            pytest.fail("Node est requis dans ce job pour comparer les rôles des outils")
        pytest.skip("Node absent : parité Python/JS des rôles non vérifiée")
    result = subprocess.run(
        [node, str(HARNESS), str(PLUGIN), json.dumps(list(AGENT_IDS))],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    offered: dict[str, list[str]] = json.loads(result.stdout)
    return offered


def test_each_tool_is_offered_to_the_roles_the_python_contract_allows() -> None:
    offered = _offered_by_the_plugin()
    assert set(offered) == set(TOOL_ROLES)
    for tool, roles in TOOL_ROLES.items():
        assert offered[tool] == sorted(roles), tool
