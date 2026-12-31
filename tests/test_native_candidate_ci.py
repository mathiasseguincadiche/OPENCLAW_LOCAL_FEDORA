"""The native check must qualify the candidate of this run, not an old main artifact."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"


def _workflow(name: str) -> dict:
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_native_contracts_execute_in_rebuild_job_before_attestation() -> None:
    ci = _workflow("ci.yml")
    workflow = _workflow("npm-tar8-distribution-rebuild.yml")
    assert "native-openclaw" not in ci["jobs"]
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert "paths" not in workflow["on"]["push"]
    assert workflow["on"]["pull_request"]["branches"] == ["main"]
    rebuild = workflow["jobs"]["distribution-rebuild"]
    assert rebuild["outputs"]["native_sha"] == "${{ steps.native-contracts.outputs.sha }}"
    steps = rebuild["steps"]
    native = next(i for i, step in enumerate(steps) if step.get("id") == "native-contracts")
    stage = next(i for i, step in enumerate(steps) if step.get("name", "").startswith(
        "Verify and stage the exact candidate"
    ))
    export = next(i for i, step in enumerate(steps) if step.get("name", "").startswith(
        "Export candidate inputs"
    ))
    assert export < stage < native
    assert "prepare_npm_tar8_delivery.py verify" in steps[stage]["run"]
    assert "18_npm_closure.sh --verify-candidate" in steps[stage]["run"]
    assert "$RUNNER_TEMP/npm-tar8-delivery" in steps[stage]["run"]
    commands = steps[native]["run"]
    for script in ("check_minimatch_exposure.py", "check_openclaw_schema.py",
                   "check_agent_toolkit.py", "check_prompt_size.py", "check_termination_contract.py"):
        assert script in commands
    # CA-612-03: the dynamic part runs too, and its report is kept as evidence.
    assert '"check_minimatch_exposure.py --gateway --output $exposure"' in commands
    assert '"$6" "${@:7}"' in commands
    assert "sudo unshare --net" in commands
    assert "set -euo pipefail" in commands
    assert commands.index("done") < commands.index('>> "$GITHUB_OUTPUT"')
    assert all("gh run list" not in step.get("run", "") for step in steps)
    for i, step in enumerate(steps):
        if step.get("with", {}).get("path", "").endswith((
            "/npm-tar8-delivery/", "/npm-tar8-release/"
        )):
            assert i > native
            assert step["if"] == "github.ref == 'refs/heads/main' && success()"


def test_native_surfaces_run_on_the_rebuilt_candidate_and_block_the_job() -> None:
    """SURF-614: a green CI must cover the surfaces check, before anything is kept."""
    steps = _workflow("npm-tar8-distribution-rebuild.yml")["jobs"]["distribution-rebuild"]["steps"]
    surfaces = next(i for i, step in enumerate(steps) if step.get("id") == "native-surfaces")
    native = next(i for i, step in enumerate(steps) if step.get("id") == "native-contracts")
    assert native < surfaces
    assert "continue-on-error" not in steps[surfaces] and "if" not in steps[surfaces]
    command = steps[surfaces]["run"]
    assert "set -euo pipefail" in command and "|| true" not in command
    assert "check_native_surfaces.py" in command and "--playwright" in command
    assert "sudo unshare --net --" in command and "--pid" not in command
    assert 'root="$RUNNER_TEMP/native-candidate"' in command
    kept = [i for i, step in enumerate(steps) if step.get("with", {}).get("path", "").endswith((
        "/npm-tar8-delivery/", "/npm-tar8-release/"))]
    assert kept and all(i > surfaces for i in kept)


def test_required_native_check_fails_closed_for_wrong_or_missing_attestation() -> None:
    workflow = _workflow("npm-tar8-distribution-rebuild.yml")
    check = workflow["jobs"]["native-openclaw"]
    assert check["name"] == "native-openclaw"
    assert check["needs"] == "distribution-rebuild"
    assert check["if"] == "always()"
    step, = check["steps"]
    assert step["env"] == {
        "REBUILD_RESULT": "${{ needs.distribution-rebuild.result }}",
        "NATIVE_SHA": "${{ needs.distribution-rebuild.outputs.native_sha }}",
    }
    assert 'test "$REBUILD_RESULT" = success' in step["run"]
    assert 'test "$NATIVE_SHA" = "$GITHUB_SHA"' in step["run"]
    assert "continue-on-error" not in check and "continue-on-error" not in step
