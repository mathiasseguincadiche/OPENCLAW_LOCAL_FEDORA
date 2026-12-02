"""Block managed runtime deployment while a reviewed code-only quarantine exists."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def blocked(root: Path) -> bool:
    audit = runpy.run_path(str(root / "scripts/validation/check_dependency_audit.py"))
    entries = audit["load_exceptions"](root / "config/dependency_audit_exceptions.json")
    lock = json.loads((root / "config/npm-runtime/package-lock.json").read_text())
    packages = lock["packages"]
    bundle = packages.get("node_modules/npm/node_modules/tar", {})
    known_vulnerable = bundle.get("version") == "7.5.22"
    return known_vulnerable or any(item.get("deployment_blocked") for item in entries.values())


def main() -> int:
    try:
        if blocked(ROOT):
            print("RUNTIME_QUARANTINE=REFUSED : npm/tar, intégration code uniquement")
            return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"RUNTIME_QUARANTINE=REFUSED : registre illisible ({type(exc).__name__})")
        return 2
    print("RUNTIME_QUARANTINE=NO_DECLARED_BLOCK : audit strict toujours requis")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
