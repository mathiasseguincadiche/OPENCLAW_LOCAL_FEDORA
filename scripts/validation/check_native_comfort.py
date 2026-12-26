"""G05-C on the pinned candidate: is the OpenClaw page comfortable for the daily identity?

Synthetic only, run by ``run_relay_netns.sh`` with the production relay and a real Caddy, as
in T6a. A real Chromium, in French, opens the page as ``quotidien``: automatic rules
(axe-core, WCAG 2.2 A and AA) in both themes, small and large windows, 200 % zoom, a whole
conversation without a mouse, and what is said when the Gateway stops. axe-core is given by
its path (``--axe``) and is not a dependency. Automatic rules find only part of the defects:
Firefox, the Orca screen reader and a person's judgement remain for the physical trial N12.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_bascule as bascule  # noqa: E402
import check_native_dialogues as dialogues  # noqa: E402
import check_native_identity as identity  # noqa: E402
import check_native_projects as projects  # noqa: E402
import check_native_relay as relayed  # noqa: E402
import check_native_rights as rights  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import relay  # noqa: E402

CHAT = f"/chat/{dialogues.CHEF}"
PAGES = ("chat", "sessions", "projects", "skills", "appearance")
SIZES = ("320", "390", "zoom200", "1920")
# Defects of the upstream page, seen and accepted; another one fails the check.
KNOWN_RULES = {"link-in-text-block", "label-content-name-mismatch",
               "scrollable-region-focusable"}
KNOWN_COVERED = {("320", "sessions")}
RICH = """Réponse riche :

- un point avec `code`
- un autre

| Hôte | Rôle |
| --- | --- |
| srv-a | relais |

```bash
ip route add 10.0.0.0/24 via 192.0.2.1 dev eth0 proto static metric 100 onlink # une ligne longue
```
"""


def _answer(messages: list[dict[str, Any]]) -> str | None:
    asked = [str(m.get("content")) for m in messages if m.get("role") == "user"]
    # The host adds its own context message after the request.
    return None if probe.STREAM_MARKER in " ".join(asked[-2:]) else RICH


class Part:
    """One browser at work."""

    def __init__(self, gateway: probe.Probe, tools: tuple[str, str], password: str,
                 shots: Path | None, part: str):
        self.stop = gateway.runtime / f"tmp/stop-{part}"
        self.plan = gateway.runtime / f"tmp/comfort-{part}.json"
        self.plan.write_text(json.dumps({
            "part": part, "origin": relay.DAILY_ORIGIN, "chat": CHAT,
            "slow": f"Long {probe.new_nonce()} {probe.STREAM_MARKER}",
            "stopFile": str(self.stop), "shots": str(shots) if shots else None}))
        self.plan.chmod(0o600)
        self.process = subprocess.Popen(
            ["node", str(probe.ASSETS / "comfort.mjs"), str(self.plan)],
            env={**gateway.env, **surfaces._browser_env(tools[0]), "G05_AXE": tools[1],
                 "G05_HTTP_USER": "quotidien", "G05_HTTP_PASSWORD": password},
            cwd=probe.AGENT_CWD, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def rows(self) -> dict[str, Any]:
        out, err = self.process.communicate(timeout=200)
        self.plan.unlink()
        found = {r["label"]: r["value"] for r in map(json.loads, out.splitlines())}
        return found or {"error": err[-300:]}


def _scenario(report: dict[str, Any], cli: str, tool_dirs: list[str], password: str,
              tools: tuple[str, str], shots: Path | None) -> None:
    with identity._profile(cli, tool_dirs, {}) as (runtime, env, port, token):
        projects._projects({}, runtime)
        report["relay_on"] = bascule._relay_on(cli, runtime, env, port, token)
        cleanup: dict[str, Any] = {}
        with probe.gateway(cli, runtime, env, port, token, cleanup) as gateway:
            time.sleep(3)
            # A rich answer in the conversation that the pages show.
            daily = rights.Caller(gateway, relayed._basic("quotidien", password))
            main = f"agent:{dialogues.CHEF}:main"
            # On a busy machine the Gateway may refuse the first message: say it again.
            report["first"] = [bool(dialogues.until(lambda: rights._say(
                daily, main, "Montre un exemple").get("ok"), 40, 3)), bool(
                dialogues.until(lambda: "Réponse riche" in str(rights._history(gateway, main)),
                                40))]
            if report["first"] != [True, True]:
                raise RuntimeError("aucune réponse à montrer : rien n'est mesurable")
            dialogues._free(runtime)
            jobs = {part: Part(gateway, tools, password, shots, part)
                    for part in ("rules", "sizes", "keyboard")}
            for part, job in jobs.items():
                report[part] = job.rows()
            last = Part(gateway, tools, password, shots, "outage")
            dialogues.until(last.stop.exists, 40)
            assert gateway.process is not None
            probe.stop_process_group(gateway.process)
            Path(f"{last.stop}.done").write_text("")
            report["outage"] = last.rows()
        report["cleanup"] = cleanup


def verdicts(r: dict[str, Any]) -> dict[str, str]:
    rules, sizes, keys = r["rules"], r["sizes"], r["keyboard"]
    scans = {f"{theme} {page}": rules.get(f"rules {theme} {page}") or {}
             for theme in ("light", "dark") for page in PAGES}
    views = {(size, page): sizes.get(f"size {size} {page}") or {}
             for size in SIZES for page in PAGES}
    looks = [rules.get(f"look {theme}") or {} for theme in ("light", "dark")]
    tabs = keys.get("tabs") or []
    names = [t["name"] for t in tabs]
    checks = {
        "page_in_french": all(look.get("lang") == "fr" for look in looks),
        "both_themes_follow_the_desktop": [look.get("theme") for look in looks]
        == ["light", "dark"] and looks[0]["background"] != looks[1]["background"],
        "rules_ran_on_a_rich_page": all(s.get("passed", 0) >= 10 for s in scans.values())
        and all(look.get("rich") for look in looks),
        "only_known_rule_defects": all(
            v.get("id") in KNOWN_RULES for s in scans.values() for v in s.get("violations", [{}])),
        "no_sideways_scrolling": all(v.get("overflow") == 0 for v in views.values()),
        "nothing_cut_by_the_right_edge": all(v.get("cut") == [] for v in views.values()),
        "message_field_usable_at_every_size": all(
            views[size, "chat"].get("composer") is True
            and views[size, "chat"].get("rich") is True for size in SIZES),
        "only_known_covered_controls": all(
            not v.get("covered", ["?"]) or at in KNOWN_COVERED for at, v in views.items()),
        "conversation_without_a_mouse": keys.get("new conversation") == "textarea"
        and keys.get("focus after the answer") == "textarea"
        and all((keys.get(name) or {}).get("sent") is True
                for name in ("command", "command with a word")),
        "answer_stopped_from_the_keyboard": (keys.get("stopped") or {}).get("still") is True,
        "conversation_named_after_its_question":
        "Expliquer le routage statique" in str(keys.get("names")),
        "end_of_answer_announced": "Terminé" in (keys.get("announced") or [])
        and "Terminé" not in keys.get("announced before", ["Terminé"]),
        "whole_page_reached_with_tab": 20 < len(tabs) < 80
        and {"Nouvelle session", "Zone de rédaction des messages",
             "Ajouter une pièce jointe", "Activer le retour automatique à la ligne"} <= set(names),
        "every_control_named_and_focus_visible": bool(tabs)
        and all(t["name"] and t["visible"] and t["steady"] for t in tabs),
        "skip_links_first": bool(names) and names[0].startswith("Aller au contenu"),
        "outage_said_on_the_page": any(
            word in str(r["outage"].get("outage")) for word in r["outage_words"]),
        "cleanup_complete": (r["cleanup"].get("gateway") or {}).get("group_empty") is True
        and not r["cleanup"].get("gateway_port_listeners_after_stop"),
    }
    return {name: "PASS" if value else "FAIL" for name, value in checks.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--playwright", required=True, help="module Playwright (Control UI)")
    parser.add_argument("--axe", required=True, help="fichier axe.min.js, hors du dépôt")
    parser.add_argument("--shots", type=Path, help="dossier où garder les captures")
    args = parser.parse_args()
    with identity._only_loopback_for_preflight((relayed.LINK,)):
        cli, candidate = probe.preflight(shutil.which("openclaw"))
    password = json.loads(Path(relayed.PASSWORDS_FILE).read_text())["quotidien"]
    server = dialogues._profile_server()
    probe.FakeOllama.script = _answer
    node = shutil.which("node") or "/usr/bin/node"
    report: dict[str, Any] = {
        "candidate": candidate, "scope": "synthetic, throwaway runtime, Chromium",
        "outage_words": ["Déconnecté", "Reconnexion", "Hors ligne", "Connexion perdue"]}
    try:
        _scenario(report, cli, [str(Path(cli).parent), str(Path(node).parent)], password,
                  (args.playwright, args.axe), args.shots)
    finally:
        server.shutdown()
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1,
                                          sort_keys=True) + "\n")
    report["verdicts"] = verdicts(report)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_COMFORT=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
