"""G02-1: the operator owns credentials, not the npm Gateway or its tools."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from clawfedora.agent_environment import AGENT_CWD, GATEWAY_ENV, SERVICE_ENV, SESSION_ENV
from clawfedora.core_config import openclaw_environment
from clawfedora.openclaw_config import build_openclaw_patch, prepare_migration_patch

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "src/clawfedora/agent_environment.py"
FORBIDDEN = (
    "GITHUB_TOKEN", "GH_TOKEN", "NOTION_API_TOKEN", "NOTION_WRITE_TOKEN", "PARALLEL_API_KEY",
    "OPENAI_API_KEY", "OPENROUTER_API_KEY", "CLAWFEDORA_CLOUD_GATEWAY_TOKEN",
    "UNREVIEWED_FUTURE_TOKEN", "NODE_OPTIONS", "NODE_PATH", "PYTHONPATH", "LD_PRELOAD",
    "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "AWS_SESSION_TOKEN", "OPENCLAW_CONFIG_PATH",
    "CI", "OPENCLAW_TELEMETRY_ENDPOINT",
)
MARKER = "fictitious-test-secret-no-real-credential"


def test_exact_allowlist_and_operator_keeps_credentials(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    for key in FORBIDDEN:
        monkeypatch.setenv(key, MARKER)
    for key in ("DO_NOT_TRACK", "OPENCLAW_NO_AUTO_UPDATE", "OPENCLAW_LOAD_SHELL_ENV"):
        monkeypatch.setenv(key, "yes-but-untrusted")
    monkeypatch.setenv("OPENCLAW_GATEWAY_TOKEN", "local-gateway-token")
    monkeypatch.setenv("OPENCLAW_STATE_DIR", "/another/instance")
    monkeypatch.setenv("OLLAMA_API_KEY", MARKER)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("OPENCLAW_LOCAL_FEDORA_MOUNT", str(tmp_path))
    before = dict(os.environ)
    env = openclaw_environment(tmp_path)
    expected = set(SESSION_ENV + GATEWAY_ENV + SERVICE_ENV) & set(before)
    expected.update({"PATH", "OPENCLAW_STATE_DIR", "OPENCLAW_LOCAL_FEDORA_ROOT",
                     "OLLAMA_API_KEY", "OPENCLAW_NO_AUTO_UPDATE", "DO_NOT_TRACK",
                     "OPENCLAW_LOAD_SHELL_ENV"})
    assert set(env) == expected
    assert not set(FORBIDDEN) & set(env) and MARKER not in env.values()
    assert env["OPENCLAW_STATE_DIR"] == str(tmp_path / "state/openclaw")
    assert env["OPENCLAW_LOCAL_FEDORA_ROOT"] == str(tmp_path)
    assert env["OPENCLAW_GATEWAY_TOKEN"] == "local-gateway-token"
    assert env["OLLAMA_API_KEY"] == "ollama-local"
    assert env["OPENCLAW_NO_AUTO_UPDATE"] == env["DO_NOT_TRACK"] == "1"
    assert env["OPENCLAW_LOAD_SHELL_ENV"] == "0"
    assert env["XDG_RUNTIME_DIR"] == before["XDG_RUNTIME_DIR"]
    assert dict(os.environ) == before  # operator can still perform approved writes


@pytest.mark.parametrize("kind", ["file", "link", "directory"])
def test_managed_dotenv_cannot_repopulate_the_process(
    tmp_path: Path, kind: str,
) -> None:
    path = tmp_path / "state/openclaw/.env"
    path.parent.mkdir(parents=True)
    if kind == "file":
        path.write_text("GITHUB_TOKEN=fictitious\n")
    elif kind == "link":
        path.symlink_to(tmp_path / "absent")
    else:
        path.mkdir()
    with pytest.raises(ValueError, match=".env non autorisé") as exc:
        openclaw_environment(tmp_path)
    assert str(path) in str(exc.value)
    assert "docs/INTEGRATION_GITHUB_NOTION.md" in str(exc.value)
    assert "fictitious" not in str(exc.value)
    assert path.is_symlink() or path.exists()  # never delete user content


def test_service_and_shell_launcher_really_exec_with_filtered_environment(tmp_path: Path) -> None:
    # The pinned OpenClaw loads .env from cwd: the launcher must not be in the checkout.
    (tmp_path / ".env").write_text("GITHUB_TOKEN=fictitious\n")
    env = {**os.environ, "GITHUB_TOKEN": MARKER, "NOTION_WRITE_TOKEN": MARKER,
           "UNREVIEWED_FUTURE_TOKEN": MARKER, "OPENCLAW_GATEWAY_TOKEN": "local-token"}
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(LAUNCHER), str(tmp_path),
         sys.executable, "-I", "-S", "-c",
         "import os,json; print(json.dumps([os.getcwd(),dict(os.environ)]))"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30, check=True,
    )
    cwd, received = json.loads(result.stdout)
    assert cwd == AGENT_CWD
    assert MARKER not in received.values()
    assert received["OPENCLAW_GATEWAY_TOKEN"] == "local-token"
    assert received["OPENCLAW_LOCAL_FEDORA_ROOT"] == str(tmp_path)
    assert received["DO_NOT_TRACK"] == "1"


def test_relative_runtime_is_anchored_before_the_neutral_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    env = openclaw_environment(Path("runtime"))
    assert env["OPENCLAW_STATE_DIR"] == str(tmp_path / "runtime/state/openclaw")


def test_launcher_refuses_state_dotenv_before_any_exec(tmp_path: Path) -> None:
    path = tmp_path / "state/openclaw/.env"
    path.parent.mkdir(parents=True)
    path.write_text("GITHUB_TOKEN=" + MARKER)
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(LAUNCHER), str(tmp_path),
         sys.executable, "-c", "print('must-not-launch')"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 78 and not result.stdout
    assert ".env non autorisé" in result.stderr and MARKER not in result.stderr
    assert path.read_text() == "GITHUB_TOKEN=" + MARKER


def test_service_is_protected_before_its_first_start() -> None:
    daily = (ROOT / "scripts/linux/11_daily_profile.sh").read_text()
    install = (ROOT / "scripts/linux/06_install.sh").read_text()
    assert ('ExecStart=/usr/bin/python3 -I -S "$REPO_ROOT/src/clawfedora/agent_environment.py" '
            '"$RUNTIME_ROOT" /usr/bin/node') in daily
    assert install.index('configure-gateway --apply') < install.index(
        'enable --now openclaw-gateway.service')


def test_toolkit_executes_with_a_narrower_allowlist_even_if_gateway_is_dirty(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CLAWFEDORA_REQUIRE_NODE") == "1":
            pytest.fail("Node est requis pour vérifier la frontière du toolkit")
        pytest.skip("Node absent")
    interpreter = tmp_path / "runtime/venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.write_text("#!/usr/bin/env python3\nimport os,json,sys\n"
                           "sys.stdin.read()\nprint(json.dumps(dict(os.environ)))\n")
    interpreter.chmod(0o700)
    # Populate every forbidden name inside Node, rather than letting NODE_OPTIONS
    # affect the test harness itself. Return only fictitious credentials, if broken.
    values = {key: MARKER for key in (*FORBIDDEN, *GATEWAY_ENV, *SERVICE_ENV, "OLLAMA_API_KEY")}
    values.update({key: "safe-" + key for key in SESSION_ENV})
    values.update(PATH=os.environ.get("PATH", os.defpath), HOME=str(tmp_path),
                  LC_ALL="C.UTF-8", XDG_RUNTIME_DIR="/run/user/1000")
    result = subprocess.run(
        [node, str(ROOT / "tests/js/toolkit_environment.mjs"),
         str(ROOT / "plugins/clawfedora-toolkit/index.mjs"), str(tmp_path), json.dumps(values)],
        capture_output=True, text=True, timeout=30, check=True,
    )
    received = json.loads(result.stdout)
    assert not (set(values) - set(SESSION_ENV)) & set(received)
    assert MARKER not in received.values()
    assert received["XDG_RUNTIME_DIR"] == values["XDG_RUNTIME_DIR"]
    assert received["OPENCLAW_LOCAL_FEDORA_ROOT"] == str(tmp_path)
    assert set(received) == set(SESSION_ENV) | {"OPENCLAW_LOCAL_FEDORA_ROOT"}


def test_migration_explicitly_disables_all_three_paths(tmp_path: Path) -> None:
    migration = prepare_migration_patch(build_openclaw_patch(ROOT, tmp_path))
    assert migration["update"]["checkOnStart"] is False
    assert migration["update"]["auto"]["enabled"] is False
    assert migration["gateway"]["port"] == 18789
    assert migration["telemetry"]["enabled"] is False
    assert migration["env"]["shellEnv"]["enabled"] is False
