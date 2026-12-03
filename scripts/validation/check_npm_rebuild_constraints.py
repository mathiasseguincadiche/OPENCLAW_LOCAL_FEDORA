"""Assess declared tar constraints before any isolated npm rebuild."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SOURCE = "cfd03796843cc9ae26c7034ab99bae6c002a4ba4"
LOCK_BLOB = "e0d7e033db33bd3e2f776f3cee54918cccaf2c83"
MAX_JSON = 8 * 1024 * 1024
MIN_TAR = (8, 0, 5)
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
GROUPS = ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies")
CONSUMERS = {
    "": "npm",
    "node_modules/node-gyp": "node-gyp",
    "node_modules/pacote": "pacote",
    "workspaces/libnpmdiff": "libnpmdiff",
}


def read_json(path: Path) -> tuple[bytes, dict[str, Any]]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError("JSON budget exceeded")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("JSON object required")
    return raw, obj


def version(value: object) -> tuple[int, ...]:
    if not isinstance(value, str) or VERSION.fullmatch(value) is None:
        raise ValueError("stable version required")
    return tuple(int(part) for part in value.split("."))


def constraint(value: object, candidate: tuple[int, ...]) -> str:
    """Only exact and stable caret constraints are classified; others need review."""
    if not isinstance(value, str):
        raise ValueError("dependency constraint must be a string")
    caret = value.startswith("^")
    target = value[1:] if caret else value
    if VERSION.fullmatch(target) is None:
        return "UNKNOWN_RANGE"
    lower = version(target)
    if not caret:
        accepted = candidate == lower
    else:
        major, minor, patch = lower
        upper = (major + 1, 0, 0) if major else (
            (0, minor + 1, 0) if minor else (0, 0, patch + 1)
        )
        accepted = lower <= candidate < upper
    return "ALLOWED_BY_DECLARATION" if accepted else "CONSTRAINT_BLOCKED"


def tar_edges(package: dict[str, Any], candidate: tuple[int, ...]) -> list[dict[str, str]]:
    result = []
    for group in GROUPS:
        deps = package.get(group, {})
        if not isinstance(deps, dict):
            raise ValueError("dependency group must be an object")
        if "tar" in deps:
            verdict = constraint(deps["tar"], candidate)
            result.append({"group": group, "range": deps["tar"], "verdict": verdict})
    return result


def inspect(lock: dict[str, Any], metadata: dict[str, dict[str, Any]]) -> dict[str, Any]:
    packages = lock["packages"]
    if lock["lockfileVersion"] != 3 or packages[""]["version"] != "12.2.3":
        raise ValueError("unexpected upstream lock")
    tar = metadata["tar"]
    if tar.get("name") != "tar":
        raise ValueError("tar metadata identity mismatch")
    candidate = version(tar["version"])
    if candidate < MIN_TAR:
        raise ValueError("tar candidate below minimum")
    locked = []
    for path, package in sorted(packages.items()):
        for edge in tar_edges(package, candidate):
            locked.append({"path": path or ".", "version": package.get("version"), **edge})
    latest = []
    for name in sorted(CONSUMERS.values()):
        item = metadata[name]
        if item.get("name") != name:
            raise ValueError("registry metadata identity mismatch")
        version(item["version"])
        edges = tar_edges(item, candidate)
        latest.append({
            "name": name,
            "version": item["version"],
            "edges": edges,
            "assessment": (
                "REVIEW_NO_DIRECT_TAR_DECLARATION" if not edges else
                "CONSTRAINT_BLOCKED" if any(e["verdict"] == "CONSTRAINT_BLOCKED" for e in edges)
                else "REVIEW_UNKNOWN_RANGE" if any(e["verdict"] == "UNKNOWN_RANGE" for e in edges)
                else "DECLARATIONS_ALLOW_CANDIDATE"
            ),
        })
    return {
        "schema": 1,
        "source_commit": SOURCE,
        "lock_blob": LOCK_BLOB,
        "tar_candidate": tar["version"],
        "locked_edges": locked,
        "registry_observations": latest,
        "assessment": "SOURCE_MIGRATION_REQUIRED" if any(
            edge["verdict"] != "ALLOWED_BY_DECLARATION" for edge in locked
        ) else "REQUIRES_REVIEW",
        "package_installed": False,
        "package_executed": False,
        "rebuilt": False,
        "strict_audit": "NOT_RUN",
        "deployment_approved": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw, lock = read_json(args.lock)
        header = f"blob {len(raw)}\0".encode()
        # Verify the exact Git blob identity in the immutable upstream commit.
        if hashlib.sha1(header + raw, usedforsecurity=False).hexdigest() != LOCK_BLOB:
            raise ValueError("upstream Git blob mismatch")
        metadata = {
            name: read_json(args.metadata / f"{name}.json")[1]
            for name in [*CONSUMERS.values(), "tar"]
        }
        report = inspect(lock, metadata)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print("NPM_REBUILD_PREFLIGHT=REFUSED")
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
