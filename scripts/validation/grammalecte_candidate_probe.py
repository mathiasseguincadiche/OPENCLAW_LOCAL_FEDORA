"""F03f: compare a Fedora Grammalecte candidate on fixed public prose only."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
import uuid
from typing import Any

from grammar_local_probe import CORPUS, HOLDOUT, build_corpus, observations

from clawfedora.document_grammar_engine import SYNTHETIC_PLAN_SHA256
from clawfedora.document_grammar_review import MAX_MATCHES, RULE, _json, _sha, review
from clawfedora.structured_response import parse_response

IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
RPM = "python3-grammalecte-2.3.0-4.fc45.noarch"
VERSION = "2.3.0"
MAX_OUTPUT = 500_000
# Only this literal program is run in the candidate container; no project mount.
WORKER = """
import contextlib
import json
import sys
from importlib.metadata import version
from grammalecte import GrammarChecker

segments = json.load(sys.stdin)
with contextlib.redirect_stdout(sys.stderr):
    checker = GrammarChecker("fr")
    rows = []
    for segment in segments:
        grammar, _ = checker.getParagraphErrors(segment["text"])
        rows.append({"id": segment["id"], "matches": [
            {"start": e["nStart"], "end": e["nEnd"], "rule": e["sRuleId"],
             "replacements": list(e["aSuggestions"])}
            for e in grammar
        ]})
print(json.dumps({"version": version("grammalecte-fr"), "segments": rows}, ensure_ascii=False))
"""


def rule_identifier(value: Any) -> str:
    """Preserve ASCII IDs; map accented rule names without collisions or lossy folding."""
    if (not isinstance(value, str) or not 1 <= len(value) <= 512
            or not value.isprintable()):
        raise ValueError("invalid candidate rule identifier")
    if RULE.fullmatch(value) and not value.startswith("GLHASH-"):
        return value
    return "GLHASH-" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize(
    raw: bytes, plan: dict[str, Any],
    *, rule_aliases: dict[str, str] | None = None,
) -> tuple[dict[str, Any], int]:
    """Convert Python code-point offsets to the shared UTF-16 review contract."""
    if not 0 < len(raw) <= MAX_OUTPUT:
        raise ValueError("candidate output exceeds budget")
    value = parse_response(raw.decode(), {"type": "object"})
    if set(value) != {"version", "segments"} or value["version"] != VERSION:
        raise ValueError("candidate version or output differs")
    rows = value["segments"]
    expected = {segment["id"]: segment for segment in plan["segments"]}
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("candidate segment count differs")
    output: list[dict[str, Any]] = []
    omitted = total = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "matches"}:
            raise ValueError("invalid candidate segment")
        segment = expected.pop(row["id"], None)
        matches = row["matches"]
        if segment is None or not isinstance(matches, list):
            raise ValueError("unknown or repeated segment")
        total += len(matches)
        if total > MAX_MATCHES:
            raise ValueError("candidate match budget exceeded")
        text = segment["text"]
        converted: list[dict[str, Any]] = []
        for match in matches:
            if not isinstance(match, dict) or set(match) != {
                "start", "end", "rule", "replacements",
            }:
                raise ValueError("invalid candidate match")
            lo, hi = match["start"], match["end"]
            replacements = match["replacements"]
            if (type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi <= len(text)
                    or not isinstance(replacements, list)
                    or any(not isinstance(item, str) for item in replacements)):
                raise ValueError("invalid candidate offsets or alternatives")
            kept = [item for item in replacements if len(item) <= 160
                    and (not item or item.isprintable())][:5]
            omitted += len(replacements) - len(kept)
            rule = rule_identifier(match["rule"])
            if rule_aliases is not None and rule != match["rule"]:
                previous = rule_aliases.setdefault(rule, match["rule"])
                if previous != match["rule"]:
                    raise ValueError("candidate rule alias collision")
            converted.append({
                "offset": len(text[:lo].encode("utf-16-le")) // 2,
                "length": len(text[lo:hi].encode("utf-16-le")) // 2,
                "rule": rule, "replacements": kept,
            })
        output.append({"id": row["id"], "sha256": segment["sha256"], "matches": converted})
    return {
        "schema": 1, "plan_sha256": _sha(_json(plan)), "engine": "Grammalecte-2.3.0-fr",
        "segments": output,
    }, omitted


def command(image: str, name: str) -> list[str]:
    if not IMAGE.fullmatch(image):
        raise ValueError("exact local image ID required")
    return [
        "podman", "--remote=false", "run", "--rm", "--name", name, "-i",
        "--pull=never", "--network=none", "--http-proxy=false", "--read-only",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
        "--ipc=private", "--pid=private", "--image-volume=ignore", "--log-driver=none",
        "--systemd=false",
        "--memory=1g", "--cpus=2", "--pids-limit=64",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m,mode=1777",
        "--env", "HOME=/tmp", "--entrypoint", "/usr/bin/python3", image, "-I", "-c", WORKER,
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    text, plan, mapping = build_corpus(CORPUS + HOLDOUT)
    if _sha(_json(plan)) != SYNTHETIC_PLAN_SHA256:
        raise ValueError("fixed public corpus differs")
    rootless = subprocess.check_output(
        ["podman", "--remote=false", "info", "--format", "{{.Host.Security.Rootless}}"],
        timeout=15,
    )
    if rootless.strip() != b"true":
        raise ValueError("rootless Podman required")
    name = "clawfedora-grammalecte-" + uuid.uuid4().hex
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command(args.image, name), input=json.dumps([
                {"id": row["id"], "text": row["text"]} for row in plan["segments"]
            ], ensure_ascii=False).encode(),
            stdout=subprocess.PIPE, timeout=180, check=True,
        )
    finally:
        subprocess.run(
            ["podman", "--remote=false", "rm", "-f", "--ignore", name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False,
        )
    elapsed = round((time.monotonic() - start) * 1000)
    aliases: dict[str, str] = {}
    result, omitted = normalize(completed.stdout, plan, rule_aliases=aliases)
    checked = review(text, plan, result)
    print(json.dumps({
        "assessment": "SYNTHETIC_GRAMMALECTE_CANDIDATE_NOT_QUALIFIED",
        "engine": result["engine"], "rpm_expected": RPM, "image_id": args.image,
        "plan_sha256": result["plan_sha256"], "result_sha256": _sha(_json(result)),
        "elapsed_ms": elapsed, "replacements_omitted": omitted,
        "segments": len(plan["segments"]), "suggestion_count": checked["suggestion_count"],
        "rule_aliases": aliases,
        "baseline": observations(CORPUS, mapping, checked),
        "holdout": observations(HOLDOUT, mapping, checked),
        "scope": "GRAMMAR_ONLY_FIXED_PUBLIC_CORPUS", "network": "none_requested",
        "automatic_rewrite": False, "human_review": "NOT_RUN",
        "deployment_clearance": False, "target_fedora": "NOT_TESTED",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
