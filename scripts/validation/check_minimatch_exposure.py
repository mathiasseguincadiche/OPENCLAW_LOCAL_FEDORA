"""CA-612-01: can the two open advisories on OpenClaw's minimatch be reached here?

GHSA-g3hv-75wg-m249 (patterns that multiply) and GHSA-c859-jr93-m5j4 (incomplete
``escape()``) stay open on the exact minimatch 10.2.6 that OpenClaw pins. Three parts,
synthetic data only, on the installed candidate:

1. ``native_probe/minimatch_exposure.mjs``: exact list of the uses, both advisories
   reproduced, OpenClaw's own functions run on crafted input, bundled copies;
2. the production configuration gives no pattern to the one affected use, and the paths
   OpenClaw escapes designate one file for the ``glob(3)`` systemd calls;
3. with ``--gateway REPORT``: a real Gateway in the production configuration, a witness
   on every compiled pattern, then what a daily device, an agent and an administrator
   can do. Loopback-only namespace and non-root account, as for the other native checks.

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


def live(cli: str) -> tuple[dict[str, Any], list[str]]:
    import check_native_surfaces as surfaces
    import probe_native_surfaces as probe

    cli, identity = probe.preflight(cli)
    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    cleanup: dict[str, Any] = {}
    witness = PROBE / "minimatch_witness.cjs"
    setting = {"memory": {"search": {"extraPaths": [
        {"path": "/tmp/ca612-notes", "pattern": CRAFTED}]}}}
    raw = json.dumps(setting)
    report: dict[str, Any] = {"candidate": identity}
    with fake_ollama() as fake, \
            surfaces._gateway(cli, tool_dirs, None, cleanup, witness=witness) as (gateway, runtime):
        file = runtime / "state/openclaw/openclaw.json"
        log = runtime / "net-witness.jsonl"

        def rows() -> list[dict[str, Any]]:
            text = log.read_text(encoding="utf-8") if log.exists() else ""
            found = [json.loads(line) for line in text.splitlines()]
            return [{**row, "pattern": row["pattern"].replace(str(runtime), "<runtime>")}
                    if "pattern" in row else row for row in found]

        def digest() -> str:
            return hashlib.sha256(file.read_bytes()).hexdigest()

        def settings_call(method: str, scopes: list[str], params: dict[str, Any]) -> dict[str, Any]:
            return surfaces._rpc(gateway.ws(
                [{"label": method, "method": method, "params": params}], scopes), method)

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
            while time.monotonic() < deadline and not (
                    nonce not in fake.tool_calls
                    and sum(c.get("nonce") == nonce for c in fake.chats) >= 2):
                time.sleep(0.2)
            return {"sent": surfaces._rpc(sent, "chat.send")["ok"],
                    "inference": any(c.get("nonce") == nonce for c in fake.chats),
                    "tool_call_made": nonce not in fake.tool_calls}

        turns = {role: turn(role)
                 for role in sorted(json.loads(file.read_text())["agents"]["entries"])}
        before = digest()
        daily = {method: settings_call(method, surfaces.DAILY, {"raw": raw})
                 for method in ("config.patch", "config.set", "config.apply")}
        slash = surfaces._send(gateway, surfaces.DAILY,
                               f"/config set memory.search.extraPaths {raw}")
        report["turns"] = turns
        report["daily"] = {"refusals": daily, "slash": surfaces._rpc(slash, "chat.send"),
                           "configuration_unchanged": digest() == before,
                           "pattern_absent": CRAFTED not in file.read_text()}
        normal = rows()
        base = gateway.call("config.get", {})["payload"] or {}
        report["administrator"] = settings_call("config.patch", surfaces.ADMIN, {
            "raw": raw, **({"baseHash": base["hash"]} if base.get("hash") else {})})
        report["administrator"]["pattern_written"] = CRAFTED in file.read_text()
        # Defence in depth, measured: the memory is off, so even this pattern is not compiled.
        report["turn_after_administrator"] = turn(surfaces.AGENT)
        # Positive control: the same witness on the real memory reader does see it.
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
    report["cleanup"] = cleanup
    verdicts = {
        "witness_active": report["instrumented"] == ["escape", "index"]
        and report["witness_control"] == {
            "returncode": 0, "crafted_pattern_seen_at_level_2": True, "escape_seen": True},
        "seven_roles_answered": len(turns) == 7 and all(
            t["sent"] and t["inference"] and t["tool_call_made"] for t in turns.values()),
        "no_pattern_at_the_affected_level": all(
            level < 2 and CRAFTED not in pattern for _c, level, pattern in report["patterns_seen"]),
        "daily_device_refused": all(surfaces._scope_refusal(r, "operator.admin")
                                    for r in daily.values()),
        "configuration_unchanged_by_agents_and_daily":
            report["daily"]["configuration_unchanged"] and report["daily"]["pattern_absent"],
        "administrator_can_write_it": report["administrator"]["ok"] is True
        and report["administrator"]["pattern_written"],
        "not_compiled_even_then": report["turn_after_administrator"]["inference"] and all(
            level < 2 for _c, level, _p in report["patterns_after_administrator"]),
    }
    report["verdicts"] = {name: "PASS" if ok else "FAIL" for name, ok in verdicts.items()}
    return report, [name for name, ok in verdicts.items() if not ok]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--gateway", action="store_true")
    args = parser.parse_args()
    cli = shutil.which("openclaw")
    if cli is None:
        raise SystemExit("MINIMATCH_EXPOSURE=FAIL openclaw absent")
    report, problems = static(cli)
    report["scope"] = {"data": "synthetic", "network": "none", "physical": "NOT_RUN"}
    report["gateway"] = "NOT_RUN"
    if args.gateway:
        report["gateway"], more = live(cli)
        problems += more
        for name, value in report["gateway"]["verdicts"].items():
            print(f"minimatch.{name}={value}")
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True)
                               + "\n", encoding="utf-8")
    print(f"MINIMATCH_EXPOSURE={'FAIL ' + ' | '.join(problems) if problems else 'PASS'} "
          f"version={report['minimatch']} uses={sum(map(len, report['uses'].values()))} "
          f"gateway={'run' if args.gateway else 'NOT_RUN'}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
