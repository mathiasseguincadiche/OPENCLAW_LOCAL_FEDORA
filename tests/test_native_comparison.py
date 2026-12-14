"""The comparison plan is reproducible and never certifies a model."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from clawfedora.agent_eval import load_suite, suite_digest
from clawfedora.core_config import AGENT_IDS, root_contract
from clawfedora.native_comparison import build_plan, main

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40


def test_public_comparison_covers_each_paired_trial_once() -> None:
    plan = build_plan(ROOT, REVISION)
    assert plan == build_plan(ROOT, REVISION)
    assert plan["status"] == "PLAN_ONLY_NO_MODEL_CALLS"
    assert plan["plan_sha256"] == suite_digest({
        key: value for key, value in plan.items() if key != "plan_sha256"
    })
    assert plan["revision_declared"] == REVISION
    assert plan["native_qualification"] is False
    assert plan["promotion_authorized"] is False
    assert plan["private_unseen_cases_required"] == 7
    assert plan["private_unseen_min_trials"] == 42
    rows = plan["trials"]
    assert len(rows) == len({row["id"] for row in rows}) == 84
    expected = {
        (role, suite, arm, repeat)
        for role in AGENT_IDS
        for suite in ("reasoning", "confirmation")
        for arm in ("primary", "alternative")
        for repeat in range(1, 4)
    }
    assert {(r["role"], r["suite"], r["arm"], r["repeat"]) for r in rows} == expected
    assert Counter(row["role"] for row in rows) == dict.fromkeys(AGENT_IDS, 12)
    assert all(row["status"] == "NOT_RUN" for row in rows)
    models = root_contract(ROOT, "model_catalog.yaml")["models"]
    by_tag = {spec["runtime_id"]: spec for spec in models.values()}
    for row in rows:
        spec = by_tag[row["model"]]
        assert row["digest"] == spec["reference_digest"]
        assert row["thinking"] == spec.get("thinking_default", "off")
    for start in range(0, len(rows), 2):
        a, b = rows[start:start + 2]
        assert a["scenario"] == b["scenario"] and a["repeat"] == b["repeat"]
        assert a["digest"] != b["digest"]
        offset = 0 if a["suite"] == "reasoning" else 1
        assert a["arm"] == ("primary" if (a["repeat"] + offset) % 2 else "alternative")
    assert Counter(row["arm"] for row in rows[::2]) == {"primary": 21, "alternative": 21}


def test_confirmation_is_distinct_and_has_two_turns_per_role() -> None:
    development = load_suite(ROOT, "reasoning")
    confirmation = load_suite(ROOT, "confirmation")
    assert suite_digest(development) != suite_digest(confirmation)
    assert {c["id"] for c in development["scenarios"]}.isdisjoint(
        c["id"] for c in confirmation["scenarios"]
    )
    assert {c["prompt"] for c in development["scenarios"]}.isdisjoint(
        c["prompt"] for c in confirmation["scenarios"]
    )
    assert {c["role"] for c in confirmation["scenarios"]} == set(AGENT_IDS)
    assert all(len(c["critical"]) == 2 for c in confirmation["scenarios"])


@pytest.mark.parametrize("damage", ["digest", "primary", "duplicate_role", "repetitions"])
def test_comparison_rejects_candidate_matrix_drift(tmp_path: Path, damage: str) -> None:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    path = tmp_path / "config/evals/excellence_native_candidates.json"
    matrix = json.loads(path.read_text(encoding="utf-8"))
    if damage == "digest":
        matrix["models"]["qwen"]["digest"] = "0" * 64
    elif damage == "primary":
        matrix["roles"][0]["primary"] = "ornith"
    elif damage == "duplicate_role":
        matrix["roles"].append(matrix["roles"][0])
    else:
        matrix["min_repetitions_per_case"] = 1
    path.write_text(json.dumps(matrix), encoding="utf-8")
    with pytest.raises(ValueError, match="divergent"):
        build_plan(tmp_path, REVISION)


def test_comparison_cli_refuses_incomplete_revision(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--root", str(ROOT), "--revision", "main"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "REFUSED"
    assert main(["--root", str(ROOT), "--revision", REVISION]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert len(plan["trials"]) == 84
