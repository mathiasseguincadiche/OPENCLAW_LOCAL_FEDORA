"""Read-only Fedora actions (#235 lot 3): allowlist, typed args, single-use approval."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from clawfedora import cli
from clawfedora import fedora_readonly as fr

ROOT = Path(__file__).resolve().parents[1]


def test_plan_shows_fixed_argv_and_never_runs(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    value = fr.plan(tmp_path, "journal", {"unit": "openclaw-gateway.service", "lines": 50})
    assert value["argv"][-4:] == ["-u", "openclaw-gateway.service", "-n", "50"]
    assert value["mutates_host"] is False and not calls
    # A new identical plan is a new approval, distinct from the first.
    assert fr.plan(tmp_path, "journal", {"unit": "openclaw-gateway.service", "lines": 50})[
        "plan_sha256"] != value["plan_sha256"]


@pytest.mark.parametrize(("action", "args"), [
    ("shell", {}),
    ("journal", {"unit": "sshd.service", "lines": 10}),
    ("journal", {"unit": "openclaw-gateway.service; rm -rf ~", "lines": 10}),
    ("journal", {"unit": "openclaw-gateway.service", "lines": 500}),
    ("journal", {"unit": "openclaw-gateway.service", "lines": True}),
    ("network", {"argv": ["sh"]}),
])
def test_unlisted_or_untyped_requests_are_refused(tmp_path: Path, action: str, args: dict) -> None:
    with pytest.raises(ValueError):
        fr.plan(tmp_path, action, args)


def test_run_is_single_use_and_redacted(tmp_path: Path) -> None:
    digest = fr.plan(tmp_path, "network")["plan_sha256"]
    seen: list[list[str]] = []

    def runner(argv: list[str]) -> str:
        seen.append(argv)
        return ("eth0:ethernet:connected:lab 192.168.150.12 opsdesk.lan "
                "token=abc123 mail moi@exemple.fr /home/mathi/x\n")

    receipt = fr.run(tmp_path, digest, runner=runner)
    assert seen == [fr.ACTIONS["network"]["argv"]]
    out = receipt["output"]
    for leaked in ("192.168.150.12", "opsdesk.lan", "abc123", "moi@exemple.fr", "mathi"):
        assert leaked not in out
    assert receipt["state"] == "DONE" and receipt["mutates_host"] is False
    with pytest.raises(ValueError, match="une fois"):
        fr.run(tmp_path, digest, runner=runner)
    assert len(seen) == 1


def test_tampered_or_unknown_plan_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inconnu"):
        fr.run(tmp_path, "a" * 64)
    digest = fr.plan(tmp_path, "user-services")["plan_sha256"]
    path = tmp_path / "state/fedora-actions" / f"{digest}.plan.json"
    data = json.loads(path.read_text())
    data["argv"] = ["systemctl", "--user", "stop", "openclaw-gateway.service"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="modifié"):
        fr.run(tmp_path, digest, runner=pytest.fail)


def test_failure_consumes_the_approval(tmp_path: Path) -> None:
    digest = fr.plan(tmp_path, "user-services")["plan_sha256"]

    def broken(_argv: list[str]) -> str:
        raise ValueError("systemctl a échoué (code 1)")

    assert fr.run(tmp_path, digest, runner=broken)["state"] == "FAILED"
    with pytest.raises(ValueError, match="une fois"):
        fr.run(tmp_path, digest, runner=broken)


def test_resources_read_proc_without_subprocess(tmp_path: Path) -> None:
    digest = fr.plan(tmp_path, "resources")["plan_sha256"]
    receipt = fr.run(tmp_path, digest, runner=pytest.fail)
    assert receipt["state"] == "DONE" and "MemTotal" in receipt["output"]["memory"]


def test_agents_still_cannot_exec() -> None:
    policy = yaml.safe_load((ROOT / "config/core/tool_policy.yaml").read_text())
    assert len(policy["agents"]) == 7
    for rules in policy["agents"].values():
        assert "exec" in rules["deny"] and "exec" not in rules.get("also_allow", [])
    text = (ROOT / "src/clawfedora/fedora_readonly.py").read_text()
    assert "shell=True" not in text and "sudo" not in text.split('"""', 2)[2]


def test_cli_plan_then_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = ["--root", str(ROOT), "fedora-read"]
    assert cli.main([*base, "plan", "--action", "resources", "--runtime-root", str(tmp_path)]) == 0
    digest = json.loads(capsys.readouterr().out)["plan_sha256"]
    assert cli.main([*base, "run", "--plan-sha256", digest, "--runtime-root", str(tmp_path)]) == 0
    capsys.readouterr()
    assert cli.main([*base, "run", "--plan-sha256", digest, "--runtime-root", str(tmp_path)]) == 2
    assert "REFUSED" in capsys.readouterr().out
    assert cli.main([*base, "plan", "--action", "network", "--unit", "x.service",
                     "--runtime-root", str(tmp_path)]) == 2
