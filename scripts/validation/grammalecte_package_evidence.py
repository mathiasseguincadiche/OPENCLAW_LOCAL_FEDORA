"""F03g: compare public RPM inventories without claiming deployment clearance."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

EXPECTED = "python3-grammalecte"
VERSION = "2.3.0-4.fc45"
MAX_BYTES = 500_000


def load_inventory(raw: str) -> dict[tuple[str, str], dict[str, str]]:
    """Read explicit RPM fields, not guessed versions from filenames."""
    if not raw or len(raw.encode()) > MAX_BYTES:
        raise ValueError("RPM inventory outside budget")
    result: dict[tuple[str, str], dict[str, str]] = {}
    for line in raw.splitlines():
        fields = line.split("\t")
        if len(fields) != 7 or any(not item or not item.isprintable() for item in fields):
            raise ValueError("invalid RPM inventory fields")
        name, epoch, version, release, arch, license_text, source = fields
        if epoch == "(none)":
            epoch = "0"
        if not epoch.isascii() or not epoch.isdecimal():
            raise ValueError("invalid RPM epoch")
        # RPM stores trusted public keys as pseudo-packages, with several versions possible.
        key = (f"{name}:{version}-{release}" if name == "gpg-pubkey" else name, arch)
        if key in result:
            raise ValueError("duplicate RPM name and architecture")
        result[key] = dict(zip(
            ("name", "epoch", "version", "release", "arch", "license", "source_rpm"),
            (name, epoch, version, release, arch, license_text, source), strict=True,
        ))
    return result


def compare(base: str, candidate: str) -> dict[str, Any]:
    before, after = load_inventory(base), load_inventory(candidate)
    package = after.get((EXPECTED, "noarch"))
    if (package is None or package["epoch"] != "0"
            or f'{package["version"]}-{package["release"]}' != VERSION):
        raise ValueError("candidate RPM identity differs")
    if (EXPECTED, "noarch") in before:
        raise ValueError("candidate already present in base")
    added = [after[key] for key in sorted(after.keys() - before.keys())]
    removed = [before[key] for key in sorted(before.keys() - after.keys())]
    changed = [
        {"before": before[key], "after": after[key]}
        for key in sorted(before.keys() & after.keys()) if before[key] != after[key]
    ]
    return {
        "assessment": "RPM_METADATA_OBSERVED_NOT_DEPLOYMENT_CLEARANCE",
        "base_count": len(before), "candidate_count": len(after),
        "added": added, "removed": removed, "changed": changed,
        "candidate_package": package,
        "license_review": "REQUIRED",
        "signature_attestation": "NOT_ESTABLISHED_BY_INVENTORY",
        "vulnerability_review": "REQUIRED",
        "deployment_clearance": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.base, args.candidate):
        if not 0 < path.stat().st_size <= MAX_BYTES:
            raise ValueError("RPM inventory outside budget")
    report = compare(args.base.read_text(encoding="utf-8"),
                     args.candidate.read_text(encoding="utf-8"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
