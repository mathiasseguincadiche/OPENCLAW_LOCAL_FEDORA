#!/usr/bin/env python3
"""G05-T5d on the pinned candidate: GitHub and Notion from a conversation (U09, T-19).

Real Gateway, production configuration, real toolkit and detached process, scripted Ollama,
synthetic GitHub and Notion on loopback (``fake_remotes``), invented tokens, a throwaway
runtime, one per ``--step`` (sources, notion, draft, failures). Only the two API addresses
are replaced, in the detached process alone: TLS and the real services are not exercised.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_projects as projects  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import fake_remotes  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora import remote_tokens  # noqa: E402
from clawfedora.lifecycle import model_plan  # noqa: E402
from clawfedora.project_common import read_json, write_json  # noqa: E402

REPO = probe.REPO
CHEF, OTHER_ROLE = "chef-operations", "ingenieur-devops"
GITHUB, SHA = fake_remotes.REPO, fake_remotes.HEAD
PAGE, BLOCK = fake_remotes.PAGE, fake_remotes.BLOCK
EDIT = f"/page modifier https://www.notion.so/Page-synth-{PAGE}#{BLOCK}\nTexte corrigé"
DRAFT = f"/depot livrables {GITHUB} {SHA} atelier/{{}} deliverables/lot"
# Read by the detached process only: every other helper keeps the real addresses.
REDIRECT = """import sys
if "clawfedora.native_missions" in sys.orig_argv and sys.orig_argv[-1] == "work":
    from clawfedora import github_pr, notion_write, source_connectors
    github_pr.API = notion_write.API = URL
    source_connectors.GITHUB_HOST = source_connectors.NOTION_HOST = URL
"""


def _exposed() -> list[str]:
    """Processes whose arguments or starting environment hold a token."""
    found = []
    for folder in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError):
            text = (folder / "environ").read_bytes() + (folder / "cmdline").read_bytes()
            if any(value.encode() in text for value in fake_remotes.TOKENS.values()):
                found.append((folder / "cmdline").read_bytes().decode(errors="replace")[:200])
    return found


def _jobs() -> list[int]:
    found = []
    for folder in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError):
            words = (folder / "cmdline").read_bytes().split(b"\0")
            if b"clawfedora.native_missions" in words and b"work" in words:
                found.append(int(folder.name))
    return found


class Remote(projects.Scenario):
    wait = 500

    def __init__(self, gateway: probe.Probe, runtime: Path, fake: fake_remotes.FakeRemotes):
        super().__init__(gateway, runtime)
        self.fake = fake

    def text(self, key: str, command: str) -> str:
        """The exact text a client reads after this command."""
        self.command(key, command)
        content = self.history(key)[-1].get("content")
        return "".join(str(p.get("text")) for p in content) if isinstance(content, list) else ""

    def phrase(self, answer: str) -> str:
        found = re.search(r"\n(/approuver (?:lecture|publication) [A-Z0-9]{4})\n", answer)
        return found.group(1) if found else "/approuver publication ZZZZ"

    def ended(self, key: str) -> str:
        """The last line of ``/projet`` once the detached process is gone."""
        deadline = time.monotonic() + 40
        while _jobs() and time.monotonic() < deadline:
            time.sleep(0.2)
        return self.text(key, "/projet").strip().rpartition("\n")[2]

    def approved(self, key: str, command: str) -> dict[str, Any]:
        """Prepare, look at the network, type the code, wait for the end."""
        first = len(self.fake.calls)
        shown = self.text(key, command)
        before = len(self.fake.calls) - first
        phrase = self.phrase(shown)
        started = self.text(key, phrase)
        end = self.ended(key)
        calls = self.fake.calls[first:]
        return {"shown": shown, "calls_before_code": before, "phrase": phrase,
                "started": started, "end": end, "tokens": sorted({c["token"] for c in calls}),
                "writes": [f"{c['method']} {c['path']}" for c in calls if c["method"] != "GET"]}


def _status(runtime: Path, project: str, value: str) -> Path:
    path = runtime / "projects" / project / "project.json"
    write_json(path, {**read_json(path), "status": value})
    return path.parent


def sources(s: Remote, alpha: str, beta: str) -> dict[str, Any]:
    """Who may ask, then a controlled reading of a repository."""
    out: dict[str, Any] = {}
    free = s.key(CHEF)
    out["names"] = [c.get("name") for c in ((s.gateway.call(
        "commands.list", {"agentId": CHEF}).get("payload") or {}).get("commands") or [])
        if c.get("name") in ("depot", "page")]
    out["unbound"] = [s.command(free, f"/{op}") for op in ("depot", "page")]
    path = s.runtime / remote_tokens.FOLDER / "notion-lecture"
    path.unlink()
    out["without_token"] = s.text(alpha, f"/page lire {PAGE}")
    remote_tokens.store(s.runtime, path.name, fake_remotes.TOKENS[path.name])
    out["home"] = [s.command(alpha, f"/{op}") for op in ("depot", "page")]
    out["read"] = s.approved(alpha, f"/depot lire {GITHUB} {SHA}")
    out["refresh"] = s.approved(alpha, f"/depot actualiser {GITHUB}")
    return out


def notion(s: Remote, alpha: str, beta: str) -> dict[str, Any]:
    """One Notion block compared, shown, then written."""
    out: dict[str, Any] = {}
    out["compare"] = s.approved(alpha, EDIT)
    out["blocks_after_compare"] = dict(s.fake.blocks)
    out["write"] = s.approved(alpha, "/page relire")
    out["blocks"] = dict(s.fake.blocks)
    out["verify"] = s.approved(
        alpha, f"/page verifier https://www.notion.so/Page-synth-{PAGE}#{BLOCK}")
    out["kept"] = s.command(alpha, "/page retour")
    return out


def _stage(s: Remote) -> Path:
    stage = _status(s.runtime, "alpha-synth", "COMPLETE") / "deliverables/lot"
    stage.mkdir(parents=True)
    (stage / "NOTE.md").write_text("# Note relue\n")
    return stage


def draft(s: Remote, alpha: str, beta: str) -> dict[str, Any]:
    """A draft pull request, and everyone who tries to go around the code."""
    out: dict[str, Any] = {}
    stage = _stage(s)
    phrase = s.phrase(s.text(alpha, DRAFT.format("un-synth")))
    out["from_beta"] = s.command(beta, phrase)
    out["read_only"] = [s.send(alpha, text, ["operator.read"]) for text in ("/depot", phrase)]
    out["tools"] = {name: s.gateway.http("/tools/invoke", {
        "tool": name, "args": {"command": "livrables"}, "sessionKey": alpha}, s.gateway.token)
        for name in ("depot", "page", "approuver")}
    out["model_reads_token"] = s.turn(alpha, {
        "path": str(s.runtime / remote_tokens.FOLDER / "github-ecriture")}, "read")
    out["calls_without_code"] = len(s.fake.calls)
    out["started"] = s.text(alpha, phrase)
    out["draft_end"] = s.ended(alpha)
    out["pulls"] = list(s.fake.pulls)
    out["draft_tokens"] = sorted({c["token"] for c in s.fake.calls})
    done = len(s.fake.calls)
    out["replayed"] = s.command(alpha, phrase)
    # The content changes between the reading and the code.
    phrase = s.phrase(s.text(alpha, DRAFT.format("deux-synth")))
    (stage / "NOTE.md").write_text("# Autre texte\n")
    s.command(alpha, phrase)
    out["changed_end"] = s.ended(alpha)
    out["calls_after_done"] = len(s.fake.calls) - done
    out["pulls_end"] = len(s.fake.pulls)
    return out


def failures(s: Remote, alpha: str, beta: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    _stage(s)
    # The service fails and quotes the token it received.
    s.fake.fail = {"POST *"}
    out["failed"] = s.approved(alpha, DRAFT.format("trois-synth"))
    s.fake.fail = set()

    def kill(method: str, path: str) -> None:
        """The process dies in the middle of a publication."""
        if method == "POST" and path.endswith("/git/trees"):
            for pid in _jobs():
                os.kill(pid, signal.SIGKILL)

    s.fake.on_request = kill
    out["killed"] = s.approved(alpha, DRAFT.format("quatre-synth"))
    s.fake.on_request = None
    done = len(s.fake.calls)
    out["killed_home"] = s.text(alpha, "/depot")
    out["killed_again"] = s.text(alpha, DRAFT.format("quatre-synth"))
    time.sleep(2)
    out["calls_after_kill"] = len(s.fake.calls) - done
    out["pulls_after_kill"] = len(s.fake.pulls)
    return out


STEPS = {"sources": sources, "notion": notion, "draft": draft, "failures": failures}


def step(s: Remote, name: str) -> dict[str, Any]:
    """One step, and what must hold in each of them."""
    alpha, beta = s.key(CHEF), s.key(OTHER_ROLE)
    s.command(alpha, "/projet alpha-synth")
    s.command(beta, "/projet beta-synth")

    def others() -> dict[str, str]:
        return {k: v for k, v in projects._tree(s.runtime / "projects").items()
                if k.startswith("beta-synth/")}

    before = others()
    for kind, value in fake_remotes.TOKENS.items():
        remote_tokens.store(s.runtime, kind, value)
    exposed: list[str] = []
    detached: set[bool] = set()
    gateway_pid = s.gateway.process.pid if s.gateway.process else 0

    def look(_method: str, _path: str) -> None:
        exposed.extend(_exposed())
        for pid in _jobs():
            with contextlib.suppress(OSError):
                detached.add(os.getsid(pid) != os.getsid(gateway_pid))

    s.fake.on_request = look
    out = STEPS[name](s, alpha, beta)
    witness = s.runtime / "net-witness.jsonl"
    return {**out, "exposed": exposed + _exposed(), "detached": sorted(detached),
            "files_with_token": sorted(
                p.relative_to(s.runtime).as_posix() for p in s.runtime.rglob("*")
                if p.is_file() and not p.is_symlink() and any(
                    value.encode() in p.read_bytes() for value in fake_remotes.TOKENS.values())),
            "models_saw_token": any(value in json.dumps(projects.BODIES)
                                    for value in fake_remotes.TOKENS.values()),
            "gateway_hosts": sorted({str(json.loads(line).get("host"))
                                     for line in (witness.read_text().splitlines()
                                                  if witness.exists() else [])}),
            "beta_unchanged": before == others()}


def verdicts(name: str, o: dict[str, Any]) -> dict[str, str]:
    ok = projects.probe_verdict
    out = {
        "operation_outside_the_gateway": ok(o["detached"] == [True]),
        "token_in_no_environment_nor_argument": ok(o["exposed"] == []),
        "token_in_its_own_files_only": ok(
            o["models_saw_token"] is False and o["files_with_token"] == sorted(
                f"{remote_tokens.FOLDER}/{kind}" for kind in fake_remotes.TOKENS)),
        "gateway_reached_neither_service": ok(bool(o["gateway_hosts"]) and not any(
            "github" in host or "notion" in host for host in o["gateway_hosts"])),
        "other_project_unchanged": ok(o["beta_unchanged"] is True),
    }
    if name == "sources":
        read, refresh = o["read"], o["refresh"]
        out |= {
            "commands_registered_once": ok(sorted(o["names"]) == ["depot", "page"]),
            "commands_answer_without_a_model": ok(all(
                c["answer"] and c["model_requests"] == 0 for c in [*o["unbound"], *o["home"]])),
            "unbound_conversation_refused": ok(all("Refus" in c["answer"] for c in o["unbound"])),
            "no_code_without_token": ok(
                "Aucun code" in o["without_token"] and "/approuver" not in o["without_token"]),
            "nothing_requested_before_the_code": ok(read["calls_before_code"] == 0),
            "repository_read_with_the_reading_token": ok(
                "terminé" in read["end"] and read["writes"] == []
                and read["tokens"] == ["github-lecture"]),
            "repository_refreshed_with_a_code_and_no_writing": ok(
                refresh["calls_before_code"] == 0 and "aucun nouveau commit" in refresh["end"]
                and refresh["writes"] == [] and refresh["tokens"] == ["github-lecture"]),
        }
    if name == "notion":
        compare, write = o["compare"], o["write"]
        out |= {
            "nothing_requested_before_the_code": ok(
                compare["calls_before_code"] == write["calls_before_code"] == 0),
            "notion_compared_without_writing": ok(
                "terminé" in compare["end"] and compare["writes"] == []
                and compare["tokens"] == ["notion-lecture"]
                and o["blocks_after_compare"][BLOCK] == "Texte initial"),
            "notion_old_and_new_text_shown": ok(
                "> Texte initial" in write["shown"] and "> Texte corrigé" in write["shown"]),
            "notion_one_block_written_once": ok(
                write["writes"] == [f"PATCH /v1/blocks/{BLOCK}"]
                and o["blocks"] == {BLOCK: "Texte corrigé", fake_remotes.OTHER: "Autre bloc"}),
            "notion_change_read_again_without_writing": ok(
                o["verify"]["calls_before_code"] == 0 and "vérifié" in o["verify"]["end"]
                and o["verify"]["writes"] == [] and o["verify"]["tokens"] == ["notion-lecture"]),
            "notion_previous_text_kept_here": ok(
                "Texte initial" in o["kept"]["answer"] and o["kept"]["model_requests"] == 0),
        }
    if name == "draft":
        out |= {
            "code_unknown_to_another_project": ok("Refus" in o["from_beta"]["answer"]),
            "read_only_client_refused": ok(all(r["ok"] is False for r in o["read_only"])),
            "no_tool_carries_a_publication": ok(all(
                r["status"] == 404 for r in o["tools"].values())),
            "model_cannot_read_the_token_file": ok(
                o["model_reads_token"]["requests"] == 2 and bool(o["model_reads_token"]["result"])),
            "nothing_requested_without_the_code": ok(o["calls_without_code"] == 0),
            "draft_created_once": ok(
                f"https://github.com/{GITHUB}/pull/1" in o["draft_end"] and len(o["pulls"]) == 1
                and o["pulls"][0]["draft"] is True and o["pulls_end"] == 1
                and o["draft_tokens"] == ["github-ecriture"]),
            "code_used_once": ok("Refus" in o["replayed"]["answer"]),
            "changed_content_not_sent": ok(
                "en échec" in o["changed_end"] and "changé" in o["changed_end"]
                and o["calls_after_done"] == 0),
        }
    if name == "failures":
        out |= {
            "failure_told_and_not_retried": ok(
                "HTTP 500" in o["failed"]["end"] and len(o["failed"]["writes"]) == 1),
            "killed_publication_told_and_not_retried": ok(
                "interrompu" in o["killed"]["end"] and "fin inconnue" in o["killed_home"]
                and "pas abouti" in o["killed_again"] and o["calls_after_kill"] == 0
                and o["pulls_after_kill"] == 0),
        }
    return {f"{name}.{key}": value for key, value in out.items()}


def run(cli: str, identity: dict[str, Any], name: str) -> dict[str, Any]:
    probe.FakeOllama.version = str(
        probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)]
    server = probe.ThreadingHTTPServer(("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake = fake_remotes.FakeRemotes()
    cleanup: dict[str, Any] = {}

    def prepare(config: dict[str, Any], runtime: Path) -> None:
        projects._projects(config, runtime)
        folder = runtime / "redirect"
        folder.mkdir()
        (folder / "sitecustomize.py").write_text(REDIRECT.replace("URL", repr(fake.url)))
        interpreter = runtime / "runtime/venv/bin/python"
        interpreter.write_text(interpreter.read_text().replace(
            "#!/bin/bash\n", f"#!/bin/bash\nexport PYTHONPATH='{folder}'\n"))

    tool_dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    try:
        with surfaces._gateway(cli, tool_dirs, prepare, cleanup, witness=True) as (
                gateway, runtime):
            observed = step(Remote(gateway, runtime, fake), name)
    finally:
        server.shutdown()
        fake.close()
    result = verdicts(name, observed)
    projects._trim(observed)
    result[f"{name}.cleanup_complete"] = projects.probe_verdict(
        (cleanup.get("gateway") or {}).get("group_empty") is True
        and not cleanup.get("gateway_port_listeners_after_stop") and not _jobs())
    return {"candidate": identity, "step": name, "observed": observed,
            "cleanup": cleanup, "verdicts": result,
            "module_sha256": hashlib.sha256(
                (REPO / "src/clawfedora/native_remote.py").read_bytes()).hexdigest(),
            "scope": "synthetic projects, scripted Ollama, synthetic GitHub and Notion on "
                     "loopback, invented tokens, throwaway runtime"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--step", choices=sorted(STEPS), required=True)
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, args.step)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_REMOTE=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
