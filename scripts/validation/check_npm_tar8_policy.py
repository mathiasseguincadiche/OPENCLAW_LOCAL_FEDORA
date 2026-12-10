"""Verify the versioned candidate policy and audit its entire locked closure.

The historical registry lock is retained solely for reconstruction and code-only
audit. Deployment additionally requires the explicit release approval in policy.json.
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

LOCK = "cc719d4ad35ba34404f8a316e46d094a7f70d417417fe8ecef366dd0f961cf08"
MANIFEST = "c374f1612fd4784d4695868e7017e78ceca930d3ec95cf2184f6b03744b30181"


def checked(root: Path = ROOT) -> dict[str, Any]:
    base = root / "config/npm-tar8-candidate"
    policy = audit["read_object"](base / "policy.json")
    expected = {
        "manifest_sha256": MANIFEST, "lock_sha256": LOCK,
        "archive_integrity": closure["PORTABLE_ARCHIVE"],
        "npm": "12.2.3", "tar": "8.1.1",
        "openclaw": "2026.12.7", "parallel": "2026.12.7",
    }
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
        or policy.get("release") != {
            "source_sha": "c2501181adf65c47064d84e27d0649269fa4f38f",
            "workflow_run": 47980369741,
            "artifact": 16131979437,
            "artifact_sha256": "69b522d6a00845d76e31bcdc5e0675c88ab965c73936abac20af70323ba7210f",
            "zip_sha256": "d12fc0ce2cca5f4cf3637e59c7309160981b593b1dfd4e7d85e37b29d27bff6d",
            "draft": "untagged-0a21e843a6a8e2d6c8cf",
            "published": False,
        }
        or policy.get("source") != {
            "pr": 431,
            "head": "82da638ecc0966b9e93f986b6138944da81fa142",
            "workflow_run": 47979418161,
            "evidence_artifact": 16130704801,
            "evidence_sha256": "52e438524c7cbff7c1b02919f256d3bf8890a58d5c6355723907414e14b1eb1f",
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
        print("VERSIONED_CANDIDATE_LOCK=PASS audit_alone_authorizes_deployment=false")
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
