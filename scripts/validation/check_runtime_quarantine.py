"""Authorize only the exact reviewed candidate; refuse the historical registry runtime."""

from __future__ import annotations

import argparse
import json
import re
import runpy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# Minimum reviewed tar line for the December 2026 advisory cluster. This is a
# necessary condition only: a fresh *strict* npm audit and runtime validation
# are also required before removing any reviewed deployment quarantine.
MIN_REVIEWABLE_TAR = (8, 0, 5)


def unresolved_npm_bundle(packages: dict[str, Any]) -> bool:
    """Fail closed on any unreviewed npm-bundled tar, not just 7.5.22.

    npm's bundleDependencies bypass root overrides. Upgrading npm to another
    12.2.x release with tar 7.x, or deleting a quarantine entry, is *not* a fix.
    """
    npm = packages.get("node_modules/npm")
    if npm is None:
        # A future OpenClaw may remove the direct npm runtime dependency.
        openclaw = packages.get("node_modules/openclaw")
        if not isinstance(openclaw, dict):
            return True
        deps = openclaw.get("dependencies")
        if not isinstance(deps, dict) or "npm" in deps:
            return True
        # A nested leftover npm bundle is still unacceptable.
        return any(path.startswith("node_modules/npm/") for path in packages)

    if not isinstance(npm, dict):
        return True
    bundle = packages.get("node_modules/npm/node_modules/tar")
    if not isinstance(bundle, dict) or bundle.get("inBundle") is not True:
        return True
    version = bundle.get("version")
    if not isinstance(version, str) or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) is None:
        return True
    return tuple(int(part) for part in version.split(".")) < MIN_REVIEWABLE_TAR


def blocked(root: Path) -> bool:
    policy = runpy.run_path(str(ROOT / "scripts/validation/check_npm_tar8_policy.py"))
    lock = policy["checked"](root)
    record = json.loads((root / "config/npm-tar8-candidate/policy.json").read_text())
    audit = runpy.run_path(str(ROOT / "scripts/validation/check_dependency_audit.py"))
    entries = audit["load_exceptions"](root / "config/dependency_audit_exceptions.json")
    return (
        record.get("deployment_approved") is not True
        or unresolved_npm_bundle(lock["packages"])
        or any(item["ecosystem"] == "npm" for item in entries.values())
    )


def installed(prefix: Path) -> None:
    activation = runpy.run_path(str(ROOT / "scripts/validation/activate_npm_tar8_candidate.py"))
    activation["verify_active"](prefix)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    try:
        if blocked(ROOT):
            print("RUNTIME_QUARANTINE=REFUSED : candidat non autorisé")
            return 2
        if args.installed:
            installed(Path.home() / ".openclaw")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"RUNTIME_QUARANTINE=REFUSED : {type(exc).__name__}: {exc}")
        return 2
    print("RUNTIME_QUARANTINE=NO_DECLARED_BLOCK : candidat exact, audit strict requis")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
