"""G05-T7: every case T-01..T-27 is tied to evidence that exists, and its gap is written."""

from __future__ import annotations

import json
import re
from pathlib import Path

from clawfedora.acceptance_campaign import STAGES
from clawfedora.inference_gate import GENERATION

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = ROOT / "docs/validation"
REPORT = VALIDATION / "G05_T7_CONSOLIDATION.md"
CASES = json.loads(
    (VALIDATION / "evidence-g05-t7/rattachement.json").read_text(encoding="utf-8"))["cas"]
NATIVE_ROW = re.compile(r"^\| (N\d\d) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| (.+) \|$", re.M)


def _notebook() -> str:
    return (VALIDATION / "EXCELLENCE_E00_CARNET.md").read_text(encoding="utf-8")


def test_every_case_cites_evidence_that_exists() -> None:
    assert [case["id"] for case in CASES] == [f"T-{n:02d}" for n in range(1, 28)]
    for case in CASES:
        for reference in case["ci"]:
            name, _, function = reference.partition("::")
            source = (ROOT / name).read_text(encoding="utf-8")
            wanted = rf"^def {function}\(" if function else r"^def test_"
            assert re.search(wanted, source, re.M), f"{case['id']} : {reference}"
        for reference in case["candidat"]:
            name, _, verdict = reference.partition("#")
            report = json.loads((VALIDATION / name).read_text(encoding="utf-8"))
            assert report["verdicts"][verdict] == "PASS", f"{case['id']} : {reference}"
        assert len(set(case["ci"])) == len(case["ci"])
        assert len(set(case["candidat"])) == len(case["candidat"])


def test_a_level_is_never_higher_than_its_evidence() -> None:
    for case in CASES:
        state = case["etat"]
        assert state in {"CANDIDAT", "CI", "PARTIEL", "PHYSIQUE"}
        assert case["reste"].strip(), case["id"]
        if state == "PHYSIQUE":
            assert not case["ci"] and not case["candidat"] and "NOT_RUN" in case["reste"]
        else:
            assert case["ci"], case["id"]
        if state == "CANDIDAT":
            assert case["candidat"], case["id"]


def test_the_report_says_what_the_matrix_says() -> None:
    rows = re.findall(
        r"^\| (T-\d\d) \| ([^|]+) \| `(\w+)` \| (\d+) · (\d+) \| (.+) \|$",
        REPORT.read_text(encoding="utf-8"), re.M)
    assert rows == [
        (case["id"], case["objet"], case["etat"], str(len(case["ci"])),
         str(len(case["candidat"])), case["reste"]) for case in CASES]


def test_the_physical_part_stays_blank_in_the_notebook() -> None:
    rows = NATIVE_ROW.findall(_notebook())
    assert [row[0] for row in rows] == [f"N{n:02d}" for n in range(1, len(rows) + 1)]
    known = {case["id"] for case in CASES}
    cited = set()
    for number, _, cases, _, _, ending in rows:
        assert ending == "NOT_RUN | —", number
        found = set(re.findall(r"T-\d\d", cases))
        assert found and found <= known, number
        cited |= found
    # Physical parts that ADR section 8 leaves to the workstation.
    assert {"T-03", *(f"T-{n}" for n in range(19, 26))} <= cited
    # The native trials add to the campaign plan; they never replace one of its stages.
    assert not {row[1].strip() for row in rows} & {stage[0] for stage in STAGES}
    assert "Qualification d'OpenClaw au quotidien | NOT_END_TO_END_QUALIFIED" in _notebook()


def test_every_native_command_is_in_the_guide() -> None:
    plugin = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text(encoding="utf-8")
    commands = set(re.findall(
        r'^  \["([a-z]+)", "[^\n]*", "operator\.sessions\.(?:read|write)"\],$', plugin, re.M))
    assert len(commands) >= 32
    guide = (ROOT / "docs/fiches/04-atelier-projets.md").read_text(encoding="utf-8")
    section = guide.split("## Conduire un projet dans OpenClaw\n", 1)[1].split("\n## ", 1)[0]
    assert set(re.findall(r"`/([a-z]+)", section)) == commands


def test_every_direct_path_to_ollama_is_known_and_locked() -> None:
    """R17: a generation that does not go through the gate runs under the worker lock."""
    sources = {path.stem: path.read_text(encoding="utf-8")
               for path in (ROOT / "src/clawfedora").glob("*.py")}
    # Every generation address Ollama serves, as the gate itself lists them.
    generation = re.compile("|".join(rf"{re.escape(path)}\b" for path in sorted(GENERATION)))
    direct = {name for name, text in sources.items() if generation.search(text)}
    # Their callers take the lock: the operator commands and the GPU benchmark.
    behind_a_caller = {"context_probe", "lifecycle"}
    locked = {"local_vision", "notion_semantic_review", "observation_vision"}
    # The gate itself, the shared client, and the model comparisons run by hand on GitHub.
    others = {"inference_gate", "ollama_api", "local_model_comparison"}
    # These talk to the Gateway or to the Atelier's own pages, never to Ollama.
    elsewhere = {"dashboard", "chat_gateway", "atelier_chat", "atelier_chat_stream",
                 "stream_transport"}
    assert direct == {*behind_a_caller, *locked, *others, *elsewhere}
    for name in elsewhere:
        # At most a read of the loaded models.
        assert not re.search(r"ollama_api|11434(?!/api/ps\")", sources[name]), name
    for path in (ROOT / "menu.sh", *(ROOT / "scripts/linux").rglob("*.sh"),
                 *(ROOT / "plugins").rglob("*.mjs")):
        assert not generation.search(path.read_text(encoding="utf-8")), path.name
    for name in locked:
        assert "with worker_lock(" in sources[name], name
    ops = sources["ops_cli"]
    assert re.search(
        r"with maintenance_lock\([^\n]*\):\s+report = collect_health\([^\n]*probe=True", ops)
    assert ops.count("probe=True") == 1
    for name, call in (("ops_cli", "probe_context"), ("gpu_acceptance", "benchmark")):
        assert re.search(rf"with worker_lock\([^\n]*\):[\s\S]{{0,400}}{call}\(", sources[name]), name
    smoke = (ROOT / "scripts/validation/quick_smoke.py").read_text(encoding="utf-8")
    assert re.search(r"with worker_lock\(runtime\):\s+health = collect_health\([^\n]*probe=True",
                     smoke)
