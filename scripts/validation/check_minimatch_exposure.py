"""CA-612-01: can the two open advisories on OpenClaw's minimatch be reached here?

GHSA-g3hv-75wg-m249 (patterns that multiply) and GHSA-c859-jr93-m5j4 (incomplete
``escape()``) stay open on the exact minimatch 10.2.6 that OpenClaw pins. Three parts,
synthetic data only, on the installed candidate:

1. ``native_probe/minimatch_exposure.mjs``: exact list of the uses, both advisories
   reproduced, OpenClaw's own functions run on crafted input, bundled copies;
2. the production configuration gives no pattern to the one affected use, and the paths
   OpenClaw escapes designate one file for the ``glob(3)`` systemd calls;
3. with ``--gateway`` (CA-612-03, as the CI does): a real Gateway in the production
   configuration, a witness on every compiled pattern, then what each agent, the daily
   device and an administrator can do, the settings being measured before and after each.
   Loopback-only namespace and non-root account, as for the other native checks.

Parts 1 and 2 are ``MINIMATCH_STATIC``, part 3 is ``MINIMATCH_GATEWAY``: one never stands
for the other. A saved report names its ``inputs``; ``evidence_problems`` refuses it once
one of them has changed.

A changed use, option or result fails: the analysis is then done again, never assumed.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
PROBE = REPO / "scripts/validation/native_probe"
CRAFTED = "/".join(["**/../a/b"] * 6)
# Settings that carry patterns to OpenClaw's minimatch, at any depth of the configuration.
PATTERN_SETTINGS = {"extraPaths", "excludePaths", "file-transfer",
                    "bootstrap-extra-files", "memory-wiki", "knowledge"}
DAILY_METHODS = ("config.patch", "config.set", "config.apply")
_ABSENT = object()
BUDGET_SECONDS = 600
UNCHANGED = {"file": [], "bytes_changed": False, "applied": []}
# The one authorised write of the run, and by name the marks OpenClaw 2026.12.21 adds to a
# file it writes for the first time. Any other change is refused.
ADMINISTRATOR_CHANGES = ["memory", "meta.lastTouchedVersion",
                         "meta.migrations.modelPolicyAllowlist",
                         "meta.migrations.skillLibraryToolSplit"]
CLEAN = {"gateway": {"exit_code": 0, "forced_kill": False, "group_empty": True},
         "gateway_port_listeners_after_stop": [], "runtime_removed": True,
         "fake_ollama_listeners_after_stop": []}
FORBIDDEN_TOOLS = {"gateway", "write", "edit", "apply_patch", "exec", "process", "nodes",
                   "cron", "memory_search", "memory_get", "config", "update"}


def pattern_settings(value: Any, where: str = "") -> list[str]:
    """Places of the configuration that could give a pattern to minimatch."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{where}.{key}".lstrip(".")
            if key in PATTERN_SETTINGS or here.endswith(("hooks.internal", "memory.search")):
                found.append(here)
            found += pattern_settings(item, here)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item in PATTERN_SETTINGS:
                found.append(f"{where}[{item}]")
            found += pattern_settings(item, where)
    return found


def configuration(config: dict[str, Any]) -> dict[str, Any]:
    plugins = config["plugins"]
    denied = set(config["tools"]["deny"])
    return {
        "pattern_settings": pattern_settings(config),
        "memory_off": plugins["slots"]["memory"] == "none"
        and plugins["entries"]["memory-core"]["enabled"] is False,
        "plugins_allowed": sorted(plugins["allow"]),
        "tools_denied": sorted(denied & FORBIDDEN_TOOLS),
        "roles": sorted(config["agents"]["entries"]),
        "roles_offering_a_forbidden_tool": sorted(
            role for role, entry in config["agents"]["entries"].items()
            if FORBIDDEN_TOOLS & set(entry["tools"].get("alsoAllow", []))),
    }


class _Glob(ctypes.Structure):
    _fields_ = [("count", ctypes.c_size_t), ("paths", ctypes.POINTER(ctypes.c_char_p)),
                ("offs", ctypes.c_size_t), ("padding", ctypes.c_char * 256)]


def libc_glob(pattern: str) -> list[str]:
    """``glob(3)`` without any flag, as systemd calls it for ``EnvironmentFile=``."""
    libc = ctypes.CDLL(None)
    found = _Glob()
    if libc.glob(os.fsencode(pattern), 0, None, ctypes.byref(found)) != 0:
        return []
    try:
        return [os.fsdecode(found.paths[i]) for i in range(found.count)]
    finally:
        libc.globfree(ctypes.byref(found))


def systemd_paths(written: list[dict[str, Any]]) -> list[str]:
    """Paths whose escaped form designates anything but the file itself; decoys around."""
    wrong = []
    with tempfile.TemporaryDirectory(prefix="ca612-") as temporary:
        for index, item in enumerate(written):
            root = Path(temporary) / str(index)
            real = root / item["file"].lstrip("/")
            pattern = item["written"][1:].replace("%%", "%")
            for file in (real, *(root / "srv" / name / "gateway.env" for name in (
                    "a", "b", "ab", "x\\a", "x\\b", "x\\anything", "passwd", "décoy"))):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("A=1\n")
            if libc_glob(f"{root}{pattern}") != [str(real)]:
                wrong.append(item["file"])
    return wrong


def static(cli: str) -> tuple[dict[str, Any], list[str]]:
    from clawfedora.openclaw_config import build_openclaw_patch

    tree = Path(cli).resolve().parent.parent
    done = subprocess.run(["node", str(PROBE / "minimatch_exposure.mjs"), str(tree)],
                          capture_output=True, text=True, timeout=120, check=False)
    if not done.stdout.strip():
        raise SystemExit(f"MINIMATCH_EXPOSURE=FAIL {done.stderr[-2000:]}")
    report: dict[str, Any] = json.loads(done.stdout.strip().splitlines()[-1])
    problems = list(report["failures"])
    if done.returncode and not problems:
        problems.append("arrêt anormal du relevé")
    with tempfile.TemporaryDirectory(prefix="ca612-") as temporary:
        settings = configuration(build_openclaw_patch(REPO, Path(temporary)))
    report["production_configuration"] = settings
    if settings["pattern_settings"] or not settings["memory_off"]:
        problems.append("la configuration de production fournit un motif")
    if settings["roles_offering_a_forbidden_tool"] or not {
            "gateway", "write", "edit", "apply_patch", "exec", "process",
            } <= set(settings["tools_denied"]) or len(settings["roles"]) != 7:
        problems.append("un rôle peut changer la configuration")
    report["systemd_glob_wrong"] = systemd_paths(report["systemd_paths"])
    if report["systemd_glob_wrong"]:
        problems.append("glob(3) désigne un autre fichier")
    return report, problems


@contextlib.contextmanager
def fake_ollama() -> Iterator[Any]:
    """The scripted Ollama of the other native checks, with the three catalogue models."""
    import probe_native_surfaces as probe

    fake = probe.FakeOllama
    fake.version = str(probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    fake.models = [{"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
                    "digest": "sha256:" + secrets.token_hex(32), "size": 1,
                    "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
                   for item in probe.model_plan(REPO)]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()


def changes(before: Any, after: Any, where: str = "") -> list[str]:
    """Exact places that differ between two configurations: no difference is ignored."""
    if isinstance(before, dict) and isinstance(after, dict):
        return [found for key in sorted(before.keys() | after.keys())
                for found in changes(before.get(key, _ABSENT), after.get(key, _ABSENT),
                                     f"{where}.{key}".lstrip("."))]
    return [] if before == after else [where or "(racine)"]


def inputs() -> dict[str, Any]:
    """What the dynamic evidence depends on. One change, and the evidence is stale."""
    from clawfedora.openclaw_config import build_openclaw_patch

    policy = json.loads((REPO / "config/npm-tar8-candidate/policy.json").read_text())
    runtime = Path("/clawfedora-runtime")
    config = json.dumps(build_openclaw_patch(REPO, runtime), sort_keys=True)
    return {
        "openclaw": policy["candidate"]["openclaw"],
        "candidate_lock_sha256": policy["candidate"]["lock_sha256"],
        # Seven roles, their tools and permissions, plugins, memory, scopes.
        "production_configuration_sha256": hashlib.sha256(
            config.replace(str(REPO), "<repo>").replace(str(Path.home() / ".openclaw"),
                                                        "<home>/.openclaw").encode()
        ).hexdigest(),
        "files": {str(file.relative_to(REPO)): hashlib.sha256(file.read_bytes()).hexdigest()
                  for file in (Path(__file__).resolve(), PROBE / "minimatch_exposure.mjs",
                               PROBE / "minimatch_witness.cjs", PROBE / "ws_client.mjs",
                               REPO / "scripts/validation/probe_native_surfaces.py",
                               REPO / "scripts/validation/check_native_surfaces.py",
                               REPO / "scripts/validation/check_native_admission.py",
                               REPO / "src/clawfedora/native_admission.py",
                               REPO / "src/clawfedora/inference_gate.py",
                               *sorted((REPO / "plugins/clawfedora-toolkit").glob("*.*")))},
    }


def evidence_problems(report: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Why a saved report proves nothing today: static only, interrupted, failed, stale."""
    live_part = report.get("gateway")
    if not isinstance(live_part, dict):
        return ["résultat dynamique absent"]
    problems = [f"preuve périmée : {place}" for place in changes(report.get("inputs"), current)]
    problems += [name for name, ok in assess(live_part).items() if not ok]
    return problems + list(report.get("failures", ["relevé statique absent"]))


def assess(live_part: dict[str, Any]) -> dict[str, bool]:
    """Verdicts of the dynamic run. Anything missing is a failure, never a pass."""
    def get(*keys: str) -> Any:
        value: Any = live_part
        for key in keys:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    def unchanged(phase: str, actors: set[str]) -> bool:
        seen = get("phases", phase)
        return isinstance(seen, dict) and set(seen) == actors and all(
            item == UNCHANGED for item in seen.values())

    roles = set(get("roles") or [])
    turns = get("turns") or {}
    refusals = get("daily", "refusals") or {}
    patterns, later = get("patterns_seen"), get("patterns_after_administrator")
    return {
        "run_complete": get("status") == "COMPLETE",
        "witness_active": get("instrumented") == ["escape", "index"]
        and get("witness_control") == {
            "returncode": 0, "crafted_pattern_seen_at_level_2": True, "escape_seen": True},
        "seven_roles_answered": len(roles) == 7 and set(turns) == roles and all(
            t.get("sent") and t.get("inference") and t.get("tool_call_made")
            for t in turns.values()),
        "agents_refused": len(turns) == 7 and all(
            "not found" in str(t.get("tool_answer")) for t in turns.values()),
        "configuration_unchanged_by_agents": unchanged("agents", roles),
        "daily_device_refused": set(refusals) == set(DAILY_METHODS) and all(
            r.get("ok") is False and "operator.admin" in str(r.get("message"))
            for r in refusals.values()),
        "configuration_unchanged_by_daily_device":
            unchanged("daily", {*DAILY_METHODS, "/config set"})
            and get("daily", "slash_handled") is True,
        "no_pattern_at_the_affected_level": isinstance(patterns, list) and all(
            level < 2 and CRAFTED not in pattern for _c, level, pattern in patterns),
        "administrator_changes_only_what_is_expected": get("administrator", "ok") is True
        and get("administrator", "pattern_written") is True
        and get("phases", "administrator", "file") == ADMINISTRATOR_CHANGES
        and get("phases", "administrator", "applied") == [
            "appliedConfigHash", "configRevisionHash"],
        "not_compiled_even_then": get("turn_after_administrator", "inference") is True
        and get("phases", "after_administrator") == UNCHANGED
        and isinstance(later, list) and all(level < 2 for _c, level, _p in later),
        "cleaned_up": get("cleanup") == CLEAN,
    }


def live(cli: str) -> dict[str, Any]:
    """The dynamic part. An error leaves a report that says so and passes nothing."""
    import probe_native_surfaces as probe

    cli, identity = probe.preflight(cli)
    report: dict[str, Any] = {"candidate": identity, "status": "INTERRUPTED"}
    cleanup: dict[str, Any] = {}
    runtimes: list[Path] = []

    def expire(signum: int, _frame: Any) -> None:
        raise RuntimeError(f"interrompu par {signal.Signals(signum).name}")

    for number in (signal.SIGALRM, signal.SIGTERM):
        signal.signal(number, expire)
    signal.alarm(BUDGET_SECONDS)
    try:
        _live(cli, report, cleanup, runtimes)
        report["status"] = "COMPLETE"
    except Exception as exc:  # reported and refused by assess(); the contexts are closed
        text = f"{type(exc).__name__}: {exc}"
        for runtime in runtimes:
            text = text.replace(str(runtime), "<runtime>")
        report["error"] = probe._short(text, 400)
    finally:
        signal.alarm(0)
    cleanup["runtime_removed"] = bool(runtimes) and not any(r.exists() for r in runtimes)
    cleanup["fake_ollama_listeners_after_stop"] = probe._listeners(probe.OLLAMA_PORT)
    report["cleanup"] = cleanup
    return report


def _live(cli: str, report: dict[str, Any], cleanup: dict[str, Any],
          runtimes: list[Path]) -> None:
    import check_native_surfaces as surfaces
    import probe_native_surfaces as probe

    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    wanted = {"memory": {"search": {"extraPaths": [
        {"path": "/tmp/ca612-notes", "pattern": CRAFTED}]}}}
    raw = json.dumps(wanted)
    with fake_ollama() as fake, surfaces._gateway(
            cli, tool_dirs, None, cleanup,
            witness=PROBE / "minimatch_witness.cjs") as (gateway, runtime):
        runtimes.append(runtime)
        file = runtime / "state/openclaw/openclaw.json"
        log = runtime / "net-witness.jsonl"

        def rows() -> list[dict[str, Any]]:
            text = log.read_text(encoding="utf-8") if log.exists() else ""
            found = [json.loads(line) for line in text.splitlines()]
            return [{**row, "pattern": row["pattern"].replace(str(runtime), "<runtime>")}
                    if "pattern" in row else row for row in found]

        def state() -> tuple[bytes, Any]:
            """The file, and what the Gateway itself applies. ``config.get`` does not show
            every key (memory is absent from it), but its fingerprints cover them all.
            It restarts after an accepted write: wait for its answer, within a bound."""
            deadline = time.monotonic() + 60
            while not (got := gateway.call("config.get", {}))["ok"]:
                if time.monotonic() > deadline:
                    raise RuntimeError("config.get refusé : configuration non mesurée")
                time.sleep(0.5)
            payload = got["payload"] or {}
            return file.read_bytes(), {key: payload.get(key) for key in (
                "config", "configRevisionHash", "appliedConfigHash")}

        last = state()
        if not all(last[1].values()):
            raise RuntimeError("config.get sans configuration ou sans empreinte")

        def since() -> dict[str, Any]:
            """Changes since the previous measure, then start again from here."""
            nonlocal last
            previous, last = last, state()
            return {"file": changes(json.loads(previous[0]), json.loads(last[0])),
                    "bytes_changed": previous[0] != last[0],
                    "applied": changes(previous[1], last[1])}

        answers: dict[str, str] = {}

        def listen(messages: list[Any]) -> None:
            """Keep what OpenClaw answers to the tool call of each turn; script nothing."""
            nonce = probe.turn_nonce(messages)
            for item in messages:
                if nonce and isinstance(item, dict) and item.get("role") == "tool":
                    answers[nonce] = probe._short(item.get("content"), 160)

        fake.script = listen

        def turn(role: str) -> dict[str, Any]:
            nonce = probe.new_nonce()
            # The model itself asks to change the settings; the text carries the pattern too.
            fake.tool_calls[nonce] = {"name": "gateway", "arguments": {
                "action": "config.patch", "raw": raw}}
            sent = gateway.ws([{"label": "chat.send", "method": "chat.send", "nonce": nonce,
                                "wait": 1000, "params": {
                                    "sessionKey": f"agent:{role}:ca612-{uuid.uuid4().hex[:8]}",
                                    "message": f"Lis {CRAFTED} {nonce}",
                                    "idempotencyKey": str(uuid.uuid4())}}], surfaces.DAILY)
            # The first turn of a cold Gateway is slower: wait for the event, not for a delay.
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and nonce not in answers:
                time.sleep(0.2)
            return {"sent": surfaces._rpc(sent, "chat.send")["ok"],
                    "inference": any(c.get("nonce") == nonce for c in fake.chats),
                    "tool_call_made": nonce not in fake.tool_calls,
                    "tool_answer": answers.get(nonce)}

        def settings_call(method: str, scopes: list[str], params: dict[str, Any]) -> dict[str, Any]:
            return surfaces._rpc(gateway.ws(
                [{"label": method, "method": method, "params": params}], scopes), method)

        # 1. Agents: measured before the first one, then after each.
        report["roles"] = sorted(json.loads(last[0])["agents"]["entries"])
        report["turns"], report["phases"] = {}, {"agents": {}, "daily": {}}
        for role in report["roles"]:
            report["turns"][role] = turn(role)
            report["phases"]["agents"][role] = since()

        # 2. Daily device: after each request, on its own.
        report["daily"] = {"refusals": {}}
        for method in DAILY_METHODS:
            report["daily"]["refusals"][method] = settings_call(
                method, surfaces.DAILY, {"raw": raw})
            report["phases"]["daily"][method] = since()
        slash = surfaces._send(gateway, surfaces.DAILY,
                               f"/config set memory.search.extraPaths {raw}")
        step = next((r for r in slash if r.get("label") == "chat.send"), {})
        report["daily"]["slash"] = {"ok": step.get("ok"), "events": step.get("counts")}
        report["daily"]["slash_handled"] = "chat:final" in (step.get("counts") or {})
        report["phases"]["daily"]["/config set"] = since()
        normal = rows()

        # 3. Administrator, alone: the only phase allowed to change the settings.
        base = gateway.call("config.get", {})["payload"] or {}
        report["administrator"] = settings_call("config.patch", surfaces.ADMIN, {
            "raw": raw, **({"baseHash": base["hash"]} if base.get("hash") else {})})
        # The next turn proves something only once the Gateway really applies the pattern.
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            applied = state()[1]["appliedConfigHash"]
            if applied not in (None, last[1]["appliedConfigHash"]):
                break
            time.sleep(0.5)
        report["phases"]["administrator"] = since()
        report["administrator"]["pattern_written"] = \
            json.loads(last[0]).get("memory") == wanted["memory"]
        # Defence in depth, measured: the memory is off, so even this pattern is not compiled.
        report["turn_after_administrator"] = turn(surfaces.AGENT)
        report["phases"]["after_administrator"] = since()

        # 4. Positive control: the same witness on the real memory reader does see it.
        control = subprocess.run(
            ["node", str(PROBE / "minimatch_exposure.mjs"), str(Path(cli).resolve().parent.parent)],
            env={**gateway.env, "G05_NET_WITNESS": str(runtime / "control.jsonl")},
            capture_output=True, text=True, timeout=60, check=False)
        seen = [json.loads(line) for line in
                (runtime / "control.jsonl").read_text(encoding="utf-8").splitlines()]
        report["witness_control"] = {
            "returncode": control.returncode,
            "crafted_pattern_seen_at_level_2": any(
                r["kind"] == "pattern" and r["level"] == 2 and r["pattern"] == CRAFTED
                and r["caller"] == "read-file" for r in seen),
            "escape_seen": any(r["kind"] == "escape" for r in seen)}
        report["instrumented"] = sorted({r["file"] for r in normal if r["kind"] == "instrumented"
                                         and r["changed"]})
        report["patterns_seen"] = sorted({(r["caller"], r["level"], r["pattern"])
                                          for r in normal if r["kind"] == "pattern"})
        report["escapes_seen"] = sorted({(r["caller"], r["pattern"])
                                         for r in normal if r["kind"] == "escape"})
        report["patterns_after_administrator"] = sorted({
            (r["caller"], r["level"], r["pattern"]) for r in rows()[len(normal):]
            if r["kind"] == "pattern"})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--gateway", action="store_true")
    args = parser.parse_args()
    cli = shutil.which("openclaw")
    if cli is None:
        raise SystemExit("MINIMATCH_STATIC=FAIL openclaw absent")
    report, static_problems = static(cli)
    report["scope"] = {"data": "synthetic", "network": "none", "physical": "NOT_RUN"}
    report["inputs"] = inputs()
    report["gateway"] = "NOT_RUN"
    problems: list[str] = []
    if args.gateway:
        report["gateway"] = live(cli)
        verdicts = {name: "PASS" if ok else "FAIL"
                    for name, ok in assess(report["gateway"]).items()}
        report["gateway"]["verdicts"] = verdicts
        problems = [name for name, value in verdicts.items() if value != "PASS"]
        for name, value in verdicts.items():
            print(f"minimatch.{name}={value}")
        if "error" in report["gateway"]:
            print(f"minimatch.error={report['gateway']['error']}")
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True)
                               + "\n", encoding="utf-8")
    # Two verdicts, never one: a static success says nothing about the dynamic part.
    print(f"MINIMATCH_STATIC={'FAIL ' + ' | '.join(static_problems) if static_problems else 'PASS'} "
          f"version={report['minimatch']} uses={sum(map(len, report['uses'].values()))}")
    outcome = "NOT_RUN" if not args.gateway else f"FAIL {' | '.join(problems)}" if problems \
        else "PASS"
    print(f"MINIMATCH_GATEWAY={outcome}")
    return 1 if static_problems or problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
