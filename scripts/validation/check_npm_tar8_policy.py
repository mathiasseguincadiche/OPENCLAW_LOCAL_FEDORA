"""Verify the versioned candidate policy and audit its entire locked closure.

The historical registry lock is retained solely for reconstruction and code-only
audit. This policy does not grant deployment permission.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import runpy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HELPERS = Path(__file__).resolve().parent
closure = runpy.run_path(str(HELPERS / "qualify_npm_tar8_closure.py"))
audit = runpy.run_path(str(HELPERS / "audit_npm_tar8_archive.py"))

LOCK = "6f17d166fb1e31858cb079e6130375e2b748c82506d56a25d7447af340b3a327"
MANIFEST = "7130e4083a9b95874cb8e7b517c7a6db002beb1227c0739f42d580cd4e95d629"


def checked(root: Path = ROOT) -> dict[str, Any]:
    base = root / "config/npm-tar8-candidate"
    policy = audit["read_object"](base / "policy.json")
    expected = {
        "manifest_sha256": MANIFEST, "lock_sha256": LOCK,
        "archive_integrity": closure["PORTABLE_ARCHIVE"],
        "npm": "12.2.3", "tar": "8.1.1",
        "openclaw": "2026.12.1", "parallel": "2026.12.1",
    }
    if (
        policy.get("schema") != 1
        or policy.get("profile") != "qualified-candidate"
        or policy.get("deployment_approved") is not False
        or policy.get("legacy") != {
            "role": "reference-only-quarantined", "deployment_approved": False,
        }
        or policy.get("audit") != {
            "exceptions_allowed": 0, "critical_allowed": 0, "high_allowed": 0,
        }
        or policy.get("candidate") != expected
        or policy.get("source") != {
            "pr": 420,
            "head": "9fb1c29805f2f4f002ba92e80ce1844f216b7912",
            "workflow_run": 47269385313,
            "evidence_artifact": 15810341755,
            "evidence_sha256": "dcf0203dd94c6e07557f2f63243cfdb9ab1899756283531a5442d3eebaa14b5a",
        }
    ):
        raise ValueError("unapproved candidate policy")
    for filename, digest in (("package.json", MANIFEST), ("package-lock.json", LOCK)):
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
        print("VERSIONED_CANDIDATE_LOCK=PASS deployment_approved=false")
        return 0
    report = audit["assess"](audit["read_object"](args.evidence / "response.json"), payload)
    report["lock_sha256"] = LOCK
    report["assessment"] = (
        "VERSIONED_CANDIDATE_STRICT_AUDIT_PASS" if report["strict_audit"] == "PASS"
        else "VERSIONED_CANDIDATE_STRICT_AUDIT_BLOCKED"
    )
    audit["write_json"](args.evidence / "report.json", report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["strict_audit"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
