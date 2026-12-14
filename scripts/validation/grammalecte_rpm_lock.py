"""F03h: verify experimental RPM closure and record hashes before offline build."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

RPM_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{1,200}\.rpm")
SHA256_ID = re.compile(r"sha256:[a-f0-9]{64}")
MAX_RPM = 100_000_000


def verify(
    lock: dict[str, Any], base_id: str, folder: Path,
    inventory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fail on drift; hash bytes without treating hashes as trusted signatures."""
    if not SHA256_ID.fullmatch(base_id) or lock["base_config_id"] != base_id:
        raise ValueError("Fedora base identity drift: review lock before retry")
    if lock["deployment_clearance"] is not False:
        raise ValueError("experimental lock must not authorize deployment")
    expected = lock["expected_rpm_filenames"]
    if (not isinstance(expected, list) or not expected
            or any(not isinstance(item, str) or not RPM_FILENAME.fullmatch(item)
                   for item in expected)
            or len(set(expected)) != len(expected)):
        raise ValueError("invalid experimental RPM lock")
    files = sorted(folder.iterdir(), key=lambda p: p.name)
    if [p.name for p in files] != sorted(expected):
        raise ValueError("RPM closure drift: missing or unexpected file")
    rows = []
    for path in files:
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_RPM:
            raise ValueError("invalid RPM input")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        rows.append({"filename": path.name, "bytes": path.stat().st_size, "sha256": digest})
    # A signed historical observation is mandatory for every subsequent replay.
    pinned = lock.get("expected_rpm_bytes")
    if not isinstance(pinned, list) or not pinned or rows != pinned:
        raise ValueError("RPM bytes differ from signed historical observation")
    if inventory is not None and inventory != lock["inventory"]:
        raise ValueError("installed RPM delta differs from observed lock")
    return {
        "assessment": "EXPERIMENTAL_RPM_BYTES_OBSERVED_NOT_DEPLOYMENT_CLEARANCE",
        "base_config_id": base_id, "rpms": rows,
        "installed_delta": "MATCHED" if inventory is not None else "NOT_CHECKED",
        "hashes_previously_pinned": True,
        "signatures": "SEPARATE_RPMKEYS_CHECK_REQUIRED",
        "deployment_clearance": False,
    }


def verify_synthetic_replay(lock: dict[str, Any], report: dict[str, Any]) -> None:
    """Check the public reference result, not a quality or security verdict."""
    evidence = lock["byte_evidence"]
    decision = lock["decision"]
    if (lock["deployment_clearance"] is not False
            or decision["production_activation"] is not False
            or decision["default_external_checker"] != "NONE"
            or decision["state"] != "SYNTHETIC_ONLY_DEFERRED_TO_POST_INSTALLATION"):
        raise ValueError("experimental checker deployment not authorized")
    expected = {
        "assessment": "SYNTHETIC_GRAMMALECTE_CANDIDATE_NOT_QUALIFIED",
        "engine": decision["preferred_candidate"],
        "plan_sha256": evidence["synthetic_plan_sha256"],
        "result_sha256": evidence["synthetic_result_sha256"],
        "scope": "GRAMMAR_ONLY_FIXED_PUBLIC_CORPUS",
        "automatic_rewrite": False,
        "deployment_clearance": False,
        "human_review": "NOT_RUN",
        "target_fedora": "NOT_TESTED",
    }
    for key, value in expected.items():
        if type(report.get(key)) is not type(value) or report[key] != value:
            raise ValueError(f"public synthetic replay differs: {key}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--base-id")
    parser.add_argument("--rpm-dir", type=Path)
    parser.add_argument("--synthetic-report", type=Path)
    parser.add_argument("--inventory", type=Path)
    args = parser.parse_args()
    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    if args.synthetic_report is not None:
        if args.base_id or args.rpm_dir or args.inventory:
            parser.error("synthetic replay and RPM verification are separate modes")
        verify_synthetic_replay(lock, json.loads(args.synthetic_report.read_text(encoding="utf-8")))
        print("PUBLIC_SYNTHETIC_REPLAY_MATCHED_NOT_DEPLOYMENT_CLEARANCE")
        return 0
    if args.base_id is None or args.rpm_dir is None:
        parser.error("--base-id and --rpm-dir required for RPM verification")
    inventory = (json.loads(args.inventory.read_text(encoding="utf-8"))
                 if args.inventory else None)
    print(json.dumps(verify(lock, args.base_id, args.rpm_dir, inventory), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
