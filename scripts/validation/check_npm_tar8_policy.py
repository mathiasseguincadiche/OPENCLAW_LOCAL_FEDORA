"""Verify the versioned candidate policy and audit its entire locked closure.

The historical registry lock is retained solely for reconstruction and code-only
audit. Deployment additionally requires the explicit release approval in policy.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HELPERS = Path(__file__).resolve().parent
closure = runpy.run_path(str(HELPERS / "qualify_npm_tar8_closure.py"))
audit = runpy.run_path(str(HELPERS / "audit_npm_tar8_archive.py"))

SHA256 = re.compile(r"[a-f0-9]{64}")
COMMIT = re.compile(r"[a-f0-9]{40}")


def _record(value: Any, fields: dict[str, Any]) -> bool:
    """Exactly these fields, each of the given type or matching the given pattern."""
    return isinstance(value, dict) and set(value) == set(fields) and all(
        type(value[name]) is rule if isinstance(rule, type)
        else isinstance(value[name], str) and rule.fullmatch(value[name]) is not None
        for name, rule in fields.items())


def checked(root: Path = ROOT) -> dict[str, Any]:
    base = root / "config/npm-tar8-candidate"
    policy = audit["read_object"](base / "policy.json")
    candidate = policy.get("candidate")
    if not isinstance(candidate, dict):
        raise ValueError("unapproved candidate policy")
    lock_sha, manifest_sha = candidate.get("lock_sha256"), candidate.get("manifest_sha256")
    expected = {
        "manifest_sha256": manifest_sha, "lock_sha256": lock_sha,
        "archive_integrity": closure["PORTABLE_ARCHIVE"],
        "npm": "12.2.3", "tar": "8.1.12",
        "openclaw": closure["PINS"]["openclaw"],
        "parallel": closure["PINS"]["@openclaw/parallel-plugin"],
    }
    release = policy.get("release")
    if (
        policy.get("schema") != 1
        or policy.get("profile") != "qualified-candidate"
        or not isinstance(policy.get("deployment_approved"), bool)
        or policy.get("legacy") != {
            "role": "reference-only-quarantined", "deployment_approved": False,
        }
        or policy.get("audit") != {
            "exceptions_allowed": 0, "critical_allowed": 0, "high_allowed": 0,
        }
        or policy.get("candidate") != expected
        or not _record(release, {
            "source_sha": COMMIT, "workflow_run": int, "artifact": int,
            "artifact_sha256": SHA256, "zip_sha256": SHA256, "lock_sha256": SHA256,
            "draft": str, "published": bool,
        })
        or not _record(policy.get("source"), {
            "pr": int, "head": COMMIT, "workflow_run": int,
            "evidence_artifact": int, "evidence_sha256": SHA256,
        })
        or release["published"]
        # An approval covers one exact delivery: a release built from an older lock can
        # never carry it over to a newer one.
        or (policy["deployment_approved"] and release["lock_sha256"] != lock_sha)
    ):
        raise ValueError("unapproved candidate policy")
    for filename, digest in (("package.json", manifest_sha), ("package-lock.json", lock_sha)):
        path = base / filename
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError("candidate inputs must be regular files")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("candidate digest mismatch")
    lock = audit["read_object"](base / "package-lock.json")
    legacy = audit["read_object"](root / "config/npm-runtime/package-lock.json")
    closure["validate_lock"](lock, legacy, closure["PORTABLE_ARCHIVE"])
    manifest = audit["read_object"](base / "package.json")
    expected_manifest = audit["read_object"](root / "config/npm-runtime/package.json")
    expected_manifest["dependencies"]["npm"] = closure["SPEC"]
    expected_manifest["overrides"]["npm"] = "$npm"
    if manifest != expected_manifest:
        raise ValueError("candidate manifest differs from reviewed baseline")
    return lock


def digests(root: Path = ROOT) -> dict[str, str]:
    """The reviewed digests of the candidate inputs, as versioned in policy.json."""
    record = audit["read_object"](root / "config/npm-tar8-candidate/policy.json")["candidate"]
    return {"package.json": record["manifest_sha256"], "package-lock.json": record["lock_sha256"]}


def request(lock: dict[str, Any]) -> dict[str, list[str]]:
    rows = []
    for path, entry in lock["packages"].items():
        if not path:
            continue
        name, version = path.split("node_modules/")[-1], entry["version"]
        if not audit["NAME"].fullmatch(name) or not audit["VERSION"].fullmatch(version):
            raise ValueError("invalid candidate package identity")
        rows.append({"name": name, "version": version})
    return audit["payload"](rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("request", "assess"))
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    payload = request(checked())
    if args.mode == "request":
        args.evidence.mkdir(mode=0o700)
        audit["write_json"](args.evidence / "request.json", payload)
        print("VERSIONED_CANDIDATE_LOCK=PASS audit_alone_authorizes_deployment=false")
        return 0
    report = audit["assess"](audit["read_object"](args.evidence / "response.json"), payload)
    report["lock_sha256"] = digests()["package-lock.json"]
    report["assessment"] = (
        "VERSIONED_CANDIDATE_STRICT_AUDIT_PASS" if report["strict_audit"] == "PASS"
        else "VERSIONED_CANDIDATE_STRICT_AUDIT_BLOCKED"
    )
    audit["write_json"](args.evidence / "report.json", report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["strict_audit"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
