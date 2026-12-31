"""CA-612-02: the npm comparison refuses two npm that fail alike, not only two that differ."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validation/compare_npm_matchers.cjs"
# The 31 scenarios of the first comparison: none may disappear.
FIRST = {
    "workspaces-install", "workspaces-lock", "workspaces-ls", "workspace-filter packages",
    "workspace-filter packages/alpha", "workspace-filter ./extra", "workspace-filter gamma",
    "workspace-filter tools/deep", "query .workspace", "query :path(packages/*)",
    "query :path(./tools/**)", "query :not([name^='@synthetic'])",
    "query :root > .workspace:not(:path(extra/*)), [license=MIT]", "query :semver(^2.0.0)",
    "query :attr(keywords, [value=a])", "query #gamma, #one",
    "query :is([version='1.0.0']):not(:private)", "pack alpha", "pack beta", "diff-all",
    "diff-extension", "diff-directory", "diff-exact", "help-search", "cache-add", "cache-ls",
    "cache-verify", "cache-clean", "cache-emptied", "release-age-exclude", "tuf-delegated-paths",
}


def node(code: str, *args: str) -> Any:
    done = subprocess.run(["node", "-e", f"const m=require({json.dumps(str(SCRIPT))});{code}", *args],
                          capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


def ok(stdout: str, **other: Any) -> dict[str, Any]:
    return {"status": 0, "signal": None, "error": None, "stdout": stdout, "stderr": "", **other}


def failed(message: str = "npm error refus") -> dict[str, Any]:
    return ok("", status=1, stderr=f"npm error code E1\n{message}\nnpm error A complete log: x")


def assess(item: dict[str, Any], official: Any, derived: Any) -> dict[str, Any]:
    pack = [{item["name"]: value} if value is not None else {} for value in (official, derived)]
    result: dict[str, Any] = node(
        "const [i,a,b]=JSON.parse(process.argv[1]);"
        "console.log(JSON.stringify(m.assess(a,b,[i])))", json.dumps([item, *pack]))
    return result


LINES = {"name": "x", "args": ["x"], "lines": ["b", "a"]}
QUERY = {"name": "x", "args": ["x"], "names": ["a"]}
REFUSED = {"name": "x", "args": ["x"], "fails": "refus"}
EMPTY = {"name": "x", "args": ["x"], "nothing": True}


@pytest.mark.parametrize(("item", "answer"), [
    (LINES, ok("a\nb\n")), (QUERY, ok('[{"name":"a"}]')), (REFUSED, failed()),
    (EMPTY, ok("[]\n")), ({"name": "x", "value": False}, {"value": False}),
])
def test_expected_and_identical_answers_pass(item: dict[str, Any], answer: Any) -> None:
    assert assess(item, answer, answer)["passed"]


@pytest.mark.parametrize(("item", "both", "reason"), [
    (LINES, failed(), "status 1, 0 expected"),
    (LINES, ok(""), "empty answer"),
    (QUERY, ok("[]"), "unexpected answer"),
    (QUERY, ok("pas du JSON"), "unreadable answer"),
    (LINES, ok("a\n"), "unexpected answer"),
    (LINES, ok("a\nb\n", status=None, error="ETIMEDOUT", signal="SIGKILL"),
     "abnormal end: ETIMEDOUT"),
    (LINES, ok("a\nb\n", status=None, signal="SIGSEGV"), "abnormal end: SIGSEGV"),
    (LINES, None, "not run"),
    (LINES, {"thrown": "module absent"}, "stopped"),
    (REFUSED, ok(""), "status 0, 1 expected"),
    (REFUSED, failed("npm error autre cause"), "another error"),
    (EMPTY, ok("surprise"), "an answer where none is expected"),
    ({"name": "x", "value": [True]}, {"value": [False]}, "unexpected value"),
    ({"name": "x", "args": ["x"]}, ok("n'importe quoi"), "unreadable answer"),
    ({"name": "x", "args": ["x"], "lines": []}, ok("a"), "no expected result"),
])
def test_two_npm_wrong_in_the_same_way_are_refused(item: dict[str, Any], both: Any,
                                                    reason: str) -> None:
    result = assess(item, both, both)
    problems = result["cases"][0]["problems"]
    assert not result["passed"]
    assert any(p.startswith("official: ") and reason in p for p in problems), problems
    assert any(p.startswith("derived: ") and reason in p for p in problems), problems


@pytest.mark.parametrize(("item", "official", "derived"), [
    (LINES, ok("a\nb\n"), failed()), (LINES, failed(), ok("a\nb\n")),
    (LINES, ok("a\nb\n"), None), (REFUSED, failed(), ok("")),
    # Both hold what is expected, and still do not say the same thing.
    ({"name": "x", "args": ["x"], "contains": ["a"]}, ok("a 1"), ok("a 2")),
    (REFUSED, failed("npm error refus un"), failed("npm error refus deux")),
])
def test_any_real_difference_is_refused(item: dict[str, Any], official: Any, derived: Any) -> None:
    assert not assess(item, official, derived)["passed"]


def test_informative_messages_and_durations_do_not_matter() -> None:
    kept = {"name": "x", "args": ["x"], "contains": ["verified: 3"]}
    a, b = ok("verified: 3"), ok("verified: 3", stderr="npm notice nouveau")
    assert assess(kept, a, b)["passed"]
    noisy = {**failed(), "stderr": "npm warn x\nnpm error refus\n"}
    assert assess(REFUSED, failed(), noisy)["passed"]


def test_undeclared_or_missing_scenarios_are_refused() -> None:
    extra = node("const i={name:'x',value:1};console.log(JSON.stringify(["
                 "m.assess({x:{value:1},y:{value:1}},{x:{value:1}},[i]),m.assess({},{},[]),"
                 "m.assess({x:{value:1}},{x:{value:1}},[i,i])]))")
    assert [item["passed"] for item in extra] == [False, False, False]


def test_every_first_scenario_is_kept_and_states_its_result() -> None:
    items = node("console.log(JSON.stringify(m.SCENARIOS.map(i=>({name:i.name,fails:i.fails??null,"
                 "nothing:!!i.nothing,stated:!!(i.fails||i.nothing||'value' in i||[i.lines,i.names,"
                 "i.files,i.keys,i.contains].some(v=>v?.length))}))))")
    names = [item["name"] for item in items]
    assert len(FIRST) == 31 and set(names) >= FIRST and len(names) == len(set(names)) == 46
    assert all(item["stated"] for item in items)
    assert [item["name"] for item in items if item["fails"]] == [
        "workspace-excluded", "query-invalid", "cache-add", "special-excluded"]
    # A success without any text is declared one by one, never by default.
    assert [item["name"] for item in items if item["nothing"]] == [
        "query :attr(keywords, [value=a])", "cache-add-archive", "cache-clean"]


@pytest.mark.parametrize(("code", "expected"), [
    ("setInterval(()=>{},1000)", {"error": "ETIMEDOUT", "signal": "SIGKILL"}),
    ("process.kill(process.pid,'SIGTERM');setInterval(()=>{},1000)",
     {"error": None, "signal": "SIGTERM"}),
    ("process.exit(3)", {"error": None, "signal": None, "status": 3}),
])
def test_a_real_process_that_hangs_dies_or_fails_is_recorded(
        tmp_path: Path, code: str, expected: dict[str, Any]) -> None:
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/npm-cli.js").write_text(code)
    got = node("const r=process.argv[1];console.log(JSON.stringify(m.runNpm(r,r,[],r,1500)))",
               str(tmp_path))
    assert {key: got[key] for key in expected} == expected
    assert not assess(LINES, got, got)["passed"]
