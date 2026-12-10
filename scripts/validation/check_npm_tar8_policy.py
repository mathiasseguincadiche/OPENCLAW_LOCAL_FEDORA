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

LOCK = "ab3897bc17cfbc25f496575e7a7ab3f74951eb268d393e4824cccc768ae8571c"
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
            "source_sha": "5b1c66e94854032326d957d84bf6c66647705565",
            "workflow_run": 48607793451,
            "artifact": 16433364648,
            "artifact_sha256": "1750d4866ca8699ed26f4700255cd16d1184b033a1dae4f22ce541ca110e4f70",
            "zip_sha256": "e9f76343744d5472a4ffeb4a0cbbff7ee1c5843e6308618034fa11d34c11261b",
            "draft": "untagged-ca978e8de950f5a714c5",
            "published": False,
        }
        or policy.get("source") != {
            "pr": 441,
            "head": "1d634b2a05c0a984be4b91fbd114d4a834ab9433",
            "workflow_run": 48604019655,
            "evidence_artifact": 16433946278,
            "evidence_sha256": "a317bf10fccc5cd3ffa6964d0d71e88510f6fd97e1cca8d5e9f439e1bcfcd40d",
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
